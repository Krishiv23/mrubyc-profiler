#!/usr/bin/env python3
"""Capture one isolated CubeIDE build, or verify a saved evidence bundle offline."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

from run_profiler_build_matrix import BIT_FIELDS, WRAP_LINE_RE, check_build_copy, parse_size, set_header_config, valid_config

SCHEMA = "mrubyc-profiler/build/1"
VM = "Core/mrubyc_src/"
IDE = Path("/opt/st/stm32cubeide_2.2.0")
WORKLOADS = ("arithmetic", "control", "method", "preempt", "yield")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def dump(path, data):
    with path.open("x") as f:
        json.dump(data, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def sha(path):
    return digest(path.read_bytes())


def tree(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*"))
            if p.is_file() and p.relative_to(root).parts[0] not in ("Debug", "Release")}


def output(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).rstrip("\n")


def git(*args):
    return output("git", "--no-optional-locks", *args)


def repository():
    tracked = git("ls-files", "--", "firmware").splitlines()
    return dict(head=git("rev-parse", "HEAD"), branch=git("branch", "--show-current") or None,
                dirty=bool(git("status", "--porcelain")),
                firmware_changes=git("status", "--porcelain", "--untracked-files=all",
                                     "--", "firmware").splitlines(),
                tracked=[x.removeprefix("firmware/") for x in tracked])


def bytecode(path):
    match = re.search(r"const uint8_t (\w+)\[\] = \{([^}]*)\};", path.read_text())
    require(match, f"missing bytecode array in {path}")
    symbol, body = match.groups()
    require(re.fullmatch(r"(?:\s*0x[0-9a-fA-F]{2},)+\s*", body), "invalid byte literals")
    raw = bytes(int(v, 16) for v in body.split(",")[:-1])
    size = int.from_bytes(raw[8:12], "big")
    require(len(raw) >= 28 and raw[:8] == b"RITE0400" and size == len(raw)
            and raw[-8:] == b"END\0\0\0\0\x08", f"invalid RITE header or size in {path}")
    return dict(symbol=symbol, sha256=digest(raw), declared=size, length=len(raw),
                format=raw[:8].decode(), compiler_tag=raw[12:20].decode())


def ruby_inputs(root, files):
    items = {}
    for stem in [f"Core/mrubyc/bench_{x}" for x in WORKLOADS] + [VM+"mrblib"]:
        name = Path(stem).name
        c = stem + ".c"
        item = bytecode(root / c)
        expected = "mrblib_bytecode" if name == "mrblib" else name
        require(item["symbol"] == expected, f"wrong symbol in {c}")
        item.update(c=c, c_sha256=files[c])
        if name != "mrblib":
            item.update(ruby=stem+".rb", ruby_sha256=files[stem+".rb"])
        items[name] = item
    return items


def build(root, mode, bundle):
    # Observe executable identities in this build directory only. Sampling can miss
    # short-lived programs. Never substitute PATH guesses for missing observations.
    cmd = [str(IDE/"headless-build.sh"), "-configuration", str(root.parent/"config"),
           "-data", str(root.parent/"ws"), "-import", str(root),
           "-cleanBuild", "firmware/"+mode, "-printErrorMarkers"]
    seen = {}
    cwd = root / mode
    with (bundle/"build.log").open("x") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
        while proc.poll() is None:
            if cwd.exists():
                for pid in os.listdir("/proc"):
                    if not pid.isdigit():
                        continue
                    p = Path("/proc")/pid
                    try:
                        if os.readlink(p/"cwd") != str(cwd):
                            continue
                        exe = os.readlink(p/"exe")
                        name = Path(exe).name
                        if name not in {"make", "arm-none-eabi-gcc", "cc1", "as", "collect2", "ld"}:
                            continue
                        if (pid, exe) in seen:
                            continue
                        argv = (p/"cmdline").read_bytes().decode().rstrip("\0").split("\0")
                        parent = (p/"stat").read_text().split()[3]
                        if argv[0] and os.readlink(p/"exe") == exe:
                            seen[pid, exe] = dict(pid=pid, parent=parent, exe=exe, argv=argv)
                    except (OSError, UnicodeError):
                        continue
            time.sleep(.002)
    dump(bundle/"processes.json", list(seen.values()))
    require(proc.returncode == 0, f"CubeIDE exit {proc.returncode}")
    return cmd, list(seen.values())


def toolchain(processes):
    observed = {}
    for proc in processes:
        path = Path(proc["exe"])
        require(observed.setdefault(path.name, path) == path, "multiple tools with same name")
    gcc = observed["arm-none-eabi-gcc"]
    paths = {"gcc": gcc, "make": observed["make"], "headless": IDE/"headless-build.sh",
             "ide": IDE/"stm32cubeide", "size": gcc.with_name("arm-none-eabi-size")}
    for name in ("as", "cc1", "collect2", "ld"):
        path = Path(output(gcc, "-print-prog-name="+name))
        require(path.is_absolute() and path.resolve() == observed.get(name),
                "unobserved subtool or driver mismatch: "+name)
        paths[name] = path
    tools = {}
    for name, path in paths.items():
        version = None
        if name not in ("headless", "ide"):
            # collect2 --version can invoke a second linker from the shell PATH.
            args = (["-version", "-std=gnu11", "-quiet", "-o", "/dev/null", "/dev/null"]
                    if name == "cc1" else ["--version"])
            version = subprocess.run([path, *args], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, check=True).stdout.splitlines()
            version = version[0] if version else None
        tools[name] = dict(path=str(path), real=str(path.resolve()), sha256=sha(path),
                           version=version, observed=path.resolve() in observed.values())
    return tools


def commands(log):
    lines = [shlex.split(l) for l in log.splitlines() if l.startswith("arm-none-eabi-gcc ")]
    links = [a for a in lines if "-c" not in a]
    compile_rows = [a for a in lines if "-c" in a]
    require(all("-o" in a for a in compile_rows), "missing object output")
    require(len(compile_rows) == len({a[a.index("-o")+1] for a in compile_rows}),
            "duplicate output")
    require(compile_rows and len(links) == 1 and "@objects.list" in links[0],
            "incomplete or ambiguous build log")
    return compile_rows, links[0]


def preprocessing(cwd, gcc, rows):
    records = {}
    external = {}
    for row in rows:
        args = iter(row[1:])
        flags = []
        for arg in args:
            if arg == "-o":
                next(args)
            elif arg != "-c" and not arg.startswith(("-M", "-fstack-usage", "-fcyclomatic")):
                flags.append(arg)
        src, = [x for x in flags if x.endswith((".c", ".s"))]
        require(src not in records, "duplicate source command")
        dep = cwd/"provenance.d"
        text = output(gcc, *flags, "-E", "-dM", "-MD", "-MF", dep.name, cwd=cwd)
        defs = dict(re.findall(r"^#define (\w+)(.*)$", text, re.M))
        keys = ["MRBC_RUNTIME_DEBUG", "MRBC_DEBUG", "NDEBUG", "DEBUG", "assert",
                "MRBC_SRC_VM_CONFIG_H_", "__ARM_PCS_VFP", "__ARM_ARCH", "__OPTIMIZE_SIZE__"]
        keys.extend(k for k in defs if k.startswith("MRBC_") or k in
                    ("MAX_VM_COUNT", "MAX_REGS_SIZE", "MAX_SYMBOLS_COUNT", "STM32F401xE",
                     "USE_HAL_DRIVER", "__ARM_FP", "__thumb__", "__ARM_ARCH_7EM__"))
        macros = {k: defs[k].strip() for k in keys if k in defs}
        names = []
        for item in shlex.split(dep.read_text().replace("\\\n", " ").split(":", 1)[1]):
            p = (cwd/item).resolve()
            if p.is_relative_to(cwd.parent):
                names.append(str(p.relative_to(cwd.parent)))
            else:
                external[str(p)] = sha(p)
                names.append(str(p))
        records[src] = dict(macros=macros, dependencies=sorted(names))
    return records, external


def policy(units):
    consumers = [x["macros"] for x in units.values() if "MRBC_SRC_VM_CONFIG_H_" in x["macros"]]
    require(consumers, "no runtime configuration evidence")
    m = consumers[0]
    runtime = "MRBC_DEBUG" in m
    nd = "NDEBUG" in m
    override = m.get("MRBC_RUNTIME_DEBUG")
    require(any("assert" in x["macros"] for x in units.values()), "no assertion evidence")
    if override in ("0", "1"):
        require(runtime == (override == "1"), "explicit runtime policy mismatch")
    features = {k: m[k] for k, _ in BIT_FIELDS}
    bits = "".join(features.values())
    require(re.fullmatch("[01]{7}", bits) and valid_config(bits), "invalid profiler policy")
    for entry in units.values():
        x = entry["macros"]
        if "MRBC_SRC_VM_CONFIG_H_" in x:
            require(("MRBC_DEBUG" in x) == runtime and x.get("MRBC_RUNTIME_DEBUG") == override,
                    "runtime policy mismatch")
        if "MRBC_SRC_VM_CONFIG_H_" in x or "assert" in x:
            require(("NDEBUG" in x) == nd, "NDEBUG mismatch")
        if "assert" in x:
            require(("__assert_func" in x["assert"]) != nd, "assertion mismatch")
        require(all(x.get(k, v) == v for k, v in features.items()), "feature mismatch")
    return dict(runtime_debug=runtime, override=override, ndebug=nd, assertions=not nd,
                features=features, bits=bits, runtime_units=len(consumers))


def linkage(map_text):
    require("Linker script and memory map" in map_text, "missing linker map")
    loaded = sorted(set(re.findall(r"^LOAD (/.*)$", map_text, re.M)))
    require(loaded, "missing external link inputs")
    archive = re.findall(r"^/.*?/([^/ ]+\.a)\(([^)]+)\)",
                         map_text.split("Discarded input sections")[0], re.M)
    return dict(loaded=loaded, extracted=archive)


def external_inputs(gcc, link, cwd):
    flags = [x for x in link if x.startswith(("-m", "--specs="))]
    proc = subprocess.run([gcc, *flags, "-E", "-v", "-x", "c", "/dev/null"],
                          cwd=cwd, text=True, capture_output=True, check=True)
    specs = re.findall(r"^Reading specs from (.+)$", proc.stderr, re.M)
    expected = {x.split("=")[1] for x in flags if x.startswith("--specs=")}
    require({Path(p).name for p in specs} == expected, "could not identify specs")
    deps = {str(Path(x).resolve()): sha(Path(x)) for x in specs}
    for name in ("liblto_plugin.so", "lto-wrapper"):
        p = Path(output(gcc, "-print-file-name="+name))
        if p.is_absolute() and p.is_file():
            deps[str(p.resolve())] = sha(p)
    return specs, deps


def candidate_mrbc(path):
    if path is None or not path.is_file():
        return None
    result = dict(path=str(path), real=str(path.resolve()), sha256=sha(path),
                  version=output(path, "--version"), checkout=None)
    repo = path.parent.parent
    if (repo/".git").exists():
        result["checkout"] = git("-C", str(repo), "rev-parse", "HEAD")
    return result


def select_features(root, bits):
    """Apply explicit overrides only to the isolated copy."""
    require(re.fullmatch("[01]{7}", bits) and valid_config(bits), "illegal feature settings")
    header = root/VM/"profiler_config.h"
    header.write_text(set_header_config(header.read_text(), bits))
    if bits[2] == "0":
        project = root/".cproject"
        xml, removed = WRAP_LINE_RE.subn("", project.read_text())
        require(removed == 2, "expected Debug and Release wrapper options")
        project.write_text(xml)


def check_routing(bits, link, assembly):
    enabled = bits[2] == "1"
    require(link.count("-Wl,--wrap=mrbc_vm_run") == int(enabled),
            "task profiling and VM linker flag disagree")
    calls = re.findall(r"\b(?:blx?|b)(?:\.w)?\s+[0-9a-f]+\s+<((?:__wrap_)?mrbc_vm_run)>", assembly)
    # The validation-only image can garbage-collect the entire scheduler.
    if bits[6] == "1" and "<mrbc_run>:" not in assembly:
        return []
    expected = "__wrap_mrbc_vm_run" if enabled else "mrbc_vm_run"
    require("<mrbc_run>:" in assembly and calls and set(calls) == {expected},
            "missing or inconsistent scheduler VM call")
    return calls


def select_reference(root, reference):
    project = root/".cproject"
    marker = '<listOptionValue builtIn="false" value="USE_HAL_DRIVER"/>'
    xml = project.read_text()
    require(xml.count(marker) == 2, "unexpected compiler definitions")
    before, after = xml.rsplit(marker, 1)
    flags = ["MRBC_RUNTIME_DEBUG=1"] if reference == "R0-C" else ["MRBC_RUNTIME_DEBUG=0", "NDEBUG"]
    project.write_text(before + marker + "".join(marker.replace("USE_HAL_DRIVER", f)
                                                for f in flags) + after)


def check_reference(reference, mode, config, rows):
    require(reference in ("R0-C", "R0-P") and mode == "Release", "invalid reference")
    prod = reference == "R0-P"
    value = "0" if prod else "1"
    require(config["bits"] == "0000000" and config["override"] == value
            and config["ndebug"] == prod and config["runtime_debug"] != prod,
            "reference policy mismatch")
    for row in rows:
        if any(arg.endswith(".c") for arg in row):
            require([x for x in row if x.startswith("-O")] == ["-Os"]
                    and "-DMRBC_RUNTIME_DEBUG=" + value in row
                    and ("-DNDEBUG" in row) == prod, "reference compiler mismatch")


MODES = ("OFF", "SUMMARY", "HOTSPOT", "TRACE", "DIAGNOSTIC")


def profile_recipe(name, mask, policy_name, experiment):
    require(name in MODES and policy_name in ("P", "C"), "profile options")
    require(name != "DIAGNOSTIC" or experiment == "none", "legacy diagnostics lack the PAIR observer")
    require(experiment in ("none", "pair", "qualification", "probes"), "unknown harness")
    require(experiment != "qualification" or name == "SUMMARY", "qualification needs SUMMARY")
    require(experiment != "probes" or name in ("HOTSPOT", "TRACE"), "probes need observation mode")
    if mask is None:
        mask = 127 if name == "SUMMARY" else 0
    require(type(mask) is int and (mask == 0 if name != "SUMMARY" else
            (0 <= mask <= 127 and mask & 3 == 3 and (not mask & 24 or mask & 4)
             and (not mask & 64 or mask & 32))), "invalid profile mask")
    require(experiment != "qualification" or mask == 127, "full qualification mask required")
    return dict(name=name, mask=mask, policy=policy_name, experiment=experiment)


def profile_flags(profile, mode, original):
    """Pre-link recipe identity. The collector still binds the actual tools and final ELF."""
    require(profile_recipe(profile["name"], profile["mask"], profile["policy"],
                           profile["experiment"]) == profile, "inconsistent recipe")
    tag = "p" + identity([1, mode, original, profile])
    flags = ["MRBC_PROFILE_MODE="+str(MODES.index(profile["name"])),
             "MRBC_PROFILE_MASK="+str(profile["mask"])]
    if profile["name"] in ("HOTSPOT", "TRACE"):
        flags.append("MRBC_OBS_RECIPE="+tag[1:])
    if profile["name"] == "SUMMARY" or profile["experiment"] in ("pair", "probes"):
        flags.append("MRBC_PROFILE_TAG="+tag)
    if profile["experiment"] == "probes":
        flags.append("MRBC_EXPERIMENT_PAIR=1")
    if profile["experiment"] != "none":
        flags.append("MRBC_EXPERIMENT_"+profile["experiment"].upper()+"=1")
    if profile["name"] == "DIAGNOSTIC":
        flags = []  # full legacy switches and wrapper
    flags += ["MRBC_RUNTIME_DEBUG=0", "NDEBUG"] if profile["policy"] == "P" else ["MRBC_RUNTIME_DEBUG=1"]
    return flags, tag


def select_profile(root, flags):
    if "MRBC_EXPERIMENT_QUALIFICATION=1" in flags:
        script = root/"STM32F401RETX_FLASH.ld"
        original = script.read_bytes()
        marker = b"_Min_Stack_Size = 0x400;"
        require(original.count(marker)==1, "unexpected MSP reservation")
        script.write_bytes(original.replace(marker,b"_Min_Stack_Size = 0x2000;"))
    project = root/".cproject"
    marker = '<listOptionValue builtIn="false" value="USE_HAL_DRIVER"/>'
    xml = project.read_text()
    require(xml.count(marker) == 2, "unexpected compiler definitions")
    project.write_text(xml.replace(marker, marker + "".join(
        marker.replace("USE_HAL_DRIVER", flag) for flag in flags)))


def verify_profile(snapshot, config, units, rows, elf):
    spec = snapshot["profile"]
    flags, tag = profile_flags(spec, snapshot["mode"], snapshot["original"])
    prod = spec["policy"] == "P"
    legacy = spec["name"] == "DIAGNOSTIC"
    require(config["bits"] == ("1111110" if legacy else "0000000") and config["vm_wrapper"] == legacy and
            config["ndebug"] == prod and config["runtime_debug"] != prod and
            config["override"] == str(int(not prod)), "profile policy mismatch")
    for args in rows:
        src, = [x for x in args if x.endswith((".s", ".c"))]
        if not src.endswith(".c"):
            continue
        defs = units[src]["macros"]
        require(all(args.count("-D" + x) == 1 and defs.get(x.partition("=")[0]) ==
                    (x.partition("=")[2] or "1") for x in flags), "profile unit mismatch "+src)
        require(("NDEBUG" in defs) == prod, "profile NDEBUG mismatch")
        require([x for x in args if x.startswith("-O")] ==
                (["-Os"] if snapshot["mode"] == "Release" else ["-O0"]), "optimization mismatch")
        require({x for x in args if x.startswith(("-DMRBC_PROFILE_", "-DMRBC_EXPERIMENT_"))}
                == {"-D"+f for f in flags if f.startswith(("MRBC_PROFILE_", "MRBC_EXPERIMENT_"))},
                "unexpected profile option")
    tagged = spec["name"] == "SUMMARY" or spec["experiment"] in ("pair", "probes")
    require((("BUILD "+tag+"\n").encode() in elf.read_bytes()) == tagged, "embedded profile identity")
    config["profile"] = dict(**spec, recipe_id=tag, embedded=tagged)


def save_inspection(cwd, bundle, gcc, rows):
    """Archive actual make fragments, stack estimates and reviewable code for MVP images."""
    import gzip
    out = bundle/"inspection"
    out.mkdir()
    for file, src in (("original.xml", Path("firmware")),("imported.xml",cwd.parent)):
        shutil.copyfile(src/".settings/language.settings.xml", out/file)
    for ld in cwd.parent.glob("*.ld"):
        shutil.copyfile(ld, out/ld.name)
    for glob in ("*.mk", "*.su"):
        for src in cwd.rglob(glob):
            dest = out / src.relative_to(cwd)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
    for args in rows:
        src, = [x for x in args if x.endswith((".s", ".c"))]
        if Path(src).stem not in ("rrt0", "vm", "alloc", "profiler", "task_profiler", "opcode_report",
                                  "start_mrubyc", "stm32f4xx_it") and not Path(src).stem.startswith("profile_"):
            continue
        options = [x for x in args[1:args.index("-o")] if x != "-c" and
                   not x.startswith(("-M", "-fstack-usage", "-fcyclomatic"))]
        pp = output(gcc, *options, "-E", "-P", cwd=cwd)
        (out/(Path(src).stem+".i.gz")).write_bytes(gzip.compress(pp.encode(), mtime=0))
        obj = args[args.index("-o")+1]
        (out/(Path(src).stem+".nm")).write_text(output(
            gcc.with_name("arm-none-eabi-nm"), "-S", obj, cwd=cwd)+"\n")
    for tool, args, path in (("nm", ["-S", "-n"], "symbols.txt"), ("objdump", ["-d"], "linked.asm")):
        (out/path).write_text(output(gcc.with_name("arm-none-eabi-"+tool), *args,
                                     "firmware.elf", cwd=cwd)+"\n")
    return tree(out)


def collect(bundle, mode, mrbc, bits=None, reference=None, profile=None):
    if profile is not None:
        require(reference is None and bits is None, "mixed legacy/reference and profile options")
        bits = "1111110" if profile["name"] == "DIAGNOSTIC" else "0000000"
    if reference:
        require(mode == "Release" and bits in (None, "0000000"), "invalid reference options")
        bits = "0000000"
    root = Path("firmware").resolve()
    require(root.is_dir(), "run from the repository root")
    require(not bundle.resolve().is_relative_to(root), "output inside firmware")
    if profile and (root/"Core/mrubyc/custom_tasks.h").exists():
        require(b"PROFILER_CUSTOM" not in (root/"Core/mrubyc/custom_tasks.h").read_bytes(),
                "Restore defaults before a controlled build")
    repo = repository()
    bundle.mkdir()
    original = tree(root)
    start = now()
    with tempfile.TemporaryDirectory(prefix="mrubyc-build-") as tmp:
        copy = Path(tmp)/"firmware"
        shutil.copytree(root, copy, symlinks=True, ignore=shutil.ignore_patterns("Debug", "Release"))
        require(tree(copy) == original, "source copy differs")
        check_build_copy(copy)
        if bits is not None:
            select_features(copy, bits)
        if reference:
            select_reference(copy, reference)
        if profile:
            flags, _ = profile_flags(profile, mode, original)
            select_profile(copy, flags)
        inputs = tree(copy)
        dump(bundle/"snapshot.json", dict(start=start, repository=repo, original=original,
                                         inputs=inputs, mode=mode, reference=reference,
                                         **({"profile": profile} if profile else {})))
        shutil.copy2(copy/".cproject", bundle/".cproject")
        invocation, processes = build(copy, mode, bundle)
        end = now()
        after = tree(copy)
        changed = {k for k in inputs.keys() | after.keys() if inputs.get(k) != after.get(k)}
        require(changed <= {".settings/language.settings.xml"}, "build changed inputs")
        require(tree(root) == original, "working firmware changed during build")
        tools = toolchain(processes)
        gcc = Path(tools["gcc"]["real"])
        cwd = copy/mode
        for name in ("firmware.elf", "firmware.map", "objects.list", "makefile"):
            shutil.copy2(cwd/name, bundle/name)
        for name in ("vm_config.h", "profiler_config.h"):
            shutil.copy2(copy/VM/name, bundle/name)
        build_log = (bundle/"build.log").read_text()
        require("Verified reviewed workload inputs" in build_log, "missing prebuild verification")
        rows, link = commands(build_log)
        units, deps = preprocessing(cwd, gcc, rows)
        asm = output(gcc.with_name("arm-none-eabi-objdump"), "-d", "--disassemble=mrbc_run",
                     cwd/"firmware.elf")
        (bundle/"scheduler.asm").write_text(asm+"\n")
        effective = policy(units)["bits"]
        require(bits is None or bits == effective, "requested features differ")
        calls = check_routing(effective, link, asm)
        specs, extra = external_inputs(gcc, link, cwd)
        deps.update(extra)
        for f in linkage((bundle/"firmware.map").read_text())["loaded"]:
            deps[str(Path(f).resolve())] = sha(Path(f))
        script, = [x[2:] for x in link if x.startswith("-T")]
        require(not re.search(r"\bINCLUDE\b", Path(script).read_text()), "nested LD scripts unsupported")
        objects = shlex.split((cwd/"objects.list").read_text())
        require(sorted(objects) == sorted("./"+a[a.index("-o")+1] for a in rows),
                "object list and compiler commands disagree")
        details = dict(scheduler_calls=calls, requested_bits=bits, end=end, command=invocation, exit=0, tools=tools,
                       effective_units=units, external_sha256=deps, specs=specs,
                       script=str(Path(script).relative_to(copy)), objects={o:sha(cwd/o) for o in objects},
                       generated_make={str(p.relative_to(cwd)):sha(p) for p in cwd.rglob("*.mk")},
                       ide_metadata_changes={k:after.get(k) for k in changed},
                       environment={k:os.getenv(k) for k in ("LANG","LC_ALL","TZ","SOURCE_DATE_EPOCH")},
                       platform=list(os.uname())[::2],
                       target="STM32F401xE" if all("STM32F401xE" in v["macros"]
                                                     for k,v in units.items() if k.endswith(".c")) else None,
                       collector_sha256=sha(Path(__file__)),
                       matrix_helper_sha256=sha(Path("run_profiler_build_matrix.py")),
                       ruby_execution="checked-in C arrays verified by project-local make and workloads.sha256",
                       ruby=ruby_inputs(copy, inputs),
                       mrbc_candidate=candidate_mrbc(mrbc), runtime_version=(copy/VM/"VERSION").read_text(),
                       size=output(tools["size"]["real"], cwd/"firmware.elf"),
                       sections=output(tools["size"]["real"], "-A", cwd/"firmware.elf"))
        if profile:
            for utility in ("objcopy","nm","objdump"):
                exe = gcc.with_name("arm-none-eabi-"+utility)
                tools[utility] = dict(path=str(exe), real=str(exe.resolve()), sha256=sha(exe),
                                      version=output(exe, "--version").splitlines()[0], observed=False)
            details["inspection"] = save_inspection(cwd, bundle, gcc, rows)
        dump(bundle/"observations.json", details)
    dump(bundle/"manifest.json", manifest(bundle))


def manifest(bundle):
    snapshot = json.loads((bundle/"snapshot.json").read_text())
    obs = json.loads((bundle/"observations.json").read_text())
    files = snapshot["inputs"]
    runtime = {p[len(VM):]:h for p,h in files.items() if p.startswith(VM)}
    log = (bundle/"build.log").read_text()
    rows, link = commands(log)
    require("Headless build completed successfully" in log and obs["exit"] == 0, "build failed")
    units = obs["effective_units"]
    require(set(units) == {x for row in rows for x in row if x.endswith((".c",".s"))},
            "compiler coverage mismatch")
    for key in (".cproject","vm_config.h","profiler_config.h"):
        require(sha(bundle/key) == files[key if key.startswith(".") else VM+key], "config mismatch")
    require((bundle/"firmware.elf").read_bytes()[:6] == b"\x7fELF\x01\x01", "invalid ELF")
    require(parse_size(obs["size"]) == parse_size(log) and parse_size(log), "size mismatch")
    text, data, bss = parse_size(log)
    config = policy(units)
    if snapshot.get("reference") is not None:
        check_reference(snapshot["reference"], snapshot["mode"], config, rows)
    config["vm_wrapper"] = "-Wl,--wrap=mrbc_vm_run" in link
    config["target_flags"] = [x for x in link if x.startswith("-m")]
    config["compiler_flags"] = sorted({x for a in rows for x in a if x.startswith(("-O","-g","-D"))})
    if "profile" in snapshot:
        require(obs.get("inspection") and tree(bundle/"inspection") == obs["inspection"],
                "inspection inventory mismatch")
        verify_profile(snapshot, config, units, rows, bundle/"firmware.elf")
    for src, entry in units.items():
        require(entry["dependencies"], "missing dependencies for "+src)
        for dep in entry["dependencies"]:
            require(dep in files or dep in obs["external_sha256"], "unrecorded dependency "+dep)
    require(obs["script"] in files, "missing linker script")
    require(obs["objects"] and len(obs["objects"]) == len(rows), "object count mismatch")
    require(set(shlex.split((bundle/"objects.list").read_text())) == set(obs["objects"]),
            "object inventory mismatch")
    for item in obs["ruby"].values():
        require(item["c_sha256"] == files[item["c"]] and
                item["length"] == item["declared"], "bytecode metadata mismatch")
        if "ruby" in item:
            require(item["ruby_sha256"] == files[item["ruby"]], "Ruby input mismatch")
    deps = linkage((bundle/"firmware.map").read_text())
    # Preserve raw paths in the MAP but check dependencies without touching the host.
    for name in deps["loaded"] + obs["specs"]:
        require(os.path.normpath(name) in obs["external_sha256"], "missing external file "+name)
    names = ("snapshot.json","observations.json","processes.json","firmware.elf","firmware.map",
             "objects.list","makefile",".cproject","vm_config.h","profiler_config.h","build.log")
    if "scheduler_calls" in obs:  # v1 records predating routing verification omit this evidence
        names += ("scheduler.asm",)
        calls = check_routing(config["bits"], link, (bundle/"scheduler.asm").read_text())
        require(obs["scheduler_calls"] == calls, "scheduler evidence mismatch")
    evidence = {name:sha(bundle/name) for name in names}
    untracked = sorted(set(files) - set(snapshot["repository"]["tracked"]))
    return dict(schema=SCHEMA, untracked_inputs=untracked, build_id=evidence["firmware.elf"], capture="isolated CubeIDE",
                snapshot=snapshot, observations=obs, configuration=config, compile=rows,
                link=link, libraries=deps, input_sha256=identity(files),
                runtime_sha256=identity(runtime), evidence_sha256=evidence,
                size_bytes=dict(text=text,data=data,bss=bss,flash=text+data,static_ram=data+bss),
                unknown=dict(historical_mrbc=None, upstream_runtime_commit=None,
                             original_bytecode_invocation=None, physical_runtime=None))


def verify(bundle, source=None, installed=False):
    saved = json.loads((bundle/"manifest.json").read_text())
    require(saved["schema"] == SCHEMA, "unsupported schema")
    computed = manifest(bundle)
    require(identity(saved) == identity(computed), "manifest or bundle differs")
    if source is not None:
        require(source.is_dir() and tree(source) == saved["snapshot"]["original"],
                "source snapshot differs")
    if installed:
        obs = saved["observations"]
        for name, h in obs["external_sha256"].items():
            require(sha(Path(name)) == h, "dependency changed: "+name)
        for tool in [*obs["tools"].values(), obs["mrbc_candidate"]]:
            if tool:
                p = Path(tool["path"])
                require(str(p.resolve()) == tool["real"] and sha(p) == tool["sha256"],
                        "tool changed: "+str(p))
    return saved["build_id"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    c = sub.add_parser("capture")
    c.add_argument("directory", type=Path)
    c.add_argument("--mode", choices=("Debug","Release"), default="Release")
    c.add_argument("--reference", choices=("R0-C", "R0-P"), help="isolated Release reference")
    c.add_argument("--features", help="legal seven-bit configuration for the isolated copy")
    c.add_argument("--profile", choices=MODES)
    c.add_argument("--profile-mask", type=lambda s: int(s, 0))
    c.add_argument("--runtime-policy", choices=("P", "C"), help="P disables both, C enables both")
    c.add_argument("--experiment", choices=("pair", "qualification", "probes"))
    c.add_argument("--mrbc", type=Path, help="trusted local candidate for identification only")
    v = sub.add_parser("verify")
    v.add_argument("directory", type=Path)
    v.add_argument("--source", type=Path)
    v.add_argument("--installed", action="store_true", help="compare trusted local dependency paths")
    args = parser.parse_args()
    if args.action == "capture":
        profile = None
        if args.profile:
            profile = profile_recipe(args.profile, args.profile_mask, args.runtime_policy or "P",
                                     args.experiment or "none")
        else:
            require(args.profile_mask is None and not args.runtime_policy and not args.experiment,
                    "profile selection required")
        collect(args.directory, args.mode, args.mrbc, args.features, args.reference, profile)
        print(verify(args.directory, Path("firmware"), True))
    else:
        print(verify(args.directory, args.source, args.installed))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError,
            StopIteration, subprocess.CalledProcessError) as exc:
        sys.exit(f"provenance error: {exc}")
