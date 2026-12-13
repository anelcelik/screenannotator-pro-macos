#!/usr/bin/env bash
# package-appstore.sh — the signed .pkg App Store Connect takes, and
# optionally the upload.
#
#   bash macos/package-appstore.sh "dist/Screen Annotator Pro.app" [--upload]
#
# The app must already be signed for the App Store (build.sh with
# SIGN_IDENTITY, TEAM_ID and PROVISIONING_PROFILE set).
#
#   INSTALLER_IDENTITY  "3rd Party Mac Developer Installer: Casultra (TEAMID)"
#   ASC_KEY_ID, ASC_ISSUER_ID, and the key file at
#   ~/.appstoreconnect/private_keys/AuthKey_$ASC_KEY_ID.p8   — for --upload
set -euo pipefail
APP="${1:?usage: package-appstore.sh path/to/App.app [--upload]}"
: "${INSTALLER_IDENTITY:?set INSTALLER_IDENTITY (3rd Party Mac Developer Installer: …)}"
PKG="dist/ScreenAnnotatorPro-$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist")-$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$APP/Contents/Info.plist").pkg"

test -f "$APP/Contents/embedded.provisionprofile" || {
  echo "No embedded.provisionprofile — sign the app for the App Store first." >&2; exit 1; }

productbuild --component "$APP" /Applications --sign "$INSTALLER_IDENTITY" "$PKG"
pkgutil --check-signature "$PKG"
echo "Package: $PKG"

if [[ "${2:-}" == "--upload" ]]; then
  : "${ASC_KEY_ID:?}" "${ASC_ISSUER_ID:?}"
  xcrun altool --validate-app -f "$PKG" -t macos --apiKey "$ASC_KEY_ID" --apiIssuer "$ASC_ISSUER_ID"
  xcrun altool --upload-app -f "$PKG" -t macos --apiKey "$ASC_KEY_ID" --apiIssuer "$ASC_ISSUER_ID"
fi
