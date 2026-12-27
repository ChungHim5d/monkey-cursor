#!/bin/sh
# Opens the real app from the DMG on a Mac CI runner and tests the red dot pointer.
#   sh tests/mac_app_test.sh <dmg> <output folder>
# Every line of result.txt is PASS, FAIL, NOT VERIFIED, CPU or INFO. Exits 1 on any FAIL.
# The pictures and recording still need a person to look at them.
set -u
DMG="$1"; OUT="$2"; mkdir -p "$OUT"; RESULT="$OUT/result.txt"; : > "$RESULT"
APP="/Applications/Monkey Cursor.app"; LOG="$HOME/Library/Logs/MonkeyCursor.log"
SETTINGS="$HOME/Library/Application Support/MonkeyCursor/settings.txt"
say() { echo "$*" | tee -a "$RESULT"; }
pid() { pgrep -f 'MacOS/monkey-cursor($| --settings)' | head -1; }
count() { pgrep -f 'MacOS/monkey-cursor($| --settings)' | wc -l | tr -d ' '; }
watchers() { pgrep -f 'MacOS/monkey-cursor --watch' | wc -l | tr -d ' '; }
state() { p="$(pid)"; "$P" state "${p:-0}"; }
cleanup() { pkill -9 -f 'MacOS/monkey-cursor' 2>/dev/null; killall osascript screencapture 2>/dev/null; true; }
trap cleanup EXIT
choose() { mkdir -p "$(dirname "$SETTINGS")"; printf 'pointer=%s\n' "$1" > "$SETTINGS"; }
start() {  # dot | normal
  cleanup; sleep 2; choose "$1"; "$P" move 0 0; open "$APP"; sleep 7
}
dot_on() {  # a safety case only means something if the dot really was on
  start dot
  [ "$(state)" = "visible=0 dot=1" ] && return 0
  say "FAIL $1: red dot was not on first ($(state))"; return 1
}
back() {  # <case>: the normal pointer is showing and no dot is left
  s="$(state)"
  if [ "$s" = "visible=1 dot=0" ]; then say "PASS $1: normal pointer back ($s)"; else say "FAIL $1: $s"; fi
  screencapture -x -C "$OUT/safety-$(echo "$1" | tr -c 'a-z' '-').png"
}

say "INFO machine: $(uname -m), $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) cores, $(($(sysctl -n hw.memsize) / 1073741824)) GB, macOS $(sw_vers -productVersion)"
system_profiler SPDisplaysDataType | grep -i "resolution\|refresh" | sed 's/^ */INFO /' | tee -a "$RESULT"
swiftc -O tests/mac_probe.swift -o "$OUT/probe" || { say "NOT VERIFIED everything: probe did not build"; exit 1; }
P="$OUT/probe"
screencapture -x "$OUT/desktop.png" || { say "NOT VERIFIED everything: runner has no screen"; exit 1; }
hdiutil attach -nobrowse -quiet "$DMG" && cp -R "/Volumes/Monkey Cursor/Monkey Cursor.app" /Applications/ \
  && hdiutil detach -quiet "/Volumes/Monkey Cursor" || { say "FAIL copying the app out of the DMG"; exit 1; }

# ---- what macOS itself draws over text, a link and a window edge, before Punch is open ----
printf '%s\n' '{\rtf1\ansi\fs96 {\field{\*\fldinst HYPERLINK "https://example.com"}{\fldrslt LINK LINK LINK LINK LINK LINK}}\par\fs48 plain text plain text plain text\par plain text plain text plain text\par}' > "$OUT/cursors.rtf"
open -a TextEdit "$OUT/cursors.rtf"; sleep 6
set -- $("$P" window TextEdit)
if [ $# = 4 ]; then
  LINK="$(($1 + 120)) $(($2 + 90))"; TEXT="$(($1 + $3 / 2)) $(($2 + $4 - 80))"; EDGE="$(($1 + $3 - 1)) $(($2 + $4 / 2))"
  for kind in link:"$LINK" text:"$TEXT" edge:"$EDGE"; do
    "$P" moveto ${kind#*:}; sleep 1; screencapture -x -C "$OUT/full.png"; "$P" crop "$OUT/full.png" "$OUT/cursor-${kind%%:*}-native.png"
  done
else say "NOT VERIFIED cursor shapes: no TextEdit window"; fi

# ---- default is the normal pointer ----
rm -f "$LOG" "$SETTINGS"; "$P" move 0 0; open "$APP"; sleep 7
if [ "$(state)" = "visible=1 dot=0" ] && [ "$(watchers)" = 0 ]; then say "PASS default keeps the normal pointer"; else say "FAIL default: $(state)"; fi
screencapture -x -C "$OUT/normal.png"
"$P" wiggle 14 & w=$!; sleep 2; say "CPU normal pointer, moving: $(python3 tests/mac_cpu.py 10)"; wait $w
sleep 2; say "CPU normal pointer, still: $(python3 tests/mac_cpu.py 3)"
sleep 6; say "CPU normal pointer, asleep: $(python3 tests/mac_cpu.py 15)"

# ---- red dot: centre still and moving ----
start dot
screencapture -v -V 45 "$OUT/recording.mov" >/dev/null 2>&1 & rec=$!
if [ "$(state)" = "visible=0 dot=1" ] && [ "$(watchers)" = 1 ]; then say "PASS red dot on: system cursor hidden, pointer window up"; else say "FAIL red dot on: $(state) watchers=$(watchers)"; fi
for at in "0 0" "-200 -100" "150 120"; do
  "$P" move $at; sleep 1; screencapture -x "$OUT/still.png"
  if d=$("$P" centre "$OUT/still.png"); then say "PASS dot centre, still at $at: $d"; else say "FAIL dot centre, still at $at: $d"; fi
done
for at in "0 0" "-450 -250"; do
  "$P" move $at; sleep 4
  if d=$("$P" punch "$(pid)"); then say "PASS Punch beside the pointer at $at: $d"; else say "FAIL Punch beside the pointer at $at: $d"; fi
  screencapture -x "$OUT/punch-$(echo "$at" | tr ' ' '_').png"
done
for speed in 200 900; do
  if d=$("$P" track "$(pid)" 8 $speed); then say "INFO dot window to pointer while moving at $speed pt/s (points): $d"; else say "FAIL moving at $speed: $d"; fi
done
wait $rec; if [ -s "$OUT/recording.mov" ]; then say "INFO screen recording saved"; else say "NOT VERIFIED screen recording: screencapture made none"; fi
"$P" wiggle 14 & w=$!; sleep 2; say "CPU red dot, moving: $(python3 tests/mac_cpu.py 10)"; wait $w
sleep 2; say "CPU red dot, still: $(python3 tests/mac_cpu.py 3)"
sleep 6; say "CPU red dot, asleep: $(python3 tests/mac_cpu.py 15)"

# ---- cursor shapes with the red dot on ----
if [ -n "${LINK:-}" ]; then
  open -a TextEdit; sleep 2
  for kind in link:"$LINK" text:"$TEXT" edge:"$EDGE"; do
    "$P" moveto ${kind#*:}; sleep 1.5; screencapture -x "$OUT/full.png"; "$P" crop "$OUT/full.png" "$OUT/cursor-${kind%%:*}-punch.png"
    say "INFO over ${kind%%:*}: $(state); last: $(grep 'pointer drawn' "$LOG" | tail -1 | sed 's/.*pointer drawn: //')"
  done
fi

# ---- five minutes of switching between apps ----
"$P" watch "$(pid)" 300 > "$OUT/switching.txt" & w=$!
i=0
while kill -0 $w 2>/dev/null; do
  for app in TextEdit Finder Calculator "System Settings"; do
    open -a "$app"; "$P" move $((i % 5 * 90 - 180)) $((i % 3 * 90 - 90)); i=$((i + 1)); sleep 4
  done
done
if wait $w; then say "PASS 5 minutes switching apps: $(cat "$OUT/switching.txt")"; else say "FAIL 5 minutes switching apps: $(cat "$OUT/switching.txt")"; fi
killall TextEdit Calculator "System Settings" 2>/dev/null

# ---- every way out gives the normal pointer back ----
dot_on "force quit" && { kill -9 "$(pid)"; sleep 3; back "force quit"; }
dot_on "crash" && { kill -SEGV "$(pid)"; sleep 5; back "crash"; }
if dot_on "freeze"; then
  p="$(pid)"; kill -STOP "$p"; sleep 6
  if kill -0 "$p" 2>/dev/null; then say "FAIL freeze: the watcher did not close the frozen app"; fi
  back "freeze"; killall osascript 2>/dev/null
fi
dot_on "watcher killed" && { pkill -9 -f 'MacOS/monkey-cursor --watch'; sleep 3; back "watcher killed"; }
for key in option command; do
  dot_on "shortcut $key" && { "$P" hotkey $key; sleep 3; back "shortcut $key"; }
done
menu() {  # <item>: click it in Punch's menu bar menu; needs the runner to allow UI scripting
  osascript -e "tell application \"System Events\" to tell (first process whose unix id is $(pid))
    click menu bar item 1 of menu bar 2
    delay 1
    click menu item \"$1\" of menu 1 of menu bar item 1 of menu bar 2
  end tell" >/dev/null 2>>"$OUT/menu-errors.txt" & m=$!
  ( sleep 15; kill $m 2>/dev/null ) & wait $m
}
for item in Pause Quit; do
  if dot_on "menu $item"; then
    if menu $item; then sleep 3; back "menu $item"; else say "NOT VERIFIED menu $item: the runner would not click the menu"; fi
  fi
done

# ---- one copy, and the settings window ----
start dot; open -n "$APP"; sleep 8
if [ "$(count)" = 1 ]; then say "PASS a second copy leaves one running"; else say "FAIL second copy: $(count)"; fi
cleanup; sleep 2; choose dot; "$P" move 0 0; open "$APP" --args --settings; sleep 10
screencapture -x "$OUT/settings.png"
say "INFO with the settings window open: $(state)"
cleanup; sleep 2
if [ "$(count)$(watchers)" = 00 ]; then say "PASS nothing left running"; else say "FAIL processes left"; fi
cp "$LOG" "$OUT/MonkeyCursor.log" 2>/dev/null || say "FAIL no log file"
rm -f "$P" "$OUT/full.png" "$OUT/still.png"
! grep -q "^FAIL" "$RESULT"
