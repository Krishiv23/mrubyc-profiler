"""Local mruby/c Profiler developer tools. See HOW_TO_RUN.md."""
import argparse
import importlib.metadata
import math
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".profiler-venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STUDIO = ROOT / "studio"
sys.path[:0] = [str(ROOT / p) for p in ("studio/src", "prototypes/stage1", "tests/stage2")]
from mrubyc_profiler_studio import __version__


def setup(args):
    import venv
    if ENV.is_symlink() or (ENV.exists() and not (ENV / "pyvenv.cfg").is_file()):
        raise ValueError(f"Check existing directory {ENV}. Expected a private Python environment.")
    if not PYTHON.exists():
        venv.create(ENV, with_pip=True)
    files = ["requirements-dev"] if args.dev else ["requirements"]
    if not args.dev and not args.offline_only:
        files.append("requirements-serial")
    subprocess.run([PYTHON, "-m", "pip", "install", *[v for f in files
                    for v in ("-r", STUDIO / (f + ".txt"))]], check=True)
    subprocess.run([PYTHON, "-m", "pip", "check"], check=True)
    print("Ready. Run profiler.py doctor or profiler.py examples.")


def ports():
    from serial.tools import list_ports
    devices = sorted(list_ports.comports())
    for device in devices:
        print(device.device, device.description)
    if not devices:
        print("OPTIONAL No serial devices found. File import remains available.")


def doctor(args):
    import workload_tools
    print("PASS", platform.system(), platform.release(), "Python", platform.python_version())
    good = Path(sys.prefix) == ENV
    print("PASS" if good else "MISSING", "Studio environment", ENV, "- profiler.py setup")
    for line in (STUDIO / "requirements.txt").read_text().splitlines():
        name, version = line.split("==")
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            actual = None
        print("PASS" if actual == version else "INCOMPATIBLE" if actual else "MISSING",
              "Studio/import", line, "found", actual)
        good &= actual == version
    try:
        from mrubyc_profiler_studio.web import app, service
        root = service.private_store()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryFile(dir=root) as probe:
            probe.write(b"test")
        print("PASS Studio import/storage", root)
    except Exception as exc:
        good = False
        print("MISSING Studio runtime or writable store", exc, "See HOW_TO_RUN.md")
    web = STUDIO / "src/mrubyc_profiler_studio/web"
    import re
    index = web / "templates/index.html"
    assets = re.findall(r'/static/([\w.-]+)', index.read_text(encoding="utf8")) if index.exists() else []
    valid = bool(assets) and all((web / "static" / f).is_file() for f in assets)
    good &= valid
    print("PASS" if valid else "MISSING", "Studio frontend", assets)
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 8765))
            print("PASS loopback port 8765")
    except OSError as exc:
        print("WARNING", exc, "Studio will try another port")
    try:
        compiler, version = workload_tools.compiler(args.mrbc)
        workload_tools.probe(compiler)
        print("PASS custom Ruby", compiler, version, "RITE0400 probe")
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print("OPTIONAL" if isinstance(exc, FileNotFoundError) else "INCOMPATIBLE",
              "custom Ruby", exc, "See HOW_TO_RUN.md")
    for group, names in [("Linux native", ["gcc", "make", "nm", "objcopy"]),
                         ("STM32", ["stm32cubeide", "arm-none-eabi-gcc", "STM32_Programmer_CLI"])]:
        for name in names:
            path = shutil.which(name)
            print("PASS" if path else "OPTIONAL", group, path or name + " outside PATH or absent")
    print("UNVERIFIED hardware and native execution. See HOW_TO_RUN.md")
    try:
        import serial
        print("PASS recording pyserial", serial.VERSION)
        if args.no_ports:
            print("UNVERIFIED serial discovery disabled")
        else:
            ports()
    except (ImportError, OSError, AttributeError) as exc:
        print("OPTIONAL recording", exc, "Run profiler.py setup and check permissions")
    return 0 if good else 1


def capture(args):
    import serial
    from mrubyc_profiler_studio.importer.report_splitter import split_reports
    if args.baud <= 0 or not math.isfinite(args.timeout) or args.timeout < 0:
        raise ValueError("Expected positive baud and nonnegative idle timeout")
    # Reserve before touching the adapter. Never truncate an earlier recording.
    with args.output.open("xb") as out:
        link = serial.Serial(port=None, baudrate=args.baud, bytesize=8, parity="N",
                             stopbits=1, timeout=args.timeout or 0.25)
        link.port = args.port
        link.dtr = link.rts = False
        if os.name == "posix":
            link.exclusive = True
        try:
            link.open()
            print("Listening. Reset manually if needed. Ctrl+C to finish.", flush=True)
            while True:
                data = link.read(min(4096, link.in_waiting or 1))
                if not data and args.timeout:
                    break
                out.write(data)
                out.flush()
                if args.preview and data:
                    print(data.decode("utf8", "replace").replace("\x1b", "[ESC]"), end="", flush=True)
        except KeyboardInterrupt:
            pass
        except (OSError, serial.SerialException) as exc:
            raise ValueError(f"{exc}. Check port, cable, permissions and other recorders. "
                             f"Retained {out.tell()} bytes at {args.output}") from exc
        finally:
            link.close()
    size = args.output.stat().st_size
    if not size:
        raise ValueError("Empty recording. Check baud and reset after opening.")
    if size > 16 * 1024**2:
        raise ValueError("Recording preserved but exceeds the Studio 16 MiB import limit")
    raw = args.output.read_bytes()
    if raw.startswith(b"OBS"):
        from profile_observe import parse
        data = parse(raw)
        print(size, "bytes retained,", data["recorded"], "records,", data["dropped"], "lost")
        return
    reports = split_reports(raw.decode("utf8", "replace")).reports
    count = sum(r.complete for r in reports)
    print(f"\n{size} bytes retained, {count}/{len(reports)} framed legacy reports")
    if not count or count != len(reports):
        raise ValueError("Missing or incomplete legacy report. Inspect retained file in Studio.")


def main():
    if sys.version_info < (3, 11):
        raise ValueError("INCOMPATIBLE Python. Install Python 3.11 or later.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("setup", help="create or update local dependencies")
    group = install.add_mutually_exclusive_group()
    group.add_argument("--offline-only", action="store_true", help="omit serial recording support")
    group.add_argument("--dev", action="store_true", help="include regression tools")
    check = commands.add_parser("doctor", help="check local prerequisites")
    check.add_argument("--no-ports", action="store_true")
    check.add_argument("--mrbc")
    annotate = commands.add_parser("annotate", help="bind OBS1 capture to map and optional source files")
    annotate.add_argument("capture", type=Path)
    annotate.add_argument("mapping", type=Path)
    annotate.add_argument("--source", type=Path)
    annotate.add_argument("--output", type=Path, required=True)
    overhead = commands.add_parser("overhead", help="compare verified OFF and enabled build bundles")
    overhead.add_argument("images", nargs="+", type=Path)
    overhead.add_argument("--attempts", type=Path)
    overhead.add_argument("--output", type=Path, required=True)
    for name in ("studio", "examples", "demo"):
        launch = commands.add_parser(name, help="launch Studio" + (" with historical UART examples" if name == "examples" else ""))
        launch.add_argument("--store", type=Path)
        launch.add_argument("--port", type=int, default=8765)
        launch.add_argument("--no-browser", action="store_true")
        launch.add_argument("--evidence", action="append", default=[])
    build = commands.add_parser("compile", help="select Ruby tasks or restore defaults")
    choice = build.add_mutually_exclusive_group(required=True)
    choice.add_argument("source", type=Path, nargs="?")
    choice.add_argument("--restore", action="store_true")
    build.add_argument("--mrbc")
    build.add_argument("--mode", choices=["legacy","off","hotspot","trace"], default="legacy")
    build.add_argument("--interval", type=int, default=1, help="SysTick services per sample")
    build.add_argument("--capacity", type=int, default=512)
    build.add_argument("--map", type=Path)
    commands.add_parser("ports", help="list available serial devices")
    record = commands.add_parser("capture", help="record passive raw UART")
    record.add_argument("--port", required=True)
    record.add_argument("--baud", type=int, default=115200)
    record.add_argument("--output", type=Path, required=True)
    record.add_argument("--timeout", type=float, default=0, help="idle seconds, 0 waits for Ctrl+C")
    record.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.command == "setup":
        return setup(args)
    if args.command in ("annotate", "overhead"):
        if args.command == "annotate":
            from profile_observe import package
            from workload_tools import discover
            payload = package(args.capture.read_bytes(), args.mapping.read_bytes(),
                              discover(args.source) if args.source else [])
        else:
            import json
            from profile_overhead import compare
            payload = compare(args.images, json.loads(args.attempts.read_bytes()) if args.attempts else None)
        with args.output.open("xb") as out:
            out.write(payload)
        print("Import in Studio", args.output)
        return
    if args.command == "compile":
        import workload_tools
        return workload_tools.select(args.source, args.mrbc, args.mode, args.interval, args.capacity, args.map)
    if Path(sys.prefix) != ENV:
        if PYTHON.is_file():
            cmd = [str(PYTHON), str(ROOT / "profiler.py"), *sys.argv[1:]]
            if os.name == "nt":
                # Windows exec detaches from CMD. Wait for the foreground recorder/server.
                child = subprocess.Popen(cmd)
                try:
                    return child.wait()
                except KeyboardInterrupt:
                    return child.wait()
            os.execv(str(PYTHON), cmd)
        if args.command != "doctor":
            raise ValueError("Missing environment. Run profiler.py setup first.")
    if args.command == "doctor":
        return doctor(args)
    if args.command == "ports":
        return ports()
    if args.command == "capture":
        return capture(args)
    if args.store:
        os.environ["MRUBYC_STUDIO_STORE"] = str(args.store.resolve())
    if args.command == "demo":
        from mrubyc_profiler_studio.web.service import ingest
        if not args.store:
            from mrubyc_profiler_studio.web.service import private_store
            os.environ["MRUBYC_STUDIO_STORE"] = str(private_store() / "observation-demo")
        for name in ("native-hotspot.obs", "native-timeline.obs", "linked-overhead.obs"):
            print(name, ingest("observation", (STUDIO/"tests/fixtures"/name).read_bytes(), name))
    if args.command in ("examples", "demo"):
        from mrubyc_profiler_studio.web.service import ingest
        for name in ("five_task_run_01.txt", "five_task_arithmetic_2x.txt"):
            path = STUDIO / "tests/fixtures" / name
            print(name, ingest("uart", path.read_bytes(), name), flush=True)
    from studio import run
    sys.argv = ["studio/run.py", "--port", str(args.port)]
    if not args.no_browser:
        sys.argv.append("--browser")
    for entry in args.evidence:
        sys.argv.extend(["--evidence", entry])
    run.main()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ImportError, OSError, ValueError, subprocess.SubprocessError) as error:
        print("Error:", error, file=sys.stderr)
        if isinstance(error, (ImportError, subprocess.CalledProcessError)):
            print("Check venv, pip and network access, then run profiler.py setup.", file=sys.stderr)
        sys.exit(2)
