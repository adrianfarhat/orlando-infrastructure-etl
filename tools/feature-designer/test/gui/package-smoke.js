// Packaged smoke test (T-97 release): Feature Designer as a user installs it. The VSIX is built by toolchain/package.py
// and installed with the VS Code test build's own command line (--install-extension) into a throw-away profile, with the
// pinned draw.io (toolchain/drawio.py) and, when present, a read-only copy of Mark Sharp 1.13.0. VS Code then starts
// NORMALLY (no extension-development mode) on a throw-away copy of the repository. The test helper is packaged and
// installed the same way (it answers only when FD_TEST_CMD_DIR is set). Evidence: test/gui/.run/evidence-package/
// (FD_SMOKE_EVIDENCE copies it elsewhere too).
//
//   FD_DRAWIO_VSIX=<pinned vsix> FD_GUI_PORT=9397 FEATURE_DESIGNER_TEST_PYTHON=<python> node test/gui/package-smoke.js
"use strict";
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");
const { RUN, WS, PY, CODE, HELPER, MARK_SHARP, fixture, launch, close, designerFrame, sleep } = require("./vscode");
const { EXT } = require("../unit/helpers");

const FEATURE = "designs/features/road-pipe-intersections.md";
const VIEW = "custom:hediet.vscode-drawio-text";
const FD_ID = "orlando-infrastructure.feature-designer";
const HELPER_ID = "orlando-infrastructure-tests.feature-designer-test-helper";
const DRAWIO_ID = "hediet.vscode-drawio";
const MS_ID = "jonathan-yeung.mark-sharp";
const EV = path.join(RUN, "evidence-package");
const PKG = path.join(require("os").tmpdir(), `fd-package-smoke-${process.env.FD_GUI_PORT || "9341"}`);   // package.py refuses any folder in the repository
const results = [];
let app, f, shot = 0;

function rec(name, ok, detail) {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail === undefined ? "" : ` — ${typeof detail === "string" ? detail : JSON.stringify(detail)}`}`.slice(0, 900));
}
async function snap(name) { await app.page.screenshot({ path: path.join(EV, `${String(++shot).padStart(2, "0")}-${name}.png`) }).catch(() => {}); }
async function step(name, fn) {
  try { await fn(); } catch (e) {
    rec(name, false, String(e.stack || e.message || e).split("\n").slice(0, 3).join(" | "));
    await snap(`FAILED-${name.replace(/[^a-z0-9]+/gi, "-")}`); await app.page.keyboard.press("Escape").catch(() => {});
  }
}
async function waitFor(fn, ms = 15000, every = 200) { const t0 = Date.now(); while (Date.now() - t0 < ms) { const v = await fn().catch(() => null); if (v) return v; await sleep(every); } return null; }
const version = () => f.evaluate(() => window.FD_DEBUG.state.version);
const center = (b) => ({ x: b.x + b.width / 2, y: b.y + b.height / 2 });
const blockSel = (i) => `#doc > .block >> nth=${i}`;
async function box(sel) {
  for (let i = 0; ; i++) {
    try { const l = f.locator(sel).first(); await l.scrollIntoViewIfNeeded(); await sleep(100); const b = await l.boundingBox(); if (b) return b; throw new Error("Element is not attached to the DOM (no box)"); }
    catch (e) { if (i >= 5 || !/not attached to the DOM/.test(String(e.message))) throw e; await sleep(300); }
  }
}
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
const drawioTabs = async () => (await app.host("tabs")).filter((t) => t.kind === VIEW);
const visual = (id) => f.evaluate((i) => { const g = document.querySelector(`.gen.dg[data-diagram="${i}"]`); const img = g && g.querySelector("img.dg-image");
  return g ? { state: g.dataset.state, src: img ? img.getAttribute("src") : "", loaded: !!(img && img.complete && img.naturalWidth > 0) } : null; }, id);
const NONLOCAL = (u) => !/^(vscode-|data:|blob:|about:|chrome|devtools:|https:\/\/[^/]*\.vscode-cdn\.net\/|https?:\/\/(127\.0\.0\.1|localhost)[:/])/.test(u);

/** The command line of the VS Code test build (bin/code.cmd runs Code.exe as Node on resources/app/out/cli.js). */
function cliJs() {
  const dir = path.dirname(CODE);
  const hit = fs.readdirSync(dir).map((n) => path.join(dir, n, "resources", "app", "out", "cli.js")).find((p) => fs.existsSync(p));
  if (!hit) throw new Error("the VS Code test build has no resources/app/out/cli.js");
  return hit;
}
function pkg(args) { return JSON.parse(execFileSync(PY, ["-B", path.join(EXT, "toolchain", "package.py"), "--out", PKG, "--json", ...args], { encoding: "utf8" })); }

/** If the profile lists its extensions (extensions.json), make sure a folder copied into it is listed too. */
function register(exts, folder, id, version) {
  const listing = path.join(exts, "extensions.json");
  if (!fs.existsSync(listing) || !fs.existsSync(path.join(exts, folder))) return false;
  const entries = JSON.parse(fs.readFileSync(listing, "utf8"));
  if (entries.some((e) => String(e.identifier && e.identifier.id).toLowerCase() === id)) return false;
  const posix = path.join(exts, folder).split(path.sep).join("/");
  entries.push({ identifier: { id }, version, location: { $mid: 1, path: `/${posix[0].toLowerCase()}${posix.slice(1)}`, scheme: "file" }, relativeLocation: folder,
                 metadata: { installedTimestamp: Date.now(), source: "vsix", pinned: true } });
  fs.writeFileSync(listing, JSON.stringify(entries));
  return true;
}

/** Build both packages and install them with VS Code's own command line into the fresh profile. */
async function prepare(prof) {
  fs.rmSync(PKG, { recursive: true, force: true });
  const fd = pkg([]), helper = pkg(["--extension-dir", HELPER]);
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(VSCODE_|ELECTRON_|CHROME_)/i.test(k)));
  env.ELECTRON_RUN_AS_NODE = "1";
  const cli = execFileSync(CODE, [cliJs(), "--install-extension", fd.path, "--install-extension", helper.path,
                                  "--extensions-dir", prof.exts, "--user-data-dir", prof.user, "--force"], { encoding: "utf8", env, timeout: 180000 });
  const registered = [register(prof.exts, "hediet.vscode-drawio-1.19.261106065", DRAWIO_ID, "1.19.261106065"),
                      register(prof.exts, path.basename(MARK_SHARP), MS_ID, "1.13.0")];
  return { fd, helper, cli, registered };
}

(async () => {
  fs.rmSync(EV, { recursive: true, force: true }); fs.mkdirSync(EV, { recursive: true });
  fixture();
  app = await launch({ trust: false, markSharp: true, drawio: true, packaged: true, prepare });
  const p = app.prepared;
  fs.writeFileSync(path.join(EV, "package.json"), JSON.stringify({ fd: p.fd, helper: p.helper, registeredAfterCli: p.registered }, null, 2));
  fs.writeFileSync(path.join(EV, "install-cli.txt"), p.cli);
  fs.writeFileSync(path.join(EV, "toolchain-install.txt"), app.drawioLog);
  fs.copyFileSync(p.fd.path, path.join(EV, path.basename(p.fd.path)));
  fs.copyFileSync(`${p.fd.path}.sha256`, path.join(EV, `${path.basename(p.fd.path)}.sha256`));
  let made = null;

  await step("P0 installed from the VSIX with VS Code's command line; normal (not extension-development) mode", async () => {
    const title = await app.page.title();
    const x = await app.host("extensions", { ids: [FD_ID, HELPER_ID, DRAWIO_ID, MS_ID] });
    const [fd, helper, dio, ms] = x.list;
    const inProfile = (e) => !!e && !e.missing && path.resolve(e.path).toLowerCase().startsWith(path.resolve(app.prof.exts).toLowerCase() + path.sep);
    rec("P0 Feature Designer 1.0.0 runs from the profile's extensions folder (installed by --install-extension), not in development mode",
        fd.version === "1.0.0" && inProfile(fd) && inProfile(helper) && !x.devMode && !/Extension Development Host/.test(title) &&
        /Extension .*feature-designer.* was successfully installed/i.test(p.cli), { fd, helper, devMode: x.devMode, title, cli: p.cli.trim().split(/\r?\n/) });
    rec("P0b the pinned draw.io (toolchain script) and Mark Sharp are installed in the same profile",
        dio.version === "1.19.261106065" && inProfile(dio) && (fs.existsSync(MARK_SHARP) ? ms.version === "1.13.0" && inProfile(ms) : true), { dio, ms });
  });

  await step("P1 Feature Designer activates on its own (workspaceContains the registry)", async () => {
    const active = await waitFor(async () => { const x = await app.host("extensions", { ids: [FD_ID] }); return x.list[0].active && x.list[0]; }, 30000);
    rec("P1 Feature Designer activated by its activation event, without any test hook", !!active, active);
    await app.host("setGlobal", { section: "featureDesigner", key: "pythonPath", value: PY });
  });

  await step("P2 a feature document opens in Feature Designer and renders its Mermaid block", async () => {
    await app.host("openWith", { path: FEATURE, viewType: "featureDesigner.editor", column: 1 });
    f = await designerFrame(app.page);
    if (!f) throw new Error("Feature Designer did not open");
    const svgs = await waitFor(() => f.evaluate(() => document.querySelectorAll(".mermaid-out svg").length || null), 30000);
    await snap("feature-designer-mermaid");
    rec("P2 the packaged webview loads (markdown-it, DOMPurify, Mermaid from the VSIX) and draws the Mermaid diagram", svgs >= 1, { svgs });
  });

  await step("P3 Make New → draw.io creates a diagram, opens it in draw.io and renders its image block", async () => {
    const b = await waitFor(() => blockAfter("3. Logic"), 20000);
    await placeMenu(b.idx, "Make New Diagram");
    await f.waitForSelector(".make-new", { timeout: 15000 });
    await f.locator(".dg-name").fill("Packaged flow");
    await f.locator('.dg-formats input[value="drawio-svg"]').check();
    const file = await waitFor(() => f.evaluate(() => { const e = document.querySelector(".dg-file"); return e && /\.drawio\.svg$/.test(e.textContent) ? e.textContent : ""; }), 15000);
    const v = await version();
    await f.locator(".dlg button.primary").click();
    await waitFor(async () => (await version()) > v, 20000);
    const text = (await app.host("doc", { path: FEATURE })).text;
    const id = (/<!-- diagram:start (FD-0001-D\d+) sha256:/.exec(text) || [])[1];
    made = { id, path: file ? file.replace(/^File: /, "") : "" };
    const tab = await waitFor(async () => (await drawioTabs())[0], 30000);
    const vb = await waitFor(async () => { const x = await visual(id); return x && x.loaded && x; }, 20000);
    await snap("make-new-drawio");
    rec("P3 Make New draw.io: the .drawio.svg is created and placed, draw.io opens it beside the view, the block shows its image",
        !!id && fs.existsSync(path.join(WS, ...made.path.split("/"))) && !!tab && tab.group === 2 && !!vb && /\.drawio\.svg\?v=\d+$/.test(vb.src), { made, tab, vb });
  });

  await step("P4 Edit Diagram reopens the source in draw.io", async () => {
    await app.host("save", { path: FEATURE });
    await app.host("command", { id: "workbench.action.files.saveAll" }); await sleep(800);
    await app.host("closeAll"); await sleep(800);
    await app.host("openWith", { path: FEATURE, viewType: "featureDesigner.editor", column: 1 });
    f = await designerFrame(app.page);
    await waitFor(async () => { const x = await visual(made.id); return x && x.loaded; }, 20000);
    const l = f.locator(`.gen.dg[data-diagram="${made.id}"] .edit-diagram`).first();
    await l.scrollIntoViewIfNeeded(); await l.click();
    const tab = await waitFor(async () => (await drawioTabs())[0], 20000);
    const dio = await waitFor(async () => { for (const fr of app.page.frames()) if (await fr.evaluate(() => typeof window.mxGraph === "function" && !!document.querySelector(".geDiagramContainer")).catch(() => false)) return true; return null; }, 30000);
    await snap("edit-diagram");
    rec("P4 the pencil opens the authoritative .drawio.svg in the real draw.io editor", !!tab && !!dio && tab.label === path.basename(made.path), { tab, editorLoaded: !!dio });
  });

  await step("P5 network: zero non-local requests from the webviews", async () => {
    const web = app.net.filter((r) => /vscode-webview|vscode-cdn|vscode-resource/.test(r.frame));
    const nonlocal = web.filter((r) => NONLOCAL(r.url)), workbench = app.net.filter((r) => NONLOCAL(r.url) && !web.includes(r));
    fs.writeFileSync(path.join(EV, "network.json"), JSON.stringify({ total: app.net.length, webviewRequests: web.length, nonLocalFromWebviews: nonlocal,
                                                                    workbenchNonLocal_environmentNote: workbench }, null, 1));
    rec("P5 the Feature Designer and draw.io webviews made no non-local request (the workbench's own requests are recorded separately)",
        web.length > 0 && nonlocal.length === 0, { webviewRequests: web.length, nonLocal: nonlocal.map((r) => r.url).slice(0, 5), workbench: [...new Set(workbench.map((r) => r.url))] });
  });

  await close(app);
  fs.writeFileSync(path.join(EV, "package-smoke-results.json"), JSON.stringify(results, null, 2));
  if (process.env.FD_SMOKE_EVIDENCE) fs.cpSync(EV, process.env.FD_SMOKE_EVIDENCE, { recursive: true });
  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length} of ${results.length} checks passed`);
  process.exit(failed.length ? 1 : 0);
})().catch(async (e) => {
  console.error(e);
  try { fs.writeFileSync(path.join(EV, "package-smoke-results.json"), JSON.stringify(results, null, 2)); } catch { /* */ }
  try { await close(app); } catch { /* */ }
  if (process.env.FD_SMOKE_EVIDENCE) try { fs.cpSync(EV, process.env.FD_SMOKE_EVIDENCE, { recursive: true }); } catch { /* */ }
  process.exit(1);
});
