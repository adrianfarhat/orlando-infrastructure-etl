// Visual diagrams (draw.io, `drawio-svg`; T-97 lane C2; diagram library sections 4, 6.7, 7.2, 7.3, 7.6, 10).
//
// Pure rules, so they can be tested without VS Code; src/extension.js applies them:
// - which editor opens a diagram (format routing, 7.3);
// - whether the draw.io extension may be opened (installed; R1 offline mode; V4 version warning, 10);
// - whether a .drawio.svg may be opened or shown (missing, retired, invalid, unsafe: placeholders, 9);
// - the webview image address of a source, with its cache-busting version (6.7);
// - the reference listing that Retire shows before its confirmation (7.6, R3).
// Feature Designer never installs, upgrades or configures the draw.io extension: it only reads its version
// and the effective `hediet.vscode-drawio.offline` setting (10).
"use strict";

const EXTENSION_ID = "hediet.vscode-drawio";
const VIEW_TYPE = "hediet.vscode-drawio-text";        // the pinned VSIX's custom editor for *.drawio.svg (its package.json)
const PINNED_VERSION = "1.19.261106065";
const OFFLINE_SECTION = "hediet.vscode-drawio";
const OFFLINE_KEY = "offline";
const OFFLINE_SETTING = `${OFFLINE_SECTION}.${OFFLINE_KEY}`;
const FORMATS = { mermaid: "mermaid-md", drawio: "drawio-svg" };
const SETUP_COMMAND = ".venv\\Scripts\\python tools\\feature-designer\\toolchain\\bootstrap.py --drawio";

/** Whether a repository path is a visual diagram source. */
const isDrawioPath = (rel) => typeof rel === "string" && rel.toLowerCase().endsWith(".drawio.svg");

/** The format choices of Make New Diagram (7.2): Mermaid and draw.io are offered; DBML is shown as "later". */
const MAKE_NEW_FORMATS = [
  { value: FORMATS.mermaid, label: "Mermaid (code-first)", hint: "a standalone Mermaid source, edited as text", enabled: true },
  { value: FORMATS.drawio, label: "draw.io (visual)", hint: "a .drawio.svg drawn in the pinned draw.io editor; the layout stays exactly as drawn", enabled: true },
  { value: "dbml", label: "DBML (later)", hint: "reserved for a later, separately approved design", enabled: false },
];
const MAKE_NEW_VALUES = MAKE_NEW_FORMATS.filter((f) => f.enabled).map((f) => f.value);

/** Which editor opens a resolved diagram (the designer `resolve` answer): "drawio" (a .drawio.svg, in the pinned draw.io),
 *  "text" (a Mermaid source at its block) or "architecture-docs" (decision B6: shown, never written from here). */
function editorFor(resolved) {
  if (!resolved) return "text";
  if (resolved.format === FORMATS.drawio || resolved.editor === "drawio" || isDrawioPath(resolved.path)) return "drawio";
  if (resolved.editor === "architecture-docs") return "architecture-docs";
  return "text";
}

const missingMessage = () =>
  `draw.io (${EXTENSION_ID} ${PINNED_VERSION}) is not installed in this VS Code profile, so the diagram was not opened. ` +
  `For the isolated Feature Designer development and test profile run: ${SETUP_COMMAND} (it installs the pinned, ` +
  "hash-verified version into that profile only; dev.py --isolated then opens it). Installing it in a normal VS Code " +
  "profile is a separate decision. Feature Designer never installs or upgrades extensions.";

const onlineMessage = (value) =>
  `draw.io is set to online mode (${OFFLINE_SETTING} is ${JSON.stringify(value === undefined ? null : value)}), so Feature ` +
  "Designer does not open it: online mode loads the editor from diagrams.net, contrary to the offline requirement (R1). " +
  `Fix: set "${OFFLINE_SETTING}": true in the user settings of this profile (Settings → search "drawio offline" → tick ` +
  "\"Offline\"), and remove any workspace setting that turns it off. Nothing was opened.";

const versionMessage = (version) =>
  `Reviewed with ${PINNED_VERSION}; you have ${version || "an unknown version"}. Layout and metadata preservation were ` +
  "verified only for the reviewed version.";

/** Whether draw.io may be opened now: {ok, problem: "missing"|"online"|"", warn: version to warn about or "", message}.
 *  `extension`: {version} or null (not installed); `offline`: the effective setting value. */
function availability({ extension, offline }) {
  if (!extension) return { ok: false, problem: "missing", warn: "", message: missingMessage() };
  if (offline !== true) return { ok: false, problem: "online", warn: "", message: onlineMessage(offline) };
  const version = extension.version || "";
  return { ok: true, problem: "", warn: version === PINNED_VERSION ? "" : (version || "unknown"), message: "" };
}

/** V4: a compatibility warning once per session and version, never a refusal. */
class VersionWarnings {
  constructor() { this.answered = new Map(); }
  /** "open" | "ask": whether to open without asking (pinned version, or this version already accepted). */
  needs(version) { return !version || this.answered.get(version) === true ? "open" : "ask"; }
  /** Record the answer; "Open anyway" is remembered for the session, Cancel asks again next time. */
  answer(version, openAnyway) { if (openAnyway) this.answered.set(version, true); return !!openAnyway; }
}

/** Why a visual source must not be opened ('' when it may), as a clause that completes "Diagram X cannot be opened: ",
 *  from the designer `resolve` answer and the optional `drawio` answer (null when that operation is not available:
 *  then only what `resolve` knows is checked). */
function openProblem(resolved, info) {
  if (!resolved) return "it cannot be resolved";
  if (resolved.status === "retired") return `it was retired${resolved.retired ? ` on ${resolved.retired}` : ""} (E11)`;
  if (resolved.problem) return `it ${resolved.problem}`;
  if (!info) return "";
  const where = info.path || resolved.path;
  if (info.exists === false) return `its source ${where} does not exist (E7)`;
  if (info.problem) return `its source ${where} is not a valid draw.io diagram (it ${info.problem.replace(/^(it |its source \S+ )/, "")})${/\(E10\)/.test(info.problem) ? "" : " (E10)"}`;
  const unsafe = info.unsafe || [];
  if (info.safe === false || unsafe.length)
    return `its source ${where} contains content that is not allowed in a diagram image (${unsafe[0] || "unsafe SVG"}); it is reported, never removed`;
  const graph = info.graph_problems || [], identity = info.identity_problems || [];
  if (info.valid === false || graph.length) return `its source ${where} is not a valid draw.io diagram (${graph[0] || "invalid"}) (E10)`;
  if (identity.length) return `its source ${where} does not hold the identity the registry records (${identity[0]})`;
  return "";
}

/** The placeholder state of a visual block from its `drawio` answer ('' when the image may be shown). */
function visualState(info) {
  if (!info) return "";
  if (info.exists === false) return "missing";
  if (info.safe === false || (info.unsafe || []).length) return "unsafe";
  if (info.problem || info.valid === false || (info.graph_problems || []).length) return "invalid";
  return "";
}

/** The webview address of a source image with its cache-busting version (6.7): `?v=<mtime>` (milliseconds, whole). */
function versioned(uri, mtimeMs) {
  const v = Math.floor(Number(mtimeMs) || 0);
  const s = String(uri);
  return `${s}${s.includes("?") ? "&" : "?"}v=${v}`;
}

/** Whether a repository-relative path may be shown from the webview's local resource root (`designs/` only, 6.7). */
function inImageRoot(rel) {
  return typeof rel === "string" && rel.startsWith("designs/") && !rel.split("/").some((p) => p === ".." || p === "." || p === "") &&
    !/[\\\0:]/.test(rel) && isDrawioPath(rel);
}

/** The short name of a format in lists and pickers. */
const formatLabel = (format) => (format === FORMATS.drawio ? "draw.io" : format === "mermaid-embedded" ? "Mermaid (embedded)" : "Mermaid");

/** The references Retire lists before its confirmation (7.6, R3), grouped for the modal. `refs`: the tooling's one-line
 *  strings ("<document> line N: diagram block ID", "<registry>: X was created from it", hand-written image links). */
function referenceGroups(refs) {
  const blocks = [], created = [], other = [];
  for (const r of refs || []) {
    if (typeof r !== "string") continue;
    if (/ line \d+: diagram block /.test(r)) blocks.push(r);
    else if (/ was created from it$/.test(r)) created.push(r);
    else other.push(r);
  }
  return { blocks, created, other, total: blocks.length + created.length + other.length };
}

/** The Retire confirmation (one modal): message, detail and the one confirming label. */
function retireModel({ id, title, format, refs }) {
  const g = referenceGroups(refs);
  const kind = format === FORMATS.drawio ? "draw.io diagram" : "diagram";
  const message = `Retire ${kind} ${id}${title ? ` "${title}"` : ""}? It is referenced ${g.total} time${g.total === 1 ? "" : "s"}.`;
  const lines = [];
  const list = (head, items) => { if (items.length) { lines.push(head); for (const i of items) lines.push(`  - ${i}`); lines.push(""); } };
  list("Diagram blocks:", g.blocks);
  list("Hand-written links:", g.other);
  list("Created from it:", g.created);
  if (!g.total) lines.push("No document references it.", "");
  lines.push("Retiring sets its registry status to retired (with today's date). Its ID is never issued again. " +
    "The source file is not deleted (that is a separate, optional step). Remaining references show a retired-diagram notice " +
    "and are reported by check (E11); each can be removed with Remove reference.");
  return { message, detail: lines.join("\n"), confirm: "Retire" };
}

/** The references from `registry retire ID` printed as text (before --json existed): the indented lines after the
 *  "is referenced N time(s):" line. */
function parseRetireText(stdout) {
  const lines = String(stdout || "").split(/\r?\n/);
  const at = lines.findIndex((l) => / is referenced \d+ time\(s\):$/.test(l));
  if (at < 0) return null;
  const refs = [];
  for (const l of lines.slice(at + 1)) { if (!l.startsWith("  ")) break; refs.push(l.trim()); }
  return refs;
}

module.exports = { EXTENSION_ID, VIEW_TYPE, PINNED_VERSION, OFFLINE_SECTION, OFFLINE_KEY, OFFLINE_SETTING, FORMATS, SETUP_COMMAND,
                   MAKE_NEW_FORMATS, MAKE_NEW_VALUES, isDrawioPath, editorFor, availability, VersionWarnings, missingMessage,
                   onlineMessage, versionMessage, openProblem, visualState, versioned, inImageRoot, referenceGroups, retireModel,
                   parseRetireText, formatLabel };
