# Profiler Build Matrix (STM32CubeIDE)

This document describes the repeatable compile/link matrix used by `run_profiler_build_matrix.py`.

## Requirements

- Linux host with STM32CubeIDE installed.
- STM32CubeIDE `headless-build.sh` executable.
- `arm-none-eabi-size` available on `PATH`.
- Project checked out with the CubeIDE project under `firmware/`.
- Seven feature macros present exactly once in `firmware/Core/mrubyc_src/profiler_config.h`.
- Close the STM32CubeIDE GUI while the automation modifies `.cproject` and the shared project build directory.

The measured run used STM32CubeIDE 2.2.0, the `Release` configuration, and:

```text
/opt/st/stm32cubeide_2.2.0/headless-build.sh
```

## Configuration bit order

The script interprets each seven-character string in this exact order:

| Position | Macro | Feature |
|---:|---|---|
| 1 | `MRBC_ENABLE_OPCODE_COUNTING` | Opcode counting |
| 2 | `MRBC_ENABLE_OPCODE_CYCLE_PROFILING` | Opcode cycle profiling |
| 3 | `MRBC_ENABLE_TASK_PROFILING` | Task profiling |
| 4 | `MRBC_ENABLE_SCHEDULER_PROFILING` | Scheduler event profiling |
| 5 | `MRBC_ENABLE_ALLOC_EVENT_PROFILING` | Allocation event profiling |
| 6 | `MRBC_ENABLE_MEMORY_REPORT` | Memory reporting |
| 7 | `MRBC_ENABLE_MEMORY_VALIDATION` | Memory validation |

`1` means enabled; `0` means disabled. The default full-profiler profile is `1111110` (memory validation defaults off).

## Feature dependencies

Two combinations are currently rejected:

- Scheduler profiling cannot be enabled while task profiling is disabled.
- Memory validation cannot be enabled while allocation-event profiling is disabled.

Therefore there are 72 valid combinations out of 128 possible bit strings.

When task profiling is disabled, the script removes the GNU ld option `-Wl,--wrap=mrbc_vm_run` from `firmware/.cproject` for that build. It restores the original `.cproject` contents afterwards. The generated `firmware/Release/makefile` is not edited directly.

## Run the complete matrix

From the repository root:

```bash
python3 run_profiler_build_matrix.py \
  --headless /opt/st/stm32cubeide_2.2.0/headless-build.sh \
  --timeout 600
```

Run a representative subset first:

```bash
python3 run_profiler_build_matrix.py \
  --headless /opt/st/stm32cubeide_2.2.0/headless-build.sh \
  --configs 1111110,1111010,1110110,1100110,1100010,0000000,1111111 \
  --timeout 600
```

Useful options:

- `--configs`: comma-separated explicit 7-bit configurations.
- `--limit N`: run only the first N configurations from the generated list.
- `--configuration Release`: select another CubeIDE build configuration if the project defines it.
- `--project-dir firmware`: override the CubeIDE project directory.
- `--report PATH`: choose the summary report path.
- `--timeout 600`: set per-build timeout in seconds.
- `--dry-run`: list configurations without building.

## What it records

For every configuration, the script records:

- build pass/fail status;
- `text`, `data`, and `bss` sections;
- estimated flash (`text + data`);
- estimated static RAM (`data + bss`);
- elapsed build time;
- path to the individual build log.

It creates a timestamped text report and a sibling `*_logs/` directory. Each configuration is built using a fresh temporary headless workspace and `-cleanBuild`.

## Safety and restoration behavior

Before starting, the script saves copies of the original `profiler_config.h` and `.cproject` in the log directory. It restores both files in a `finally` block, including on ordinary build failures and Ctrl-C. After restoration, it runs one final clean build using the original files so that the final ELF matches the restored configuration.

This restoration behavior does not protect against power loss, forced process termination (`kill -9`), or filesystem failure. The saved `.original` copies in the log directory are recovery backups. Do not run this automation concurrently with the CubeIDE GUI or another build process against the same project directory.

## Interpreting results

A passing build demonstrates compile/link compatibility for that configuration. It does not prove runtime correctness, acceptable instrumentation overhead, or valid UART output. Representative firmware images still need to be flashed and exercised on the target board.

For the 15 December 2026 run, the matrix completed 72/72 configurations successfully; the restored default build also passed. See [`reports/2026-12-15-stage1-worklog.md`](reports/2026-12-15-stage1-worklog.md) for complete measurements and remaining work.
