/* Feature Designer webview (T-97 Phase 2, PR B). Renders VS Code's current document buffer and sends
 * intents to the extension host; it never edits text itself. Every change comes back as a new
 * document version. Only implemented options appear in the "+" menu (Q7). Diagram blocks are drawn
 * from their authoritative sources; a copy that differs is never hidden (decision B2). */
(function () {
  "use strict";
  const api = window.FD_HOST.api;
  const md = window.markdownit({ html: true, linkify: false });
  const C = window.FDCore;
  const state = { text: "", version: -1, rel: "", lines: [], library: null, others: [], featureId: "",
                  blocks: null,                    // {version, list, error}: the state of each diagram block (PR B)
                  pending: null };                 // a diagram created but not inserted: {id, path, reason, placing}
  const CATEGORIES = ["system-architecture", "data-model", "process", "sequence", "state", "ui", "legend", "other"];
  const SECTION_CATEGORY = { 1: "other", 2: "data-model", 3: "process", 4: "system-architecture", 5: "system-architecture", 6: "other" };  // B5
  const CONFLICT_TEXT = {
    case2: "Changed outside its source: the copy in this document was edited by hand (or reformatted by another editor); its source is unchanged.",
    case3: "Changed outside its source: both the copy in this document and its source changed since the copy was generated.",
    legacy: "Possibly changed outside its source: this copy was made before fingerprints and differs from its source, so whether it was edited by hand cannot be established.",
  };
  let nameSeq = 0, nameView = null;
  state.syncNote = null;                           // PR B2a: what the last source change did to this document
  state.partial = null;                            // an Apply to source whose second step did not complete
  state.held = false;                              // PR B2b-1: part of an interrupted update of closed documents
  state.closed = null;                             // PR B2b-1: closed documents with out-of-date diagrams
  let navIndex = -1;
  const svgCache = new Map();
  let mermaidSeq = 0, menuState = null, dialogOpen = false, libraryView = null;

  const $ = (s, el = document) => el.querySelector(s);
  const h = (tag, attrs = {}, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") el.className = v; else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v); else el.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids) if (k !== null && k !== undefined) el.append(k);
    return el;
  };
  // Document HTML is sanitised: no scripts, forms, frames, styles or inline style attributes.
  const PURIFY = { FORBID_TAGS: ["style", "form", "input", "button", "textarea", "select", "iframe", "object", "embed", "link", "meta", "base", "svg", "math"],
                   FORBID_ATTR: ["style", "id"], ADD_ATTR: ["open"] };
  const sanitize = (html) => window.DOMPurify.sanitize(html, PURIFY);
  const post = (msg) => api.postMessage(msg);

  function status(text, err) {                     // in the top area, so it never covers the document
    const el = $("#status");
    el.textContent = text; el.className = err ? "err" : ""; el.style.display = "block";
    clearTimeout(status.t); status.t = setTimeout(() => (el.style.display = "none"), err ? 7000 : 2500);
  }

  function toolbar() {
    $("#toolbar").replaceChildren(
      h("span", { class: "grow", text: `Feature Designer · ${state.rel}` }),
      h("button", { type: "button", onclick: () => post({ type: "undo" }), title: "Undo (Ctrl+Z)", text: "Undo" }),
      h("button", { type: "button", onclick: () => post({ type: "redo" }), title: "Redo (Ctrl+Y)", text: "Redo" }),
      h("button", { type: "button", onclick: () => post({ type: "showLog" }), title: "Feature Designer: Show Log", text: "Log" }));
  }

  function banner() {
    const el = $("#banner");
    if (state.others.length) {
      el.textContent = `Also open in ${state.others.join(", ")}. Feature Designer edits VS Code's shared document; ` +
                       `pause typing in ${state.others.join(", ")} before inserting.`;
      el.hidden = false;
    } else el.hidden = true;
  }

  window.addEventListener("message", (e) => {
    const m = e.data;
    if (!m || typeof m.type !== "string") return;
    if (m.type === "doc") {
      state.text = m.text; state.version = m.version; state.others = m.others || [];
      state.featureId = ((/^feature_id:\s*"?(FD-\d{4})"?(?=\s|#|$)/m.exec(m.text.split(/\r?\n---\r?\n/)[0] || "")) || [])[1] || "";
      if (state.pending && new RegExp(`<!--\\s*diagram:start\\s+${state.pending.id}\\s`).test(m.text)) { state.pending = null; notice(); }
      if (m.rel) { state.rel = m.rel; toolbar(); }
      if (state.syncNote && state.syncNote.kind === "auto" && state.syncNote.version !== undefined && m.version !== state.syncNote.version) {
        state.syncNote = null; strip();             // the document changed after the refresh: Undo would undo something else
      }
      banner();
      if (!menuState && !dialogOpen) render(); else render.pending = true;
    } else if (m.type === "others") { state.others = m.others || []; banner(); }
    else if (m.type === "libraryError") { if (libraryView) libraryView.failed(m.message, m.interpreter); else status(m.message, true); }
    else if (m.type === "pythonChanged") { if (libraryView) libraryView.retry(); }
    else if (m.type === "library") { state.library = m.data; if (libraryView) libraryView.fill(); if (nameView) nameView.owners(); }
    else if (m.type === "blocks") {
      if (state.blocks && m.version < state.blocks.version) return;     // a late reply for an older version
      state.blocks = { version: m.version, list: m.blocks, error: m.error || "" };
      if (!menuState && !dialogOpen) updateDiagrams(); else render.pending = true;
    }
    else if (m.type === "name") { if (nameView && m.seq === nameSeq) nameView.named(m); }
    else if (m.type === "created") status(`Created ${m.id} (${m.path}) and placed it here; ` + (m.opened
      ? `its source is open beside this view${m.format === "drawio-svg" ? " in draw.io" : ""}.` : "its source was not opened (see the message)."), !m.opened);
    else if (m.type === "placeLater") { state.pending = { id: m.id, path: m.path, reason: m.reason, placing: false }; notice(); }
    else if (m.type === "placeNow") { if (state.pending && state.pending.id === m.id) placing(true); }
    else if (m.type === "generated") {
      const el = $("#stale");
      const n = m.stale || 0, p = (m.blocking || []).length, c = (m.conflicts || []).length;
      el.hidden = !(n || p || c);
      el.textContent = p ? `A generated diagram block has a problem (${m.blocking[0]}). Run python -m tools.design check.`
        : c ? `${c} generated diagram block${c === 1 ? " was changed outside its source" : "s were changed outside their sources"} ` +
              `(for example reformatted by another editor), so ${c === 1 ? "it is" : "they are"} never overwritten automatically. ` +
              "Your own text is unaffected; resolve them with Review… on the block (or python -m tools.design reconcile)."
        : `${n} generated diagram block${n === 1 ? " no longer matches its source" : "s no longer match their sources"}. ` +
          "Your own text is unaffected; run python -m tools.design index to regenerate them.";
    }
    else if (m.type === "error") status(m.message, true);
    else if (m.type === "syncNote") {
      const kind = state.syncNote && state.syncNote.kind;
      if (!m.note && m.kinds && !m.kinds.includes(kind)) return;   // clears only the kinds it names (QA M4)
      state.syncNote = m.note; strip();
    }
    else if (m.type === "partialCleared") { if (state.partial && state.partial.recovery === m.recovery) { state.partial = null; strip(); } }
    else if (m.type === "partial") { state.partial = { recovery: m.recovery, id: m.id, source: m.source, reason: m.reason }; strip(); }
    else if (m.type === "reconciled") { state.syncNote = null; status(m.text); strip(); }
    else if (m.type === "review") openReview(m);
    else if (m.type === "heldNote") { state.held = !!m.held; state.heldKind = m.kind || "update"; strip(); }
    else if (m.type === "movedNote") { state.moved = m.note || null; strip(); }     // PR B2b-2b: E6
    else if (m.type === "closedNote") { state.closed = m.count || m.elsewhere ? { count: m.count, elsewhere: m.elsewhere } : null; strip(); }
  });

  // ------------------------------------------------------------------ the status strip (PR B2a, C2, C8)
  const AFFECTED = ["outdated", "empty", "fingerprint", "conflict", "retired", "missing", "unknown", "problem"];
  const REASONS = { unsaved: "this document has unsaved changes", "other-editor": "this file is also open in another editor",
                    "text-editor": "this file is also open in the text editor", storm: "many diagram sources changed at once",
                    changed: "the document changed while the refresh was prepared", "not-in-designer": "" };
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  function counts() {
    const out = { outdated: 0, conflict: 0, problem: 0 };
    for (const b of (state.blocks && state.blocks.list) || []) {
      if (["outdated", "empty", "fingerprint"].includes(b.state)) out.outdated++;
      else if (b.state === "conflict") out.conflict++;
      else if (AFFECTED.includes(b.state)) out.problem++;
    }
    return out;
  }
  function strip() {
    const el = $("#strip"), c = counts(), total = c.outdated + c.conflict + c.problem;
    const n = state.syncNote, p = state.partial, parts = [];
    const btn = (cls, text, onclick, title) => h("button", { type: "button", class: cls, text, onclick, title });
    if (p) parts.push(h("div", { class: "strip-row partial", role: "alert" },
      h("span", { text: `Partly done: ${p.source} was updated and saved, but the ${p.id} block here was NOT updated (${p.reason}). The original source is preserved.` }),
      btn("finish", "Update the block now", () => post({ type: "recovery", recovery: p.recovery, kind: "finish" })),
      btn("restore", "Restore the original source", () => post({ type: "recovery", recovery: p.recovery, kind: "restore" }))));
    if (state.held) parts.push(h("div", { class: "strip-row held", role: "alert" },
      h("span", { text: state.heldKind === "move"
        ? "A registry move was interrupted. Nothing refreshes the diagrams of any document until that move is completed, " +
          "undone or abandoned; your own edits are unaffected."
        : "This document is part of an interrupted update of closed documents. Nothing refreshes its diagrams until " +
          "that update is completed, undone or abandoned; your own edits are unaffected." }),
      btn("resolve-update", "Review…", () => post({ type: "resolveUpdate" }), "Show the interrupted update and decide what to do")));
    if (state.moved) parts.push(h("div", { class: "strip-row moved", role: "status" },      // PR B2b-2b: E6, derived from disk
      h("span", { text: state.moved.text }),
      state.moved.count ? btn("review-moves", "Review…", () => post({ type: "reviewMoves" }),
                              "Update the registry, move the files back, or decide later (nothing is written before you choose)") : null));
    if (state.closed && state.closed.count) parts.push(h("div", { class: "strip-row closed" },
      h("span", { text: `${plural(state.closed.count, "other document", "other documents")} (not open) ${state.closed.count === 1 ? "has" : "have"} ` +
                        "out-of-date diagrams." + (state.closed.elsewhere ? ` ${plural(state.closed.elsewhere, "more is", "more are")} open in another window and ` +
                        "updated there." : "") }),
      btn("update-closed", "Update…", () => post({ type: "updateClosed" }), "List them and update them together (recoverable: rolled back, or completed or undone later)")));
    if (n && n.kind === "auto") parts.push(h("div", { class: "strip-row auto" },
      h("span", { text: `Updated ${plural(n.ids.length, "diagram", "diagrams")} from ${n.ids.length === 1 ? "its source" : "their sources"} (${n.ids.join(", ")}) — not saved.` }),
      btn("undo-refresh", "Undo", () => { state.syncNote = null; strip(); post({ type: "undo" }); }, "Undo the refresh (one step)"),
      btn("show-changes", "Show changes", () => post({ type: "showChanges" }), "Compare with the saved file"),
      btn("save-doc", "Save", () => post({ type: "save" })),
      btn("dismiss", "Dismiss", () => { state.syncNote = null; strip(); })));
    if (n && n.kind === "refreshed") parts.push(h("div", { class: "strip-row auto" },
      h("span", { text: `Refreshed ${n.ids.join(", ")} (one undoable edit; not saved).` }), btn("dismiss", "Dismiss", () => { state.syncNote = null; strip(); })));
    if (n && n.kind === "manual" && c.outdated) parts.push(h("div", { class: "strip-row manual" },
      h("span", { text: n.reason === "storm"
        ? `Many diagram sources changed at once (${n.sources}); nothing was refreshed automatically. ${plural(n.ids.length, "diagram", "diagrams")} here ${n.ids.length === 1 ? "is" : "are"} out of date.`
        : `${plural(n.ids.length, "diagram is", "diagrams are")} out of date (${n.ids.join(", ")}); not refreshed automatically because ${REASONS[n.reason] || n.reason}${n.editors && n.editors.length ? ` (${n.editors.join(", ")})` : ""}.` }),
      state.held ? null : btn("refresh-now", "Refresh now", () => post({ type: "refreshNow", version: state.version }), "Refresh the out-of-date blocks (one undoable edit; not saved)")));
    if (total) parts.push(h("div", { class: "strip-row counts" },
      h("span", { class: "count-text", text: [c.outdated && `${c.outdated} out of date`, c.conflict && plural(c.conflict, "conflict", "conflicts"),
                                              c.problem && plural(c.problem, "problem", "problems")].filter(Boolean).join(" · ") }),
      c.outdated && !(n && n.kind === "manual") && !state.held ? btn("refresh-now", "Refresh now", () => post({ type: "refreshNow", version: state.version }),
                                                         "Refresh the out-of-date blocks (one undoable edit; not saved)") : null,
      btn("prev", "Previous", () => navigate(-1), "Previous diagram that needs attention"),
      btn("next", "Next", () => navigate(1), "Next diagram that needs attention")));
    el.replaceChildren(...parts);
    el.hidden = !parts.length;
  }
  function navigate(step) {
    const blocks = [...document.querySelectorAll(".gen.dg")].filter((g) => AFFECTED.includes(g.dataset.state));
    if (!blocks.length) return;
    navIndex = (navIndex + step + blocks.length) % blocks.length;
    const g = blocks[navIndex];
    g.scrollIntoView({ block: "center" });
    g.classList.add("flash"); setTimeout(() => g.classList.remove("flash"), 1400);
    const b = g.querySelector(".edit-diagram"); if (b) b.focus({ preventScroll: true });
  }

  // ------------------------------------------------------------------ Review a changed diagram (PR B2a, C3)
  function openReview(m) {
    const info = ((state.blocks && state.blocks.list) || []).find((b) => b.start === m.line && b.id === m.id);
    const pre = (text) => h("pre", { class: "diff" }, ...String(text || "(no change)").split("\n").map((l) =>
      h("span", { class: /^\+(?!\+\+)/.test(l) ? "add" : /^-(?!--)/.test(l) ? "del" : "", text: `${l}\n` })));
    const versions = info ? h("div", { class: "dg-both" },
      h("div", { class: "dg-version authoritative" }, h("div", { class: "dg-vlabel", text: `Authoritative source${info.source ? ` · ${info.source.path}` : ""}` }), mdHtml(info.generated.join("\n"))),
      h("div", { class: "dg-version document-copy" }, h("div", { class: "dg-vlabel", text: "Copy in this document · differs from its source" }), mdHtml(info.embedded.join("\n")))) : null;
    const body = h("div", { class: "review" });
    let d;
    const choose = (action) => {
      const plan = action === "discard" ? m.discard : m.apply;
      const replace = h("input", { type: "checkbox", class: "replace-ok" });
      const confirmBtn = h("button", { type: "button", class: "primary confirm", text: action === "discard" ? "Confirm: Discard manual change" : "Confirm: Apply to source",
                                       disabled: !!plan.replaces });
      replace.addEventListener("change", () => (confirmBtn.disabled = !replace.checked));
      body.replaceChildren(
        h("p", { text: action === "discard"
          ? `Replaces the copy of ${m.id} in this document with what its source generates. One undoable edit in this document; not saved. The source is not changed.`
          : `Writes the copy's diagram into ${plan.source} and saves that file, then updates the ${m.id} block in this document (not saved).` }),
        action === "discard" ? null : h("p", { class: "undo-note", text: `Ctrl+Z in this document reverts only the block. The source change is saved and is undone separately in ${plan.source}. If the second step fails, you are told, and the original source is kept so it can be restored.` }),
        plan.warning ? h("div", { class: "dg-notice warn", role: "alert" }, h("span", { text: `Warning: ${plan.warning}.` })) : null,
        plan.replaces ? h("label", { class: "replace-confirm" }, replace, h("span", { text: `Replace the changes made in ${plan.source} with this copy` })) : null,
        h("details", { open: true }, h("summary", { text: "Exactly what changes" }), pre(plan.diff)));
      const footer = d.dlg.querySelector("footer");
      footer.replaceChildren(h("button", { type: "button", text: "Back", onclick: () => main() }), confirmBtn);
      confirmBtn.addEventListener("click", () => {
        if (confirmBtn.disabled) return;
        d.close();
        status(action === "discard" ? "Discarding the manual change…" : "Applying to the source…");
        post({ type: "applyReconcile", action, line: m.line, id: m.id, version: m.version, token: plan.token, replaceConfirmed: plan.replaces ? replace.checked : false });
      });
    };
    const main = () => {
      body.replaceChildren(
        h("p", { text: `The copy of ${m.id} in this document differs from its authoritative source, so it is never overwritten automatically. Inspect both versions, then choose.` }),
        versions,
        h("details", {}, h("summary", { text: "Show the text differences" }), pre((info && info.diff || []).join("\n"))),
        h("div", { class: "review-actions" },
          h("div", { class: "review-action" }, h("strong", { text: "Discard manual change" }),
            h("span", { text: m.discard.error ? m.discard.error : "Keep the source; restore the generated copy here." })),
          h("div", { class: "review-action" }, h("strong", { text: "Apply to source" }),
            h("span", { class: m.apply.error ? "bad" : "", text: m.apply.error ? `Not available: ${m.apply.error}` : `Write this copy into ${m.apply.source} and save it.` }))));
      const footer = d.dlg.querySelector("footer");
      footer.replaceChildren(h("button", { type: "button", text: "Cancel", onclick: () => d.close() }),
        h("button", { type: "button", class: "discard", text: "Discard manual change…", disabled: !!m.discard.error, onclick: () => choose("discard") }),
        h("button", { type: "button", class: "apply", text: "Apply to source…", disabled: !!m.apply.error, onclick: () => choose("apply-to-source") }));
      drawMermaid(body);
    };
    d = dialog(`Review changed diagram ${m.id}`, body, []);
    d.dlg.classList.add("wide");
    main();
  }

  // ------------------------------------------------------------------ rendering
  function render() {
    render.pending = false;
    const scroll = window.scrollY;
    state.lines = C.splitLines(state.text);
    render.used = new Set();
    const zone = C.insertionZone(state.text);
    const out = [];
    for (const seg of C.segments(state.text)) {
      if (seg.kind === "markdown") out.push(...markdownBlocks(seg)); else out.push(specialBlock(seg));
    }
    for (const b of out) {
      const end = +b.dataset.end;
      if (zone && end > zone.start && end <= zone.end) b.prepend(plusButton(b));
    }
    $("#doc").replaceChildren(...out);
    $("#doc").querySelectorAll("a").forEach((a) => a.addEventListener("click", (ev) => ev.preventDefault()));
    drawMermaid($("#doc"));
    strip();
    window.scrollTo(0, scroll);
  }

  const block = (start, end, kind, ...content) => h("div", { class: `block ${kind}`, "data-start": start, "data-end": end }, ...content);
  const mdHtml = (text) => { const d = h("div"); d.innerHTML = sanitize(md.render(text)); return d; };

  function markdownBlocks(seg) {
    const tokens = md.parse(state.lines.slice(seg.start, seg.end).join("\n"), {});
    const blocks = [];
    for (let i = 0; i < tokens.length;) {
      const t = tokens[i]; let j = i;
      if (t.nesting === 1) { let depth = 0; for (j = i; j < tokens.length; j++) { depth += tokens[j].nesting; if (depth === 0) break; } }
      const group = tokens.slice(i, j + 1); i = j + 1;
      if (!t.map) continue;
      const d = h("div"); d.innerHTML = sanitize(md.renderer.render(group, md.options, {}));
      blocks.push(block(seg.start + t.map[0], seg.start + t.map[1], t.type.replace(/_open$/, ""), d));
    }
    return blocks;
  }

  function specialBlock(seg) {
    const inner = state.lines.slice(seg.start + 1, seg.end - 1).join("\n");
    if (seg.kind === "frontmatter") {
      const id = (/^feature_id:\s*(.*)$/m.exec(inner) || [])[1] || "";
      return block(seg.start, seg.end, "readonly", h("div", { class: "meta", text: `Metadata ${id} (YAML) · edit it in the text editor or Mark Sharp` }));
    }
    if (seg.kind === "details") return block(seg.start, seg.end, "details", mdHtml(state.lines.slice(seg.start, seg.end).join("\n")));
    if (seg.kind === "diagram") return diagramBlock(seg);
    const labels = { summary: "Generated summary (from the metadata)", related: "Generated Related features rows (from depends_on)" };
    return block(seg.start, seg.end, "readonly", h("div", { class: "gen", "aria-readonly": "true" }, h("div", { class: "gen-label", text: labels[seg.kind] }), mdHtml(inner)));
  }

  // ------------------------------------------------------------------ diagram blocks (PR B1)
  /** The state of a block. For an older document version it is reused only when the block itself
   *  (marker and copy) is unchanged, since the state depends on nothing else in the document. */
  function infoFor(seg, used) {
    const B = state.blocks;
    if (!B || !B.list) return null;
    const marker = state.lines[seg.start], embedded = state.lines.slice(seg.start + 1, seg.end - 1);
    const same = (b) => b.id === seg.id && b.marker === marker && b.embedded.length === embedded.length && b.embedded.every((l, i) => l === embedded[i]);
    const found = B.version === state.version ? B.list.find((b) => b.start === seg.start && b.id === seg.id)
                                              : B.list.find((b) => !used.has(b) && same(b));
    if (found) used.add(found);
    return found || null;
  }

  // ------------------------------------------------------------------ visual diagrams (T-97 lane C2; diagram library 6.7)
  /** A visual block's generated lines: the caption (Markdown), then the source image itself through <img> (never inline
   *  SVG), from the webview address the host gave it (designs/ only, with ?v=<mtime>), or a placeholder saying why not. */
  function visualHtml(lines, info) {
    const out = h("div", { class: "dg-visual" }, mdHtml(C.visualCaption(lines).join("\n")));
    const v = info && info.visual, title = (info && info.source && info.source.title) || (info && info.id) || "diagram";
    if (v && v.uri && !v.state) out.append(h("img", { class: "dg-image", src: v.uri, alt: title, "data-mtime": String(v.mtime || ""), draggable: "false" }));
    else out.append(h("div", { class: "dg-notice warn dg-placeholder", role: "alert", "data-visual": (v && v.state) || "unknown" },
      h("span", { text: v && v.message ? `The diagram image is not shown: ${v.message}.` : "The diagram image is not available." })));
    return out;
  }
  /** The copy in the document of a visual block, as text (its image link points at the source, which is shown above). */
  const copyText = (lines) => h("pre", { class: "dg-copytext" }, lines.join("\n"));

  function diagramBlock(seg) {
    const embedded = state.lines.slice(seg.start + 1, seg.end - 1);
    const info = infoFor(seg, render.used);
    const st = info ? info.state : "pending";
    const src = info && info.source;
    const visual = !!(src && src.format === "drawio-svg");
    const pencil = h("button", { type: "button", class: "edit-diagram", "data-id": seg.id, text: "✎",
                                 title: visual ? "Edit Diagram: open its authoritative source in draw.io" : "Edit Diagram: open its authoritative source",
                                 "aria-label": `Edit diagram ${seg.id}`, onclick: () => post({ type: "editDiagram", id: seg.id }) });
    // 7.6 (R3): a feature-owned, active diagram can be retired from its block; its references are listed first
    const retire = src && src.owner && src.owner.kind === "feature" && src.status === "active"
      ? h("button", { type: "button", class: "retire-diagram", "data-id": src.id, text: "Retire…", title: "Retire this diagram: lists every reference, then asks to confirm",
                      onclick: () => post({ type: "retireDiagram", id: src.id }) }) : null;
    const head = h("div", { class: "gen-label" }, h("span", { text: `Diagram · ${seg.id}` }),
      src ? h("span", { class: `fmt-tag ${C.formatBadge(src.format).cls}`, text: C.formatBadge(src.format).text }) : null,
      src && src.id !== seg.id ? h("span", { class: "alias", text: `stable ID ${src.id}` }) : null,
      src && src.path ? h("span", { class: "src", text: `source: ${src.path}` }) : null, h("span", { class: "grow" }), retire, pencil);
    const md = (lines, generated) => (visual ? (generated ? visualHtml(lines, info) : copyText(lines)) : mdHtml(lines.join("\n")));
    const note = (cls, text, ...extra) => h("div", { class: `dg-notice ${cls}`, role: cls === "warn" ? "alert" : "note" }, h("span", { text }), ...extra);
    const copy = (label) => h("details", { class: "dg-copy" }, h("summary", { text: label }), md(embedded, false));
    const version = (cls, label, lines, generated) => h("div", { class: `dg-version ${cls}` }, h("div", { class: "dg-vlabel", text: label }), md(lines, generated));
    const diff = () => (info.diff && info.diff.length ? h("details", { class: "dg-diff" }, h("summary", { text: "Show the text differences" }),
      h("pre", { class: "diff" }, ...info.diff.map((l) => h("span", { class: /^\+(?!\+\+)/.test(l) ? "add" : /^-(?!--)/.test(l) ? "del" : "", text: `${l}\n` })))) : null);
    const body = [];
    if (st === "pending") {
      const why = state.blocks && state.blocks.error;
      body.push(note("info", why ? `Shown as copied in this document: its source could not be checked (${why}).`
                                 : "Shown as copied in this document while its source is checked…"), md(embedded, false));
    } else if (st === "current") body.push(md(info.generated, true));
    else if (st === "fingerprint") body.push(md(info.generated, true), note("info", "Matches its source; only its marker is out of date (python -m tools.design index updates it)."));
    else if (st === "empty") body.push(note("info", "Empty in this document: shown from its source (python -m tools.design index fills it in)."), md(info.generated, true));
    else if (st === "outdated") body.push(note("info", visual
        ? "Out of date in this document: its title or path changed (the image itself always comes from the source). Shown from the source; python -m tools.design index updates the copy."
        : "Out of date in this document: its source changed and this copy was not edited. Shown from the source; python -m tools.design index updates the copy."),
                                          md(info.generated, true), copy("Show the out-of-date copy in this document"), diff());
    else if (st === "conflict") body.push(note("warn", `${CONFLICT_TEXT[info.conflict] || "Changed outside its source."} It is never overwritten automatically (E15).`,
        h("button", { type: "button", class: "review", text: "Review…", title: "Compare both versions, then discard the manual change or apply it to the source",
                       onclick: () => post({ type: "reviewConflict", line: seg.start, id: seg.id, version: state.version }) })),
      h("div", { class: "dg-both" }, version("authoritative", `Authoritative source${src && src.path ? ` · ${src.path}` : ""}`, info.generated, true),
                                      version("document-copy", "Copy in this document · differs from its source", embedded, false)),
      diff(), h("div", { class: "dg-fix", text: info.message }));
    else if (st === "retired") body.push(note("warn", info.message || "This diagram was retired (E11).",
      h("button", { type: "button", class: "remove-ref", text: "Remove reference", title: "Remove this block (one undoable edit)",
                     onclick: () => post({ type: "removeBlock", line: seg.start, id: seg.id, version: state.version }) })),
      copy("Show the copy in this document"));
    else body.push(note("warn", info.message || "This diagram cannot be shown."), copy("Show the copy in this document"));
    const el = block(seg.start, seg.end, `readonly diagram dg-${st}`,
                     h("div", { class: `gen dg dg-${st}`, "data-diagram": seg.id, "data-state": st, "aria-readonly": "true" }, head, ...body));
    el.fdKey = JSON.stringify([st, seg.id, embedded, info && info.generated, info && info.conflict, info && info.message,
                               src && src.id, src && src.path, src && src.format, src && src.status, info && info.visual,
                               st === "pending" && state.blocks && state.blocks.error]);
    return el;
  }

  /** New block states: redraw only the diagram blocks whose state changed, in place, so the rest of the
   *  document (and the "+" or pencil under the pointer) is not replaced. Falls back to a full render
   *  when the document's diagram blocks do not line up with what is drawn. */
  function updateDiagrams() {
    if (render.pending) { render(); return; }
    render.used = new Set();
    const segs = C.segments(state.text).filter((s) => s.kind === "diagram");
    const els = [...$("#doc").querySelectorAll(":scope > .block.diagram")];
    if (segs.length !== els.length || segs.some((s, i) => +els[i].dataset.start !== s.start)) { render(); return; }
    strip();
    segs.forEach((seg, i) => {
      const old = els[i], fresh = diagramBlock(seg);
      if (fresh.fdKey === old.fdKey) return;
      if (old.querySelector(":scope > .plus")) fresh.prepend(plusButton(fresh));
      fresh.querySelectorAll("a").forEach((a) => a.addEventListener("click", (ev) => ev.preventDefault()));
      old.replaceWith(fresh);
      drawMermaid(fresh);
    });
  }

  // ------------------------------------------------------------------ a diagram created but not inserted
  function notice() {
    const el = $("#notice"), p = state.pending;
    document.body.classList.toggle("placing", !!(p && p.placing));
    if (!p) { el.hidden = true; el.replaceChildren(); return; }
    el.hidden = false;
    el.replaceChildren(p.placing
      ? h("span", { text: `Click + where diagram ${p.id} should go; Add Existing Diagram then opens with it selected.` })
      : h("span", { text: `Diagram ${p.id} was created and registered (${p.path}), but it was not inserted: ${p.reason}.` }),
      p.placing ? h("button", { type: "button", class: "cancel-place", text: "Cancel", onclick: () => placing(false) })
                : h("button", { type: "button", class: "add-existing", text: "Add Existing Diagram…", onclick: () => placing(true) }),
      h("button", { type: "button", class: "dismiss", text: "Dismiss", title: `The diagram stays registered; place it any time with Add Existing Diagram`,
                    onclick: () => { state.pending = null; notice(); } }));
  }
  function placing(on) { if (state.pending) { state.pending.placing = on; notice(); } }

  async function drawMermaid(rootEl) {
    const codes = [...rootEl.querySelectorAll("pre > code.language-mermaid")];
    if (!codes.length) return;
    if (!drawMermaid.init) {
      const dark = document.body.classList.contains("vscode-dark") || document.body.classList.contains("vscode-high-contrast");
      window.mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: dark ? "dark" : "default" });
      drawMermaid.init = true;
    }
    for (const code of codes) {
      const src = code.textContent, pre = code.parentElement;
      const out = h("div", { class: "mermaid-out", role: "img", "aria-label": "Mermaid diagram" });
      pre.replaceWith(out);
      try {
        if (!svgCache.has(src)) svgCache.set(src, (await window.mermaid.render(`fd-m-${++mermaidSeq}`, src)).svg);
        out.innerHTML = svgCache.get(src);
      } catch (err) { out.append(h("div", { class: "mermaid-err", text: `Mermaid error: ${err.message || err}` })); }
    }
  }

  // ------------------------------------------------------------------ "+" and its menu
  function plusButton(blockEl) {
    return h("button", { type: "button", class: "plus", "aria-label": "Insert a block below", title: "Insert a block below",
                         "aria-haspopup": "menu", "aria-expanded": "false", text: "+", onclick: (e) => openMenu(e.currentTarget, blockEl) });
  }
  function closeMenu() { if (menuState) { menuState.close(); menuState = null; if (render.pending && !dialogOpen) render(); } }
  function menuKeys(menu, onLeft) {
    menu.addEventListener("keydown", (e) => {
      const list = [...menu.querySelectorAll('[role="menuitem"]')], i = list.indexOf(document.activeElement);
      if (e.key === "ArrowDown") { list[(i + 1) % list.length].focus(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { list[(i - 1 + list.length) % list.length].focus(); e.preventDefault(); }
      else if (onLeft && (e.key === "ArrowLeft" || e.key === "Escape")) { onLeft(); e.preventDefault(); e.stopPropagation(); }
    });
  }
  function openMenu(btn, blockEl) {
    closeMenu();
    const at = +blockEl.dataset.end;
    if (state.pending && state.pending.placing) { blockEl.classList.add("insert-target"); openLibrary(at, state.pending.id); return; }
    // Q7: only implemented options. Place Diagram ▸ Add Existing Diagram… / Make New Diagram… (PR B)
    const sub = [["Add Existing Diagram…", () => openLibrary(at)], ["Make New Diagram…", () => openMakeNew(at)]];
    const place = h("button", { type: "button", role: "menuitem", class: "has-sub", "aria-haspopup": "menu", "aria-expanded": "false" },
                    h("span", { text: "Place Diagram" }), h("span", { class: "chev", "aria-hidden": "true", text: "▸" }));
    const menu = h("div", { class: "menu", role: "menu", "aria-label": "Insert" }, place);
    let subMenu = null;
    const closeSub = () => { if (subMenu) { subMenu.remove(); subMenu = null; place.setAttribute("aria-expanded", "false"); } };
    const openSub = (focus) => {
      if (!subMenu) {
        subMenu = h("div", { class: "menu sub", role: "menu", "aria-label": "Place Diagram" },
          ...sub.map(([label, fn]) => h("button", { type: "button", role: "menuitem", text: label, onclick: () => { closeMenu(); fn(); } })));
        const r = place.getBoundingClientRect();
        subMenu.style.left = `${r.right + window.scrollX + 2}px`; subMenu.style.top = `${r.top + window.scrollY - 4}px`;
        document.body.append(subMenu);
        place.setAttribute("aria-expanded", "true");
        menuKeys(subMenu, () => { closeSub(); place.focus(); });
      }
      if (focus) subMenu.querySelector('[role="menuitem"]').focus();
    };
    place.addEventListener("click", () => openSub(true));
    place.addEventListener("mouseenter", () => openSub(false));
    place.addEventListener("keydown", (e) => { if (e.key === "ArrowRight" || e.key === "Enter" || e.key === " ") { openSub(true); e.preventDefault(); } });
    const r = btn.getBoundingClientRect();
    menu.style.left = `${r.left + window.scrollX}px`; menu.style.top = `${r.bottom + window.scrollY + 4}px`;
    document.body.append(menu);
    btn.setAttribute("aria-expanded", "true"); blockEl.classList.add("insert-target");
    const onDoc = (e) => { if (!menu.contains(e.target) && !(subMenu && subMenu.contains(e.target)) && e.target !== btn) closeMenu(); };
    menuKeys(menu, null);
    menu.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeMenu(); btn.focus(); e.preventDefault(); } });
    // Registered on the next tick (the opening click must not close it). A menu closed before then must
    // not register it at all: a leaked listener would close every later menu on its first click.
    let closed = false;
    setTimeout(() => { if (!closed) document.addEventListener("mousedown", onDoc); }, 0);
    menuState = { close: () => { closed = true; document.removeEventListener("mousedown", onDoc); closeSub(); menu.remove(); btn.setAttribute("aria-expanded", "false");
                                 if (!dialogOpen) blockEl.classList.remove("insert-target"); } };
    place.focus();
  }

  // ------------------------------------------------------------------ Make New Diagram (PR B1)
  function sectionAt(at) {
    for (let i = Math.min(at, state.lines.length) - 1; i >= 0; i--) { const m = /^##\s+(\d)\./.exec(state.lines[i]); if (m) return +m[1]; }
    return 0;
  }
  function openMakeNew(at) {
    const own = state.featureId;
    let owner = own, pendingOwner = null, named = null, timer = null;
    const name = h("input", { type: "text", class: "dg-name", "aria-label": "Diagram name", placeholder: "for example Pipe inspection flow", maxlength: "120" });
    const category = h("select", { class: "dg-category", "aria-label": "Category" },
      ...CATEGORIES.map((c) => h("option", { value: c, text: c, selected: c === (SECTION_CATEGORY[sectionAt(at)] || "other") })));
    // 7.2: Mermaid (code-first) or draw.io (visual); DBML is shown as "later" and cannot be chosen
    let format = "mermaid-md";
    const FORMATS = [["mermaid-md", "Mermaid (code-first)", true], ["drawio-svg", "draw.io (visual)", true], ["dbml", "DBML (later)", false]];
    const formats = h("div", { class: "dg-formats", role: "radiogroup", "aria-label": "Format" },
      ...FORMATS.map(([value, label, enabled]) => h("label", { class: enabled ? "" : "disabled", title: enabled ? "" : "reserved for a later, separately approved design" },
        h("input", { type: "radio", name: "dg-format", value, checked: value === format, disabled: !enabled,
                     onchange: (e) => { if (e.target.checked) { format = value; hint.textContent = HINTS[value]; preview(); } } }),
        h("span", { text: label }))));
    const HINTS = {
      "mermaid-md": "Creates one standalone Mermaid source owned by this feature, registers it with a stable ID, and inserts a reference here. The source is not copied into this document.",
      "drawio-svg": "Creates one draw.io diagram (.drawio.svg, one page, white background) owned by this feature, registers it with a stable ID, inserts a reference here and opens it in draw.io beside this view. Its layout stays exactly as drawn; this document shows its image.",
    };
    const hint = h("div", { class: "dg-hint", text: HINTS[format] });
    const ownerText = h("span", { class: "owner-text" });
    const change = h("button", { type: "button", class: "change-owner", text: "Change owner…" });
    const ownerPick = h("div", { class: "owner-pick", hidden: true });
    const file = h("div", { class: "dg-file", role: "status", "aria-live": "polite" });
    const create = h("button", { type: "button", class: "primary", text: "Create and Insert", disabled: true });
    const titleOf = (id) => {
      const g = state.library && state.library.features.find((x) => x.feature_id === id);
      return g && g.title ? `${id} — ${g.title}` : id;
    };
    const showOwner = () => { ownerText.textContent = owner === own ? `${titleOf(owner)} (the feature you are editing)` : `${titleOf(owner)} (not the feature you are editing)`; };
    const preview = () => {
      clearTimeout(timer); named = null; create.disabled = true;
      if (!name.value.trim()) { file.textContent = "Enter a name."; file.className = "dg-file"; return; }
      file.textContent = "Checking the name…"; file.className = "dg-file";
      const seq = ++nameSeq;                                   // any reply for an earlier name is now ignored
      timer = setTimeout(() => post({ type: "previewName", seq, owner, title: name.value, category: category.value, format }), 200);
    };
    const d = dialog("Make New Diagram", h("div", { class: "make-new" },
        h("label", {}, "Name", name), h("label", {}, "Category", category),
        h("div", { class: "format-row" }, h("span", { class: "k", text: "Format" }), formats),
        h("div", { class: "owner-row" }, h("span", { class: "k", text: "Owner" }), ownerText, change), ownerPick,
        hint, file),
      [h("button", { type: "button", text: "Cancel", onclick: () => d.close() }), create], () => { nameView = null; clearTimeout(timer); });
    nameView = {
      named(m) { named = m; file.textContent = m.problem || `File: ${m.path}`; file.className = m.problem ? "dg-file bad" : "dg-file"; create.disabled = !!m.problem || !m.path || !!pendingOwner; },
      owners() { showOwner(); },
    };
    change.addEventListener("click", () => {                    // explicit, secondary, confirmed (decision B9/ownership)
      const others = ((state.library && state.library.features) || []).filter((g) => g.feature_id !== owner);
      const pick = h("select", { class: "owner-select", "aria-label": "New owner" }, ...others.map((g) => h("option", { value: g.feature_id, text: titleOf(g.feature_id) })));
      const use = h("button", { type: "button", class: "use-owner", text: "Use this owner", disabled: !others.length });
      ownerPick.hidden = false;
      ownerPick.replaceChildren(others.length ? pick : h("span", { text: "No other feature can own it." }), use,
                                h("button", { type: "button", text: "Keep current owner", onclick: () => { pendingOwner = null; ownerPick.hidden = true; preview(); } }));
      use.addEventListener("click", () => {
        pendingOwner = pick.value; create.disabled = true;
        ownerPick.replaceChildren(h("div", { class: "confirm-text", text: `The new diagram will be owned by ${titleOf(pendingOwner)}, not by ${titleOf(own)} (the feature you are editing). ` +
            `Its source goes next to ${pendingOwner}'s specification and changes only through ${pendingOwner}; placing it here does not change its owner.` }),
          h("button", { type: "button", class: "confirm-owner", text: `Confirm owner ${pendingOwner}`, onclick: () => { owner = pendingOwner; pendingOwner = null; ownerPick.hidden = true; showOwner(); preview(); } }),
          h("button", { type: "button", text: `Keep ${owner}`, onclick: () => { pendingOwner = null; ownerPick.hidden = true; preview(); } }));
      });
    });
    create.addEventListener("click", () => {
      if (create.disabled || !named || named.problem) return;
      d.close();
      status("Creating the diagram…");
      post({ type: "makeNew", at, version: state.version, owner, title: name.value, category: category.value, format });
    });
    name.addEventListener("input", preview); category.addEventListener("change", preview);
    name.addEventListener("keydown", (e) => { if (e.key === "Enter") { create.click(); e.preventDefault(); } });
    showOwner();
    if (!own) { file.textContent = "This document has no feature ID, so it cannot own a diagram; fix its metadata first."; file.className = "dg-file bad"; name.disabled = true; }
    if (!state.library) post({ type: "library" });
    name.focus();
  }

  // ------------------------------------------------------------------ the diagram library
  function dialog(title, body, buttons, onClose) {
    dialogOpen = true;
    const back = h("div", { class: "backdrop" });
    const dlg = h("div", { class: "dlg", role: "dialog", "aria-modal": "true", "aria-label": title },
      h("header", { text: title }), h("div", { class: "body" }, body), h("footer", {}, ...buttons));
    back.append(dlg); document.body.append(back);
    const close = () => { dialogOpen = false; back.remove(); document.querySelectorAll(".insert-target").forEach((b) => b.classList.remove("insert-target"));
                          if (onClose) onClose(); if (render.pending) render(); };
    back.addEventListener("mousedown", (e) => { if (e.target === back) close(); });
    dlg.addEventListener("keydown", (e) => { if (e.key === "Escape") { close(); e.preventDefault(); } });
    return { dlg, close };
  }

  function openLibrary(at, preset) {
    const search = h("input", { type: "search", placeholder: "Search by name, ID, former ID, category, format, source document or owning feature", "aria-label": "Search diagrams" });
    if (preset) search.value = preset;
    // 7.1: visual and code-first diagrams in one library; a format filter next to the search
    const fmtFilter = h("select", { class: "fmt-filter", "aria-label": "Format" },
      h("option", { value: "all", text: "All formats" }), h("option", { value: "mermaid", text: "Mermaid" }), h("option", { value: "drawio", text: "draw.io" }));
    const tree = h("ul", { class: "tree", role: "tree", "aria-label": "Diagram library" });
    let selected = null;
    const insertBtn = h("button", { type: "button", class: "primary", text: "Insert", disabled: true, onclick: () => { if (selected) choose(selected.dataset.id); } });
    const d = dialog(preset ? `Add Existing Diagram — place ${preset}` : "Add Existing Diagram", h("div", {}, h("div", { class: "lib-search" }, search, fmtFilter), tree),
                     [h("button", { type: "button", text: "Cancel", onclick: () => d.close() }), insertBtn], () => (libraryView = null));
    const version = state.version;
    const choose = (id) => { d.close(); post({ type: "insertDiagram", at, id, version }); };
    const select = (li) => {
      tree.querySelectorAll('.row[aria-selected="true"]').forEach((r) => r.setAttribute("aria-selected", "false"));
      selected = li && li.classList.contains("item") && !li.dataset.problem ? li : null;
      if (li) { li.querySelector(".row").setAttribute("aria-selected", "true"); li.querySelector(".row").scrollIntoView({ block: "nearest" }); }
      insertBtn.disabled = !selected;
    };
    function setOpen(li, open) {
      li.setAttribute("aria-expanded", open ? "true" : "false");
      const tw = li.querySelector(":scope > .row .twisty"); if (tw) tw.textContent = open ? "▾" : "▸";
      li.querySelector(":scope > ul").hidden = !open;
    }
    const node = (cls, label, extra, kids, hay) => {
      const row = h("div", { class: "row" }, kids ? h("span", { class: "twisty", text: "▸" }) : null, h("span", { class: "label", text: label }), ...extra);
      const li = h("li", { class: cls, role: "treeitem" }, row);
      if (kids) { li.append(h("ul", { role: "group" }, ...kids)); setOpen(li, cls === "cat"); }
      if (hay) li.dataset.hay = hay.toLowerCase();
      row.addEventListener("click", () => { if (kids) setOpen(li, li.getAttribute("aria-expanded") !== "true"); select(li); });
      if (cls === "item") row.addEventListener("dblclick", () => { if (!li.dataset.problem) choose(li.dataset.id); });
      return li;
    };
    const item = (x, groupLabel) => {
      const badge = C.formatBadge(x.format);
      const extra = [h("span", { class: "id", text: x.id }), h("span", { class: `fmt-tag ${badge.cls}`, text: badge.text })];
      if (x.category) extra.push(h("span", { class: "cat-tag", text: x.category }));
      if (x.owner) extra.push(h("span", { class: "id", text: `owned by ${x.owner}` }));
      if (x.problem) extra.push(h("span", { class: "bad", text: x.problem }));
      const li = node("item", x.title, extra, null, [x.title, x.id, ...(x.aliases || []), x.category || "", x.owner || "", groupLabel, x.path, badge.words].join(" "));
      li.dataset.id = x.id; li.dataset.format = x.format || "mermaid-md"; if (x.problem) li.dataset.problem = x.problem;
      return li;
    };
    libraryView = {
      failed(message, interpreter) {               // never leave the dialog on "Loading…"
        tree.replaceChildren(h("li", { class: "lib-error", role: "alert" },
          h("div", { class: "bad", text: `The diagram library could not be loaded: ${message}` }),
          h("div", { class: "lib-actions" },
            h("button", { type: "button", class: "retry", text: "Retry", onclick: () => libraryView && libraryView.retry() }),
            interpreter ? h("button", { type: "button", class: "change-python", text: "Change Interpreter…", onclick: () => post({ type: "selectPython" }) }) : null)));
      },
      retry() { tree.replaceChildren(h("li", { text: "Loading the diagram library…" })); search.focus(); post({ type: "library" }); },
      fill() {
        const live = (list) => list.filter((x) => x.status !== "retired");          // decision B7: retired diagrams are hidden
        const L = { ...state.library, architecture: state.library.architecture.map((g) => ({ ...g, diagrams: live(g.diagrams) })).filter((g) => g.diagrams.length),
                    features: state.library.features.map((g) => ({ ...g, diagrams: live(g.diagrams) })), unowned: live(state.library.unowned) };
        const arch = L.architecture.map((g) => node("grp", g.title, [h("span", { class: "id", text: g.document })], g.diagrams.map((x) => item(x, `${g.title} ${g.document}`))));
        const feats = L.features.map((g) => node("grp", `${g.feature_id} — ${g.title}`, [h("span", { class: "id", text: `${g.diagrams.length} diagram(s)` })],
          g.diagrams.length ? g.diagrams.map((x) => item(x, `${g.feature_id} ${g.title}`))
                            : [h("li", { class: "empty", role: "none" }, h("div", { class: "row id", text: "no diagrams owned by this feature" }))]));
        if (L.unowned.length) feats.push(node("grp", "Diagram files without a valid owner", [], L.unowned.map((x) => item(x, "unowned"))));
        tree.replaceChildren(node("cat", "Main Branch — Architecture", [h("span", { class: "id", text: "current architecture" })], arch),
                             node("cat", "Feature Documents", [h("span", { class: "id", text: "owned by features (proposed)" })], feats));
        filter();
      },
    };
    function filter() {
      const words = search.value.toLowerCase().split(/\s+/).filter(Boolean), fmt = fmtFilter.value;
      const narrowed = words.length > 0 || fmt !== "all";
      tree.querySelectorAll("li.item").forEach((li) => (li.hidden = !words.every((w) => li.dataset.hay.includes(w)) || !C.formatMatches(li.dataset.format, fmt)));
      tree.querySelectorAll("li.grp, li.cat").forEach((li) => {
        const any = [...li.querySelectorAll("li.item")].some((x) => !x.hidden) || (!narrowed && li.querySelector("li.empty"));
        li.hidden = !any && narrowed;
        if (narrowed) setOpen(li, any);
      });
      if (!narrowed) tree.querySelectorAll("li.grp").forEach((li) => setOpen(li, false));
      const first = tree.querySelector("li.item:not([hidden])");
      select(narrowed && first ? first : null);
    }
    search.addEventListener("input", filter);
    fmtFilter.addEventListener("change", filter);
    const visibleRows = () => [...tree.querySelectorAll("li")].filter((li) => li.offsetParent !== null && li.querySelector(":scope > .row"));
    d.dlg.addEventListener("keydown", (e) => {
      const rows = visibleRows(), cur = tree.querySelector('.row[aria-selected="true"]'), i = cur ? rows.indexOf(cur.parentElement) : -1;
      if (e.key === "ArrowDown") { select(rows[Math.min(rows.length - 1, i + 1)]); e.preventDefault(); }
      else if (e.key === "ArrowUp") { select(rows[Math.max(0, i - 1)]); e.preventDefault(); }
      else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && cur && cur.parentElement.querySelector(":scope > ul") && e.target !== search) { setOpen(cur.parentElement, e.key === "ArrowRight"); e.preventDefault(); }
      else if (e.key === "Enter" && cur) {
        const li = cur.parentElement;
        if (li.classList.contains("item")) { if (!li.dataset.problem) choose(li.dataset.id); } else setOpen(li, li.getAttribute("aria-expanded") !== "true");
        e.preventDefault();
      }
    });
    if (state.library) libraryView.fill(); else tree.replaceChildren(h("li", { text: "Loading the diagram library…" }));
    post({ type: "library" });                                   // always fresh: sources may have changed
    search.focus();
  }

  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });
  toolbar();
  post({ type: "ready" });
  window.FD_DEBUG = { state };
})();
