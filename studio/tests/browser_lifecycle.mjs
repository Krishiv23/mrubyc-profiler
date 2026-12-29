import fs from 'node:fs';
import assert from 'node:assert/strict';
import path from 'node:path';

// Requires a disposable registered native workspace and Firefox BiDi.
const output = process.env.STUDIO_BROWSER_OUTPUT;
if (!output) throw Error('Set STUDIO_BROWSER_OUTPUT to a fresh private evidence directory');
fs.mkdirSync(output, {recursive:true,mode:0o700});
const ws = new WebSocket(process.env.STUDIO_BIDI_URL || 'ws://127.0.0.1:9227/session');
await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = fail; });
let id = 0;
const waiters = new Map(), logs = [];
ws.onmessage = ({data}) => {
    const msg = JSON.parse(data);
    if (msg.id) waiters.get(msg.id)(msg);
    else if (msg.type === 'event') logs.push(msg);
};
async function send(method, params = {}) {
    const token = ++id;
    const response = new Promise(resolve => waiters.set(token, resolve));
    ws.send(JSON.stringify({id:token, method, params}));
    const r = await response;
    waiters.delete(token);
    if (r.type === 'error') throw Error(JSON.stringify(r));
    return r.result;
}
const phase = 'lifecycle';
await send('session.new', {capabilities:{alwaysMatch:{}}});
let {context} = await send('browsingContext.create', {type:'tab'});
await send('session.subscribe', {events:['log.entryAdded','network.fetchError'], contexts:[context]});
async function evaluate(expression) {
    const result = await send('script.evaluate', {expression, target:{context}, awaitPromise:true});
    if (result.type === 'exception') throw Error(result.exceptionDetails.text);
    return result.result.value;
}
async function waitFor(expression) {
    for (let i=0; i<600; i++) {
        if (await evaluate(expression)) return;
        await new Promise(resolve => setTimeout(resolve, 100));
    }
    console.error(JSON.stringify(logs));
    console.error(await evaluate("location.href + ' ' + document.body.innerText.slice(0, 200) + ' ' + typeof startStudio"));
    throw Error('Timed out: ' + expression);
}
async function viewport(width,height) {
    await send('browsingContext.setViewport',{context,viewport:{width,height}});
}
async function shot(name) {
    await evaluate('new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))');
    const {data} = await send('browsingContext.captureScreenshot',{context,origin:'viewport'});
    fs.writeFileSync(path.join(output,`${phase}-${name}.png`), Buffer.from(data,'base64'));
}
async function click(selector) { await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`); }
async function text(selector, value) {
    await waitFor(`document.querySelector(${JSON.stringify(selector)})?.textContent.includes(${JSON.stringify(value)})`);
}
const content = "#workspace-content";
const endpoint = process.env.STUDIO_TEST_URL || "http://127.0.0.1:8766";
const cause = expression => evaluate(`(async()=>JSON.stringify(await (${expression})))()`).then(JSON.parse);
const labelled = label => evaluate(`[...document.querySelectorAll("button")].find(b=>b.textContent===${JSON.stringify(label)}).click()`);
const has = label => waitFor(`[...document.querySelectorAll("button")].some(b=>b.textContent===${JSON.stringify(label)})`);
async function open() {
    await viewport(1366,900);
    await send("browsingContext.navigate",{context,url:endpoint,wait:"complete"});
    await text("#backend-status","LOCAL");
}
try {
    await open();
    await click('[data-view="experiments"]');
    if (await evaluate('[...document.querySelectorAll("button")].some(b=>b.textContent==="New experiment")')) {
        await labelled("New experiment");
    }
    await waitFor(`!!document.querySelector('[aria-label="Campaign design"]')`);
    await evaluate(`(() => {
        const select = document.querySelector('[aria-label="Campaign design"]');
        if (!select) throw Error(document.querySelector("#workspace-content").innerHTML.slice(0, 300));
        select.value = "configured-repeat"; select.dispatchEvent(new Event("change"));
        const group = select.parentElement.querySelector("fieldset");
        group.querySelectorAll("select")[1].value = "8";
        document.querySelector('[aria-label="Experiment purpose"]').value = "Repeated workload · stop and resume";
        document.querySelector('[aria-label="Experiment hypothesis"]').value = "Successful attempts retain unique tokens";
    })()`);
    await labelled("Prepare native campaign");
    await has("Execute campaign");
    const experiment = await evaluate("selectedExperiment");
    const prefix = "/experiments/" + experiment;
    const state = () => cause(`api(${JSON.stringify(prefix)})`);
    await labelled("Execute campaign");
    await waitFor('studioExperiments.some(j=>j.id===selectedExperiment && j.operations.at(-1)?.action==="run")');
    const initial = await state();
    assert.equal(initial.operations.at(-1).status,"running");
    await click('[data-view="overview"]');
    await send("browsingContext.close",{context});
    ({context} = await send('browsingContext.create', {type:'tab'}));
    await open();
    await click('[data-view="experiments"]');
    await waitFor("studioExperiments.some(j=>j.id===selectedExperiment)");
    await has("Stop after current attempt");
    assert.equal(await evaluate("selectedExperiment"),experiment);
    const reopened = await state();
    assert.equal(reopened.operations.at(-1).revision,2);
    const conflicting = await cause(`Promise.all([1,2].map(revision=>fetch("/api/v1${prefix}/actions/run",{
        method:"POST",headers:{"x-profiler-studio":"1","content-type":"application/json"},
        body:JSON.stringify({revision})}).then(r=>r.status)))`);
    assert.ok(conflicting.every(status=>status===422));
    await waitFor('studioExperiments.some(j=>j.id===selectedExperiment && j.launched>=1)');
    await labelled("Stop after current attempt");
    await has("Resume campaign");
    const paused = await cause(`api("${prefix}/inspection")`);
    assert.ok(paused.progress.completed > 0 && paused.progress.completed < paused.progress.planned);
    await shot("paused");
    await labelled("Resume campaign");
    await text(content,"Engineering report");
    const finished = await cause(`api("${prefix}/inspection")`);
    assert.equal(finished.progress.completed,16);
    assert.equal(finished.progress.attempted,16);
    assert.deepEqual(finished.progress.launches.slice(0,paused.progress.completed),paused.progress.launches);
    assert.equal(new Set(finished.progress.launches.map(t=>t.session)).size,16);
    await labelled("Engineering report");
    await labelled("Generate report");
    await text(content,"report.json");
    await labelled("Verify pinned inputs");
    await text("#status-message","Report verified");
    fs.writeFileSync(path.join(output,"lifecycle.json"),JSON.stringify({experiment,initial,reopened,conflicting,paused,finished},null,2));
    await shot("completed-report");
    const report = await cause(`api("${prefix}/report/verify",{method:"POST"})`);
    assert.equal(report.sections.find(section=>section.key==="lifecycle").rows[1][2],"paused");
    assert.ok(logs.every(event=>event.method!=="log.entryAdded" || event.params.level!=="error"));
    console.log("Browser closed and reopened; concurrent actions refused; safe stop, unique tokens, exact retained prefix and report verified.");
} finally {
    await send("session.end");
    ws.close();
}
