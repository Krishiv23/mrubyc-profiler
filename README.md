# mruby/c Profiler

See where an embedded Ruby program spends its time and how it uses memory. Profiler Studio opens UART recordings in your browser. **[Try the two bundled recordings](#quick-start)** without a board, Ruby compiler or IDE.

![Profiler Studio displaying task measurements from a UART recording](images/studio.png)

## Features

- Inspect task timings, opcode counts, memory use and scheduler activity.
- Compare recordings and download tables or a standalone HTML report.
- Compile your own Ruby tasks and record UART from the command line.

## Supported platforms

Python 3.11+ is required. Fedora 45 was tested locally. Ubuntu and Windows Server 2022 passed CI. Debian, Arch, and desktop Windows are documented but were not run locally.

| Platform | Evidence |
|---|---|
| Fedora | Local tests and cross-build |
| Ubuntu / Debian | Ubuntu CI passed; Debian unverified |
| Arch Linux | Unverified |
| Windows CMD | Windows Server CI passed; desktop unverified |

The firmware targets the NUCLEO-F401RE with STM32F401RE, onboard ST-LINK and 115200 8N1 UART. The firmware was cross-built on Linux. Recording was tested with simulated devices.

## Quick start

Use the Ubuntu / Debian commands below. Other systems are covered in [HOW_TO_RUN.md](HOW_TO_RUN.md#2-install-and-run-for-the-first-time).

### Ubuntu 24.04+ / Debian 12+

Run in the Linux terminal. Open the printed URL if the browser does not open.

```bash
cd ~
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples
```

Keep the terminal open. Studio normally uses http://127.0.0.1:8765/. Follow the URL it prints. Select **five_task_run_01.txt → Tasks**. Stop with **Ctrl+C**.

## Profile your own Ruby code

1. [Build an example](HOW_TO_RUN.md#6-compile-an-included-ruby-program) or [add your own Ruby files](HOW_TO_RUN.md#7-write-and-compile-your-own-ruby-program).
2. Program the board, start [recording UART](HOW_TO_RUN.md#10-record-uart-output), then reset the board.
3. Choose **File → Import UART capture** in Studio. Open **Compare** for two recordings or **Reports** for one.

## Repository structure

| Location | Contents |
|---|---|
| `profiler.py` | Setup, Studio, compiler and recorder commands |
| `studio/` | Browser application and sample recordings |
| `workloads/` | Ruby examples and your local programs |
| `firmware/` | STM32CubeIDE project and mruby/c runtime |
| `benchmarks/`, `tests/` | Controlled workloads and automated checks |

## Documentation

[Installation and user guide](HOW_TO_RUN.md) · [Measurement definitions](MEASUREMENT_SPECIFICATION.md)

## Limitations

The board runs up to five configured tasks in a shared memory pool. Timings include profiler work and interrupts. Experimental SUMMARY timing still needs hardware validation.

## License

[BSD 3-Clause](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
