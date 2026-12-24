# mruby/c Profiler

mruby/c Profiler is an embedded profiling and analysis toolchain for the NUCLEO-F401RE. Firmware hooks measure application, task, scheduler and memory activity. Host tools preserve experiments, validate measurements, compare eligible observations and generate standalone reports. Profiler Studio imports and compares the existing UART report format.

The toolchain helps investigate where a small mruby/c application spends time, how its tasks behave and how allocation changes with a workload. Native benchmarks run the actual mruby/c scheduler and application code under a synthetic clock. They provide functional and count comparisons, with no STM32 timing claim.

```mermaid
flowchart LR
  A[Ruby workloads] --> B[mrbc bytecode]
  B --> C[mruby/c firmware or native runner]
  C --> D[M2 capture and journal]
  D --> E[validation and eligibility]
  E --> F[statistics and engineering report]
  G[Legacy UART report] --> H[Profiler Studio]
```

## Implemented capabilities

- Firmware modes retain legacy behavior by default. Explicit OFF and SUMMARY builds select bounded instrumentation. SUMMARY records VM dispatches, task cycles and completions, scheduler state and response observations, heap snapshots and allocation traffic.
- Legacy firmware profiling includes opcode frequencies and opcode cycle reports. Profiler Studio can import, inspect and compare compatible legacy UART sessions.
- The host pipeline binds workload and build identities, reserves one-use capture tokens, retains failures, checks M2 framing and measurement validity, and limits comparisons to eligible observations.
- A versioned native benchmark suite varies array allocation strategies and workload sizes. Matched observations support descriptive paired statistics. Reports export terminal, JSON, CSV, Markdown and standalone HTML views.

## Try it on Fedora

```bash
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
export PYTHONPATH=.:tests/stage2:studio/src:prototypes/stage1
export MRUBYC_BYTECODE=bundled
python3 -B profile_pipeline.py . all benchmarks
mkdir -p trial.demo
python3 -B profile_pipeline.py ./trial.demo/run suite bench-prepare
python3 -B profile_pipeline.py ./trial.demo/run suite bench-run
python3 -B profile_pipeline.py ./trial.demo/run suite report --out ./trial.demo/report
```

Use a new `trial.*` directory for each run. The complete procedure, expected exit codes and optional compiler workflow are in [HOW_TO_RUN.md](HOW_TO_RUN.md).

## Layout

`firmware/` contains the STM32CubeIDE project and vendored mruby/c, CMSIS and HAL code. `studio/` contains the current FastAPI application. `benchmarks/` contains versioned Ruby inputs and pinned bytecode. Root `profile_*.py` modules provide the host pipeline. `prototypes/stage1/` holds the maintained M2 schemas and decoder. `tests/` holds host and firmware regression fixtures.

The measurement definitions and safeguards are in [MEASUREMENT_SPECIFICATION.md](MEASUREMENT_SPECIFICATION.md). Legacy physical reports have their original semantics. Production SUMMARY capture repeatability, hardware timing, counter wrap, interrupt effects, stack use, UART cost and matched overhead still require physical qualification. Synthetic timing cannot establish target performance. Statistical hotspot sampling, event tracing and integration of the new pipeline into Studio are future work.

Fedora 45 was used for host verification. STM32CubeIDE and the NUCLEO-F401RE are optional for firmware work. The repository license is [LICENSE](LICENSE). Third-party notices are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), alongside unchanged vendored license files.
