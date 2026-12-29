# mruby/c Profiler

See where an embedded Ruby program spends its time and how it uses memory. Profiler Studio opens UART recordings in your browser. **[Try the two bundled recordings](#quick-start)** without a board, Ruby compiler or IDE.

![Profiler Studio displaying task measurements from a UART recording](images/studio.png)

## Main features

- Inspect task timings, opcode counts, memory use and scheduler activity.
- Compare recordings and download tables or a standalone HTML report.
- Compile your own Ruby tasks and record UART from the command line.

## Platforms and hardware

**v0.2.0 candidate** · Tested locally on Fedora 45 with Python 3.15. Ubuntu, Debian, Arch, Ubuntu on WSL2 and native Windows 10/11 are intended targets. Their instructions have been reviewed but not run locally. Python 3.11 or newer is required.

The firmware targets the NUCLEO-F401RE with STM32F401RE, onboard ST-LINK and 115200 8N1 UART. The firmware was cross-built on Linux. Recording was tested with simulated devices.

## Quick start

Choose one block. **Testing an unpublished ZIP?** Use the [WSL ZIP instructions](HOW_TO_RUN.md#test-a-candidate-zip-in-wsl) instead of cloning.

### Ubuntu 24.04+ or Debian 12+, including Ubuntu on WSL2

Run in the Linux terminal. Open the printed URL yourself, using your Windows browser for WSL.

```bash
cd ~
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples --no-browser
```

### Fedora

```bash
cd ~
sudo dnf install git python3 python3-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples
```

### Arch Linux

```bash
cd ~
sudo pacman -Syu --needed git python python-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples
```

### Windows CMD

Install [Git](https://git-scm.com/install/windows) and [Python with the py launcher](https://www.python.org/downloads/windows/), then open a new CMD window.

```cmd
cd /d "%USERPROFILE%"
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
py -3 profiler.py setup
py -3 profiler.py examples
```

Keep the terminal open. Studio normally uses http://127.0.0.1:8765/. Follow the URL it prints. Select **five_task_run_01.txt → Tasks**. Stop with **Ctrl+C**.

## Profile a program

1. [Build an example](HOW_TO_RUN.md#f-profile-the-included-ruby-programs) or [add your own Ruby files](HOW_TO_RUN.md#g-profile-your-own-ruby-programs).
2. Program the board, start [recording UART](HOW_TO_RUN.md#h-record-uart), then reset the board.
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

## Known limitations

The board runs up to five configured tasks in a shared memory pool. Timings include profiler work and interrupts. Experimental SUMMARY timing still needs hardware validation.

## License

[BSD 3-Clause](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
