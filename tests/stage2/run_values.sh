#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
cc "${native[@]}" -fno-sanitize=alignment "${summary[@]}" -DMRBC_RUNTIME_DEBUG=0 -DNDEBUG \
    -DTEST_REAL_POOL "$app"/profile_*.c "$app/start_mrubyc.c" "$src/alloc.c" \
    "$testdir/port.c" "$testdir/inventory.c" "$testdir/test_values.c" -o "$out/injected"
(cd "$out" && ./injected)
