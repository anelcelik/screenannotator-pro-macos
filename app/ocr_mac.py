"""
ocr_mac.py — Snip & Read on the text recognition built into macOS (Vision).

The same functions as ocr_win.py, so annotate.py calls whichever one this
platform has without caring which: available(), languages(),
default_language(), recognize() and recognize_words(). The work happens in
sap-helper (helper/Sources/sap-helper/OCR.swift); this side only hands it a
PNG of the snip and reads the lines back.

Vision runs offline, needs no download and picks the language by itself
(languages() is there for anyone who wants to force one).

Everything here is blocking: call it from a worker thread.
"""

from __future__ import annotations

import os
import platform
import tempfile

import mac_helper

IS_MAC = platform.system() == "Darwin"

ADD_LANGUAGE_HELP = ("Text recognition isn't available on this Mac. It needs "
                     "macOS 14 or later.")

_NO_SPACE_TAGS = ("zh", "ja", "yue")


class OcrUnavailable(RuntimeError):
    pass


def available() -> bool:
    return IS_MAC and mac_helper.available()


_languages: list[tuple[str, str]] | None = None


def languages() -> list[tuple[str, str]]:
    """(language tag, name) for every language Vision reads."""
    global _languages
    if _languages is None:
        _languages = []
        if available():
            try:
                tags = mac_helper.helper().call("ocr_languages", timeout=10).get("languages", [])
            except mac_helper.HelperError:
                tags = []
            from PySide6.QtCore import QLocale
            if tags:
                _languages.append(("", "Detect the language"))
            for tag in tags:
                name = QLocale(tag.replace("-", "_")).nativeLanguageName() or tag
                _languages.append((tag, name[:1].upper() + name[1:]))
    return list(_languages)


def default_language() -> str:
    """"" — Vision detects the language itself."""
    return ""


def _read(image, language_tag: str = "") -> dict:
    if not available():
        raise OcrUnavailable("Text recognition needs the Mac's screen helper, "
                             "which this build doesn't have.")
    fd, path = tempfile.mkstemp(prefix="sap-ocr-", suffix=".png")
    os.close(fd)
    try:
        if not image.save(path, "PNG"):
            raise OcrUnavailable("The snip couldn't be prepared for reading.")
        return mac_helper.helper().call(
            "ocr", timeout=60, path=path,
            languages=[language_tag] if language_tag else [])
    except mac_helper.HelperError as e:
        raise OcrUnavailable(str(e)) from None
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def recognize(image, language_tag: str = "") -> str:
    """Text in a QImage, line by line. Blocking — call from a worker thread."""
    reply = _read(image, language_tag)
    return "\n".join(line.get("text", "") for line in reply.get("lines", [])).strip()


def recognize_words(image, language_tag: str = "") -> list:
    """Every line as [(word, (x, y, w, h)), …], boxes in the image's pixels.
    Blocking — call from a worker thread."""
    reply = _read(image, language_tag)
    lines = []
    for line in reply.get("lines", []):
        words = [(w.get("text", ""), tuple(float(v) for v in w.get("box", (0, 0, 0, 0))))
                 for w in line.get("words", [])]
        if words:
            lines.append(words)
    return lines
