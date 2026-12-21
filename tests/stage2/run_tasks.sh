#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
core=("$app"/profile_*.c "$testdir/port.c")
cc "${native[@]}" "${summary[@]}" -Werror -Wno-error=unused-parameter "${core[@]}" "$testdir/inventory.c" \
   "$testdir/test_tasks.c" -o "$out/tasks"
"$out/tasks"
for mode in P C; do
    policy=(-DMRBC_RUNTIME_DEBUG=1)
    if [[ $mode == P ]];then policy=(-DNDEBUG -DMRBC_RUNTIME_DEBUG=0);fi
    cc "${native[@]}" -fno-sanitize=alignment "${summary[@]}" "${policy[@]}" "${core[@]}" \
        "$app"/bench_*.c "$src"/*.c "$app/start_mrubyc.c" "$testdir/test_workload.c" \
        -Wl,--wrap=mrbc_vm_run -lm -o "$out/workload-$mode"
    timeout 20s "$out/workload-$mode"
done
cc "${native[@]}" "${summary[@]}" -Werror -Wno-error=unused-parameter "${core[@]}" "$testdir/inventory.c" \
   "$testdir/test_state.c" -o "$out/state"
"$out/state"
bash "$testdir/run_scheduler.sh" "$out/live"
