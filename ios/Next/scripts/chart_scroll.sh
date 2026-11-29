#!/bin/bash
# The scroll cost of charts and a 3D page in the chat (`UITests/ChartScrollUITests.swift`): builds the debug app, scrolls
# the fixture chat with three chart cards, then with a three.js page beside them, then the plain chat, and prints the
# frame meter's line of each scroll (frames, hitches, frames over 16.7 ms, the longest frame, hitch ms per second, the
# main thread's waits). three.js is fetched once into the derived data folder (the test itself reaches nothing outside
# this Mac).
#   usage: chart_scroll.sh <booted simulator udid> <derived data folder>
set -euo pipefail
udid=$1
derived=$2
ios=$(cd "$(dirname "$0")/../.." && pwd)
three="$derived/three-0.160.0.min.js"
[ -s "$three" ] || curl -fsSL -o "$three" https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js
xcrun simctl uninstall "$udid" dev.dotagent.phone.next 2>/dev/null || true
while ! mkdir /tmp/dotnext-xcode.lock 2>/dev/null; do sleep 15; done
trap 'rmdir /tmp/dotnext-xcode.lock' EXIT
TEST_RUNNER_DOT_THREE_JS="$three" xcodebuild test -project "$ios/Dot.xcodeproj" -scheme DotNext -destination "id=$udid" \
    -configuration Debug CODE_SIGN_IDENTITY=- -derivedDataPath "$derived" -only-testing:DotNextUITests/ChartScrollUITests 2>&1 \
    | grep -E "^Test Case .*(passed|failed|skipped)|error:|Executed|TEST (EXECUTE )?(SUCCEEDED|FAILED)"
container=$(xcrun simctl get_app_container "$udid" dev.dotagent.phone.next data)
echo "frame meter (one line per scroll):"
grep '^scroll' "$container/Library/Caches/dotnext-frames.txt" 2>/dev/null || echo "  (no line written)"
