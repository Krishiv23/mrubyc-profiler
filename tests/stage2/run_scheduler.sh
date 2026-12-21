#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
core=("$app"/profile_*.c "$testdir/port.c")
cc "${native[@]}" -fno-sanitize=alignment -DMOCK_IDLE_WAKE "${summary[@]}" "${core[@]}" \
   "$app"/bench_*.c "$src"/*.c "$app/start_mrubyc.c" "$testdir/test_scheduler.c" -lm -o "$out/scheduler"
timeout 20s "$out/scheduler"
