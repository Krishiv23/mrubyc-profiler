/* Stage 3 data is projected by Python. This module only selects and presents it. */
let studioSelection = null;
let selectionRevision = 0;
let studioImports = [];
let studioExperiments = [];
let metricDefinitions = {};
let selectedExperiment = null;
function clearSubject() {
    selectionRevision++;
    selectedExperiment = selectedSessionId = studioSelection = currentSession = null;
    opcodeSearch = opcodeFamilyFilter = legacyTaskSearch = "";
    activeTaskIndex = selectedOpcodeName = null;
    sessionStorage.removeItem("studio-import");
    renderSessionList();
    return selectionRevision;
}
let selectedWorkload = null;
let importDialog;
let menuPopup;
let jobBusy = false;

async function api(path, options = {}) {
    const response = await fetch("/api/v1" + path, {
        signal: AbortSignal.timeout(120000), ...options, headers: {"X-Profiler-Studio": "1", ...options.headers}
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Request rejected");
    return data;
}

function button(label, action) {
    const control = element("button", "studio-button", label);
    control.type = "button";
    control.onclick = async () => {
        if (control.disabled) return;
        try {
            const pending = action();
            if (pending instanceof Promise) {
                control.disabled = true;
                await pending;
            }
        } catch (error) {
            if (control.isConnected) showError(error);
        } finally {
            control.disabled = false;
        }
    };
    return control;
}

function showError(error) {
    statusMessage.textContent = error.message;
    workspace.querySelector(".operation-error")?.remove();
    const alert = element("p","operation-error validation-warning",error.message);
    alert.setAttribute("role","alert");
    workspace.prepend(alert);
}

function panel(title, parent = workspace) {
    const section = element("section", "studio-panel");
    section.append(element("h3", "section-title", title));
    parent.append(section);
    return section;
}

function display(value) {
    if (value === null || value === undefined) return "Unavailable";
    if (Array.isArray(value)) return value.map(display).join(", ");
    if (typeof value === "object") return value.unavailable || JSON.stringify(value);
    return String(value);
}

function dataTable(parent, labels, rows, numeric = []) {
    const scroll = element("div", "studio-table-scroll");
    const table = element("table", "data-table studio-table");
    const heading = table.createTHead().insertRow();
    labels.forEach((label, index) => {
        const cell = element("th", numeric.includes(index) ? "numeric" : "", label);
        cell.scope = "col";
        heading.append(cell);
    });
    const body = table.createTBody();
    for (const values of rows) {
        const row = body.insertRow();
        values.forEach((value, index) => {
            const cell = row.insertCell();
            if (numeric.includes(index) || typeof value === "number") cell.className = "numeric";
            if (value instanceof Node) cell.append(value);
            else if (typeof value === "string" && /^[a-f0-9]{32,64}$/.test(value)) {
                const full = element("details","full-id");
                full.append(element("summary","",value.slice(0,12) + "…"),element("code","",value));
                full.title = value;
                cell.append(full);
            } else if (value === "REVIEW") cell.textContent = "Human review required";
            else if (value === "PROHIBITED") cell.textContent = "Not eligible";
            else cell.textContent = display(value);
        });
    }
    scroll.append(table);
    parent.append(scroll);
    return table;
}

function properties(parent, object) {
    const rows = Object.entries(object || {}).map(([key,value]) => {
        if (!Array.isArray(value)) return [key,value];
        const list = element("ul","report-limits");
        for (const entry of value) list.append(element("li","",display(entry)));
        return [key,value.length ? list : "None"];
    });
    dataTable(parent, ["Field", "Value"], rows).classList.add("properties");
}

function findings(parent, rows) {
    if (!rows?.length) return;
    dataTable(parent, ["Dimension", "Verdict", "Reason", "Observed", "Action"],
        rows.map(r => [r.dimension, r.status, r.code || r.reason, r.observed, r.action]));
}

let explorerRevision = 0;
async function refreshExplorer() {
    const revision = ++explorerRevision;
    const [a, b] = await Promise.all([api("/imports"), api("/experiments")]);
    if (revision !== explorerRevision) return;
    studioImports = a.imports;
    studioExperiments = b.experiments;
    updateJobStatus();
    sessionCount.textContent = `${sessions.length + studioImports.length} local records`;
}

function updateJobStatus() {
    const running = studioExperiments.find(item => item.operations.at(-1)?.status === "running");
    jobBusy = !!running;
    for (const control of document.querySelectorAll(".prepare-campaign")) {
        control.disabled = jobBusy;
        control.title = jobBusy ? "Wait for the running experiment to finish" : "";
    }
    document.querySelector("#job-status").textContent = running
        ? `${running.plan} · ${running.operations.at(-1).action} · ${running.launched} / ${running.planned} attempts launched`
        : "";
}

function explorerMatches(item) {
    const query = document.querySelector("#session-filter").value.toLowerCase();
    return Object.values(item).some(value => typeof value === "string" && value.toLowerCase().includes(query));
}

function entry(name, note, active, onClick) {
    const control = button(name, onClick);
    control.className = "session-entry" + (active ? " selected" : "");
    control.append(element("span", "session-entry-meta", note));
    return control;
}

function explorerPage(items, selected, draw) {
    const matches = items.filter(explorerMatches);
    const current = matches.findIndex(row => row.id === selected);
    const size = 100;
    function page(offset) {
        const block = element("div","explorer-page");
        sessionList.prepend(block);
        const move = start => {
            block.remove();
            page(start);
        };
        if (offset) block.append(button("Previous 100", () => move(offset-size)));
        for (const item of matches.slice(offset,offset+size)) {
            block.append(draw(item));
        }
        if (matches.length > offset+size) block.append(button("Next records", () => move(offset+size)));
        if (!block.childElementCount) block.remove();
    }
    page(Math.floor(Math.max(0,current)/size)*size);
}

function renderExplorerEntries() {
    const kind = document.querySelector("#explorer-kind").value;
    if (["sessions","reports","archive"].includes(kind)) {
        const imports = studioImports.filter(item =>
            Boolean(item.archived) === (kind === "archive") &&
            (kind !== "reports" || ["uart","m2","report","package"].includes(item.kind)));
        explorerPage(imports, studioSelection?.id, item =>
            entry(item.filename, `${item.origin} · ${item.status} · ${item.id.slice(0,8)}`,
                studioSelection?.id === item.id, async () => {
                    await selectImport(item.id);
                    if (kind === "reports" && studioSelection?.id === item.id) go("reports");
                }));
        return kind !== "sessions";
    }
    if (kind === "experiments" || kind === "archived-experiments") {
        const jobs = studioExperiments.filter(item => Boolean(item.archived) === (kind === "archived-experiments"));
        explorerPage(jobs, selectedExperiment, item =>
            entry(item.purpose, `${item.plan} · ${item.id.slice(0,8)} · ${item.operations.at(-1)?.status || "created"}`,
                selectedExperiment === item.id, () => {rememberExperiment(item.id); go("experiments");}));
    } else {
        for (const [key, definition] of Object.entries(workloadEntries).filter(([, value]) => explorerMatches(value))) {
            sessionList.append(entry(key, definition.family, activeView === "workloads" && selectedWorkload === key, () => {
                selectedWorkload = key;
                go("workloads");
            }));
        }
    }
    return true;
}

function go(view) {
    statusMessage.textContent = "Ready";
    if (["registered","resources","historical","workloads"].includes(view)) clearSubject();
    else selectionRevision++;
    if (view === "experiments" && !selectedExperiment) {
        clearSubject();
        document.querySelector("#explorer-kind").value = "experiments";
        renderSessionList();
        const saved = localStorage.getItem("studio-experiment");
        if (studioExperiments.some(job => job.id === saved)) rememberExperiment(saved);
    }
    activeView = view;
    renderActiveView();
}

async function selectImport(id) {
    const revision = clearSubject();
    workspaceTitle.textContent = "Opening import";
    document.querySelector("#data-origin").textContent = "Local import";
    statusMessage.textContent = "Opening import";
    workspaceInfo.textContent = id.slice(0,12);
    workspace.replaceChildren(element("div", "loading-message", "Reading imported evidence…"));
    let item;
    try { item = await api("/imports/" + id); }
    catch (error) {
        if (revision !== selectionRevision) return;
        workspaceTitle.textContent = "Import unavailable";
        workspace.replaceChildren(element("p","validation-warning",id + " · " + error.message),
            button("Retry", () => selectImport(id)), button("Refresh records", loadSessions));
        statusMessage.textContent = error.message;
        return;
    }
    if (revision !== selectionRevision) return;
    studioSelection = item;
    document.querySelector("#explorer-kind").value = item.archived ? "archive" : "sessions";
    sessionStorage.setItem("studio-import", id);
    const first = item.reports?.find(row => row.system);
    setLegacyReport(first);
    renderSessionList();
    document.querySelector("#data-origin").textContent = item.origin;
    go(item.overhead ? "overhead" : item.observation ? (item.observation.mode === "H" ? "hotspots" : "timeline") :
        item.report ? "reports" : first ? "overview" : "validation");
}

function setLegacyReport(row) {
    currentSession = row && {...row, metadata: {session_id: studioSelection.id}};
    selectedOpcodeName = null;
    studioSelection.reportIndex = row?.source?.report_index;
}

function importCapture(kind = "uart") {
    if (!importDialog) {
        importDialog = element("dialog", "studio-dialog");
        importDialog.setAttribute("aria-labelledby", "import-heading");
        const heading = element("h3", "section-title", "Import local capture");
        heading.id = "import-heading";
        const form = element("form", "studio-form");
        const type = element("select");
        type.setAttribute("aria-label", "Capture format");
        for (const [value, label] of Object.entries({uart: "UART or Picocom text", observation: "Hotspots, timeline or overhead (.obs)",
                m2: "Raw M2 frame", session: "Structured session/2.0", report:"Engineering report JSON", package:"Checksummed report ZIP"})) type.add(new Option(label, value));
        const file = element("input");
        file.type = "file";
        file.required = true;
        file.setAttribute("aria-label", "Capture file");
        const submit = element("button", "studio-button", "Import");
        const error = element("div", "validation-warning");
        error.setAttribute("role", "alert");
        form.append(type, file, submit, button("Cancel", () => importDialog.close()), error);
        form.onsubmit = async event => {
            event.preventDefault();
            const selected = file.files[0];
            const revision = selectionRevision;
            submit.disabled = true;
            error.textContent = "";
            try {
                const item = await api(`/imports/${type.value}?filename=${encodeURIComponent(selected.name)}`,
                    {method: "POST", body: selected, headers: {"Content-Type": "application/octet-stream"}});
                importDialog.close();
                await refreshExplorer();
                if (revision !== selectionRevision) return;
                await selectImport(item.id);
                if (studioSelection?.id !== item.id) return;
                statusMessage.textContent = item.duplicate ? "Duplicate import · existing evidence selected" : "Capture retained";
            } catch (failure) {
                error.textContent = failure.message;
            } finally {
                submit.disabled = false;
            }
        };
        importDialog.append(heading, form);
        document.body.append(importDialog);
    }
    importDialog.querySelector("select").value = kind;
    importDialog.querySelector('input[type="file"]').value = "";
    importDialog.querySelector('[role="alert"]').textContent = "";
    importDialog.showModal();
}

function metricTable(parent, metrics, selectable = true) {
    const search = element("input", "studio-search");
    search.type = "search";
    search.placeholder = "Find metric, unit or reason…";
    search.setAttribute("aria-label", "Find measurement");
    if (selectable) parent.append(search);
    const results = element("div");
    const detail = element("div", "metric-detail");
    parent.append(results, detail);
    function draw() {
        const query = search.value.toLowerCase();
        results.replaceChildren();
        const matching = metrics.filter(({row, code, validity}) =>
            [row.id, row.unit, code, validity, metricDefinitions[row.id]?.name]
                .some(v => String(v || "").toLowerCase().includes(query)));
        if (!matching.length) {
            detail.replaceChildren();
            results.append(element("p","empty-message","No matching measurements."));
            if (query) results.append(button("Clear filter", () => {search.value = ""; draw();}));
            return;
        }
        const rows = matching.map(({row, validity, code}) => {
            const formula = {
                "heap.fragment":"floor(1,000,000 × (free − largest free block) / free) ppm. Undefined when free is zero.",
                "heap.pressure":"floor(1,000,000 × occupied / arena) ppm. Arena excludes the pool header."
            }[row.id];
            const derived = formula && row.status === "measured";
            const name = selectable ? row.id : metricDefinitions[row.id]?.name || row.id;
            const control = button(name, () => {
                detail.replaceChildren();
                const definition = metricDefinitions[row.id];
                properties(detail, definition ? {"Metric ID":row.id, "Definition": definition.name, "Scope": definition.boundary,
                    "Validity requirements": definition.valid_if, "Aggregation": definition.aggregate,
                    "Source": formula || definition.source, "Width": definition.type, "Availability":row.status,
                    "Reason":row.reason || code, "Coverage":row.seen === undefined ? undefined :
                        `${row.seen}/${row.expected}`} : {"Definition": "Unsupported wire field"});
                statusMessage.textContent = row.id;
            });
            const value = ["invalid","unknown"].includes(validity) || code === "SYNTHETIC_CLOCK"
                ? undefined : row.value;
            control.title = row.id;
            if (!selectable) return [control, value, row.unit, validity];
            return [control, row.subject ?? "—", row.point ?? "—", value, row.unit, derived ? "Derived" : row.status,
                validity, derived && validity === "valid" ? formula : row.reason || code, row.seen === undefined ? "—" : `${row.seen}/${row.expected}`];
        });
        if (!selectable) {
            dataTable(results, ["Metric","Value","Unit","Validity"], rows, [1]).classList.add("task-metric-table");
        } else {
            dataTable(results, ["Metric","Subject","Point","Value","Unit","Availability","Validity","Reason","Coverage"],
                rows, [1,3,8]).classList.add("metric-table");
        }
    }
    search.oninput = draw;
    draw();
}

function definitionRows() {
    return Object.entries(metricDefinitions).map(([id, definition]) => ({
        row: {id, unit: definition.unit, status: "unavailable"},
        code: "NO_SELECTED_OBSERVATION", validity: "unavailable"
    }));
}

function inspectionHeader(title, note) {
    workspace.replaceChildren();
    workspaceTitle.textContent = title;
    workspaceInfo.textContent = note;
}

function validationView() {
    inspectionHeader("Measurement validation", studioSelection?.origin || "SUMMARY definitions");
    if (studioSelection) {
        const item = studioSelection;
        const info = panel("Evidence");
        properties(info, {Origin:item.origin, Status:item.status ?? item.terminal,
            Timing:item.timing ?? item.dimensions?.timing,
            Eligibility:item.comparison ?? item.dimensions?.comparison, "SHA-256":item.raw_sha256});
        if (item.kind) {
            info.append(button(item.archived ? "Restore to session explorer" : "Archive in session explorer", async () => {
                const result = await api(`/imports/${item.id}/archive`, {method:"POST",
                    headers:{"Content-Type":"application/json"},body:JSON.stringify({archived:!item.archived})});
                if (studioSelection?.id !== item.id) return;
                studioSelection.archived = result.archived;
                await refreshExplorer();
                renderSessionList();
                if (studioSelection?.id === item.id && activeView === "validation") go("validation");
            }));
        }
        findings(info, item.findings);
        if (item.dimensions) properties(panel("Validation dimensions"), item.dimensions);
        if (item.experiment_dimensions) properties(panel("Experiment integrity"), item.experiment_dimensions);
        if (item.reports) {
            dataTable(panel("UART report occurrences"), ["Report", "Status", "Duplicate of", "Diagnostics"],
                item.reports.map(row => [row.index ?? row.source?.report_index, row.status,
                    row.source?.duplicate_of || "—", [...(row.diagnostics?.errors || []), ...(row.diagnostics?.warnings || [])]]));
        }
    } else if (currentSession) {
        properties(panel("Legacy UART checks"), {"Timing assurance":"Unassured", "Comparison":"Legacy compatibility only",
            Errors:currentSession.diagnostics?.errors, Warnings:currentSession.diagnostics?.warnings});
    }
    metricTable(panel("SUMMARY metric inspector"), studioSelection?.metrics || definitionRows());
}

function aggregateBars(area, bars, labels = {}) {
    for (const row of bars) {
        const line = element("div", "aggregate-bar");
        const label = labels[row.label] || row.label;
        const graphic = element("progress");
        graphic.max = row.denominator;
        graphic.value = row.value;
        graphic.setAttribute("aria-label", label);
        line.append(element("span", "", label), graphic,
            element("span", "numeric", `${row.value} / ${row.denominator} ${row.unit}`));
        area.append(line);
    }
}

function modernAnalysis() {
    const item = studioSelection;
    if (activeView === "opcodes") {
        inspectionHeader("Opcode Explorer", item.origin);
        workspace.append(element("p", "empty-message",
            "This input has no opcode instrumentation. Import a legacy UART report with opcode frequency or cycle tables."));
        return;
    }
    inspectionHeader({overview:"Session overview",tasks:"Tasks",memory:"Memory",scheduler:"Scheduler"}[activeView],
        item.origin);
    if (!item.metrics) {
        const records = item.wire_fields?.records || item.session?.records;
        if (records) {
            workspace.append(element("p", "validation-warning",
                "Restricted inspection. Rows are unverified claims from the imported bytes."));
            metricTable(panel("Imported rows"), records.map(row => ({row, validity:"limited", code:"UNBOUND"})));
        } else {
            workspace.append(element("p", "empty-message", "Open Validation to inspect the import findings."));
        }
        return;
    }
    const meta = item.metadata || {};
    const rows = item.metrics;
    const scope = {overview: r => ["app.cycles","vm.dispatches","vm.unmatched","task.completed","task.exceptions",
            "heap.live","alloc.peak","alloc.failures"].includes(r.id),
        tasks: r => r.id.startsWith("task."),
        memory: r => /^(alloc|heap)\./.test(r.id),
        scheduler: r => /^(vm|task|sched)\./.test(r.id)};
    if (activeView === "overview") {
        properties(panel("Session and build"), {Session:item.session, Workload:item.condition,
            Mode:meta.mode, Target:meta.target?.mcu, Timing:item.dimensions?.timing,
            Outcome:meta.outcome, Loss:meta.loss, "ELF SHA-256":meta.build?.elf});
        if (item.functional_outputs) {
            dataTable(panel("Verified functional outputs"), ["Task","Result"],
                Object.entries(item.functional_outputs).map(([key,value]) => [item.task_labels?.[key] || key,value]), [1]);
        }
        findings(panel("Findings"), item.findings);
        workspace.append(button("Inspect validation", () => go("validation")));
    }
    if (["memory","overview"].includes(activeView) && item.charts?.heap.length) {
        aggregateBars(panel("Allocator arena snapshots"), item.charts.heap);
    }
    if (["scheduler","overview"].includes(activeView) && item.charts?.dispatches.length) {
        aggregateBars(panel("Dispatch distribution"), item.charts.dispatches, item.task_labels);
    }
    const filtered = rows.filter(({row}) => (scope[activeView] || scope.overview)(row));
    if (activeView === "tasks") {
        renderLifetimeTasks(item, filtered);
        return;
    }
    metricTable(panel("Aggregate measurements"), filtered);
}

function environmentSummary(parent, report) {
    const memory = arm => report.sections.find(section =>
        section.key === "memory" && section.title.startsWith("sensor-" + arm + " "));
    const fresh = memory("fresh"), ring = memory("ring");
    if (!fresh || !ring) return;
    const area = panel("Sensor history · native observations", parent);
    area.append(element("p", "analysis-note",
        "Acquisition feeds a moving average, alarm and telemetry. The ring reuses storage to reduce allocation traffic. These are separate medians. Timing gains and leak freedom are unknown. See comparison eligibility for review status."));
    const median = (section, key) => section.rows.find(row => row[0] === key)?.[section.columns.indexOf("Median")];
    dataTable(area, ["Measure","Fresh","Ring"], Object.entries({
        "alloc.requested":"Requested bytes", "alloc.new":"New allocations",
        "alloc.peak":"Peak live usable bytes", "heap.occupied.close":"Closing occupancy (bytes)"
    }).map(([key,label]) => [label,median(fresh,key),median(ring,key)]), [1,2]);
}

function registeredView() {
    inspectionHeader("Registered evidence","Read-only reports and campaigns");
    asyncPanel(panel("Evidence roots"), async () => {
        const entries = await api("/evidence");
        return output => {
            if (!entries.labels.length) {
                output.append(element("p","empty-message","Launch with --evidence LABEL=PATH to register a read-only directory."));
            }
            const details = element("div");
            for (const label of entries.labels) {
                output.append(button(label, () => {
                    details.replaceChildren(element("strong","",label));
                    asyncPanel(details, async () => {
                        const data = await api("/evidence/" + encodeURIComponent(label));
                        return body => {
                            if (data.report) {
                                environmentSummary(body, data.report);
                                properties(panel(data.report.title,body),
                                    {Integrity:data.integrity,Summary:data.report.summary,Limits:data.report.limits});
                                for (const section of data.report.sections) {
                                    dataTable(panel(section.title,body),section.columns,section.rows);
                                }
                            } else if (data.campaign) {
                                properties(panel(label,body),{Completed:data.campaign.completed,Planned:data.campaign.planned,
                                    Origin:data.campaign.origin,Clock:data.campaign.clock});
                                for (const [name,condition] of Object.entries(data.campaign.conditions)) {
                                    dataTable(panel(name,body),["Token","Terminal","Timing","Exclusions"],
                                        condition.attempts.map(a=>[a.session,a.terminal,a.dimensions.timing,a.exclusions]));
                                }
                            } else {
                                for (const [name,journal] of Object.entries(data.journals)) {
                                    properties(panel(name,body),journal.dimensions);
                                    dataTable(panel("Attempt history",body),["Token","Terminal","Timing"],
                                        journal.attempts.map(a=>[a.session,a.terminal,a.dimensions.timing]));
                                    findings(body,journal.findings);
                                }
                            }
                        };
                    });
                }));
            }
            output.append(details);
        };
    });
}

function renderStudioView() {
    const origin = document.querySelector("#data-origin");
    const scopes = {experiments:"Native campaigns",statistics:"Native campaign statistics",historical:"Historical native evidence",
        workloads:"Registered workloads",resources:"Static matched evidence",review:"Measurement-bound review",
        reports:"Local engineering reports",registered:"Read-only registered evidence"};
    origin.textContent = scopes[activeView] || studioSelection?.origin ||
        (currentSession ? "Legacy UART · unassured timing" : "Offline analysis");
    const job = studioExperiments.find(item => item.id === selectedExperiment);
    if (job) origin.textContent = job.plan + " · " + job.id.slice(0,10) +
        (studioSelection?.session ? " / " + studioSelection.session.slice(0,10) : "");
    else if (studioSelection) origin.textContent = studioSelection.filename + " · " + studioSelection.id.slice(0,10);
    else if (selectedSessionId) origin.textContent = "Historical UART · " + selectedSessionId.slice(0,10);
    origin.title = studioSelection?.session || selectedExperiment || studioSelection?.id || selectedSessionId || origin.textContent;
    if (["hotspots","timeline","overhead"].includes(activeView) ||
        (studioSelection?.kind === "observation" && ["overview","reports"].includes(activeView))) {
        observationView();
        return true;
    }
    const views = {experiments:experimentsView,validation:validationView,resources:resourcesView,
        reports:reportsView,workloads:workloadsView,statistics:statisticalView,review:reviewView,historical:historicalView,
        registered:registeredView};
    if (views[activeView]) {
        views[activeView]();
        return true;
    }
    if (activeView === "compare" && selectedExperiment) {
        statisticalView();
        return true;
    }
    if (activeView === "compare" && studioSelection && !studioImports.find(i => i.id === studioSelection.id)?.occurrences?.some(row => row.report_index === studioSelection.reportIndex)) {
        workspaceTitle.textContent = "Comparison unavailable";
        workspaceInfo.textContent = studioSelection.filename;
        workspace.replaceChildren(element("p","empty-message","This selection cannot be compared as UART. Choose a complete, valid UART capture or select a native experiment for matched statistics."));
        return true;
    }
    if (studioSelection?.kind === "uart" && currentSession && activeView !== "compare") {
        queueMicrotask(renderOccurrenceSelector);
        return false;
    }
    if (studioSelection && activeView !== "compare") {
        modernAnalysis();
        return true;
    }
    return false;
}

function renderOccurrenceSelector() {
    if (!studioSelection?.reports || !currentSession || activeView === "compare") return;
    const selector = element("select");
    selector.setAttribute("aria-label", "UART report occurrence");
    for (const row of studioSelection.reports) {
        const index = row.index ?? row.source?.report_index;
        const option = new Option(`Report ${index} · ${row.status}`, index);
        option.disabled = !row.system;
        selector.add(option);
    }
    selector.value = studioSelection.reportIndex;
    selector.onchange = () => {
        setLegacyReport(studioSelection.reports.find(row => row.source?.report_index === Number(selector.value)));
        renderActiveView();
    };
    workspace.prepend(selector);
}


const taskSelections = new Map();

function renderLifetimeTasks(item, records) {
    const lifetimes = item.metadata?.tasks || [];
    if (!lifetimes.length) {
        workspace.append(element("p", "empty-message", "No task lifetimes are available for this attempt."));
        return;
    }
    const layout = element("div", "studio-task-layout");
    workspace.append(layout);
    const left = panel("Task lifetimes", layout);
    const right = panel("Task measurements", layout);
    layout.insertBefore(createPaneSplitter("horizontal", layout, left, right), right);
    const query = element("input", "studio-search");
    query.type = "search";
    query.placeholder = "Find a lifetime";
    query.setAttribute("aria-label", "Search task lifetimes");
    const filter = element("select");
    filter.setAttribute("aria-label", "Task outcome filter");
    for (const [value,label] of [["all","All outcomes"],["completed","Completed"],["exception","Exception"]]) {
        filter.add(new Option(label,value));
    }
    const order = element("select");
    order.setAttribute("aria-label", "Sort task lifetimes");
    for (const [value,label] of [["id","Lifetime ID"],["name","Task name"],["calls","Dispatches descending"]]) {
        order.add(new Option(label,value));
    }
    const list = element("div");
    left.append(query,filter,order,list);
    const observation = (task, key) => records.find(r => r.row.subject === task.id && r.row.id === key);
    const value = (task,key) => {
        const metric = observation(task,key);
        return metric?.validity === "valid" ? metric.row.value : undefined;
    };
    const label = task => item.task_labels?.[task.key] || task.key;
    function details(task) {
        right.replaceChildren(element("h3","section-title",task ? `Lifetime ${task.id} · ${label(task)}` : "Task measurements"));
        if (!task) {
            right.append(element("p","empty-message","No task lifetimes match the filter."));
            return;
        }
        const timing = observation(task,"task.cycles");
        const cycles = value(task,"task.cycles");
        if (cycles !== undefined && item.dimensions?.timing === "valid") {
            const values = lifetimes.map(t => value(t,"task.cycles")).filter(v => v !== undefined);
            const maximum = values.reduce((a,b) => BigInt(b) > BigInt(a) ? b : a,0);
            const chart = panel("VM execution relative to largest valid lifetime",right);
            if (BigInt(maximum) > 0) aggregateBars(chart,[{label:"Interrupt-inclusive VM cycles",
                value:cycles,denominator:maximum,unit:"cycles"}]);
            else chart.append(element("p","analysis-note","All valid lifetimes measured zero cycles."));
        } else {
            right.append(element("p","analysis-note",
                `Target VM timing unavailable · ${timing?.code || "NO_OBSERVATION"}. Requires paired reads on an admitted continuous clock.`));
        }
        const groups = [
            ["Execution and outcomes", /^task\.(calls|cycles|completed|exceptions)$/],
            ["State residence", /^task\.(ready|running|waiting|suspended|dormant)$/],
            ["Scheduling requests", /^task\.(yields|preempt|slice)$/],
            ["Latency and coverage", /^task\.(ready_[nm]|wake_|response_|censored|late_ticks)/]
        ];
        for (const [title,pattern] of groups) {
            const rows = records.filter(entry => entry.row.subject === task.id && pattern.test(entry.row.id));
            if (rows.length) metricTable(panel(title,right),rows,false);
        }
        findings(right,(item.findings || []).filter(f => Array.isArray(f.metric) && f.metric[1] === task.id));
    }
    function draw() {
        const matching = lifetimes.filter(task =>
            `${task.id} ${label(task)}`.toLowerCase().includes(query.value.toLowerCase()) &&
            (filter.value === "all" || (value(task,filter.value === "completed" ? "task.completed" : "task.exceptions") ?? 0) > 0));
        if (order.value === "name") matching.sort((a,b) => label(a).localeCompare(label(b)) || a.id-b.id);
        else if (order.value === "calls") matching.sort((a,b) =>
            Number(value(b,"task.calls") ?? -1) - Number(value(a,"task.calls") ?? -1) || a.id-b.id);
        else matching.sort((a,b) => a.id-b.id);
        const active = matching.find(task => task.id === taskSelections.get(item.session)) || matching[0];
        list.replaceChildren();
        const controls = matching.map(task => {
            const control = button(`#${task.id} ${label(task)}`, () => select(task));
            control.setAttribute("aria-pressed", String(task === active));
            return control;
        });
        function select(task) {
            taskSelections.set(item.session,task.id);
            const i = matching.indexOf(task);
            controls.forEach((control,j) => control.setAttribute("aria-pressed",String(i === j)));
            details(task);
            controls[i].focus();
        }
        controls.forEach((control,i) => {
            control.onkeydown = event => {
                if (!["ArrowDown","ArrowUp","Home","End"].includes(event.key)) return;
                event.preventDefault();
                const target = event.key === "Home" ? 0 : event.key === "End" ? matching.length-1 :
                    Math.max(0,Math.min(matching.length-1,i+(event.key === "ArrowDown" ? 1 : -1)));
                select(matching[target]);
            };
        });
        list.append(...controls);
        details(active);
    }
    query.oninput = filter.onchange = order.onchange = draw;
    draw();
}
