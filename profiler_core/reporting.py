"""Offline report projections. No capture or experiment producers."""
import csv
import html
import io
import json
from pathlib import Path
import re
import sys

from profiler_core import legacy
from profiler_core import validation
from profiler_core import firmware as fp
from profiler_core.firmware import require

VERSION = "mrubyc-profiler/report/1"
PIN = "mrubyc-profiler/report-input/2"

def filehash(path):
    require(path.is_file() and not path.is_symlink(),"missing or unsafe report input")
    return fp.sha(path)



def inputs(root, kind):
    core = Path(__file__).resolve().parent
    code = [core/"reporting.py", core/"firmware.py"]
    if kind == "uart":
        code.append(core/"legacy.py")
        studio = core.parent/"studio/src/mrubyc_profiler_studio"
        for folder in ("importer", "models"):
            code.extend((studio/folder).rglob("*.py"))
    else:
        code.append(core/"validation.py")
        code.extend((core/"contracts").glob("*.py"))
        code.append(core/"contracts/catalogue.psv")
        code.append(core/"contracts/session.schema.json")
    hashes = {p.relative_to(core.parent).as_posix(): filehash(p) for p in code}
    return dict(schema=PIN, report=VERSION, kind=kind, evidence=filehash(root),
                implementation=fp.identity(hashes), python=list(sys.version_info[:3]))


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


def uart(doc,p):
    doc["summary"]="UART observations · controlled comparison prohibited"
    doc["limits"].append("No firmware identity, trusted session, counter assurance, coverage or M2 CRC. Residual and opcode cycles do not measure overhead.")
    doc["analysis"]=[]

    require(p.stat().st_size<=16*1024*1024,"capture too large")
    data=legacy.inspect(p.read_bytes(),"capture.txt")
    label="Legacy"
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



def model(root, kind):
    require(kind in ("uart", "capture-failure"), "Unsupported report kind")
    pins = inputs(root, kind)
    origin = "Legacy UART"
    limits=["No qualified STM32 performance or timing overhead. No population confidence or leak-freedom claim.",
            "Local evidence hashes only. Execution date unavailable. Physical qualification deferred."]
    doc=dict(schema=VERSION,origin=origin,kind=kind,sections=[],sources={},heads={},limits=limits,
             title="UART diagnostics" if kind == "uart" else "Unbound M2 capture diagnosis")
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
    else:
        uart(doc,root)
    require(inputs(root,kind)==pins,"inputs changed during analysis")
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
        if t["key"] in ("tasks","diagnosis"):
            lines.append(" | ".join(t["columns"]))
            lines.extend(" | ".join(map(show,row)) for row in t["rows"])
    return "\n".join(lines)+"\n"



def instructions(d):
    return "Import the identical capture in Studio and generate the report with the same code and Python version. Compare manifest.json and SHA256SUMS."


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
    out.append('<nav>'+''.join(f'<a href="#s{i}">{esc(t["title"])}</a>' for i,t in enumerate(d["sections"]) if t["key"] in ("legacy","tasks","diagnosis"))+'<a href="#proof">Evidence</a></nav>')
    for i,t in enumerate(d["sections"]):
        collapse=t["key"] == "checks"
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
