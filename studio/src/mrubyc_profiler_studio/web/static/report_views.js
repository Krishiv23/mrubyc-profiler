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
    const id = legacy ? studioSelection.id : null;
    if (!id) return workspace.append(element("p", "empty-message",
        selectedSessionId ? "Historical UART " + selectedSessionId + " · Import the original UART file to generate a report." :
        "Select a UART or M2 import."));
    const prefix = `/reports/${id}`;
    const controls = panel("Report operations");
    const target = studioSelection.filename;
    properties(controls, {Subject:target, Scope:"Whole import", Identity:id});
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
                const path = `/reports/${doc.studio_report_id}`;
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
