# Run mruby/c Profiler

## A. What do you want to do?

| Goal | Start here |
|---|---|
| Open Studio without hardware | [Install once](#b-first-time-installation), then [explore the demo](#d-hardware-free-demo) |
| Use Ubuntu on Windows | [WSL2 setup](#ubuntu-on-wsl2) or [test a ZIP](#test-a-candidate-zip-in-wsl) |
| Open an existing capture.txt | [Import a recording](#e-import-an-existing-uart-recording) |
| Run the included firmware | [Build an example](#f-profile-the-included-ruby-programs) |
| Profile my Ruby code | [Create a task](#g-profile-your-own-ruby-programs) |
| Compare and export measurements | [Compare and export](#compare-and-export) |

## B. First-time installation

Choose **one** system. Studio needs Python 3.11+ and Internet access for setup. It installs its own packages in `.profiler-venv`. No activation is needed. You can complete sections B–E without hardware, Ruby or STM32 software.

The commands below are for a published checkout. For a candidate ZIP, skip the clone and use the [ZIP steps](#test-a-candidate-zip-in-wsl). Only the Fedora workflow has been exercised locally.

### Ubuntu or Debian

Use the Linux terminal on Ubuntu 24.04+ or Debian 12+. Install Git, Python, [venv](https://packages.ubuntu.com/noble/python3-venv) and pip.

```bash
cd ~
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples --no-browser
```

Setup prints `Ready.` Studio prints its address, usually http://127.0.0.1:8765/. Open the printed link in your browser.

### Fedora

Use the Fedora terminal. Install Git, Python and [pip](https://packages.fedoraproject.org/pkgs/python-pip/python3-pip/).

```bash
cd ~
sudo dnf install git python3 python3-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples
```

Setup prints `Ready.` Studio prints its address, usually http://127.0.0.1:8765/. If the browser stays closed, open the printed link.

### Arch Linux

Use the Arch terminal. The command updates the system and installs Git, Python and [pip](https://archlinux.org/packages/extra/any/python-pip/).

```bash
cd ~
sudo pacman -Syu --needed git python python-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples
```

Setup prints `Ready.` Studio prints its address, usually http://127.0.0.1:8765/. Open that link if needed.

### Windows CMD

Use **Command Prompt** on Windows 10/11. Install Git and Python with WinGet.

```cmd
winget install --id Git.Git -e --source winget
winget install --id Python.Python.3.13 -e --source winget
```

If WinGet is missing, use [Git for Windows](https://git-scm.com/install/windows) and [Python for Windows](https://www.python.org/downloads/windows/). Include pip and the Python launcher. Close CMD and open a new CMD window.

```cmd
cd /d "%USERPROFILE%"
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
py -3 profiler.py setup
py -3 profiler.py examples
```

Setup prints `Ready.` Studio prints its address, usually http://127.0.0.1:8765/. Use the printed link in your Windows browser. WSL is optional.

### Ubuntu on WSL2

**Windows PowerShell as administrator**, only if Ubuntu is missing. Follow [Microsoft’s WSL instructions](https://learn.microsoft.com/en-us/windows/wsl/install), restart if prompted, then open Ubuntu and create your Linux user.

```powershell
wsl --install -d Ubuntu-24.04
```

If Ubuntu is already installed, run `wsl -l -v` in PowerShell to check for version 2. Open **Ubuntu** from Start. Run `python3 --version` if Python is already installed. Ubuntu 22.04’s default Python is too old for this launcher.

**Ubuntu terminal**, for a published checkout. Keep the project in your [Linux home directory](https://learn.microsoft.com/en-us/windows/wsl/filesystems) under `~`. This keeps the Python environment on Linux.

```bash
cd ~
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git clone https://github.com/Krishiv23/mrubyc-profiler.git
cd mrubyc-profiler
python3 profiler.py setup
python3 profiler.py examples --no-browser
```

Setup prints `Ready.` Studio prints its address, usually http://127.0.0.1:8765/. Leave Ubuntu running. Paste the printed URL into Edge, Firefox or Chrome **on Windows**. [WSL normally forwards localhost](https://learn.microsoft.com/en-us/windows/wsl/networking). You do not need a Linux browser.

### Test a candidate ZIP in WSL

Use this route **instead of Git** before release. In the Ubuntu terminal, create a fresh folder and open it in Windows Explorer.

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
mkdir ~/profiler-test
cd ~/profiler-test
explorer.exe .
```

Copy `mrubyc-profiler-0.2.0-candidate.zip` into that Explorer window. Leave it zipped. Return to Ubuntu and run the following.

```bash
cd ~/profiler-test
python3 -m zipfile -e mrubyc-profiler-0.2.0-candidate.zip .
cd mrubyc-profiler
python3 profiler.py --version
python3 profiler.py setup
python3 profiler.py examples --no-browser
```

Expect `0.2.0`, then `Ready.` and a URL. Open that URL in Windows. For future launches use `cd ~/profiler-test/mrubyc-profiler` in place of the folder below.

## C. Launch from a new terminal

**Linux or Ubuntu on WSL2**

```bash
cd ~/mrubyc-profiler
python3 profiler.py studio --no-browser
```

**Windows CMD**

```cmd
cd /d "%USERPROFILE%\mrubyc-profiler"
py -3 profiler.py studio
```

Open the printed address and keep the terminal running. Press **Ctrl+C** there to stop Studio. Your imports persist. Closing the browser alone leaves the server running.

## D. Hardware-free demo

The first-time commands already load two historical recordings. If the list is empty, stop Studio and run `python3 profiler.py examples --no-browser` or `py -3 profiler.py examples` from the project folder. Repeating the command reuses existing samples.

Select **five_task_run_01.txt** under **Sessions** and choose report 1. The four occurrences in this file repeat one observation.

| Tab | What to look for |
|---|---|
| **Overview** | Total cycles, elapsed time and opcode fetches |
| **Tasks** | The method task accounts for about 56.8% of tracked VM cycles |
| **Opcodes** | Select OP_SSEND to see its count and measured cycles |
| **Memory** | Compare allocation traffic with peak live bytes |
| **Scheduler** | Check dispatches, voluntary yields and preemption requests |

### Compare and export

1. Open **Compare**. Set **BASELINE** to report 1 of **five_task_run_01.txt** and **CANDIDATE** to report 1 of **five_task_arithmetic_2x.txt**.
2. Click **Compare sessions**. Whole benchmark cycles increase by 4,744,021. The workload changed, so this difference alone cannot establish a speedup.
3. Click **Save comparison**, then **Download JSON** or **Download CSV**.
4. For a report on one file, select it again. Open **Reports**, check the filename and click **Generate report**. Download **index.html** for a readable report, or choose Markdown, JSON or CSV. **Verify pinned inputs** checks the saved report against its inputs.

## E. Import an existing UART recording

1. [Launch Studio](#c-launch-from-a-new-terminal). You can use an empty library.
2. Choose **File → Import UART capture**. Keep **Legacy UART or Picocom text**, select `capture.txt` and click **Import**.
3. If Studio runs in WSL and your browser runs on Windows, use the Windows file picker to select the file directly from Downloads or another Windows folder. No copying into Ubuntu or USB forwarding is needed.
4. Pick the report occurrence. Inspect **Overview**, **Tasks**, **Opcodes**, **Memory** and **Scheduler**. Check **Validation** for missing or inconsistent fields.
5. Repeat the import with a different recording. [Compare and export](#compare-and-export) using your two filenames. Reimporting identical bytes selects the saved file.

## F. Profile the included Ruby programs

Use **native Linux or Windows** for firmware and serial work. Keep CubeIDE and the compiler on the same system, using the same project folder.

**Shortest route to the board:** The original five tasks are already compiled. For a fresh copy, skip to [Build and flash](#build-and-flash). To compile a single example yourself, follow the steps below.

### Install mrbc on Linux

The Ruby compiler is part of [mruby 4.0.0](https://github.com/mruby/mruby/releases/tag/4.0.0). Install build tools with **one** command for your distribution.

```bash
# Ubuntu or Debian
sudo apt install -y build-essential ruby rake
```

```bash
# Fedora
sudo dnf install gcc gcc-c++ make binutils ruby ruby-devel rubygem-rake
```

```bash
# Arch Linux
sudo pacman -S --needed base-devel ruby ruby-rake
```

In the project folder, [build mruby](https://github.com/mruby/mruby/blob/4.0.0/doc/guides/compile.md) once. This creates a separate folder next to the profiler.

```bash
git clone --branch 4.0.0 --depth 1 --recurse-submodules https://github.com/mruby/mruby.git ../mruby-4
(cd ../mruby-4 && rake)
export MRBC="$(cd ../mruby-4 && pwd)/build/host/bin/mrbc"
"$MRBC" --version
python3 profiler.py compile workloads/examples/arithmetic.rb
```

### Install mrbc on Windows

Install [RubyInstaller with Devkit](https://rubyinstaller.org/downloads/) and [Visual Studio 2022 Build Tools](https://visualstudio.microsoft.com/downloads/) with **Desktop development with C++**, MSVC and the Windows SDK. Open **x64 Native Tools Command Prompt for VS 2022**. This uses [mruby’s Windows build configuration](https://github.com/mruby/mruby/blob/4.0.0/.github/workflows/build.yml).

```cmd
cd /d "%USERPROFILE%\mrubyc-profiler"
git clone --branch 4.0.0 --depth 1 --recurse-submodules https://github.com/mruby/mruby.git ..\mruby-4
pushd ..\mruby-4
set "MRUBY_CONFIG=ci/msvc"
call rake
popd
set "MRBC=%CD%\..\mruby-4\build\host\bin\mrbc.exe"
"%MRBC%" --version
py -3 profiler.py compile workloads\examples\arithmetic.rb
```

Expect **mruby 4.0.0** and **Selected** followed by the path to `custom_tasks.h`. In a new terminal, repeat only the line setting `MRBC` from the profiler folder before compiling.

The arithmetic example sums 0 through 4,999. To run all five examples together, compile the directory with `python3 profiler.py compile workloads/examples` or `py -3 profiler.py compile workloads\examples`. The other tasks exercise branches, method calls, yielding and priority changes.

### Build and flash

1. Install [STM32CubeIDE](https://www.st.com/en/development-tools/stm32cubeide.html) and [STM32CubeProgrammer](https://www.st.com/en/development-tools/stm32cubeprog.html) from ST. Follow the vendor installers, including Linux USB rules where supplied. On Windows install the [ST-LINK driver](https://www.st.com/en/development-tools/stsw-link009.html) before connecting the board.
2. Open CubeIDE with a workspace outside the project. Choose **File → Import → General → Existing Projects into Workspace**. Select the `firmware` folder. Leave **Copy projects into workspace** unchecked.
3. Right-click the project and select **Build Configurations → Set Active → Release**. Keep the default legacy UART settings.
4. Press **F5**, then **Project → Clean** and **Project → Build Project**. Repeat after every workload change. Check for **Verified reviewed workload inputs**, zero errors and a new `firmware/Release/firmware.elf`. For the arithmetic example, check the Release map for `custom_arithmetic`.
5. Programming replaces the board’s existing application. Back it up and confirm you can restore it before proceeding. Connect your [NUCLEO-F401RE](https://www.st.com/en/evaluation-tools/nucleo-f401re.html) through its ST-LINK USB connector with a data cable.
6. In CubeProgrammer select **ST-LINK**, **SWD**, then **Connect**. Confirm the target is STM32F401RE. Stop if the identity differs or protection prevents access.
7. Open **Erasing & Programming**, select the new ELF, enable verification and choose **Start Programming**. Wait for successful verification and disconnect the programmer. Leave USB attached.
8. [Start recording](#h-record-uart) before pressing RESET to capture a complete run. [Import the file](#e-import-an-existing-uart-recording) and look for **arithmetic** in **Tasks**.

## G. Profile your own Ruby programs

First [set up mrbc](#f-profile-the-included-ruby-programs). In a text editor, save this as **workloads/user/sensor.rb** inside the profiler folder. On Windows check that the filename does not end in `.txt`.

```ruby
i = 0
sum = 0
while i < 100
  sum = sum + i
  i = i + 1
end
```

This adds 0 through 99. The result is 4,950. Studio measures the work and does not display local variables.

**Choose one command** from the table. Each successful command replaces the current task selection.

| Selection | Linux terminal | Windows CMD |
|---|---|---|
| Only sensor.rb | `python3 profiler.py compile workloads/user/sensor.rb` | `py -3 profiler.py compile workloads\user\sensor.rb` |
| All Ruby files in the folder | `python3 profiler.py compile workloads/user` | `py -3 profiler.py compile workloads\user` |
| Restore the original five tasks | `python3 profiler.py compile --restore` | `py -3 profiler.py compile --restore` |

For two tasks, save `Task.pass` in **workloads/user/worker.rb** and use the second row. The launcher writes C bytecode and a task list to `firmware/Core/mrubyc/custom_tasks.h`. Firmware creates and names the tasks automatically. If compilation fails, the last successful selection remains active.

- Use **one to five** files directly in the folder. They run as separate tasks, created in alphabetical order ignoring case.
- Use a lowercase `.rb` extension. Before it, use 1–15 ASCII letters, digits or underscores, starting with a letter. Avoid Windows device names and names differing only by case.
- All tasks share **30 KiB**. Each virtual machine has 110 register slots. Large arrays, deep recursion or unsupported Ruby features can fail even after compilation succeeds.
- Make tasks finish so the report can print. Back up your files separately. Git ignores the user folder’s Ruby programs.

After each change, compile again, [refresh, clean, build and flash](#build-and-flash), then [record UART](#h-record-uart). Choose **File → Import UART capture**, select the new file and click **Import**. Check **Tasks** for `sensor` and, if included, `worker`.

## H. Record UART

### Built-in recorder

1. Run the first command below. Identify the ST-LINK virtual COM port by checking the list before and after connecting USB. Substitute your actual port in the second command.
2. Run the second command from the project folder. The default is **115200 baud, 8 data bits, no parity, 1 stop bit**, with no flow control.

**Linux terminal**

```bash
python3 profiler.py ports
python3 profiler.py capture --port /dev/ttyACM0 --output capture.txt --preview
```

**Windows CMD**

```cmd
py -3 profiler.py ports
py -3 profiler.py capture --port COM3 --output capture.txt --preview
```

3. Wait for **Listening**. Press the board’s **RESET** button once. The firmware may print immediately.
4. Wait for **Total measured opcode cycles** and the final line of equals signs. Press **Ctrl+C**. Expect `1/1 framed legacy reports` for one complete run.
5. Find `capture.txt` in the folder where you ran the command. [Import it into Studio](#e-import-an-existing-uart-recording). Use a new filename for the next recording. Existing files are never overwritten.

The preview leaves the recorded bytes unchanged. The recorder sends no commands. [Some drivers can briefly change DTR or RTS when opening a port](https://pyserial.readthedocs.io/en/latest/pyserial_api.html).

### Manual text capture

Use a serial terminal instead of the built-in recorder. Select the same port and settings. Start plain text logging to `capture.txt` without timestamps or formatting, press RESET, wait for the final separator and stop logging. Close the terminal before using another recorder.

### Recording when Studio runs in WSL

**Record on Windows** with a serial terminal, or use the Windows commands above from a separate native Windows installation of the profiler. Save to Windows Downloads. In the Windows browser connected to Studio, select that file directly.

Windows COM ports do not automatically appear as Linux serial devices. Recording inside WSL requires a separate [USB passthrough setup](https://learn.microsoft.com/en-us/windows/wsl/connect-usb). Importing a file needs none of that.

## I. Troubleshooting

| Problem | What to do |
|---|---|
| Python missing or too old | Check `python3 --version` or `py -3 --version`. Use Python 3.11+. For a new WSL installation choose Ubuntu 24.04 or newer. |
| profiler.py not found | Run `ls` on Linux or `dir` in CMD. Open the folder containing both profiler.py and README.md. An older GitHub checkout may lack the launcher. |
| Setup failed | Check Internet access, pip and venv. Repeat your system’s install command and setup. Run `python3 profiler.py doctor --no-ports` or `py -3 profiler.py doctor --no-ports`. Optional tools can be absent. |
| Browser cannot connect | Keep the terminal running. Use the printed HTTP address. In WSL try `localhost` with the same port in Windows. |
| Port occupied | Studio picks another port. Read the new URL in the terminal. |
| mrbc missing | Repeat the MRBC setting in section F. Check the executable reports mruby 4.0.0. |
| Firmware build failed | Check that CubeIDE can run `python3` or `py -3`. Refresh, clean and rebuild. Check the first console error. Do not flash an old ELF. |
| Serial permission denied | On Linux check `ls -l /dev/ttyACM0` for your actual device and `id` for your groups. Ask your administrator for access to the device’s group, then sign out and back in. |
| Serial port busy | Close other serial monitors, including any open IDE console using that port. |
| Empty or incomplete file | Check baud and port. Start a new recording before RESET. Wait for all tasks to finish. |
| Unsupported capture | Use a UTF-8 legacy UART log up to 16 MiB. For an experimental M2 frame choose **File → Import M2 capture**. |
| Comparison unavailable | Check **Validation**. Select two distinct, complete, valid UART reports. Duplicate occurrences and partial reports cannot establish a comparison. |

### Advanced use

Normal recordings use legacy UART. Experimental SUMMARY/M2 uses a separate request protocol. Linux benchmark campaigns use synthetic clocks. See the [measurement specification](MEASUREMENT_SPECIFICATION.md) for interpretation and comparison limits.
