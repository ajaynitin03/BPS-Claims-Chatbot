"""Builds one story film for the Academy from a spec: python build_film.py specs/eleanor.json out_dir

Plays the timed page in a headless browser (real time), records it, adds a generated pad, writes <id>.mp4 and
<id>_poster.jpg. Needs: playwright (chromium), ffmpeg, numpy. There is no voice track; captions carry the words.
"""
import http.server, json, pathlib, shutil, socketserver, subprocess, sys, tempfile, threading
from playwright.sync_api import sync_playwright
import music

HERE = pathlib.Path(__file__).parent


def build(spec_path: str, out_dir: str) -> None:
    spec = json.load(open(spec_path))
    out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"film_{spec['id']}_"))
    shutil.copy(HERE / "film.html", work / "film.html"); shutil.copy(spec_path, work / "spec.json")
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(work), **k)
    handler.log_message = lambda *a: None
    server = socketserver.TCPServer(("127.0.0.1", 0), handler); port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1280, "height": 720}, record_video_dir=str(work / "vid"), record_video_size={"width": 1280, "height": 720})
        pg = ctx.new_page(); pg.goto(f"http://127.0.0.1:{port}/film.html#spec.json")
        pg.wait_for_function("window.__ready === true")
        pg.wait_for_timeout(int(spec["duration"] * 1000))
        ctx.close(); b.close()
    server.shutdown()
    raw = sorted((work / "vid").glob("*.webm"))[-1]
    pad = work / "pad.wav"; music.pad([tuple(c) for c in spec["music"]["chords"]], spec["duration"] + 2, str(pad))
    mp4 = out / f"{spec['id']}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-i", str(pad), "-t", str(spec["duration"]), "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(mp4)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(spec["poster_at"]), "-i", str(mp4), "-frames:v", "1", "-q:v", "3",
                    str(out / f"{spec['id']}_poster.jpg")], check=True)
    shutil.rmtree(work, ignore_errors=True)
    print("wrote", mp4)


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
