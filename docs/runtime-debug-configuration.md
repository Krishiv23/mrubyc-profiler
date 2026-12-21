# mruby/c runtime debug configuration

This is the configuration contract for the STM32F401RE profiler and its host tests. The selection logic lives in [vm_config.h](../firmware/Core/mrubyc_src/vm_config.h#L121). **Apply one configuration to every translation unit and cleanly rebuild all objects after any change.** Object layouts and generated method tables depend on this choice. Mixed objects may link despite incompatible layouts.

## Selecting diagnostics and assertions

When supplied, `MRBC_RUNTIME_DEBUG` must expand to the single token `0` or `1`. The table assumes no externally supplied legacy `MRBC_DEBUG`. T1–T7 refer to the [S0.3c target builds](../stage0_results/s03c_ETlUtY/build-results).

| MRBC_RUNTIME_DEBUG | NDEBUG | Effective MRBC_DEBUG | C assert() | Verified cases |
|---|---|---|---|---|
| Omitted | Absent | Defined | Active | T1 Debug, T2 Release |
| Omitted | Defined | Absent | Disabled | T5 Release |
| 0 | Absent | Absent | Active | T3 Release |
| 0 | Defined | Absent | Disabled | T6 Release |
| 1 | Absent | Defined | Active | T4 Release |
| 1 | Defined | Defined | Disabled | T7 Release |

With the option omitted, `NDEBUG` supplies the legacy fallback. An explicit setting controls runtime diagnostics independently. The header never defines or undefines `NDEBUG`. Standard assertions follow its presence, even for `NDEBUG=0`. Set it consistently on the compiler command line because some files include `<assert.h>` before the VM configuration.

**Legacy callers:** any external definition of `MRBC_DEBUG`, including an empty definition or `MRBC_DEBUG=0`, enables diagnostics through presence tests. Omission and explicit 1 preserve it, even with `NDEBUG`. Explicit 0 conflicts with any such definition and triggers a configuration error. Remove that external definition to select off. Use the numeric option for new builds.

### Invalid inputs

The preprocessor checks negative values and matches expanded tokens by concatenation. Empty values, identifiers such as `off`, and spellings such as `2`, `01`, `1U` and `0x1` are rejected. Parentheses, signs and operators can also trigger compiler-specific token-pasting or syntax errors.

Concatenation alone admitted `foo && bar` and `foo && bar || baz`. The additional C array bound named `mrbc_runtime_debug_must_be_one_token` requires the stringified expansion to occupy two bytes including the terminator. Longer expressions that survive preprocessing cause a negative bound. The typedef allocates no storage. **Preprocessing alone cannot enforce the bound.** Compile at least through syntax checking. For example, this negative probe should fail with the named guard. The quotes keep the expression in one argument.

```bash
cc -std=c11 -fsyntax-only -x c '-DMRBC_RUNTIME_DEBUG=foo && bar' \
  firmware/Core/mrubyc_src/vm_config.h
```

See the [before](../stage0_results/s03c_ETlUtY/before.log) and [after](../stage0_results/s03c_ETlUtY/after.log) compiler diagnostics. Check the cause of failure as well as the exit code.

## Build settings and reproducible examples

| Dimension | Verified behavior |
|---|---|
| Compiler optimization | CubeIDE Debug uses `-O0`, Release uses `-Os`. |
| Compiler debug information | Debug uses `-g3`, Release omits `-g`. The separate `DEBUG` symbol is defined in Debug only. |
| Runtime diagnostics | Both unmodified CubeIDE configurations enable mruby/c diagnostics. |
| Standard assertions | Both target defaults leave `NDEBUG` absent. The original host release runners define it and disable diagnostics by fallback. |
| Profiler instrumentation | [profiler_config.h](../firmware/Core/mrubyc_src/profiler_config.h) keeps the seven switches independent of runtime debug selection. |

The switch order is opcode counting, opcode cycles, task, scheduler, allocation events, memory report and validation. Scheduler requires task profiling and validation requires allocation events. S0.3c preserved `1111110` throughout. Runtime debug adds no matrix bit. No new production policy has been selected.

| Example | Additional C compiler options | Target |
|---|---|---|
| A. Existing compatible defaults | None | T1, T2 |
| B. Diagnostics off, assertions active | `-DMRBC_RUNTIME_DEBUG=0` | T3 |
| C. Diagnostics and assertions off | `-DMRBC_RUNTIME_DEBUG=0 -DNDEBUG` | T6 |
| D. Diagnostics on, assertions off | `-DMRBC_RUNTIME_DEBUG=1 -DNDEBUG` | T7 |

### Reproduce the isolated builds

The saved [build script](../stage0_results/s03c_ETlUtY/build.py) targets the inspected Linux CubeIDE 2.2.0 installation under `/opt/st`. It copies the current firmware without Debug or Release output directories into a fresh temporary root per case. It adds the requested C symbols only to the copied Release configuration, omitting the compiler's `-D` prefix in the XML. T1 and T2 use untouched defaults. Each headless invocation has separate `-configuration` and `-data` directories, imports the copied project and runs `-cleanBuild firmware/Debug` or `firmware/Release` with `-printErrorMarkers`.

For a future seven-case reproduction, run from the repository root with the same source state, Python assertions enabled and the bundled ARM tools available. Use a fresh output directory. Keep the temporary firmware trees until both verification scripts finish. The saved evidence directory is input only.

```bash
set -eu
evidence=stage0_results/s03c_ETlUtY
out=$(mktemp -d)
echo "$out"
python3 "$evidence/build.py" "$out" > "$out/build-results"
cat "$out/build-results"
for case_dir in "$out"/T[1-7]; do
  test "$(cat "$case_dir/exit")" = 0
  grep -F 'Build Finished. 0 errors, 0 warnings.' "$case_dir/build.log"
done
python3 "$evidence/verify.py" "$out" > "$out/probe-results"
python3 "$evidence/replay.py" "$out" > "$out/replay.log"
```

Inspect each case's command, build log, macros, Object table, allocator symbols, scheduler disassembly, ELF and MAP. Compare the full replay with the original allocator object. The reduced T1 replay omitted two options recorded in debug metadata. Restoring `-fstack-usage` and `-fcyclomatic-complexity` reproduced the full object. See [replay evidence](../stage0_results/s03c_ETlUtY/replay.log).

## Measurement implications

[Allocator diagnostics](../firmware/Core/mrubyc_src/alloc.c#L716) fill ordinary and permanent allocation payloads with `0xAA`, poison freed payloads with `0xFF` and clear the pool at cleanup. The debug free path checks NULL, range, block identity, double frees and permanent or illegal addresses. Finding a block can require walking the physical block list. The work depends on pool layout and allocation history.

The generated Object method table includes `object_id`, `instance_methods`, `instance_variables` and, with this pool allocator, `memory_statistics` when diagnostics are active. Verify that compared workloads have the same available methods and observable behavior. Compare [T3](../stage0_results/s03c_ETlUtY/T3/Object.table) and [T7](../stage0_results/s03c_ETlUtY/T7/Object.table).

### Measured layouts in bytes

The [native host audit](../stage0_results/s03a_4lqQIZ/README.md) used a 64-bit host. [Target probes](../stage0_results/s03c_ETlUtY/probe-results) used Cortex-M4 compiler assembly. On and off refer to runtime diagnostics.

| Type | STM32 on | STM32 off | Host on | Host off |
|---|---:|---:|---:|---:|
| mrbc_class | 24 | 16 | 48 | 32 |
| mrbc_instance | 16 | 16 | 32 | 32 |
| mrbc_kv | 24 | 24 | 24 | 24 |
| mrbc_irep | 32 | 24 | 40 | 32 |
| mrbc_callinfo | 40 | 36 | 72 | 64 |
| mrbc_vm | 64 | 56 | 88 | 88 |
| mrbc_tcb | 104 | 96 | 144 | 136 |

| STM32 member offset | On | Off |
|---|---:|---:|
| mrbc_irep.inst | 24 | 16 |
| mrbc_vm.vm_id | 2 | 0 |
| mrbc_tcb.vm | 40 | 40 |

Equal sizes alone cannot establish layout compatibility. These measurements establish neither execution speed nor peak memory consumption.

### Comparing experiments

Record the source and workload identities, toolchain, optimization and debug information, requested and effective runtime settings, assertion state, seven feature bits, actual wrapper linkage, target, clock, pool, measurement window and ELF hash. Hold these constant except for the declared experimental variable. Disclose any differences and avoid attributing a combined change to instrumentation alone.

Historical W-02 affected [T1 Debug](../stage0_results/s03c_ETlUtY/T1/scheduler.asm). T2–T7 used the wrapper. S0.R verified corrected [static routes](stage0-corrective-maintenance.md). Verify physical entry and match counts before relying on task measurements.

[Official B0](../baseline_results/B0.md) used Release `-Os`, `0000000` and the overall DWT timer. Its [ten captures](../baseline_results/b0_official_10runs.txt) each record 15,211,998 cycles and 181,095 µs at 84 MHz. The [preserved ELF](../profiler_b0_build_20261216_logs/artifacts/0000000_firmware.elf) contains debug free diagnostics and assertion support. Preserve B0 as a historical minimal-timer observation. It cannot serve as a debug-disabled production reference. Its exact historical command, independent run provenance and measurement uncertainty remain unresolved.

## Verification boundaries

| Evidence | Verified units |
|---|---|
| [S0.2d](../stage0_results/s02d_target_validation_20261217_104214/) | One Debug validation build, `0000101`, six preserved checksums. Physical validation pending. |
| [S0.3a](../stage0_results/s03a_4lqQIZ/) | Two isolated builds, 38 Core C units inspected per build, two allocator objects reproduced. |
| [S0.3b](../stage0_results/s03b_w5wPtO/) | 34 focused checks comprising 12 executable probes and 22 expected compilation failures. Separately, 50/50 existing host behavioral cases passed untraced. |
| [S0.3c](../stage0_results/s03c_ETlUtY/) | Expanded focused suite 38/38 comprising 12 executable probes and 26 expected failures. Independent settings B and D above each passed 25 behavioral cases, 50 total across 30 executable launches. |
| [S0.3c target verification](../stage0_results/s03c_ETlUtY/README.md) | 7/7 cross-builds with zero errors or warnings. 364 translation-unit probes, 52 per build including 23 VM configuration consumers and 25 exposing assert. Full allocator replay matched 7/7 byte for byte. |

The S0.3c behavioral logs call examples B and D settings A and B respectively. The focused suite extends the previous suite. Counts across checkpoints overlap. Host behavioral campaigns reported no new sanitizer findings with alignment checks excluded. Physical STM32 memory validation and fatal OOM verification remain pending. See the [defect register](handover/06-known-defects.md).
