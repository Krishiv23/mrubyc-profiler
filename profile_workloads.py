"""Versioned Ruby inputs. Scheduling, native build identity and admission live elsewhere."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

import firmware_provenance as fp
import profile_environment as environment
from firmware_provenance import require
from profile_capture import WORK

ROOT = Path(__file__).resolve().parent
FIRMWARE = ROOT / "firmware"
APP = FIRMWARE / "Core/mrubyc"
TARGET = Path(os.environ.get("MRUBYC_TARGET_BUNDLES", "build/target"))
MRBC = Path(os.environ.get("MRUBYC_PROFILER_MRBC") or shutil.which("mrbc") or "mrbc")
COMPILER_SHA = "ae589e7889863f1ae74268a0354e0f661675b00fa69d54f3afce3c4d0b018028"
DIGEST_LIST = "f07b85aa0fa26cfda18aef80eb95285bfb10cbf92c31f4684ee683a596b7ff22"
SUMMARY_ELF = "8a5f009000ab8fdcab6393d836dfc482da0c3aed5ae11ad7cc832ff038bc248f"
GROUPS = ["window", "vm", "state", "latency", "requests", "heap", "alloc"]
ORIGINAL = (
    ("arithmetic", "integer", "Accumulate 0 through 4999", 5000, 12497500,
     "Integer addition", "Constant local state, final local sum not exported"),
    ("control", "branches", "Increment by one then two at 1500", 3000, 4500,
     "Integer comparison", "Two deterministic paths, final count not exported"),
    ("method", "calls", "Sum calculate(i) returning i + 1", 3000, 4501500,
     "Ruby method dispatch", "One argument, nonrecursive, final sum not exported"),
    ("yield_test", "scheduler", "Cooperative Task.pass requests", 10, 10,
     "Task.pass", "Requests need not change owner"),
    ("preempt_test", "scheduler", "Assign current priority to itself", 5, 5,
     "Task.priority getter and setter", "Writes are not measured interrupts or switches"),
)


def compiler(path=MRBC):
    require(path.is_absolute() and path.is_file() and fp.sha(path) == COMPILER_SHA,
            "unapproved mrbc identity")
    info = fp.candidate_mrbc(path)
    require(info["version"] == "mruby 4.0.0 (2026-04-20)" and info["sha256"] == COMPILER_SHA,
            "wrong mrbc version")
    return info


def reviewed_inputs():
    """Check the entire reviewed list, including the runtime library, without regeneration."""
    digest_list = APP / "workloads.sha256"
    require(fp.sha(digest_list) == DIGEST_LIST, "unexpected reviewed workload list")
    for line in digest_list.read_text().splitlines():
        digest, name = line.split()
        require(fp.sha(APP / name) == digest, "reviewed input mismatch: " + name)
    return fp.ruby_inputs(FIRMWARE, fp.tree(FIRMWARE))


def elf_data(path):
    """Decode file-backed LOAD ranges and defined ELF objects using host GNU readelf."""
    loads, symbols = [], {}
    for line in fp.output("readelf", "-lW", "-sW", path).splitlines():
        row = line.split()
        if row and row[0] == "LOAD":
            loads.append(tuple(int(x, 16) for x in row[1:6]))
        elif len(row) == 8 and row[3] == "OBJECT" and row[6].isdigit():
            symbols.setdefault(row[7], []).append((int(row[1], 16), int(row[2], 0)))
    require(loads, "no ELF load ranges")
    return loads, symbols


def verify_linked(elf, ruby):
    """Hash exactly the named symbols through their virtual address mappings."""
    loads, symbols = elf_data(elf)
    binary = elf.read_bytes()
    verified = {}
    for key, item in ruby.items():
        name = item["symbol"]
        matches = symbols.get(name, [])
        require(len(matches) == 1, "missing or ambiguous symbol " + name)
        addr, size = matches[0]
        offsets = [offset + addr - vma for offset, vma, _, length, _ in loads
                   if vma <= addr and addr + size <= vma + length]
        require(len(offsets) == 1 and size == item["length"], "unmapped bytecode " + name)
        pos = offsets[0]
        digest = fp.digest(binary[pos:pos+size])
        require(digest == item["sha256"], "linked bytecode mismatch: " + name)
        verified[key] = digest
    return verified


def validate_registry(entries):
    names = [e["id"] for e in entries]
    require(len(set(names)) == len(names), "duplicate benchmark identifier")
    for e in entries:
        require(e["version"] == 1 and e["family"] and e["parameters"] and e["oracle"]
                and e["requires"] and e["resources"] and e["tasks"]
                and e["groups"] == GROUPS, "incomplete benchmark definition")


def registry():
    inputs = reviewed_inputs()
    entries = []
    for task, (name, family, purpose, n, result, requires, limits) in zip(WORK, ORIGINAL, strict=True):
        entries.append(dict(id=name, version=1, family=family, description=purpose,
                            tasks=[task], parameters=dict(iterations=n), requires=requires,
                            input=inputs["bench_"+task], groups=GROUPS,
                            oracle=dict(expected=result, completion=1, exceptions=0,
                                        scope="source-derived, no original numeric result channel"),
                            resources=dict(pool_bytes=30720, shared_tasks=5), limitations=limits))
    entries.append(mixed_definition())
    entries.append(environment.registry(GROUPS))
    validate_registry(entries)
    return dict(schema="mrubyc-profiler/benchmarks/1", workloads=entries,
                task_order=list(WORK), firmware_root="firmware", runtime="mruby/c 4.0.0",
                generator_sha256=COMPILER_SHA, historical_compiler=None,
                restrictions="Reviewed five-task group, no independent per-task heap attribution")


def verify_original():
    """Use the repository's read-only verification and isolated mrbc regeneration targets."""
    catalog = registry()
    info = compiler()
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "regenerated"
        args = ["make", "-C", str(APP), "verify", "regenerate", "MRBC="+str(MRBC),
                "MRBC_SHA256="+COMPILER_SHA, "OUT="+str(out)]
        subprocess.run(args, check=True, stdout=subprocess.PIPE, timeout=30)
        for key in WORK:
            name = "bench_"+key+".c"
            require((APP/name).read_bytes() == (out/name).read_bytes(), "generation drift: "+name)
    bundle = TARGET/"summary"
    require(fp.verify(bundle) == SUMMARY_ELF, "unexpected SUMMARY build")
    reviewed = reviewed_inputs()
    require(reviewed == fp.manifest(bundle)["observations"]["ruby"], "build input mismatch")
    return dict(catalog=catalog, compiler=info, generated_c_equal=True, elf=SUMMARY_ELF,
                invocation="mrbc -Bbench_NAME -oOUT/bench_NAME.c bench_NAME.rb",
                linked=verify_linked(bundle/"firmware.elf", reviewed))


MIXED = ROOT/"benchmarks/mixed_v1"
SIZES = (32, 64, 128)
STRATEGIES = ("fresh", "reuse", "retain")
RUNNER = "tests/stage3/benchmark_once.c"


def mixed_definition():
    return dict(id="mixed", family="mixed", version=1, tasks=list(WORK),
                description="Integer and branch loops, array scoring, yield and priority writes",
                parameters=dict(items=list(SIZES), strategy=list(STRATEGIES)),
                requires="Integer, Array, Ruby methods, Task.pass and priority, globals",
                oracle="RESULTS/1 integer globals after emission and five normal task completions",
                groups=GROUPS, resources=dict(pool_bytes=30720, max_items=128, ring_slots=8),
                restrictions="Native P SUMMARY 007fB only. Vary items only for fresh arrays.",
                limitations="Synthetic clock, includes final global writes and array bookkeeping",
                inputs="benchmarks/mixed_v1/inputs.json")


def definition(items, strategy):
    require(type(items) is int and items in SIZES and strategy in STRATEGIES
            and (items == 64 or strategy == "fresh"), "unsupported benchmark parameters")
    return dict(schema="mrubyc-profiler/mixed/1", items=items, strategy=strategy,
                expected=dict(zip(WORK, [4*items*(4*items-1)//2, 3*items,
                                         2*items*(items+2), 10, 5], strict=True)),
                operations=dict(integer_iterations=4*items, branches=2*items, calls=items,
                                score_arrays=1 if strategy=="reuse" else items,
                                retention_arrays=int(strategy=="retain"), passes=10,
                                priority_writes=5))


def sources(spec):
    if spec.get("schema") == environment.SCHEMA:
        return environment.sources(spec)
    require(fp.identity(definition(spec["items"], spec["strategy"])) == fp.identity(spec),
            "benchmark definition drift")
    result = {}
    for task in WORK:
        name = "method_"+spec["strategy"] if task=="method" else task
        source = (MIXED/(name+".rb")).read_bytes()
        if task in WORK[:3]:
            require(source.startswith(b"items = 64\n"), "missing size declaration")
            source = source.replace(b"items = 64\n", f'items = {spec["items"]}\n'.encode(), 1)
        result["bench_"+task] = source
    return result


def inventory(folder, spec):
    rows = {}
    for symbol, data in sources(spec).items():
        rb, c = folder/(symbol+".rb"), folder/(symbol+".c")
        require(not rb.is_symlink() and not c.is_symlink() and rb.read_bytes()==data,
                "generated Ruby mismatch")
        item = fp.bytecode(c)
        require(item["symbol"]==symbol, "swapped bytecode symbol")
        item.update(ruby=rb.name, ruby_sha256=fp.sha(rb), c=c.name, c_sha256=fp.sha(c))
        rows[symbol] = item
    return rows


def generator():
    mode = os.environ.get("MRUBYC_BYTECODE", "compile")
    require(mode in ("compile", "bundled"), "unknown bytecode source")
    if mode == "compile":
        return compiler()
    require(not os.environ.get("MRUBYC_PROFILER_MRBC"),
            "choose bundled inputs or an explicit compiler, not both")
    return dict(source="bundled", sha256=COMPILER_SHA, executed=False)


def generate(folder, spec):
    """Compile only versioned source templates in an exclusive output directory."""
    approved = pins(spec)
    tool = generator()
    folder.mkdir(mode=0o700)
    commands = []
    with (folder/"mrbc.log").open("xb") as log:
        for sym, text in sources(spec).items():
            require(fp.digest(text)==approved[sym]["ruby_sha256"], "unreviewed Ruby source")
            with (folder/(sym+".rb")).open("xb") as f:
                f.write(text)
            if tool.get("source") == "bundled":
                source_root = environment.ROOT if spec.get("schema") == environment.SCHEMA else MIXED
                payload = (source_root/"bytecode"/(approved[sym]["c_sha256"]+".c")).read_bytes()
                require(fp.digest(payload)==approved[sym]["c_sha256"], "bundled bytecode mismatch")
                with (folder/(sym+".c")).open("xb") as f:
                    f.write(payload)
                continue
            cmd = [tool["path"], "-B"+sym, "-o"+sym+".c", sym+".rb"]
            commands.append(cmd)
            subprocess.run(cmd, cwd=folder, stdout=log, stderr=subprocess.STDOUT,
                           timeout=15, check=True)
    result = dict(spec=spec, mrbc=tool, commands=commands, ruby=inventory(folder,spec))
    check_pins(result["ruby"], approved)
    fp.dump(folder/"generated.json",result)
    return result


def pins(spec):
    from profile_experiment import read
    if spec.get("schema") == environment.SCHEMA:
        path = environment.ROOT/"inputs.json"
        require(fp.sha(path) == "fe9a383532793efa94fdd0bd3b50880a889abd5f2a54e95644f8fc4dbe94802d",
                "environment/1 registry drift")
        return read(path)[spec["strategy"]]
    path = MIXED/"inputs.json"
    require(fp.sha(path)=="958aa4cc5728afc5d812b892dbb063b89c694f997d3f082ee54663100fd97a72",
            "mixed/1 registry drift")
    return read(path)[f'{spec["strategy"]}-{spec["items"]}']


def check_pins(rows, approved):
    actual = {name:{k:item[k] for k in ("ruby_sha256","c_sha256","sha256")}
              for name,item in rows.items()}
    require(actual==approved, "unreviewed Ruby, C or bytecode")


def generated(folder):
    """Recheck reviewed bytes and compiler identity. Never regenerate during inspection."""
    from profile_experiment import read
    require(not folder.is_symlink(), "unsafe generated input directory")
    data = read(folder/"generated.json")
    rows = inventory(folder, data["spec"])
    check_pins(rows, pins(data["spec"]))
    tool = generator()
    commands = [] if tool.get("source") == "bundled" else [[tool["path"], "-B"+sym, "-o"+sym+".c", sym+".rb"] for sym in rows]
    expected = dict(spec=data["spec"], mrbc=tool, commands=commands, ruby=rows)
    require(fp.identity(data)==fp.identity(expected), "generator identity mismatch")
    return expected


def mixed_recipe(folder):
    """Retain original firmware inventory and identify the effective five-file overlay."""
    from build_reports import recipe
    data = generated(folder)
    side = recipe(False, single=True)
    require(reviewed_inputs()==side["ruby"], "original firmware input drift")
    side["sources"] = [RUNNER if name=="tests/stage3/native_once.c" else
                       "workload/"+Path(name).name if name.startswith("firmware/Core/mrubyc/bench_")
                       else name for name in side["sources"]]
    del side["fixture"]["tests/stage3/native_once.c"]
    side["fixture"][RUNNER] = fp.sha(ROOT/RUNNER)
    side["flags"].append("-ffile-prefix-map=@workload@=workload")
    side["ruby"].update(data["ruby"])
    side["benchmark"] = data["spec"]
    side["generation"] = fp.identity(data)
    side["mrbc"] = data["mrbc"]
    return side


def compile_command(path, side, tag):
    folder = path/"workload"
    flags = [arg.replace("@workload@", str(folder.resolve())) for arg in side["flags"]]
    sources = [str(path.resolve()/name) if name.startswith("workload/") else name
               for name in side["sources"]]
    return [side["cc"], *flags, "-DMRBC_PROFILE_TAG="+tag, *sources, "-lm",
           "-o", str(path.resolve()/"emitter")]


def build_native(path, spec):
    """Build under a new emitter directory. No flags or Ruby supplied by an input file."""
    path.mkdir(mode=0o700)
    folder = path/"workload"
    generate(folder,spec)
    side = mixed_recipe(folder)
    side["tag"] = "p"+fp.identity(side)
    cmd = compile_command(path,side,side["tag"])
    fp.dump(path/"compile.json",cmd)
    with (path/"compiler.log").open("xb") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    side["elf"] = fp.sha(path/"emitter")
    verify_linked(path/"emitter", side["ruby"])
    fp.dump(path/"native.json",side)
    return side


def check_result(path, spec, session):
    """One token, five integers, exactly one line. Read after the acquisition window."""
    expected = "RESULTS/1 "+session+" "+" ".join(str(spec["expected"][k]) for k in WORK)+"\n"
    file = path/"results.txt"
    require(file.is_file() and not file.is_symlink() and file.read_bytes()==expected.encode(),
            "benchmark functional result mismatch")
    return fp.digest(expected.encode())


def binding(folder, source, side):
    """Reconstruct a native-once plan using the effective C arrays, never the originals."""
    from check_reports import host_plan
    from profile_experiment import read
    recipe = mixed_recipe(folder/"workload")
    require(side["tag"]=="p"+fp.identity(recipe) and side["tag"].encode() in
            (folder/"emitter").read_bytes(), "benchmark build recipe mismatch")
    verify_linked(folder/"emitter",recipe["ruby"])
    require(read(folder/"compile.json")==compile_command(folder, recipe, side["tag"]),
            "benchmark invocation drift")
    spec = recipe["benchmark"]
    case_study = spec.get("schema") == environment.SCHEMA
    family = "environment-v1" if case_study else "mixed-v1"
    plan = host_plan(folder,side,family,"0"*32+"007fB")
    plan.pop("session")
    plan["build"].update(inputs=fp.identity([recipe["firmware"],recipe["generation"]]),
                         tools=fp.identity([recipe["compiler"],recipe["mrbc"]["sha256"]]),
                         scenario=fp.identity([family,spec["items"],list(WORK)]))
    return dict(source=source,expected=plan,execution=family,benchmark=spec,
                recipe=side["tag"],load=None,mrbc=recipe["mrbc"]["sha256"])


def workload(ref):
    """Strategy changes code. Only item count is an input parameter."""
    spec = ref["benchmark"]
    family = "environment" if spec.get("schema") == environment.SCHEMA else "mixed"
    return dict(name=family+"-"+spec["strategy"], parameters=dict(items=spec["items"]),
                sha256=ref["expected"]["build"]["workload"])
