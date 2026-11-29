"use strict";
// One-shot write commands (T-97 PR B, decision B1): validated arguments, no shell, a timeout, JSON results.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");
const { newDiagram, newDiagramArgs, run } = require("../../src/commands");
const { REPO, testPython } = require("./helpers");

const ok = { owner: "FD-0001", title: "Pipe flow", category: "process" };

test("new diagram arguments: validated, and every value is attached to its option", () => {
  assert.deepEqual(newDiagramArgs(ok), ["new", "diagram", "--feature=FD-0001", "--title=Pipe flow", "--category=process", "--json"]);
  assert.deepEqual(newDiagramArgs({ ...ok, title: "--root C:\\elsewhere" })[3], "--title=--root C:\\elsewhere");   // never an option
  for (const [fields, why] of [[{ ...ok, owner: "FD-1" }, /feature ID/], [{ ...ok, owner: "FD-0001 --root x" }, /feature ID/],
                               [{ ...ok, owner: undefined }, /feature ID/], [{ ...ok, title: "  " }, /needs a name/],
                               [{ ...ok, title: "a\nb" }, /control character/], [{ ...ok, title: "a\u0085b" }, /control character/],
                               [{ ...ok, title: "x".repeat(201) }, /longer than/], [{ ...ok, category: "drawing" }, /category/],
                               [{ ...ok, title: 7 }, /needs a name/]])
    assert.throws(() => newDiagramArgs(fields), why);
});

function fake(result) {
  const calls = [];
  return { calls, impl: (file, args, options, cb) => { calls.push({ file, args, options }); setImmediate(() => cb(...result)); } };
}

test("runs the interpreter directly with an argument array, no shell, a timeout and the repository as working folder", async () => {
  const f = fake([null, '{"path":"designs/features/diagrams/a_process_pipe-flow.md","diagram_id":"FD-0001-D1","owner":"FD-0001","category":"process"}', ""]);
  const made = await newDiagram({ python: "C:\\py\\python.exe", root: "C:\\repo", execFileImpl: f.impl }, ok);
  assert.equal(made.diagram_id, "FD-0001-D1");
  const { file, args, options } = f.calls[0];
  assert.equal(file, "C:\\py\\python.exe");
  assert.deepEqual(args, ["-B", "-E", "-m", "tools.design", "new", "diagram", "--feature=FD-0001", "--title=Pipe flow",
                          "--category=process", "--json", "--root", "C:\\repo"]);
  assert.equal(options.shell, false);
  assert.equal(options.cwd, "C:\\repo");
  assert.ok(options.timeout > 0 && options.timeout <= 120000);
});

test("a refusal reports the tooling's own message; a timeout says nothing is known to have been created", async () => {
  const refused = fake([Object.assign(new Error("exit 1"), { code: 1 }), "", "design: error: no feature has the ID FD-0009\n"]);
  await assert.rejects(newDiagram({ python: "p", root: "r", execFileImpl: refused.impl }, ok),
                       (e) => e.message === "no feature has the ID FD-0009" && e.refused === true);
  const slow = fake([Object.assign(new Error("timeout"), { killed: true, signal: "SIGTERM" }), "", ""]);
  await assert.rejects(run({ python: "p", root: "r", args: [], timeoutMs: 5000, execFileImpl: slow.impl }),
                       /did not finish within 5 s and was stopped; it may or may not have created the diagram: run python -m tools.design check/);
  const big = fake([Object.assign(new Error("maxBuffer"), { code: "ERR_CHILD_PROCESS_STDIO_MAXBUFFER", killed: true }), "", ""]);
  await assert.rejects(run({ python: "p", root: "r", args: [], execFileImpl: big.impl }),
                       (e) => /printed more output than expected/.test(e.message) && !/did not finish/.test(e.message) && e.refused === false);
});

test("an unexpected or non-JSON answer is rejected", async () => {
  for (const out of ["created it", '{"path":"../outside.md","diagram_id":"FD-0001-D1","owner":"FD-0001"}',
                     '{"path":"designs/features/diagrams/x.md","diagram_id":"AD-0001","owner":"FD-0001"}',
                     '{"path":"designs/features/diagrams/x.md","diagram_id":"FD-0002-D1","owner":"FD-0002"}']) {
    const f = fake([null, out, ""]);
    await assert.rejects(newDiagram({ python: "p", root: "r", execFileImpl: f.impl }, ok), /JSON|unexpected/);
  }
  await assert.rejects(run({ python: "", root: "r", args: [] }), /no Python/);
});

test("with the real design tooling: creates and registers one diagram in a fixture repository", { skip: !testPython() && "no Python" }, async () => {
  const py = testPython();
  const ws = fs.mkdtempSync(path.join(os.tmpdir(), "fd-cmd-"));
  try {
    for (const rel of ["tools/design", "docs/architecture", "designs/templates", "designs/diagrams/registry.yml",
                       "designs/index/architecture-index.md", "designs/index/diagram-index.md"])
      fs.cpSync(path.join(REPO, rel), path.join(ws, rel), { recursive: true, filter: (s) => !/__pycache__/.test(s) });
    const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.invalid", ...a], { cwd: ws });
    git("init", "-q"); git("add", "-A"); git("commit", "-qm", "base");
    execFileSync(py, ["-B", "-m", "tools.design", "new", "feature", "--name", "Road pipes", "--root", ws], { cwd: ws });
    const made = await newDiagram({ python: py, root: ws }, { owner: "FD-0001", title: "Pipe flow", category: "process" });
    assert.deepEqual(made, { path: "designs/features/diagrams/road-pipes_process_pipe-flow.md", diagram_id: "FD-0001-D1",
                             owner: "FD-0001", category: "process", format: "mermaid-md" });
    assert.ok(fs.readFileSync(path.join(ws, "designs/diagrams/registry.yml"), "utf8").includes("FD-0001-D1"));
    await assert.rejects(newDiagram({ python: py, root: ws }, { owner: "FD-0001", title: "Pipe flow", category: "process" }),
                         /already exists; nothing was overwritten/);
  } finally { fs.rmSync(ws, { recursive: true, force: true }); }
});

// ------------------------------------------------------------------ T-97 lane C2: draw.io diagrams and Retire
const { retire, retireArgs } = require("../../src/commands");

test("Make New with a format: draw.io adds --format=drawio-svg; Mermaid's arguments are unchanged; other formats are refused", () => {
  assert.deepEqual(newDiagramArgs({ ...ok, format: "drawio-svg" }),
                   ["new", "diagram", "--feature=FD-0001", "--title=Pipe flow", "--category=process", "--format=drawio-svg", "--json"]);
  assert.deepEqual(newDiagramArgs({ ...ok, format: "mermaid-md" }), newDiagramArgs(ok));
  for (const format of ["dbml", "mermaid-embedded", "drawio-svg --root x", "", null])
    assert.throws(() => newDiagramArgs({ ...ok, format }), /format must be one of mermaid-md, drawio-svg/, String(format));
});

test("a draw.io result must be a .drawio.svg and a Mermaid result a .md (the tooling's answer is checked)", async () => {
  const answer = (p) => fake([null, JSON.stringify({ path: p, diagram_id: "FD-0001-D2", owner: "FD-0001", category: "process", format: "drawio-svg" }), ""]);
  const made = await newDiagram({ python: "p", root: "r", execFileImpl: answer("designs/features/diagrams/a_process_x.drawio.svg").impl }, { ...ok, format: "drawio-svg" });
  assert.equal(made.path, "designs/features/diagrams/a_process_x.drawio.svg");
  await assert.rejects(newDiagram({ python: "p", root: "r", execFileImpl: answer("designs/features/diagrams/a_process_x.md").impl }, { ...ok, format: "drawio-svg" }), /unexpected/);
  await assert.rejects(newDiagram({ python: "p", root: "r", execFileImpl: answer("designs/features/diagrams/a_process_x.drawio.svg").impl }, ok), /unexpected/);
});

test("retire arguments: an ID only, --confirm only when asked, --json", () => {
  assert.deepEqual(retireArgs({ id: "FD-0001-D2" }), ["registry", "retire", "FD-0001-D2", "--json"]);
  assert.deepEqual(retireArgs({ id: "FD-0001-D2", confirm: true }), ["registry", "retire", "FD-0001-D2", "--confirm", "--json"]);
  assert.deepEqual(retireArgs({ id: "AD-0013", confirm: "yes" }), ["registry", "retire", "AD-0013", "--json"]);   // only true confirms
  for (const id of ["FD-0001-D0", "--confirm", "FD-0001-D2 --confirm", "designs/features/x.md", "", undefined])
    assert.throws(() => retireArgs({ id }), /not a diagram ID/, String(id));
});

test("retire: lists (exit 1 with JSON) and retires (exit 0); an inconsistent answer is rejected", async () => {
  const refs = ["designs/features/a.md line 40: diagram block FD-0001-D2"];
  const listed = fake([Object.assign(new Error("exit 1"), { code: 1 }), JSON.stringify({ diagram_id: "FD-0001-D2", title: "Pipe flow", references: refs, retired: false }), ""]);
  const l = await retire({ python: "p", root: "r", execFileImpl: listed.impl }, { id: "FD-0001-D2", confirm: false });
  assert.deepEqual([l.references, l.retired], [refs, false]);
  assert.deepEqual(listed.calls[0].args.slice(4), ["registry", "retire", "FD-0001-D2", "--json", "--root", "r"]);
  const done = fake([null, JSON.stringify({ diagram_id: "FD-0001-D2", title: "Pipe flow", references: refs, retired: true, date: "2026-11-28" }), ""]);
  assert.equal((await retire({ python: "p", root: "r", execFileImpl: done.impl }, { id: "FD-0001-D2", confirm: true })).retired, true);
  assert.ok(done.calls[0].args.includes("--confirm"));
  const wrong = fake([null, JSON.stringify({ diagram_id: "FD-0001-D2", references: refs, retired: false }), ""]);    // asked to retire, not retired
  await assert.rejects(retire({ python: "p", root: "r", execFileImpl: wrong.impl }, { id: "FD-0001-D2", confirm: true }), /unexpected/);
  const refusedRun = fake([Object.assign(new Error("exit 2"), { code: 2 }), "", "design: error: FD-0001-D2 was already retired on 2026-11-27\n"]);
  await assert.rejects(retire({ python: "p", root: "r", execFileImpl: refusedRun.impl }, { id: "FD-0001-D2", confirm: true }), /already retired/);
});

test("retire with a tooling that has no --json: the text answer is used, and only the listed references count", async () => {
  const calls = [];
  const impl = (file, args, options, cb) => {
    calls.push(args);
    const confirm = args.includes("--confirm");
    if (args.includes("--json")) return setImmediate(() => cb(Object.assign(new Error("exit 2"), { code: 2 }), "", "usage: ...\ndesign: error: unrecognized arguments: --json\n"));
    const text = "FD-0001-D2 (Pipe flow) is referenced 1 time(s):\n  designs/features/a.md line 40: diagram block FD-0001-D2\n" +
                 (confirm ? "retired FD-0001-D2 on 2026-11-28; the references above are now reported (E11).\n" : "nothing was changed: repeat with --confirm\n");
    setImmediate(() => cb(confirm ? null : Object.assign(new Error("exit 1"), { code: 1 }), text, ""));
  };
  const l = await retire({ python: "p", root: "r", execFileImpl: impl }, { id: "FD-0001-D2", confirm: false });
  assert.deepEqual([l.references, l.retired], [["designs/features/a.md line 40: diagram block FD-0001-D2"], false]);
  const d = await retire({ python: "p", root: "r", execFileImpl: impl }, { id: "FD-0001-D2", confirm: true });
  assert.equal(d.retired, true);
  assert.deepEqual(calls.map((a) => a.slice(4, -2)), [["registry", "retire", "FD-0001-D2", "--json"], ["registry", "retire", "FD-0001-D2"],
                                                       ["registry", "retire", "FD-0001-D2", "--confirm", "--json"], ["registry", "retire", "FD-0001-D2", "--confirm"]]);
});
