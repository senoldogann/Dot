#!/bin/zsh
# Build Dot Next in Release and install it on the owner's iPhone with devicectl (over the cable or the same Wi-Fi),
# signed for development with team 79DZ4AA4DW. Run from the repository on the Mac: `ios/Next/scripts/install_phone.sh`.
# Dot Next is not distributed through TestFlight. Installing over a build signed the same way keeps the app's saved Mac
# address and key; installing over a differently signed build drops them, and the phone must be paired again from
# Settings › Devices on the Mac.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
WORK="$(mktemp -d)"
DEVICE="$(xcrun devicectl list devices 2>/dev/null | awk '/available \(paired\)/ && !/simulated/ {for (i = 1; i <= NF; i++) if ($i ~ /^[0-9A-F]+-[0-9A-F]+$/) {print $i; exit}}')"
if [[ -z "$DEVICE" ]]; then
  echo "no paired iPhone is available: connect it by cable or put it on this Mac's Wi-Fi, unlocked" >&2
  exit 1
fi

cd "$ROOT/ios"
xcodegen generate --quiet
# One Xcode build at a time on this Mac (the UI tests take the same lock).
lockf /tmp/dotnext-xcode.lock xcodebuild -project Dot.xcodeproj -scheme DotNext -configuration Release \
  -destination 'generic/platform=iOS' -derivedDataPath "$WORK/dd" -allowProvisioningUpdates \
  CURRENT_PROJECT_VERSION="$(date +%Y%m%d%H%M)" APS_ENVIRONMENT=development build
xcrun devicectl device install app --device "$DEVICE" "$WORK/dd/Build/Products/Release-iphoneos/DotNext.app"
echo "installed Dot Next on $DEVICE"
rm -rf "$WORK"
