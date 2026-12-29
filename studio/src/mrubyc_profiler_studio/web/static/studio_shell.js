/* Desktop menus and backend status. */
function showHelp(title, message) {
    const dialog = element("dialog", "studio-dialog");
    dialog.append(element("h3","section-title",title),element("p","",message),
        button("Close", () => dialog.close()));
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
}

function setupMenus() {
    const menus = {
        File: [["Import UART capture", () => importCapture("uart")],
               ["Import M2 capture", () => importCapture("m2")],
               ["Open structured session", () => importCapture("session")],
               ["Open report JSON", () => importCapture("report")],
               ["Engineering reports", () => go("reports")],
               ["Download selected raw import", () => {
                   if (!studioSelection?.kind) throw new Error("Select an imported capture first");
                   location.href = "/api/v1/imports/" + studioSelection.id + "/export";
               }],
               ["Storage settings", () => showHelp("Private storage",
                   "Set MRUBYC_STUDIO_STORE before launch to choose a private directory outside the source tree.")]],
        Session: [["Session properties", () => go("overview")],["Registered evidence", () => go("registered")],["Refresh sessions", loadSessions],
                  ["Inspect validation", () => go("validation")]],
        Workloads: [["Benchmark registry", () => go("workloads")],
                    ["Native experiments", () => go("experiments")],
                    ["Environmental monitoring", () => {selectedWorkload = "environment"; go("workloads");}]],
        Analysis: [["Compare legacy sessions", () => go("compare")],["Campaign statistics", () => go("statistics")],["Reviewed historical campaign", () => go("historical")],
                   ["Resource evidence", () => go("resources")],["Engineering reports", () => go("reports")]],
        Help: [["Measurement definitions", () => go("validation")],
               ["Measurement limitations", () => showHelp("Measurement limitations",
                   "Native clocks are synthetic. Imported captures require original provenance. Physical qualification remains deferred.")],
               ["Keyboard shortcuts", () => showHelp("Keyboard shortcuts",
                   "Alt+I opens the import dialog. Tab moves focus. Arrow keys move within an open menu. Escape closes menus and dialogs.")],
               ["About Profiler Studio", () => showHelp("mruby/c Profiler Studio",
                   "Version 0.2.0. Local analysis of mruby/c profiling captures and verified native experiments.")]]
    };
    function close(restore) {
        if (!menuPopup) return;
        const trigger = menuPopup.previousElementSibling;
        trigger.setAttribute("aria-expanded","false");
        menuPopup.remove();
        menuPopup = null;
        if (restore) trigger.focus();
    }
    document.querySelectorAll(".menubar > button").forEach(trigger => {
        trigger.setAttribute("aria-haspopup","menu");
        trigger.setAttribute("aria-expanded","false");
        trigger.onclick = () => {
            const open = trigger.getAttribute("aria-expanded") === "true";
            close(false);
            if (open) return;
            const popup = element("div","studio-menu");
            popup.setAttribute("role","menu");
            popup.style.left = trigger.offsetLeft + "px";
            for (const [label,action] of menus[trigger.textContent]) {
                const item = button(label, () => {close(true); return action();});
                item.setAttribute("role","menuitem");
                if (label === "Download selected raw import" && !studioSelection?.kind) {
                    item.disabled = true;
                    item.title = "Select an imported file in Sessions first";
                }
                popup.append(item);
            }
            trigger.after(popup);
            trigger.setAttribute("aria-expanded","true");
            menuPopup = popup;
            popup.querySelector("button").focus();
        };
    });
    document.addEventListener("click", event => {
        if (!event.target.closest(".menubar")) close(false);
    });
    document.addEventListener("keydown", event => {
        if (event.altKey && event.key.toLowerCase() === "i") {
            event.preventDefault();
            close(false);
            importCapture();
        }
        if (event.key === "Escape") close(true);
        if (menuPopup && ["ArrowUp","ArrowDown","Home","End"].includes(event.key)) {
            event.preventDefault();
            const items = [...menuPopup.querySelectorAll("button:enabled")];
            const index = items.indexOf(document.activeElement);
            items[event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 :
                (index + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
        }
    });
}

let availablePlans = [];
function startStudio() {
    setupMenus();
    document.querySelector("#open-import").onclick = () => importCapture();
    document.querySelector("#session-filter").oninput = renderSessionList;
    document.querySelector("#explorer-kind").onchange = renderSessionList;
    document.querySelector("#toggle-explorer").onclick = event => {
        const hidden = document.querySelector(".main-area").classList.toggle("explorer-collapsed");
        event.currentTarget.setAttribute("aria-expanded",String(!hidden));
    };
    async function health() {
        const indicator = document.querySelector("#backend-status");
        try {
            const data = await api("/health");
            indicator.textContent = data.status === "ok" ? "LOCAL" : "UNAVAILABLE";
            availablePlans = data.native_plans;
        } catch {
            indicator.textContent = "OFFLINE";
        }
        indicator.parentElement.classList.toggle("disconnected",indicator.textContent !== "LOCAL");
    }
    loadSessions().then(health);
    api("/metrics").then(data => {metricDefinitions = data;}).catch(showError);
    api("/workloads").then(data => {
        workloadEntries = Object.fromEntries(data.workloads.map(item => [item.id,item]));
        renderSessionList();
    }).catch(showError);
    let polling = false;
    let idleTicks = 0;
    setInterval(async () => {
        if (polling || (!jobBusy && ++idleTicks % 10)) return;
        polling = true;
        const wasRunning = jobBusy;
        const selected = studioExperiments.find(job => job.id === selectedExperiment);
        const operation = selected?.operations.at(-1);
        try {
            if (!wasRunning) await health();
            await refreshExplorer();
            if (wasRunning && !jobBusy) {
                renderSessionList();
                statusMessage.textContent = "Native operation finished · inspect the experiment";
            }
            const refreshed = studioExperiments.find(job => job.id === selectedExperiment);
            const next = refreshed?.operations.at(-1);
            if (activeView === "experiments" && refreshed &&
                (!selected || operation?.status !== next?.status ||
                 (next?.status === "running" && selected.launched !== refreshed.launched))) {
                renderActiveView();
            }
        } catch (error) {
            if (wasRunning) showError(error);
        } finally {
            polling = false;
        }
    },1500);
}
