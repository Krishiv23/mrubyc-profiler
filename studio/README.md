# mruby/c Profiler Studio

Profiler Studio is the host-side analysis application for
the mruby/c embedded profiler.

It imports UART profiling reports, validates profiling
sessions, compares measurements and exports results.

## Requirements

- Python 3.10 or newer
- pip

## Installation

Run these commands from the repository root:

    python3 -m venv .venv

    .venv/bin/python -m pip install \
        -r studio/requirements.txt

## Start the application

    PYTHONPATH=studio/src \
    .venv/bin/python -m uvicorn \
        mrubyc_profiler_studio.web.app:app \
        --host 127.0.0.1 \
        --port 8765

Open:

    http://127.0.0.1:8765/

The application runs locally.

## Run tests

Install development dependencies:

    .venv/bin/python -m pip install \
        -r studio/requirements-dev.txt

Run the test suite:

    PYTHONPATH=studio/src \
    .venv/bin/python -m pytest -v studio/tests

## Data directories

- `data/sessions/`: Imported profiling sessions and their source UART captures.
- `data/comparisons/`: Saved session comparisons.

Comparison exports are generated on demand by the API in JSON or CSV format; they are not maintained as separate repository files.

The documented arithmetic workload experiment is available at `../docs/experiments/arithmetic-workload-scaling.md`.
