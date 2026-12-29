/* Native campaign management, statistics and report presentation. */
let workloadEntries = {};
const planLabels = {repeat:"Mixed workloads · repeat", application:"Mixed workloads · reuse",
    scaling:"Mixed workloads · scaling", pressure:"Mixed workloads · retention",
    suite:"Mixed workloads · complete suite", environment:"Environmental monitoring"};

function rememberExperiment(id) {
    clearSubject();
    selectedExperiment = id;
    document.querySelector("#explorer-kind").value = studioExperiments.find(job => job.id === id)?.archived ?
        "archived-experiments" : "experiments";
    renderSessionList();
    localStorage.setItem("studio-experiment", id);
}

function asyncPanel(parent, task) {
    const output = element("div", "studio-result");
    output.append(element("p", "loading-message", "Reading evidence…"));
    parent.append(output);
    Promise.resolve().then(task).then(render => {
        if (!output.isConnected) return;
        output.replaceChildren();
        render(output);
    }).catch(error => {
        output.replaceChildren(element("p", "validation-warning", error.message));
    });
    return output;
}

function prepareForm(parent, defaultPlan) {
    const form = element("form", "studio-form");
    const plans = element("select");
    plans.setAttribute("aria-label", "Campaign design");
    for (const name of availablePlans) plans.add(new Option(planLabels[name] || name, name));
    if (availablePlans.includes(defaultPlan)) plans.value = defaultPlan;
    plans.add(new Option("Mixed workloads · configure a repeat", "configured-repeat"));
    const settings = element("fieldset", "studio-form");
    function choice(label, values) {
        const field = element("label", "", label + " ");
        const select = element("select");
        for (const value of values) select.add(new Option(value));
        field.append(select);
        settings.append(field);
        return select;
    }
    const size = choice("Items", [64,32,128]);
    const pairs = choice("Pairs", [2,1,4,8]);
    const order = choice("Order", ["ABBA","AB","BA"]);
    const update = () => {
        settings.hidden = plans.value !== "configured-repeat";
        order.options[0].disabled = pairs.value === "1";
        if (order.options[0].disabled && order.value === "ABBA") order.value = "AB";
    };
    plans.onchange = pairs.onchange = update;
    update();
    const purpose = element("input");
    purpose.maxLength = 240;
    purpose.required = true;
    purpose.setAttribute("aria-label", "Experiment purpose");
    purpose.placeholder = "Purpose";
    const hypothesis = element("input");
    hypothesis.maxLength = 500;
    hypothesis.required = true;
    hypothesis.setAttribute("aria-label", "Experiment hypothesis");
    hypothesis.placeholder = "Hypothesis";
    const submit = element("button", "studio-button", "Prepare native campaign");
    submit.classList.add("prepare-campaign");
    submit.disabled = jobBusy;
    submit.title = jobBusy ? "Wait for the running experiment to finish" : "";
    const notes = element("textarea");
    notes.maxLength = 1500;
    notes.placeholder = "Notes";
    notes.setAttribute("aria-label", "Experiment notes");
    const controls = element("input");
    controls.maxLength = 500;
    controls.placeholder = "Declared controlled variables";
    controls.setAttribute("aria-label", "Declared controlled variables");
    form.append(plans, settings, purpose, hypothesis, notes, controls, submit);
    parent.append(form);
    form.onsubmit = async event => {
        event.preventDefault();
        submit.disabled = true;
        try {
            const item = await api("/experiments", {method:"POST", headers:{"Content-Type":"application/json"},
                body:JSON.stringify({
                    plan:plans.value === "configured-repeat" ?
                        `repeat-${size.value}-${pairs.value}-${order.value.toLowerCase()}` : plans.value,
                    purpose:purpose.value, hypothesis:hypothesis.value, notes:notes.value,
                    controlled_variables:controls.value
                })});
            if (!form.isConnected) return;
            rememberExperiment(item.id);
            document.querySelector("#explorer-kind").value = "experiments";
            await refreshExplorer();
            renderSessionList();
            if (selectedExperiment === item.id && ["experiments","workloads"].includes(activeView)) go("experiments");
        } catch (error) {
            showError(error);
        } finally {
            submit.disabled = false;
        }
    };
}

function experimentsView() {
    inspectionHeader("Native experiments", "Registered workloads · host execution");
    const item = studioExperiments.find(job => job.id === selectedExperiment);
    if (!item) {
        prepareForm(panel("Prepare experiment"), selectedWorkload === "environment" ? "environment" : "repeat");
        return;
    }
    const details = panel("Campaign status");
    const last = item.operations.at(-1);
    properties(details, {Experiment:item.id, Purpose:item.purpose,Hypothesis:item.hypothesis,Design:planLabels[item.plan] ?? item.plan,
        State:item.archived ? "archived" : last?.action === "prepare" && last.status === "completed" ? "prepared" :
            last?.status === "exhausted" ? "completed" : last?.status,
        Operation:last?.action,Scheduled:item.planned,Launched:item.launched,Clock:"Synthetic",
        Notes:item.notes, "Declared controls":item.controls});
    function operation(name) {
        return async () => {
            await api(`/experiments/${item.id}/actions/${name}`, {method:"POST",
                headers:{"Content-Type":"application/json"},body:JSON.stringify({revision:item.operations.length})});
            await refreshExplorer();
            renderSessionList();
            if (selectedExperiment === item.id && ["experiments","workloads"].includes(activeView)) go("experiments");
        };
    }
    if (!item.archived && (last?.status === "paused" ||
        last?.status === "completed" && ["prepare","recover"].includes(last.action))) {
        details.append(button(last.status === "paused" || last.action === "recover" ? "Resume campaign" :
            "Execute campaign", operation("run")));
    }
    if (last?.action === "run" && last.status === "running") {
        details.append(item.stop_requested ? element("p","analysis-note","Waiting for the current attempt to finish.") :
            button("Stop after current attempt", operation("stop")));
    }
    if (last && last.status !== "running") {
        details.append(button(item.archived ? "Restore experiment" : "Archive experiment",
            operation(item.archived ? "restore" : "archive")));
    }
    if (!item.archived && ["run","recover"].includes(last?.action) && ["failed","interrupted"].includes(last.status)) {
        details.append(button("Reconcile interrupted attempt", operation("recover")));
    }
    if (last?.status === "failed" || last?.status === "interrupted") {
        details.append(element("p", "validation-warning",
            "The operation did not finish. Inspect the retained log and attempt history before resuming."));
        asyncPanel(details, async () => {
            const log = await api(`/experiments/${item.id}/log`);
            return output => output.append(element("pre", "job-log", log.tail));
        });
    }
    details.append(button("New experiment", () => {selectedExperiment = null; localStorage.removeItem("studio-experiment"); go("experiments");}));
    if (!last || last.status === "running" || (last.action === "prepare" && last.status !== "completed")) return;
    dataTable(panel("Operation history"), ["Revision","Action","Status"],
        item.operations.map(row => [row.revision,row.action,row.status]), [0]);
    asyncPanel(panel("Scheduled work and attempts"), async () => {
        const prefix = `/experiments/${item.id}`;
        const data = await api(prefix + "/inspection");
        return output => {
            properties(output, {Scheduled:data.progress.planned,Completed:data.progress.completed,
                Attempted:data.progress.attempted,Failed:data.progress.failed});
            dataTable(output, ["Order","Condition","Arm","Intent"], data.design.steps.map((step,index) =>
                [index+1,step.condition,step.arm,step.intent]), [0]);
            for (const [condition, child] of Object.entries(data.children)) {
                const area = panel(condition, output);
                properties(area, {"Attempt history digest":child.head, "Inputs checked":child.inputs_checked});
                dataTable(area, ["Attempt","Arm","Status","Timing"], child.attempts.map(row => [
                    button(row.session, async () => {
                        const revision = ++selectionRevision;
                        const attempt = await api(prefix + "/attempts/" + row.session);
                        if (revision !== selectionRevision) return;
                        studioSelection = {...attempt, experimentId:item.id};
                        currentSession = null;
                        selectedSessionId = null;
                        document.querySelector("#explorer-kind").value = "experiments";
                        renderSessionList();
                        document.querySelector("#data-origin").textContent = "Native · synthetic clock";
                        go("overview");
                        statusMessage.textContent = "Selected native attempt · " + attempt.terminal;
                    }),row.arm,row.terminal,row.dimensions.timing
                ]));
            }
            if (data.progress.attempted) {
                output.append(button("Open comparison and statistics", () => go("statistics")));
            }
            if (data.progress.completed === data.progress.planned) {
                output.append(button("Review packet", () => go("review")));
                output.append(button("Engineering report", () => go("reports")));
            }
        };
    });
}

function statisticalView() {
    inspectionHeader("Campaign comparison", "Comparison eligibility and matched statistics");
    const id = selectedExperiment;
    workspace.append(button("Reviewed historical campaign", () => go("historical")));
    if (!id) return workspace.append(element("p", "empty-message", "Select an experiment first."));
    showCampaign(() => api(`/experiments/${id}/results`));
}

function historicalView() {
    inspectionHeader("Reviewed historical campaign", "Read-only evidence · no new execution");
    showCampaign(() => api("/historical"));
}

function showCampaign(load) {
    asyncPanel(panel("Comparison decisions"), async () => {
        const result = await load();
        return output => {
            if (!result.blocks) {
                output.append(element("p","empty-message",result.reason || "No campaign results"));
                return;
            }
            dataTable(output, ["Contrast","Decision","Reasons"], Object.entries(result.blocks).map(([name,block]) =>
                [name,block.decision,block.reasons.map(code => code + " · " + (result.actions[code] || ""))]));
            if (result.review_identity) properties(output, {"Review identity":result.review_identity});
            for (const [name, block] of Object.entries(result.blocks)) {
                const section = panel(name + " · metric eligibility", output);
                dataTable(section, ["Metric","Unit","Decision","Matched pairs","Median difference","Reason codes"],
                    Object.entries(block.metrics).map(([key,series]) => [
                        button(key, () => {
                            const detail = panel(key + " · pair details", section);
                            dataTable(detail, ["Pair","Order","Decision","Baseline","Candidate","Change","Percent","Speedup","Reasons"],
                                series.pairs.map(pair => [pair.pair,pair.order,pair.decision,pair.baseline,
                                    pair.candidate,pair.delta,pair.percent,pair.speedup,pair.reasons]), [0,3,4,5,6,7]);
                        }),series.unit,series.decision,series.effect.complete,series.effect.paired_difference?.median,
                        [...new Set(series.pairs.flatMap(pair => pair.reasons))]
                    ]), [3,4]);
            }
            for (const [condition, info] of Object.entries(result.conditions)) {
                dataTable(panel(condition + " · individual condition statistics",output),
                    ["Metric","Unit","Samples","Mean","Median","Min","Max","Sample SD"],
                    Object.entries(info.metrics).map(([key,row]) => [
                        key,row.unit,row.n,row.mean,row.median,row.minimum,row.maximum,row.sd]),[2,3,4,5,6,7]);
            }
        };
    });
}

function reviewView() {
    inspectionHeader("Human review", "Approval applies to exact reviewed evidence");
    if (!selectedExperiment) return workspace.append(element("p", "empty-message", "Select an experiment first."));
    const id = selectedExperiment;
    properties(panel("Review target"), {Experiment:id, Purpose:studioExperiments.find(job => job.id === id)?.purpose});
    asyncPanel(panel("Review packet"), async () => {
        const packet = await api(`/experiments/${id}/review`);
        return output => {
            properties(output, {...packet, pairs:undefined});
            dataTable(output, ["Pair","Measurements","Controls matched","Outcomes verified"], Object.entries(packet.pairs)
                .map(([name,row]) => [name,row.measurements,row.controls_matched,row.outcomes_verified]));
            const file = element("input");
            file.type = "file";
            file.setAttribute("aria-label", "Existing owner review record");
            output.append(file,button("Import matching review", async () => {
                if (!file.files[0]) throw new Error("Choose a review record");
                await api(`/experiments/${id}/review`, {method:"POST",body:file.files[0],
                    headers:{"Content-Type":"application/octet-stream"}});
                if (file.isConnected && selectedExperiment === id) go("statistics");
            }));
        };
    });
}

function resourcesView() {
    inspectionHeader("Resources", "Static footprint and physical cost availability");
    asyncPanel(panel("Build evidence"), async () => {
        const data = await api("/resources");
        return output => {
            properties(output, {Scope:data.scope, Status:data.status || "Verified static inputs",
                Reason:data.reason, "Physical qualification":data.physical_qualification});
            if (data.delta) {
                dataTable(output, ["Measure","OFF","SUMMARY","Difference"],
                    Object.entries(data.delta).map(([key,value]) => [key,data.off[key],data.summary[key],value]),[1,2,3]);
                const downloads = element("div");
                for (const action of ["generate","verify"]) {
                    output.append(button(action === "generate" ? "Generate resource report" : "Verify resource report", async () => {
                        const response = await api("/resources/report/" + action,{method:"POST"});
                        downloads.replaceChildren();
                        for (const name of ["index.html","report.json","report.md","resources.csv","costs.csv"]) {
                            const link = element("a","studio-export",name);
                            link.href = `/api/v1/reports/${response.id}/files/${name}`;
                            downloads.append(link);
                        }
                        statusMessage.textContent = action === "generate" ? "Resource report generated" : "Resource report verified";
                    }));
                }
                output.append(downloads);
            }
            dataTable(panel("Overhead availability", output),["Category","Unit","Result or reason","Required evidence"],
                Object.entries(data.overhead).map(([key,row]) => [key,row.unit,row.delta ?? row.unavailable,row.required]),[2]);
        };
    });
}

function reportsView() {
    inspectionHeader("Engineering reports", "Local pinned inputs");
    if (studioSelection?.report) {
        const doc = studioSelection.report;
        properties(panel("Imported report · inputs unverified"), {
            Title:doc.title, Summary:doc.summary, Origin:doc.origin, Limits:doc.limits,
            Integrity:studioSelection.integrity
        });
        for (const section of doc.sections) dataTable(panel(section.title), section.columns, section.rows);
        return;
    }
    const legacy = ["uart","m2"].includes(studioSelection?.kind);
    const id = legacy ? studioSelection.id : selectedExperiment;
    if (!id) return workspace.append(element("p", "empty-message",
        selectedSessionId ? "Historical UART " + selectedSessionId + " · Import the original UART file to generate a report." :
        "Select a UART or M2 import, or a prepared experiment."));
    if (!legacy) {
        const last = studioExperiments.find(job => job.id === id)?.operations.at(-1);
        if (!last || last.status === "running" || last.action === "prepare") {
            workspace.append(element("p","empty-message","Experiment " + id + " · Wait for an attempted run before reporting."));
            return;
        }
    }
    const prefix = legacy ? `/reports/${id}` : `/experiments/${id}/report`;
    const controls = panel("Report operations");
    const target = legacy ? studioSelection.filename : studioExperiments.find(job => job.id === id)?.purpose;
    properties(controls, {Subject:target, Scope:legacy ? "Whole import" : "Entire campaign", Identity:id});
    let request = 0;
    const result = element("div");
    workspace.append(result);
    for (const action of ["generate", "verify"]) {
        controls.append(button(action === "generate" ? "Generate report" : "Verify pinned inputs", async () => {
            const token = ++request;
            result.textContent = "Checking report inputs…";
            let doc;
            try {
                doc = await api(prefix + "/" + action,{method:"POST"});
            } catch (error) {
                if (request === token) result.textContent = error.message + " · Check inputs and retry.";
                return;
            }
            if (request !== token || !result.isConnected) return;
            result.replaceChildren();
            const info = panel(doc.title, result);
            properties(info, {Summary:doc.summary, Origin:doc.origin});
            const limits = element("ul", "report-limits");
            for (const limit of doc.limits) limits.append(element("li", "", limit));
            info.append(limits);
            for (const name of ["index.html","report.md","report.json","manifest.json","summary.txt","SHA256SUMS",
                ...new Set(doc.sections.map(section => section.key + ".csv"))]) {
                const link = element("a","studio-export",name);
                const path = doc.studio_report_id ? `/reports/${doc.studio_report_id}` :
                    doc.studio_package_id ? `${prefix}/packages/${doc.studio_package_id}` : prefix;
                link.href = "/api/v1" + path + "/files/" + name;
                info.append(link);
            }
            for (const section of doc.sections) {
                const preview = element("details","report-preview");
                preview.append(element("summary","",section.title));
                preview.ontoggle = () => {
                    if (preview.open && !preview.querySelector("table")) dataTable(preview, section.columns, section.rows);
                };
                info.append(preview);
            }
            statusMessage.textContent = action === "verify" ? "Report verified against pinned inputs" : "Report generated";
        }));
    }
}

function workloadsView() {
    inspectionHeader("Workload registry", "Registered native programs");
    const item = workloadEntries[selectedWorkload];
    dataTable(panel("Workloads"),["Workload","Description"],
        Object.entries(workloadEntries).map(([key,row]) => [
            button(key, () => {selectedWorkload = key; go("workloads");}),row.description]));
    if (item) properties(panel(selectedWorkload), item);
    if (selectedWorkload === "environment") {
        const area = panel("Environmental monitoring");
        area.append(element("p","analysis-note","Compare fresh sample storage with a reusable ring buffer for sensor readings. Inspect requested bytes, new allocations, peak live bytes and closing occupancy. Native synthetic clocks cannot establish timing gains. Paired conclusions require matched review."), button("Open registered evidence", () => go("registered")));
    }
    if (!item || ["mixed","environment"].includes(selectedWorkload)) {
        prepareForm(panel("Prepare experiment"), selectedWorkload === "environment" ? "environment" : "repeat");
    }
}

