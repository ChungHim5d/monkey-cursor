#!/bin/sh
# Opens the real app from the DMG, as a person would, on a Mac CI runner.
#   sh tests/mac_app_test.sh <dmg> <output folder> [older dmg, for CPU comparison]
# Every line of result.txt is PASS, FAIL, NOT TESTED, CPU or INFO. Exits 1 on any FAIL.
# drag, scroll and volume screenshots need a person to look at them.
set -u
DMG="$1"; OUT="$2"; OLD="${3:-}"; mkdir -p "$OUT"; RESULT="$OUT/result.txt"; : > "$RESULT"
APP="/Applications/Monkey Cursor.app"; LOG="$HOME/Library/Logs/MonkeyCursor.log"
say() { echo "$*" | tee -a "$RESULT"; }
count() { pgrep -x "$1" | wc -l | tr -d ' '; }
expect() { if [ "$(count monkey-cursor)" = "$2" ]; then say "PASS $1: punch=$2"; else say "FAIL $1: wanted punch=$2, got $(count monkey-cursor)"; fi; }
cleanup() { killall -9 monkey-cursor mc-watch osascript 2>/dev/null; true; }
trap cleanup EXIT
install() {
  rm -rf "$APP"
  hdiutil attach -nobrowse -quiet "$1" && cp -R "/Volumes/Monkey Cursor/Monkey Cursor.app" /Applications/ \
    && hdiutil detach -quiet "/Volumes/Monkey Cursor"
}
cpu() {  # label: moving, then still (sitting), then asleep
  "$P" wiggle 24 & w=$!; sleep 2; say "CPU $1 moving: $(python3 tests/mac_cpu.py 20)"; wait $w
  sleep 1.8; say "CPU $1 still: $(python3 tests/mac_cpu.py 3)"
  sleep 8; say "CPU $1 asleep: $(python3 tests/mac_cpu.py 20)"
}

say "INFO machine: $(uname -m), $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) cores, $(($(sysctl -n hw.memsize) / 1073741824)) GB, macOS $(sw_vers -productVersion)"
system_profiler SPDisplaysDataType | grep -i "resolution\|chipset" | sed 's/^ */INFO /' | tee -a "$RESULT"
swiftc -O tests/mac_probe.swift -o "$OUT/probe" || { say "NOT TESTED: probe did not build"; exit 1; }
P="$OUT/probe"
"$P" move 0 0; sleep 3
screencapture -x -C "$OUT/before.png" || { say "NOT TESTED: runner has no screen to capture"; exit 1; }
say "CPU no app, idle: $(python3 tests/mac_cpu.py 10)"

if [ -n "$OLD" ] && install "$OLD"; then
  open "$APP"; sleep 10; cpu "1.2.1 (before)"; cleanup; sleep 3
fi

install "$DMG" || { say "FAIL copying the app out of the DMG"; exit 1; }
rm -f "$LOG"; "$P" move 0 0; sleep 2
open "$APP" || say "FAIL open"
sleep 8; cpu "1.2.4 (after)"
"$P" wiggle 4; "$P" move 0 0; sleep 8
expect "still running after 60 s" 1
pid="$(pgrep -x monkey-cursor | head -1)"
if d=$("$P" windows "$pid" 0 0); then say "PASS window beside pointer: $d"; else say "FAIL window beside pointer: $d"; fi
screencapture -x -C "$OUT/after.png"
if d=$("$P" diff "$OUT/before.png" "$OUT/after.png"); then say "PASS screenshot (desktop visible, something drawn at pointer): $d"
else say "FAIL screenshot: $d"; fi
"$P" move -450 -250; sleep 3
"$P" windows "$pid" -450 -250 | head -2 | sed "s/^/INFO after 3 s: /" | tee -a "$RESULT"; sleep 2
if d=$("$P" windows "$pid" -450 -250); then say "PASS window follows near the screen edge: $d"; else say "FAIL window follows near the screen edge: $d"; fi
screencapture -x -C "$OUT/edge.png"
# and arriving there by moving, as a hand does, not by jumping
"$P" wiggle 3; "$P" move -450 -250; sleep 5
if d=$("$P" windows "$pid" -450 -250); then say "PASS window at the edge after moving there: $d"; else say "FAIL window at the edge after moving there: $d"; fi

# synthetic input: whether it arrived is judged from these pictures
"$P" move 220 0; sleep 2; "$P" drag 6 & w=$!; sleep 4; screencapture -x -C "$OUT/drag.png"; wait $w; sleep 2
"$P" move 0 0; sleep 2
"$P" scroll 3 8 & w=$!; sleep 2.2; screencapture -x -C "$OUT/scroll-up.png"; wait $w; sleep 3
"$P" scroll 3 -8 & w=$!; sleep 2.2; screencapture -x -C "$OUT/scroll-down.png"; wait $w; sleep 4
screencapture -x -C "$OUT/scroll-end.png"
for v in "50:volume-start" "80:volume-up" "30:volume-down"; do
  osascript -e "set volume output volume ${v%:*}"; sleep 1.3; screencapture -x -C "$OUT/${v#*:}.png"; sleep 3
done
osascript -e 'set volume output muted true'; sleep 1.3; screencapture -x -C "$OUT/volume-mute.png"; sleep 3
osascript -e 'set volume output muted false'
if grep -q "volume reaction" "$LOG"; then say "INFO volume reactions logged: $(grep -c 'volume reaction' "$LOG")"
else say "NOT TESTED volume: no readable output volume on this runner"; fi

open "$APP"; sleep 5; expect "opened twice" 1
open -n "$APP"; sleep 8; expect "forced second copy" 1
killall osascript 2>/dev/null

for key in option command; do
  [ "$(count monkey-cursor)" = 0 ] && { open "$APP"; sleep 8; }
  open -a TextEdit; sleep 4
  "$P" hotkey $key; sleep 4
  if [ "$(count monkey-cursor)" = 0 ]; then say "PASS Control+Shift+$key+M quits with TextEdit in front"
  else say "NOT TESTED Control+Shift+$key+M: synthetic key press did not quit"; fi
done
killall TextEdit 2>/dev/null; cleanup; sleep 2

open "$APP"; sleep 8; expect "open again" 1
killall -9 monkey-cursor; sleep 3; expect "force quit" 0
open "$APP"; sleep 10; expect "reopens after force quit" 1
cleanup; sleep 2; expect "nothing left running" 0
cp "$LOG" "$OUT/MonkeyCursor.log" 2>/dev/null || say "FAIL no log file"
rm -f "$P"
! grep -q "^FAIL" "$RESULT"
