#!/bin/sh
# Temporary: runs mac_cursor_lab.swift over text and over the Dock. Prints, never fails.
OUT=lab; mkdir -p $OUT
swiftc -O tests/mac_probe.swift -o $OUT/probe & swiftc -O tests/mac_cursor_lab.swift -o $OUT/lab & wait
P=$OUT/probe; L=$OUT/lab
say() { echo "$*" | tee -a $OUT/result.txt; }
printf '%s\n' '{\rtf1\ansi\fs48 plain text plain text plain text\par plain text plain text plain text\par}' > $OUT/t.rtf
open -a TextEdit $OUT/t.rtf; sleep 6
set -- $($P window TextEdit); X=$(($1 + $3 / 2)); Y=$(($2 + $4 - 80)); echo "text at $X $Y"
one() {  # <ingredients>: mouse away, start it, then go over the text as the app test does
  $P move -450 -300; sleep 1; $L 9 "$@" > $OUT/lab.txt & sleep 2
  open -a TextEdit; sleep 1; $P moveto $X $Y; sleep 1
  s="$($P shapes $X $Y 3)"; v="$($P state $!)"; wait
  say "text  [$*] $s | $v | $(cat $OUT/lab.txt)"
}
for go in 1 2; do
  one; one window; one window resize; one window order; one window resize order
  one pulse; one window pulse; one window resize pulse; one window resize order pulse
done
osascript -e 'tell application "System Events" to tell process "Dock" to get {position, size} of list 1' 2>&1 | tee -a $OUT/result.txt
dock() {  # <ingredients>: along the Dock, then away from it
  $P move 0 0; $L 9 "$@" > $OUT/lab.txt & p=$!; sleep 1; s=""
  for y in 766 750 735 720 705 690; do for x in 300 512 700; do $P moveto $x $y; s="$s $y/$x:$($P state $p | tr -dc '01=' | cut -c2)"; done; done
  screencapture -x $OUT/dock.png; $P move 0 0; sleep 1; v="$($P state $p)"; wait
  say "dock  [$*] visible at y/x:$s | after leaving $v | $(cat $OUT/lab.txt)"
}
dock; dock window; dock window pulse
