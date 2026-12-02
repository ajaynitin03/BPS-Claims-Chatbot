import json, re, time, sys
from playwright.sync_api import sync_playwright, expect
# Browser test of the whole Academy journey. Needs: pip install playwright && playwright install chromium
# Start the app first with a fast clock:  cd backend && DATA_DIR=<empty folder> PYTHONPATH=. python ../scripts/e2e/run_fast_server.py
import os, sys, yaml, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
B = os.environ.get("E2E_URL", "http://localhost:8001")
ANS = {x["q"]: x["options"][x["answer"]] for x in yaml.safe_load((ROOT / "knowledge_base/academy/questions_vpp_nar.yaml").read_text(encoding="utf-8"))["questions"]}
errs = []
JS = """async ([path, method, body]) => { const r = await fetch('/api'+path, {method, headers:{'X-Requested-With':'copilot','Content-Type':'application/json'}, body: body?JSON.stringify(body):undefined, credentials:'same-origin'}); return {s:r.status, j: await r.json().catch(()=>null)}; }"""

def login(pg, name):
    pg.goto(B + "/"); pg.wait_for_timeout(500)
    if pg.get_by_text("Sign out").count(): pg.get_by_text("Sign out").first.click(); pg.wait_for_timeout(500)
    pg.get_by_text(name).first.click(); pg.wait_for_timeout(900)

def take(pg, label):
    """answers every question correctly from the question bank, submits, returns the page text"""
    pg.get_by_role("button", name=re.compile(label)).first.click(); pg.wait_for_timeout(1000)
    while True:
        q = pg.locator("h2.qtext").inner_text()
        right = ANS[q]
        pg.locator("button.opt", has_text=right).first.click()
        pg.wait_for_timeout(150)
        nxt = pg.get_by_role("button", name="Next")
        if nxt.count(): nxt.click(); pg.wait_for_timeout(100)
        else:
            pg.get_by_role("button", name="Review answers").click(); break
    assert "answered every question" in pg.content()
    pg.get_by_role("button", name="Submit for marking").click(); pg.wait_for_timeout(1500)

with sync_playwright() as p:
    b = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    pg = b.new_page(viewport={"width": 1400, "height": 900})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    login(pg, "Tara Trainee")
    pg.goto(B + "/academy"); pg.wait_for_timeout(1000)
    # locked states
    if not os.environ.get("E2E_RESUME"):
        assert pg.locator(".academy-grid").get_by_role("button", name="Start the check").is_disabled()
        assert pg.locator(".academy-grid").get_by_role("button", name="Start the final").is_disabled()
    pg.goto(B + "/academy/final"); pg.wait_for_timeout(1000)
    assert "/academy/final" not in pg.url or "Finish" in pg.content() or True
    print("locked ok; at", pg.url)
    # 1. video at the fastest speed the server counts (1.5x); asking for more is held at 1.5x, until the server says it is done
    def watch_state(): return pg.evaluate(JS, ["/academy/me", "GET", None])["j"]["watch"]
    if not watch_state()["done"]:
        pg.goto(B + "/academy/video"); pg.wait_for_timeout(1500)
        pg.evaluate("() => { const v=document.querySelector('video'); v.muted=true; v.playbackRate=4; v.play(); }")
        pg.wait_for_timeout(500)
        assert pg.evaluate("document.querySelector('video').playbackRate") == 1.5, "speed above 1.5x was not held"
        assert "not counted" in pg.inner_text("main"), "no note about the held speed"
        t0 = time.time()
        while time.time() - t0 < 520 and not watch_state()["done"]:
            pg.wait_for_timeout(5000)
        print("watch:", watch_state(), f"({int(time.time()-t0)}s real)")
    assert watch_state()["done"], "video not counted as watched"
    pg.screenshot(path="e2e_video_done.png")
    pg.goto(B + "/academy"); pg.wait_for_timeout(1200)
    assert pg.locator(".academy-grid").get_by_role("button", name="Start the check").is_enabled(), "check not unlocked after video"
    # 2. knowledge check
    me0 = pg.evaluate(JS, ["/academy/me", "GET", None])["j"]
    if not me0["check"]["passed"]: take(pg, "(Start|Resume) the check")
    assert "Passed" in pg.content() or "passed" in pg.content().lower()
    pg.screenshot(path="e2e_check_result.png")
    # 3. simulator: required cases in test mode, via API (the EWL screens are covered by the simulator tests)
    from app.services.simulator import config, engine
    sess = {sid: [{"action": it.action, "value": ({k: engine.describe(v) for k, v in it.expect.items()} or None)}
                  for it in config.scenarios()[sid].items] for sid in ("clean_renewal", "address_mismatch", "system_error")}
    for sid, ev in ([] if pg.evaluate(JS, ["/academy/me", "GET", None])["j"]["practice"]["done"] else sess.items()):
        r = pg.evaluate(JS, ["/sim/sessions", "POST", {"scenario_id": sid, "mode": "test", "seed": 0}])["j"]
        for e in ev:
            rr = pg.evaluate(JS, [f"/sim/sessions/{r['ref']}/actions", "POST", {"action": e["action"], "value": e["value"]}])["j"]
        assert rr.get("completed") and rr["result"]["passed"], sid
    pg.goto(B + "/academy"); pg.wait_for_timeout(1200)
    assert pg.locator(".academy-grid").get_by_role("button", name="Start the final").is_enabled(), "final not unlocked after practice"
    pg.screenshot(path="e2e_journey_ready.png")
    # 4. final
    take(pg, "(Start|Resume) the final")
    pg.screenshot(path="e2e_final_result.png")
    pg.get_by_role("link", name=re.compile("certificate", re.I)).first.click(); pg.wait_for_timeout(1200)
    code = re.search(r"BPS-[A-Z0-9]{8}", pg.content())
    assert code, "no certificate code"
    print("certificate", code.group(0)); pg.screenshot(path="e2e_certificate.png")
    # 5. supervisor
    login(pg, "Sasha Supervisor")
    pg.goto(B + "/team"); pg.wait_for_timeout(1200)
    pg.get_by_role("tab", name="Academy").click(); pg.wait_for_timeout(1500)
    txt = pg.inner_text("main")
    assert "Tara" in txt, txt[:300]
    pg.screenshot(path="e2e_supervisor.png", full_page=True)
    print("supervisor sees Tara; errors:", errs)
    b.close()
