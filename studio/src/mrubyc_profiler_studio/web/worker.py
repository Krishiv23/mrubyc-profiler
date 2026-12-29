"""Internal bounded native worker. Paths and actions are supplied by Studio only."""
import json
from pathlib import Path
import sys

import profile_analysis as analysis
import profile_campaign as campaign
import profile_eligibility as eligibility
import profile_pipeline as pipe
import profile_reporting as reporting
import profile_validation as validation


def main(action, name, *args):
    if action == "historical":
        path, review = map(Path, args)
        return campaign.report(path, name, review=review)
    root = Path("run").resolve()
    if action == "prepare":
        return campaign.prepare(root, name)
    if action == "run":
        marker = Path(args[0])
        return campaign.run(root, name, stop=marker.is_file)
    if action == "recover":
        with pipe.locked(root):
            design, states = campaign.startup(root, name)
            _, cursor = campaign.launches(root, design, states, reconcile=True)
            if cursor == len(design["steps"]):
                return {"phase": "completed"}
            label = design["steps"][cursor]["condition"]
            store = root / label
            with pipe.locked(store) as ops:
                current = pipe.recover(store, campaign.ID, ops)
                if current["phase"] == "paused":
                    current = pipe.ex.journal(store, campaign.ID, dict(action="resume"),
                                              head=current["head"])
                return {"phase": current["phase"]}
    if action == "inspect":
        design, states = campaign.startup(root, name)
        history, cursor = campaign.launches(root, design, states)
        return dict(design=design, progress=campaign.progress(design, history, cursor),
                    children={k: validation.validate(root / k, campaign.ID, head=s["head"])
                              for k, s in states.items()})
    review = Path("../review.json") if Path("../review.json").is_file() else None
    if action == "review":
        return campaign.report(root, name, template=True)
    if action == "check-review":
        packet = campaign.report(root, name, template=True)
        supplied = pipe.ex.read(Path("../review.pending.json"))
        campaign.check_review(packet, supplied)
        return dict(valid=True)
    if action == "results":
        return campaign.report(root, name, review=review)
    if action in {"report", "verify-report"}:
        from mrubyc_profiler_studio.web.service import publish

        doc = reporting.model(root, "suite", review)
        lifecycle = []
        for folder in sorted(Path("..").glob("operation-*")):
            request = pipe.ex.read(folder / "request.json")
            result = folder / "result.json"
            status = pipe.ex.read(result)["status"] if result.exists() else "interrupted"
            lifecycle.append([request["revision"], request["action"], status, (folder / "stop").is_file()])
        exclude = {"id", "origin"}
        intent = {key: value for key,value in pipe.ex.read(Path("../experiment.json")).items()
                  if key not in exclude}
        reporting.table(doc, "intent", "Declared experiment intent", "Field|Value", intent.items())
        reporting.table(doc, "lifecycle", "Studio operation history", "Revision|Action|Result|Stop requested", lifecycle)
        doc["manifest"]["studio_inputs"] = pipe.fp.identity(dict(intent=intent, lifecycle=lifecycle))
        output_id = pipe.fp.identity(doc)
        output = Path("../engineering-reports") / output_id
        files = reporting.package(doc)
        if action == "report":
            publish(output.parent, output_id, {key: value.encode() for key,value in files.items()})
        reporting.publish(output, files, verify=True)
        return dict(doc, studio_package_id=output_id)
    label, metric, task, point = args
    design = campaign.plan(name)
    pipe.require(label in design["conditions"], "Invalid condition")
    store = root / label
    if action == "statistics":
        return analysis.analyze(store, campaign.ID, "repeat", metric=metric or None,
                                task=task or None, point=point or None)
    if action == "eligibility":
        return eligibility.arms(validation.validate(store, campaign.ID), "repeat")
    raise ValueError("Unknown worker operation")


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:]), allow_nan=False))
