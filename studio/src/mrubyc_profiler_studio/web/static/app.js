const sessionList = document.getElementById("session-list");
const sessionCount = document.getElementById("session-count");
const workspace = document.getElementById("workspace-content");
const workspaceTitle = document.getElementById("workspace-title");
const workspaceInfo = document.getElementById("workspace-info");
const statusMessage = document.getElementById("status-message");

let sessions = [];
let selectedSessionId = null;
let currentSession = null;

let activeView = "overview";
let selectedOpcodeName = null;
let opcodeSortKey = "total_cycles";
let opcodeSortAscending = false;
let opcodeSearch = "";
let opcodeFamilyFilter = "";


function element(tag, className, value) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (value !== undefined) node.textContent = value;

    return node;
}

function formatNumber(value) {
    if (value === null || value === undefined) return "—";
    if (typeof value === "string" && /^-?\d+$/.test(value)) return BigInt(value).toLocaleString("en-US");
    return Number(value).toLocaleString("en-US");
}

function formatTime(value) {
    if (!value) return "Unknown";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return value;

    return date.toLocaleString();
}

function addSection(title, rows) {
    const section = element("section");
    section.appendChild(element("h3", "section-title", title));

    const table = element("table", "data-table");
    const tbody = element("tbody");

    for (const [label, value] of rows) {
        const tr = element("tr");
        tr.append(
            element("td", "", label),
            element("td", "numeric", value)
        );
        tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    section.appendChild(table);
    workspace.appendChild(section);
}


/* -----------------------------------------
   Session browser
----------------------------------------- */

const sessionViews = new Set(["overview","tasks","memory","scheduler","opcodes","validation","hotspots","timeline","overhead"]);
let initialSelection = true;
let listRevision = 0;
async function loadSessions() {
    const request = ++listRevision;
    const revision = selectionRevision;
    statusMessage.textContent = "Loading sessions...";

    sessionList.replaceChildren(
        element("div", "loading-message", "Reading sessions...")
    );

    try {
        const response = await fetch("/api/sessions", {signal:AbortSignal.timeout(30000)});

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const data = await response.json();
        if (request !== listRevision) return;
        sessions = data.sessions || [];
        await refreshExplorer();

        sessionCount.textContent =
            `${sessions.length + studioImports.length} local records`;

        renderSessionList();
        if (request !== listRevision || revision !== selectionRevision) return;
        statusMessage.textContent = "Library refreshed";
        if (selectedExperiment || studioSelection) {
            const present = selectedExperiment ? studioExperiments.some(job => job.id === selectedExperiment) :
                studioImports.some(row => row.id === studioSelection.id);
            if (!present) {
                clearSubject();
                renderActiveView();
                showError(new Error("Selected evidence is no longer available. Choose another record."));
            }
            return;
        }
        if (activeView === "experiments") {
            if (studioExperiments.some(job => job.id === localStorage.getItem("studio-experiment"))) go("experiments");
            return;
        }
        if (!sessionViews.has(activeView)) return;

        if (!studioSelection && initialSelection) {
            const saved = sessionStorage.getItem("studio-import");
            initialSelection = false;
            if (studioImports.some(item => item.id === saved)) {
                await selectImport(saved);
                return;
            }
        }
        if (selectedSessionId && !sessions.some(row => row.session_id === selectedSessionId)) {
            clearSubject();
            renderActiveView();
            showError(new Error("Selected capture is no longer available."));
            return;
        }
        if (!sessions.length) {
            if (!studioSelection && sessionViews.has(activeView)) renderActiveView();
            return;
        }

        const exists = sessions.some(
            s => s.session_id === selectedSessionId
        );

        if (!exists) {
            selectedSessionId = sessions[0].session_id;
        }

        if (!studioSelection) await selectSession(selectedSessionId);

    } catch (error) {
        if (request !== listRevision) return;
        sessionList.replaceChildren(
            element("div", "empty-message", "Could not load sessions."), button("Retry", loadSessions)
        );

        statusMessage.textContent = "Session loading failed";
        showError(error);
    }
}


function renderSessionList() {
    populateSessions();
    if (!sessionList.childElementCount) {
        sessionList.append(element("p","empty-message","No matching records."), button("Clear filters", () => {
            document.querySelector("#session-filter").value = "";
            document.querySelector("#explorer-kind").value = "sessions";
            renderSessionList();
        }));
    }
}

function populateSessions() {
    sessionList.replaceChildren();
    if (renderExplorerEntries()) return;

    for (const session of sessions.filter(item => explorerMatches(item))) {
        const button = element("button", "session-entry");
        button.type = "button";

        if (session.session_id === selectedSessionId) {
            button.classList.add("selected");
        }

        const name = session.workload_name ||
            session.capture_filename ||
            "Unnamed session";

        button.appendChild(
            element("span", "session-entry-name", name)
        );

        button.appendChild(
            element(
                "span",
                "session-entry-meta",
                formatTime(session.imported_at_utc)
            )
        );

        button.appendChild(
        element(
             "span",
             "session-entry-meta",
             `${session.task_count} tasks · Report ${session.report_index}`
         )
     );

    if (session.duplicate_import_count > 1) {
    button.appendChild(
        element(
            "span",
            "session-entry-meta",
            `${session.duplicate_import_count} identical imports · grouped`
        )
    );
}

        button.addEventListener("click", () => {
            selectSession(session.session_id);
        });

        sessionList.appendChild(button);
    }
}


async function selectSession(sessionId) {
    const revision = clearSubject();
    workspaceTitle.textContent = "Opening session";
    workspaceInfo.textContent = sessionId.slice(0,12);
    document.querySelector("#data-origin").textContent = "Historical UART";
    statusMessage.textContent = "Loading session";
    if (!sessionViews.has(activeView)) activeView = "overview";
    studioSelection = null;
    currentSession = null;
    selectedSessionId = sessionId;
    document.querySelector("#explorer-kind").value = "sessions";
    renderSessionList();

    if (sessionViews.has(activeView)) {
        workspace.replaceChildren(element("div", "loading-message", "Loading session..."));
    }

    try {
        const response = await fetch(
            `/api/sessions/${encodeURIComponent(sessionId)}`, {signal:AbortSignal.timeout(30000)}
        );

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const session = await response.json();
        if (revision !== selectionRevision) return;
        currentSession = session;
        document.querySelector("#data-origin").textContent = "Legacy UART · unassured timing";

        selectedOpcodeName = null;
        activeTaskIndex = null;
        legacyTaskSearch = "";
        if (sessionViews.has(activeView)) renderActiveView();

        statusMessage.textContent = "Session loaded";

    } catch (error) {
        if (revision !== selectionRevision) return;
        workspace.replaceChildren(
            element("div", "empty-message", error.message)
        );

        statusMessage.textContent = "Session loading failed";
        showError(error);
    }
}


/* -----------------------------------------
   Module navigation
----------------------------------------- */

function updateModuleTabs() {
    document.querySelectorAll(".module-tab").forEach(tab => {
        tab.classList.toggle(
            "active",
            tab.dataset.view === activeView
        );
    });
}


function renderActiveView() {
    updateModuleTabs();
    if (renderStudioView()) return;
    if (!currentSession && activeView !== "compare") {
        workspace.replaceChildren(element("div", "empty-message", "Select or import a profiling session."));
        return;
    }

    switch (activeView) {
        case "opcodes":
            renderOpcodeExplorer(currentSession);
            break;

        case "tasks":
            renderTasksView(currentSession);
            break;

        case "memory":
            renderMemoryView(currentSession);
            break;

        case "scheduler":
            renderSchedulerView(currentSession);
            break;

        case "compare":
            renderComparisonView();
            break;

        default:
            renderOverview(currentSession);
    }
}


document.querySelectorAll(".module-tab[data-view]").forEach(tab => {
    tab.addEventListener("click", () => {
        go(tab.dataset.view);
    });
});


/* -----------------------------------------
   Overview
----------------------------------------- */

function renderOverview(session) {
    const metadata = session.metadata || {};
    const source = session.source || {};
    const execution = session.execution || {};
    const system = session.system || {};
    const memory = session.memory || {};
    const allocation = session.allocation || {};
    const diagnostics = session.diagnostics || {};

    workspace.replaceChildren();

    workspaceTitle.textContent = "Session Overview";

    workspaceInfo.textContent =
        `ID: ${String(metadata.session_id || "").slice(0, 8)}`;

    addSection("SESSION INFORMATION", [
        ["Session ID", metadata.session_id || "—"],
        ["Workload", metadata.workload_name || "Not specified"],
        ["Target", metadata.target || "Not specified"],
        ["Source capture", source.capture_filename || "—"],
        ["Selected report", source.report_index ?? "—"],
        ["Imported at", formatTime(metadata.imported_at_utc)]
    ]);

    addSection("EXECUTION SUMMARY", [
        ["System clock", execution.system_clock_hz
            ? `${formatNumber(execution.system_clock_hz)} Hz` : "—"],
        ["Whole benchmark cycles", formatNumber(execution.total_cycles)],
        ["Execution time", execution.execution_time_us !== null
            ? `${formatNumber(execution.execution_time_us)} µs` : "—"],
        ["Opcode fetches", formatNumber(execution.total_opcode_fetches)],
        ["Measured cycles / sample", execution.average_measured_cycles ?? "—"],
        ["Average cycles / fetch",
            execution.average_cycles_per_fetch ?? "—"],
        ["Total task VM cycles",
            formatNumber(system.total_task_vm_cycles)],
        ["Non-task residual cycles",
            formatNumber(system.non_task_residual_cycles)],
        ["Task dispatches", formatNumber(system.total_dispatches)]
    ]);

    addSection("PROFILER COVERAGE", [
        ["Registered tasks", formatNumber(system.registered_tasks)],
        ["Parsed task records", formatNumber(session.tasks?.length)],
        ["Opcode distribution entries",
            formatNumber(session.opcode_distribution?.length)],
        ["Opcode cycle-cost entries",
            formatNumber(session.opcode_cycle_cost?.length)],
        ["Measured opcode cycles",
            formatNumber(session.total_measured_opcode_cycles)],
        ["Measurement scope",
            session.opcode_cycle_measurement_scope || "—"]
    ]);

    addSection("MEMORY SUMMARY", [
        ["Total heap", `${formatNumber(memory.total_bytes_before)} → ${formatNumber(memory.total_bytes_after)} bytes`],
        ["Used heap", `${formatNumber(memory.used_bytes_before)} → ${formatNumber(memory.used_bytes_after)} bytes`],
        ["Free heap", `${formatNumber(memory.free_bytes_before)} → ${formatNumber(memory.free_bytes_after)} bytes`],
        ["Peak live usable bytes",
            formatNumber(allocation.peak_live_usable_bytes)],
        ["Successful allocations",
            formatNumber(allocation.successful_allocations)]
    ]);

    const errors = diagnostics.errors || [];
    const warnings = diagnostics.warnings || [];

    const validation = element("section");
    validation.appendChild(
        element("h3", "section-title", "DATA VALIDATION")
    );

    const status = errors.length
        ? `${errors.length} validation error(s)`
        : `No validation errors · ${warnings.length} capture/parser warning(s)`;

    validation.appendChild(
        element(
            "div",
            errors.length ? "validation-failed" : "validation-passed",
            status
        )
    );

    const checks = diagnostics.checks || [];

    if (checks.length) {
        const table = element("table", "data-table");
        const tbody = element("tbody");

        for (const check of checks) {
            const row = element("tr");
            const result = element(
                "td",
                check.status === "passed"
                    ? "validation-passed"
                    : check.status === "failed"
                        ? "validation-failed"
                        : "validation-warning",
                check.status.toUpperCase()
            );

            row.append(
                element("td", "", check.message),
                result
            );

            tbody.appendChild(row);
        }

        table.appendChild(tbody);
        validation.appendChild(table);
    }

    workspace.appendChild(validation);
    statusMessage.textContent = "Session overview";
}


/* -----------------------------------------
   Opcode classification and colours
----------------------------------------- */

const OPCODE_FAMILIES = [
    {
        name: "Control flow",
        color: "#8eacc8",
        test: /JMP|RETURN|RETNIL|STOP|ABORT/
    },
    {
        name: "Dispatch",
        color: "#c49a79",
        test: /SEND|ENTER|TDEF|CALL|SUPER/
    },
    {
        name: "Arithmetic",
        color: "#a9be91",
        test: /ADD|SUB|MUL|DIV|MOD|LT|GT|EQ|CMP/
    },
    {
        name: "Data / objects",
        color: "#b9a4c9",
        test: /MOVE|LOAD|GET|SET|ARY|HASH|STR|CLASS|CONST/
    }
];

function opcodeFamily(name) {
    return OPCODE_FAMILIES.find(
        family => family.test.test(name)
    ) || {
        name: "Other",
        color: "#c4c4b5"
    };
}


/* -----------------------------------------
   Squarish weighted treemap layout
----------------------------------------- */

function createTreemap(items, x, y, width, height) {
    const valid = items
        .filter(item => Number.isFinite(item.total_cycles)
            && item.total_cycles > 0)
        .sort((a, b) => b.total_cycles - a.total_cycles);

    if (!valid.length || width <= 0 || height <= 0) return [];

    const total = valid.reduce(
        (sum, item) => sum + item.total_cycles, 0
    );

    const scale = width * height / total;

    const weighted = valid.map(item => ({
        item,
        area: item.total_cycles * scale
    }));

    const result = [];

    function worst(row, side) {
        if (!row.length || side <= 0) return Infinity;

        const areas = row.map(item => item.area);
        const sum = areas.reduce((a, b) => a + b, 0);
        const smallest = Math.min(...areas);
        const largest = Math.max(...areas);

        return Math.max(
            (side * side * largest) / (sum * sum),
            (sum * sum) / (side * side * smallest)
        );
    }

    function layoutRow(row, bounds) {
        const area = row.reduce((sum, item) => sum + item.area, 0);

        if (bounds.width >= bounds.height) {
            const stripWidth = area / bounds.height;
            let currentY = bounds.y;

            for (const entry of row) {
                const tileHeight = entry.area / stripWidth;

                result.push({
                    item: entry.item,
                    x: bounds.x,
                    y: currentY,
                    width: stripWidth,
                    height: tileHeight
                });

                currentY += tileHeight;
            }

            bounds.x += stripWidth;
            bounds.width -= stripWidth;
        } else {
            const stripHeight = area / bounds.width;
            let currentX = bounds.x;

            for (const entry of row) {
                const tileWidth = entry.area / stripHeight;

                result.push({
                    item: entry.item,
                    x: currentX,
                    y: bounds.y,
                    width: tileWidth,
                    height: stripHeight
                });

                currentX += tileWidth;
            }

            bounds.y += stripHeight;
            bounds.height -= stripHeight;
        }
    }

    const bounds = { x, y, width, height };
    let row = [];

    while (weighted.length) {
        const next = weighted[0];
        const side = Math.min(bounds.width, bounds.height);

        if (
            row.length === 0 ||
            worst([...row, next], side) <= worst(row, side)
        ) {
            row.push(weighted.shift());
        } else {
            layoutRow(row, bounds);
            row = [];
        }
    }

    if (row.length) layoutRow(row, bounds);

    return result;
}


function svgElement(tag, attributes = {}) {
    const node = document.createElementNS(
        "http://www.w3.org/2000/svg",
        tag
    );

    for (const [key, value] of Object.entries(attributes)) {
        node.setAttribute(key, value);
    }

    return node;
}

/*
*/
function activateWithKeyboard(event) {
    if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        event.currentTarget.dispatchEvent(new MouseEvent("click", {bubbles:true}));
    }
}

function createPaneSplitter(direction, container, first, second) {
    const splitter = element(
        "div",
        `pane-splitter ${direction}`
    );

    splitter.setAttribute("role", "separator");
    splitter.tabIndex = 0;
    function resize(size, total) {
        const limit = Math.min(180, (total - 5) / 2);
        const position = Math.max(limit, Math.min(total - 5 - limit, size));
        const template = `${position}px 5px minmax(0, 1fr)`;
        if (direction === "horizontal") container.style.gridTemplateColumns = template;
        else container.style.gridTemplateRows = template;
    }
    splitter.addEventListener("keydown", event => {
        const keys = direction === "horizontal" ? ["ArrowLeft","ArrowRight"] : ["ArrowUp","ArrowDown"];
        if (!keys.includes(event.key)) return;
        event.preventDefault();
        const dimension = direction === "horizontal" ? "width" : "height";
        resize(first.getBoundingClientRect()[dimension] + (event.key === keys[0] ? -16 : 16),
               container.getBoundingClientRect()[dimension]);
    });
    splitter.setAttribute("aria-orientation",
        direction === "horizontal" ? "vertical" : "horizontal");

    splitter.addEventListener("pointerdown", event => {
        event.preventDefault();

        const bounds = container.getBoundingClientRect();

        const startPosition = direction === "horizontal"
            ? event.clientX
            : event.clientY;

        const firstSize = direction === "horizontal"
            ? first.getBoundingClientRect().width
            : first.getBoundingClientRect().height;

        const totalSize = direction === "horizontal"
            ? bounds.width
            : bounds.height;

        splitter.setPointerCapture(event.pointerId);

        function move(moveEvent) {
            const currentPosition = direction === "horizontal"
                ? moveEvent.clientX
                : moveEvent.clientY;

            const delta = currentPosition - startPosition;

            resize(firstSize + delta, totalSize);
        }

        function stop() {
            splitter.removeEventListener("pointermove", move);
            splitter.removeEventListener("pointerup", stop);
            splitter.removeEventListener("pointercancel", stop);
        }

        splitter.addEventListener("pointermove", move);
        splitter.addEventListener("pointerup", stop);
        splitter.addEventListener("pointercancel", stop);
    });

    return splitter;
}

/* -----------------------------------------
   Opcode explorer
----------------------------------------- */

function renderOpcodeExplorer(session) {
    const distribution = new Map(
        (session.opcode_distribution || []).map(
            item => [item.name, item]
        )
    );

    const opcodes = (session.opcode_cycle_cost || []).map(item => ({
        ...item,
        opcode_id: distribution.get(item.name)?.opcode ?? null,
        execution_share:
            distribution.get(item.name)?.execution_share_percent ?? null
    }));

    if (!opcodes.length) {
        workspace.replaceChildren(
            element("div", "empty-message", "No opcode cycle data available.")
        );
        return;
    }

    if (selectedOpcodeName === null || (selectedOpcodeName &&
        !opcodes.some(item => item.name === selectedOpcodeName))) {
        const highest = [...opcodes].sort(
            (a, b) => b.total_cycles - a.total_cycles
        )[0];

        selectedOpcodeName = highest.name;
    }

    const layout = element("div", "opcode-layout");

    const left = element("section", "opcode-pane opcode-left");
    const tableHeading = element(
        "div",
        "opcode-pane-heading",
        "OPCODE CYCLE COST"
    );

    tableHeading.appendChild(
        element("span", "", `${opcodes.length} entries`)
    );

    const searchContainer = element("div", "opcode-search");
    searchContainer.appendChild(
        element("span", "", "Filter:")
    );

    const hadSearchFocus = document.activeElement?.classList.contains("opcode-query");
    const search = document.createElement("input");
    search.className = "opcode-query";
    search.setAttribute("aria-label", "Search opcodes");
    search.type = "search";
    search.placeholder = "Opcode name...";
    search.value = opcodeSearch;
    search.addEventListener("input", () => {
        opcodeSearch = search.value;
        renderActiveView();
    });

    searchContainer.appendChild(search);
    const families = element("select");
    families.setAttribute("aria-label", "Opcode family");
    families.add(new Option("All families", ""));
    for (const name of [...new Set(opcodes.map(item => opcodeFamily(item.name).name))]) {
        families.add(new Option(name,name));
    }
    families.value = opcodeFamilyFilter;
    families.onchange = () => {
        opcodeFamilyFilter = families.value;
        renderActiveView();
        workspace.querySelector('[aria-label="Opcode family"]').focus();
    };
    searchContainer.append(families,button("Clear selection", () => {
        selectedOpcodeName = "";
        renderActiveView();
    }));

    const tableWrapper = element("div", "opcode-table-wrapper");
    const table = element("table", "opcode-table");

    const columns = [
        ["name", "OPCODE"],
        ["executions", "EXECUTIONS"],
        ["total_cycles", "TOTAL CYCLES"],
        ["average_cycles", "AVG CYCLES"],
        ["cycle_share_percent", "CYCLE SHARE"]
    ];

    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");

    for (const [key, label] of columns) {
        const th = element(
            "th",
            "",
            label + (
                opcodeSortKey === key
                    ? (opcodeSortAscending ? " ↑" : " ↓")
                    : ""
            )
        );

        th.tabIndex = 0;
        th.addEventListener("keydown", activateWithKeyboard);
        th.addEventListener("click", () => {
            if (opcodeSortKey === key) {
                opcodeSortAscending = !opcodeSortAscending;
            } else {
                opcodeSortKey = key;
                opcodeSortAscending = false;
            }

            renderActiveView();
        });

        headerRow.appendChild(th);
    }

    thead.appendChild(headerRow);
    table.appendChild(thead);

    const filtered = opcodes.filter(
        item => item.name.toLowerCase().includes(opcodeSearch.toLowerCase()) &&
            (!opcodeFamilyFilter || opcodeFamily(item.name).name === opcodeFamilyFilter)
    );

    filtered.sort((a, b) => {
        const av = a[opcodeSortKey];
        const bv = b[opcodeSortKey];

        let comparison;

        if (av == null || bv == null) return Number(av == null) - Number(bv == null);
        if (["executions","total_cycles"].includes(opcodeSortKey)) {
            comparison = BigInt(av) === BigInt(bv) ? 0 : BigInt(av) < BigInt(bv) ? -1 : 1;
        } else if (typeof av === "string") {
            comparison = av.localeCompare(bv);
        } else {
            comparison = (av ?? 0) - (bv ?? 0);
        }

        return opcodeSortAscending ? comparison : -comparison;
    });

    const tbody = document.createElement("tbody");

    for (const opcode of filtered) {
        const row = element("tr");

        if (opcode.name === selectedOpcodeName) {
            row.classList.add("selected");
        }

        const cells = [
            opcode.name,
            formatNumber(opcode.executions),
            formatNumber(opcode.total_cycles),
            opcode.average_cycles ?? "—",
            d3Percent(opcode.cycle_share_percent)
        ];

        cells.forEach((value, index) => {
            row.appendChild(
                element(
                    "td",
                    index === 0 ? "" : "numeric",
                    value
                )
            );
        });

        row.tabIndex = 0;
        row.addEventListener("keydown", activateWithKeyboard);
        row.addEventListener("click", () => {
            selectedOpcodeName = opcode.name;
            renderActiveView();
        });

        tbody.appendChild(row);
    }

    table.appendChild(tbody);
    tableWrapper.appendChild(table);
    if (!filtered.length) tableWrapper.append(element("p","empty-message","No matching opcodes."),
        button("Clear filters", () => {opcodeSearch = opcodeFamilyFilter = ""; renderActiveView();}));

    left.append(tableHeading, searchContainer, tableWrapper);

    const right = element("div", "opcode-pane opcode-right");

    const treePane = element("section", "opcode-pane opcode-tree-pane");

    const treeHeading = element(
        "div",
        "opcode-pane-heading",
        "EXECUTION COST TREEMAP"
    );

    treeHeading.appendChild(
        element("span", "", "Area = total measured cycles")
    );

    const canvas = element("div", "opcode-tree-canvas");
    const svg = svgElement("svg", {
        viewBox: "0 0 1000 560",
        preserveAspectRatio: "xMidYMid meet",
        role: "img",
        "aria-label": "Opcode execution cost treemap"
    });

    const treeItems = [...filtered].sort(
        (a, b) => b.total_cycles - a.total_cycles
    );

    const rectangles = createTreemap(
        treeItems, 0, 0, 1000, 560
    );

    for (const rectangle of rectangles) {
        const item = rectangle.item;
        const family = opcodeFamily(item.name);

        const group = svgElement("g");

        const selected = item.name === selectedOpcodeName;

        const rect = svgElement("rect", {
            x: rectangle.x + 2,
            y: rectangle.y + 2,
            width: Math.max(0, rectangle.width - 4),
            height: Math.max(0, rectangle.height - 4),
            fill: family.color,
            class: selected
                ? "treemap-tile selected"
                : "treemap-tile"
        });

        const title = svgElement("title");
        title.textContent =
            `${item.name} · ${formatNumber(item.total_cycles)} cycles · ` +
            d3Percent(item.cycle_share_percent);

        group.append(rect, title);

        if (rectangle.width > 90 && rectangle.height > 42) {
            const name = svgElement("text", {
                x: rectangle.x + 10,
                y: rectangle.y + 23,
                class: "treemap-label"
            });

            name.textContent = item.name;
            group.appendChild(name);

            if (rectangle.height > 65) {
                const share = svgElement("text", {
                    x: rectangle.x + 10,
                    y: rectangle.y + 43,
                    class: "treemap-share"
                });

                share.textContent =
                    d3Percent(item.cycle_share_percent);

                group.appendChild(share);
            }
        }

        group.setAttribute("tabindex","0");
        group.setAttribute("role","button");
        group.setAttribute("aria-label",title.textContent);
        group.addEventListener("keydown", activateWithKeyboard);
        group.addEventListener("click", () => {
            selectedOpcodeName = item.name;
            renderActiveView();
        });

        svg.appendChild(group);
    }

    canvas.appendChild(svg);

    const legend = element("div", "opcode-legend");

    for (const family of [
        ...OPCODE_FAMILIES,
        { name: "Other", color: "#c4c4b5" }
    ]) {
        const item = element("span", "legend-item");

        const swatch = element("span", "legend-swatch");
        swatch.style.background = family.color;

        item.append(
            swatch,
            element("span", "", family.name)
        );

        legend.appendChild(item);
    }

    treePane.append(treeHeading, canvas, legend);

    const detailPane = element(
        "section",
        "opcode-pane opcode-detail-pane"
    );

    detailPane.appendChild(
        element("div", "opcode-pane-heading", "SELECTED OPCODE DETAILS")
    );

    const details = element("div", "opcode-detail-content");

    const selected = opcodes.find(
        item => item.name === selectedOpcodeName
    );

    if (selected) {
        details.appendChild(
            element("div", "opcode-detail-name", selected.name)
        );

        addOpcodeDetails(details, selected);
    }

    detailPane.appendChild(details);

    const verticalSplitter = createPaneSplitter(
    "vertical", right, treePane, detailPane
    );

    right.append(treePane, verticalSplitter, detailPane);

    const horizontalSplitter = createPaneSplitter(
    "horizontal", layout, left, right
    );

   layout.append(left, horizontalSplitter, right);

    workspace.replaceChildren(layout);
    if (hadSearchFocus) search.focus();

    workspaceTitle.textContent = "Opcode Explorer";

    workspaceInfo.textContent =
        `${opcodes.length} opcodes · ${session.opcode_cycle_measurement_scope || "cycle profiling"}`;

    statusMessage.textContent = selected ?
        `Selected ${selectedOpcodeName} · ${d3Percent(selected.cycle_share_percent)} of measured opcode cycles` : "No opcode selected";
}


function addOpcodeDetails(container, opcode) {
    const id = opcode.opcode_id === null
        ? "—"
        : `0x${opcode.opcode_id.toString(16).toUpperCase().padStart(2, "0")}`;

    const rows = [
        ["Opcode ID", id],
        ["Executions", formatNumber(opcode.executions)],
        ["Total measured cycles", formatNumber(opcode.total_cycles)],
        ["Average cycles / execution",
            opcode.average_cycles ?? "—"],
        ["Measured cycle share",
            d3Percent(opcode.cycle_share_percent)],
        ["Fetch frequency share",
            opcode.execution_share === null
                ? "—"
                : d3Percent(opcode.execution_share)],
        ["Measurement scope",
            currentSession.opcode_cycle_measurement_scope || "—"]
    ];

    const table = element("table", "data-table");
    const tbody = document.createElement("tbody");

    for (const [label, value] of rows) {
        const row = element("tr");

        row.append(
            element("td", "", label),
            element("td", "numeric", value)
        );

        tbody.appendChild(row);
    }

    table.appendChild(tbody);
    container.appendChild(table);
}


/* -----------------------------------------
   Toolbar
----------------------------------------- */

document.getElementById("refresh-sessions")
    .addEventListener("click", loadSessions);


startStudio();
