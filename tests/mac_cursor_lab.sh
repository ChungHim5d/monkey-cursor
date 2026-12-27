#!/bin/sh
# Temporary: runs mac_cursor_lab.swift over text and over the Dock. Prints, never fails.
PART="$1"; OUT=lab; mkdir -p $OUT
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
if [ "$PART" = text ]; then for go in 1 2; do
  one; one window; one window resize; one window order; one window resize order
  one pulse; one window pulse; one window resize pulse; one window resize order pulse
done; fi
type() {  # <ingredients>: type in TextEdit, stir the mouse, click, again and again, as someone writing does
  $P move -450 -300; open -a TextEdit; sleep 1; $L 15 "$@" > $OUT/lab.txt & p=$!; sleep 1; s=""
  $P moveto $X $Y; $P click left
  for i in 1 2 3 4 5; do
    for k in 0 1 2 3; do $P key $k; done; s="$s $($P state $p)"; $P moveto $((X - i * 9)) $Y; s="$s/$($P state $p)"
    [ $i = 2 ] && { $P moveto 180 12; $P click left; sleep 0.5; s="$s menu:$($P state $p)"; $P key 53; $P moveto $X $((Y - 120)); $P click left; $P click left; }
    [ $i = 3 ] && { open -a Finder; sleep 0.5; open -a TextEdit; }
  done
  wait; say "type  [$*] $s | $(cat $OUT/lab.txt)"
}
if [ "$PART" = type ]; then for go in 1 2; do type window once; type window resize order once; type window; type window reset; type window reset pulse; done; fi
[ "$PART" = dock ] || exit 0
osascript -e 'tell application "System Events" to tell process "Dock" to get {position, size} of list 1' > $OUT/dock.txt 2>&1; say "dock at $(cat $OUT/dock.txt)"
set -- $(tr -d , < $OUT/dock.txt); DX=$1; DY=$2; DW=$3; DH=$4
dock() {  # <ingredients>: along the Dock, then away from it
  $P move 0 0; $L 14 "$@" > $OUT/lab.txt & p=$!; sleep 1; s=""
  for y in $((DY + 5)) $((DY + DH / 2)) $((DY + DH - 5)); do for x in $((DX + 30)) $((DX + DW / 3)) $((DX + DW / 2)) $((DX + DW - 40)); do $P moveto $x $y; sleep 0.4; s="$s $y/$x:$($P state $p | tr -dc '01=' | cut -c2)"; done; done
  screencapture -x $OUT/dock.png; $P move 0 0; sleep 1; v="$($P state $p)"; wait
  say "dock  [$*] visible at y/x:$s | after leaving $v | $(cat $OUT/lab.txt)"
}
dock once; dock window once; dock window; dock window reset; dock window reset pulse
