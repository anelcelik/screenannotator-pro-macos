#!/usr/bin/env bash
# build.sh — build "Screen Annotator Pro.app" on a Mac (Apple silicon).
#
#   bash macos/build.sh                 # ad-hoc signed, runs on this Mac
#   SIGN_IDENTITY="Apple Distribution: …" TEAM_ID=… \
#   PROVISIONING_PROFILE=path.provisionprofile bash macos/build.sh
#                                        # signed for the App Store
#
# Needs: Xcode (or its command line tools), Python 3.12+ with
#   pip install -r app/requirements-mac.txt
# and vendor/ffmpeg from macos/build-ffmpeg-mac.sh (optional: without it the
# app still records, but GIF/WebM/trim/export and the webcam bubble are off).
#
# Result: dist/Screen Annotator Pro.app
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-python3}"
APP="dist/Screen Annotator Pro.app"

echo "── sap-helper (Swift: ScreenCaptureKit, Vision, the microphone)"
( cd helper && swift build -c release --arch arm64 )
HELPER="$(cd helper && swift build -c release --arch arm64 --show-bin-path)/sap-helper"
"$HELPER" --version

echo "── icon"
mkdir -p build
"$PY" macos/make_icns.py build/AppIcon.iconset
iconutil -c icns build/AppIcon.iconset -o build/AppIcon.icns

echo "── PyInstaller"
rm -rf "$APP" dist/ScreenAnnotatorPro
"$PY" -m PyInstaller --noconfirm --clean --distpath dist --workpath build/pyinstaller \
    macos/ScreenAnnotatorPro.spec

echo "── helpers into Contents/MacOS"
cp "$HELPER" "$APP/Contents/MacOS/sap-helper"
if [[ -x vendor/ffmpeg ]]; then
  cp vendor/ffmpeg "$APP/Contents/MacOS/ffmpeg"
else
  echo "   (no vendor/ffmpeg — exports and the webcam bubble will be unavailable)"
fi

bash macos/sign.sh "$APP"

echo "── done"
du -sh "$APP"
/usr/libexec/PlistBuddy -c "Print :CFBundleShortVersionString" -c "Print :CFBundleVersion" \
    "$APP/Contents/Info.plist"
