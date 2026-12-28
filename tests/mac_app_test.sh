#!/bin/sh
# Opens the real app from the DMG on a Mac CI runner and tests the red dot pointer.
#   sh tests/mac_app_test.sh <dmg> <output folder> <test-hooks binary> <part>
# The parts are look, cursors, safety; each opens the app itself, so they run on separate machines.
# Every line of result.txt is PASS, FAIL, NOT VERIFIED, CPU or INFO. Exits 1 on any FAIL.
# The pictures and recording still need a person to look at them.
set -u
DMG="$1"; OUT="$2"; HOOKS_BIN="$3"; PART="$4"; mkdir -p "$OUT"; RESULT="$OUT/result.txt"; : > "$RESULT"
APP="/Applications/Monkey Cursor.app"; LOG="$HOME/Library/Logs/MonkeyCursor.log"
SETTINGS="$HOME/Library/Application Support/MonkeyCursor/settings.txt"
case "$PART" in look|cursors|safety|captures|rules) ;; *) echo "FAIL unknown part $PART"; exit 1 ;; esac
say() { echo "$*" | tee -a "$RESULT"; }
pid() { pgrep -f 'MacOS/monkey-cursor($| --settings)' | head -1; }
count() { pgrep -f 'MacOS/monkey-cursor($| --settings)' | wc -l | tr -d ' '; }
watchers() { pgrep -f 'MacOS/monkey-cursor --watch' | wc -l | tr -d ' '; }
state() { p="$(pid)"; "$P" state "${p:-0}"; }
cleanup() { pkill -9 -f 'MacOS/monkey-cursor' 2>/dev/null; killall osascript screencapture 2>/dev/null; rm -f /tmp/mc-test-*; true; }
trap cleanup EXIT
choose() { mkdir -p "$(dirname "$SETTINGS")"; printf 'pointer=%s\n' "$1" > "$SETTINGS"; }
start() {  # dot | normal [app] [test hooks...]
  cleanup; sleep 2; choose "$1"; "$P" move 0 0
  app="${2:-$APP}"; shift; [ $# -gt 0 ] && shift
  for h in "$@"; do touch "/tmp/mc-test-$h"; done
  open "$app"; sleep 7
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
again() {  # <case>: the red dot comes back without a restart (retries are at most 8 s apart)
  i=0; while [ "$(state)" != "visible=0 dot=1" ] && [ $i -lt 24 ]; do sleep 0.5; i=$((i + 1)); done
  if [ "$(state)" = "visible=0 dot=1" ]; then say "PASS $1: red dot back by itself in about $((i / 2)) s"; else say "FAIL $1: red dot did not come back ($(state))"; fi
}

say "INFO machine: $(uname -m), $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) cores, $(($(sysctl -n hw.memsize) / 1073741824)) GB, macOS $(sw_vers -productVersion)"
system_profiler SPDisplaysDataType | grep -i "resolution\|refresh" | sed 's/^ */INFO /' | tee -a "$RESULT"
swiftc -O tests/mac_probe.swift -o "$OUT/probe" || { say "NOT VERIFIED everything: probe did not build"; exit 1; }
P="$OUT/probe"
screencapture -x "$OUT/desktop.png" || { say "NOT VERIFIED everything: runner has no screen"; exit 1; }
hdiutil attach -nobrowse -quiet "$DMG" && cp -R "/Volumes/Monkey Cursor/Monkey Cursor.app" /Applications/ \
  && hdiutil detach -quiet "/Volumes/Monkey Cursor" || { say "FAIL copying the app out of the DMG"; exit 1; }
# the test-only build: the same app with the binary that has the test switches
HOOKS="$PWD/$OUT/hooks/Monkey Cursor.app"
mkdir -p "$OUT/hooks" && cp -R "$APP" "$HOOKS" && cp "$HOOKS_BIN" "$HOOKS/Contents/MacOS/monkey-cursor" \
  && chmod +x "$HOOKS/Contents/MacOS/monkey-cursor" && codesign --force --deep --sign - "$HOOKS" || { say "FAIL making the test copy"; exit 1; }
if ! grep -qa 'mc-test-' "$APP/Contents/MacOS/monkey-cursor" && grep -qa 'mc-test-' "$HOOKS/Contents/MacOS/monkey-cursor"; then
  say "PASS the delivered app has no test switches"
else say "FAIL test switches: check the delivered app"; fi

if [ "$PART" = cursors ]; then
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
fi

if [ "$PART" = look ]; then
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
fi

if [ "$PART" = cursors ]; then
# ---- cursor shapes with the red dot on ----
if [ -n "${LINK:-}" ]; then
  # which cursor macOS reports over text: nothing open, then Punch in four states
  over_text() {  # <label>
    open -a TextEdit; sleep 2; "$P" moveto $TEXT; sleep 1
    say "INFO over text, $1: $("$P" shapes $TEXT 6)"
  }
  cleanup; sleep 2; over_text "Punch not running"
  # straight from starting Punch: the case 1.2.11 and 1.2.12 got wrong
  for n in 1 2 3; do
    start dot; over_text "red dot just started, go $n"
    if tail -1 "$RESULT" | grep -q "ibeam=100%"; then say "PASS I-beam straight after start, go $n"; else say "FAIL I-beam straight after start, go $n"; fi
  done
  for kind in link:"$LINK" text:"$TEXT" edge:"$EDGE"; do
    "$P" moveto ${kind#*:}; sleep 0.5; want="$("$P" shapes ${kind#*:} 3)"
    screencapture -x "$OUT/full.png"; "$P" crop "$OUT/full.png" "$OUT/cursor-${kind%%:*}-punch.png"
    case "${kind%%:*}:$want" in
      text:*"ibeam=100%"*|link:*"other=100%"*|edge:*"other=100%"*) say "PASS over ${kind%%:*}: $(state); $want" ;;
      *) say "FAIL over ${kind%%:*}: $(state); $want" ;;
    esac
  done
fi

# ---- writing in TextEdit, then the Dock: both can show the system cursor again ----
one() {  # <label>: the dot is the only pointer now
  s="$(state)"; if [ "$s" = "visible=0 dot=1" ]; then say "PASS $1: $s"; else say "FAIL $1: $s"; fi
}
if [ -n "${TEXT:-}" ]; then
  "$P" watch "$(pid)" 40 > "$OUT/typing.txt" & w=$!
  open -a TextEdit; "$P" moveto $TEXT; "$P" click left; i=0
  while kill -0 $w 2>/dev/null; do
    for k in 0 1 2 3; do "$P" key $k; done
    "$P" moveto $((${TEXT% *} - i % 5 * 9)) ${TEXT#* }; i=$((i + 1))
    if [ $((i % 5)) = 0 ]; then "$P" moveto 180 12; "$P" click left; sleep 0.5; "$P" key 53; "$P" moveto $TEXT; "$P" click left; fi
  done
  if wait $w; then say "PASS 40 s writing in TextEdit: $(cat "$OUT/typing.txt")"; else say "FAIL 40 s writing in TextEdit: $(cat "$OUT/typing.txt")"; fi
  one "after writing in TextEdit"
fi
set -- $(osascript -e 'tell application "System Events" to tell process "Dock" to get {position, size} of list 1' 2>/dev/null | tr -d ,)
if [ $# = 4 ]; then
  # macOS does not let anyone hide its cursor over the Dock: one pointer there, either one
  for go in 1 2 3 4; do
    for x in $(($1 + 30)) $(($1 + $3 / 2)) $(($1 + $3 - 40)); do
      "$P" moveto $x $(($2 + $4 / 2)); sleep 1; s="$(state)"
      case "$s" in "visible=1 dot=0"|"visible=0 dot=1") say "PASS one pointer over the Dock at $x: $s" ;; *) say "FAIL over the Dock at $x: $s" ;; esac
    done
    "$P" move 0 0; sleep 0.5; one "half a second after leaving the Dock, go $go"
  done
else say "NOT VERIFIED the Dock: its place could not be read"; fi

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
fi

if [ "$PART" = safety ]; then
# ---- every way out gives the normal pointer back ----
gone() { if kill -0 "$1" 2>/dev/null; then say "FAIL $2: the app is still running"; fi; }
dot_on "force quit" && { p="$(pid)"; kill -9 "$p"; sleep 3; gone "$p" "force quit"; back "force quit"; }
dot_on "abort" && { p="$(pid)"; kill -ABRT "$p"; sleep 5; gone "$p" "abort"; back "abort"; }
start dot "$HOOKS"
if [ "$(state)" = "visible=0 dot=1" ]; then
  p="$(pid)"; touch /tmp/mc-test-crash; sleep 5; gone "$p" "bad memory write"; back "bad memory write"
else say "FAIL bad memory write: red dot was not on first ($(state))"; fi
if dot_on "freeze"; then
  p="$(pid)"; kill -STOP "$p"; sleep 6
  gone "$p" "freeze"
  back "freeze"; killall osascript 2>/dev/null
fi
dot_on "watcher killed" && { pkill -9 -f 'MacOS/monkey-cursor --watch'; sleep 0.5; back "watcher killed"; again "watcher killed"; }
for key in option command; do
  dot_on "shortcut $key" && { p="$(pid)"; "$P" hotkey $key; sleep 3; gone "$p" "shortcut $key"; back "shortcut $key"; }
done
# macOS refusing to hide its cursor: the normal pointer at once, and the dot again by itself
start dot "$HOOKS"
for n in 1 2 3 4 5; do
  touch /tmp/mc-test-hide-fails; sleep 1; back "hiding fails, go $n"; rm -f /tmp/mc-test-hide-fails; again "hiding fails, go $n"
done
start dot "$HOOKS" hide-fails
back "hiding fails from the start"; rm -f /tmp/mc-test-hide-fails; again "hiding fails from the start"
# the menu: click Punch's face in the menu bar, then the row (its height on the screen)
for item in Pause:40 Quit:84; do
  name="${item%:*}"
  dot_on "menu $name" || continue
  if "$P" menu "$(pid)" ${item#*:} "$OUT/menu-$name.png"; then
    sleep 3
    if { [ "$name" = Pause ] && tail -5 "$LOG" | grep -q paused; } || { [ "$name" = Quit ] && [ "$(count)" = 0 ]; }; then
      back "menu $name"
      [ "$name" = Pause ] && { "$P" menu "$(pid)" 40 "$OUT/menu-Resume.png"; again "menu Resume"; }
    else say "NOT VERIFIED menu $name: the click on the row did nothing"; fi
  else say "NOT VERIFIED menu $name: no menu bar item found"; fi
done
fi

if [ "$PART" = look ]; then
# ---- clicks, scroll, volume (pictures for a person to judge) ----
open -a Finder; start dot
for b in left right middle; do
  "$P" move -100 -50; sleep 3; "$P" click $b; sleep 0.12; screencapture -x "$OUT/click-$b.png"; sleep 1; "$P" key 53
done
for way in up:3 down:-3; do
  "$P" move 0 0; sleep 3; "$P" scroll ${way#*:}; screencapture -x "$OUT/scroll-${way%:*}.png"; sleep 3
done
vol() { osascript -e "set volume $1"; sleep 2; }
vol "output volume 40"; vol "output muted false"; before="$(grep -c 'volume reaction' "$LOG")"
vol "output volume 70"; screencapture -x "$OUT/volume-up.png"; sleep 3
vol "output volume 30"; sleep 3; vol "output muted true"; screencapture -x "$OUT/volume-mute.png"; vol "output muted false"
got="$(grep 'volume reaction' "$LOG" | tail -n +$((before + 1)) | sed 's/.*reaction //' | tr '\n' ' ')"
if [ "$got" = "1 -1 0 " ]; then say "PASS volume up, down, mute reached Punch: $got"
elif grep -q "volume not readable" "$LOG"; then say "NOT VERIFIED volume: the runner has no readable sound output"
else say "FAIL volume reactions: '$got'"; fi

# ---- screen edges and corners ----
set -- $("$P" screen); R=$(($1 - 2)); B=$(($2 - 2))
for at in "1 1" "$((R / 2)) 1" "$R 1" "1 $((B / 2))" "$R $((B / 2))" "1 $B" "$((R / 2)) $B" "$R $B"; do
  "$P" moveto $at; sleep 1.5
  s="$(state)"; d="$("$P" punch "$(pid)")" && [ "$s" = "visible=0 dot=1" ] && say "PASS edge $at: $s $d" || say "FAIL edge $at: $s $d"
  screencapture -x "$OUT/edge-$(echo "$at" | tr ' ' '_').png"
done

# ---- one copy, and every setting, by clicking the real window ----
start dot; open -n "$APP"; sleep 8
if [ "$(count)" = 1 ]; then say "PASS a second copy leaves one running"; else say "FAIL second copy: $(count)"; fi
cleanup; sleep 2; choose dot; "$P" move 0 0; open "$APP" --args --settings; sleep 10
screencapture -x "$OUT/settings.png"
say "INFO with the settings window open: $(state)"
if [ "$("$P" window "Monkey Cursor" | cut -d" " -f3)" = 864 ]; then say "PASS settings open: Punch's overlay is left off the settings window"; else say "FAIL settings open: Punch's overlay covers it ($("$P" window "Monkey Cursor"))"; fi
set -- $("$P" window "Monkey Cursor"); SX="${1:-0}"; SY="${2:-0}"
say "INFO modifier keys macOS still holds before clicking settings: $("$P" flags)"
press() { "$P" moveto $((SX + $1)) $((SY + $2)); sleep 0.5; "$P" click left; sleep 1.5; }
setting() {  # <name> <x> <y> <expected line in settings.txt>
  press $2 $3; screencapture -x "$OUT/setting-$1.png"
  if grep -qx "$4" "$SETTINGS"; then say "PASS setting $1: $4"; else say "FAIL setting $1: wanted $4, file has: $(tr '\n' ' ' < "$SETTINGS")"; fi
}
setting normal-pointer 86 480 pointer=normal
if [ "$(state)" = "visible=1 dot=0" ]; then say "PASS normal pointer applies at once"; else say "FAIL normal pointer live: $(state)"; fi
setting red-dot 86 422 pointer=dot
if [ "$(state)" = "visible=0 dot=1" ]; then say "PASS red dot applies at once"; else say "FAIL red dot live: $(state)"; fi
setting small 201 451 size=small
setting large 316 451 size=large
setting medium 258 451 size=medium
setting hug-off 411 451 walk.hug=false
setting drag-off 516 451 walk.drag=false
setting hug-on 411 451 walk.hug=true
setting drag-on 516 451 walk.drag=true
setting carry-off 621 451 walk.carry=false
setting carry-on 621 451 walk.carry=true
setting volume-off 815 434 volume=false
setting volume-on 815 434 volume=true
AGENT="$HOME/Library/LaunchAgents/com.monkeycursor.app.plist"
press 816 477
if [ -f "$AGENT" ] && plutil -lint "$AGENT" >/dev/null 2>&1; then say "PASS setting start-on: Login Item plist written"; else say "FAIL setting start-on: no valid Login Item plist"; fi
press 816 477
if [ ! -f "$AGENT" ]; then say "PASS setting start-off: Login Item plist removed"; else say "FAIL setting start-off: Login Item plist still there"; fi
press 790 22
setting dark 695 206 theme=dark
setting light 538 206 theme=light
setting present-off 395 192 when.present=false
setting present-on 395 192 when.present=true
setting power-off 395 271 when.battery=false
setting power-on 395 271 when.battery=true
setting captures-off 560 325 show.captures=false
setting captures-on 560 325 show.captures=true
setting update-auto-off 560 464 update.auto=false
setting update-auto-on 560 464 update.auto=true
"$P" key 53; sleep 1; press 833 22
if "$P" window "Monkey Cursor" | grep -q " 864 "; then say "FAIL settings close button"; else say "PASS settings close button"; fi
sleep 2
if [ "$("$P" window "Monkey Cursor" | cut -d" " -f3)" = 640 ]; then say "PASS Punch's overlay is back after the settings window closes"; else say "FAIL Punch's overlay after settings close ($("$P" window "Monkey Cursor"))"; fi
fi

if [ "$PART" = captures ]; then
# ---- what screencapture -x really leaves in the picture, switch on and off ----
# Not covered here: screen recordings, Cmd+Shift+3/5 and other capture apps.
say "INFO capture method tested: screencapture -x to a file; recordings and the shortcut UI are NOT VERIFIED here"
say "INFO capture tool: $(sw_vers -productVersion)"
cleanup; sleep 2; printf '%s\n' '{\rtf1\ansi\fs48 plain text plain text plain text\par plain text plain text plain text\par}' > "$OUT/captures.rtf"
# 1) fresh start with Settings open: default shows the red dot; the overlay waits behind the settings window
choose dot; "$P" move 0 0; open "$APP" --args --settings; sleep 10
set -- $("$P" window "Monkey Cursor"); SX="${1:-0}"; SY="${2:-0}"
if [ "${3:-0}" = 864 ]; then say "PASS captures: settings open, Punch overlay off it"; else say "FAIL captures: settings window not found ($("$P" window "Monkey Cursor"))"; fi
press() { "$P" moveto $((SX + $1)) $((SY + $2)); sleep 0.5; "$P" click left; sleep 1.5; }
set -- $("$P" screen); PX=$((SX / 2)); PY=$((${2:-1080} / 2))
"$P" moveto $PX $PY; sleep 1
if [ "$(state)" = "visible=0 dot=1" ]; then say "PASS capture ON start: red dot on screen: $(state)"; else say "FAIL capture ON start: $(state)"; fi
screencapture -x "$OUT/cap-on-dot.png"
if d=$("$P" centre "$OUT/cap-on-dot.png"); then say "PASS capture ON: red dot in screenshot: $d"; else say "FAIL capture ON: red dot missing: $d"; fi
# open the settings sheet, toggle OFF: excluded at once, still on screen
press 790 22
press 560 325; "$P" moveto $PX $PY; sleep 1
screencapture -x "$OUT/cap-off-toggle.png"
if "$P" centre "$OUT/cap-off-toggle.png" >/dev/null; then say "FAIL capture OFF toggle: red dot still in screenshot"; else say "PASS capture OFF toggle: red dot left out of screenshot"; fi
if [ "$(state)" = "visible=0 dot=1" ] && grep -qx "show.captures=false" "$SETTINGS"; then say "PASS capture OFF toggle: red dot still on screen, setting saved"; else say "FAIL capture OFF toggle: $(state) $(grep captures "$SETTINGS" 2>/dev/null)"; fi
# toggle back ON: returns at once
press 560 325; "$P" moveto $PX $PY; sleep 1
screencapture -x "$OUT/cap-on-toggle.png"
if d=$("$P" centre "$OUT/cap-on-toggle.png"); then say "PASS capture ON toggle: red dot back in screenshot: $d"; else say "FAIL capture ON toggle: red dot missing: $d"; fi
# close Settings: Punch returns on screen and ON puts him back in the capture
"$P" key 53; sleep 1; press 833 22; sleep 2; "$P" moveto $PX $PY; sleep 1
set -- $("$P" window "Monkey Cursor"); BX="${1:-0}"; BY="${2:-0}"
if [ "${3:-0}" = 640 ]; then say "PASS captures: Punch overlay back on screen after settings closes"; else say "FAIL captures: Punch overlay after close ($("$P" window "Monkey Cursor"))"; fi
screencapture -x "$OUT/cap-on-punch.png"
n=$("$P" orange "$OUT/cap-on-punch.png" $BX $BY 640 560)
if [ "$n" -gt 500 ]; then say "PASS capture ON: Punch in screenshot (orange_pixels=$n)"; else say "FAIL capture ON: Punch missing from screenshot (orange_pixels=$n)"; fi
# 2) startup with the switch OFF: overlay and red dot both left out, both still on screen
cleanup; sleep 2; mkdir -p "$(dirname "$SETTINGS")"; printf 'pointer=dot\nshow.captures=false\n' > "$SETTINGS"; "$P" move $PX $PY; open "$APP"; sleep 7
"$P" moveto $PX $PY; sleep 1
s="$(state)"; set -- $("$P" window "Monkey Cursor"); BX="${1:-0}"; BY="${2:-0}"
if [ "$s" = "visible=0 dot=1" ] && [ "${3:-0}" = 640 ]; then say "PASS capture OFF start: overlay and red dot window on screen"; else say "FAIL capture OFF start: $s window=$("$P" window "Monkey Cursor")"; fi
screencapture -x "$OUT/cap-off-punch.png"
if "$P" centre "$OUT/cap-off-punch.png" >/dev/null; then say "FAIL capture OFF start: red dot still in screenshot"; else say "PASS capture OFF start: red dot left out of screenshot"; fi
n=$("$P" orange "$OUT/cap-off-punch.png" $BX $BY 640 560)
if [ "$n" -le 100 ]; then say "PASS capture OFF start: Punch left out of screenshot (orange_pixels=$n; a few Dock pixels can fall in the window box)"; else say "FAIL capture OFF start: Punch still in screenshot (orange_pixels=$n)"; fi
# 3) copied cursor (I-beam) over white text: OFF leaves it out, ON includes it
open -a TextEdit "$OUT/captures.rtf"; sleep 6
set -- $("$P" window TextEdit); TX=$(( ${1:-300} + ${3:-400} * 3 / 4 )); TY=$(( ${2:-200} + ${4:-300} / 2 ))
"$P" moveto $TX $TY; sleep 1
if tail -5 "$LOG" | grep -q "pointer drawn: Copy"; then say "PASS copied cursor OFF: I-beam shown by the pointer window"; else say "FAIL copied cursor OFF: pointer window did not copy the I-beam"; fi
screencapture -x "$OUT/cap-off-copy.png"
d=$("$P" dark "$OUT/cap-off-copy.png" $((TX - 16)) $((TY - 16)) 32 32)
if [ "$d" -eq 0 ]; then say "PASS capture OFF: copied I-beam left out of screenshot (dark_pixels=$d)"; else say "FAIL capture OFF: copied I-beam still in screenshot (dark_pixels=$d)"; fi
# same copied cursor with the switch ON at startup
cleanup; sleep 2; mkdir -p "$(dirname "$SETTINGS")"; printf 'pointer=dot\n' > "$SETTINGS"; "$P" moveto $TX $TY; open "$APP"; sleep 7
open -a TextEdit; sleep 1; "$P" moveto $TX $TY; sleep 1
if tail -5 "$LOG" | grep -q "pointer drawn: Copy"; then say "PASS copied cursor ON: I-beam shown"; else say "FAIL copied cursor ON: no copied cursor in log"; fi
screencapture -x "$OUT/cap-on-copy.png"
d=$("$P" dark "$OUT/cap-on-copy.png" $((TX - 16)) $((TY - 16)) 32 32)
if [ "$d" -gt 0 ]; then say "PASS capture ON: copied I-beam in screenshot (dark_pixels=$d)"; else say "FAIL capture ON: copied I-beam missing from screenshot (dark_pixels=$d)"; fi
# 4) a pointer window made again after a fallback keeps the OFF setting (test build hook)
cleanup; sleep 2; mkdir -p "$(dirname "$SETTINGS")"; printf 'pointer=dot\nshow.captures=false\n' > "$SETTINGS"; "$P" move $PX $PY; open "$HOOKS"; sleep 7
if [ "$(state)" = "visible=0 dot=1" ]; then touch /tmp/mc-test-hide-fails; sleep 1.5; fi
if [ "$(state)" = "visible=1 dot=0" ]; then rm -f /tmp/mc-test-hide-fails; else say "FAIL recreate: normal pointer did not take over ($(state))"; rm -f /tmp/mc-test-hide-fails; fi
i=0; while [ "$(state)" != "visible=0 dot=1" ] && [ $i -lt 24 ]; do sleep 0.5; i=$((i + 1)); done
"$P" moveto $PX $PY; sleep 1
screencapture -x "$OUT/cap-off-recreated.png"
if [ "$(state)" = "visible=0 dot=1" ] && ! "$P" centre "$OUT/cap-off-recreated.png" >/dev/null 2>&1; then say "PASS capture OFF: recreated pointer window also left out of screenshot"; else say "FAIL capture OFF recreate: $(state) $("$P" centre "$OUT/cap-off-recreated.png" 2>&1)"; fi
# and switching that recreated window to a copied cursor keeps it out
open -a TextEdit; sleep 1; "$P" moveto $TX $TY; sleep 1
screencapture -x "$OUT/cap-off-recreated-copy.png"
d=$("$P" dark "$OUT/cap-off-recreated-copy.png" $((TX - 16)) $((TY - 16)) 32 32)
if [ "$d" -eq 0 ] && tail -5 "$LOG" | grep -q "pointer drawn: Copy"; then say "PASS capture OFF: copied cursor in the recreated window also left out (dark_pixels=$d)"; else say "FAIL capture OFF recreated copy: dark_pixels=$d log=$(tail -2 "$LOG" | tr '\n' ' ')"; fi
killall TextEdit 2>/dev/null
fi

if [ "$PART" = rules ]; then
# ---- "Use my normal pointer when…": rules pause Punch and bring the normal pointer ----
cleanup; sleep 2; mkdir -p "$(dirname "$SETTINGS")"
printf '%s\n' '{\rtf1\ansi\fs48 plain text plain text\par}' > "$OUT/rules.rtf"
open -a TextEdit "$OUT/rules.rtf"; sleep 6
printf 'pointer=dot\nwhen.battery=false\nwhen.present=false\napp=textedit.app\n' > "$SETTINGS"
"$P" move 0 0; open "$APP"; sleep 7
open -a TextEdit; sleep 2
i=0; while [ "$(state)" != "visible=1 dot=0" ] && [ $i -lt 20 ]; do sleep 0.5; i=$((i+1)); done
w="$("$P" window "Monkey Cursor")"; ww="$(echo "$w" | cut -d' ' -f3)"
if [ "$(state)" = "visible=1 dot=0" ] && [ "${ww:-0}" != 640 ]; then say "PASS rule app: TextEdit in front pauses Punch (overlay hidden) and shows the normal pointer"; else say "FAIL rule app: $(state) window=$w"; fi
open -a Finder; sleep 2
i=0; while [ "$(state)" != "visible=0 dot=1" ] && [ $i -lt 24 ]; do sleep 0.5; i=$((i+1)); done
w="$("$P" window "Monkey Cursor")"
if [ "$(state)" = "visible=0 dot=1" ] && echo "$w" | grep -q " 640 "; then say "PASS rule app: leaving TextEdit resumes Punch with the red dot"; else say "FAIL rule app clear: $(state) window=$w"; fi
open -a TextEdit; sleep 2
i=0; while [ "$(state)" != "visible=1 dot=0" ] && [ $i -lt 20 ]; do sleep 0.5; i=$((i+1)); done
if "$P" menu "$(pid)" 40 "$OUT/rules-menu-pause.png"; then sleep 1; else say "FAIL rule manual: tray menu could not be clicked"; fi
open -a Finder; sleep 3
if [ "$(state)" = "visible=1 dot=0" ]; then say "PASS rule manual Pause kept after the rule ended"; else say "FAIL rule manual Pause: $(state)"; fi
if "$P" menu "$(pid)" 40 "$OUT/rules-menu-resume.png"; then sleep 1; else say "FAIL rule resume: tray menu could not be clicked"; fi
i=0; while [ "$(state)" != "visible=0 dot=1" ] && [ $i -lt 24 ]; do sleep 0.5; i=$((i+1)); done
if [ "$(state)" = "visible=0 dot=1" ]; then say "PASS rule manual Resume brings the red dot back"; else say "FAIL rule manual Resume: $(state)"; fi
printf 'pointer=dot\nwhen.battery=true\nwhen.present=false\n' > "$SETTINGS"
cleanup; sleep 2; open "$APP"; sleep 7
sudo -n pmset -a lowpowermode 1 >/dev/null 2>&1; sleep 2
lp="$("$P" lowpower)"; pm="$(pmset -g | grep lowpowermode | tr -d ' ')"
say "INFO Low Power Mode after pmset 1: system reports low_power=$lp pmset=$pm"
if [ "$lp" = 1 ]; then
  i=0; while [ "$(state)" != "visible=1 dot=0" ] && [ $i -lt 16 ]; do sleep 0.5; i=$((i+1)); done
  if [ "$(state)" = "visible=1 dot=0" ]; then say "PASS rule Low Power Mode on: normal pointer, Punch paused"; else say "FAIL rule Low Power Mode on: $(state)"; fi
  sudo -n pmset -a lowpowermode 0 >/dev/null 2>&1; sleep 3
  i=0; while [ "$(state)" != "visible=0 dot=1" ] && [ $i -lt 24 ]; do sleep 0.5; i=$((i+1)); done
  if [ "$(state)" = "visible=0 dot=1" ]; then say "PASS rule Low Power Mode off: red dot back"; else say "FAIL rule Low Power Mode off: $(state)"; fi
else
  say "NOT VERIFIED Low Power Mode rule: this runner does not switch Low Power Mode (pmset=$pm)"
  sudo -n pmset -a lowpowermode 0 >/dev/null 2>&1
fi
say "NOT VERIFIED presenting rule: Keynote and PowerPoint are not on this runner"
killall TextEdit 2>/dev/null
fi

cleanup; sleep 2
if [ "$(count)$(watchers)" = 00 ]; then say "PASS nothing left running"; else say "FAIL processes left"; fi
cp "$LOG" "$OUT/MonkeyCursor.log" 2>/dev/null || say "FAIL no log file"
rm -rf "$P" "$OUT/full.png" "$OUT/still.png" "$OUT/hooks"
! grep -q "^FAIL" "$RESULT"
