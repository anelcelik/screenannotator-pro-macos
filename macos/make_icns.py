"""Render the app icon as a macOS .iconset (then `iconutil -c icns` it).

The artwork is the Windows app's (app/create_icons.py: the pen and the arrow
on the dark rounded square), placed on Apple's icon grid: the rounded square
fills 824 of 1024 pixels, centred, with a soft shadow below it, like every
other icon in the Dock and Launchpad.

    python macos/make_icns.py build/AppIcon.iconset
    iconutil -c icns build/AppIcon.iconset -o build/AppIcon.icns
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import create_icons  # noqa: E402

SIZES = [16, 32, 128, 256, 512]          # each also @2x


def render(px: int) -> QPixmap:
    """One icon, px × px, on Apple's grid."""
    pix = QPixmap(px, px)
    pix.fill(QColor(0, 0, 0, 0))
    body = round(px * 824 / 1024)
    off = (px - body) / 2
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if px >= 64:                           # a shadow reads only when large
        for i, alpha in enumerate((28, 18, 10)):
            grow = px * (0.004 + 0.006 * i)
            shadow = QPainterPath()
            shadow.addRoundedRect(QRectF(off - grow, off - grow + px * 0.012,
                                         body + 2 * grow, body + 2 * grow),
                                  body * 0.2 + grow, body * 0.2 + grow)
            p.fillPath(shadow, QColor(0, 0, 0, alpha))
    p.drawPixmap(round(off), round(off), create_icons.draw_square(body))
    p.end()
    return pix


def main(out: str) -> None:
    QApplication.instance() or QApplication(sys.argv)
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        render(size).save(str(folder / f"icon_{size}x{size}.png"), "PNG")
        render(size * 2).save(str(folder / f"icon_{size}x{size}@2x.png"), "PNG")
    # The App Store listing and the README use the big one.
    render(1024).save(str(folder.parent / "AppIcon-1024.png"), "PNG")
    print(f"iconset: {folder}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "build/AppIcon.iconset")
