#!/bin/bash
# The open and typing checks of a big chat (item 2633, `UITests/ChatUITests+Open.swift`): builds the debug app optimized
# like a release, opens the fixture chat `n2-team` (45 runs, 55 helpers, about 19,000 events) five times at its end and
# five times at a message two runs up, launched straight (no UI test: its queries load the main thread), and prints the
# open meter's lines: the launch to the first frame, the warm-up of the chat screen (item 2637) and each open; then
# types 115 keys in its composer under the UI test and prints the typing meter's lines (each key's time to the next
# frame, and the frames while typing).
#   usage: open_check.sh <booted simulator udid> <derived data folder>
set -euo pipefail
udid=$1
derived=$2
ios=$(cd "$(dirname "$0")/../.." && pwd)
while ! mkdir /tmp/dotnext-xcode.lock 2>/dev/null; do sleep 15; done
trap 'rmdir /tmp/dotnext-xcode.lock' EXIT
xcodebuild build-for-testing -project "$ios/Dot.xcodeproj" -scheme DotNext -destination "id=$udid" -configuration Debug \
    CODE_SIGN_IDENTITY=- SWIFT_OPTIMIZATION_LEVEL=-O -derivedDataPath "$derived" 2>&1 | grep -E "error:|TEST BUILD (SUCCEEDED|FAILED)"
xcrun simctl install "$udid" "$derived/Build/Products/Debug-iphonesimulator/DotNext.app"
container=$(xcrun simctl get_app_container "$udid" dev.dotagent.phone.next data)
for open in end place; do
    xcrun simctl terminate "$udid" dev.dotagent.phone.next 2>/dev/null || true
    rm -f "$container/Library/Caches/dotnext-open.txt"
    place=()
    if [ "$open" = place ]; then place=(-DotNextOpenPlace u:run_t42); fi
    xcrun simctl launch "$udid" dev.dotagent.phone.next -DotNextScene n2-team -DotNextOpenMeter 5 -AppleLanguages "(en)" ${place[@]+"${place[@]}"} >/dev/null
    for _ in $(seq 1 60); do
        if grep -q done "$container/Library/Caches/dotnext-open.txt" 2>/dev/null; then break; fi
        sleep 2
    done
    echo "opens at the $open:"
    grep -v done "$container/Library/Caches/dotnext-open.txt"
done
xcrun simctl terminate "$udid" dev.dotagent.phone.next 2>/dev/null || true
rm -f "$container/Library/Caches/dotnext-frames.txt"
xcodebuild test-without-building -project "$ios/Dot.xcodeproj" -scheme DotNext -destination "id=$udid" -configuration Debug \
    -derivedDataPath "$derived" -only-testing:DotNextUITests/ChatUITests/testTypingDoesNotDrawTheChatAgain 2>&1 \
    | grep -E "typing-check|Test Case .*(passed|failed)"
echo "typing (the first pair of lines is the tap that brings the keyboard):"
cat "$(xcrun simctl get_app_container "$udid" dev.dotagent.phone.next data)/Library/Caches/dotnext-frames.txt"
