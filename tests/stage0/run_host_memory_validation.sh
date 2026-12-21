#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
for debug in debug release; do
  flags=()
  if [[ $debug == release ]]; then flags+=(-DNDEBUG); fi
  "${CC:-cc}" -std=c11 -O1 -g -ffunction-sections -fdata-sections \
    -fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover=all -fno-pie -no-pie \
    "${flags[@]}" -DMRBC_ENABLE_ALLOC_EVENT_PROFILING=1 -DMRBC_ENABLE_MEMORY_VALIDATION=1 \
    -Itests/stage0/host -Ifirmware/Core/mrubyc_src -Ifirmware/Core/mrubyc \
    tests/stage0/host/test_memory_validation.c firmware/Core/mrubyc_src/alloc.c \
    firmware/Core/mrubyc/memory_validation.c firmware/Core/mrubyc/start_mrubyc.c \
    -Wl,--gc-sections -o "$build/test"
  for scenario in fresh permanent; do
    echo "=== $debug $scenario ==="
    "$build/test" "$scenario" | tr -d '\r' | tee "$build/result"
    grep -qx 'MEMORY VALIDATION: PASS (0 failures)' "$build/result"
    if grep -Eq '^\[MEMTEST\].* FAIL$' "$build/result"; then exit 1; fi
  done
done
