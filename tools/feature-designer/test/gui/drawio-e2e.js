// Feature Designer with the real draw.io (T-97 lane C2) in the pinned VS Code 1.146 test build: real pointer and keyboard
// input (Playwright over CDP) in Feature Designer and in the draw.io webview. The pinned draw.io VSIX is installed into
// the run's throw-away profile by toolchain/drawio.py (FD_DRAWIO_VSIX). Evidence: test/gui/.run/evidence-drawio/
// (FD_DRAWIO_EVIDENCE copies it elsewhere too).
//
//   FD_DRAWIO_VSIX=<pinned vsix> FD_GUI_PORT=9395 FEATURE_DESIGNER_TEST_PYTHON=<python> node test/gui/drawio-e2e.js
//
// The design tooling must support drawio-svg (T-97 lane C1). Until it is merged, FD_GUI_TOOLING may name a folder
// with that tooling (see test/gui/vscode.js).
"use strict";
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
const { execFileSync } = require("child_process");
const { RUN, WS, PY, fixture, launch, close, designerFrame, sleep } = require("./vscode");

const FEATURE = "designs/features/road-pipe-intersections.md";       // FD-0001
const SECOND = "designs/features/condition-analysis.md";             // FD-0002 (owns the Mermaid diagram FD-0002-D1)
const MERMAID = "FD-0002-D1";
const VIEW = "custom:hediet.vscode-drawio-text";
const EV = path.join(RUN, "evidence-drawio");
const results = [];
let app, f, shot = 0;

// ------------------------------------------------------------------ test plumbing (as in e2e.js)
function rec(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail === undefined ? "" : ` — ${typeof detail === "string" ? detail : JSON.stringify(detail)}`}`.slice(0, 900));
}
async function snap(name) { await app.page.screenshot({ path: path.join(EV, `${String(++shot).padStart(2, "0")}-${name}.png`) }).catch(() => {}); }
async function step(name, fn) {
  try { await fn(); } catch (e) {
    rec(name, false, String(e.stack || e.message || e).split("\n").slice(0, 3).join(" | "));
    if (app && app.events && app.events.length) console.log(`  window events: ${app.events.join("; ")}`);
    await snap(`FAILED-${name.replace(/[^a-z0-9]+/gi, "-")}`); await app.page.keyboard.press("Escape").catch(() => {});
  }
}
async function waitFor(fn, ms = 15000, every = 150) { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn().catch(() => null); if (v) return v; await sleep(every); } return null; }
const version = () => f.evaluate(() => window.FD_DEBUG.state.version);
const doc = (p = FEATURE) => app.host("doc", { path: p });
const center = (b) => ({ x: b.x + b.width / 2, y: b.y + b.height / 2 });
async function box(sel) { const l = f.locator(sel).first(); await l.scrollIntoViewIfNeeded(); await sleep(100); return l.boundingBox(); }
const blockSel = (i) => `#doc > .block >> nth=${i}`;
async function blockAfter(heading) {
  return f.evaluate((hd) => {
    const bs = [...document.querySelectorAll("#doc > .block")];
    const i = bs.findIndex((b) => { const x = b.querySelector("h2,h3"); return x && x.textContent.trim().startsWith(hd); });
    return i < 0 ? null : { idx: i + 1, end: +bs[i + 1].dataset.end };
  }, heading);
}
async function placeMenu(idx, which) {
  await app.page.mouse.move(...Object.values(center(await box(blockSel(idx)))), { steps: 3 });
  await f.locator(`${blockSel(idx)} >> .plus`).click();
  await f.locator('.menu [role="menuitem"].has-sub').click();
  await f.locator('.menu.sub [role="menuitem"]', { hasText: which }).click();
}
async function dialogText() { return app.page.locator(".monaco-dialog-box").innerText({ timeout: 15000 }); }
async function dialogButton(label) {
  const btn = app.page.locator(".monaco-dialog-box .dialog-buttons a.monaco-button, .monaco-dialog-box .dialog-buttons .monaco-button").filter({ hasText: label }).first();
  await btn.waitFor({ timeout: 15000 }); await btn.click();
}
async function noDialog() { return !(await app.page.locator(".monaco-dialog-box").count()); }
const toasts = () => app.page.locator(".notifications-toasts").innerText().catch(() => "");
/** What Feature Designer's own status line says now (refusals of a view's request are shown there, as for Mermaid). */
const fdStatus = (fr) => fr.evaluate(() => { const s = document.querySelector("#status"); return s && s.style.display !== "none" ? s.textContent : ""; }).catch(() => "");
/** Click the pencil and collect what was said, in the view and as notifications. */
async function editSays(fr, id) {
  await fr.evaluate(() => { const s = document.querySelector("#status"); if (s) { s.textContent = ""; s.style.display = "none"; } }).catch(() => {});
  await clearToasts();
  await pencil(fr, id);
  return (await waitFor(async () => { const t = `${await fdStatus(fr)}\n${await toasts()}`.trim(); return t || null; }, 6000)) || "";
}
async function clearToasts() { await app.host("command", { id: "notifications.clearAll" }).catch(() => {}); await sleep(200); }
const tabs = () => app.host("tabs");
/** Close every editor after saving the two test documents (an unsaved document would stop closeAll at its save prompt). */
async function closeAllSaved() {
  for (const p of [FEATURE, SECOND]) await app.host("save", { path: p }).catch(() => false);
  await app.host("command", { id: "workbench.action.files.saveAll" }).catch(() => false);   // a draw.io editor too (its own save)
  await sleep(800);
  await app.host("closeAll");
}
const drawioTabs = async () => (await tabs()).filter((t) => t.kind === VIEW);
function py(args, input) {
  try { return execFileSync(PY, ["-B", ...args], { cwd: WS, encoding: "utf8", input }); }
  catch (e) { return `${e.stdout || ""}${e.stderr || ""}`; }
}
const design = (...args) => py(["-m", "tools.design", ...args, "--root", WS]);
const designer = (op, fields = {}) => JSON.parse(py(["-m", "tools.design", "designer", "--root", WS], JSON.stringify({ version: 1, op, ...fields })));
const registryText = () => fs.readFileSync(path.join(WS, "designs/diagrams/registry.yml"), "utf8");
const abs = (rel) => path.join(WS, ...rel.split("/"));

/** The Feature Designer frame of a document (several views may be open: each frame reports its document). */
async function designerFor(rel, timeout = 30000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    for (const fr of app.page.frames())
      if (await fr.evaluate((r) => !!window.FD_DEBUG && window.FD_DEBUG.state.rel === r && !!document.querySelector("#doc"), rel).catch(() => false)) return fr;
    await sleep(300);
  }
  return null;
}
/** The visual blocks drawn in a Feature Designer frame: id, state, image src (and whether it loaded), placeholder. */
const visualBlocks = (fr) => fr.evaluate(() => [...document.querySelectorAll(".gen.dg")].map((g) => {
  const img = g.querySelector("img.dg-image"), ph = g.querySelector(".dg-placeholder"), fmt = g.querySelector(".fmt-tag");
  return { id: g.dataset.diagram, state: g.dataset.state, format: fmt ? fmt.textContent : "", src: img ? img.getAttribute("src") : "",
           loaded: !!(img && img.complete && img.naturalWidth > 0), w: img ? img.naturalWidth : 0, placeholder: ph ? ph.dataset.visual : "",
           placeholderText: ph ? ph.innerText : "", warn: (g.querySelector(".dg-notice.warn") || {}).innerText || "",
           caption: (g.querySelector(".dg-visual") || {}).innerText || "", retire: !!g.querySelector(".retire-diagram"),
           inlineSvg: g.querySelectorAll(".dg-visual svg").length };
}));
const vOf = (src) => (/[?&]v=(\d+)/.exec(src || "") || [])[1] || "";

// ------------------------------------------------------------------ draw.io (as in the proof of concept)
let d = null;                                                // the draw.io app frame
async function dioFrame(timeout = 40000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    for (const fr of app.page.frames())
      if (await fr.evaluate(() => typeof window.mxGraph === "function" && !!window.Draw && !!document.querySelector(".geDiagramContainer")).catch(() => false)) return fr;
    await sleep(300);
  }
  return null;
}
/** The draw.io editor UI (read-only access: locating handles and verifying results; all edits are real input). */
async function attach() {
  d = await dioFrame();
  if (!d) throw new Error("the draw.io editor did not open");
  await d.evaluate(() => new Promise((r) => window.Draw.loadPlugin((ui) => { window.__ui = ui; r(true); })));
  // the file is loaded into the editor after the plugin hook: wait until its graph is there
  const ready = await waitFor(() => d.evaluate(() => !!(window.__ui && window.__ui.editor && window.__ui.editor.graph && window.__ui.editor.graph.model &&
                                                         Object.keys(window.__ui.editor.graph.model.cells || {}).length >= 2)), 20000);
  if (!ready) throw new Error("the draw.io editor did not load the diagram");
  await sleep(800);
}
const dioModel = () => d.evaluate(() => {
  const g = window.__ui.editor.graph, out = {};
  for (const c of Object.values(g.model.cells)) {
    if (c.id === "0" || c.id === "1") continue;
    const geo = c.geometry;
    out[c.id] = { kind: c.edge ? "edge" : "vertex", value: g.convertValueToString(c).replace(/<[^>]+>/g, ""), src: c.source ? c.source.id : null,
                  tgt: c.target ? c.target.id : null, style: c.style || "", geo: geo ? { x: geo.x, y: geo.y, w: geo.width, h: geo.height } : null };
  }
  return out;
});
const P = () => app.page;
const mid = (b) => ({ x: b.x + b.width / 2, y: b.y + b.height / 2 });
async function drag(a, b, steps = 18) { await P().mouse.move(a.x, a.y); await P().mouse.down(); await P().mouse.move(b.x, b.y, { steps }); await sleep(150); await P().mouse.up(); await sleep(500); }
async function elemBox(js, arg) { const h = await d.evaluateHandle(js, arg); const e = h.asElement(); return e ? e.boundingBox() : null; }
async function nodeBox(id) { return elemBox((i) => { const g = window.__ui.editor.graph; const s = g.view.getState(g.model.getCell(i)); return s ? ((s.shape && s.shape.node) || (s.text && s.text.node)) : null; }, id); }
async function clickBlank() { const b = await elemBox(() => window.__ui.editor.graph.container); await P().mouse.click(b.x + b.width - 60, b.y + b.height - 60); await sleep(300); }
async function typeInto(id, text) {
  for (let i = 0; i < 3; i++) { await P().mouse.dblclick(...Object.values(mid(await nodeBox(id)))); await sleep(700); if (await d.evaluate(() => window.__ui.editor.graph.isEditing())) break; }
  for (let i = 0; i < 20 && !(await d.evaluate(() => !!(document.activeElement && document.activeElement.isContentEditable))); i++) await sleep(100);
  await sleep(300); await P().keyboard.press("Control+A"); await sleep(150);
  await P().keyboard.type(text, { delay: 40 }); await sleep(200); await clickBlank();
}
/** The editable graph saved in a .drawio.svg (its `content` attribute, decompressed), and the image part without it. */
function fileModel(file) {
  const svg = fs.readFileSync(file, "utf8");
  const m = svg.match(/\scontent="([^"]*)"/);
  if (!m) return { error: "no content attribute" };
  const unesc = (s) => s.replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&#10;/g, "\n").replace(/&#xa;/gi, "\n").replace(/&amp;/g, "&");
  let mx = unesc(m[1]);
  const dg = mx.match(/<diagram[^>]*>([\s\S]*?)<\/diagram>/);
  if (dg && !dg[1].trim().startsWith("<")) mx = mx.replace(dg[1], decodeURIComponent(zlib.inflateRawSync(Buffer.from(dg[1].trim(), "base64")).toString("latin1")));
  const cells = {};
  for (const c of mx.matchAll(/<mxCell\b([^>]*?)(\/>|>([\s\S]*?)<\/mxCell>)/g)) {
    const attr = (s, k) => { const r = s.match(new RegExp(`\\s${k}="([^"]*)"`)); return r ? unesc(r[1]) : null; };
    const id = attr(c[1], "id"); if (id === null || id === "0" || id === "1") continue;   // the root cell (a UserObject holding the identity) wraps an id-less mxCell
    const g = (c[3] || "").match(/<mxGeometry\b([^>]*?)(\/>|>)/);
    const num = (k, s) => { const v = attr(s, k); return v === null ? 0 : Number(v); };
    cells[id] = { kind: attr(c[1], "edge") === "1" ? "edge" : "vertex", src: attr(c[1], "source"), tgt: attr(c[1], "target"), style: attr(c[1], "style") || "",
                  geo: g ? { x: num("x", g[1]), y: num("y", g[1]), w: num("width", g[1]), h: num("height", g[1]) } : null };
  }
  const pages = (mx.match(/<diagram\b/g) || []).length;
  return { cells, pages, mx, visual: svg.replace(/\scontent="[^"]*"/, "") };
}
const layout = (cells) => JSON.stringify(Object.keys(cells).sort().map((k) => [k, cells[k].kind, cells[k].src, cells[k].tgt, cells[k].geo]));
async function saveDrawio() { await app.host("command", { id: "workbench.action.files.save" }); await sleep(1800); }

/** Make New → <format> under a section; returns what the dialog showed. */
async function makeNew(heading, name, format) {
  const b = await blockAfter(heading);
  await placeMenu(b.idx, "Make New Diagram");
  await f.waitForSelector(".make-new", { timeout: 15000 });
  const formats = await f.evaluate(() => [...document.querySelectorAll('.dg-formats input[type="radio"]')].map((r) => ({ value: r.value, disabled: r.disabled, label: r.parentElement.innerText })));
  await f.locator(".dg-name").fill(name);
  if (format) await f.locator(`.dg-formats input[value="${format}"]`).check();
  const file = await waitFor(() => f.evaluate(() => { const e = document.querySelector(".dg-file"); return e && /^File: .*\.drawio\.svg$|^File: .*\.md$/.test(e.textContent) ? e.textContent : ""; }), 15000);
  const hint = await f.locator(".make-new .dg-hint").innerText();
  const v = await version();
  await f.locator(".dlg button.primary").click();
  return { formats, file, hint, v };
}
async function insertExisting(fr, heading, query, fmt) {
  const prev = f; f = fr;
  try {
    const b = await blockAfter(heading);
    await placeMenu(b.idx, "Add Existing Diagram");
    await f.waitForSelector(".tree li.item", { state: "attached", timeout: 20000 });
    if (fmt) await f.locator(".dlg .fmt-filter").selectOption(fmt);
    await f.locator('.dlg input[type="search"]').fill(query); await sleep(250);
    const listed = await f.evaluate(() => [...document.querySelectorAll(".tree li.item")].filter((li) => li.offsetParent).map((li) => ({ id: li.dataset.id, format: li.dataset.format,
      badge: (li.querySelector(".fmt-tag") || {}).textContent })));
    const v = await version();
    await app.page.keyboard.press("Enter");
    await waitFor(async () => (await version()) > v, 15000);
    return listed;
  } finally { f = prev; }
}
async function pencil(fr, id) {
  const l = fr.locator(`.gen.dg[data-diagram="${id}"] .edit-diagram`).first();
  await l.scrollIntoViewIfNeeded(); await l.click();
}

// ------------------------------------------------------------------ the run
const NONLOCAL = (u) => !/^(vscode-|data:|blob:|about:|chrome|devtools:|https:\/\/[^/]*\.vscode-cdn\.net\/|https?:\/\/(127\.0\.0\.1|localhost)[:/])/.test(u);

(async () => {
  fs.rmSync(EV, { recursive: true, force: true }); fs.mkdirSync(EV, { recursive: true });
  fixture();
  const tooling = design("new", "diagram", "--feature", "FD-0001", "--title", "Probe", "--category", "other", "--format", "drawio-svg", "--json");
  if (!/"diagram_id"/.test(tooling)) {
    console.log(`The design tooling in the fixture does not create drawio-svg diagrams (T-97 lane C1 is not merged; set FD_GUI_TOOLING): ${tooling.trim().split("\n").pop()}`);
    process.exit(3);
  }
  // the probe only proved the tooling: start again from the plain fixture
  fixture();
  app = await launch({ trust: false, markSharp: false, drawio: true });
  fs.writeFileSync(path.join(EV, "toolchain-install.txt"), app.drawioLog);
  await app.host("setGlobal", { section: "featureDesigner", key: "pythonPath", value: PY });
  let made = null, src = null, saved = null, secondFrame = null;

  await step("D0 draw.io installed by the toolchain script into the isolated profile only, offline", async () => {
    const st = await waitFor(async () => { const r = await app.host("designerCall", { fn: "drawioState" }); return r.active ? r.value : null; }, 30000);
    rec("D0 the pinned draw.io (1.19.261106065) is installed in the throw-away profile by toolchain/drawio.py, offline: true",
        st && st.extension && st.extension.version === "1.19.261106065" && st.offline === true && /installed in .*\.run[\\/]exts/.test(app.drawioLog), { st, log: app.drawioLog.trim().split("\n") });
  });

  await step("D1 Make New → draw.io", async () => {
    await app.host("openWith", { path: FEATURE, viewType: "featureDesigner.editor", column: 1 });
    f = await designerFrame(app.page);
    await waitFor(() => blockAfter("3. Logic"), 30000);
    const before = (await doc()).text;
    const m = await makeNew("3. Logic", "Pipe inspection flow", "drawio-svg");
    await waitFor(async () => (await version()) > m.v, 20000);
    const L = (await doc()).text.split(/\r?\n/);
    const i = L.findIndex((l) => /^<!-- diagram:start FD-0001-D\d+ sha256:[0-9a-f]{16} -->$/.test(l));
    const id = i >= 0 ? /FD-0001-D\d+/.exec(L[i])[0] : "";
    const r = designer("resolve", { diagram_id: id });
    made = { id, path: r.path };
    src = abs(r.path || "x");
    const opened = await waitFor(async () => (await drawioTabs())[0], 30000);
    await attach();
    const vb = await waitFor(async () => (await visualBlocks(f)).find((b) => b.id === id && b.loaded), 20000);
    await snap("make-new-drawio");
    rec("D1 Make New offers Mermaid, draw.io and DBML (later, disabled); the draw.io preview name is a .drawio.svg",
        JSON.stringify(m.formats.map((x) => [x.value, x.disabled])) === JSON.stringify([["mermaid-md", false], ["drawio-svg", false], ["dbml", true]]) &&
        /^File: designs\/features\/diagrams\/road-pipe-intersections_process_pipe-inspection-flow\.drawio\.svg$/.test(m.file) && /draw\.io/.test(m.hint), m);
    rec("D1b the .drawio.svg is created and registered (drawio-svg), the reference inserted, nothing else of the document changed",
        !!id && r.format === "drawio-svg" && fs.existsSync(src) && registryText().includes(`path: ${r.path}`) &&
        before.split(/\r?\n/).every((l) => L.includes(l)) && L[i + 2] === `![Pipe inspection flow](diagrams/${path.basename(r.path)})`, { id, r, lines: L.slice(i, i + 4) });
    rec("D1c draw.io opens the new file beside the document (its own editor, column 2)", !!opened && opened.group === 2 && opened.label.includes(path.basename(r.path)), opened);
    rec("D1d the block shows the image from the source through <img> (webview resource URI with ?v=<mtime>), never inline SVG",
        !!vb && /^https:\/\/file(\+|%2B)\.vscode-resource\.vscode-cdn\.net\/.*designs\/features\/diagrams\/.*\.drawio\.svg\?v=\d+$/.test(vb.src) && vb.inlineSvg === 0 && vb.format === "draw.io", vb);
  });

  await step("D2 draw a diagram in draw.io: shapes, move, connect, text, style; save", async () => {
    // draw.io switches to its compact layout (no shape panel) in a narrow column: give its group the window while
    // drawing (the side bar closed, the group maximized), as a person would; restored before returning
    await app.host("command", { id: "workbench.action.closeSidebar" });
    await app.host("command", { id: "workbench.action.focusSecondEditorGroup" });
    await app.host("command", { id: "workbench.action.toggleMaximizeEditorGroup" }).catch(() => {});
    await sleep(1500);
    d = null; await attach();
    await d.evaluate(() => { window.__ui.editor.graph.gridEnabled = true; });
    const rectVisible = () => d.locator("a.geItem[aria-label='Rectangle']:visible").count();
    if (!(await rectVisible())) {                                // the shape panel may still be folded away: its toolbar toggle
      const toggle = d.locator("[title^='Shapes']:visible, a.geButton[title*='Shapes']:visible").first();
      if (await toggle.count()) { await toggle.click(); await sleep(800); }
    }
    const general = d.locator("span.geTitleLabel", { hasText: "General" }).first();
    if (!(await rectVisible()) && await general.count()) { await general.click(); await sleep(500); }
    if (!(await rectVisible())) await snap("drawio-no-shape-panel");
    const rect = d.locator("a.geItem[aria-label='Rectangle']:visible").first();
    const ensureRect = async () => { if (!(await rectVisible()) && await general.count()) { await general.click(); await sleep(500); } };
    const cb = await elemBox(() => window.__ui.editor.graph.container);
    const at = (fx, fy) => ({ x: cb.x + cb.width * fx, y: cb.y + cb.height * fy });
    const n0 = Object.keys(await dioModel()).length;
    for (const [fx, fy] of [[0.25, 0.3], [0.65, 0.3], [0.45, 0.7]]) { await ensureRect(); await drag(mid(await rect.boundingBox()), at(fx, fy)); await clickBlank(); }
    let s = await dioModel();
    const boxes = Object.keys(s).filter((k) => s[k].kind === "vertex");
    const [A, B, Cc] = boxes.slice(-3);
    rec("D2a three shapes created by dragging Rectangle from the sidebar", boxes.length - n0 >= 3, { created: boxes.length - n0 });
    await typeInto(A, "Inspect pipe"); await typeInto(B, "Record defect");
    s = await dioModel();
    rec("D2b text edited by double-clicking and typing", s[A].value === "Inspect pipe" && s[B].value === "Record defect", [s[A].value, s[B].value]);
    const b0 = await nodeBox(Cc); const before = s[Cc].geo;
    await drag(mid(b0), { x: mid(b0).x + 90, y: mid(b0).y + 30 });
    s = await dioModel();
    rec("D2c a shape moved by dragging", s[Cc].geo.x !== before.x || s[Cc].geo.y !== before.y, { before, after: s[Cc].geo });
    await P().mouse.move(...Object.values(mid(await nodeBox(A)))); await sleep(700);
    const arrow = await elemBox(() => { const hi = window.__ui.hoverIcons || window.__ui.editor.graph.hoverIcons; return hi && hi.arrowRight; });
    if (arrow) await drag(mid(arrow), mid(await nodeBox(B)), 25);
    s = await dioModel();
    let E = Object.keys(s).find((k) => s[k].kind === "edge" && s[k].src === A && s[k].tgt === B);
    if (!E) { const bb = await nodeBox(A); await drag({ x: bb.x + bb.width - 2, y: bb.y + bb.height / 2 }, mid(await nodeBox(B)), 25); s = await dioModel(); E = Object.keys(s).find((k) => s[k].kind === "edge" && s[k].src === A && s[k].tgt === B); }
    rec("D2d two shapes connected (hover arrow dragged onto the other shape)", !!E, E ? `${A} → ${B}` : "no edge");
    await clickBlank();
    await P().mouse.click(...Object.values(mid(await nodeBox(B)))); await sleep(300);
    // Edit Style from draw.io's own Edit menu (Ctrl+E is taken by VS Code)
    await d.locator("a.geItem", { hasText: /^Edit$/ }).first().click(); await sleep(400);
    await d.locator("td.mxPopupMenuItem", { hasText: /^Edit Style/ }).first().click(); await sleep(800);
    // the dialog opens with its style text focused: type at its end, then click Apply (searched in every frame)
    await P().keyboard.press("Control+End"); await P().keyboard.type(";fillColor=#dae8fc;strokeColor=#6c8ebf;", { delay: 10 });
    await sleep(300);
    await snap("drawio-edit-style");
    let applied = false;
    for (const fr of app.page.frames()) {
      const b = fr.locator("button", { hasText: /^Apply$/ });
      if (await b.count().catch(() => 0)) { const bb = await b.first().boundingBox().catch(() => null); if (bb) { await P().mouse.click(bb.x + bb.width / 2, bb.y + bb.height / 2); applied = true; break; } }
    }
    if (!applied) throw new Error("the Edit Style dialog's Apply button was not found");
    await sleep(500);
    s = await dioModel();
    rec("D2e a style changed (draw.io Edit menu → Edit Style: fill colour)", /fillColor=#dae8fc/.test(s[B].style), s[B].style);
    await clickBlank();
    const model = await dioModel();
    await snap("drawio-edited");
    const t0 = fs.statSync(src).mtimeMs;
    await saveDrawio();
    await app.host("command", { id: "workbench.action.toggleMaximizeEditorGroup" }).catch(() => {});   // the side-by-side layout again
    await sleep(800);
    const fm = fileModel(src);
    saved = { model, cells: fm.cells, mtime: fs.statSync(src).mtimeMs };
    const info = designer("drawio", { diagram_id: made.id });
    rec("D2f saved: the file holds exactly the edited graph (one page), and its image shows the new text",
        fs.statSync(src).mtimeMs > t0 && !fm.error && layout(fm.cells) === layout(model) && fm.pages === 1 && /Inspect pipe/.test(fm.visual) && /Record defect/.test(fm.visual),
        { pages: fm.pages, cells: Object.keys(fm.cells).length, error: fm.error });
    rec("D2g the identity on the root cell survives the draw.io save (fd_diagram_id, fd_feature_id), valid and safe",
        info.ok && info.diagram_id === made.id && info.identity && info.identity.fd_diagram_id === made.id && info.identity.fd_feature_id === "FD-0001" &&
        info.valid === true && info.safe === true && !(info.identity_problems || []).length && !(info.graph_problems || []).length,
        { identity: info.identity, valid: info.valid, safe: info.safe, problems: [...(info.identity_problems || []), ...(info.graph_problems || []), ...(info.unsafe || [])] });
    const chk = design("check");
    rec("D2h check reports nothing for the saved diagram", !chk.includes(path.basename(made.path)) && !chk.includes(made.id), chk.trim().split("\n").slice(-3));
  });

  await step("D3 back in Feature Designer: the block re-renders the saved image; no Markdown written", async () => {
    const before = await doc();
    const vb0 = (await visualBlocks(f)).find((b) => b.id === made.id);
    const vb = await waitFor(async () => { const x = (await visualBlocks(f)).find((b) => b.id === made.id); return x && x.loaded && vOf(x.src) && vOf(x.src) !== vOf(vb0 && vb0.src) && x; }, 15000)
      || (await visualBlocks(f)).find((b) => b.id === made.id);
    const after = await doc();
    await app.host("command", { id: "workbench.action.focusFirstEditorGroup" }); await sleep(400);
    await f.locator(`.gen.dg[data-diagram="${made.id}"]`).scrollIntoViewIfNeeded();
    await snap("designer-after-drawio-save");
    rec("D3 the block re-renders from the saved source (new ?v=), the image loads", !!vb && vb.loaded && vOf(vb.src) === String(Math.floor(saved.mtime)), { v: vOf(vb && vb.src), mtime: Math.floor(saved.mtime) });
    rec("D3b a draw.io save writes no Markdown: the feature document's text and version are unchanged", before.text === after.text && before.version === after.version);
  });

  await step("D4 close and reopen: the layout persists; Edit Diagram reopens the source", async () => {
    await closeAllSaved(); await sleep(800);
    await app.host("openWith", { path: FEATURE, viewType: "featureDesigner.editor", column: 1 });
    f = await designerFrame(app.page);
    await waitFor(async () => (await visualBlocks(f)).find((b) => b.id === made.id && b.loaded), 20000);
    await pencil(f, made.id);
    const t = await waitFor(async () => (await drawioTabs())[0], 20000);
    d = null; await attach();
    const reopened = await dioModel();
    await snap("reopened");
    rec("D4 Edit Diagram (pencil) reopens the authoritative .drawio.svg in draw.io beside the document", !!t && t.group === 2 && t.label.includes(path.basename(made.path)), t);
    rec("D4b after close and reopen every shape, line and position is identical", layout(reopened) === layout(saved.model),
        layout(reopened) === layout(saved.model) ? "" : { reopened: Object.keys(reopened).length, saved: Object.keys(saved.model).length });
  });

  await step("D5 reuse in a second document: a reference, no copy; library format badge and filter", async () => {
    const files = fs.readdirSync(path.dirname(src)).sort();
    await app.host("openWith", { path: SECOND, viewType: "featureDesigner.editor", column: 3 });
    secondFrame = await designerFor(SECOND);
    await waitFor(() => secondFrame.evaluate(() => document.querySelectorAll("#doc > .block").length > 5), 20000);
    const all = await (async () => { const prev = f; f = secondFrame; try {
      const b = await blockAfter("3. Logic"); await placeMenu(b.idx, "Add Existing Diagram");
      await f.waitForSelector(".tree li.item", { state: "attached", timeout: 20000 });
      await f.locator(".dlg .fmt-filter").selectOption("drawio"); await sleep(250);
      const shown = await f.evaluate(() => [...document.querySelectorAll(".tree li.item")].filter((li) => li.offsetParent).map((li) => li.dataset.format));
      await f.locator('.dlg input[type="search"]').fill("visual"); await sleep(200);
      const byWord = await f.evaluate(() => [...document.querySelectorAll(".tree li.item")].filter((li) => li.offsetParent).map((li) => li.dataset.id));
      await app.page.keyboard.press("Escape"); await sleep(300);
      return { shown, byWord };
    } finally { f = prev; } })();
    const listed = await insertExisting(secondFrame, "3. Logic", "pipe inspection", "drawio");
    const vb = await waitFor(async () => (await visualBlocks(secondFrame)).find((b) => b.id === made.id && b.loaded), 20000);
    const t = (await doc(SECOND)).text;
    await snap("reused-second-document");
    rec("D5 the library lists the draw.io diagram with its format badge; the format filter shows only draw.io; \"visual\" finds it",
        all.shown.length > 0 && all.shown.every((x) => x === "drawio-svg") && all.byWord.includes(made.id) &&
        listed.length === 1 && listed[0].id === made.id && listed[0].badge === "draw.io", { all, listed });
    rec("D5b reuse places a reference (marker with the ID and an image link to the one source); no file is copied",
        !!vb && t.includes(`<!-- diagram:start ${made.id} `) && t.includes(`](diagrams/${path.basename(made.path)})`) &&
        JSON.stringify(fs.readdirSync(path.dirname(src)).sort()) === JSON.stringify(files), { files: fs.readdirSync(path.dirname(src)) });
    await app.host("save", { path: SECOND }); await app.host("save", { path: FEATURE }); await sleep(800);
  });

  await step("D6 a concurrent external change of the .drawio.svg re-renders every open view", async () => {
    const v1 = vOf(((await visualBlocks(f)).find((b) => b.id === made.id) || {}).src), v2 = vOf(((await visualBlocks(secondFrame)).find((b) => b.id === made.id) || {}).src);
    const text = fs.readFileSync(src, "utf8");
    fs.writeFileSync(src, text.replace(/Record defect/g, "Record defect (external)"));    // only the image part: the graph keeps its identity
    const t = Math.floor(fs.statSync(src).mtimeMs);
    const both = await waitFor(async () => {
      const a = (await visualBlocks(f)).find((b) => b.id === made.id), b = (await visualBlocks(secondFrame)).find((x) => x.id === made.id);
      return a && b && vOf(a.src) === String(t) && vOf(b.src) === String(t) && a.loaded && b.loaded ? { a: vOf(a.src), b: vOf(b.src) } : null;
    }, 15000);
    await snap("external-change");
    rec("D6 both open Feature Designer views re-render the changed file (new ?v= in each)", !!both && v1 !== String(t) && v2 !== String(t), { before: [v1, v2], after: both, mtime: t });
    fs.writeFileSync(src, text);                                                             // back to the draw.io save
    await sleep(1200);
  });

  await step("D7 rename the .drawio.svg in VS Code: the prompt, the registry follows, the images still render", async () => {
    await closeAllSaved(); await sleep(600);
    for (const p of [FEATURE, SECOND]) await app.host("openWith", { path: p, viewType: "featureDesigner.editor", column: p === FEATURE ? 1 : 2 });
    f = await designerFor(FEATURE); secondFrame = await designerFor(SECOND);
    const to = made.path.replace(/pipe-inspection-flow\.drawio\.svg$/, "pipe-inspection-overview.drawio.svg");
    const renamed = await app.host("rename", { pairs: [[made.path, to]] });
    const prompt = await waitFor(() => dialogText(), 20000);
    await snap("rename-prompt");
    await dialogButton("Update the registry");
    const reg = await waitFor(async () => (registryText().includes(`path: ${to}`) ? registryText() : null), 20000);
    const shown = await waitFor(async () => {
      const a = (await visualBlocks(f)).find((b) => b.id === made.id), b = (await visualBlocks(secondFrame)).find((x) => x.id === made.id);
      return a && b && a.loaded && b.loaded && a.src.includes("pipe-inspection-overview") && b.src.includes("pipe-inspection-overview") ? { a, b } : null;
    }, 25000);
    await snap("after-rename");
    rec("D7 the rename prompt names the .drawio.svg source (nothing preselected: Not now first)",
        renamed === true && !!prompt && prompt.includes(made.id) && prompt.includes(path.basename(to)), (prompt || "").split("\n").slice(0, 6));
    rec("D7b Update the registry: only the path changes (format drawio-svg, ID kept), and both views show the image from the new path",
        !!reg && !reg.includes(`path: ${made.path}`) && !!shown && designer("resolve", { diagram_id: made.id }).format === "drawio-svg", shown ? { a: shown.a.src, b: shown.b.src } : "not re-rendered");
    made.path = to; src = abs(to);
  });

  let invalidId = "", unsafeId = "";
  await step("D8 placeholders: missing, invalid and unsafe files; Edit Diagram opens nothing for them", async () => {
    const mk = (title) => JSON.parse(design("new", "diagram", "--feature", "FD-0001", "--title", title, "--category", "other", "--format", "drawio-svg", "--json"));
    const inv = mk("Broken file"), uns = mk("Unsafe file");
    invalidId = inv.diagram_id; unsafeId = uns.diagram_id;
    for (const id of [invalidId, unsafeId]) await insertExisting(f, "6. Acceptance", id);
    await waitFor(async () => (await visualBlocks(f)).filter((b) => [invalidId, unsafeId].includes(b.id) && b.loaded).length === 2, 20000);
    fs.writeFileSync(abs(inv.path), '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>');   // no draw.io graph (E10)
    const good = fs.readFileSync(abs(uns.path), "utf8");
    fs.writeFileSync(abs(uns.path), good.replace(/<\/svg>\s*$/, '<script>window.top.postMessage("x","*")</script></svg>'));         // unsafe content, identity intact
    const moved = abs(made.path) + ".away";
    fs.renameSync(abs(made.path), moved);                                                    // the source missing (E7)
    const states = await waitFor(async () => {
      const v = await visualBlocks(f);
      const g = (id) => v.find((b) => b.id === id) || {};
      return g(invalidId).placeholder === "invalid" && g(unsafeId).placeholder === "unsafe" && (g(made.id).state === "missing" || g(made.id).placeholder === "missing")
        ? { invalid: g(invalidId), unsafe: g(unsafeId), missing: g(made.id) } : null;
    }, 20000);
    await snap("placeholders");
    rec("D8 placeholders instead of images: invalid (E10), unsafe (script) and missing source (E7); no <img> for any",
        !!states && !states.invalid.src && !states.unsafe.src && !states.missing.src, states ? { invalid: states.invalid.placeholderText, unsafe: states.unsafe.placeholderText, missing: states.missing.warn || states.missing.placeholderText } : await visualBlocks(f));
    await clearToasts();
    const tabs0 = (await tabs()).length;
    let msg = "";
    for (const id of [unsafeId, invalidId]) { msg += `${await editSays(f, id)}\n`; await sleep(800); }
    rec("D8b Edit Diagram on the unsafe and the invalid file: a clear message and nothing opened",
        (await tabs()).length === tabs0 && !(await drawioTabs()).length && /not allowed in a diagram image/.test(msg) && /not a valid draw\.io diagram/.test(msg), msg.split("\n").slice(0, 6));
    fs.renameSync(moved, abs(made.path));
    fs.writeFileSync(abs(uns.path), good);
    await waitFor(async () => (await visualBlocks(f)).find((b) => b.id === made.id && b.loaded), 20000);
  });

  await step("D9 Retire from the block: the references are listed, confirmed in a modal; both formats", async () => {
    await insertExisting(f, "4. Dependencies", MERMAID);                                    // a Mermaid diagram referenced here too
    await app.host("save", { path: FEATURE }); await sleep(800);
    for (const [id, fmt] of [[unsafeId, "draw.io"], [MERMAID, "Mermaid"]]) {
      const btn = f.locator(`.gen.dg[data-diagram="${id}"] .retire-diagram`).first();
      await btn.scrollIntoViewIfNeeded(); await btn.click();
      const text = await waitFor(() => dialogText(), 15000);
      await snap(`retire-modal-${id}`);
      if (fmt === "Mermaid") { await dialogButton("Cancel"); await sleep(600); }
      const cancelled = fmt === "Mermaid" && /status: active/.test(registryText().split(`diagram_id: ${id}`)[1].split("diagram_id:")[0]);
      if (fmt === "Mermaid") { await btn.click(); await waitFor(() => dialogText(), 15000); }
      await dialogButton("Retire");
      const done = await waitFor(async () => /status: retired/.test(registryText().split(`diagram_id: ${id}`)[1].split("diagram_id:")[0]), 20000);
      const block = await waitFor(async () => (await visualBlocks(f)).find((b) => b.id === id && b.state === "retired"), 20000);
      rec(`D9 Retire (${fmt}): the modal lists the referencing document, Retire retires it (registry only), the block shows the retired notice`,
          !!text && text.includes(id) && text.includes(FEATURE) && /never issued again/.test(text) && done && !!block && /retired/i.test(block.warn) &&
          (fmt !== "Mermaid" || cancelled), { modal: (text || "").split("\n").slice(0, 5), cancelledFirst: fmt === "Mermaid" ? cancelled : "n/a", warn: block && block.warn });
    }
    await clearToasts();
    const tabs0 = (await tabs()).length;
    const said = await editSays(f, unsafeId); await sleep(800);
    rec("D9b Edit Diagram on a retired diagram: its message, nothing opened", (await tabs()).length === tabs0 && /retired/.test(said), said.split("\n").slice(0, 3));
  });

  await step("D10 R1: online mode is refused (offline setting false); Make New still creates the file", async () => {
    await closeAllSaved(); await sleep(500);
    await app.host("openWith", { path: FEATURE, viewType: "featureDesigner.editor", column: 1 });
    f = await designerFrame(app.page);
    await app.host("setGlobal", { section: "hediet.vscode-drawio", key: "offline", value: false });
    await clearToasts();
    await pencil(f, made.id); await sleep(1500);
    const msg = await toasts();
    const none = !(await drawioTabs()).length;
    await snap("r1-refused");
    const m = await makeNew("5. Downstream", "Online refused", "drawio-svg");
    await waitFor(async () => (await version()) > m.v, 20000);
    await sleep(1500);
    const created = /designs\/features\/diagrams\/road-pipe-intersections_system-architecture_online-refused\.drawio\.svg/.test(m.file) &&
                    fs.existsSync(abs("designs/features/diagrams/road-pipe-intersections_system-architecture_online-refused.drawio.svg"));
    rec("D10 offline false: Edit Diagram opens nothing and shows the exact setting to fix", none && /online mode/.test(msg) && msg.includes('"hediet.vscode-drawio.offline": true'), msg.split("\n").slice(0, 4));
    rec("D10b offline false: Make New still creates and places the diagram; only opening is refused", created && !(await drawioTabs()).length, m.file);
    await app.host("setGlobal", { section: "hediet.vscode-drawio", key: "offline", value: true });
    await sleep(500);
  });

  await step("D11 V4: another draw.io version gets a warning once per session, never a refusal", async () => {
    await app.host("designerCall", { fn: "fakeDrawioVersion", args: ["1.20.0"] });
    await pencil(f, made.id);
    const t1 = await waitFor(() => dialogText(), 15000);
    await snap("version-warning");
    await dialogButton("Cancel"); await sleep(800);
    const none = !(await drawioTabs()).length;
    await pencil(f, made.id);
    await waitFor(() => dialogText(), 15000);
    await dialogButton("Open anyway");
    const opened = await waitFor(async () => (await drawioTabs())[0], 20000);
    await closeAllSaved(); await sleep(500);
    await app.host("openWith", { path: FEATURE, viewType: "featureDesigner.editor", column: 1 });
    f = await designerFrame(app.page);
    await waitFor(async () => (await visualBlocks(f)).find((b) => b.id === made.id), 15000);
    await pencil(f, made.id);
    const again = await waitFor(async () => (await drawioTabs())[0], 20000);
    const asked = !(await noDialog());
    rec("D11 the warning names both versions; Cancel opens nothing; Open anyway opens; not asked again for that version",
        !!t1 && t1.includes("Reviewed with 1.19.261106065; you have 1.20.0") && none && !!opened && !!again && !asked, (t1 || "").split("\n").slice(0, 3));
    await app.host("designerCall", { fn: "fakeDrawioVersion", args: [""] });
  });

  await step("D12 network: draw.io and Feature Designer made no non-local request", async () => {
    const net = app.net;
    const webviews = net.filter((r) => /vscode-webview|vscode-cdn|vscode-resource/.test(r.frame));
    const nonlocal = webviews.filter((r) => NONLOCAL(r.url));
    const everything = net.filter((r) => NONLOCAL(r.url));
    fs.writeFileSync(path.join(EV, "network.json"), JSON.stringify({ total: net.length, webviewRequests: webviews.length, nonLocalFromWebviews: nonlocal,
                                                                    nonLocalAnyFrame: everything, sample: net.slice(0, 50) }, null, 1));
    rec("D12 zero non-local requests from the draw.io and Feature Designer webviews (CDP, every frame recorded)", webviews.length > 0 && nonlocal.length === 0,
        { webviewRequests: webviews.length, nonLocal: [...new Set(nonlocal.map((r) => r.url))].slice(0, 5), anyFrameNonLocal: [...new Set(everything.map((r) => r.url))].slice(0, 5) });
  });

  await saveLog("session-1");
  await close(app);

  // ---------------------------------------------------------------- a second session without draw.io
  app = await launch({ trust: false, markSharp: false, drawio: false });
  await app.host("setGlobal", { section: "featureDesigner", key: "pythonPath", value: PY });
  await step("D13 draw.io not installed: a clear message with the toolchain command; nothing opened", async () => {
    await app.host("openWith", { path: FEATURE, viewType: "featureDesigner.editor", column: 1 });
    f = await designerFrame(app.page);
    const vb = await waitFor(async () => (await visualBlocks(f)).find((b) => b.id === made.id && b.loaded), 20000);
    await clearToasts();
    const tabs0 = (await tabs()).length;
    await pencil(f, made.id); await sleep(1500);
    const msg = await toasts();
    await snap("drawio-missing");
    rec("D13 without draw.io the image still renders; Edit Diagram says how to install it (bootstrap.py --drawio) and opens nothing",
        !!vb && (await tabs()).length === tabs0 && /is not installed/.test(msg) && /bootstrap\.py --drawio/.test(msg), msg.split("\n").slice(0, 4));
  });
  await saveLog("session-2");
  await close(app);

  fs.writeFileSync(path.join(EV, "drawio-e2e-results.json"), JSON.stringify(results, null, 2));
  if (process.env.FD_DRAWIO_EVIDENCE) fs.cpSync(EV, process.env.FD_DRAWIO_EVIDENCE, { recursive: true });
  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length} of ${results.length} checks passed`);
  process.exit(failed.length ? 1 : 0);
})().catch(async (e) => {
  console.error(e);
  try { fs.writeFileSync(path.join(EV, "drawio-e2e-results.json"), JSON.stringify(results, null, 2)); } catch { /* */ }
  try { await saveLog("crash"); } catch { /* */ }
  try { await close(app); } catch { /* */ }
  if (process.env.FD_DRAWIO_EVIDENCE) try { fs.cpSync(EV, process.env.FD_DRAWIO_EVIDENCE, { recursive: true }); } catch { /* */ }
  process.exit(1);
});

async function saveLog(name) {
  if (!app) return;
  // Feature Designer's output channel, as VS Code logs it (exthost output logs of the run's profile)
  const logs = path.join(RUN, "user", "logs");
  const found = [];
  const walk = (dir) => { for (const n of fs.existsSync(dir) ? fs.readdirSync(dir) : []) { const p = path.join(dir, n); if (fs.statSync(p).isDirectory()) walk(p); else if (/Feature Designer/.test(n)) found.push(p); } };
  walk(logs);
  for (const p of found) fs.copyFileSync(p, path.join(EV, `${name}-${path.basename(p)}`));
}
