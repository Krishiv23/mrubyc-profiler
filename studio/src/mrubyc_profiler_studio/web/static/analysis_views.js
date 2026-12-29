/*
 * D3 analysis views:
 *   - Task execution and lifecycle
 *   - Memory and allocation
 *   - Scheduler activity
 *
 * Data comes exclusively from normalized UART profiling sessions.
 */

let activeTaskIndex = null;
let legacyTaskSearch = "";
let legacyTaskOrder = "cycles";


/* ---------------------------------------------------------
   Shared helpers
--------------------------------------------------------- */

function d3Value(value) {
    return value === null || value === undefined
        ? "—"
        : formatNumber(value);
}

function d3Percent(value) {
    return value === null || value === undefined
        ? "—"
        : `${value}%`;
}

function d3Pair(before, after, suffix = "") {
    if (before === null || before === undefined ||
        after === null || after === undefined) {
        return "—";
    }

    return `${formatNumber(before)} → ${formatNumber(after)}${suffix}`;
}

function d3Panel(title, className = "analysis-panel") {
    const panel = element("section", className);

    panel.appendChild(
        element("div", "analysis-panel-heading", title)
    );

    return panel;
}

function d3KeyValueTable(rows) {
    const table = element("table", "data-table");
    const tbody = document.createElement("tbody");

    for (const [label, value] of rows) {
        const row = document.createElement("tr");

        row.append(
            element("td", "", label),
            element("td", "numeric", value)
        );

        tbody.appendChild(row);
    }

    table.appendChild(tbody);
    return table;
}

function d3AppendKeyValueSection(container, title, rows) {
    const section = element("section", "analysis-subsection");

    section.appendChild(
        element("h3", "section-title", title)
    );

    section.appendChild(d3KeyValueTable(rows));
    container.appendChild(section);
}

function d3DataTable(headers, rows, options = {}) {
    const table = element("table", "data-table analysis-data-table");
    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");

    for (const header of headers) {
        headerRow.appendChild(
            element("th", "", header)
        );
    }

    thead.appendChild(headerRow);
    table.appendChild(thead);

    const tbody = document.createElement("tbody");

    for (const rowData of rows) {
        const row = document.createElement("tr");

        if (options.rowClass) {
            const className = options.rowClass(rowData);
            if (className) row.classList.add(className);
        }

        for (let i = 0; i < rowData.length; i++) {
            const value = rowData[i];

            const cell = element(
                "td",
                i === 0 ? "" : "numeric",
                String(value ?? "—")
            );

            row.appendChild(cell);
        }

        if (options.onRowClick) {
            row.addEventListener("click", () => {
                options.onRowClick(rowData);
            });
        }

        tbody.appendChild(row);
    }

    table.appendChild(tbody);
    return table;
}

function d3Sum(tasks, getter) {
    const values = tasks.map(getter);

    if (values.some(value =>
        value === null || value === undefined
    )) {
        return "—";
    }

    return formatNumber(
        values.reduce((sum, value) => sum + BigInt(value), 0n).toString()
    );
}

function d3AddNote(container, message, className = "analysis-note") {
    container.appendChild(
        element("div", className, message)
    );
}


/* ---------------------------------------------------------
   D3.1 — Task analysis
--------------------------------------------------------- */

function renderTasksView(session) {
    const tasks = session.tasks || [];

    workspace.replaceChildren();
    workspaceTitle.textContent = "Task Analysis";
    workspaceInfo.textContent = `${tasks.length} registered task records`;

    if (!tasks.length) {
        workspace.appendChild(
            element("div", "empty-message", "No task measurements available.")
        );
        return;
    }

    const layout = element("div", "analysis-layout task-layout");
    const left = d3Panel("TASK EXECUTION PROFILE");
    const tableWrapper = element("div", "analysis-table-wrapper");
    const picker = element("div", "studio-form");
    const search = element("input", "legacy-task-query");
    search.type = "search";
    search.placeholder = "Find a task";
    search.setAttribute("aria-label", "Search legacy tasks");
    search.value = legacyTaskSearch;
    search.oninput = () => {
        const caret = search.selectionStart;
        legacyTaskSearch = search.value;
        renderActiveView();
        const next = workspace.querySelector(".legacy-task-query");
        next.focus();
        if (caret !== null && next.setSelectionRange) next.setSelectionRange(caret,caret);
    };
    const order = element("select");
    order.setAttribute("aria-label", "Sort legacy tasks");
    for (const [value,label] of [["cycles","VM cycles descending"],["calls","Dispatches descending"],
        ["name","Task name"],["index","Task index"]]) order.add(new Option(label,value));
    order.value = legacyTaskOrder;
    order.onchange = () => {
        legacyTaskOrder = order.value;
        renderActiveView();
        workspace.querySelector('[aria-label="Sort legacy tasks"]').focus();
    };
    picker.append(search,order);
    left.append(picker,tableWrapper);
    const ranked = tasks.filter(task =>
        `${task.index} ${task.name}`.toLowerCase().includes(legacyTaskSearch.toLowerCase()));
    ranked.sort((a,b) => {
        if (legacyTaskOrder === "index") return a.index-b.index;
        if (legacyTaskOrder === "name") return a.name.localeCompare(b.name);
        const field = legacyTaskOrder === "calls" ? "dispatches" : "total_vm_cycles";
        const first = a.execution?.[field], second = b.execution?.[field];
        if (first == null || second == null) return Number(first == null)-Number(second == null);
        return BigInt(first) === BigInt(second) ? a.index-b.index : BigInt(second) > BigInt(first) ? 1 : -1;
    });
    const selectedTask = ranked.find(task => task.index === activeTaskIndex) || ranked[0];
    if (!selectedTask) {
        layout.append(left);
        workspace.append(layout);
        tableWrapper.append(element("p","empty-message","No matching legacy tasks."),button("Clear filter", () => {legacyTaskSearch = ""; renderActiveView();}));
        return;
    }
    const select = index => {
        activeTaskIndex = index;
        renderActiveView();
        workspace.querySelector(".analysis-table-wrapper tr.selected")?.focus();
    };
    const taskRows = ranked.map(task => [
        `${task.index}: ${task.name}`, d3Value(task.execution?.dispatches),
        d3Value(task.execution?.total_vm_cycles), d3Value(task.execution?.average_cycles),
        d3Percent(task.execution?.execution_share_percent)
    ]);
    const taskTable = d3DataTable(["TASK", "DISPATCHES", "VM CYCLES", "AVG CYCLES", "SHARE"], taskRows,
        {rowClass: row => Number(row[0].split(":")[0]) === selectedTask.index ? "selected" : "",
         onRowClick: row => select(Number(row[0].split(":")[0]))});
    [...taskTable.querySelectorAll("tbody tr")].forEach((row,i) => {
        row.tabIndex = 0;
        row.onkeydown = event => {
            const offsets = {ArrowUp:-1,ArrowDown:1,Enter:0," ":0};
            if (!(event.key in offsets)) return;
            event.preventDefault();
            select(ranked[Math.min(ranked.length-1,Math.max(0,i+offsets[event.key]))].index);
        };
    });
    tableWrapper.append(taskTable);

    const selected = d3Panel("SELECTED TASK DETAILS");
    const detailBody = element("div", "analysis-detail-scroll");

    detailBody.appendChild(
        element(
            "div",
            "analysis-selected-name",
            `TASK ${selectedTask.index}: ${selectedTask.name}`
        )
    );

    const execution = selectedTask.execution || {};
    const outcomes = selectedTask.outcomes || {};
    const lifecycle = selectedTask.lifecycle || {};
    d3AddNote(detailBody, "Historical interrupt-inclusive VM timing. Capture clock assurance is unavailable.");
    const validShares = !session.diagnostics?.errors?.length && tasks.every(task => {
        const share = task.execution?.execution_share_percent;
        return Number.isFinite(share) && share >= 0 && share <= 100;
    });
    if (validShares) {
        aggregateBars(detailBody,[{label:"Reported VM share",value:execution.execution_share_percent,
            denominator:100,unit:"%"}]);
    }

    d3AppendKeyValueSection(detailBody, "EXECUTION STATISTICS", [
        ["Dispatches", d3Value(execution.dispatches)],
        ["Total VM cycles", d3Value(execution.total_vm_cycles)],
        ["Average cycles / dispatch", d3Value(execution.average_cycles)],
        ["Minimum dispatch cycles", d3Value(execution.minimum_cycles)],
        ["Maximum dispatch cycles", d3Value(execution.maximum_cycles)],
        ["Tracked VM share", d3Percent(execution.execution_share_percent)],
        ["Benchmark share", d3Percent(execution.benchmark_share_percent)]
    ]);

    d3AppendKeyValueSection(detailBody, "EXECUTION OUTCOMES", [
        ["Normal VM stops", d3Value(outcomes.normal_vm_stops)],
        ["Unhandled exceptions", d3Value(outcomes.unhandled_exceptions)],
        ["Ready / preemption returns", d3Value(outcomes.ready_preemption_returns)],
        ["Voluntary yields", d3Value(outcomes.voluntary_yields)],
        ["Timeslice expirations", d3Value(outcomes.timeslice_expirations)],
        ["Scheduler preemption requests",
            d3Value(outcomes.scheduler_preemption_requests)],
        ["External terminations", d3Value(outcomes.external_terminations)]
    ]);

    d3AppendKeyValueSection(detailBody, "BLOCKING / LIFECYCLE", [
        ["Sleep waits", d3Value(lifecycle.sleep_waits)],
        ["Mutex waits", d3Value(lifecycle.mutex_waits)],
        ["Join waits", d3Value(lifecycle.join_waits)],
        ["Unknown waits", d3Value(lifecycle.unknown_waits)],
        ["Suspensions", d3Value(lifecycle.suspensions)],
        ["Other state returns", d3Value(lifecycle.other_state_returns)]
    ]);

    selected.appendChild(detailBody);

    const splitter = createPaneSplitter(
        "horizontal", layout, left, selected
    );

    layout.append(left, splitter, selected);
    workspace.appendChild(layout);

    statusMessage.textContent =
        `Selected task ${selectedTask.index}: ${selectedTask.name}`;
}


/* ---------------------------------------------------------
   D3.2 — Memory analysis
--------------------------------------------------------- */

function renderMemoryView(session) {
    const memory = session.memory || {};
    const allocation = session.allocation || {};

    workspace.replaceChildren();
    workspaceTitle.textContent = "Memory Analysis";
    workspaceInfo.textContent = "Heap and allocator measurements";

    const layout = element("div", "memory-layout");

    const memoryPanel = d3Panel("MEMORY PROFILE");
    const memoryBody = element("div", "analysis-panel-body");

    d3AppendKeyValueSection(memoryBody, "HEAP MEASUREMENTS", [
        ["Total memory",
            d3Pair(memory.total_bytes_before, memory.total_bytes_after, " bytes")],
        ["Used memory",
            d3Pair(memory.used_bytes_before, memory.used_bytes_after, " bytes")],
        ["Free memory",
            d3Pair(memory.free_bytes_before, memory.free_bytes_after, " bytes")],
        ["Used memory delta", d3Value(memory.used_delta_bytes) + " bytes"],
        ["Free memory delta", d3Value(memory.free_delta_bytes) + " bytes"],
        ["Used/free block transitions",
            d3Pair(memory.fragmentation_before, memory.fragmentation_after)]
    ]);

    const totalBefore = memory.total_bytes_before;
    const totalAfter = memory.total_bytes_after;

    const meterSection = element("section", "analysis-subsection");
    meterSection.appendChild(
        element("h3", "section-title", "USED MEMORY · DERIVED AS 100 × USED / TOTAL (ROUNDED TO 2 DECIMALS)")
    );

    function addMemoryMeter(label, used, total) {
        const row = element("div", "memory-meter-row");

        row.appendChild(
            element("div", "memory-meter-label", label)
        );

        const track = element("div", "memory-meter-track");
        const fill = element("div", "memory-meter-fill");

        const percentage =
            total > 0 && used !== null && used !== undefined
                ? used / total * 100
                : 0;

        fill.style.width = `${Math.max(0, Math.min(100, percentage))}%`;
        track.appendChild(fill);

        row.appendChild(track);

        row.appendChild(
            element(
                "div",
                "memory-meter-value",
                total > 0 && used !== null && used !== undefined
                    ? `${formatNumber(used)} / ${formatNumber(total)} bytes (${percentage.toFixed(2)}%)`
                    : "Not available"
            )
        );

        meterSection.appendChild(row);
    }

    addMemoryMeter(
        "Before",
        memory.used_bytes_before,
        totalBefore
    );

    addMemoryMeter(
        "After",
        memory.used_bytes_after,
        totalAfter
    );

    memoryBody.appendChild(meterSection);

    memoryPanel.appendChild(memoryBody);

    const allocationPanel = d3Panel("ALLOCATION EVENT PROFILE");
    const allocationBody = element("div", "analysis-panel-body");

    d3AppendKeyValueSection(allocationBody, "ALLOCATION COUNTERS", [
        ["Successful allocations",
            d3Value(allocation.successful_allocations)],
        ["Free operations",
            d3Value(allocation.free_operations)],
        ["Reallocation calls",
            d3Value(allocation.reallocation_calls)],
        ["Allocation failures",
            d3Value(allocation.allocation_failures)],
        ["Successful request bytes",
            d3Value(allocation.successful_request_bytes) + " bytes"]
    ]);

    d3AppendKeyValueSection(allocationBody, "LIVE MEMORY ACCOUNTING", [
        ["Live usable bytes",
            d3Pair(
                allocation.live_usable_bytes_before,
                allocation.live_usable_bytes_after,
                " bytes"
            )],
        ["Peak live usable bytes",
            d3Value(allocation.peak_live_usable_bytes) + " bytes"],
        ["Block-walk usable bytes",
            d3Pair(
                allocation.block_walk_usable_bytes_before,
                allocation.block_walk_usable_bytes_after,
                " bytes"
            )]
    ]);

    const checks = session.diagnostics?.checks || [];

    const beforeCheck = checks.find(
        check => check.code === "live_memory_before"
    );

    const afterCheck = checks.find(
        check => check.code === "live_memory_after"
    );

    const crossCheckPanel = element("section", "analysis-subsection");

    crossCheckPanel.appendChild(
        element("h3", "section-title", "INDEPENDENT BLOCK-WALK CHECK")
    );

    const crossCheckRows = [
        [
            "Before benchmark",
            beforeCheck?.status?.toUpperCase() || "NOT CHECKED"
        ],
        [
            "After benchmark",
            afterCheck?.status?.toUpperCase() || "NOT CHECKED"
        ]
    ];

    crossCheckPanel.appendChild(
        d3KeyValueTable(crossCheckRows)
    );

    allocationBody.appendChild(crossCheckPanel);
    allocationPanel.appendChild(allocationBody);

    layout.append(memoryPanel, allocationPanel);
    workspace.appendChild(layout);

    d3AddNote(
        workspace,
        "Used and free memory are presented as separately reported measurements. " +
        "This view does not assume they partition the reported total. " +
        "Allocation-site attribution is not available in the current firmware report."
    );

    statusMessage.textContent = "Memory and allocation measurements loaded";
}


/* ---------------------------------------------------------
   D3.3 — Scheduler analysis
--------------------------------------------------------- */

function renderSchedulerView(session) {
    const tasks = session.tasks || [];
    const system = session.system || {};

    workspace.replaceChildren();
    workspaceTitle.textContent = "Scheduler Analysis";
    workspaceInfo.textContent = "Dispatch and scheduler event counters";

    const layout = element("div", "scheduler-layout");
    const systemPanel = d3Panel("SYSTEM TASK SUMMARY");

    systemPanel.appendChild(
        d3KeyValueTable([
            ["Registered tasks", d3Value(system.registered_tasks)],
            ["Total dispatches", d3Value(system.total_dispatches)],
            ["Task owner changes", d3Value(system.task_owner_changes)],
            ["Total task VM cycles", d3Value(system.total_task_vm_cycles)],
            ["Whole benchmark cycles", d3Value(system.whole_benchmark_cycles)],
            ["Non-task residual cycles",
                d3Value(system.non_task_residual_cycles)]
        ])
    );

    layout.appendChild(systemPanel);

    const schedulerPanel = d3Panel("SCHEDULER ACTIVITY BY TASK");
    const schedulerWrapper = element("div", "analysis-table-wrapper");

    const schedulerFields = [
        ["Dispatches", task => task.execution?.dispatches],
        ["Ready / preemption returns",
            task => task.outcomes?.ready_preemption_returns],
        ["Voluntary yields",
            task => task.outcomes?.voluntary_yields],
        ["Timeslice expirations",
            task => task.outcomes?.timeslice_expirations],
        ["Preemption requests",
            task => task.outcomes?.scheduler_preemption_requests],
        ["Normal VM stops",
            task => task.outcomes?.normal_vm_stops],
        ["Exceptions",
            task => task.outcomes?.unhandled_exceptions],
        ["External terminations",
            task => task.outcomes?.external_terminations]
    ];

    const schedulerHeaders = [
        "TASK",
        ...schedulerFields.map(field => field[0])
    ];

    const schedulerRows = tasks.map(task => [
        `${task.index}: ${task.name}`,
        ...schedulerFields.map(([, getter]) => d3Value(getter(task)))
    ]);

    schedulerRows.push([
        "TOTAL",
        ...schedulerFields.map(([, getter]) => {
            const values = tasks.map(getter);

            if (values.some(v => v === null || v === undefined)) {
                return "—";
            }

            return formatNumber(
                values.reduce((sum, value) => sum + BigInt(value), 0n).toString()
            );
        })
    ]);

    schedulerWrapper.appendChild(
        d3DataTable(schedulerHeaders, schedulerRows)
    );

    schedulerPanel.appendChild(schedulerWrapper);
    layout.appendChild(schedulerPanel);

    const lifecyclePanel = d3Panel("BLOCKING AND TASK LIFECYCLE");
    const lifecycleWrapper = element("div", "analysis-table-wrapper");

    const lifecycleFields = [
        ["Sleep waits", task => task.lifecycle?.sleep_waits],
        ["Mutex waits", task => task.lifecycle?.mutex_waits],
        ["Join waits", task => task.lifecycle?.join_waits],
        ["Unknown waits", task => task.lifecycle?.unknown_waits],
        ["Suspensions", task => task.lifecycle?.suspensions],
        ["Other state returns",
            task => task.lifecycle?.other_state_returns]
    ];

    const lifecycleRows = tasks.map(task => [
        `${task.index}: ${task.name}`,
        ...lifecycleFields.map(([, getter]) => d3Value(getter(task)))
    ]);

    lifecycleRows.push([
        "TOTAL",
        ...lifecycleFields.map(([, getter]) => {
            const values = tasks.map(getter);

            if (values.some(v => v === null || v === undefined)) {
                return "—";
            }

            return formatNumber(
                values.reduce((sum, value) => sum + BigInt(value), 0n).toString()
            );
        })
    ]);

    lifecycleWrapper.appendChild(
        d3DataTable(
            ["TASK", ...lifecycleFields.map(field => field[0])],
            lifecycleRows
        )
    );

    lifecyclePanel.appendChild(lifecycleWrapper);
    layout.appendChild(lifecyclePanel);
    workspace.appendChild(layout);

    d3AddNote(
        workspace,
        "Scheduler preemptions are recorded as requests, not independently " +
        "confirmed context switches. The current report contains event counts " +
        "only; it does not provide event timestamps or wait durations. " +
        "No scheduler timeline is inferred."
    );

    statusMessage.textContent = "Scheduler event measurements loaded";
}
