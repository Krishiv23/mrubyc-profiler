"""Offline report projections. No capture or experiment producers."""
import csv
import html
import io
import json
from pathlib import Path
import re
import sys

import profile_analysis as stats
import profile_campaign as campaign
import profile_experiment as ex
import profile_legacy as legacy
import profile_resources as resources
import profile_validation as validation
import firmware_provenance as fp
from firmware_provenance import require

VERSION = "mrubyc-profiler/report/1"
PIN = "mrubyc-profiler/report-input/1"
KINDS = ("native","suite","plain","uart","archives","failure","capture-failure")


def filehash(path):
    require(path.is_file() and not path.is_symlink(),"missing or unsafe report input")
    return fp.sha(path)


def captures(root,kind):
    if kind in ("uart","capture-failure"):
        return [root]
    # Archived comparisons are pinned to the two original captures, independent of session IDs.
    expected = ("53857b9ada8da9aafb0e1f1c410094722c44eb202ce9ba79bb9a6541cbbe1ef2",
                "bf4ca272b3e012187356304cd2cec5acb98288b1c680f6f35df71aa72f96306a")
    files = {filehash(p): p for p in sorted(root.glob("*/capture.txt"))
             if not p.parent.is_symlink() and p.stat().st_size <= 16*1024*1024}
    require(all(h in files for h in expected), "original arithmetic captures required")
    return [files[h] for h in expected]


def inputs(root,kind,review=None):
    require(kind in KINDS and (not review or kind=="suite"),"wrong report family or review")
    code = [Path(__file__),Path("profile_pipeline.py"),Path("firmware_provenance.py"),
            Path("run_profiler_build_matrix.py"),Path("tests/stage2/check_reports.py"),
            Path("tests/stage2/build_reports.py")]
    code += [Path("profile_"+s+".py") for s in
             ("campaign","validation","eligibility","analysis","experiment","capture","resources","legacy","workloads","environment")]
    code += list(Path("prototypes/stage1").glob("*.py"))
    code += list(Path("studio/src/mrubyc_profiler_studio/importer").glob("*.py"))
    code += [Path("prototypes/stage1/catalogue.psv")]
    if kind in ("uart","archives","capture-failure"):
        files = {str(i):filehash(p) for i,p in enumerate(captures(root,kind))}
    else:
        dirs = {"plain":["off","summary","pair-off","pair-summary"]}.get(kind,["."])
        files = {}
        for d in dirs:
            for p in sorted((root/d).rglob("*")):
                require(not p.is_symlink(),"unsafe evidence link")
                if p.is_file():
                    files[p.relative_to(root).as_posix()] = filehash(p)
        require(files,"missing evidence")
        files = dict(tree=fp.identity(files),count=len(files))
    return dict(schema=PIN,report=VERSION,kind=kind,evidence=files,
                review=filehash(review) if review else None,
                implementation=fp.identity({str(p.resolve().relative_to(ex.ROOT)):filehash(p) for p in code}),
                python=list(sys.version_info[:3]))


def encoded(obj):
    return json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+"\n"


def table(doc,key,title,columns,rows,bar=None):
    doc["sections"].append(dict(key=key,title=title,columns=columns.split("|"),rows=list(rows),bar=bar))


def show(x):
    if x is None:
        return "Unavailable"
    if isinstance(x,dict):
        return x.get("unavailable") or json.dumps(x,sort_keys=True,ensure_ascii=False)
    return str(x)


def comparisons(doc,blocks):
    table(doc,"decisions","Comparison eligibility","Intent|Decision|Reasons",
          [(name,b["decision"],", ".join(b["reasons"]) or "See metric limits") for name,b in blocks.items()])
    rows = []
    for name,b in blocks.items():
        if b["decision"]=="PROHIBITED":
            continue
        for key,s in b["metrics"].items():
            e=s["effect"]
            if not e["complete"]:
                continue
            d=e["paired_difference"]
            rows.append([name,key,s["unit"],s["decision"],e["complete"],d["median"],d["sd"],
                         ", ".join(show(p.get("delta")) for p in s["pairs"]),
                         ", ".join(show(p.get("percent")) for p in s["pairs"])])
    if rows:
        table(doc,"comparisons","Matched changes · candidate minus baseline",
              "Intent|Metric|Unit|Decision|Pairs|Median Δ|Sample SD|Individual Δ|Change %",rows)


def experiment(doc,store,label,name):
    v=validation.validate(store,name)
    require(v["inputs_checked"] and v["dimensions"]["ledger"]=="valid","invalid evidence or ledger")
    state=ex.journal(store,name,head=v["head"],structural=True)
    spec=state["manifest"]
    doc["heads"][label]=v["head"]
    denial=stats.exclusions(v)
    rows=[]
    for a,t,reasons in zip(state["attempts"],v["attempts"],denial,strict=True):
        codes=[f["code"] for f in t["findings"]]
        rows.append([t["arm"],t["terminal"],t.get("dialect"),t["method"],t["dimensions"]["coverage"],
                     "excluded" if reasons else "functional",", ".join(codes),t["session"],t["raw_sha256"]])
    table(doc,"runs",label+" · execution history","Arm|Status|Frame|Method|Coverage|Use|Findings|Session|Raw SHA-256",rows)
    refs={}
    for arm in ex.ARMS:
        ref=spec[arm]
        target=ref["expected"]
        info=dict(plan=target,recipe=ref.get("recipe"))
        if "execution" in ref:
            side=ex.read(ex.local(ref["source"]["directory"])/"native.json")
            info.update(compiler=side["version"].splitlines()[0],ruby=side["ruby"],compiler_sha=side["compiler"])
        refs[arm]=info
    doc["sources"][label]=dict(workload=v["workload"],arms=refs,order=spec["order"],
        planned=v["planned"],completed=v["completed"],phase=v["phase"],trusted_head=False,
        purpose=spec["purpose"],hypothesis=spec["hypothesis"])
    return v


def native(doc,root,failed):
    name="trial" if failed else "five"
    v=experiment(doc,root,name,name)
    if failed:
        t=v["attempts"][0]
        require(t.get("dialect")=="BUILD_ONLY" and t["terminal"]=="failed","wrong diagnostic fixture")
        doc["summary"]="Expected a complete M2 frame. Received only a BUILD banner. END is missing."
        doc["limits"].append("Synthetic retry fixture. Inspect the request and framing. Preserve this failed token. Later generated frames add no independent runs.")
        return
    result=stats.analyze(root,name,"runtime",head=v["head"])
    app=validation_gate(v,"application")
    doc["summary"]=f'{result["completed"]} of {result["planned"]} slots completed in {result["attempted"]} attempts. {result["failed"]} failed, {result["replaced"]} replaced.'
    if result["failed"]:
        doc["limits"].append("Failed attempts excluded. See execution history for reasons. Survivorship bias possible.")
    doc["analysis"]=result
    table(doc,"builds","Runtime controls","Arm|Policy|Diagnostics|Assertions|Optimization|Symbols|Mode|ELF SHA-256",
          [(arm,"P" if b["ndebug"] else "C",b["diagnostics"],b["assertions"],b["optimization"],b["debug_info"],
            r["plan"]["mode"],b["elf"]) for arm,r in doc["sources"][name]["arms"].items()
           for b in [r["plan"]["build"]]])
    for arm in ex.ARMS:
        series=result["series"]
        table(doc,"tasks",arm.title()+" · task dispatches","Task|Calls · count|Completed|Exceptions",
              [[s["task"],s["arms"][arm].get("median")]+
               [next(x for x in series if x["task"]==s["task"] and x["metric"]==m)["arms"][arm].get("median")
                for m in ("task.completed","task.exceptions")] for s in series if s["metric"]=="task.calls"],1)
        table(doc,"memory",arm.title()+" · memory","Metric|Point|Unit|Median|Eligible",
              [(s["metric"],s["point"],s["unit"],s["arms"][arm].get("median"),s["arms"][arm]["n"])
               for s in series if s["metric"].startswith(("heap.","alloc."))])
    comparisons(doc,dict(runtime=dict(decision=result["decision"],reasons=result["reasons"],
        metrics={s["metric"]:s for s in series if s["metric"] in campaign.MEASURES}),application=app))


def validation_gate(v,intent):
    return campaign.gate.arms(v,intent)


def repeat_table(doc, rep):
    doc["repeat"]=rep
    e=rep["series"][0]["effect"]
    difference=e.get("paired_difference", {})
    table(doc,"repeat","Identical workload · fresh-64","Metric|Decision|Pairs|Median Δ bytes|SD bytes",
          [["alloc.requested",rep["decision"],e["complete"],difference.get("median"),difference.get("sd")]])


def suite(doc,root,review):
    name = ex.read(root/"campaign.json")["name"]
    design = campaign.plan(name)
    environment = name == "environment"
    result=campaign.report(root,name,review)
    if name != "suite":
        doc["title"] = "Environmental monitoring campaign" if environment else "Mixed workload · " + name
    doc["analysis"]=result
    doc["summary"]=f'{result["completed"]} completed · {result["attempted"]} attempts · {result["failed"]} failed · {result["replaced"]} replaced · {result["builds"]} builds'
    doc["limits"].append("ABBA blocks. Two pairs per completed contrast. Equal scores alone cannot establish equivalent work.")
    if result["failed"]:
        doc["limits"].append("Failed attempts excluded. Survivorship bias possible.")
    if not review:
        doc["limits"].append("Human review pending. Inspect each condition separately. No optimization verdict.")
    comparisons(doc,result["blocks"])
    table(doc,"review","Workload review · measurement bindings",
          "Pair|Baseline measurement SHA-256|Candidate measurement SHA-256|Controls|Outcomes",
          [[k,*v["measurements"],v["controls_matched"],v["outcomes_verified"]] for k,v in
           (ex.read(review) if review else campaign.review_packet(*campaign.verified(root,name)))["pairs"].items()])
    for label,c in sorted(result["conditions"].items()):
        store=root/label
        v=experiment(doc,store,label,"mixed")
        require(c["head"]==v["head"],"journal changed")
        expected=design["conditions"][label]["expected"]
        outcomes=[]
        for t in c["attempts"]:
            if t["exclusions"]:
                continue
            actual=(store/"ledger"/t["session"]/"results.txt").read_text().split()[2:]
            outcomes.append([t["session"][:10],*map(int,actual)])
        names = (list(campaign.work.environment.TASK_NAMES.values()) if environment else
                 ["Arithmetic","Branches","Score","Yields","Priority writes"])
        table(doc,"outcomes",label+" · functional checks","Trial|"+"|".join(names),
              [["Expected",*[expected[k] for k in campaign.work.WORK]],*outcomes])
        r=doc["sources"][label]["arms"]["baseline"]
        table(doc,"builds",label+" · workload identity","Compiler|ELF SHA-256|Workload SHA-256|Method RITE SHA-256",
              [[r["compiler"],r["plan"]["build"]["elf"],c["workload"]["sha256"],r["ruby"]["bench_control" if environment else "bench_method"]["sha256"]]])
        m=c["metrics"]
        table(doc,"tasks",label+" · median counts","Task|Calls|Completed|Exceptions|Yields|Preempt requests",
              [[(campaign.work.environment.TASK_NAMES[task] if environment else task)]+[m[task+"."+k].get("median") for k in ("calls","completed","exceptions","yields","preempt")]
               for task in campaign.work.WORK],1)
        table(doc,"memory",label+" · memory observations","Metric|Unit|Runs|Median|Min|Max|Sample SD",
              [(k,d["unit"],d["n"],d.get("median"),d.get("minimum"),d.get("maximum"),d.get("sd"))
               for k,d in m.items() if k.startswith(("alloc.","heap."))])
        if label=="fresh-64":
            rep=stats.analyze(store,"mixed","repeat",head=v["head"],metric="alloc.requested")
            repeat_table(doc, rep)


def plain(doc,root):
    r=resources.resources(root)
    doc["analysis"]=r
    doc["summary"]="Release P · matched OFF and SUMMARY linked sections"
    doc["limits"].append("Load span includes alignment gaps. Reserved stack is not observed high-water. Static RAM cannot establish the 2,048-byte working-set objective.")
    table(doc,"resources","Linked footprint","Metric|OFF bytes|SUMMARY bytes|Δ bytes",
          [[k,r["off"][k],r["summary"][k],r["delta"].get(k)] for k in
           ("flash","static_ram","data","bss","load_span")])
    table(doc,"storage","SUMMARY storage and reservations","Item|Bytes",
          list(r["summary"]["owned"].items())+[[k,r["summary"][k]] for k in ("holes","minimum_stack","linker_heap","elf_file")])
    table(doc,"costs","Overhead evidence","Category|Unit|Result|Required evidence",
          [[k,v["unit"],v.get("unavailable",v.get("delta")),v.get("required","Linked sections")] for k,v in r["overhead"].items()])


def historical(doc,root,kind):
    doc["summary"]="Archived UART observations · controlled comparison prohibited"
    doc["limits"].append("No firmware identity, trusted session, counter assurance, coverage or M2 CRC. Residual and opcode cycles do not measure overhead.")
    doc["analysis"]=[]
    for i,p in enumerate(captures(root,kind)):
        require(p.stat().st_size<=16*1024*1024,"capture too large")
        data=legacy.inspect(p.read_bytes(),"capture.txt")
        label=["Original","Arithmetic 2×"][i] if kind=="archives" else "Legacy"
        for j,r in enumerate(data["reports"],1):
            title=f"{label} · report {j}"
            if "system" not in r:
                doc["limits"].append(title+" incomplete")
                continue
            for field in ("last_vm_argument","registered_tcb","registered_vm"):
                r["wrapper_diagnostics"].pop(field,None)
            if r["source"]["duplicate_of"]:
                doc["limits"].append(title+" duplicates report "+str(r["source"]["duplicate_of"]))
                continue
            table(doc,"legacy",title+" · "+r["status"],"Group|Measurement|Value",
                  [[k,a,b] for k in ("execution","system","wrapper_diagnostics","allocation","memory")
                   for a,b in r[k].items()])
            table(doc,"tasks",title+" · historical VM","Task|Dispatches|VM cycles",
                  [[t["name"],t["execution"]["dispatches"],t["execution"]["total_vm_cycles"]] for t in r["tasks"]],1)
            for key,heading in [("opcode_distribution","Opcode frequency"),("opcode_cycle_cost","Opcode cycle cost")]:
                rows=r[key]
                if rows:
                    table(doc,key,title+" · "+heading,"|".join(rows[0]),[list(row.values()) for row in rows])
            table(doc,"checks",title+" · Studio checks","Check|Status",[[x["code"],x["status"]] for x in r["diagnostics"]["checks"]])
        if not data["reports"]:
            doc["limits"].append("No recognized complete report. Check capture boundaries.")
        doc["analysis"].append(data)


def model(root,kind,review=None):
    pins=inputs(root,kind,review)
    origin={"native":"Native","suite":"Native","plain":"Static ELF","failure":"Synthetic fixture"}.get(kind,"Legacy UART")
    limits=["No qualified STM32 performance or timing overhead. No population confidence or leak-freedom claim.",
            "Local evidence hashes only. Execution date unavailable. Physical qualification deferred."]
    if kind in ("native","suite"):
        limits.append("Synthetic clock. Cycles, residence and response timing unavailable. Counts describe observed work only.")
        limits.extend(["Task VM cycles include IRQ time. Requests do not confirm switches. Logical idle does not prove sleep.",
                       "Requested bytes measure allocation traffic. Peak measures usable bytes. Heap edges alone do not establish fragmentation.",
                       "Changes use matched pairs. Sample SD is approximate. Fractions are exact. No overall optimization verdict."])
    doc=dict(schema=VERSION,origin=origin,kind=kind,sections=[],sources={},heads={},limits=limits,
             title=dict(native="Five-task runtime",suite="Mixed workload campaign",plain="Firmware footprint",
                        uart="UART diagnostics",archives="Archived arithmetic workloads",failure="Incomplete capture",
                        **{"capture-failure":"Unbound M2 capture diagnosis"})[kind])
    if kind=="capture-failure":
        require(root.stat().st_size <= 37200, "capture too large")
        raw = root.read_bytes()
        data = validation.inspect_unbound(raw)
        doc["origin"] = data["origin"]
        doc["summary"] = f'{data["status"]} capture · comparison PROHIBITED'
        doc["limits"].append("Raw bytes establish neither BUILD authenticity nor process disposition.")
        evidence = [("Bytes", len(raw)), ("SHA-256", fp.digest(raw)),
                    ("BUILD claim", data.get("build_banner")), ("Diagnostic response", data.get("response")),
                    ("Timing", data["timing"]), ("Comparison", data["comparison"])]
        table(doc,"evidence","Capture evidence","Field|Value",evidence)
        table(doc,"diagnosis","Capture findings","Code|Action",
              [(f["code"],f["action"]) for f in data["findings"]])
    elif kind=="suite":
        suite(doc,root,review)
    elif kind=="plain":
        plain(doc,root)
    elif kind in ("native","failure"):
        native(doc,root,kind=="failure")
    else:
        historical(doc,root,kind)
    if kind=="suite":
        doc["limits"].append("P policy · -O1 -g · SUMMARY 007fB · 30,720-byte pool. Task counts and allocations are host observations.")
    require(inputs(root,kind,review)==pins,"inputs changed during analysis")
    def public(obj):
        if isinstance(obj,dict):
            return {k:public(v) for k,v in obj.items() if k!="observed"}
        if isinstance(obj,(list,tuple)):
            return [public(v) for v in obj]
        if isinstance(obj,str):
            return re.sub(r"/(?:home|root|tmp)/[^ ]+", "[local path]", obj)
        return obj
    doc=public(doc)
    pins.update(heads=doc["heads"],analysis=fp.identity(doc))
    doc["manifest"]=pins
    return doc


def cell(x):
    s=show(x)
    return "'"+s if isinstance(x,str) and s.lstrip().startswith(("=","+","-","@")) else s


def csvs(d):
    groups={}
    for t in d["sections"]:
        key=t["key"]
        if key not in groups:
            buf=groups[key]=io.StringIO(newline="")
            csv.writer(buf).writerow(["Origin","Scope","Restrictions","Input identity",*t["columns"]])
        for row in t["rows"]:
            csv.writer(groups[key]).writerow([d["origin"],cell(t["title"]),cell(" ".join(d["limits"])),
                                             fp.identity(d["manifest"]),*map(cell,row)])
    return {k+".csv":v.getvalue() for k,v in groups.items()}


def terminal(d):
    lines=[d["title"]+" · "+d["origin"],d["summary"],*d["limits"]]
    for t in d["sections"]:
        if t["key"] in ("decisions","resources","repeat","comparisons","diagnosis"):
            lines.append(" | ".join(t["columns"]))
            lines.extend(" | ".join(map(show,row)) for row in t["rows"])
    return "\n".join(lines)+"\n"


def instructions(d):
    if "studio_inputs" in d["manifest"]:
        return ("Open the original Studio experiment and select Verify pinned inputs. "
                "Keep its exact journal, workload, operation records and optional matching review. "
                "The package checksum list can also verify the downloaded files.")
    review=" --review APPROVAL_FILE" if d["manifest"]["review"] else ""
    return ("Fedora · Python 3, project checkout, native dependencies and GNU readelf. "
            "Keep the exact original evidence and tool versions. Replace SOURCE with the original store or file. "
            "Run from the repository root. Set PACKAGE to the original report directory. Use a new destination.\n\n"
            "export PYTHONPATH=.:tests/stage2:studio/src:prototypes/stage1\n"
            f'python3 -B profile_pipeline.py SOURCE {d["kind"]} report --out NEW_DIRECTORY --plan "$PACKAGE/manifest.json"{review}\n'
            '(cd NEW_DIRECTORY && sha256sum -c SHA256SUMS)')


def mdcell(x):
    return re.sub(r"([\\|*_\[\]\x60])",r"\\\1",html.escape(show(x))).replace("\n"," ").replace("\r"," ")


def markdown(d):
    lines=["# "+d["title"],terminal(d).replace("\n","  \n")]
    for t in d["sections"]:
        rows=[t["columns"],["---"]*len(t["columns"]),*t["rows"]]
        lines.extend(["## "+t["title"],"\n".join("|"+"|".join(map(mdcell,row))+"|" for row in rows)])
    lines.extend(["## Reproduction",instructions(d),"Manifest SHA-256 (canonical identity) "+fp.identity(d["manifest"])])
    return "\n\n".join(lines)+"\n"


def page(d):
    def esc(x):
        return html.escape(show(x))
    style="""
    *{box-sizing:border-box}body{margin:0;background:#f1f5f7;color:#112c40;font:15px/1.5 system-ui,sans-serif}
    main{max-width:1160px;margin:auto;padding:28px 4%}header{background:#102c42;color:white;border-radius:16px;
    padding:32px;border-top:5px solid #27c9b0}small{letter-spacing:2px;color:#89e6dc;font-weight:700}
    h1{font-size:clamp(27px,4vw,45px);letter-spacing:-1px;margin:18px 0 4px;line-height:1.15}
    header p{color:#d5e6ee;font-size:17px}aside{background:#fff8df;border-left:4px solid #dd9518;
    margin:18px 0;padding:12px 22px;color:#68460a;font-size:14px}aside div{margin:4px 0}
    section,details{background:white;border:1px solid #d6e2e7;border-radius:12px;margin:18px 0;padding:20px;
    box-shadow:0 3px 7px #17334c08}h2,summary{font-weight:700;font-size:18px;margin:0 0 14px}
    summary{cursor:pointer}article{overflow:auto}table{width:100%;border-collapse:collapse;text-align:right;
    font-variant-numeric:tabular-nums;font-size:14px}td,th{padding:10px 12px;border-bottom:1px solid #e3ecef;
    min-width:80px;vertical-align:top}th{background:#eaf2f4;color:#426173;font-size:12px}
    td:first-child,th:first-child{text-align:left}tr:hover{background:#f5fbfa}
    .id,pre{overflow-wrap:anywhere;text-align:left;white-space:pre-wrap;font:12px/1.55 monospace}
    .id{min-width:165px;max-width:275px}b{color:#006854}.stop{color:#a43c17}
    i{display:block;height:6px;border-radius:5px;background:#008677;margin-top:5px}
    nav{display:flex;gap:10px;flex-wrap:wrap}a{color:#006451;font-weight:600;padding:5px}
    @media(max-width:640px){section,details,header{padding:14px}td,th{padding:8px}main{padding:12px}}
    @media print{main,section,header{margin:0;padding:6px;box-shadow:none}body,header,header p,small{background:white;color:black}
    table{font-size:9px;table-layout:fixed}td,th,.id{min-width:0;overflow-wrap:anywhere;font-size:9px;padding:3px}
    article{overflow:visible}tr{break-inside:avoid}nav{display:none}}
    """
    out=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
         '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
         '<title>'+esc(d["title"])+'</title><style>'+style+'</style><main><header><small>MRUBY/C &nbsp; / &nbsp; ENGINEERING REPORT &nbsp; · &nbsp; '+esc(d["origin"]).upper()+'</small>',
         '<h1>'+esc(d["title"])+'</h1><p>'+esc(d["summary"])+'</p></header><aside>',
         *['<div>'+esc(x)+'</div>' for x in d["limits"]],'</aside>']
    out.append('<nav>'+''.join(f'<a href="#s{i}">{esc(t["title"])}</a>' for i,t in enumerate(d["sections"]) if t["key"] in ("outcomes","decisions","resources"))+'<a href="#proof">Evidence</a></nav>')
    for i,t in enumerate(d["sections"]):
        collapse=t["key"] in ("runs","checks","builds")
        tag="details" if collapse else "section"
        h="summary" if collapse else "h2"
        out.append(f'<{tag} id="s{i}"><{h}>'+esc(t["title"])+f'</{h}><article><table><thead><tr>'+
                   "".join("<th>"+esc(k)+"</th>" for k in t["columns"])+"</tr></thead><tbody>")
        bar=t["bar"]
        maximum=max([r[bar] for r in t["rows"] if bar is not None and isinstance(r[bar],int)] or [0])
        for row in t["rows"]:
            out.append("<tr>")
            for j,x in enumerate(row):
                val=esc(x)
                cls=' class="id"' if len(val)>28 else ""
                if val in ("PROHIBITED","failed","invalid"):
                    val='<b class="stop">'+val+'</b>'
                elif val in ("DIRECT","QUALIFIED","successful"):
                    val="<b>"+val+"</b>"
                if j==bar and maximum and type(x) is int and x>=0:
                    val+=f'<i style="width:{100*x/maximum:.4f}%"></i>'
                out.append(f"<td{cls}>"+val+"</td>")
            out.append("</tr>")
        out.append(f"</tbody></table></article></{tag}>")
    out.append('<section id="proof"><h2>Evidence and reproduction</h2><pre>'+esc(encoded(d["manifest"]))+
               '</pre><pre>'+esc(instructions(d))+'</pre></section></main></html>')
    return "".join(out)


def package(d):
    files={"report.json":encoded(d),"manifest.json":encoded(d["manifest"]),"report.md":markdown(d),
           "index.html":page(d),"summary.txt":terminal(d),"reproduce.txt":instructions(d)+"\n",**csvs(d)}
    files["SHA256SUMS"]="".join(fp.digest(v.encode())+"  "+k+"\n" for k,v in sorted(files.items()))
    return files


def check_pin(pin,current):
    require(pin["schema"]==PIN and pin["report"]==VERSION,"unsupported report schema")
    require(fp.identity(pin)==fp.identity(current),"stale report input, review, head, code or analysis")


def publish(out,files,verify=False):
    if verify:
        require(set(p.name for p in out.iterdir())==set(files),"package inventory drift")
        for k,v in files.items():
            require(filehash(out/k)==fp.digest(v.encode()),"report mismatch: "+k)
    else:
        out.mkdir(mode=0o700)
        for k,v in files.items():
            with (out/k).open("xb") as f:
                f.write(v.encode())


def cli(args):
    require(args.out and not any((args.path,args.session,args.intent,args.head,args.other,args.metric)),
            "use SOURCE KIND report --out NEW_DIR [--review FILE] [--plan MANIFEST]")
    verify=args.command=="verify-report"
    root=args.store
    out=args.out.resolve()
    require(not out.is_relative_to(root.resolve()) and not out.is_relative_to(ex.ROOT/"firmware"),
            "keep output outside evidence and firmware")
    d=model(root,args.id,args.review)
    if args.plan:
        check_pin(ex.read(args.plan),d["manifest"])
    if verify:
        check_pin(ex.read(out/"manifest.json"),d["manifest"])
    publish(out,package(d),verify)
    print(encoded(d) if args.json else terminal(d),end="")
    if not args.json:
        print("Verified" if verify else "Generated",out/"index.html")
    return 0
