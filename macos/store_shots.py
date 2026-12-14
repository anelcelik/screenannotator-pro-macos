"""App Store screenshots, taken on a real Mac (the CI runner): the app run from
source, sample content in a real window (store_backdrop.py), the app's own
marks and features on top, the whole screen captured with `screencapture`.

    SCREEN_ANNOTATOR_HELPER=… python macos/store_shots.py      # → store-shots/*.png

Nothing here ships in the app. Scenes:
  1 draw     marks on a slide, the dock in drawing mode
  2 private  Find private info, for real: the helper reads the screen and the
             app blurs what it found
  3 record   a real recording running, the marks in it
  4 saved    the bar a finished recording leaves
  5 board    the whiteboard
"""
import json
import math
import os
import select
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_DIR = HERE.parent / "app"
OUT = Path(os.environ.get("SAP_SHOTS_OUT", "store-shots")).resolve()
OUT.mkdir(parents=True, exist_ok=True)

# A fresh profile: no first-run dialogs, no countdown, no hover hints.
home = Path(tempfile.mkdtemp(prefix="sap-shots-"))
cfg = home / "Library" / "Application Support" / "ScreenAnnotatorPro"
cfg.mkdir(parents=True)
(cfg / "settings.json").write_text(json.dumps({
    "mac_permission_asked": True, "tips_done": True, "rec_countdown": False,
    "show_hints": False, "theme": "light", "start_on_boot": False}))
os.environ["HOME"] = str(home)
sys.path[:0] = [str(APP_DIR), str(HERE)]
sys.argv = [str(APP_DIR / "annotate.py")]
os.chdir(APP_DIR)

from PySide6.QtCore import QEventLoop, QPoint, QPointF, QRectF, QTimer  # noqa: E402
from PySide6.QtGui import QFontMetricsF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import annotate as A  # noqa: E402
import store_backdrop as B  # noqa: E402

RED, ORANGE, BLUE, GREEN = "#FF3B3B", "#FF9F0A", "#0A84FF", "#32D74B"
result = {"code": 1}
backdrop = {"proc": None}


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def overlay():
    return next(w for w in QApplication.topLevelWidgets() if isinstance(w, A.AnnotationOverlay))


def show_backdrop(scene, title):
    """The sample in a real window filling the screen under the menu bar;
    returns its content's global origin and size."""
    close_backdrop()
    ag = QApplication.primaryScreen().availableGeometry()
    title_bar = 28
    proc = subprocess.Popen(
        [sys.executable, str(HERE / "store_backdrop.py"), "--show", scene, title,
         str(ag.x()), str(ag.y() + title_bar), str(ag.width()), str(ag.height() - title_bar)],
        stdout=subprocess.PIPE, text=True)
    backdrop["proc"] = proc
    for _ in range(400):                     # up to 20 s, the app's loop kept running
        QApplication.processEvents()
        if select.select([proc.stdout], [], [], 0.05)[0]:
            line = proc.stdout.readline().split()
            if line and line[0] == "READY":
                x, y, w, h = map(int, line[1:5])
                print(f"  backdrop {scene}: {x},{y} {w}x{h}", flush=True)
                wait(500)
                return x, y, w, h
    raise RuntimeError("the sample window didn't open")


def close_backdrop():
    proc = backdrop["proc"]
    if proc is not None and proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)
    backdrop["proc"] = None


def shot(name):
    wait(900)
    path = OUT / f"{name}.png"
    if sys.platform != "darwin":             # a dry run elsewhere: the steps only
        print(f"  (dry run) {name}: {len(overlay().canvas._shapes)} marks", flush=True)
        return
    subprocess.run(["screencapture", "-x", str(path)], check=True)
    print(f"  shot {path.name}", flush=True)


def clear(ov):
    if ov.canvas.board is not None:
        ov.leave_board()
    ov.canvas._shapes = []
    ov.canvas.update()


def slide_marks(ov, origin, full=True):
    x0, y0, w, h = origin
    cv = ov.canvas
    L = B.slide_layout(w, h)
    u = L["u"]

    def g(x, y):
        return QPointF(cv.mapFromGlobal(QPoint(round(x0 + x), round(y0 + y))))

    sep = L["bars"][5]
    marks = [
        A.CircleShape(g(sep.left() - 34 * u, sep.top() - 62 * u),
                      g(sep.right() + 34 * u, sep.top() + 74 * u), RED, max(3, round(5 * u))),
        A.ArrowShape(g(L["bullets"][0].left() - 64 * u, L["bullets"][0].top() + 22 * u),
                     g(sep.right() + 40 * u, sep.top() + 10 * u), RED, max(3, round(5 * u)),
                     bend=0.18),
    ]
    if full:
        fm = QFontMetricsF(B._font(30 * u, B.QFont.Weight.DemiBold))
        b1 = L["bullets"][1]
        marks.append(A.HighlightShape(g(b1.left() - 6 * u, b1.top() - 2 * u),
                                      g(b1.left() + fm.horizontalAdvance("Churn down to 2.1 %") + 6 * u,
                                        b1.top() + 40 * u)))
        for i, b in enumerate(L["bullets"]):
            marks.append(A.StepShape(g(b.left() - 34 * u, b.top() + 21 * u), i + 1, BLUE, 22))
        t = L["title"]
        fm_t = QFontMetricsF(B._font(54 * u, B.QFont.Weight.Bold))
        pen = A.PenShape(ORANGE, max(3, round(6 * u)))
        x_end = t.left() + fm_t.horizontalAdvance("Q3 product review")
        n = 40
        pen.pts = [g(t.left() + (x_end - t.left()) * i / n,
                     t.bottom() + 4 * u + math.sin(i / n * math.pi * 6) * 4 * u) for i in range(n + 1)]
        marks.append(pen)
        jul = L["bars"][3]
        marks.append(A.TextShape(g(jul.left() - 10 * u, sep.top() - 150 * u),
                                 "Best month since launch!", RED, 26, box=True))
    cv.add_marks(marks)
    ov.sync_window()


def board_marks(ov):
    cv = ov.canvas
    g0 = QApplication.primaryScreen().geometry()
    cx, cy = g0.center().x(), g0.center().y() - 40

    def g(x, y):
        return QPointF(cv.mapFromGlobal(QPoint(round(cx + x), round(cy + y))))

    marks, step = [], 300
    for i, word in enumerate(("Idea", "Build", "Ship")):
        x = (i - 1) * step
        marks.append(A.RectShape(g(x - 100, -55), g(x + 100, 55), [BLUE, ORANGE, GREEN][i], 5))
        marks.append(A.TextShape(g(x - 45, -24), word, "#1C1C1E", 30))
        if i < 2:
            marks.append(A.ArrowShape(g(x + 110, 0), g(x + step - 110, 0), "#1C1C1E", 5))
        marks.append(A.StepShape(g(x - 100, -55), i + 1, RED, 22))
    marks.append(A.TextShape(g(-330, 120), "Launch plan: one week per step", RED, 28))
    cv.add_marks(marks)
    ov.sync_window()


def scenes():
    try:
        ov = overlay()
        ov._wanted = True
        ov.toolbar.set_chrome_visible(True)
        print("scene 1: draw", flush=True)
        origin = show_backdrop("slide", "Q3 product review.pdf")
        ov.set_passthrough(False)
        ov.toolbar._activate("pen")
        slide_marks(ov, origin)
        shot("1-draw")

        print("scene 2: private", flush=True)
        clear(ov)
        show_backdrop("mail", "Re: Invoice 2026-118")
        ov.set_passthrough(False)
        ov.toolbar._activate("blur")
        ov.auto_redact()
        for _ in range(60):
            wait(250)
            if getattr(ov, "_scan", None) is None and ov.canvas._shapes:
                break
        print(f"  found and blurred: {len(ov.canvas._shapes)}", flush=True)
        shot("2-private")

        if sys.platform == "darwin":          # recording goes through the Mac's helper
            print("scene 3: record", flush=True)
            clear(ov)
            origin = show_backdrop("slide", "Q3 product review.pdf")
            ov.toolbar._activate("arrow")
            slide_marks(ov, origin, full=False)
            ov.set_passthrough(True)
            rc = ov.recording
            rc.start()
            wait(4000)
            print(f"  recording: {rc.active}", flush=True)
            shot("3-record")
            rc.stop()
            wait(6000)
            shot("4-saved")

        print("scene 5: board", flush=True)
        clear(ov)
        close_backdrop()
        ov.cycle_board()
        wait(600)
        ov.toolbar._activate("pen")
        board_marks(ov)
        shot("5-board")
        result["code"] = 0
    except Exception:
        traceback.print_exc()
    finally:
        close_backdrop()
        QApplication.quit()


_exec = QApplication.exec


def _run(*_):
    QTimer.singleShot(3000, scenes)
    return _exec()


QApplication.exec = _run
try:
    A.main()
except SystemExit:
    pass
print("shots:", sorted(p.name for p in OUT.glob("*.png")))
sys.exit(result["code"])
