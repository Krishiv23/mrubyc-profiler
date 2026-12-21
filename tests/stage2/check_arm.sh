#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
for trial in standard pair qualification; do
    other=()
    if [[ $trial != standard ]]; then other+=("-DMRBC_EXPERIMENT_${trial^^}=1"); fi
    PROFILE_TEST_FLAGS="${other[*]}" bash tests/stage2/arm.sh "$out/$trial" \
        "$app"/profile_*.c "$app/start_mrubyc.c" "$src/rrt0.c" "$src/alloc.c" firmware/Core/Src/stm32f4xx_it.c
done
