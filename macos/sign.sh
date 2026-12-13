#!/usr/bin/env bash
# sign.sh — sign "Screen Annotator Pro.app", inside out.
#
#   bash macos/sign.sh "dist/Screen Annotator Pro.app"
#
#   SIGN_IDENTITY         "-" (ad-hoc, the default) or e.g.
#                         "Apple Distribution: Casultra (TEAMID)"
#   TEAM_ID               App Store builds: the team the provisioning profile is for
#   PROVISIONING_PROFILE  App Store builds: a Mac App Store distribution profile
#                         for com.casultra.screenannotatorpro
#
# Order matters: every library and framework first, then the two helper
# programs with the "inherit" entitlements (they run inside the app's
# sandbox), then the app with its own. Never --deep: it would give the
# helpers the app's entitlements.
set -euo pipefail
APP="${1:?usage: sign.sh path/to/App.app}"
HERE="$(cd "$(dirname "$0")" && pwd)"
IDENTITY="${SIGN_IDENTITY:--}"
BUNDLE_ID=com.casultra.screenannotatorpro
INHERIT="$HERE/entitlements/inherit.plist"
ENTITLEMENTS="$HERE/entitlements/app.plist"

sign() { codesign --force --sign "$IDENTITY" --timestamp=none "$@"; }

if [[ -n "${PROVISIONING_PROFILE:-}" ]]; then
  : "${TEAM_ID:?TEAM_ID is needed with a provisioning profile}"
  cp "$PROVISIONING_PROFILE" "$APP/Contents/embedded.provisionprofile"
  ENTITLEMENTS="$(mktemp -t sap-entitlements).plist"
  cp "$HERE/entitlements/app.plist" "$ENTITLEMENTS"
  /usr/libexec/PlistBuddy \
      -c "Add :com.apple.application-identifier string $TEAM_ID.$BUNDLE_ID" \
      -c "Add :com.apple.developer.team-identifier string $TEAM_ID" \
      "$ENTITLEMENTS"
fi

# A link to nothing inside the bundle makes codesign fail with a bare
# "No such file or directory" — name it instead.
broken="$(find "$APP" -type l ! -exec test -e {} \; -print)"
if [[ -n "$broken" ]]; then
  echo "Broken links inside the app:" >&2; echo "$broken" >&2; exit 1
fi

echo "── signing as ${IDENTITY}"
# 1. Every Mach-O library inside: .dylib, .so and the frameworks' binaries.
MAIN="$APP/Contents/MacOS/ScreenAnnotatorPro"
while IFS= read -r -d '' f; do
  case "$f" in
    "$MAIN"|"$APP/Contents/MacOS/sap-helper"|"$APP/Contents/MacOS/ffmpeg") continue ;;
  esac
  if file -b "$f" | grep -q 'Mach-O'; then
    sign "$f"
  fi
done < <(find "$APP/Contents" -type f \( -perm -u+x -o -name '*.dylib' -o -name '*.so' \) -print0)

# 2. Framework bundles as a whole (their Info.plist and resources).
while IFS= read -r -d '' fw; do
  sign "$fw"
done < <(find "$APP/Contents" -type d -name '*.framework' -print0)

# 3. The programs the app starts: sandboxed, inheriting the app's sandbox.
for exe in sap-helper ffmpeg; do
  if [[ -f "$APP/Contents/MacOS/$exe" ]]; then
    sign --entitlements "$INHERIT" --identifier "$BUNDLE_ID.$exe" \
        "$APP/Contents/MacOS/$exe"
  fi
done

# 4. The app.
sign --entitlements "$ENTITLEMENTS" "$APP"

codesign --verify --strict --verbose=2 "$APP"
codesign -d --entitlements - "$APP" 2>/dev/null | head -40 || true
