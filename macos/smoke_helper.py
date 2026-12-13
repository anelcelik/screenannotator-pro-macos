"""Drive sap-helper for real on a Mac: a screenshot, text recognition and a
short recording — what the unit tests can't reach. CI runs it on the macOS
runner, which has the Screen Recording permission.

    SCREEN_ANNOTATOR_HELPER=… SCREEN_ANNOTATOR_FFMPEG=… python macos/smoke_helper.py

Exit code 0 = every check passed. Writes what it made to ./smoke/ (kept as a
CI artifact: a screenshot PNG and the recording).
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HELPER = os.environ["SCREEN_ANNOTATOR_HELPER"]
FFMPEG = os.environ.get("SCREEN_ANNOTATOR_FFMPEG", "ffmpeg")
OUT = Path("smoke").resolve()
OUT.mkdir(exist_ok=True)

proc = subprocess.Popen([HELPER, "serve"], stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE, text=True, bufsize=1)
replies: dict = {}
events: list = []
lock = threading.Condition()


def reader():
    for line in proc.stdout:
        msg = json.loads(line)
        with lock:
            if "event" in msg:
                events.append(msg)
                print("  event:", msg)
            else:
                replies[msg.get("id")] = msg
            lock.notify_all()


threading.Thread(target=reader, daemon=True).start()
_next = [0]


def call(cmd, timeout=60, **args):
    _next[0] += 1
    n = _next[0]
    proc.stdin.write(json.dumps({"id": n, "cmd": cmd, **args}) + "\n")
    proc.stdin.flush()
    deadline = time.monotonic() + timeout
    with lock:
        while n not in replies:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(cmd)
            lock.wait(left)
        reply = replies.pop(n)
    if not reply.get("ok", False):
        raise RuntimeError(f"{cmd}: {reply}")
    return reply


results = []


def check(name, fn):
    try:
        detail = fn()
        results.append((True, name, detail))
        print(f"ok    {name}: {detail}")
    except Exception as e:                       # noqa: BLE001 — report, go on
        results.append((False, name, repr(e)))
        print(f"FAIL  {name}: {e!r}")


def ffprobe(path):
    out = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)],
                         capture_output=True, text=True, timeout=60).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    seconds = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
    return seconds, out


def display():
    d = call("displays")["displays"][0]
    return {k: int(v) if k in "xywh" else v for k, v in d.items()}


def shot():
    d = display()
    raw = OUT / "shot.raw"
    r = call("shot", rect=[d["x"], d["y"], min(d["w"], 600), min(d["h"], 400)],
             out=str(raw), exclude_pid=os.getpid(), keep_titles=[])
    size = raw.stat().st_size
    assert size >= r["bytes_per_row"] * r["height"], size
    # As a PNG for people to look at (ffmpeg reads raw BGRA).
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
                    "-pix_fmt", "bgra", "-s", f"{r['width']}x{r['height']}",
                    "-i", str(raw), "-frames:v", "1", str(OUT / "shot.png")], check=True)
    return {k: r[k] for k in ("width", "height", "bytes_per_row", "scale")}


def ocr():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
    QGuiApplication.instance() or QGuiApplication([])
    img = QImage(640, 120, QImage.Format.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setPen(QColor("black"))
    p.setFont(QFont("Helvetica", 48))
    p.drawText(20, 80, "Self test 2026")
    p.end()
    png = OUT / "text.png"
    assert img.save(str(png))
    lines = call("ocr", path=str(png))["lines"]
    text = " ".join(line["text"] for line in lines)
    assert "2026" in text, text
    words = [w["text"] for line in lines for w in line["words"]]
    assert "2026" in words, words
    return text


def record(system_audio):
    def run():
        d = display()
        path = OUT / f"rec-{'sound' if system_audio else 'silent'}.mp4"
        r = call("rec_start", rect=[d["x"], d["y"], min(d["w"], 800), min(d["h"], 600)],
                 out=str(path), fps=30, quality="balanced", cursor=True,
                 system_audio=system_audio, mic=False,
                 exclude_pid=os.getpid(), keep_titles=[])
        time.sleep(1.5)
        call("rec_pause")
        time.sleep(1.0)                  # not in the file
        call("rec_resume")
        time.sleep(1.5)
        s = call("rec_stop", timeout=60)
        seconds, banner = ffprobe(path)
        assert path.stat().st_size > 1000, path.stat().st_size
        assert 2.0 <= seconds <= 4.5, (seconds, banner[-800:])   # 3 s recorded, 1 s paused
        assert "Video: h264" in banner or "Video: hevc" in banner, banner[-800:]
        if system_audio:
            assert "Audio: aac" in banner, banner[-800:]
        return {"start": {k: r[k] for k in ("width", "height", "codec")},
                "stop": {k: s.get(k) for k in ("duration", "frames", "audio_tracks")},
                "probed_seconds": seconds}
    return run


check("hello", lambda: call("hello"))
check("permissions", lambda: call("permissions"))
check("displays", lambda: call("displays")["displays"])
check("windows", lambda: len(call("windows", exclude_pid=os.getpid())["windows"]))
check("screenshot", shot)
check("text recognition", ocr)
check("recording (picture only, with a pause)", record(False))
check("recording (with the Mac's sound)", record(True))
check("cancel deletes the file", lambda: (
    call("rec_start", rect=[0, 0, 320, 240], out=str(OUT / "cancel.mp4"), fps=15,
         quality="small", system_audio=False, mic=False, exclude_pid=os.getpid()),
    time.sleep(1), call("rec_cancel"),
    not (OUT / "cancel.mp4").exists() or (_ for _ in ()).throw(AssertionError("file left")))[-1])

try:
    call("quit", timeout=5)
except Exception:
    pass
proc.stdin.close()
proc.wait(timeout=10)
if any(e.get("event") == "rec_error" for e in events):
    results.append((False, "no rec_error events", str(events)))
print()
failed = [name for ok, name, _ in results if not ok]
print("FAILED: " + ", ".join(failed) if failed else "all helper checks passed")
sys.exit(1 if failed else 0)
