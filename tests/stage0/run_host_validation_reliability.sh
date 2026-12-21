#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
# Test-only fault injection in a temporary translation unit, never firmware.
cp firmware/Core/mrubyc_src/alloc.c "$build/alloc.c"
cat >> "$build/alloc.c" <<'INJECT'
void stage0_inject(unsigned live_delta, unsigned errors, unsigned failures) {
    alloc_event_stats.live_usable_bytes += live_delta;
    alloc_event_stats.accounting_errors += errors;
    alloc_event_stats.failures += failures;
}
INJECT
sources=()
for source in firmware/Core/mrubyc_src/*.c; do
  [[ $source == */alloc.c ]] || sources+=("$source")
done
for debug in debug release; do
  flags=(); if [[ $debug == release ]]; then flags+=(-DNDEBUG); fi
  "${CC:-cc}" -std=c11 -O1 -g -ffunction-sections -fdata-sections \
    -fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover=all -fno-pie -no-pie \
    "${flags[@]}" -DMRBC_ENABLE_ALLOC_EVENT_PROFILING=1 -DMRBC_ENABLE_MEMORY_VALIDATION=1 \
    -DMRBC_ENABLE_OPCODE_COUNTING=0 -DMRBC_ENABLE_OPCODE_CYCLE_PROFILING=0 \
    -DMRBC_ENABLE_TASK_PROFILING=0 -DMRBC_ENABLE_SCHEDULER_PROFILING=0 -DMRBC_ENABLE_MEMORY_REPORT=1 \
    -Itests/stage0/host -Ifirmware/Core/mrubyc_src -Ifirmware/Core/mrubyc \
    tests/stage0/host/test_validation_reliability.c "${sources[@]}" "$build/alloc.c" \
    firmware/Core/mrubyc/bench_*.c firmware/Core/mrubyc/memory_validation.c \
    firmware/Core/mrubyc/start_mrubyc.c -Wl,--gc-sections -lm -o "$build/test"
  for scenario in mismatch prior-error prior-oom fatal firmware; do
    echo "=== $debug $scenario ==="
    "$build/test" "$scenario" > "$build/output"
    cat "$build/output"
    case $scenario in
      firmware) grep -q 'MEMORY VALIDATION RUN: COMPLETE failures=0' "$build/output"
                grep -q 'MEMORY VALIDATION: PASS (0 failures)' "$build/output" ;;
      fatal) grep -q 'PASS: fatal handler reached' "$build/output"
             ! grep -q 'MEMORY VALIDATION: PASS\|MEMORY VALIDATION: FAIL' "$build/output" ;;
      *) grep -q 'MEMORY VALIDATION: FAIL' "$build/output"
         ! grep -q 'MEMORY VALIDATION: PASS' "$build/output" ;;
    esac
  done
done
