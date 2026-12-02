"""Academy: watching is counted by the server, the path is locked in order, grading is exact, certificates are earned."""
from datetime import datetime, timedelta, timezone

import pytest
import yaml

from app.db.session import SessionLocal
from app.models import SimSession, User
from app.services.academy import content, service
from app.services.academy.content import course
from app.services.kc import library as kclib
from tests.conftest import headers
from tests.test_simulator import play

API = "/api/academy"


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def tick(self, seconds):
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(service, "utcnow", c)
    return c


@pytest.fixture(autouse=True)
def fresh(client):
    with SessionLocal() as db:
        for name in ("trainee.demo", "processor.demo"):
            service.reset_user(db, name)
            for s in db.query(SimSession).filter(SimSession.username == name).all():
                db.delete(s)
        db.commit()


def watch_all(client, h, clock, seconds=None):
    total = seconds or course().video["duration_seconds"]
    pos = 0.0
    client.post(f"{API}/video/heartbeat", json={"position": 0, "playing": True}, headers=h)
    while pos < total:
        clock.tick(5)
        pos = min(total, pos + 5)
        r = client.post(f"{API}/video/heartbeat", json={"position": pos, "playing": True}, headers=h)
    return r.json()


def answers_for(client, h, attempt, right=True, wrong_count=0):
    c = course()
    order = {}
    qs = attempt["questions"]
    done_wrong = 0
    for q in qs:
        correct_text = c.questions[q["id"]]["options"][c.questions[q["id"]]["answer"]]
        right_opt = next(o["index"] for o in q["options"] if o["text"] == correct_text)
        wrong_opt = next(o["index"] for o in q["options"] if o["text"] != correct_text)
        if done_wrong < wrong_count:
            pick, done_wrong = wrong_opt, done_wrong + 1
        else:
            pick = right_opt
        r = client.put(f"{API}/attempts/{attempt['ref']}/answer", json={"question_id": q["id"], "option": pick}, headers=h)
        assert r.status_code == 200, r.text
        order[q["id"]] = pick
    return order


def pass_practice(client):
    for sid in course().data["practice"]["required"]:
        play(client, scenario=sid, mode="test")


# ---- the course matches the KC ----------------------------------------------------------------------------

def test_course_chapters_and_questions_match_the_kc():
    c = course()
    kc = kclib.get(c.data["kc_id"])
    taught = {n for ch in c.chapters for n in ch["kc_steps"]}
    assert taught == set(kc.numbers()), "every KC step is taught by some chapter"
    assert len(c.questions) >= 30 and all(len(q["options"]) == 4 for q in c.questions.values())
    assert sum(1 for q in c.questions.values() if q.get("in_video")) == 4
    assert c.transcript[0]["start"] == 0 and c.transcript[-1]["end"] <= c.video["duration_seconds"] + 2


def test_a_chapter_pointing_at_a_missing_kc_step_is_refused(tmp_path, monkeypatch):
    base = course().folder
    raw = yaml.safe_load((base / "course_vpp_nar.yaml").read_text())
    raw["video"]["chapters"][4]["kc_steps"] = [99]
    (tmp_path / "course_vpp_nar.yaml").write_text(yaml.safe_dump(raw))
    for name in ("questions_vpp_nar.yaml", "transcript_vpp_nar.json"):
        (tmp_path / name).write_text((base / name).read_text())
    content._load.cache_clear()
    try:
        with pytest.raises(content.CourseError, match="99"):
            content._load(str(tmp_path))
    finally:
        content._load.cache_clear()


# ---- watching ---------------------------------------------------------------------------------------------

def test_skipping_to_the_end_earns_nothing(client, clock):
    h = headers("trainee.demo")
    client.post(f"{API}/video/heartbeat", json={"position": 0, "playing": True}, headers=h)
    clock.tick(5)
    r = client.post(f"{API}/video/heartbeat", json={"position": 690, "playing": True}, headers=h).json()
    assert r["verified_seconds"] <= 8 and not r["done"]
    clock.tick(5)
    r = client.post(f"{API}/video/heartbeat", json={"position": 692, "playing": True}, headers=h).json()
    assert not r["done"] and r["percent"] < 5


def test_playing_pauses_and_a_closed_player_are_not_counted(client, clock):
    h = headers("trainee.demo")
    client.post(f"{API}/video/heartbeat", json={"position": 0, "playing": True}, headers=h)
    clock.tick(5)
    client.post(f"{API}/video/heartbeat", json={"position": 5, "playing": True}, headers=h)
    clock.tick(300)  # the tab was closed for five minutes
    r = client.post(f"{API}/video/heartbeat", json={"position": 200, "playing": True}, headers=h).json()
    assert r["verified_seconds"] <= 6


def test_watching_the_whole_video_completes_it_and_resumes_where_you_left(client, clock):
    h = headers("trainee.demo")
    part = watch_all(client, h, clock, seconds=100)
    assert not part["done"] and 90 <= part["verified_seconds"] <= 100
    me = client.get(f"{API}/me", headers=h).json()
    assert me["watch"]["position"] == 100 and me["current"] == "video"
    done = watch_all(client, h, clock)
    assert done["done"]
    assert client.get(f"{API}/me", headers=h).json()["current"] == "check"


# ---- order of the path --------------------------------------------------------------------------------------

def test_check_and_final_are_locked_until_their_turn(client, clock):
    h = headers("trainee.demo")
    r = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h)
    assert r.status_code == 409 and "video" in r.json()["detail"].lower()
    watch_all(client, h, clock)
    assert client.post(f"{API}/attempts", json={"kind": "final"}, headers=h).status_code == 409  # check not passed
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    answers_for(client, h, check)
    assert client.post(f"{API}/attempts/{check['ref']}/submit", headers=h).json()["passed"] is True
    r = client.post(f"{API}/attempts", json={"kind": "final"}, headers=h)
    assert r.status_code == 409 and "scenario" in r.json()["detail"].lower()  # practice not done


# ---- grading ------------------------------------------------------------------------------------------------

def test_questions_never_carry_the_answer_until_submitted(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    keys = {k for q in check["questions"] for k in q} | set(check)
    assert not keys & {"right_answer", "why", "answer", "correct"}
    assert len(check["questions"]) == 8 and sum(1 for q in check["questions"] if q["id"] in {"q06", "q08", "q15", "q20"}) == 4
    assert client.get(f"{API}/attempts/{check['ref']}", headers=h).json().get("result") is None


@pytest.mark.parametrize("wrong,score,passed", [(0, 100, True), (1, 88, True), (2, 75, False)])
def test_check_pass_mark_is_eighty_percent_of_eight(client, clock, wrong, score, passed):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    answers_for(client, h, check, wrong_count=wrong)
    r = client.post(f"{API}/attempts/{check['ref']}/submit", headers=h).json()
    assert (r["score"], r["passed"]) == (score, passed)
    assert all("why" in q and "right_answer" in q for q in r["result"]["questions"])


def test_exactly_eighty_percent_passes_and_seventy_five_does_not(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    pass_practice(client)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    answers_for(client, h, check)
    client.post(f"{API}/attempts/{check['ref']}/submit", headers=h)
    final = client.post(f"{API}/attempts", json={"kind": "final"}, headers=h).json()
    assert len(final["questions"]) == 20 and final["deadline"]
    stages = {q["stage"] for q in final["questions"]}
    assert len(stages) == 6, "every stage of the process is covered"
    answers_for(client, h, final, wrong_count=4)       # 16 of 20 is exactly 80
    r = client.post(f"{API}/attempts/{final['ref']}/submit", headers=h).json()
    assert r["score"] == 80 and r["passed"] is True


def test_an_unanswered_question_counts_as_wrong_and_cannot_be_changed_after_submit(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    r = client.post(f"{API}/attempts/{check['ref']}/submit", headers=h).json()
    assert r["score"] == 0 and r["passed"] is False and not r["result"]["questions"][0]["answered"]
    late = client.put(f"{API}/attempts/{check['ref']}/answer", json={"question_id": check["questions"][0]["id"], "option": 0}, headers=h)
    assert late.status_code == 409


def test_an_answer_for_a_question_not_in_the_attempt_is_refused(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    assert client.put(f"{API}/attempts/{check['ref']}/answer", json={"question_id": "zz9", "option": 0}, headers=h).status_code == 422
    assert client.put(f"{API}/attempts/{check['ref']}/answer", json={"question_id": check["questions"][0]["id"], "option": 7}, headers=h).status_code == 422


def test_a_refresh_keeps_the_chosen_answers_and_the_same_attempt(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    q = check["questions"][0]
    client.put(f"{API}/attempts/{check['ref']}/answer", json={"question_id": q["id"], "option": 2}, headers=h)
    again = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    assert again["ref"] == check["ref"] and again["chosen"][q["id"]] == 2


def test_attempts_are_private_to_their_owner(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    assert client.get(f"{API}/attempts/{check['ref']}", headers=headers("processor.demo")).status_code == 404


def test_final_time_limit_is_enforced(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    pass_practice(client)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    answers_for(client, h, check)
    client.post(f"{API}/attempts/{check['ref']}/submit", headers=h)
    final = client.post(f"{API}/attempts", json={"kind": "final"}, headers=h).json()
    clock.tick(31 * 60 + 61)
    q = final["questions"][0]
    assert client.put(f"{API}/attempts/{final['ref']}/answer", json={"question_id": q["id"], "option": 0}, headers=h).status_code == 409


def test_three_final_attempts_a_day(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    pass_practice(client)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    answers_for(client, h, check)
    client.post(f"{API}/attempts/{check['ref']}/submit", headers=h)
    for _ in range(3):
        f = client.post(f"{API}/attempts", json={"kind": "final"}, headers=h).json()
        assert client.post(f"{API}/attempts/{f['ref']}/submit", headers=h).json()["passed"] is False
    r = client.post(f"{API}/attempts", json={"kind": "final"}, headers=h)
    assert r.status_code == 429


# ---- certificate and supervisor view ------------------------------------------------------------------------

def certified(client, clock, user="trainee.demo"):
    h = headers(user)
    watch_all(client, h, clock)
    pass_practice(client) if user == "trainee.demo" else None
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    answers_for(client, h, check)
    client.post(f"{API}/attempts/{check['ref']}/submit", headers=h)
    final = client.post(f"{API}/attempts", json={"kind": "final"}, headers=h).json()
    answers_for(client, h, final, wrong_count=1)
    r = client.post(f"{API}/attempts/{final['ref']}/submit", headers=h).json()
    return h, r


def test_passing_everything_issues_one_verifiable_certificate(client, clock):
    h, final = certified(client, clock)
    assert final["passed"] and final["score"] == 95
    me = client.get(f"{API}/me", headers=h).json()
    cert = me["certificate"]
    assert cert and cert["code"].startswith("BPS-") and me["current"] == "certificate"
    ok = client.get(f"{API}/certificate/verify/{cert['code']}", headers=h).json()
    assert ok["valid"] and ok["name"] == "Tara Trainee" and ok["score"] == 95
    assert client.get(f"{API}/certificate/verify/BPS-NOPE0000", headers=h).json() == {"valid": False}


def test_a_failed_final_never_issues_a_certificate(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    pass_practice(client)
    check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
    answers_for(client, h, check)
    client.post(f"{API}/attempts/{check['ref']}/submit", headers=h)
    final = client.post(f"{API}/attempts", json={"kind": "final"}, headers=h).json()
    answers_for(client, h, final, wrong_count=5)
    assert client.post(f"{API}/attempts/{final['ref']}/submit", headers=h).json()["passed"] is False
    assert client.get(f"{API}/me", headers=h).json()["certificate"] is None


def test_supervisor_sees_everyone_and_trainees_cannot(client, clock):
    certified(client, clock)
    sup = headers("supervisor.demo")
    t = client.get(f"{API}/team", headers=sup).json()
    row = next(r for r in t["rows"] if r["username"] == "trainee.demo")
    assert row["certified"] and row["status"] == "Certified" and row["final_best"] == 95
    assert t["funnel"][0]["count"] >= 1 and t["certificates"] >= 1 and t["pass_mark"] == 80
    assert any(s["stage"] == "Renew" for s in t["stages"])
    assert [c["title"] for c in t["chapters_reached"]][0] == "Welcome"
    assert client.get(f"{API}/team", headers=headers("trainee.demo")).status_code == 403
    assert client.get(f"{API}/team.csv", headers=headers("trainee.demo")).status_code == 403
    d = client.get(f"{API}/team/learner/trainee.demo", headers=sup).json()
    assert d["attempts"] and client.get(f"{API}/team/learner/nobody", headers=sup).status_code == 404


def test_most_missed_questions_surface_for_the_supervisor(client, clock):
    h = headers("trainee.demo")
    watch_all(client, h, clock)
    for _ in range(2):
        check = client.post(f"{API}/attempts", json={"kind": "check"}, headers=h).json()
        answers_for(client, h, check, wrong_count=3)
        client.post(f"{API}/attempts/{check['ref']}/submit", headers=h)
    t = client.get(f"{API}/team", headers=headers("supervisor.demo")).json()
    assert t["most_missed"] and t["most_missed"][0]["wrong_percent"] >= 50 and "right_answer" in t["most_missed"][0]


def test_csv_export_is_safe_to_open_in_a_spreadsheet(client, clock):
    with SessionLocal() as db:
        u = db.query(User).filter(User.username == "trainee.demo").one()
        original = u.display_name
        u.display_name = "=HYPERLINK(\"http://x\")"
        db.commit()
    try:
        body = client.get(f"{API}/team.csv", headers=headers("supervisor.demo")).text
        assert "'=HYPERLINK" in body and "\n=HYPERLINK" not in body
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.username == "trainee.demo").one().display_name = original
            db.commit()


def test_video_and_poster_are_served_with_range_support(client):
    h = headers("trainee.demo")
    r = client.get(f"{API}/video", headers={**h, "Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100 and r.headers["content-type"] == "video/mp4"
    assert client.get(f"{API}/poster", headers=h).headers["content-type"] == "image/jpeg"
    assert client.get(f"{API}/video").status_code == 401


def test_transcript_is_available(client):
    cues = client.get(f"{API}/transcript", headers=headers("trainee.demo")).json()["cues"]
    assert len(cues) > 100 and "Non-Automatic Renewal" in cues[0]["text"]


def test_every_story_has_a_film_that_is_served_to_signed_in_people_only(client):
    h = headers("trainee.demo")
    me = client.get(f"{API}/me", headers=h).json()
    films = me["course"]["films"]
    assert {f["id"] for f in films} == {"eleanor_ring", "priya_first_ring", "hartley_heirlooms"}
    for f in films:
        assert f["title"] and f["duration_seconds"] > 0 and "file" not in f and "poster" not in f
        assert client.get(f"{API}/films/{f['id']}", headers=h).headers["content-type"] == "video/mp4"
        assert client.get(f"{API}/films/{f['id']}/poster", headers=h).status_code == 200
        assert client.get(f"{API}/films/{f['id']}").status_code == 401
    # only films the course lists can be asked for, whatever the id looks like
    for bad in ("nope", "..%2F..%2Fmain", "course_vpp_nar"):
        assert client.get(f"{API}/films/{bad}", headers=h).status_code == 404
    # every story case has a film, and every film belongs to a story case
    assert {s["scenario_id"] for s in me["practice"]["stories"]} == {f["id"] for f in films}


def test_the_journey_lists_the_story_cases_without_their_care_scoring(client, clock):
    h = headers("trainee.demo")
    me = client.get("/api/academy/me", headers=h).json()
    stories = me["practice"]["stories"]
    assert {s["scenario_id"] for s in stories} == {"eleanor_ring", "priya_first_ring", "hartley_heirlooms"}
    for s in stories:
        assert s["who"] and s["headline"] and s["passed"] is False and s["best"] is None
        assert set(s) == {"scenario_id", "title", "passed", "best", "who", "headline"}  # nothing about care or moments
    # the stories are extra practice: none of them is needed to open the final or earn the certificate
    assert not {s["scenario_id"] for s in stories} & {r["scenario_id"] for r in me["practice"]["required"]}
