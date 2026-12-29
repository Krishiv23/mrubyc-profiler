#!/bin/bash
# Run both legacy workloads with inert host registers. Timing is unavailable.
set -euo pipefail
out=$1
mkdir "$out"
app=firmware/Core/mrubyc
src=firmware/Core/mrubyc_src
cat >"$out/main.h" <<'HEADER'
#pragma once
#include <stdint.h>
#define __disable_irq() ((void)0)
#define __enable_irq() ((void)0)
#define SystemCoreClock 84000000u
#define CoreDebug_DEMCR_TRCENA_Msk 1u
#define DWT_CTRL_CYCCNTENA_Msk 1u
extern struct host_registers { uint32_t DEMCR, CTRL, CYCCNT; } host_regs;
#define DWT (&host_regs)
#define CoreDebug (&host_regs)
void Error_Handler(void);
HEADER
cat >"$out/test.c" <<'HOST'
#include "main.h"
#include <stdlib.h>
struct host_registers host_regs;
void Error_Handler(void) { abort(); }
extern void start_mrubyc(void);
extern volatile int benchmark_status;
int main(void) {
    start_mrubyc();
    return benchmark_status != 0;
}
HOST
for single in 1 0; do
    cc -std=gnu11 -O1 -I"$out" -I"$app" -I"$src" -DMRBC_BENCH_SINGLE=$single \
        "$out/test.c" "$app"/*.c "$src"/*.c firmware/Core/Src/opcode_report.c \
        -Wl,--wrap=mrbc_vm_run -lm -o "$out/test-$single"
    report="$out/report-$single.txt"
    timeout 15 "$out/test-$single" >"$report"
    count=$((5 - 4 * single))
    test "$(grep -c '^TASK [0-9]' "$report")" = "$count"
    grep -q "^Registered tasks: $count" "$report"
    grep -Eq '^Total opcode fetches: [1-9]' "$report"
done
grep -q '^TASK 0: single' "$out/report-1.txt"
grep -q '^Single checksum: 27454 status=0 PASS' "$out/report-1.txt"
grep -Eq '^Successful matches: +1$' "$out/report-1.txt"
grep -Eq '^Unmatched calls: +0$' "$out/report-1.txt"
grep -Eq '^Normal VM stops: +1' "$out/report-1.txt"
grep -Eq '^Allocation failures: +0' "$out/report-1.txt"
