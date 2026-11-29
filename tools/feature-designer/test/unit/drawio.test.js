"use strict";
// Visual diagrams (T-97 lane C2): format routing, the draw.io availability rules (R1, V4), placeholders, image
// addresses, the webview's CSP and resource roots, and Retire's reference listing (7.6, R3). Pure; no VS Code.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const D = require("../../src/drawio");
const W = require("../../src/webview");
const C = require("../../media/core");
const sync = require("../../src/sync");
const { EXT } = require("./helpers");

test("the pinned extension, its editor and its setting are the reviewed ones (diagram library 10)", () => {
  assert.equal(D.EXTENSION_ID, "hediet.vscode-drawio");
  assert.equal(D.PINNED_VERSION, "1.19.261106065");
  assert.equal(D.VIEW_TYPE, "hediet.vscode-drawio-text");          // the VSIX's custom editor for *.drawio.svg (checked by the toolchain)
  assert.equal(D.OFFLINE_SETTING, "hediet.vscode-drawio.offline");
  assert.match(D.SETUP_COMMAND, /toolchain\\bootstrap\.py --drawio$/);
});

test("format routing: a .drawio.svg opens in draw.io, a Mermaid source in the text editor, architecture as before", () => {
  assert.equal(D.editorFor({ format: "drawio-svg", editor: "drawio", path: "designs/features/diagrams/a.drawio.svg" }), "drawio");
  assert.equal(D.editorFor({ format: "drawio-svg", editor: "text", path: "designs/features/diagrams/a.drawio.svg" }), "drawio");  // older tooling: by format
  assert.equal(D.editorFor({ format: "mermaid-md", editor: "text", path: "designs/features/diagrams/a.md" }), "text");
  assert.equal(D.editorFor({ format: "mermaid-embedded", editor: "architecture-docs", path: "docs/architecture/x.md" }), "architecture-docs");
  assert.equal(D.editorFor({ format: "mermaid-md", editor: "architecture-docs", path: "docs/architecture/diagrams/x.md" }), "architecture-docs");
  assert.equal(D.editorFor(null), "text");
  assert.ok(D.isDrawioPath("a/B.DRAWIO.SVG") && !D.isDrawioPath("a.svg") && !D.isDrawioPath("a.drawio") && !D.isDrawioPath(7));
});

test("Make New offers Mermaid and draw.io; DBML is shown as later and cannot be chosen (7.2)", () => {
  assert.deepEqual(D.MAKE_NEW_FORMATS.map((f) => [f.value, f.enabled]), [["mermaid-md", true], ["drawio-svg", true], ["dbml", false]]);
  assert.deepEqual(D.MAKE_NEW_VALUES, ["mermaid-md", "drawio-svg"]);
  assert.match(D.MAKE_NEW_FORMATS[2].label, /later/);
});

test("availability: missing extension, online mode (R1) and other versions (V4)", () => {
  const missing = D.availability({ extension: null, offline: undefined });
  assert.deepEqual([missing.ok, missing.problem], [false, "missing"]);
  assert.match(missing.message, /not installed/); assert.match(missing.message, /bootstrap\.py --drawio/); assert.match(missing.message, /never installs/);
  for (const offline of [false, undefined, null, "true", 1]) {             // only the boolean true is offline
    const a = D.availability({ extension: { version: D.PINNED_VERSION }, offline });
    assert.deepEqual([a.ok, a.problem], [false, "online"], String(offline));
    assert.match(a.message, /"hediet\.vscode-drawio\.offline": true/);    // the exact fix
    assert.match(a.message, /diagrams\.net/); assert.match(a.message, /Nothing was opened/);
  }
  assert.deepEqual(D.availability({ extension: { version: D.PINNED_VERSION }, offline: true }), { ok: true, problem: "", warn: "", message: "" });
  const other = D.availability({ extension: { version: "1.20.0" }, offline: true });
  assert.deepEqual([other.ok, other.warn], [true, "1.20.0"]);              // a warning, never a refusal
  assert.equal(D.availability({ extension: { version: "" }, offline: true }).warn, "unknown");
  assert.equal(D.versionMessage("1.20.0"), "Reviewed with 1.19.261106065; you have 1.20.0. Layout and metadata preservation were verified only for the reviewed version.");
});

test("the version warning is asked once per session and version; Cancel asks again", () => {
  const w = new D.VersionWarnings();
  assert.equal(w.needs(""), "open");                    // the pinned version: nothing to ask
  assert.equal(w.needs("1.20.0"), "ask");
  assert.equal(w.answer("1.20.0", false), false);
  assert.equal(w.needs("1.20.0"), "ask");               // cancelled: asked again
  assert.equal(w.answer("1.20.0", true), true);
  assert.equal(w.needs("1.20.0"), "open");              // accepted: not again this session
  assert.equal(w.needs("1.21.0"), "ask");               // another version: asked
});

test("open problems: retired, unresolvable, missing, invalid, unsafe, wrong identity; nothing opened for any", () => {
  const ok = { id: "FD-0001-D2", path: "designs/features/diagrams/a.drawio.svg", status: "active", problem: "" };
  assert.equal(D.openProblem(ok, null), "");                                 // the tooling has no drawio op: resolve only
  assert.equal(D.openProblem(ok, { exists: true, valid: true, safe: true, unsafe: [], graph_problems: [], identity_problems: [] }), "");
  assert.equal(D.openProblem({ ...ok, status: "retired", retired: "2026-11-28" }, null), "it was retired on 2026-11-28 (E11)");
  assert.equal(D.openProblem({ ...ok, problem: "cannot be found (E7)" }, null), "it cannot be found (E7)");
  assert.equal(D.openProblem(null, null), "it cannot be resolved");
  assert.match(D.openProblem(ok, { exists: false }), /does not exist \(E7\)/);
  assert.match(D.openProblem(ok, { exists: true, safe: false, unsafe: ["a <script> element"] }), /not allowed.*<script>.*never removed/);
  assert.match(D.openProblem(ok, { exists: true, valid: false, graph_problems: ["has 2 pages"] }), /not a valid draw\.io diagram \(has 2 pages\) \(E10\)/);
  assert.match(D.openProblem(ok, { exists: true, valid: true, safe: true, identity_problems: ["holds FD-0001-D4 (E3)"] }), /identity.*E3/);
  assert.equal(D.openProblem(ok, { exists: true, problem: "is not valid XML" }), "its source designs/features/diagrams/a.drawio.svg is not a valid draw.io diagram (it is not valid XML) (E10)");
  assert.match(D.openProblem(ok, { exists: true, problem: "has no embedded draw.io graph (E10)" }), /\(it has no embedded draw\.io graph \(E10\)\)$/);
});

test("placeholder states of a visual block", () => {
  assert.equal(D.visualState(null), "");
  assert.equal(D.visualState({ exists: true, valid: true, safe: true, unsafe: [], graph_problems: [] }), "");
  assert.equal(D.visualState({ exists: false }), "missing");
  assert.equal(D.visualState({ exists: true, safe: false }), "unsafe");
  assert.equal(D.visualState({ exists: true, unsafe: ["x"], valid: false }), "unsafe");        // unsafe is reported first
  assert.equal(D.visualState({ exists: true, valid: false }), "invalid");
  assert.equal(D.visualState({ exists: true, graph_problems: ["transparent background"] }), "invalid");
});

test("image addresses carry ?v=<mtime> (whole milliseconds), and only designs/**.drawio.svg is shown", () => {
  const u = "https://file+.vscode-resource.vscode-cdn.net/c%3A/r/designs/features/diagrams/a.drawio.svg";
  assert.equal(D.versioned(u, 1795255305822.4), `${u}?v=1795255305822`);
  assert.equal(D.versioned(`${u}?x=1`, 5), `${u}?x=1&v=5`);
  assert.equal(D.versioned({ toString: () => u }, "7"), `${u}?v=7`);
  assert.ok(D.inImageRoot("designs/features/diagrams/a.drawio.svg"));
  for (const bad of ["docs/architecture/diagrams/a.drawio.svg", "designs/../x.drawio.svg", "designs/features/a.md", "designs//a.drawio.svg",
                     "designs\\features\\a.drawio.svg", "designs/features/C:a.drawio.svg", "", null])
    assert.ok(!D.inImageRoot(bad), String(bad));
});

test("the view's CSP is unchanged: images only from the webview origin and data:, no network, nonce scripts only", () => {
  const csp = W.contentSecurityPolicy("https://*.vscode-cdn.net", "N0nce");
  const parts = Object.fromEntries(csp.split("; ").map((p) => { const [k, ...v] = p.split(" "); return [k, v.join(" ")]; }));
  assert.deepEqual(parts, { "default-src": "'none'", "img-src": "https://*.vscode-cdn.net data:", "style-src": "https://*.vscode-cdn.net 'unsafe-inline'",
                            "font-src": "https://*.vscode-cdn.net", "script-src": "'nonce-N0nce'", "base-uri": "'none'", "form-action": "'none'" });
  assert.ok(!/unsafe-eval|https?:\/\/(?!\*\.vscode-cdn)|frame-src|connect-src/.test(csp));
});

test("resource roots: the extension's media and libraries, and of the repository only designs/", () => {
  const ext = path.join("C:", "x", "feature-designer"), repo = path.join("C:", "repo");
  const roots = W.resourceRoots(ext, repo);
  assert.deepEqual(roots, [path.join(ext, "media"), ...["markdown-it", "dompurify", "mermaid"].map((m) => path.join(ext, "node_modules", m, "dist")),
                           path.join(repo, "designs")]);
  assert.equal(roots.filter((r) => r.startsWith(repo)).length, 1);
  assert.equal(W.resourceRoots(ext, null).length, 4);                    // not a repository: no images at all
});

test("the extension's html() uses the shared CSP (so the test above covers what the view gets)", () => {
  const src = fs.readFileSync(path.join(EXT, "src", "extension.js"), "utf8");
  assert.match(src, /const csp = webviewRules\.contentSecurityPolicy\(webview\.cspSource, nonce\)/);
  assert.match(src, /webviewRules\.resourceRoots\(ext\.fsPath, repo\)/);
  assert.ok(!/innerHTML\s*=.*\.svg/.test(fs.readFileSync(path.join(EXT, "media", "designer.js"), "utf8")));   // never inline SVG files
});

test("Retire: references grouped and listed in the confirmation; nothing hidden", () => {
  const refs = ["designs/features/a.md line 40: diagram block FD-0001-D2", "designs/features/b.md line 7: diagram block FD-0001-D2",
                "designs/diagrams/registry.yml: FD-0001-D5 was created from it", "designs/features/c.md line 3 links designs/features/diagrams/x.drawio.svg directly (E13)"];
  const g = D.referenceGroups(refs);
  assert.deepEqual([g.blocks.length, g.created.length, g.other.length, g.total], [2, 1, 1, 4]);
  const m = D.retireModel({ id: "FD-0001-D2", title: "Pipe flow", format: "drawio-svg", refs });
  assert.equal(m.message, 'Retire draw.io diagram FD-0001-D2 "Pipe flow"? It is referenced 4 times.');
  for (const r of refs) assert.ok(m.detail.includes(r), r);
  assert.match(m.detail, /never issued again/); assert.match(m.detail, /not deleted/); assert.match(m.detail, /E11/);
  assert.equal(m.confirm, "Retire");
  const none = D.retireModel({ id: "FD-0001-D3", title: "", format: "mermaid-md", refs: [] });
  assert.equal(none.message, "Retire diagram FD-0001-D3? It is referenced 0 times.");
  assert.match(none.detail, /No document references it/);
  assert.equal(D.retireModel({ id: "X", refs: [refs[0]] }).message, "Retire diagram X? It is referenced 1 time.");
});

test("Retire: the references from the tooling's text output (before --json)", () => {
  const listed = "FD-0001-D2 (Pipe flow) is referenced 2 time(s):\n  designs/features/a.md line 40: diagram block FD-0001-D2\n" +
                 "  designs/diagrams/registry.yml: FD-0001-D5 was created from it\nnothing was changed: repeat with --confirm to retire it\n";
  assert.deepEqual(D.parseRetireText(listed), ["designs/features/a.md line 40: diagram block FD-0001-D2", "designs/diagrams/registry.yml: FD-0001-D5 was created from it"]);
  assert.deepEqual(D.parseRetireText("FD-0001-D2 (x) is referenced 0 time(s):\r\nnothing was changed\r\n"), []);
  assert.equal(D.parseRetireText("something else"), null);
  assert.equal(D.formatLabel("drawio-svg"), "draw.io"); assert.equal(D.formatLabel("mermaid-md"), "Mermaid");
});

test("library: format badges, search words and the format filter (7.1)", () => {
  assert.deepEqual(C.formatBadge("drawio-svg"), { text: "draw.io", cls: "fmt-drawio", words: "draw.io drawio visual svg" });
  assert.equal(C.formatBadge("mermaid-md").text, "Mermaid");
  assert.equal(C.formatBadge(undefined).text, "Mermaid");
  assert.equal(C.formatBadge("mermaid-embedded").text, "Mermaid (embedded)");
  assert.ok(C.formatMatches("drawio-svg", "drawio") && !C.formatMatches("mermaid-md", "drawio"));
  assert.ok(C.formatMatches("mermaid-md", "mermaid") && C.formatMatches("mermaid-embedded", "mermaid") && !C.formatMatches("drawio-svg", "mermaid"));
  assert.ok(C.formatMatches("drawio-svg", "all") && C.formatMatches("mermaid-md", undefined));
});

test("a visual block's caption without its image link (the image comes from the source, 6.7)", () => {
  const cap = "**🔷 Proposed: [Pipe \\] flow](diagrams/a.drawio.svg)** · `FD-0001-D2` · generated image link; edit the diagram in draw.io, not this block";
  assert.deepEqual(C.visualCaption([cap, "![Pipe \\] flow](diagrams/a.drawio.svg)"]), [cap]);
  assert.deepEqual(C.visualCaption([cap, "![Pipe flow](diagrams/my%20a.drawio.svg)  "]), [cap]);
  assert.deepEqual(C.visualCaption([cap]), [cap]);                          // nothing removed that is not an image link
  assert.deepEqual(C.visualCaption(["a", "![x](y) trailing text"]), ["a", "![x](y) trailing text"]);
  assert.deepEqual(C.visualCaption(undefined), []);
});

test("watchers: a .drawio.svg in a diagrams/ folder under designs/ is a source (7.4); never under docs/architecture/", () => {
  assert.ok(sync.isSourcePath("designs/features/diagrams/a.drawio.svg"));
  assert.ok(sync.isSourcePath("designs/features/parent/diagrams/A.DRAWIO.SVG"));
  assert.ok(!sync.isSourcePath("designs/features/a.drawio.svg"));           // not a diagrams/ folder
  assert.ok(!sync.isSourcePath("designs/features/diagrams/a.svg"));
  assert.ok(!sync.isSourcePath("docs/architecture/diagrams/a.drawio.svg"));
  assert.ok(sync.isSourcePath("docs/architecture/x.md") && sync.isSourcePath("designs/features/diagrams/a.md"));   // unchanged
  const ext = fs.readFileSync(path.join(EXT, "src", "extension.js"), "utf8"), ren = fs.readFileSync(path.join(EXT, "src", "renames.js"), "utf8");
  assert.match(ext, /"\*\*\/designs\/\*\*\/\*\.drawio\.svg"/);
  assert.match(ren, /"\*\*\/designs\/\*\*\/\*\.drawio\.svg"/);
});

test("package.json contributes the Retire command and never depends on or bundles draw.io", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(EXT, "package.json"), "utf8"));
  assert.ok(pkg.contributes.commands.some((c) => c.command === "featureDesigner.retireDiagram"));
  assert.equal(pkg.extensionDependencies, undefined);
  assert.equal(pkg.extensionPack, undefined);
  const src = fs.readdirSync(path.join(EXT, "src")).map((n) => fs.readFileSync(path.join(EXT, "src", n), "utf8")).join("\n");
  assert.ok(!/installExtension|workbench\.extensions\.(install|action\.install)|--install-extension/.test(src));   // never installs (10)
  assert.ok(!/getConfiguration\([^)]*drawio[^)]*\)\.update\(/.test(src));    // never changes draw.io's settings
});

// ------------------------------------------------------------------ C2 QA fix round (1-3)
const os = require("os");

test("QA 1: the validation cache key includes the registry's revision, so a registry change re-checks identity", () => {
  const f = { mtimeMs: 10, size: 5 }, r1 = { mtimeMs: 20, size: 7 }, r2 = { mtimeMs: 21, size: 7 };
  assert.notEqual(D.infoCacheKey("R", "designs/a.drawio.svg", f, r1), D.infoCacheKey("R", "designs/a.drawio.svg", f, r2));
  assert.notEqual(D.infoCacheKey("R", "designs/a.drawio.svg", f, r1), D.infoCacheKey("R", "designs/a.drawio.svg", f, { ...r1, size: 8 }));
  assert.notEqual(D.infoCacheKey("R", "designs/a.drawio.svg", f, r1), D.infoCacheKey("R", "designs/a.drawio.svg", { ...f, mtimeMs: 11 }, r1));
  assert.equal(D.infoCacheKey("R", "x", null, null), "R|x|missing|registry:missing");
});

test("QA 1: answers are cached per file and registry revision; a registry change asks again", async () => {
  const stats = { "designs/features/diagrams/a.drawio.svg": { mtimeMs: 1, size: 1 }, "designs/diagrams/registry.yml": { mtimeMs: 5, size: 9 } };
  const calls = [];
  const cache = new D.InfoCache({
    ask: async (root, op, fields) => { calls.push([op, fields.diagram_id]); return { exists: true, valid: true, safe: true, identity_problems: calls.length > 1 ? ["E3"] : [] }; },
    stat: (p) => { const rel = path.relative("R", p).split(path.sep).join("/"); if (!stats[rel]) throw new Error("ENOENT"); return stats[rel]; } });
  const a = await cache.get("R", "designs/features/diagrams/a.drawio.svg");
  const b = await cache.get("R", "designs/features/diagrams/a.drawio.svg");
  assert.equal(calls.length, 1); assert.equal(a, b);
  stats["designs/diagrams/registry.yml"] = { mtimeMs: 6, size: 9 };          // the registry changed (for example a relink)
  const c = await cache.get("R", "designs/features/diagrams/a.drawio.svg");
  assert.equal(calls.length, 2); assert.deepEqual(c.identity_problems, ["E3"]);
});

test("QA 1: a refusal is never cached (no sticky invalid placeholder); other errors are thrown and not cached", async () => {
  let mode = "refuse", calls = 0;
  const cache = new D.InfoCache({
    ask: async () => { calls++; if (mode === "refuse") throw Object.assign(new Error("another diagram command is running"), { refused: true });
                       return { exists: true, valid: true, safe: true }; },
    stat: () => ({ mtimeMs: 1, size: 1 }) });
  const first = await cache.get("R", "designs/a.drawio.svg");
  assert.deepEqual([first.valid, first.transient, first.problem], [false, true, "another diagram command is running"]);
  assert.equal(D.visualState(first), "invalid");                            // shown for this render only ...
  mode = "ok";
  const second = await cache.get("R", "designs/a.drawio.svg");               // ... and asked again next time
  assert.deepEqual([calls, second.valid, D.visualState(second)], [2, true, ""]);
  let crashes = 0;
  const cache2 = new D.InfoCache({ ask: async () => { crashes++; throw new Error("the design tooling stopped"); }, stat: () => ({ mtimeMs: 1, size: 1 }) });
  await assert.rejects(cache2.get("R", "designs/a.drawio.svg"), /stopped/);
  await assert.rejects(cache2.get("R", "designs/a.drawio.svg"), /stopped/); // asked again: nothing cached
  assert.equal(crashes, 2);
  const none = new D.InfoCache({ ask: async () => { throw new Error("unknown op 'drawio' (library, ...)"); }, stat: () => null });
  assert.equal(await none.get("R", "designs/a.drawio.svg"), null);
  assert.equal(await none.get("R", "designs/a.drawio.svg"), null);           // resolve only from then on
});

test("QA 2: Edit Diagram opens only a .drawio.svg under designs/, through no link or junction", () => {
  const plain = { isSymbolicLink: () => false }, link = { isSymbolicLink: () => true };
  const ok = () => plain;
  assert.equal(D.openScopeProblem("R", "designs/features/diagrams/a.drawio.svg", ok), "");
  for (const bad of ["docs/architecture/diagrams/a.drawio.svg", "designs/../a.drawio.svg", "designs\\features\\a.drawio.svg", "designs/fea\0tures/a.drawio.svg",
                     "designs/C:/a.drawio.svg", "designs/features/a.md", ""])
    assert.match(D.openScopeProblem("R", bad, ok), /not a \.drawio\.svg under designs\//, JSON.stringify(bad));
  const viaJunction = (p) => (path.basename(p) === "diagrams" ? link : plain);
  assert.match(D.openScopeProblem("R", "designs/features/diagrams/a.drawio.svg", viaJunction), /symbolic link or junction \(diagrams\)/);
  assert.match(D.openScopeProblem("R", "designs/features/diagrams/a.drawio.svg", (p) => (p.endsWith(".svg") ? link : plain)), /symbolic link or junction/);
  assert.match(D.openScopeProblem("R", "designs/features/diagrams/a.drawio.svg", () => { throw new Error("ENOENT"); }), /does not exist \(E7\)/);
  const src = fs.readFileSync(path.join(EXT, "src", "extension.js"), "utf8");
  assert.match(src, /drawio\.openScopeProblem\(root, rel, \(p\) => fs\.lstatSync\(p\)\)/);       // the real check uses lstat
  assert.ok(src.indexOf("const late = scope();") > 0 && src.indexOf("const late = scope();") < src.indexOf('executeCommand("vscode.openWith"'));  // and runs right before opening
});

test("QA 2: a real junction on the way to the source is refused", () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "fd-scope-"));
  try {
    const real = path.join(tmp, "elsewhere"), feats = path.join(tmp, "designs", "features");
    fs.mkdirSync(real, { recursive: true }); fs.mkdirSync(feats, { recursive: true });
    fs.writeFileSync(path.join(real, "a.drawio.svg"), "<svg/>");
    fs.symlinkSync(real, path.join(feats, "diagrams"), "junction");
    assert.match(D.openScopeProblem(tmp, "designs/features/diagrams/a.drawio.svg", fs.lstatSync), /junction \(diagrams\)/);
    fs.mkdirSync(path.join(feats, "plain", "diagrams"), { recursive: true });
    fs.writeFileSync(path.join(feats, "plain", "diagrams", "b.drawio.svg"), "<svg/>");
    assert.equal(D.openScopeProblem(tmp, "designs/features/plain/diagrams/b.drawio.svg", fs.lstatSync), "");
  } finally { fs.rmSync(tmp, { recursive: true, force: true }); }
});

test("QA 3: Retire refuses architecture (document-owned) diagrams and names technical-lead's workflow", () => {
  const msg = D.retireRefusal({ id: "AD-0013", owner: { kind: "document", ref: "docs/architecture/system-architecture.md" } });
  assert.match(msg, /^AD-0013 is an architecture diagram: it is retired only through technical-lead's documentation workflow/);
  assert.match(msg, /Nothing was changed\.$/);
  assert.equal(D.retireRefusal({ id: "FD-0001-D2", owner: { kind: "feature", ref: "FD-0001" } }), "");
  assert.equal(D.retireRefusal({ id: "X", owner: null }), "");
  assert.match(fs.readFileSync(path.join(EXT, "src", "extension.js"), "utf8"), /const refusal = drawio\.retireRefusal\(r\);[^\n]*\n\s+if \(refusal\) throw refused\(refusal\);/);
});

test("QA 3: the Retire confirmation names unsaved documents that hold a block for exactly that ID", () => {
  const block = (id, fp = " sha256:0123456789abcdef") => `## 3. Logic\n\n<!-- diagram:start ${id}${fp} -->\ncap\n<!-- diagram:end -->\n`;
  const docs = [
    { rel: "designs/features/a.md", dirty: true, text: block("FD-0001-D1") },
    { rel: "designs/features/b.md", dirty: true, text: block("FD-0001-D1", "") },          // a marker without a fingerprint
    { rel: "designs/features/c.md", dirty: false, text: block("FD-0001-D1") },             // saved: the tooling lists it
    { rel: "designs/features/d.md", dirty: true, text: block("FD-0001-D10") },            // another diagram: not a prefix match
    { rel: "designs/features/e.md", dirty: true, text: "text mentioning <!-- diagram:start FD-0001-D1 --> inline" },
    { rel: "docs/architecture/x.md", dirty: true, text: block("FD-0001-D1") },             // not a feature document
  ];
  assert.deepEqual(D.unsavedReferenceLines(docs, "FD-0001-D1"),
                   ["designs/features/a.md (unsaved changes: its saved file is what is listed above)",
                    "designs/features/b.md (unsaved changes: its saved file is what is listed above)"]);
  assert.deepEqual(D.unsavedReferenceLines(docs, "FD-0001-D10"), ["designs/features/d.md (unsaved changes: its saved file is what is listed above)"]);
  assert.deepEqual(D.unsavedReferenceLines([], "FD-0001-D1"), []);
});
