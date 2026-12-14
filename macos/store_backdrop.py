"""Sample content for the App Store screenshots: a slide and an email, drawn
with QPainter so the scenes are the same on every run (all names, numbers and
addresses are made up: example.com, the IBAN from the IBAN standard's own
example, the card number every payment test uses).

Used by macos/store_shots.py, which shows one of these in a window and puts
the real app's marks on top. Run alone to preview the content:

    python macos/store_backdrop.py slide out.png 1440 900
"""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen

INK, MUTED, RULE, ACCENT = "#1d1d1f", "#6e6e73", "#d2d2d7", "#0a84ff"
FONT = ".AppleSystemUIFont" if sys.platform == "darwin" else "Inter"


def _font(px, weight=QFont.Weight.Normal):
    f = QFont(FONT)
    f.setPixelSize(max(8, round(px)))
    f.setWeight(weight)
    return f


# ── layouts: named rectangles in the window's own coordinates ───────────────
# store_shots.py puts marks on these, so drawing and marks always agree.

def slide_layout(w, h):
    u = min(w / 1440, h / 860)
    m = 90 * u
    chart = QRectF(m, 230 * u, w * 0.52, h - 230 * u - 150 * u)
    bars = []
    n, gap = 6, chart.width() * 0.05
    bw = (chart.width() - gap * (n + 1)) / n
    values = [42, 48, 51, 57, 61, 84]
    for i, v in enumerate(values):
        bh = chart.height() * v / 100
        bars.append(QRectF(chart.left() + gap + i * (bw + gap), chart.bottom() - bh, bw, bh))
    bx = chart.right() + 90 * u
    bullets = [QRectF(bx, 270 * u + i * 110 * u, w - bx - m, 80 * u) for i in range(3)]
    return {"u": u, "title": QRectF(m, 70 * u, w - 2 * m, 80 * u),
            "subtitle": QRectF(m, 150 * u, w - 2 * m, 40 * u),
            "chart": chart, "bars": bars, "values": values, "bullets": bullets}


def mail_layout(w, h):
    u = min(w / 1440, h / 860)
    m = 70 * u
    side = QRectF(0, 0, 300 * u, h)
    x = side.right() + m
    line = 58 * u

    def row(i, width):
        return QRectF(x, 250 * u + i * line, width * u, 40 * u)
    return {"u": u, "side": side, "x": x,
            "subject": QRectF(x, 60 * u, w - x - m, 60 * u),
            "from": QRectF(x, 140 * u, w - x - m, 36 * u),
            "email": QRectF(x + 205 * u, 140 * u, 330 * u, 36 * u),
            "rows": [row(i, 1000) for i in range(8)],
            "phone": QRectF(x + 330 * u, 250 * u + 1 * line, 250 * u, 40 * u),
            "iban": QRectF(x + 255 * u, 250 * u + 3 * line, 420 * u, 40 * u),
            "card": QRectF(x + 300 * u, 250 * u + 4 * line, 330 * u, 40 * u),
            "key": QRectF(x + 140 * u, 250 * u + 6 * line, 470 * u, 40 * u)}


# ── painting ────────────────────────────────────────────────────────────────

def paint_slide(p: QPainter, w, h):
    L = slide_layout(w, h)
    u = L["u"]
    p.fillRect(QRectF(0, 0, w, h), QColor("#ffffff"))
    p.setPen(QColor(INK))
    p.setFont(_font(54 * u, QFont.Weight.Bold))
    p.drawText(L["title"], Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               "Q3 product review")
    p.setPen(QColor(MUTED))
    p.setFont(_font(24 * u))
    p.drawText(L["subtitle"], Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               "Monthly sign-ups, in thousands")
    c = L["chart"]
    p.setPen(QPen(QColor(RULE), max(1, 2 * u)))
    p.drawLine(c.bottomLeft(), c.bottomRight())
    months = ["Apr", "May", "Jun", "Jul", "Aug", "Sep"]
    for i, (bar, v) in enumerate(zip(L["bars"], L["values"])):
        p.fillRect(bar, QColor(ACCENT if i == 5 else "#9ecbff"))
        p.setPen(QColor(MUTED))
        p.setFont(_font(20 * u))
        p.drawText(QRectF(bar.left() - 20 * u, c.bottom() + 12 * u, bar.width() + 40 * u, 30 * u),
                   Qt.AlignmentFlag.AlignHCenter, months[i])
        p.setPen(QColor(INK))
        p.setFont(_font(20 * u, QFont.Weight.DemiBold))
        p.drawText(QRectF(bar.left() - 20 * u, bar.top() - 34 * u, bar.width() + 40 * u, 30 * u),
                   Qt.AlignmentFlag.AlignHCenter, f"{v}k")
    texts = [("Sign-ups up 38 %", "Best month since launch"),
             ("Churn down to 2.1 %", "Onboarding emails are working"),
             ("Team plans next", "Beta opens in October")]
    for r, (head, sub) in zip(L["bullets"], texts):
        p.setPen(QColor(INK))
        p.setFont(_font(30 * u, QFont.Weight.DemiBold))
        p.drawText(QRectF(r.left(), r.top(), r.width(), 40 * u), Qt.AlignmentFlag.AlignLeft, head)
        p.setPen(QColor(MUTED))
        p.setFont(_font(22 * u))
        p.drawText(QRectF(r.left(), r.top() + 42 * u, r.width(), 34 * u), Qt.AlignmentFlag.AlignLeft, sub)


def paint_mail(p: QPainter, w, h):
    L = mail_layout(w, h)
    u = L["u"]
    p.fillRect(QRectF(0, 0, w, h), QColor("#ffffff"))
    p.fillRect(L["side"], QColor("#f2f2f7"))
    p.setFont(_font(20 * u, QFont.Weight.DemiBold))
    p.setPen(QColor(MUTED))
    for i, name in enumerate(["Inbox", "Flagged", "Sent", "Drafts", "Archive"]):
        y = 70 * u + i * 52 * u
        if i == 0:
            p.fillRect(QRectF(16 * u, y - 10 * u, L["side"].width() - 32 * u, 46 * u), QColor("#dcdce1"))
        p.drawText(QRectF(40 * u, y, 220 * u, 30 * u), Qt.AlignmentFlag.AlignLeft, name)
    x = L["x"]
    p.setPen(QColor(INK))
    p.setFont(_font(34 * u, QFont.Weight.Bold))
    p.drawText(L["subject"], Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               "Re: Invoice 2026-118 for the workshop")
    p.setFont(_font(22 * u))
    p.setPen(QColor(MUTED))
    p.drawText(L["from"], Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               "From:  Jana Novak   jana.novak@example.com")
    p.setPen(QPen(QColor(RULE), max(1, 2 * u)))
    p.drawLine(QPointF(x, 205 * u), QPointF(w - 70 * u, 205 * u))
    body = [
        "Hi Tom,",
        "thanks for the call! You can reach me on +420 601 234 567 any time.",
        "",
        "Please pay the invoice to IBAN  CZ65 0800 0000 1920 0014 5399",
        "or with the card on file:  4111 1111 1111 1111   exp 09/29",
        "",
        "Test key:  sk_test_51Hx7RmK2eZvKYlo2CABC9876",
        "Best, Jana",
    ]
    p.setPen(QColor(INK))
    p.setFont(_font(24 * u))
    for r, text in zip(L["rows"], body):
        p.drawText(r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)


SCENES = {"slide": paint_slide, "mail": paint_mail}


def make_window(scene, title):
    from PySide6.QtWidgets import QWidget

    class Backdrop(QWidget):
        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            SCENES[scene](p, self.width(), self.height())
            p.end()

    win = Backdrop()
    win.setWindowTitle(title)
    return win


def show(scene, title, x, y, w, h):
    """A real macOS window with the sample in it, at x, y, w, h; prints where
    its content landed (global coordinates) for store_shots.py."""
    import os
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
    import platform_mac
    platform_mac.set_accessory()            # no Dock icon, no "Python" menu
    win = make_window(scene, title)
    win.setGeometry(x, y, w, h)
    win.show()

    def ready():
        o = win.mapToGlobal(win.rect().topLeft())
        print(f"READY {o.x()} {o.y()} {win.width()} {win.height()}", flush=True)
    QTimer.singleShot(1200, ready)
    sys.exit(app.exec())


if __name__ == "__main__" and sys.argv[1:2] == ["--show"]:
    show(sys.argv[2], sys.argv[3], *map(int, sys.argv[4:8]))
elif __name__ == "__main__":
    from PySide6.QtGui import QGuiApplication, QImage
    app = QGuiApplication(sys.argv[:1])
    scene, out = sys.argv[1], sys.argv[2]
    w, h = int(sys.argv[3]), int(sys.argv[4])
    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    SCENES[scene](p, w, h)
    p.end()
    img.save(out)
