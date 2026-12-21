#!/bin/bash
# Existing unchanged production regression runners. Preserve intentional negative cases.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
out=$1
mkdir "$out"
for policy in original independent; do
  export CC=cc
  if [[ $policy == independent ]]; then
    export CC="$PWD/stage0_results/s03c_ETlUtY/cc-wrapper"
  fi
  for suite in oom memory_validation allocator_invariants runtime_init validation_reliability; do
    name="$out/$policy-$suite"
    rc=0
    BASH_XTRACEFD=3 bash -x "tests/stage0/run_host_$suite.sh" 3>"$name.commands" >"$name.log" 2>&1 || rc=$?
    echo "$name exit=$rc"
    [[ $rc == 0 ]] || { tail -20 "$name.log"; exit "$rc"; }
  done
done
export CC=cc
bash -x tests/stage0/run_host_pool_init.sh >"$out/pool.log" 2>&1
test "$(grep -c '^PASS ' "$out/pool.log")" = 128
echo "pool checks 128 exit=0"
python3 -B tests/stage0/run_host_runtime_debug.py >"$out/runtime-debug.log" 2>&1
tail -1 "$out/runtime-debug.log"
# Host fixture only, uses a throwaway source copy.
python3 -B stage0_results/s06_prep01/b/src/repeat.py >"$out/repeat.log" 2>&1
test "$(grep -c '^SEQUENTIAL PASS' "$out/repeat.log")" = 2
echo "sequential validator configurations 2 exit=0"
if grep -nE 'runtime error:|ERROR: (AddressSanitizer|LeakSanitizer)|SUMMARY: (AddressSanitizer|UndefinedBehaviorSanitizer)' "$out"/*.log; then exit 1; fi
