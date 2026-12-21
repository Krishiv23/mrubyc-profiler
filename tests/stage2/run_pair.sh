#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
for mode in 0 1; do
    cc -I"$testdir/registers" "${native[@]}" -Werror "${off[@]}" "-DMRBC_PROFILE_MODE=$mode" \
       -DMRBC_EXPERIMENT_PAIR=1 "${summary[-1]}" "$testdir/test_pair.c" \
       "$app/profile_experiment.c" "$app/profile_application.c" -o "$out/pair-$mode"
    "$out/pair-$mode"
done
cc -I"$testdir/registers" "${native[@]}" -UMRBC_PROFILE_HOST -Werror -Wno-error=unused-parameter \
    "${summary[@]}" -DMRBC_EXPERIMENT_QUALIFICATION=1 "$testdir/test_qualification.c" \
    "$app"/profile_{clock,session,stm32,memory,report,tasks}.c -o "$out/trial"
"$out/trial"
