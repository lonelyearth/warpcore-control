#!/bin/bash
# Builds v8 and v9 on the PC and compares the frames they draw, pattern by pattern.
# Usage: compare.sh V8_SKETCH [FRAMES]
set -e
here=$(cd "$(dirname "$0")" && pwd); v8=$1; frames=${2:-4000}
v9=$here/../Warpcore_9/Warpcore_9.ino; work=$(mktemp -d)
for p in 1 2 3 4 5; do
  for v in v8 v9; do
    src=$v8; [ $v = v9 ] && src=$v9
    # v8 gets v9's LED layout, so both draw the same strip
    sed "s/#define DefaultPattern 1/#define DefaultPattern $p/" "$src" | python3 "$here/layout.py" "$v9" | python3 "$here/prototypes.py" /dev/stdin > $work/$v-$p.ino
    g++ -std=c++17 -w -I"$here" -DSKETCH="\"$work/$v-$p.ino\"" "$here/run_sketch.cpp" -o $work/$v-$p
    $work/$v-$p $frames | sed '/--- serial/,$d' > $work/$v-$p.out
  done
  if cmp -s $work/v8-$p.out $work/v9-$p.out; then echo "pattern $p: $frames frames identical"
  else echo "pattern $p: DIFFERENT from frame $(diff $work/v8-$p.out $work/v9-$p.out | head -1)"; fi
done
rm -rf $work
