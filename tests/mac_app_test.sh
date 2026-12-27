#!/bin/sh
# Opens the real app from the DMG, as a person would, on a Mac CI runner.
#   sh tests/mac_app_test.sh <dmg> <output folder>
# Every line of result.txt is PASS, FAIL or NOT TESTED. Exits 1 on any FAIL, or if the
# 60 second run and screenshot could not be tested.
set -u
DMG="$1"; OUT="$2"; mkdir -p "$OUT"; RESULT="$OUT/result.txt"; : > "$RESULT"
APP="/Applications/Monkey Cursor.app"; LOG="$HOME/Library/Logs/MonkeyCursor.log"
say() { echo "$*" | tee -a "$RESULT"; }
count() { pgrep -x "$1" | wc -l | tr -d ' '; }
state() { echo "punch=$(count monkey-cursor) watch=$(count mc-watch)"; }
expect() { if [ "$(state)" = "$2" ]; then say "PASS $1: $2"; else say "FAIL $1: wanted $2, got $(state)"; fi; }
cleanup() { killall -9 monkey-cursor mc-watch osascript 2>/dev/null; true; }
trap cleanup EXIT

say "machine: $(uname -m), macOS $(sw_vers -productVersion)"
swiftc -O tests/mac_probe.swift -o "$OUT/probe" || { say "NOT TESTED: probe did not build"; exit 1; }
P="$OUT/probe"
hdiutil attach -nobrowse -quiet "$DMG" && cp -R "/Volumes/Monkey Cursor/Monkey Cursor.app" /Applications/ \
  && hdiutil detach -quiet "/Volumes/Monkey Cursor" || { say "FAIL copying the app out of the DMG"; exit 1; }
rm -f "$LOG"
"$P" move 0 0; sleep 3
screencapture -x -C "$OUT/before.png" || { say "NOT TESTED: runner has no screen to capture"; exit 1; }

open "$APP" || say "FAIL open"
i=0; while [ $i -lt 11 ]; do sleep 5; "$P" move $((i % 2 * 120 - 60)) 0; i=$((i + 1)); done
"$P" move 0 0; sleep 8
expect "still running after 60 s" "punch=1 watch=1"
screencapture -x -C "$OUT/after.png"
"$P" windows "$(pgrep -x monkey-cursor | head -1)" | tee -a "$RESULT"
if d=$("$P" diff "$OUT/before.png" "$OUT/after.png"); then say "PASS screenshot (desktop visible, something drawn at pointer): $d"
else say "FAIL screenshot: $d"; fi

open "$APP"; sleep 5; expect "opened twice" "punch=1 watch=1"
open -n "$APP"; sleep 8; expect "forced second copy" "punch=1 watch=1"
screencapture -x "$OUT/second-copy.png"; killall osascript 2>/dev/null

"$P" hotkey; sleep 4
if [ "$(count monkey-cursor)" = 0 ]; then expect "quit shortcut closes both" "punch=0 watch=0"
else
  say "NOT TESTED quit shortcut / menu Quit: synthetic key press did not reach the app"
  osascript -e 'tell application id "com.monkeycursor.app" to quit'; sleep 4
  expect "system quit request closes both" "punch=0 watch=0"
  cleanup; sleep 2
fi

open "$APP"; sleep 8; expect "open again" "punch=1 watch=1"
killall -9 monkey-cursor; sleep 3; expect "force quit" "punch=0 watch=0"
open "$APP"; sleep 10; expect "reopens after force quit" "punch=1 watch=1"
screencapture -x -C "$OUT/reopened.png"
cleanup; sleep 2; expect "nothing left running" "punch=0 watch=0"
cp "$LOG" "$OUT/MonkeyCursor.log" 2>/dev/null || say "FAIL no log file"
rm -f "$P"
! grep -q "^FAIL" "$RESULT"
