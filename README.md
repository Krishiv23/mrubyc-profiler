# mruby/c Profiler

See where an embedded Ruby program spends its time and how it uses memory. Profiler Studio opens UART recordings in your browser. **[Try the two bundled recordings](#quick-start)** without a board, Ruby compiler or IDE.

![Profiler Studio displaying task measurements from a UART recording](images/studio.png)

## Features

- Inspect task timings, opcode counts, memory use and scheduler activity.
- Compare recordings and download tables or a standalone HTML report.
- Find expensive Ruby methods and lines in **Hotspots**. Select a function to see its contributing lines.
- Inspect dispatch, yield, sleep, wake and completion in **Timeline**.
- Compare linked Flash and RAM against OFF in **Overhead**, with separate matched execution trials.
- Compile your own Ruby tasks and record UART from the command line.

## Supported platforms

Python 3.11+ is required. Fedora 45 was tested locally. CI targets Ubuntu and Windows Server 2022. Other platforms remain unverified for this version.

| Platform | Evidence |
|---|---|
| Fedora | Local tests and cross-build |
| Ubuntu / Debian | Ubuntu CI configured, Debian unverified |
| Arch Linux | Unverified |
| Windows CMD | Server CI configured, desktop unverified |

The firmware targets the NUCLEO-F401RE with STM32F401RE, onboard ST-LINK and 115200 8N1 UART. The firmware was cross-built on Linux. Recording was tested with simulated devices.

## Quick start

Use the Ubuntu / Debian commands below. Other systems are covered in [HOW_TO_RUN.md](HOW_TO_RUN.md#2-install-and-run-for-the-first-time).

### Ubuntu 24.04+ / Debian 12+

Run these commands in the Ubuntu or Debian terminal:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples --no-browser
```

Keep the terminal open and use your browser to open the URL printed there. Select **five_task_run_01.txt → Tasks**. Stop with **Ctrl+C**.

Run `python3 profiler.py demo --no-browser` (Windows CMD `py -3 profiler.py demo --no-browser`) to [explore the new views](HOW_TO_RUN.md#13-hotspots-timeline-and-overhead). The demo uses real host interpreter runs with synthetic ticks and a separate STM32 linked-image comparison. Linux host tests, Chromium checks and STM32 cross-builds have been performed. Board timing, interrupt impact and complete working set remain unqualified.

## Profile your own Ruby code

Use [mruby](https://github.com/mruby/mruby) 4.0.0 and set `MRBC` as shown in the guide. Run `python3 profiler.py compile workloads/user/main.rb` to select your program before building in STM32CubeIDE.

1. [Build an example](HOW_TO_RUN.md#6-compile-an-included-ruby-program) or [add your own Ruby files](HOW_TO_RUN.md#7-write-and-compile-your-own-ruby-program).
2. Program the board, start [recording UART](HOW_TO_RUN.md#9-record-uart-output), then reset the board.
3. Choose **File → Import UART capture** in Studio. Open **Compare** for two recordings or **Reports** for one.

## Repository structure

| Location | Contents |
|---|---|
| `profiler.py` | Setup, Studio, compiler and recorder commands |
| `studio/` | Browser application and sample recordings |
| `workloads/` | Ruby examples and your local programs |
| `firmware/` | STM32CubeIDE project and mruby/c runtime |
| `profiler_core/` | Compiler, acquisition, measurement contracts and reports |
| `tests/` | Automated checks and compatibility fixtures |

## Documentation

[Installation and user guide](HOW_TO_RUN.md) · [Measurement definitions](MEASUREMENT_SPECIFICATION.md)

## Limitations

The board runs up to five configured tasks in a shared memory pool. Timings include profiler work and interrupts. Experimental SUMMARY timing still needs hardware validation.

## License

[BSD 3-Clause](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
