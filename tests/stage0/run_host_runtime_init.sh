#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
for debug in debug release; do
  flags=(); if [[ $debug == release ]]; then flags+=(-DNDEBUG); fi
  "${CC:-cc}" -std=c11 -O1 -g -ffunction-sections -fdata-sections \
    -fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover=all -fno-pie -no-pie \
    "${flags[@]}" -DMRBC_ENABLE_ALLOC_EVENT_PROFILING=1 -DMRBC_ENABLE_MEMORY_VALIDATION=1 \
    -DMRBC_ENABLE_OPCODE_COUNTING=0 -DMRBC_ENABLE_OPCODE_CYCLE_PROFILING=0 \
    -DMRBC_ENABLE_TASK_PROFILING=0 -DMRBC_ENABLE_SCHEDULER_PROFILING=0 -DMRBC_ENABLE_MEMORY_REPORT=0 \
    -Itests/stage0/host -Ifirmware/Core/mrubyc_src -Ifirmware/Core/mrubyc \
    tests/stage0/host/test_runtime_init.c firmware/Core/mrubyc_src/*.c \
    firmware/Core/mrubyc/bench_*.c firmware/Core/mrubyc/memory_validation.c \
    firmware/Core/mrubyc/start_mrubyc.c -Wl,--gc-sections -lm -o "$build/test"
  for scenario in components runtime; do
    echo "=== $debug $scenario ==="
    "$build/test" "$scenario"
  done
done
