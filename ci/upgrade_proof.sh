#!/usr/bin/env bash
# Upgrade-survival proof: install the OLD signed release, create data, install the NEW signed
# release over it, check the data survived. Manual, emulator only. Never substitutes a rebuilt APK.
set -euo pipefail
: "${OLD_TAG:?}" "${NEW_TAG:?}" "${GH_TOKEN:?}" "${GITHUB_REPOSITORY:?}"
REHEARSAL="${REHEARSAL:-false}"
mkdir -p ci/shots /tmp/old /tmp/new
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
dl() { # tag dir: download the release APK and check it against GitHub's own digest
  gh release download "$1" --repo "$GITHUB_REPOSITORY" --dir "$2" --pattern '*.apk' --clobber
  apk=$(ls "$2"/*.apk | head -1)
  want=$(gh api "repos/$GITHUB_REPOSITORY/releases/tags/$1" --jq '.assets[]|select(.name|endswith(".apk"))|.digest' | head -1 | sed 's/^sha256://')
  got=$(sha256sum "$apk" | cut -d' ' -f1)
  [ -n "$want" ] && [ "$want" = "$got" ] || { echo "digest mismatch for $1 ($want vs $got)"; exit 1; }
  echo "$apk"
}
OLD_APK=$(dl "$OLD_TAG" /tmp/old); NEW_APK=$(dl "$NEW_TAG" /tmp/new)
BT=$(find "$ANDROID_HOME/build-tools" -mindepth 1 -maxdepth 1 | sort -V | tail -1)
info() { "$BT/aapt" dump badging "$1" | sed -n "s/^package: name='\([^']*\)' versionCode='\([^']*\)' versionName='\([^']*\)'.*/\1 \2 \3/p"; }
read -r PKG OLD_VC OLD_VN < <(info "$OLD_APK"); read -r PKG2 NEW_VC NEW_VN < <(info "$NEW_APK")
[ "$PKG" = "$PKG2" ] || { echo "package differs: $PKG vs $PKG2"; exit 1; }
cert() { "$BT/apksigner" verify --print-certs "$1" | sed -n 's/^Signer #1 certificate SHA-256 digest: //p'; }
[ "$(cert "$OLD_APK")" = "$(cert "$NEW_APK")" ] || { echo "signer differs between old and new APK"; exit 1; }
MODE=UPGRADE
if [ "$OLD_VC" = "$NEW_VC" ] || [ "$OLD_VN" = "$NEW_VN" ]; then
  if [ "$REHEARSAL" = true ]; then MODE=REHEARSAL; else
    echo "Refusing: old and new are the same version ($OLD_VN / $NEW_VN). A same-version install is not an upgrade test."; exit 1; fi
elif [ "$NEW_VC" -lt "$OLD_VC" ]; then echo "new versionCode is lower than old"; exit 1; fi
echo "$MODE $PKG $OLD_VN($OLD_VC) -> $NEW_VN($NEW_VC)" | tee ci/shots/00-versions.txt
adb install "$OLD_APK"
export PKG MODE
python3 ci/upgrade_proof.py seed
adb install -r "$NEW_APK"
python3 ci/upgrade_proof.py check
{ echo "### $MODE passed: $PKG $OLD_VN to $NEW_VN"; if [ "$MODE" = REHEARSAL ]; then echo "Same version reinstalled: this only rehearses the script. It is NOT an upgrade proof."; fi; } >> "$SUMMARY"
