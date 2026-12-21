#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
for d in 0 1; do
    for nd in 0 1; do
        opts=(-DMRBC_RUNTIME_DEBUG="$d")
        if [[ $nd == 1 ]]; then opts+=(-DNDEBUG); fi
        cc "${native[@]}" -fno-sanitize=alignment "${summary[@]}" "${opts[@]}" \
           -DTEST_REAL_POOL "$app"/profile_*.c \
           "$testdir/port.c" "$testdir/inventory.c" "$testdir/test_memory.c" \
           "$app/start_mrubyc.c" -o "$out/heap-$d-$nd"
        "$out/heap-$d-$nd"
    done
done
