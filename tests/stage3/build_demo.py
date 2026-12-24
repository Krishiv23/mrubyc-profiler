"""Explicit isolated reproduction of one reviewed arm."""
from pathlib import Path
import sys
import profile_pipeline as p
from profile_pipeline import ex, fp


def specification():
    base = "stage2_results/s2_mvp01/s2.6/boundary/"
    refs = [ex.binding("historical",dict(bundle=base+"target/"+name, audit=base+"target.json",
            mask=mask,service=service)) for name, mask, service in
            (("summary",127,"U"),("minimal",3,"U"))]
    return dict(schema=ex.VERSION,id="arm",origin="historical",purpose="Offline build exercise",
                hypothesis="Reviewed configurations can be reconstructed",
                workload=dict(name="five",parameters={},sha256=refs[0]["expected"]["build"]["workload"]),
                runs=1,order="AB",baseline=refs[0],candidate=refs[1],
                reproduce="python3 -B tests/stage3/build_demo.py NEW_REPO_PATH")


if __name__ == "__main__":
    out = Path(sys.argv[1])
    spec = specification()
    fp.dump(out.with_suffix(".plan.json"),spec)
    ref = p.rebuild(spec,"baseline",out)
    assert p.reuse(out) == ref
    print("PASS isolated rebuild and reuse",ref["load"],ex.read(out/"result.json")["same_load"])
