# Stage 1 Worklog — 15 December 2026

**Project:** mrubyc-profiler  
**Stage:** Measurement quality and overhead  
**Status:** Compile-time configurability and build-matrix validation completed; runtime overhead verification remains open.

## Executive summary

Today the profiler was reorganized around a central compile-time configuration header and the expanded configuration space was exercised using STM32CubeIDE headless clean builds. The matrix contained **72 valid configurations** after enforcing the two current feature dependencies. **All 72 builds passed**, and the script restored the original project configuration and completed a successful restoration build.

This is evidence of compile/link compatibility across the supported configurations. It is **not** evidence that every configuration has been exercised on the Nucleo board or that runtime instrumentation overhead has been measured.

## 1. Central configuration

Configuration is centralized in `firmware/Core/mrubyc_src/profiler_config.h`.

| Bit | Macro | Feature | Default |
|---:|---|---|---:|
| 1 | `MRBC_ENABLE_OPCODE_COUNTING` | Opcode execution counting | 1 |
| 2 | `MRBC_ENABLE_OPCODE_CYCLE_PROFILING` | Per-opcode dispatch/handler cycle measurement | 1 |
| 3 | `MRBC_ENABLE_TASK_PROFILING` | Task execution profiling and VM wrapper | 1 |
| 4 | `MRBC_ENABLE_SCHEDULER_PROFILING` | Yield, timeslice and preemption event counters | 1 |
| 5 | `MRBC_ENABLE_ALLOC_EVENT_PROFILING` | Allocation/free/reallocation event accounting | 1 |
| 6 | `MRBC_ENABLE_MEMORY_REPORT` | Memory snapshots and report output | 1 |
| 7 | `MRBC_ENABLE_MEMORY_VALIDATION` | Allocation-accounting diagnostic routine | 0 |

Bit order used in the matrix: `opcode_count opcode_cycles task scheduler allocation_events memory_report memory_validation`.

Current dependencies enforced by the configuration header and matrix generator:

- Scheduler profiling requires task profiling (`scheduler=1` implies `task=1`).
- Memory validation requires allocation-event profiling (`validation=1` implies `allocation_events=1`).

These constraints reduce the 128 possible 7-bit combinations to **72 valid combinations**.

## 2. Implementation work recorded in the working tree

The end-of-session `git status` showed the following source changes and new files:

| Area | Files | Work represented |
|---|---|---|
| Configuration | `firmware/Core/mrubyc_src/profiler_config.h` (new), `vm_config.h` | Central feature switches; defaults preserve full profiling except memory validation, which defaults off. |
| Opcode instrumentation | `vm.c`, `opcode_cycle_profiler.c`, `opcode_cycle_profiler.h`, `opcode_report.c` | Conditional opcode counting/cycle collection and corresponding report sections. |
| Task and scheduler | `task_profiler.c`, `task_profiler.h`, `rrt0.c` | Conditional task profiling, scheduler event hooks and scheduler report fields. |
| Allocation events | `alloc.c`, `alloc.h` | Conditional allocation-event state, APIs and allocator instrumentation hooks. |
| Memory reporting | `memory_report.c`, `memory_report.h`, `start_mrubyc.c` | Memory reporting independently configurable from allocation-event reporting. |
| Memory validation | `memory_validation.c`, `memory_validation.h` (new) | Diagnostic code placed behind the validation feature switch. |
| Application integration | `start_mrubyc.c` | Optional profiler initialization, registration and report calls guarded while benchmark task creation and DWT timing remain available. |

**Review note:** this table describes the files shown as modified/untracked in the final working-tree status; it is not a substitute for reviewing the actual staged diff before committing.

## 3. Earlier opcode-only footprint experiment

Before expanding the configuration to all seven switches, four builds isolated the opcode instrumentation choices while the other profiler subsystems remained enabled.

| Configuration | Opcode counting | Opcode cycles | Text | Data | BSS | Flash (text + data) | Static RAM (data + BSS) |
|---|---:|---:|---:|---:|---:|---:|---:|
| A (`11`) | 1 | 1 | 88,424 | 1,132 | 38,688 | **89,556** | **39,820** |
| B (`01`) | 0 | 1 | 88,192 | 1,132 | 37,664 | **89,324** | **38,796** |
| C (`10`) | 1 | 0 | 87,760 | 1,132 | 36,640 | **88,892** | **37,772** |
| D (`00`) | 0 | 0 | 85,840 | 1,132 | 35,616 | **86,972** | **36,748** |

Observed BSS savings matched the expected counter arrays: opcode counting removed 1,024 bytes; opcode cycle profiling removed 2,048 bytes. Disabling both removed 3,072 bytes of BSS relative to A.

## 4. Full seven-switch build matrix

### Environment and result

- STM32CubeIDE headless builder: `/opt/st/stm32cubeide_2.2.0/headless-build.sh`
- CubeIDE project: `firmware`
- Build configuration: `Release`
- Size utility: `arm-none-eabi-size`
- Configurations queued: 72
- Build results: **72 passed, 0 failed**
- Matrix build time reported by the automation: **518.8 seconds**
- Restoration build: **passed**
- Restored default ELF: text 88,424 B; data 1,132 B; BSS 38,688 B; flash 89,556 B; static RAM 39,820 B.

Flash is calculated as `text + data`; static RAM is calculated as `data + bss`. These are section-based estimates from `arm-none-eabi-size`, not a substitute for checking the target linker memory map and runtime stack/heap high-water marks.

### All-configurations result table

| Configuration | Build | Text (B) | Data (B) | BSS (B) | Flash (B) | Static RAM (B) | Build (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `0000000` | PASS | 81,464 | 1,128 | 34,800 | 82,592 | 35,928 | 5.0 |
| `0000010` | PASS | 81,984 | 1,128 | 34,840 | 83,112 | 35,968 | 5.4 |
| `0000100` | PASS | 81,704 | 1,128 | 34,832 | 82,832 | 35,960 | 5.3 |
| `0000101` | PASS | 81,704 | 1,128 | 34,832 | 82,832 | 35,960 | 5.3 |
| `0000110` | PASS | 82,792 | 1,128 | 34,936 | 83,920 | 36,064 | 5.7 |
| `0000111` | PASS | 82,792 | 1,128 | 34,936 | 83,920 | 36,064 | 6.6 |
| `0010000` | PASS | 84,248 | 1,132 | 35,352 | 85,380 | 36,484 | 5.4 |
| `0010010` | PASS | 84,736 | 1,132 | 35,392 | 85,868 | 36,524 | 5.9 |
| `0010100` | PASS | 84,488 | 1,132 | 35,384 | 85,620 | 36,516 | 6.3 |
| `0010101` | PASS | 84,488 | 1,132 | 35,384 | 85,620 | 36,516 | 9.6 |
| `0010110` | PASS | 85,536 | 1,132 | 35,488 | 86,668 | 36,620 | 10.3 |
| `0010111` | PASS | 85,536 | 1,132 | 35,488 | 86,668 | 36,620 | 6.9 |
| `0011000` | PASS | 84,544 | 1,132 | 35,480 | 85,676 | 36,612 | 5.6 |
| `0011010` | PASS | 85,032 | 1,132 | 35,520 | 86,164 | 36,652 | 7.4 |
| `0011100` | PASS | 84,784 | 1,132 | 35,512 | 85,916 | 36,644 | 7.0 |
| `0011101` | PASS | 84,784 | 1,132 | 35,512 | 85,916 | 36,644 | 6.2 |
| `0011110` | PASS | 85,840 | 1,132 | 35,616 | 86,972 | 36,748 | 6.4 |
| `0011111` | PASS | 85,840 | 1,132 | 35,616 | 86,972 | 36,748 | 8.1 |
| `0100000` | PASS | 83,856 | 1,128 | 36,848 | 84,984 | 37,976 | 8.4 |
| `0100010` | PASS | 84,344 | 1,128 | 36,888 | 85,472 | 38,016 | 7.3 |
| `0100100` | PASS | 84,096 | 1,128 | 36,880 | 85,224 | 38,008 | 5.9 |
| `0100101` | PASS | 84,096 | 1,128 | 36,880 | 85,224 | 38,008 | 6.1 |
| `0100110` | PASS | 85,152 | 1,128 | 36,984 | 86,280 | 38,112 | 7.2 |
| `0100111` | PASS | 85,152 | 1,128 | 36,984 | 86,280 | 38,112 | 6.2 |
| `0110000` | PASS | 86,600 | 1,132 | 37,400 | 87,732 | 38,532 | 7.3 |
| `0110010` | PASS | 87,088 | 1,132 | 37,440 | 88,220 | 38,572 | 8.9 |
| `0110100` | PASS | 86,840 | 1,132 | 37,432 | 87,972 | 38,564 | 9.5 |
| `0110101` | PASS | 86,840 | 1,132 | 37,432 | 87,972 | 38,564 | 6.0 |
| `0110110` | PASS | 87,888 | 1,132 | 37,536 | 89,020 | 38,668 | 5.9 |
| `0110111` | PASS | 87,888 | 1,132 | 37,536 | 89,020 | 38,668 | 7.2 |
| `0111000` | PASS | 86,896 | 1,132 | 37,528 | 88,028 | 38,660 | 7.9 |
| `0111010` | PASS | 87,384 | 1,132 | 37,568 | 88,516 | 38,700 | 8.1 |
| `0111100` | PASS | 87,136 | 1,132 | 37,560 | 88,268 | 38,692 | 8.5 |
| `0111101` | PASS | 87,136 | 1,132 | 37,560 | 88,268 | 38,692 | 8.3 |
| `0111110` | PASS | 88,192 | 1,132 | 37,664 | 89,324 | 38,796 | 9.0 |
| `0111111` | PASS | 88,192 | 1,132 | 37,664 | 89,324 | 38,796 | 5.7 |
| `1000000` | PASS | 83,384 | 1,128 | 35,824 | 84,512 | 36,952 | 7.1 |
| `1000010` | PASS | 83,920 | 1,128 | 35,864 | 85,048 | 36,992 | 7.7 |
| `1000100` | PASS | 83,632 | 1,128 | 35,856 | 84,760 | 36,984 | 8.6 |
| `1000101` | PASS | 83,632 | 1,128 | 35,856 | 84,760 | 36,984 | 9.3 |
| `1000110` | PASS | 84,720 | 1,128 | 35,960 | 85,848 | 37,088 | 5.7 |
| `1000111` | PASS | 84,720 | 1,128 | 35,960 | 85,848 | 37,088 | 5.9 |
| `1010000` | PASS | 86,168 | 1,132 | 36,376 | 87,300 | 37,508 | 5.8 |
| `1010010` | PASS | 86,664 | 1,132 | 36,416 | 87,796 | 37,548 | 9.0 |
| `1010100` | PASS | 86,408 | 1,132 | 36,408 | 87,540 | 37,540 | 7.9 |
| `1010101` | PASS | 86,408 | 1,132 | 36,408 | 87,540 | 37,540 | 8.1 |
| `1010110` | PASS | 87,464 | 1,132 | 36,512 | 88,596 | 37,644 | 5.9 |
| `1010111` | PASS | 87,464 | 1,132 | 36,512 | 88,596 | 37,644 | 5.7 |
| `1011000` | PASS | 86,464 | 1,132 | 36,504 | 87,596 | 37,636 | 6.5 |
| `1011010` | PASS | 86,968 | 1,132 | 36,544 | 88,100 | 37,676 | 6.3 |
| `1011100` | PASS | 86,704 | 1,132 | 36,536 | 87,836 | 37,668 | 7.8 |
| `1011101` | PASS | 86,704 | 1,132 | 36,536 | 87,836 | 37,668 | 8.7 |
| `1011110` | PASS | 87,760 | 1,132 | 36,640 | 88,892 | 37,772 | 8.6 |
| `1011111` | PASS | 87,760 | 1,132 | 36,640 | 88,892 | 37,772 | 6.9 |
| `1100000` | PASS | 84,088 | 1,128 | 37,872 | 85,216 | 39,000 | 5.7 |
| `1100010` | PASS | 84,584 | 1,128 | 37,912 | 85,712 | 39,040 | 6.6 |
| `1100100` | PASS | 84,336 | 1,128 | 37,904 | 85,464 | 39,032 | 8.8 |
| `1100101` | PASS | 84,336 | 1,128 | 37,904 | 85,464 | 39,032 | 10.1 |
| `1100110` | PASS | 85,384 | 1,128 | 38,008 | 86,512 | 39,136 | 6.0 |
| `1100111` | PASS | 85,384 | 1,128 | 38,008 | 86,512 | 39,136 | 6.2 |
| `1110000` | PASS | 86,824 | 1,132 | 38,424 | 87,956 | 39,556 | 6.8 |
| `1110010` | PASS | 87,328 | 1,132 | 38,464 | 88,460 | 39,596 | 7.4 |
| `1110100` | PASS | 87,064 | 1,132 | 38,456 | 88,196 | 39,588 | 8.2 |
| `1110101` | PASS | 87,064 | 1,132 | 38,456 | 88,196 | 39,588 | 7.5 |
| `1110110` | PASS | 88,120 | 1,132 | 38,560 | 89,252 | 39,692 | 5.8 |
| `1110111` | PASS | 88,120 | 1,132 | 38,560 | 89,252 | 39,692 | 5.7 |
| `1111000` | PASS | 87,128 | 1,132 | 38,552 | 88,260 | 39,684 | 6.1 |
| `1111010` | PASS | 87,624 | 1,132 | 38,592 | 88,756 | 39,724 | 7.7 |
| `1111100` | PASS | 87,368 | 1,132 | 38,584 | 88,500 | 39,716 | 8.7 |
| `1111101` | PASS | 87,368 | 1,132 | 38,584 | 88,500 | 39,716 | 10.6 |
| `1111110` | PASS | 88,424 | 1,132 | 38,688 | 89,556 | 39,820 | 5.9 |
| `1111111` | PASS | 88,424 | 1,132 | 38,688 | 89,556 | 39,820 | 5.6 |

### Full versus minimal configuration

| Configuration | Meaning | Flash | Static RAM |
|---|---|---:|---:|
| `0000000` | All optional profiler features disabled | 82,592 B | 35,928 B |
| `1111110` | All profiler features enabled; validation disabled | 89,556 B | 39,820 B |

The full configuration therefore adds **6,964 B of flash** and **3,892 B of static RAM** compared with the all-off configuration on this build.

### Approximate marginal cost from paired matrix builds

The following values are the mean difference between otherwise matching configurations with one feature bit changed from 0 to 1, across the valid pairs available in the matrix. Text/flash deltas can vary with code elimination and linker garbage collection; treat these as observations for this toolchain/build, not fixed ABI costs.

| Feature enabled | Mean additional flash | Mean additional static RAM | Paired builds |
|---|---:|---:|---:|
| Opcode counting | ~1,079 B | 1,024 B | 36 |
| Opcode cycle profiling | ~1,514 B | 2,048 B | 36 |
| Task profiling | ~2,755 B | 556 B | 24 |
| Scheduler profiling | ~299 B | 128 B | 24 |
| Allocation event profiling | ~521 B | 64 B | 24 |
| Memory reporting | ~873 B | ~83 B | 36 |
| Memory validation | 0 B | 0 B | 24 |

For memory validation, turning the bit on did not change the linked image in any paired comparison. The likely explanation is that the diagnostic entry point is not referenced by the firmware execution path and the linker discards the unused function section. Confirm this against the final map file before treating validation as a working runtime mode.

## 5. Automation added

New script: `run_profiler_build_matrix.py`.

The script:

- generates the 72 configurations that satisfy the two dependencies;
- changes the seven macros in `profiler_config.h` for each build;
- removes `-Wl,--wrap=mrbc_vm_run` from `.cproject` only when task profiling is disabled;
- creates a fresh temporary headless workspace for each clean build;
- runs STM32CubeIDE `headless-build.sh` with `-cleanBuild`;
- extracts text/data/BSS from the resulting ELF using `arm-none-eabi-size`;
- saves a per-configuration log and a text summary;
- restores the original `profiler_config.h` and `.cproject` in a `finally` block;
- performs a final clean build after restoration.

Run instructions and options are documented separately in `docs/profiler-build-matrix.md`.

## 6. Verification completed

- The four opcode-only configurations built and produced the recorded section sizes.
- The full default configuration rebuilt to the original baseline size before the expanded matrix.
- All 72 valid combinations completed headless clean builds successfully.
- The automation restored `profiler_config.h` and `.cproject` and rebuilt the restored configuration successfully.
- `git diff --check` returned no whitespace errors at the end of the session.
- Final `git status` showed the intended source modifications plus the new script, report, generated build report and log directory; nothing had yet been committed.

## 7. Not completed / next work

1. **Runtime behavior verification:** flash representative configurations to the STM32 NUCLEO-F401RE and inspect UART output.
2. **Runtime overhead measurement:** collect repeated `Whole benchmark cycles` measurements for matched workloads/configurations, then report median and variation.
3. **Memory validation integration:** expose a deliberate diagnostic entry point or separate diagnostic build path. Do not execute validation inside the timed benchmark because its allocations would contaminate measurements.
4. **Task-profiler-off runtime validation:** confirm the firmware works without the GNU linker wrapper and that the actual scheduler behavior is unchanged.
5. **Documentation/release cleanup:** review staged diffs, document known measurement limitations, and decide which generated raw logs should be archived outside Git.

## 8. Measurement caveats

- The matrix validates compile/link compatibility, not runtime behavior for all 72 configurations.
- `0000000` still retains the DWT cycle-measurement mechanism used to measure the benchmark; it means all seven optional profiler features are off.
- The task wrapper and its linker flag must be enabled/disabled together.
- Memory validation is not yet demonstrated as executing in firmware.
- No runtime overhead numbers are reported in this worklog because the matrix did not flash or run the 72 images on hardware.
- Do not infer that a smaller ELF automatically means a faster workload; runtime overhead needs direct cycle measurements.

---

**End-of-day status:** compile-time configuration and automated build compatibility are demonstrated. Stage 1 remains open pending runtime overhead and measurement-quality experiments.
