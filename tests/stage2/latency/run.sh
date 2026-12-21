#!/bin/bash
# Native register double only. No peripheral access.
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
cc "${native[@]}" -Werror tests/stage2/latency/test_latency.c -o "$out/test"
"$out/test" >"$out/synthetic.txt"
