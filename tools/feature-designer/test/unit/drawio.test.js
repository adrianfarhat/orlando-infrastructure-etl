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
