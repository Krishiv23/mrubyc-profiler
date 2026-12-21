# mruby/c Profiler

An experimental profiling and analysis toolkit for [mruby/c](https://github.com/mrubyc/mrubyc) running on an STM32F401RE development board (NUCLEO-F401RE).

The repository contains two main components:

- **Firmware profiler:** instrumentation integrated into mruby/c to collect VM, opcode, task-scheduler and allocator measurements.
- **Profiler Studio:** a local web application for importing, inspecting and comparing profiler captures.

This is a research prototype, not a production-ready profiling framework.

## Hardware and environment

- Board: NUCLEO-F401RE
- MCU: STM32F401RE, ARM Cortex-M4
- Configured system clock: 84 MHz
- Firmware development environment: STM32CubeIDE
- Studio: Python, FastAPI and a browser-based interface

## Firmware instrumentation

The firmware includes:

- Opcode execution-frequency counters.
- Per-opcode cycle measurements.
- Per-task VM execution measurements, including dispatch counts and execution-cycle statistics.
- Task return and scheduler-event counters, including voluntary yields, time-slice expirations and scheduler preemption requests.
- Allocator event counters and memory-usage measurements.
- UART profiler reports for offline analysis.

### Measurement interpretation

Per-opcode cycle measurements include opcode dispatch and handler execution. They should not be interpreted as isolated intrinsic instruction costs.

Task measurements wrap VM execution and measure the time spent inside the VM run call.

The scheduler preemption metric counts requests; it does not independently prove that a context switch occurred.

Instrumentation itself adds runtime overhead. Measurements should therefore be interpreted in the context of the instrumentation configuration.

## Profiler Studio

Profiler Studio is a local FastAPI application that provides:

- Capture and session import.
- Report parsing and inspection.
- Opcode, task and memory views.
- Session comparison.
- JSON and CSV exports.

See [studio/README.md](studio/README.md) for installation and usage.

## Build firmware

Import the `firmware/` project into STM32CubeIDE and generate fresh Release Makefiles. Older generated Makefiles may still reference the original workspace. See [build isolation and reviewed bytecode](docs/stage0-corrective-maintenance.md).

After the build files have been generated, a command-line build can be run from the repository root:

    cd firmware/Release
    make clean
    make -j"$(nproc)" all

The generated Debug and Release build directories are excluded from version control.

## Run Profiler Studio

From the repository root:

    python3 -m venv .venv
    .venv/bin/python -m pip install -r studio/requirements.txt

    PYTHONPATH=studio/src \
      .venv/bin/python -m uvicorn \
      mrubyc_profiler_studio.web.app:app \
      --host 127.0.0.1 --port 8765

Open http://127.0.0.1:8765/ in your browser.

## Run tests

Install the development dependencies:

    .venv/bin/python -m pip install -r studio/requirements-dev.txt

Run the test suite:

    PYTHONPATH=studio/src \
      .venv/bin/python -m pytest -q studio/tests

## Repository layout

    firmware/
      Core/
        mrubyc/       Profiler instrumentation and benchmark programs
        mrubyc_src/   mruby/c runtime and instrumentation changes
      Drivers/        CMSIS and STM32 HAL components

    docs/
      experiments/   Experimental methodology and results

    profiler_capture/
      experiments/   Archived benchmark workload sources

    studio/
      src/            Profiler Studio application
      tests/          Parser, session and comparison tests
      data/
        sessions/     Imported sessions and source captures
        comparisons/ Saved comparison records

## Experimental data and limitations

The included arithmetic experiment compares a 5,000-iteration workload against a 10,000-iteration workload. The archived candidate and baseline sources are kept separately under `profiler_capture/experiments/arithmetic_2x/`.

The experiment methodology, results and limitations are documented in `docs/experiments/arithmetic-workload-scaling.md`. Raw UART captures are retained with their imported session records under `studio/data/sessions/`.

The saved experiment is based on individual captures, not repeated statistical trials. It should be treated as an initial measurement, not evidence of statistically established performance improvement or scaling.

Some imported session metadata, such as firmware revision and target identification, is unavailable. The comparison system reports compatibility warnings where appropriate.

The current project does not provide a complete scheduler execution trace, allocation-site attribution or a general-purpose profiling transport.

## Licensing

Original contributions in this repository are licensed under the BSD 3-Clause License; see [LICENSE](LICENSE). Third-party components retain their respective license terms and notices, which are not replaced by the repository license. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The upstream mruby/c license is retained under `firmware/Core/mrubyc_src/LICENSE`.
