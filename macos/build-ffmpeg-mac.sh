#!/usr/bin/env bash
# build-ffmpeg-mac.sh — a lean, LGPL ffmpeg with exactly what Screen Annotator
# Pro for Mac uses, built natively for Apple silicon (CI: macos-15).
#
#   brew install pkgconf autoconf automake libtool
#   bash macos/build-ffmpeg-mac.sh OUTDIR
#
# The Windows build includes x264, which is GPL — and GPL code can't go into
# an App Store app. Here H.264 comes from the Mac's own encoder (VideoToolbox)
# instead, so the result is LGPL 2.1+: no --enable-gpl, no --enable-nonfree,
# no --enable-version3. libvpx and Opus are BSD. Every source is pinned, the
# same versions as the Windows build. tests/test_ffmpeg_build.py checks the
# result has every part the app calls, and that it is not a GPL build.
#
# On a Mac, ffmpeg is NOT what records the screen (that's sap-helper, with
# ScreenCaptureKit). It makes GIFs, WebM and smaller MP4 exports, trims,
# previews a frame, mixes two sound tracks into one, and runs the webcam
# bubble (AVFoundation).
set -euo pipefail

mkdir -p "${1:?usage: build-ffmpeg-mac.sh OUTDIR}"
OUT="$(cd "$1" && pwd)"
WORK="${WORK:-$(mktemp -d)}"
PREFIX="$WORK/prefix"
JOBS="$(sysctl -n hw.ncpu)"
MIN_MACOS=14.0
export MACOSX_DEPLOYMENT_TARGET=$MIN_MACOS
ARCHFLAGS="-arch arm64 -mmacosx-version-min=$MIN_MACOS"

FFMPEG_VER=9.0.2
FFMPEG_SHA256=8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e
VPX_TAG=v1.15.2
VPX_COMMIT=d168454ecd099805c675d4a98c66f4891373302a
OPUS_VER=1.5.2
OPUS_SHA256=65c1d2f78b9f2fb20082c38cbe47c951ad5839345876e46941612ee87f9a7ce1

mkdir -p "$PREFIX" "$WORK/src"
cd "$WORK/src"
# Only what we built: nothing from Homebrew may end up linked in.
export PKG_CONFIG_PATH="$PREFIX/lib/pkgconfig" PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig"

fetch() {   # url sha256 file
  curl -fsSL --retry 3 -o "$3" "$1"
  echo "$2  $3" | shasum -a 256 -c -
}

git_at() {  # url commit dir [branch/tag]
  git clone --quiet ${4:+--branch "$4"} --depth 50 "$1" "$3"
  git -C "$3" checkout --quiet "$2"
  test "$(git -C "$3" rev-parse HEAD)" = "$2"
}

echo "── libvpx (VP9 encoder, for WebM export)"
git_at https://github.com/webmproject/libvpx.git "$VPX_COMMIT" libvpx "$VPX_TAG"
( cd libvpx
  ./configure --target=arm64-darwin23-gcc --prefix="$PREFIX" \
      --enable-static --disable-shared --disable-examples --disable-tools \
      --disable-docs --disable-unit-tests --disable-vp8 --disable-vp9-decoder \
      --extra-cflags="-mmacosx-version-min=$MIN_MACOS"
  make -j"$JOBS" && make install )

echo "── opus (audio for WebM export)"
fetch "https://downloads.xiph.org/releases/opus/opus-$OPUS_VER.tar.gz" "$OPUS_SHA256" opus.tar.gz
tar xf opus.tar.gz
( cd "opus-$OPUS_VER"
  CFLAGS="-O2 $ARCHFLAGS" LDFLAGS="$ARCHFLAGS" \
  ./configure --prefix="$PREFIX" --enable-static --disable-shared \
      --disable-doc --disable-extra-programs --disable-deep-plc --disable-dred \
      --disable-osce
  make -j"$JOBS" && make install )

echo "── ffmpeg $FFMPEG_VER (LGPL)"
fetch "https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VER.tar.xz" "$FFMPEG_SHA256" ffmpeg.tar.xz
tar xf ffmpeg.tar.xz
list() { local IFS=,; echo "$*"; }

# What the app runs on a Mac, and why:
#   export           gif (fps, scale, split, palettegen, paletteuse),
#                    webm (libvpx-vp9 + libopus), mp4 (h264_videotoolbox + aac)
#   trim / preview   decode h264/hevc/aac, re-encode; one frame as png
#   two sound tracks amix → aac, picture stream-copied
#   webcam bubble    avfoundation → scale/crop/fps → bgra on a pipe
#   tests on CI      lavfi test sources
( cd "ffmpeg-$FFMPEG_VER"
  ./configure \
      --prefix="$WORK/ffmpeg-install" --arch=arm64 --cc=clang \
      --pkg-config=pkg-config --pkg-config-flags=--static \
      --extra-cflags="$ARCHFLAGS -I$PREFIX/include" \
      --extra-ldflags="$ARCHFLAGS -L$PREFIX/lib" \
      --enable-libvpx --enable-libopus \
      --disable-autodetect --enable-zlib --enable-pthreads \
      --enable-videotoolbox --enable-audiotoolbox --enable-avfoundation \
      --disable-everything --disable-doc --disable-debug --disable-network \
      --disable-ffplay --disable-ffprobe \
      --enable-protocol=$(list file pipe) \
      --enable-indev=$(list avfoundation lavfi) \
      --enable-demuxer=$(list rawvideo mov matroska concat wav gif image2 image2pipe mjpeg h264 hevc aac) \
      --enable-muxer=$(list mp4 mov webm matroska gif image2 image2pipe rawvideo wav null) \
      --enable-encoder=$(list h264_videotoolbox libvpx_vp9 libopus aac gif png rawvideo pcm_s16le wrapped_avframe) \
      --enable-decoder=$(list h264 hevc aac pcm_s16le pcm_f32le png rawvideo vp9 opus gif mjpeg wrapped_avframe) \
      --enable-parser=$(list h264 hevc aac png vp9 opus mjpeg) \
      --enable-bsf=$(list vp9_superframe aac_adtstoasc h264_mp4toannexb hevc_mp4toannexb extract_extradata null) \
      --enable-filter=$(list hwdownload hwupload format scale fps \
          split crop palettegen paletteuse amix adelay atrim aresample asetpts \
          setpts null anull aformat trim hflip vflip transpose pad copy \
          testsrc testsrc2 color sine anullsrc concat)
  make -j"$JOBS"
  strip ffmpeg
  cp ffmpeg "$OUT/ffmpeg"
  cp COPYING.LGPLv2.1 "$OUT/ffmpeg-LICENSE.txt" )

# The configure line is the evidence: no GPL parts.
if "$OUT/ffmpeg" -hide_banner -buildconf | grep -E -- '--enable-(gpl|nonfree|libx264)'; then
  echo "This ffmpeg is not LGPL — refusing to ship it in an App Store app." >&2
  exit 1
fi
if otool -L "$OUT/ffmpeg" | grep -E '/opt/homebrew|/usr/local'; then
  echo "ffmpeg links a library from outside the system — it would not run on users' Macs." >&2
  exit 1
fi

cat > "$OUT/ffmpeg-README.txt" <<README
ffmpeg in Screen Annotator Pro for Mac
======================================

FFmpeg $FFMPEG_VER, built from source for this app with only the parts it
uses. License: GNU Lesser General Public License v2.1 or later — no GPL or
non-free parts (H.264 is encoded by macOS's own VideoToolbox, not x264).

It is a separate program inside the app (Contents/MacOS/ffmpeg) that the app
runs; you can replace it with your own build of the same sources.

Corresponding source:
  FFmpeg  https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VER.tar.xz  (sha256 $FFMPEG_SHA256)  (LGPL 2.1+)
  libvpx  https://github.com/webmproject/libvpx  $VPX_TAG ($VPX_COMMIT)  (BSD)
  Opus    https://downloads.xiph.org/releases/opus/opus-$OPUS_VER.tar.gz  (BSD)
  Build script: macos/build-ffmpeg-mac.sh in
  https://github.com/anelcelik/screenannotator-pro-macos — the exact configure
  line is printed by "ffmpeg -buildconf".
README
ls -la "$OUT"
"$OUT/ffmpeg" -hide_banner -version | head -1
