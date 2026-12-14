#!/usr/bin/env bash
# The Mac App Store signing files, made without a Mac (openssl + gh).
#
#   bash macos/signing-from-linux.sh csr
#       Two private keys + certificate requests (.csr): upload each .csr at
#       developer.apple.com → Certificates → + :
#         dist.csr       → "Apple Distribution"
#         installer.csr  → "Mac Installer Distribution"
#       and save what Apple gives back as dist.cer and installer.cer in the
#       same folder.
#
#   bash macos/signing-from-linux.sh p12
#       dist.cer + dist.key → dist.p12, installer.cer + installer.key →
#       installer.p12, one new random password (password.txt).
#
#   bash macos/signing-from-linux.sh secrets PROFILE TEAM_ID KEY_ID ISSUER_ID P8
#       Puts everything into this repo's GitHub Actions secrets (gh CLI):
#       the two .p12s, their password, the .provisionprofile, the team ID and
#       the App Store Connect API key.
#
# Everything stays in ~/.config/screenannotator-signing (only you can read
# it), never in the repo. Keep a backup of that folder: the private keys can't
# be downloaded again.
set -euo pipefail

DIR="${SAP_SIGNING_DIR:-$HOME/.config/screenannotator-signing}"
REPO="${SAP_REPO:-anelcelik/screenannotator-pro-macos}"
mkdir -p "$DIR"
chmod 700 "$DIR"
umask 077

case "${1:-}" in
  csr)
    for name in dist installer; do
      if [[ -e "$DIR/$name.key" ]]; then
        echo "$DIR/$name.key exists already — kept (delete it to start over)"
      else
        openssl genrsa -out "$DIR/$name.key" 2048 2>/dev/null
      fi
      openssl req -new -key "$DIR/$name.key" -out "$DIR/$name.csr" \
        -subj "/CN=Screen Annotator Pro ${name}/O=Casultra"
    done
    echo "Upload at https://developer.apple.com/account/resources/certificates/add :"
    echo "  Apple Distribution          ← $DIR/dist.csr       → save as $DIR/dist.cer"
    echo "  Mac Installer Distribution  ← $DIR/installer.csr  → save as $DIR/installer.cer"
    ;;

  p12)
    [[ -s "$DIR/password.txt" ]] || openssl rand -base64 24 | tr -d '\n' > "$DIR/password.txt"
    pw="$(cat "$DIR/password.txt")"
    for name in dist installer; do
      [[ -s "$DIR/$name.cer" ]] || { echo "missing $DIR/$name.cer" >&2; exit 1; }
      openssl x509 -inform DER -in "$DIR/$name.cer" -out "$DIR/$name.pem" 2>/dev/null \
        || cp "$DIR/$name.cer" "$DIR/$name.pem"        # already PEM
      # The certificate must belong to this key, or codesign finds no identity.
      [[ "$(openssl x509 -in "$DIR/$name.pem" -noout -pubkey | openssl sha256)" == \
         "$(openssl pkey -in "$DIR/$name.key" -pubout | openssl sha256)" ]] \
        || { echo "$name.cer wasn't made from $name.csr" >&2; exit 1; }
      # SHA-1/3DES: the encryption macOS's `security import` reads.
      openssl pkcs12 -export -inkey "$DIR/$name.key" -in "$DIR/$name.pem" \
        -name "$(openssl x509 -in "$DIR/$name.pem" -noout -subject -nameopt multiline \
                 | sed -n 's/^ *commonName *= *//p')" \
        -certpbe PBE-SHA1-3DES -keypbe PBE-SHA1-3DES -macalg sha1 \
        -passout "pass:$pw" -out "$DIR/$name.p12"
      echo "$DIR/$name.p12: $(openssl x509 -in "$DIR/$name.pem" -noout -subject -enddate | tr '\n' ' ')"
    done
    ;;

  secrets)
    [[ $# -eq 6 ]] || { sed -n '16,19p' "$0"; exit 2; }
    profile="$2" team="$3" key_id="$4" issuer="$5" p8="$6"
    for f in "$DIR/dist.p12" "$DIR/installer.p12" "$DIR/password.txt" "$profile" "$p8"; do
      [[ -s "$f" ]] || { echo "missing $f" >&2; exit 1; }
    done
    base64 -w0 "$DIR/dist.p12"      | gh secret set MAC_DIST_CERT_P12 -R "$REPO"
    base64 -w0 "$DIR/installer.p12" | gh secret set MAC_INSTALLER_CERT_P12 -R "$REPO"
    gh secret set MAC_CERT_PASSWORD -R "$REPO" < "$DIR/password.txt"
    base64 -w0 "$profile"           | gh secret set MAC_PROVISIONING_PROFILE -R "$REPO"
    printf %s "$team"               | gh secret set APPLE_TEAM_ID -R "$REPO"
    printf %s "$key_id"             | gh secret set ASC_KEY_ID -R "$REPO"
    printf %s "$issuer"             | gh secret set ASC_ISSUER_ID -R "$REPO"
    gh secret set ASC_KEY_P8 -R "$REPO" < "$p8"
    gh secret list -R "$REPO"
    ;;

  *)
    sed -n '2,24p' "$0"
    exit 2
    ;;
esac
