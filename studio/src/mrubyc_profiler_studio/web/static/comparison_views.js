/* D4 — Benchmark comparison workspace */

function comparisonSessionLabel(session) {
    const name =
        session.workload_name ||
        session.capture_filename ||
        "Unnamed workload";

    return `${name} · Report ${session.report_index ?? "?"} · ${String(session.session_id).slice(0, 8)}`;
}

function comparisonSelect(sessions, label, selectedId) {
    const wrapper = element("label", "comparison-selector");
    wrapper.appendChild(element("span", "", label));

    const select = document.createElement("select");
    select.className = "comparison-select";

    for (const session of sessions) {
        const option = document.createElement("option");
        option.value = session.session_id;
        option.textContent = comparisonSessionLabel(session);
        select.appendChild(option);
    }

    select.value = selectedId || "";

    wrapper.appendChild(select);
    return { wrapper, select };
}

function comparisonValue(value, unit) {
    if (value === null || value === undefined) return "—";

    const formatted = typeof value === "number"
        ? Number(value).toLocaleString("en-US", {
            maximumFractionDigits: 3
        })
        : String(value);

    return unit === "percentage points"
        ? `${formatted} pp`
        : unit
            ? `${formatted} ${unit}`
            : formatted;
}

function comparisonMetricTable(title, rows) {
    const panel = d3Panel(title);
    const wrapper = element("div", "analysis-table-wrapper");

    const headers = [
        "METRIC",
        "BASELINE",
        "CANDIDATE",
        "DELTA",
        "RELATIVE CHANGE"
    ];

    const tableRows = rows.map(row => {
        const metric = row.metric || row;

        const relative = metric.delta_percent === null
            ? "—"
            : `${metric.delta_percent > 0 ? "+" : ""}${metric.delta_percent.toFixed(2)}%`;

        const delta = metric.delta === null
            ? "—"
            : `${metric.delta > 0 ? "+" : ""}${comparisonValue(metric.delta, metric.unit)}`;

        return [
            row.name || row.label,
            comparisonValue(metric.baseline, metric.unit),
            comparisonValue(metric.candidate, metric.unit),
            delta,
            relative
        ];
    });

    wrapper.appendChild(d3DataTable(headers, tableRows));
    panel.appendChild(wrapper);
    workspace.appendChild(panel);
}

function comparisonEntityTables(title, entities, fields) {
    const panel = d3Panel(title);
    const wrapper = element("div", "analysis-table-wrapper");

    const headers = [
        "NAME",
        "PRESENCE",
        "BASELINE",
        "CANDIDATE",
        "DELTA",
        "RELATIVE CHANGE"
    ];

    const rows = [];

    for (const entity of entities) {
        for (const field of fields) {
            const metric = entity[field.key];

            if (!metric) continue;

            const relative = metric.delta_percent === null
                ? "—"
                : `${metric.delta_percent > 0 ? "+" : ""}${metric.delta_percent.toFixed(2)}%`;

            const delta = metric.delta === null
                ? "—"
                : `${metric.delta > 0 ? "+" : ""}${comparisonValue(metric.delta, metric.unit)}`;

            rows.push([
                `${entity.name} / ${field.label}`,
                entity.presence.replace("_", " "),
                comparisonValue(metric.baseline, metric.unit),
                comparisonValue(metric.candidate, metric.unit),
                delta,
                relative
            ]);
        }
    }

    wrapper.appendChild(d3DataTable(headers, rows));
    panel.appendChild(wrapper);
    workspace.appendChild(panel);
}

function renderComparisonView() {
    const choices = studioImports.flatMap(item => item.occurrences || []);
    return renderUartComparison([...sessions, ...choices]);
}

function renderUartComparison(sessions) {
    const selected = studioSelection?.kind === "uart" ?
        `uart-${studioSelection.id}-${studioSelection.reportIndex}` : selectedSessionId;
    workspace.replaceChildren();
    workspaceTitle.textContent = "Benchmark Comparison";
    workspaceInfo.textContent = "Baseline / candidate analysis";

    const controls = element("section", "comparison-controls");
    controls.appendChild(
        element("div", "comparison-controls-heading", "UART · Descriptive only. Complete imports and historical records. Timing unassured. Change = 100 × (candidate − baseline) / baseline, rounded to 2 decimals. Zero baseline gives no percentage.")
    );

    if (sessions.length < 2) {
        controls.appendChild(
            element(
                "div",
                "comparison-empty",
                "A second independent profiling session is required. " +
                "Your current library contains one unique UART report. " +
                "Import a different workload capture to enable comparison."
            )
        );

        const current = sessions[0];

        if (current) {
            controls.appendChild(
                element(
                    "div",
                    "comparison-current",
                    `Available baseline: ${comparisonSessionLabel(current)}`
                )
            );
        }

        workspace.appendChild(controls);
        statusMessage.textContent = "Waiting for an independent candidate session";
        return;
    }

    const selectorRow = element("div", "comparison-selector-row");

    const baseline = comparisonSelect(sessions,
        "BASELINE",
        sessions.find(s => s.session_id === selected)?.session_id
            || sessions[0].session_id
    );

    // Prefer another file over a repeated occurrence in the same log.
    const selectedFile = baseline.select.value.split("-")[1];
    const candidate = comparisonSelect(sessions,
        "CANDIDATE",
        sessions.find(
            s => !baseline.select.value.startsWith("uart-")
                ? s.session_id !== baseline.select.value
                : !s.session_id.startsWith("uart-" + selectedFile + "-")
        )?.session_id || sessions.find(
            s => s.session_id !== baseline.select.value
        )?.session_id
    );

    selectorRow.append(baseline.wrapper, candidate.wrapper);


    const metadataFields = element("div", "comparison-metadata-grid");

    function addMetadataField(label, control) {
        const wrapper = element("label", "comparison-metadata-field");
        wrapper.appendChild(element("span", "", label));
        wrapper.appendChild(control);
        metadataFields.appendChild(wrapper);
    }

    const titleInput = document.createElement("input");
    titleInput.type = "text";
    titleInput.placeholder = "e.g. Arithmetic 5,000 vs 10,000 iterations";

    const changedInput = document.createElement("textarea");
    changedInput.rows = 2;
    changedInput.placeholder =
        "One changed variable per line. e.g. Arithmetic loop: 5000 -> 10000";

    const controlledInput = document.createElement("textarea");
    controlledInput.rows = 2;
    controlledInput.placeholder =
        "One controlled variable per line. e.g. CPU clock: 84 MHz";

    const notesInput = document.createElement("textarea");
    notesInput.rows = 2;
    notesInput.placeholder = "Experimental observations and notes...";

    addMetadataField("EXPERIMENT TITLE", titleInput);
    addMetadataField("CHANGED VARIABLES", changedInput);
    addMetadataField("CONTROLLED VARIABLES", controlledInput);
    addMetadataField("NOTES", notesInput);

    const run = element("button", "comparison-run", "Compare sessions");
    run.type = "button";

    controls.append(selectorRow, metadataFields, run);
    workspace.appendChild(controls);

    const output = element("div", "comparison-output");
    workspace.appendChild(output);

    for (const select of [baseline.select, candidate.select]) {
        select.onchange = () => output.replaceChildren();
    }
    run.addEventListener("click", async () => {
        if (!baseline.select.value ||
            !candidate.select.value ||
            baseline.select.value === candidate.select.value) {
            output.replaceChildren(
                element(
                    "div",
                    "comparison-warning",
                    "Choose two different sessions."
                )
            );
            return;
        }

        baseline.select.disabled = candidate.select.disabled = true;
        run.disabled = true;
        run.textContent = "Comparing...";

        output.replaceChildren(
            element("div", "loading-message", "Calculating comparison...")
        );

        try {
            const response = await fetch("/api/compare", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    baseline_session_id: baseline.select.value,
                    candidate_session_id: candidate.select.value
                })
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || `HTTP ${response.status}`);
            }

            const result = await response.json();
            renderComparisonResult(result, output, {
                baseline_session_id: baseline.select.value,
                candidate_session_id: candidate.select.value,
                title: titleInput.value.trim() || null,
                changed_variables: changedInput.value
                    .split(/\r?\n/)
                    .map(value => value.trim())
                    .filter(Boolean),
                controlled_variables: controlledInput.value
                    .split(/\r?\n/)
                    .map(value => value.trim())
                    .filter(Boolean),
                notes: notesInput.value.trim() || null
            });

            statusMessage.textContent = "Comparison completed";

        } catch (error) {
            output.replaceChildren(
                element("div", "comparison-warning", error.message)
            );

            statusMessage.textContent = "Comparison failed";
        } finally {
            baseline.select.disabled = candidate.select.disabled = false;
            run.disabled = false;
            run.textContent = "Compare sessions";
        }
    });
}

function renderComparisonResult(result, output, metadata = {}) {
    output.replaceChildren();

    const warningList = result.compatibility?.warnings || [];

    const statusPanel = d3Panel("COMPATIBILITY AND DIAGNOSTICS");

    statusPanel.appendChild(
        element(
            "div",
            warningList.length
                ? "comparison-warning"
                : "validation-passed",
            warningList.length
                ? `${warningList.length} compatibility warning(s)`
                : "No compatibility warnings"
        )
    );

    if (warningList.length) {
        const list = element("ul", "comparison-warning-list");

        for (const warning of warningList) {
            list.appendChild(
                element("li", "", warning.message)
            );
        }

        statusPanel.appendChild(list);
    }

    output.appendChild(statusPanel);

    const execution = result.execution || [];

    comparisonMetricTable(
        "EXECUTION COMPARISON",
        execution
    );

    comparisonEntityTables(
        "OPCODE COMPARISON",
        result.opcodes || [],
        [
            { key: "executions", label: "Executions" },
            { key: "total_cycles", label: "Total cycles" },
            { key: "average_cycles", label: "Average cycles" },
            { key: "cycle_share", label: "Cycle share" },
            { key: "fetch_share", label: "Fetch share" }
        ]
    );

    comparisonEntityTables(
        "TASK COMPARISON",
        result.tasks || [],
        [
            { key: "dispatches", label: "Dispatches" },
            { key: "total_vm_cycles", label: "VM cycles" },
            { key: "average_cycles", label: "Average cycles" },
            { key: "execution_share", label: "Execution share" },
            { key: "voluntary_yields", label: "Voluntary yields" },
            { key: "timeslice_expirations", label: "Timeslice expirations" },
            { key: "preemption_requests", label: "Preemption requests" }
        ]
    );

    comparisonMetricTable(
        "MEMORY COMPARISON",
        result.memory || []
    );

    comparisonMetricTable(
        "SCHEDULER COMPARISON",
        result.scheduler || []
    );

    d3AddNote(
        output,
        "Delta = candidate minus baseline. Relative change is calculated " +
        "against the baseline when it is non-zero. Percentage-share deltas " +
        "are expressed in percentage points. Different workloads are not " +
        "directly interpreted as regressions or improvements."
    );

    const exportPanel = d3Panel("SAVE AND EXPORT COMPARISON");
    const exportBody = element("div", "comparison-export-body");

    const saveButton = element(
        "button",
        "comparison-run",
        "Save comparison"
    );
    saveButton.type = "button";

    const exportLinks = element("div", "comparison-export-links");

    const exportStatus = element(
        "span",
        "comparison-export-status",
        "Save this comparison to enable JSON and CSV downloads."
    );

    saveButton.addEventListener("click", async () => {
        saveButton.disabled = true;
        saveButton.textContent = "Saving...";

        try {
            const response = await fetch("/api/comparisons", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(metadata)
            });

            const saved = await response.json();

            if (!response.ok) {
                throw new Error(saved.detail || `HTTP ${response.status}`);
            }

            exportLinks.replaceChildren();

            for (const [format, label] of [
                ["json", "Download JSON"],
                ["csv", "Download CSV"]
            ]) {
                const link = document.createElement("a");

                link.href =
                    `/api/comparisons/${encodeURIComponent(saved.comparison_id)}/export.${format}`;

                link.textContent = label;
                link.className = "comparison-export-link";
                link.download = "";

                exportLinks.appendChild(link);
            }

            exportStatus.textContent =
                `Saved: ${saved.title} · ${saved.comparison_id}`;

            saveButton.textContent = "Saved";
            statusMessage.textContent = "Comparison saved successfully";

        } catch (error) {
            exportStatus.textContent = `Save failed: ${error.message}`;
            saveButton.disabled = false;
            saveButton.textContent = "Retry save";
        }
    });

    exportBody.append(
        saveButton,
        exportStatus,
        exportLinks
    );

    exportPanel.appendChild(exportBody);
    output.appendChild(exportPanel);
}
