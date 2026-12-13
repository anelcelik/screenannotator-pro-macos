# Screen Annotator Pro for Mac

> Draw on anything on your screen, hide what's private, read text off
> anything, and record it all to an MP4 with every mark in it. A menu-bar app
> for macOS 14 Sonoma and later, on Apple silicon.

This is the Mac edition of [Screen Annotator Pro](https://annotator.pro), the
Windows app on the Microsoft Store (`9NS87MQB29C7`, source in
[anelcelik/annotate](https://github.com/anelcelik/annotate)). The drawing
layer, the dock, every tool, Snip & Read, screenshots and the recording
panels are the same Python + Qt code; what talks to the operating system was
rewritten for macOS. It is meant for the Mac App Store, as a one-time
purchase ($4.99).

## What's different on a Mac

| | Windows | Mac |
|---|---|---|
| Lives in | the system tray | the menu bar (a pen icon), no Dock icon |
| Draw toggle | Ctrl+Shift+A | ⌃⇧A (all shortcuts can be changed) |
| Global shortcuts | RegisterHotKey | Carbon hot keys: no permission needed, sandbox-safe |
| The drawing layer | one window over every monitor | one window over the display you draw on (macOS gives each display its own Spaces); marks keep their place on the others |
| Above full-screen apps | — | yes: the layer and the dock join every Space |
| Screenshots | Qt grab, dock hidden for a moment | ScreenCaptureKit, the app's own windows left out |
| Recording | ffmpeg (x264 / Media Foundation) | **ScreenCaptureKit + VideoToolbox** in `sap-helper`: hardware H.264/HEVC, the Mac's sound and the microphone, and the dock never in the video — it stays where it is |
| Snip & Read, Find private info | Windows OCR | Apple's **Vision** text recognition, on the Mac, every language it reads |
| GIF / WebM / trim / export, webcam bubble | ffmpeg (GPL, with x264) | ffmpeg built **LGPL** (no x264 — H.264 from VideoToolbox), AVFoundation camera |
| Start at login | StartupTask | `SMAppService` (System Settings → Login Items) |
| Rating prompt | Store dialog | `SKStoreReviewController`, Apple's own |
| Ruler | screen pixels | points |

## Layout

```
app/                  the app (Python 3.12+, PySide6)
  annotate.py           everything visible: drawing layer, tools, dialogs, Guide
  dock_toolbar.py       the dock
  hotkeys.py            global shortcuts (Carbon on a Mac)
  platform_mac.py       window levels, click-through, activation, login item,
                        rating, sandbox bookmarks — AppKit through ctypes
  mac_helper.py         talks to sap-helper; MacRecorder
  ocr_mac.py            Snip & Read on Vision
  video_recorder.py     export/trim/GIF, cameras, settings for recording
  platform_win.py, ocr_win.py   the Windows versions, kept so one code base
                                still runs (and is tested) everywhere
  tests/                pytest, offscreen Qt — runs on Linux, Mac and Windows
helper/               sap-helper, a small Swift program (Swift Package):
                      ScreenCaptureKit screenshots + recording, Vision OCR,
                      microphones, permissions. JSON lines on stdin/stdout.
macos/
  ScreenAnnotatorPro.spec   PyInstaller → "Screen Annotator Pro.app"
  build.sh                  helper + icon + app + sign (ad-hoc or App Store)
  sign.sh                   inside-out signing with the sandbox entitlements
  entitlements/             app.plist (the app), inherit.plist (helper, ffmpeg)
  build-ffmpeg-mac.sh       the LGPL ffmpeg, every source pinned
  make_icns.py              the icon on Apple's grid
  package-appstore.sh       signed .pkg → App Store Connect
docs/
  APPSTORE.md           listing text, review notes, privacy answers, the
                        signing setup and the release steps
  PRIVACY.md            the privacy policy the listing links to
.github/workflows/macos.yml   builds and tests all of it on an Apple silicon runner
```

## Build it

On a Mac with Apple silicon and Xcode:

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install PySide6-Essentials==6.12.1 pytest
PYINSTALLER_COMPILE_BOOTLOADER=1 pip install --no-binary pyinstaller pyinstaller==6.22.3
brew install pkgconf autoconf automake libtool
bash macos/build-ffmpeg-mac.sh vendor      # once; ~10 minutes
PYTHON=python bash macos/build.sh          # → dist/Screen Annotator Pro.app
open "dist/Screen Annotator Pro.app"
```

Run from source instead (no sandbox):

```sh
(cd helper && swift build -c release)
cd app && python annotate.py
```

The first screenshot, Snip & Read or recording asks for **Screen & System
Audio Recording**; allow it in System Settings → Privacy & Security, then quit
and reopen the app.

Tests (any OS): `cd app && QT_QPA_PLATFORM=offscreen python -m pytest tests -q`.
The finished app checks itself too: `…/Contents/MacOS/ScreenAnnotatorPro --self-test`.

## Status

- CI on a GitHub Apple silicon runner (macOS 15), on every push
  (`.github/workflows/macos.yml`):
  - builds the LGPL ffmpeg, the Swift helper and the sandboxed `.app`
  - runs the test suite
  - drives the helper for real (`macos/smoke_helper.py`): a screenshot, text
    recognition, and two recordings, one with a pause and one with the Mac's
    sound
  - runs the finished app's `--self-test` inside the App Store sandbox
  - opens the app and keeps a screenshot of it running
  - checks what App Review checks: Info.plist, minimum macOS, sandboxing of
    every executable, no Homebrew links
- Not yet done: a run on a real Mac by a person, App Store signing
  certificates and the App Store Connect record — see
  [docs/APPSTORE.md](docs/APPSTORE.md).
- Intel Macs: not in 1.0 (arm64 only). A universal build needs a universal
  ffmpeg and PyInstaller `target_arch='universal2'`.

## License

© 2026 Casultra. All rights reserved. The source is public so you can see what
the app does with your screen; it is not an open-source license. Third-party
components keep their own licenses: see
[app/THIRD_PARTY_NOTICES.txt](app/THIRD_PARTY_NOTICES.txt) (Qt/PySide6 under
the LGPL v3; FFmpeg under the LGPL 2.1+, built by `macos/build-ffmpeg-mac.sh`).
