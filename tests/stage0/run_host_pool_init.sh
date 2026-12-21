#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
for debug in 0 1; do
  for nd in 0 1; do
    flags=(-DMRBC_RUNTIME_DEBUG=$debug)
    if [[ $nd == 1 ]]; then flags+=(-DNDEBUG); fi
    for events in 0 1; do
      echo "=== runtime=$debug NDEBUG=$nd events=$events ==="
      "${CC:-cc}" -std=c11 -O1 -g -ffunction-sections -fdata-sections \
        -fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover=all -fno-pie -no-pie \
        "${flags[@]}" -DMRBC_ENABLE_ALLOC_EVENT_PROFILING=$events \
        -Itests/stage0/host -Ifirmware/Core/mrubyc_src tests/stage0/host/test_pool_init.c \
        firmware/Core/mrubyc/start_mrubyc.c -Wl,--gc-sections -o "$build/test"
      "$build/test"
    done
  done
done
