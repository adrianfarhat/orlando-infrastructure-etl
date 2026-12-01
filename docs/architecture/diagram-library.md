# Diagram Library

> **Status: approved design (2026-11-22), mostly implemented.** Built: the registry,
> stable IDs and stage M0 (PR A), Place Diagram, Make New and Edit Diagram (PR B1),
> source-change refresh and conflict review (PR B2a), closed-document updates as
> recoverable transactions (PR B2b-1), registry moves (PR B2b-2a), the Feature Designer
> rename integration (PR B2b-2b), the T-98 blank-line placeholder, the M1 extraction,
> generated-copy and verification tooling (M1-0), the M1 migration itself (all 14
> architecture diagrams have standalone sources and generated copies; section 12.2),
> and draw.io visual diagrams (`drawio-svg`: the tooling, PR C1, and Feature Designer,
> PR C2; sections 4, 6.6, 10 and 11; E10, E13). Not yet done: Extract to
> diagram source for features (section 7.7). Sections that describe something not built say "planned".
> These statements name what exists; verification evidence is in the
> [Evidence log](../agents/task-board.md#evidence-log), not here (see the
> [implementation-status legend](conventions.md#1-implementation-status-legend)).
> Decisions G1–G12 for moves (PR B2b-2, approved 2026-11-26) are recorded in
> [DECISIONS.md](../../designs/DECISIONS.md) and cited as "(Gn)". Decisions U1–U14 were **approved on
> 2026-11-22** ([section 14](#14-decisions-u1u14-approved-2026-11-22)); U13 and U14
> supersede T-96 decisions 2 and 3. The M1 decisions (C1, Q1–Q6) are in the DECISIONS
> entry "T-97 M1 — implementation choices". Statements that rest on a decision cite it
> as "(Un)".

The diagram library gives every diagram in the project (architecture diagrams and
feature diagrams, code-first Mermaid and visual draw.io) one stable ID, one
authoritative source document, one owner and one registry entry, and one workflow for
finding, placing, editing and maintaining it.

- Task status, scope, priority, dependencies, delivery order and acceptance criteria
  live on the T-97 card in [GitHub Project #1](https://github.com/users/adrianfarhat/projects/1)
  (private); decisions are recorded in [designs/DECISIONS.md](../../designs/DECISIONS.md)
  and verification evidence in [docs/agents/task-board.md](../agents/task-board.md).
- Related pages: [conventions.md](conventions.md) (diagram legend, diagram types,
  docs workflow), [system-architecture.md](system-architecture.md),
  [designs/README.md](../../designs/README.md) (diagram blocks and IDs as built today).
- This page contains no Mermaid diagram on purpose: the architecture catalog reads every
  Mermaid block in `docs/architecture/`, and the set of 14 architecture diagrams must
  stay unchanged (`architecture verify` checks it: V5 the set of 14, V6 no Mermaid on this page). Sketches are plain text.

## 1. Principles

1. **Every diagram is its own source document**, even when it is shown inside another
   document. A feature or architecture document never holds a diagram's authoritative
   source; it holds a reference (the stable ID) and a generated copy or image for
   portable rendering. A generated copy is a representation of the source, not a
   second diagram (section 6.4).
2. **The stable ID is the identity.** File names are descriptive and may change; the ID
   never changes and is never reused.
3. **One library, one registry, one workflow** for both formats: Mermaid (code-first)
   and draw.io (visual-first). The format decides which editor opens.
4. **Reuse never copies.** A diagram used by several documents has one source and one
   owner. The one exception is an explicit **Save as a Copy** in Edit Diagram
   (section 7.3.1); Add Existing Diagram never copies.
5. **Existing diagrams behave as if made with Make New Diagram.** Each gets a registry
   entry and, after an approved migration, its own source document. Nothing is
   converted between formats.
6. **Unsaved edits and manual changes are never overwritten.** Generated content is the
   only thing tools rewrite, never in a document with unsaved changes, and never
   silently when the generated content was changed by hand (section 6.5).

## 2. What exists today

This section describes the current state, not the design. Which format each diagram
has now (embedded or extracted) is listed in the generated
[diagram index](../../designs/index/diagram-index.md) and in the Source column of the
[architecture index](../../designs/index/architecture-index.md#diagrams), so this
section does not change with each M1 document.

| Where | Diagrams | Stored as |
|---|---|---|
| `docs/architecture/` (conventions.md 1, database-schema.md 3, etl-workflow.md 5, system-architecture.md 5) | 14 | registered as `AD-0001` to `AD-0014` (stage M0), each with its former catalog ID as an alias; `mermaid-embedded` until its document is extracted (M1), then `mermaid-md` with a standalone source in `docs/architecture/diagrams/` and a generated copy in the document |
| `docs/agents/development-status.md` | 7 | embedded Mermaid (planning, not in the library, U2) |
| `designs/templates/` | 2 | examples in templates (not diagrams); plus `visual-diagram.drawio.svg`, the (transparent) starter file of a new visual diagram |
| Feature-owned sources (`diagrams/` folders under `designs/features/`) | none committed | `mermaid-md` or `drawio-svg`, created with `new diagram` (Make New Diagram) |

- **The registry** `designs/diagrams/registry.yml` exists and holds the 14 architecture
  entries. Formats accepted today: `mermaid-md`, `mermaid-embedded` and `drawio-svg`;
  `mermaid-mmd` and `dbml` are known and refused (section 4).
- **Commands built** (section 3.2): `new diagram`, `registry adopt`,
  `registry adopt-architecture` (M0), `registry relink`, `registry retire`,
  `registry unlock`, `registry move`, `registry adopt-moves`, `registry move-back`,
  `registry extract` (with `--revert`), `architecture snapshot|copy|verify`, `resolve`,
  `reconcile`, `refresh-blocks`, `copy diagram`, `switch-blocks` (section 7.3.1),
  `transaction …`, `drawio-diff`, `setup-git-diff`,
  `appearance` (version 2, fully transparent; `--check`, `--clear-white`; section 4),
  `index` and `check`, and the read-only Feature Designer JSON interface.
- **Feature Designer** (PR B1–B2b-2b, draw.io C2): Place Diagram (Add Existing, Make New,
  in either format), Edit Diagram (draw.io for a visual diagram), rendering from the
  resolved source, conflict review, refresh of open documents, Update Closed Documents,
  Resolve Interrupted Update, the Explorer rename prompt (section 7.5) and Retire
  (section 7.6).
- **Git:** a repository `.gitattributes` with the one rule `*.drawio.svg diff=drawio -merge`
  (section 11).
- Not present today: any committed `.drawio.svg` diagram.

## 3. Owners, IDs and the registry

### 3.1 Owner kinds and IDs

| Owner kind | Owner reference | Diagram ID | Allocation |
|---|---|---|---|
| `feature` | a feature ID, for example `FD-0001` | `FD-0001-D<n>` (T-97 Phase 1, unchanged) | Phase 1 allocator |
| `document` | a repository document that is not a feature, for example `docs/architecture/system-architecture.md` | `AD-<nnnn>` (architecture/document diagram) (U1) | The same never-reuse allocator: working tree, Git history and registry |

- The ID prefix must match the owner kind.
- **Aliases.** A registry entry may list aliases. A former catalog ID becomes a
  permanent alias of its `AD-` ID and keeps resolving forever (U4).
- IDs and aliases are globally unique: an alias can never be issued as a new ID, and an
  ID is never reused, including after retirement.

### 3.2 Registry

One registry, `designs/diagrams/registry.yml`, is authoritative for identity, owner,
format, category, title, path and lifecycle. It never holds diagram content. It is
written only by `python -m tools.design` commands, each under the registry lock with
compare-and-swap (section 8.1):

- `new diagram` (`--format mermaid-md|drawio-svg`), `registry adopt`,
  `registry adopt-architecture` (M0), `registry relink`, `registry retire`. Adopting a
  `.drawio.svg` needs `--title` (a draw.io file holds no title), and `--feature` when the
  file has no ID yet: the tooling then writes a new, never-used ID into its root cell,
  its only write to a draw.io file besides `new diagram`. A file with unsafe SVG content
  or an E10 problem is not adopted;
- `registry move` and `registry adopt-moves` (PR B2b-2a; `adopt-moves --sha256` binds the
  checksum taken before a rename, PR B2b-2b), through a recorded move transaction and its
  recovery (`transaction complete|undo`; section 7.5). `registry move-back` (PR B2b-2b)
  uses the same records but never writes the registry;
- `registry extract ID --path SOURCE [ID --path SOURCE ...] --snapshot FILE` and its
  guarded undo `registry extract --revert ID --heading ANCHOR [--ordinal N]` (M1-0;
  section 12.2): switch the embedded diagrams of one document to their standalone
  sources and back. Both show a plan and act only with `--confirm TOKEN`.

The read-only commands `architecture snapshot --out FILE`,
`architecture copy (ID ... | --document DOC)` and `architecture verify --snapshot FILE`
(M1-0) record the pre-migration state, print the generated copies that technical-lead
applies, and verify the migration (section 12.2). None of them writes the registry or
anything under `docs/architecture/`.

```text
version: 1
diagrams:
  - diagram_id: AD-0013             # first key on its own line: the Git-history ID scan reads it
    title: One map pan, step by step
    owner: {kind: document, ref: docs/architecture/system-architecture.md}
    format: mermaid-md
    category: sequence
    path: docs/architecture/diagrams/system-architecture_sequence_one-map-pan.md
    aliases: [system-architecture/3-one-map-pan-step-by-step]   # former catalog ID
    status: active                  # active | retired
    created: 2026-11-22
    created_from: null              # or {diagram: <ID>, commit: <hash>, via: <method>}
  - diagram_id: FD-0001-D1          # a visual diagram (draw.io; section 4)
    title: One map pan
    owner: {kind: feature, ref: FD-0001}
    format: drawio-svg
    category: system-architecture
    path: designs/features/diagrams/test1_one-map-pan.drawio.svg
    aliases: []
    status: active
    created: 2026-11-22
```

Rules:

- **Authority.** The registry decides identity, owner, format and path. The in-file
  identity (front matter, or the draw.io root property) is compared with the registry
  and never overrides it.
- IDs and aliases are globally unique; the ID prefix matches the owner kind.
- Paths are repository-relative with `/` separators and must exist with exact case.
- Titles are kept in the registry and, for `mermaid-md`, also in the front matter;
  `check` reports a mismatch.
- **Retirement** sets `status: retired` and `retired: <date>`; the entry stays and the
  ID is never issued again (section 7.6).
- The category list is part of the registry schema (`version: 1`). Adding a category is
  a controlled schema change (a DECISIONS entry, the list in the tooling, tests);
  removing or renaming one requires a version bump and a migration command.
- A generated `designs/index/diagram-index.md` lists every diagram from the registry,
  the catalog and the reference markers, with the columns ID, title, format, category,
  owner, status, path and used by. It is never edited by hand; `index --check` reports
  it stale.

## 4. Formats

One table in the tooling drives validation, resolution, rendering and the editor.

| `format` | Extension | Kind | Editor | Rendering in Markdown | In-file identity |
|---|---|---|---|---|---|
| `mermaid-md` | `.md` | code | text editor, at the Mermaid block | Mermaid copy (T-96) | front matter: `diagram_id`, `title`, and `feature_id` (feature-owned) or `owner_document` (document-owned) (U10) |
| `drawio-svg` | `.drawio.svg` | visual (accepted) | draw.io (pinned, section 10) | image link | root-cell properties of the first page's root cell (the one cell without a parent): `fd_diagram_id`, and `fd_feature_id` (feature-owned) or `fd_owner_document` (document-owned) (U10) |
| `mermaid-embedded` | none (a block inside a document) | code, **transitional** (accepted) | text editor, at the block in the owning document | the document itself | located by owner document + heading anchor + ordinal (renamed headings: U11) |
| `mermaid-mmd` | `.mmd` | code, **reserved** | not accepted yet | Mermaid copy | `%% diagram_id:` lines |
| `dbml` | `.dbml` | code, **reserved** | not accepted yet | to be designed | to be designed |

- **`mermaid-md`**: a standalone `.md` source document with front matter and exactly one
  Mermaid block (today's diagram file format, unchanged).
- **`drawio-svg`** (accepted, PR C1): only for a `.drawio.svg` path in an approved
  folder. One diagram per file and **exactly one page**, because the saved
  image shows whichever page was active when saving. The ID is stored as a property on
  the diagram's root cell, the one cell without a parent on the first page (for a
  feature-owned diagram `<UserObject id="0" fd_diagram_id fd_feature_id>`); the
  `<mxfile>` attribute and the SVG image part are never read for identity. It is visible in
  draw.io's Edit Data; this was the only placement tested that survived repeated draw.io
  saves (an attribute in the SVG image part is lost on the first save; an attribute on
  `<mxfile>` survives but is undocumented and is not relied on). **Light and dark pages
  (DECISIONS 2026-11-30, revised the same day).** Diagrams are fully transparent: no
  panel, no padding. After each save, `appearance` (version 2) rewrites the root `<svg>`
  start tag: only `color-scheme: light dark` (draw.io writes `light`, which pins its
  adaptive colours to light), so lines and text are black on a light page and white on a
  dark one; a page background the author chose is kept, in draw.io's adaptive form; the
  version 1 panel and padding are taken out again; and the marker
  `data-fd-appearance="2"`. When the page has no background, the stale full-size page
  rectangle an earlier save drew for an old white page is removed, the one change outside
  the start tag. The editable diagram and everything else stay byte for byte the same.
  Light or dark is decided by the page's `color-scheme` when it sets one (GitHub, Feature
  Designer), otherwise by the operating system's app mode (VS Code's Markdown preview and
  Mark Sharp). A diagram whose draw.io **Adaptive colors** setting is **None** stays as
  drawn (light) everywhere. The extension always compresses the embedded graph, so
  readable diffs need the diff helper (section 11).
- **`mermaid-embedded`** exists for adoption (stage M0, section 12). It is read-only to
  tools; an entry leaves it when its diagram is extracted (stage M1, `registry extract`).
  The format stays accepted after M1, for `registry extract --revert` and for history,
  with no active entries left once all four documents are extracted (Q4).
- **Reserved** formats are not accepted until a later, separately approved design.
  Adding one means adding a table row and a reader, with no registry migration.
- **Owner in the file (U10).** `owner_document` (front matter) and `fd_owner_document`
  (draw.io root property) hold the repository path of the original owning document, so
  ownership is recorded independently of the file name. Feature-owned diagrams keep
  `feature_id` and `fd_feature_id`. Moving architecture diagrams to draw.io is not part
  of this design and needs a plan of its own.

## 5. Naming and directories

### 5.1 File names

```text
<owner-slug>_<diagram-name>.<ext>
```

The category is not part of the name (DECISIONS 2026-11-29, replacing
`<owner-slug>_<category>_<diagram-name>.<ext>`; `source_name` in
`tools/design/ownership.py`, `file_name` in `tools/design/drawio.py`).

- **`owner-slug`**: the owning feature's file name without `.md` (for a parent feature,
  its folder name), or the owning document's file name without `.md`
  (`system-architecture`).
- **`diagram-name`**: from the title, with the T-94 file-name rules (lower case,
  hyphens, Unicode dashes become `-`).
- **Category** (a registry field, not a name part): from the controlled list
  `system-architecture`, `data-model`, `process`, `sequence`, `state`, `ui`, `legend`,
  `other` (U7). Make New Diagram preselects it from the section where "+" was used and
  lets the user change it; the library's badges and filters use it.
- Example: "One Map Pan" made in `designs/features/test1.md` becomes
  `test1_one-map-pan.md` (Mermaid) or `test1_one-map-pan.drawio.svg` (visual).
- **No renames.** Sources made under the earlier rule keep their names, including the
  14 architecture sources (for example
  `system-architecture_system-architecture_current-state.md`) and feature diagrams
  already in `designs/features/`.
- Collisions are refused: two diagrams of one feature with the same title now get the
  same name even if their categories differ, so Make New refuses the second and asks for
  another title. Names are made once, at creation, and are never parsed for
  identity. A rename (`registry relink`) never changes the ID. The naming rule applies
  to new names only: a moved file keeps any valid name.

### 5.2 Directories

The source lives with its owner.

```text
designs/
  diagrams/
    registry.yml                       the single registry
  features/
    diagrams/                          sources owned by standalone features
    <parent>/diagrams/                 sources owned by a parent feature folder
  index/
    diagram-index.md                   generated from the registry
  templates/
    visual-diagram.drawio.svg          Make New Diagram's starter file (visual)
    diagram.md                         unchanged (Mermaid)
docs/architecture/
  diagrams/                            sources owned by documents (technical-lead)
.gitattributes                         *.drawio.svg diff=drawio -merge
```

- **Sources stay in their approved directories (U12):** document-owned sources in
  `docs/architecture/diagrams/`, feature-owned sources in a `diagrams/` folder under
  `designs/features/`. `registry relink` refuses any other location, and so do
  `registry move`, `registry adopt-moves` and `registry move-back` (section 7.5).
- Document-owned sources in `docs/architecture/diagrams/` are owned and edited by
  technical-lead, like the documents themselves.
- **One write guard for architecture files.** Every file the diagram commands write
  passes one guard that refuses anything under `docs/architecture/`, including
  `docs/architecture/diagrams/`. Changes there are made only through technical-lead's
  documentation workflow. M1 does not change this restriction: the guard is unchanged,
  with no general exception; technical-lead writes the standalone sources and applies
  the generated copies as documentation work (C1, section 12.2).
- **Moves add no exception.** The move tooling (section 7.5) is subject to the
  same guard, with no general or move-specific exception: it never renames, writes or
  adopts anything under `docs/architecture/`, as the source, the destination or an
  intermediate path.

### 5.3 Reuse by several features

- The source keeps its owner's name and location.
- Other features and documents insert a reference (a marker with the ID). Reuse across
  documents happens only through stable IDs (U12). Nothing is copied, renamed or moved;
  the library shows "used by". The only copy is an explicit Save as a Copy in Edit
  Diagram (section 7.3.1), which makes a new diagram and leaves the original unchanged.
- **A reference is not ownership (U10).** Reuse never changes the owner recorded in the
  registry and in the file (`feature_id` or `owner_document`).
- Changing a diagram's owner is a separate, explicit command, not part of this design.

## 6. References, resolution and rendering

### 6.1 Canonical ID references

- A referencing document holds the T-96 marker pair. **The canonical reference is the
  start marker, which holds the ID** (or an alias) and, inside the same HTML comment,
  the fingerprint of the content last generated for that block (U13, section 6.5):

  ```text
  <!-- diagram:start FD-0001-D3 -->
  ...generated lines...
  <!-- diagram:end -->
  ```

- **Everything between the markers is generated** from the registry and the source. It
  is never read back to find a diagram: a path inside a block exists only because
  ordinary Markdown viewers need one, and no command reads a path out of a block. The
  only command that reads a block's content is the explicit "Apply to source" action of
  U13 (section 6.5).
- Former catalog IDs in existing markers keep resolving through aliases; markers are
  not rewritten to the new ID automatically (U4).
- Hand-written images of a `*.drawio.svg` outside a diagram block (Markdown images and
  `<img src>` in hand-written Markdown under `designs/`; plain links are not reported)
  are reported (E13), because a bare path cannot follow a move.

### 6.2 Resolving an ID to a path

One function, `resolve(ID)`, serves `check`, `index`, the library, insert, refresh and
Edit Diagram, so they can never disagree:

1. Look up the ID, or an alias, in the registry. Before stage M0, a catalog ID is still
   found in the architecture catalog. A missing, duplicated or colliding ID or alias is
   an error (E1, E2, E8). Nothing is guessed.
2. Take the registry `path` and check that it exists with exact case (E6 if the file is
   found elsewhere, E7 if not). A `mermaid-embedded` entry is located by owner
   document, heading anchor and ordinal. If that heading is renamed between M0 and M1,
   the reference is reported as broken (E7, with the candidate block it can see) and is
   re-pointed only by an explicit `registry relink`; nothing is guessed and the former
   catalog ID stays an alias (U11).
3. Check the file's in-file identity against the registry (E3 on mismatch).
4. For a referencing document at `D`, the generated link is
   `posixpath.relpath(path, dirname(D))`, percent-encoded.

The JSON interface gains a read-only `resolve` operation; its response version stays 1
and fields are only added.

### 6.3 Keeping generated paths right after moves and renames

A move or rename is handled in **two layers**, never as one transaction (G1 in
[DECISIONS.md](../../designs/DECISIONS.md)):

- **Identity**: the source files and `designs/diagrams/registry.yml`. They change
  first, by `registry relink` (one entry, the file already moved) or by a recorded move
  transaction (`registry move`, `registry adopt-moves`, PR B2b-2a; section 7.5).
- **Generated text**: the captions and links between diagram markers, and
  `designs/index/diagram-index.md`. It is derived from the identity layer afterwards
  (steps 2 to 4 below) and is always safe to redo. `diagram-index.md` is regenerated
  under the lock, never journalled (G4).

A failure in the generated-text layer leaves only stale generated text, which `check`
reports (E14). It never reverses a completed identity change. Generated text is never
derived from an identity change that is not complete: while an unresolved move record
holds a diagram (section 7.5), no block of that diagram is refreshed by any path.

1. `registry relink` changes one registry field, `path` (or `title` with `--title`),
   under the lock with compare-and-swap (section 8.1). No document is touched by this
   step. A move transaction changes `path` for each moved entry in the same way, and
   also touches no document.
2. Every block for that ID is now stale, because its generated content differs from
   what `resolve` produces. The registry fields that shape a block (title, path) count
   as part of the source, so an untouched block after a relink is case 1 of
   section 6.5 (source changed, copy untouched). A block whose marker has no
   fingerprint yet is refreshed only when that is lossless (section 6.5, "Markers
   without a fingerprint").
3. Refreshing:
   - **open documents without unsaved changes**: Feature Designer applies a guarded
     refresh edit (base SHA-256, line count and document version must match) that
     rewrites only the lines between that ID's markers;
   - **open documents with unsaved changes**: an "out of date" notice with a Refresh
     button; nothing is written until the user clicks;
   - **closed documents**: `python -m tools.design index`, which rewrites only the lines
     between markers, in files without a structural problem (T-96 rule), or the
     explicitly confirmed `refresh-blocks` update with its own record
     ([designs/README.md](../../designs/README.md#interrupted-updates-of-closed-documents)). For
     a move, this is a separate update chained after the identity layer, never part of
     the move record.
   - Only case 1 blocks are refreshed automatically. A block with a manual
     modification (cases 2 and 3) is never refreshed by any of these paths
     (section 6.5).
   - **Copies in `docs/architecture/` documents** are never refreshed by any of these
     paths (C1, section 6.4): `check` and `index --check` report them, and technical-lead
     applies the output of `architecture copy`.
4. Until refreshed, `check` reports E14, and Feature Designer still shows the right
   diagram, because it resolves by ID, not by the stale path.

### 6.4 Generated representations: one authority (U3, U5)

After extraction, the standalone source is the **only authoritative, editable version**
of a diagram. Mermaid kept inside an architecture page, or any other document, is a
**generated representation** of that source, not a second diagram. The system:

1. tracks each generated block by its stable diagram ID (the start marker);
2. refreshes it when the source changes, automatically only in documents without
   unsaved changes and only the lines between that ID's markers, listing every
   refreshed document in a notification (U5). **Exception for `docs/architecture/`
   documents (C1):** their copies are never refreshed automatically, because no tool
   writes there. When a source changes, `check` and `index --check` report the copy (out
   of date, fingerprint only, or a conflict E15), `index` only warns, and technical-lead
   applies the exact text printed by `python -m tools.design architecture copy`
   (report-and-apply); `check` and `architecture verify` then prove the result;
3. preserves the existing appearance and Mermaid content during migration
   (sections 6.6 and 12.2);
4. detects manual modifications to generated content (section 6.5);
5. never silently overwrites manual or unsaved changes;
6. reports conflicts clearly (E15) and offers a safe way to reconcile them
   (section 6.5).

Generated blocks are never counted as diagrams: the catalog lists each diagram once, by
its registry ID (U9, section 12.2).

### 6.5 Generated-content fingerprints (U13)

U13 supersedes T-96 decision 2 ("check compares the whole block … not a fingerprint").

**Fingerprint.** The start marker stores, inside its HTML comment, a fingerprint of the
content last generated for that block, for example:

```text
<!-- diagram:start AD-0013 sha256:<first 16 hex digits> -->
```

- It is invisible in rendered Markdown and backward compatible: markers without a
  fingerprint keep working, and existing IDs and aliases keep resolving.

**Three-way classification.** For each block, compare three things:

- `F`: the fingerprint in the marker (the content last generated);
- `B`: the block's current content;
- `G`: the content the source would generate now. The "source" includes the registry
  fields that shape the block (title, path), so a relink changes `G`.

`≡` means "equal content, ignoring only line endings" (below).

| Condition | Case | Meaning | What happens |
|---|---|---|---|
| `B ≡ F` and `G ≡ F` | current | nothing changed | nothing |
| `B ≡ F` and `G ≢ F` | **case 1** | source changed, copy untouched (includes a relink) | refreshed; the **only** case refreshed automatically, and only in documents without unsaved changes (section 6.3, U5) |
| `B ≢ F` and `G ≡ F` | **case 2** | manual edit, source unchanged | conflict E15 (manual edit) |
| `B ≢ F` and `G ≢ F` | **case 3** | both the block and the source changed | conflict E15 (distinct message: both changed) |
| `B ≢ F` but `B ≡ G` | special case (checked before cases 2 and 3) | the block was edited to exactly the new output | no conflict; the fingerprint is simply updated |

A conflict is never overwritten automatically and is never refreshed by `index` or
Feature Designer.

**Exact comparison** (clarified 2026-11-22, item 25 of the
[diagram library decisions](../../designs/DECISIONS.md#2026-11-22-t-97-diagram-library--visual-and-code-first-diagrams-approved-by-the-user)).

- **Content is compared exactly.** The only normalisation is line endings (CRLF and
  LF), for every diagram type.
- **Indentation and blank lines are never ignored**, even where the diagram would
  render the same: they matter for readability, maintainability and future Mermaid
  versions. There is no diagram-type allow-list.
- **Mark Sharp.** Its known reformatting of generated blocks in feature documents is
  reported as a conflict (E15) and reconciled explicitly; Discard manual change restores
  the generated content.
- **A more permissive rule** for Mark Sharp compatibility may be adopted only after
  tests demonstrate the exact need, and only with the user's explicit approval. No such
  rule is part of this design.

**Reconciliation (cases 2 and 3).** There are two actions. Both show a diff and require
explicit confirmation; neither is applied to a document with unsaved changes without
the user's click; each is one undoable step.

1. **Discard manual change.** Shows the diff of what will be lost, then regenerates the
   block from the source.
2. **Apply to source.** Previews the diff to the source. Before writing, it verifies
   that the source has not changed since the preview (by comparing its hash); if it
   changed, it stops and the preview must be made again. It then regenerates the block.
   - **Architecture (document-owned) sources** change only through technical-lead's
     documentation workflow. Feature Designer does not write them; it prepares the
     proposed change for that workflow. Reconciliation never writes under
     `docs/architecture/`: the write guard of section 5.2 refuses it.
   - **Feature-owned sources** follow ownership and the existing editing safeguards:
     the guarded edit with base hash, the unsaved-edit rules, and only the owner's
     file.

**Markers without a fingerprint** (blocks generated before U13). Such a marker gives no
record of what was generated, so a hand edit cannot be told from a stale copy. The
block is therefore:

- **migrated only when that is lossless**: when the block is exactly what its source
  generates now, only the start marker gains its fingerprint and the content is
  unchanged;
- otherwise **preserved and reported as E15** ("generated before fingerprints"); it
  changes only through explicit reconciliation (Discard manual change or Apply to
  source, above).

Nothing is overwritten on the assumption that it is a stale copy.

### 6.6 Rendering in Markdown

| Where | Content between the markers |
|---|---|
| Feature documents, `mermaid-md` | Caption (title linked to the source, ID, "generated copy; edit the source") plus the Mermaid copy, with each blank source line written as the comment line `%% (blank line)` (T-98) |
| Feature documents, `drawio-svg` | Caption (title linked to the source, ID, "generated image link; edit the diagram in draw.io, not this block") plus `![<title>](<relative path>)`, as one Markdown paragraph (the block has no blank line); stale only when the title or path changes (E14 for a stale image path), never when content changes. Apply to source is refused for visual diagrams; Discard manual change works |
| Architecture documents (from stage M1) | The Mermaid copy only, with an HTML comment naming the ID and source, so the rendered page is unchanged (U3). No caption. Written verbatim (U14): blank lines stay blank |

- **Feature documents** keep the T-96 rule that each blank source line is written as a
  Mermaid comment line, so the block stays contiguous for Mark Sharp. Since T-98 the
  comment line is `%% (blank line)` (the T-96 bare `%%` drew a `%%` node in flowcharts
  and broke ER diagrams; see the DECISIONS entry "T-98"). When a block is read back
  (Apply to source), both `%% (blank line)` and the old bare `%%` become a blank line
  again; Apply to source refuses a source that itself contains a `%% (blank line)` line.
- **Architecture documents (U14).** U14 supersedes T-96 decision 3 for architecture
  documents. From M1, generated copies in `docs/architecture/` documents are
  byte-for-byte the source's Mermaid lines: blank lines are **not** replaced, neither by
  the T-96 `%%` nor by T-98's `%% (blank line)`. Reason: 7 of the 14 architecture
  diagrams contain blank lines, and the placeholder exists only because Mark Sharp,
  used for `designs/`, truncates a block at a blank line; architecture documents are
  not edited with Mark Sharp. The region that replaces the embedded block is exactly:

  ````text
  <!-- diagram:start <ID> sha256:<fingerprint> -->
  <!-- generated copy of <ID> from diagrams/<file>.md: edit the source, not this copy -->
  ```mermaid
  <the source's Mermaid lines, verbatim>
  ```
  <!-- diagram:end -->
  ````

  The start marker holds the canonical ID (not the alias) and the U13 fingerprint of
  the generated lines (the comment line, the fence lines and the Mermaid lines). The
  source path is relative to the document. The fence is the source's own; the tooling
  refuses to generate a copy whose fence would differ. The hand-written legend
  paragraph above the diagram stays outside the region. Deleting the start marker,
  comment and end marker lines gives back the document exactly as it was before M1
  (`architecture verify`, V4).

### 6.7 Rendering in Feature Designer

- Every diagram block renders **from its resolved source**, not from the Markdown copy.
- Every diagram block carries an **Edit Diagram** button in its upper-right corner.
- If the Markdown copy differs from the source, a small "copy out of date" badge is
  shown. A block with a manual modification (case 2 or 3) is marked as a conflict and
  offers Discard manual change and Apply to source (U13, section 6.5).
- Visual images are shown through webview URIs with `?v=<mtime>`; `designs/` is added
  to the webview's local resource roots (read-only). The content security policy is
  unchanged, and SVG is shown only through `<img>`. Instead of the image, a placeholder
  says why when the source is missing (E7), not a valid one-page draw.io diagram (E10) or
  has unsafe SVG content (section 9).

```text
+--------------------------------------------------- [Edit Diagram] -+
|                                                                    |
|      diagram rendered from its resolved source                      |
|                                                                    |
+--------------------------------------------------------------------+
  One map pan · AD-0013 · source: docs/architecture/diagrams/...   [copy out of date]
```

## 7. Workflows

### 7.1 + → Place Diagram → Add Existing Diagram

- The searchable library, under a Place Diagram submenu, in three groups:
  architecture/document diagrams; feature diagrams by owner, with format badges; and
  problems (missing, ambiguous, moved or retired diagrams), shown but not insertable.
- Inserting adds a reference by ID through the existing guarded `insert`. Nothing is
  copied, and the owner is unchanged.

### 7.2 + → Place Diagram → Make New Diagram

1. The dialog asks for a name, a category (preselected from the section) and a format
   (Mermaid or visual draw.io; DBML shown as "later").
2. The owner is the open feature, shown read-only. Another owner only through the
   explicit **Change owner…** action, which offers only valid, existing owners and asks
   for a confirmation naming both.
3. Feature Designer runs `python -m tools.design new diagram` (owner, title, format,
   category). It creates the source document and the registry entry safely
   (section 8.1) and returns JSON. It never stages, commits or pushes. A visual diagram
   starts from the transparent template and is created already adapted (version 2:
   fully transparent, following light and dark pages; section 4).
4. It inserts the reference with the guarded `insert`. If the document changed in the
   meantime, the insert is refused; the diagram stays complete and registered, appears
   in the library, and the user is told to place it again.
5. It opens the source in its editor: the text editor at the Mermaid block, or the
   pinned draw.io beside the document (subject to section 10).

### 7.3 Edit Diagram

- Resolve the ID (or alias) through the registry, then open the authoritative source in
  the format's editor:
  - `drawio-svg`: `vscode.openWith(uri, "hediet.vscode-drawio-text")`;
  - `mermaid-md`: the text editor at the Mermaid block;
  - `mermaid-embedded` (transitional): the owning document at its block.
- A diagram owned elsewhere opens its original source, never a copy, unless the user
  chooses Save as a Copy (section 7.3.1).
- A missing, ambiguous, moved or retired diagram shows its catalogued error with the
  fix (section 9).

#### 7.3.1 Copy on edit (DECISIONS 2026-11-30)

- **When it asks.** Edit Diagram on a feature-owned diagram used in **two or more**
  feature documents (open documents counted in their current, possibly unsaved, text)
  first asks: **Update Everywhere** (the original opens, as above) or **Save as a
  Copy…**. A diagram used in one document opens directly. Architecture, retired and
  missing diagrams are never copied.
- **The copy** is a new registered diagram with its own stable ID, owned by the feature
  being edited, with the original's format and category, and
  `created_from: {diagram: <the diagram it was copied from>, commit: <HEAD>, via: copy}`
  (section 3.2). The user names it and ticks the documents that should use it; only
  those switch, every other document keeps the original, which is never changed. The
  copy then opens in its editor.
- **Names** use `__` between names: 1st copy `<original>__<copy 1>`, 2nd
  `<original>__<copy 1>__<copy 2>`, nth (n ≥ 3) `<original>__<n-2>__<copy n-1>__<copy n>`
  (the 6th is `original__4__copy-5__copy-6`). `<original>` is the original source's file
  name without its extension. The history comes from the `created_from` links, never
  from parsing names; an existing name is refused (`tools/design/copies.py`).
- **Switching blocks.** Open documents switch in their editor, one undoable unsaved
  edit each (designer op `switch`). Closed documents are switched by `switch-blocks`
  as one recoverable update: a `refresh-blocks`-style record with `tool: switch-blocks`
  and the two IDs, completed or undone with Resolve Interrupted Update (E16;
  `switch` in `tools/design/transactions.py`). Blocks with a manual change (E15),
  documents open in another window and documents held by an unresolved update are never
  switched. If a switch fails after the copy was made, the copy stays registered and the
  message names each document not switched.
- **Commands.** `python -m tools.design copy diagram ID --feature FD-nnnn --title NAME [--json]`
  and `python -m tools.design switch-blocks --from ID --to COPY --file PATH --expect SHA256 ... [--json]`;
  designer operations `copy-plan` (read only) and `switch` (edits only).

### 7.4 Saving a source (sync)

A debounced file watcher covers the registered `mermaid-md` sources (Markdown under
`designs/` and `docs/architecture/`), `designs/**/*.drawio.svg` and `registry.yml`.

| Event | Feature Designer | Markdown written? |
|---|---|---|
| A source is saved (either format) | Every open view re-renders that diagram at once, from source | Visual: never (the image link points at the source). Mermaid: copies refreshed automatically (U5), never in a document with unsaved changes and never over a manual modification |
| Title or path changed (relink) | Marks captions and links out of date | Documents without unsaved changes only (section 6.3) |
| Registry changed outside Feature Designer | Reloads the library and re-resolves | No |

- For Mermaid copies, the refresh after a save is automatic in documents without
  unsaved changes: only the generated lines are rewritten, and every refreshed document
  is listed in a notification (U5). Documents with unsaved changes get a banner and a
  Refresh button. Only untouched blocks (case 1 of section 6.5) are refreshed; blocks
  with a manual modification (cases 2 and 3) are reported as conflicts (E15, U13) and
  left unchanged.
- Copies in `docs/architecture/` documents are not refreshed by Feature Designer or by
  `index` (C1, section 6.4): `check` and `index --check` report them and technical-lead
  applies the output of `architecture copy` (report-and-apply).
- `index` covers every feature document, including closed ones; `check` reports any
  stale copy.
- Feature Designer never writes a diagram source.

### 7.5 Rename or move (relink)

- **References never break**, because documents reference IDs, not paths.
- **Two layers** (section 6.3). The commands below change only the identity layer: the
  source files and the registry. Generated captions, links and the diagram index follow
  afterwards and are never part of a move record.
- **Scope.** Moves cover registered, active `mermaid-md` and `drawio-svg` sources owned
  by features (G12; draw.io C1). The validation and the records are format-neutral; a
  case-only rename of a visual source goes through the intermediate
  `.<ID>.move.drawio.svg`, and adopting an observed rename checks that the destination
  is a readable one-page diagram. Decisions G1 to G12 are recorded in
  [DECISIONS.md](../../designs/DECISIONS.md).

**Commands.** `registry relink` exists unchanged. `registry move` and
`registry adopt-moves` exist (PR B2b-2a). `adopt-moves --sha256` and
`registry move-back` (mode restore: renames only, the registry is never written;
Complete is refused if the registry changed) exist (PR B2b-2b).

| Command | When | What changes |
|---|---|---|
| `registry relink ID --path P` | One source was already moved, by hand | One entry's `path`, under the lock with compare-and-swap, after checking that the file at `P` holds the ID. No record is written |
| `registry adopt-moves [--from A --to B [--sha256 HEX] ...]` | Sources were already renamed by VS Code, Git or another program (observed renames, G2) | The registry only, for a batch, after validating identity and content at each destination (with `--sha256`, also the bytes from before the rename). Without arguments: every unambiguous E6 match |
| `registry move ID\|PATH --to PATH [...]` | The tooling renames the files itself (tool-initiated) | The source files and the registry, as one recorded move transaction, for a batch |
| `registry move-back --from NOW --to REGISTERED [--sha256 HEX] [...]` | Sources were renamed and the registry still names their old paths; the user chose to move them back | The source files only, renamed back to their registered paths as one recorded move (mode restore). The registry is never written; Complete is refused if the registry changed since the move was prepared |

- `registry move` is command-line only (G10). Moving files back after an observed
  rename is a tool-initiated move (G2), `registry move-back`. It moves back only files
  inside the approved `diagrams/` folders; a file moved elsewhere (or under
  `docs/architecture/`) is moved back with VS Code's Undo or by hand.
- **`registry relink` keeps its behaviour and guarantees**: one entry, the approved
  directory of the owner kind, `--title` and `--heading` as below, and no record. Its
  only new refusal: while an unresolved move record exists, it is refused like every
  other registry writer (section 8.1).
- Feature Designer's JSON interface has read-only `move-plan` (a batch → its plan and a
  confirmation token; modes move, adopt and restore) and `moved` (the E6 matches)
  operations (PR B2b-2a; mode restore and `rename-preview`, the snapshot taken before a
  rename, PR B2b-2b). Its response version stays 1 and fields are only added.

**Validation of a batch.** The whole batch is validated before anything is written. Any
problem refuses the whole batch, and nothing is changed.

- Each old path or ID resolves to exactly one active registered entry, or is a folder
  that contains some. Retired entries are listed and never moved (a folder move that
  would have to carry one is refused; see Folders below).
- **Identity and content are preserved.** Only `path` changes. The ID, owner, title,
  category, aliases, `created_from` and the source bytes stay the same. A move never
  creates an alias, because aliases are former IDs (U4).
- **Identity and content at the destination are validated** before a rename is
  adopted. The file must hold the ID and the owner the registry records (E3
  otherwise), and must be a well-formed source (`mermaid-md`, or a readable one-page
  `drawio-svg`). When the caller knows the
  bytes from before the rename (as Feature Designer does, PR B2b-2b), their SHA-256 must also
  match. For `registry move`, each source must still have the bytes it was planned
  with.
- **Approved directory (U12).** A destination must be in a `diagrams/` folder under
  `designs/features/`.
- **Collisions.** Each of these is refused:
  - an occupied destination (other than the file itself, in a case-only rename);
  - two equal destinations;
  - destinations equal when letter case is ignored, on every platform, because the
    repository must work on Windows (G7);
  - a destination equal to another entry's registered path;
  - overlapping folder moves (a folder moved into itself, or into another folder of the
    same batch);
  - an ambiguous identity: the ID found at two or more unregistered paths. The
    candidates are listed, and nothing is guessed (section 6.2).
- **An unrelated destination is never overwritten.** Every rename fails if its
  destination exists.
- **Links.** There may be no symbolic link or junction on the way to either path, and
  the moved item itself may not be a link.
- **Concurrency.** The B2b-1 registry lock, the Git-busy check and the conservative
  window presence are reused. For `registry move`, a source that is open with unsaved
  changes in any Feature Designer window is refused. Destination paths are checked
  too.

**Folders (G8).** Registry operations cover registered sources only. A folder move
never silently moves, overwrites, deletes or otherwise touches unrelated files.

- **Adopting a folder rename** that the user already made: only the registry follows,
  for the registered sources found under the new folder. Unregistered files there are
  reported as today (E5), not adopted.
- **Initiating a folder move** with `registry move FOLDER --to FOLDER`: only registered
  sources are moved, one file at a time, through real directories only. The command is
  refused when the folder holds anything else that would have to move with them, for
  example an unregistered file, a retired entry's file or another folder. The old
  folder is not deleted.
- Renaming a feature document or a parent feature folder changes no diagram ID and no
  owner, because owners are feature IDs. Sources inside a renamed `<parent>/diagrams/`
  folder are part of the batch. Feature documents themselves are handled by `index`
  (T-94, unchanged).

**Case-only renames (G7)** (for example `A.md` → `a.md`). `registry move` renames
through a recorded intermediate (temporary) path in the same folder, so an
interruption between the two steps is recoverable. `registry adopt-moves` recognises
a case-only rename made by another program as the same file. In both cases the
registry takes the exact new case, so `check`'s exact-case rule passes.

**Held paths (G9).** A source, destination or intermediate path, or a document, that
is held by an unresolved record is protected:

- **Prevented** wherever the tooling allows it. `registry move`,
  `registry adopt-moves` and `registry move-back` refuse a held path and name the
  record.
- **Where prevention is unavailable**: VS Code's pre-rename event cannot cancel a
  rename, and Git and other programs are not intercepted. Feature Designer warns (PR
  B2b-2b), and recovery treats the path conservatively: it reports it as missing and
  never writes it or its new path.
- There is no "relocate record" action.

**The move record** (PR B2b-2a). `registry move`, `registry adopt-moves` and
`registry move-back` keep a durable record in `designs/diagrams/.transactions/`, which
they share with the B2b-1 `refresh-blocks` updates:

- **Format.** Move records are version 2, with an explicit tool (`registry-move`) and
  explicit operation types: `rename` (from, to, expected SHA-256) and `registry` (the
  exact original and replacement registry bytes, with their SHA-256). A move-back
  record (mode restore, PR B2b-2b) has renames only and no `registry` operation: it
  records the registry's SHA-256 and never writes the registry. `refresh-blocks` keeps
  writing its existing version 1 records, unchanged. Both versions are read and
  recovered independently.
- **Write sets.** Each tool has a narrowly scoped write set. `registry-move` may touch
  only feature-owned sources (`.md` or `.drawio.svg`) under `designs/features/**/diagrams/` and
  `designs/diagrams/registry.yml`. `refresh-blocks` is unchanged and may touch feature
  documents only. Neither may write under `docs/architecture/` (section 5.2).
- **Version 1 records** (B2b-1) stay readable and recoverable, with their semantics
  unchanged. Unknown versions and malformed records fail safely: they cannot be used,
  only abandoned, and until then they block writers as in B2b-1.
- **Order.** `registry move` records every rename, then the registry replacement, and
  then carries them out in that order. Each rename is a compare-and-swap: the `from`
  path must have the expected bytes, and the `to` path must be absent. Each rename is
  verified afterwards. `registry adopt-moves` records the renames as facts that have
  already happened and then replaces the registry. In both cases `diagram-index.md` is
  regenerated afterwards.
- **While a move record is unresolved,** no other command writes the registry, and no
  generated text for its diagrams is refreshed. Recovery never overwrites a registry
  change that it did not make.

**Recovery.** `check` reports an unresolved move record as E16. It is resolved with the
existing `transaction status|complete|undo|abandon` commands, which show the effect
first and act only with the confirmation token they print.

- **Per-rename states.** Each rename is judged only by what is on disk:
  - at the old path;
  - at the new path;
  - at the temporary path;
  - at both paths;
  - at neither path;
  - changed, when the bytes differ from the expected bytes.
- **Registry states.** The registry is judged as the original, the replacement, or
  changed.
- **Complete** finishes the renames still at the old or temporary path with their
  expected bytes, then writes the registry replacement. It is refused unless the
  registry is still the original or already the replacement. For a move-back record it
  writes no registry and is refused if the registry changed since it was prepared.
- **Undo** renames back the files at the new or temporary path with their expected
  bytes, when the old path is free, and restores the registry original only when the
  registry is exactly the replacement. For an adopted (observed) move, Undo restores
  only the registry. The files stay where they were put, and E6 is reported again.
- Both actions are explicit, guarded (lock, Git check, presence, token) and idempotent,
  and can be repeated after an interruption of their own. A file at both paths, at
  neither path or changed is never overwritten or deleted. It is left alone, and the
  move is reported as partly done.
- A failed or refused reference refresh never reverses a completed identity move. The
  stale text is reported as E14.
- A record is kept until it is explicitly resolved.

**No atomicity is claimed.** A move is a recoverable transaction, not an atomic
multi-file operation. Partial states are possible, and they are always recorded and
reported. Limits, as for B2b-1:

- A program that does not use this tooling can still change a path between its last
  check and the rename.
- A rename can fail on Windows, for example when a file is locked by an antivirus or
  an indexer. This is treated as a failed operation: the renames already done are
  rolled back, or the move is reported as partly done.
- The tooling never stages or commits, so Git shows a move as a delete and an add until
  it is staged.

**Architecture sources (G5).** Document-owned sources in `docs/architecture/diagrams/`
are excluded from moves. They are never moved, adopted or prompted for, and a rename
into, out of or within `docs/architecture/` never changes the registry. `check` keeps
reporting E6 until the main conversation runs `registry relink` after technical-lead's
documentation change. The write guard of section 5.2 is unchanged and has no exception
for moves. Feature Designer shows a notice for such a rename instead of a prompt.

- **Inside VS Code** (PR B2b-2b): an Explorer rename or move of registered
  feature-owned sources (one file or a folder) gives **one modal prompt per batch**
  (C6, R2), in the window where the rename happened, with four choices:
  - **Not now**: listed first and focused; Escape, Cancel and closing the prompt are
    also Not now. Nothing is written;
  - **Update the registry**: the `registry adopt-moves --sha256` path, with the checksum
    taken before the rename;
  - **Update the registry and N closed documents**: the same, then the Update Closed
    Documents confirmation;
  - **Move the files back**: `registry move-back`; the registry is unchanged.

  No writing choice is a default. A registered source moved out of the workspace gets
  a notice and no prompt. Other windows never prompt; they see the registry change and
  refresh their open documents (section 6.3).
- **Outside VS Code** (Git, file explorer), and after Not now, `check` and `resolve`
  match the missing registered path to the unregistered file with the same in-file ID
  and report it as moved (E6). The message gives the exact `registry relink` command
  and the batch form `registry adopt-moves`, and lists all candidates when there is
  more than one. Feature Designer shows the status-strip row
  "N moved sources: registry not updated" in every window, also after a restart, and
  the command **Review Moved Diagram Sources…** opens the same prompt. A missing source
  with no candidate (E7) is never relinked automatically.
- **Title only**: `registry relink --title` updates the registry title (and the
  `mermaid-md` front matter of a feature-owned source); captions are refreshed as
  above. For document-owned diagrams the write guard of section 5.2 applies:
  - a **standalone source** in `docs/architecture/diagrams/`: the registry is updated
    only when the source already has that title (technical-lead changes the file
    first);
  - an **embedded diagram** (`mermaid-embedded`): only the registry changes.
- The owner never changes on a move. `relink` accepts only the approved directory of
  the owner kind: `docs/architecture/diagrams/` for document-owned sources, a
  `diagrams/` folder under `designs/features/` for feature-owned sources (U12).
  `registry move`, `registry adopt-moves` and `registry move-back` accept only the
  latter (G5).
- A transitional `mermaid-embedded` entry whose heading was renamed is reported (E7)
  and re-pointed only by an explicit `registry relink` (U11).

### 7.6 Retire

- `registry retire <ID>` first lists every reference: diagram blocks, `created_from`
  links and, for a visual diagram, hand-written image links (E13).
- It requires explicit confirmation: `--confirm` on the command line; in Feature
  Designer (draw.io C2), **Retire…** on a block or the command **Retire Diagram…** shows
  the references in a modal, also naming open documents with unsaved changes, lists them
  again just before retiring (and asks again if they changed), and retires only through
  `registry retire --confirm`. It works for both formats. Architecture (document-owned)
  diagrams are refused there with a message: they are retired only through
  technical-lead's documentation workflow.
- It then sets `status: retired` and `retired: <date>`. Deleting the file is a separate,
  optional step.
- Remaining references render a retired-diagram notice and are reported (E11). The ID is
  never issued again.

### 7.7 Extract to diagram source (features)

A feature document that contains a real embedded Mermaid diagram gets an explicit
**Extract to diagram source** action, per diagram and confirmed by the user. It creates
the source, registers it and replaces the block with a reference. Until warning levels
exist (T-97 Q4), `check` reports embedded diagrams in features as advisory.

## 8. Safety

### 8.1 Safe creation

`new diagram` runs these steps, in order, under a registry lock:

1. **Take the lock.** Create `designs/diagrams/.registry.lock` (git-ignored). The
   running command holds an operating-system lock on that file, which the system
   releases when the process ends, however it ends; the file records the process ID
   and the computer. If another command holds the lock, refuse with "another diagram
   command is running".
   - **A lock is never broken automatically.** `python -m tools.design registry unlock`
     removes a leftover lock file only after verifying, by taking that operating-system
     lock itself, that no process holds it, only on the same computer, and only with
     `--confirm`.
   - A held, foreign (other computer) or unreadable lock is always kept.
2. **Read and validate the registry and remember its SHA-256.** Refuse if the registry
   has problems.
3. **Allocate the ID** with the never-reuse allocator, now also counting registry IDs
   and aliases, and the decoded root-cell IDs of draw.io files in the working tree and
   in the committed history (read with `--no-textconv`).
4. **Create the source exclusively.** Write a temporary file in the same folder, then
   link it to the final name with an operation that fails if the name exists. The file
   appears whole or not at all and is never overwritten.
5. **Update the registry by compare-and-swap.** Write the new registry to a temporary
   file, check that the registry still has the remembered SHA-256, then replace it
   atomically (`os.replace`). A round-trip YAML writer (`ruamel.yaml`) keeps comments and
   order and appends the entry.
6. **Roll back on any failure in steps 4–5**: delete only the file this command created
   in step 4, leave the registry as it was, release the lock and exit with code 2,
   saying what happened.

The result is all or nothing: the file and its entry, or neither. A crash between
steps 4 and 5 can leave an unregistered file, which `check` reports with
`registry adopt <path>` as the fix. It never leaves a registry entry without its file.
`relink` and `retire` use the same lock and compare-and-swap.

`registry move`, `registry adopt-moves` and `registry move-back` (section 7.5; PR
B2b-2a and B2b-2b) use the same lock and the same registry compare-and-swap (move-back
never writes the registry), and keep a durable record. Unlike `new diagram`, they are
**not** all or nothing: they are recoverable, and partial states are reported. While a
move record is unresolved, every other registry writer (`new diagram`, `relink`,
`retire`, `adopt`, `extract` and further moves) is refused and names the record. This
way, recovery never meets a registry change that it did not make.

`registry extract` and `registry extract --revert` (M1-0) change only the registry: one
compare-and-swap replacement for the whole document, after the plan has been validated
again inside the lock; nothing is written if any check fails. They then write the
diagram index inside the lock.

### 8.2 Never overwriting unsaved edits

- **Feature Designer** edits a document only through a single, undoable WorkspaceEdit
  carrying the base SHA-256, line count and document version. It never edits a document
  with unsaved changes automatically.
- **`index`** writes files on disk. If one of them is open with unsaved changes, VS Code
  does not discard them: it reports that the file changed on disk when the user saves.
  Feature Designer's Refresh button is the recommended path for open documents; the
  README asks users to save open documents before running `index`.
- **Manual modifications are never overwritten silently.** A generated block that was
  changed by hand is a conflict (E15, U13); only the user's explicit, confirmed Discard
  manual change or Apply to source resolves it (section 6.5).
- **Diagram sources are never written by `index` or `refresh`, and Feature Designer
  never writes a document-owned source.** draw.io writes `.drawio.svg`; the user writes
  `mermaid-md`; only `new diagram` creates sources, and only exclusively. The one
  exception is U13's Apply to source for a **feature-owned** Mermaid source: confirmed
  after a diff preview, refused if the source's hash changed since the preview, and
  applied as a guarded edit to the owner's file only. For a document-owned source,
  Apply to source only prepares the proposed change for technical-lead's documentation
  workflow.

## 9. Error catalogue

Every message names the file and line where possible, and the fix. Exit codes are
unchanged from T-97 Phase 1 (decision 4 in [DECISIONS.md](../../designs/DECISIONS.md)).
`<ID>` stands for a feature diagram ID (`FD-0001-D3`) or a document diagram ID
(`AD-0013`); "alias" means a former catalog ID.

| Code | Situation | Message (shortened) |
|---|---|---|
| E1 | ID or alias referenced, found nowhere | `AD-0099 is not in the registry as an ID or an alias` (before M0: "or the architecture catalog"), plus "did you mean" |
| E2 | Same ID, or same alias, twice in the registry | `FD-0001-D3 is registered twice (lines 12 and 31)` / `system-architecture/3-one-map-pan-step-by-step is an alias of two entries (lines …)` |
| E3 | The registered file's in-file identity differs (front matter, or a draw.io file's root cell) | `…x.drawio.svg holds FD-0001-D4 but the registry maps FD-0001-D3 to it` |
| E4 | Unregistered source (a Mermaid `.md` or a `.drawio.svg` source) whose ID belongs to another, registered path | `…copy.md is a copy of FD-0001-D3 (…original): create diagrams with python -m tools.design new diagram` |
| E5 | Unregistered source (a Mermaid `.md` or a `.drawio.svg` source) with an unknown, invalid or no registered ID | `…x.md: FD-0001-D9 is not registered: run registry adopt … --category <category>` / a `.drawio.svg` without an ID: `… run registry adopt … --category <category> --title <title> --feature <FD-nnnn>` |
| E6 | Registered path missing, file found elsewhere; also the batch form, and the ID found at several unregistered paths (ambiguous: all candidates are listed, and nothing is adopted). For a document-owned source, the fix is technical-lead's documentation workflow (G5) | `AD-0013 moved to …: run registry relink AD-0013 …` / `FD-0001-D3 moved to …: run registry relink …; to update the registry for every moved feature-owned source at once, run registry adopt-moves (or --from … --to … for this one)` / `FD-0001-D3 is at 2 unregistered paths (…, …): nothing is guessed; relink it explicitly` |
| E7 | Registered path missing, not found (for `mermaid-embedded`: the block is not found at its owner document, heading and ordinal, for example after a heading rename; U11) | `FD-0001-D3's source … does not exist` / `AD-0013: no diagram at system-architecture.md#<anchor> (block 1); candidate: line …; run registry relink AD-0013 …` |
| E8 | An ID and an alias collide (for example a former catalog ID issued or registered as an ID) | `… is both a registry ID and an alias of AD-0010` |
| E9 | Owner does not exist, or the ID prefix does not match the owner kind | `FD-0002-D1 is owned by FD-0001 in the registry: the ID prefix must be the owner's` / `AD-0003 is owned by a feature: AD- IDs belong to document owners` |
| E10 | Visual file has more than one page or no decodable graph (also: not an SVG, too large, nested too deeply, an invalid graph); any page background, including none, is accepted (DECISIONS 2026-11-30) | a specific message for each, for example `… has 2 pages; a visual diagram has exactly one page …` |
| E11 | Reference to a retired diagram | `FD-0001-D3 was retired on …` |
| E12 | Lock held, or registry changed during a command | `another diagram command is running` / `the registry changed while creating …; nothing was written` (a leftover lock is removed only with `registry unlock --confirm`, section 8.1) |
| E13 | Hand-written image of a `.drawio.svg` (a Markdown image or `<img src>`) in hand-written Markdown under `designs/`, outside a diagram block; plain links are not reported | `…md line 40 links …x.drawio.svg directly: use a diagram block (FD-0001-D3) so the reference survives moves` |
| E14 | A generated path in a block no longer matches the registry (for a visual diagram: its image path) | `stale image path in the FD-0001-D3 block of …md: expected …; run index or Refresh` |
| E15 | Generated content changed by hand (U13): case 2, the block differs from its fingerprint and the source is unchanged; or case 3, the block and the source have both changed; or a block without a fingerprint that differs from what its source generates now ("generated before fingerprints") | Case 2: `…md line 52: the AD-0013 block was edited by hand (n lines changed: …); the source is unchanged; not refreshed. Choose Discard manual change or Apply to source` / Case 3: `…md line 52: the AD-0013 block was edited by hand and its source has also changed since the block was generated; not refreshed. Review both diffs, then choose Discard manual change or Apply to source` |
| E16 | An unresolved or unreadable transaction record: an interrupted `refresh-blocks` update of closed documents (PR B2b-1), or an interrupted move record, with each rename's state (PR B2b-2a; move-back records, PR B2b-2b; section 7.5) | `an update of closed documents was interrupted (committing) and holds 2 document(s): …; nothing is written to those documents until it is resolved: run python -m tools.design transaction status` / `a registry move was interrupted (committing) and holds FD-0001-D3 (… -> …): no registry change and no refresh of generated text until it is resolved: run python -m tools.design transaction status` |
| (no code) unsafe SVG | A `.drawio.svg` with active SVG content: script and other active elements (`iframe`, `object`, `embed`, form controls, `base`, `meta`, `link`), `on*` attributes, `javascript:`/`vbscript:` URLs, external `href`/`src`-like references other than a fragment or a `data:image/`, CSS `url()` other than those, `@import` or `<?xml-stylesheet?>`, also inside `foreignObject`. Reported, never removed; `registry adopt` refuses the file, and Feature Designer shows a placeholder instead of the image and does not open it | `…x.drawio.svg: unsafe SVG content: …; the file is not changed by the tooling: remove it in draw.io or by hand` |
| (no code) outside the approved folders | A `.drawio.svg` under `designs/` outside a `diagrams/` folder under `designs/features/` | `…: a visual diagram outside the approved folders: feature-owned sources belong in a diagrams/ folder …` |

**M1 reports** (M1-0). `check` also reports these states of the architecture extraction;
none of them suggests `index` or `reconcile` as the fix for an architecture copy, since
no tool writes `docs/architecture/` (C1):

| Situation | Message (shortened) |
|---|---|
| Extraction pending: a source in `docs/architecture/diagrams/` whose ID is still registered as `mermaid-embedded` | `…diagrams/x.md: holds AD-0013, which is still registered as embedded in docs/architecture/system-architecture.md: extraction not finished; run registry extract AD-0013 --path … --snapshot <file>` |
| Second copy (E2 family): a raw Mermaid block that is an extracted diagram's former embedded block (its catalog ID is an alias of a `mermaid-md` entry); counted once, never twice | `…system-architecture.md: line 181: this Mermaid block is a second copy of AD-0013 (its source is …): technical-lead replaces it with the generated copy (architecture copy AD-0013) (E2)` |
| Does not show (U3): an extracted diagram with no copy in its owning document | `…system-architecture.md: does not show AD-0013 (its source is …): technical-lead adds the generated copy printed by architecture copy AD-0013 (U3)` |
| Copy states of a generated copy in an architecture document: empty, out of date (source changed, copy untouched), fingerprint missing or out of date, edited by hand, both changed, no fingerprint and different (E15 for the last three), and a comment line naming another source path (E14-like) | `line 182: the generated copy of AD-0013 is out of date with its source … (not edited since it was generated): technical-lead replaces lines 182-216 with the output of architecture copy AD-0013` / E15: `… resolve it in technical-lead's documentation workflow: replace lines … with the output of architecture copy AD-0013 (discard the edit) or make the edit in the source … (apply to source)` |
| A copy whose ID is unknown (E1), retired (E11), feature-owned (Q5) or still embedded, or a structural marker problem (nesting, a missing end marker, a fence not closed before the end marker) | `line …: unknown diagram ID … in a generated copy (E1)` / a specific message for each |
| A copy in an architecture document that does not own the diagram (each architecture diagram is shown only in its owning document) | `line …: the generated copy of AD-0013: AD-0013 is owned by docs/architecture/system-architecture.md, so this document cannot show its generated copy (U3): technical-lead removes lines … and links to the diagram in … instead` |

E15 also covers a block whose marker has no fingerprint yet and whose content differs
from what its source generates now ("generated before fingerprints"): a hand edit
cannot be told from a stale copy, so the block is preserved and changes only through
explicit reconciliation (section 6.5). A block that matches its source exactly is
migrated losslessly instead (only the marker gains its fingerprint).

## 10. Visual editor rules (draw.io)

- **Reviewed version.** `hediet.vscode-drawio` **1.19.261106065**, VSIX SHA-256
  `740eb40aa35478782154a8aac9c41f2f5872d9ef473f9c2749ae9b212556d397`.
- **Development profile and automated tests** use exactly that version, installed by
  the toolchain: `tools/feature-designer/toolchain/bootstrap.py --drawio` (which runs
  `toolchain/drawio.py`) takes the VSIX from a given file or downloads it, refuses it
  unless its SHA-256 matches (the reviewed VSIX is gzip-wrapped, as the Marketplace
  delivers it, and the hash is of the wrapped file), checks every archive entry and the
  manifest, and installs it into the isolated profile only. In that profile's user
  settings it sets `"hediet.vscode-drawio.offline": true` and turns extension auto-update
  and update checks off. It refuses folders of a normal VS Code installation.
- **Installation scope.** draw.io is installed only in the isolated Feature Designer
  development profile until the hands-on test of the whole workflow passes. Installing
  it in a normal VS Code profile is a later, separate request.
- **Other versions in normal use** get a compatibility warning, not a permanent refusal
  (V4): "Reviewed with 1.19.261106065; you have X. Layout and metadata preservation were
  verified only for the reviewed version." with Open anyway / Cancel, shown once per
  session and version.
- **Missing extension.** Feature Designer says that draw.io is not installed in this
  profile, gives the `bootstrap.py --drawio` command for the isolated profile, says that
  installing it in a normal profile is a separate decision, and opens nothing else.
- **Online mode is refused (R1).** If `hediet.vscode-drawio.offline` is not `true`,
  Edit Diagram and Make New do not open draw.io. The message explains that online mode
  loads the editor from diagrams.net and gives the exact fix: set

  ```text
  "hediet.vscode-drawio.offline": true
  ```

  in the user settings of the profile (Settings → search "drawio offline" → tick
  "Offline"). The message has an **Open Settings** button, which only opens the Settings
  editor at that setting; Feature Designer never writes a setting. Make New still
  creates the diagram file; only opening is refused.
- **Never installs, upgrades or configures the extension.** Feature Designer only reads
  its version and the offline setting.
- **After each save** of a `.drawio.svg` under `designs/`, Feature Designer runs
  `appearance` (version 2, fully transparent) on it (section 4; DECISIONS 2026-11-30,
  revised the same day), only if the file is unchanged since it was read (`--expect`) and
  has no unsaved changes in an editor; the draw.io editor stays clean.
  `appearance --check` lists files saved elsewhere or still at version 1 that need it, and
  `appearance --clear-white` removes the white page background of the old template from
  the editable diagram (any other colour is the author's and is kept).
- **Network.** In the real-editor verification the draw.io webview made no non-local
  request. The VS Code 1.146.0 workbench itself made one Marketplace `extensionquery`
  request (also with recommendations and experiments switched off); it comes from
  VS Code, not from draw.io, and is outside R1. It is recorded in the evidence.

## 11. Diffs, merges and `.gitattributes`

- **`.gitattributes`**: one line, scoped to visual diagrams only:

  ```text
  *.drawio.svg diff=drawio -merge
  ```

- **Diff helper**: `python -m tools.design drawio-diff <file>` is the textconv command
  (stable, pretty-printed graph with attributes sorted; editor noise dropped: `host`,
  `agent`, `modified`, `etag`, `version`, `type`, `compressed` and `pages` on `<mxfile>`,
  `dx` and `dy` on the graph model, and whether a page is compressed). In a test it
  turned an unreadable 13-line diff into the two real changes.
  `python -m tools.design setup-git-diff` shows, then writes, only the local
  `git config --local diff.drawio.textconv` setting, idempotently; a different existing
  value is replaced only with `--replace`, and `--dry-run` only shows what would be
  written. It runs only when the user runs it, and without it Git shows its normal diff.
  The ID allocator keeps reading history with `--no-textconv`.
- **Measured merge behaviour** (scratch repository, real draw.io files, both branches
  editing one diagram):

| Situation | Default text merge | With `*.drawio.svg -merge` |
|---|---|---|
| Both branches edited the diagram (merge or rebase) | Conflict reported, but conflict markers are written into the SVG, so it no longer opens or renders until fixed by hand | Conflict reported (`UU`, exit 1); the file stays a valid diagram (the current branch's version); the other version is available with `git checkout --theirs` |
| Only one branch edited it | Clean merge | Clean merge (`-merge` applies only when both sides changed the file) |
| Silent combination of two people's edits | Never (the compressed graph is one line, so it always conflicts) | Never |

Consequences:

- Git never combines two people's edits to one diagram (also true without the
  attribute). The user chooses one version (`git checkout --ours` or `--theirs`) and
  redoes the other change in draw.io; `drawio-diff` on the two versions shows what it
  was.
- The attribute is not global: all other files merge exactly as today.
- GitHub's merge button reports the same conflict and never merges it automatically.
- `-text` is **not** added: it would stop Windows line-ending conversion, which is
  harmless here (draw.io writes LF), and the Gate 2 decision was "no line-ending
  attributes".

## 12. Adoption and migration of existing diagrams

The order is U8: M0 together with the registry's introduction, then M1 per document.
Nothing runs without approval; each stage, and each M1 document, is approved
separately.

### 12.1 Stage M0: adopt in place (no document changes)

M0 was executed in PR A (`5941cfd`): `registry adopt-architecture` registered the 14
diagrams as `AD-0001` to `AD-0014`.

- One registry entry per architecture diagram: an `AD-nnnn` ID, the current catalog ID
  as an alias, and format `mermaid-embedded` pointing at the current block.
- Every architecture diagram is then in the library, with a stable ID and an Edit
  Diagram target.
- **M0 changes no document and no diagram.** Every existing diagram's content, its
  rendering and every existing reference (catalog IDs in T-96 markers, now aliases)
  are therefore preserved by construction. The only generated change is the
  architecture index, which lists the new IDs beside the aliases.
- The diagram list comes from the registry (U9; built in M1-0):
  `architecture.architecture_diagrams()` lists each diagram once, and the architecture
  index, the Feature Designer library and the tests count with it. The architecture
  index shows the registered alias as each row's Diagram ID and has a Source column
  (`embedded`, or a link to the standalone source).

### 12.2 Stage M1: extract per document

**Status: M1 is complete.** All 14 architecture diagrams are extracted: each is a
`mermaid-md` entry with a standalone source in `docs/architecture/diagrams/` and a
generated copy in its owning document, and no `mermaid-embedded` entry remains. The
four documents were migrated in one branch, with the steps below verified for each
document, instead of one pull request per document.

The procedure as designed: one document at a time, one pull request per document, in the order conventions.md,
database-schema.md, etl-workflow.md, system-architecture.md, after the tooling (M1-0).
technical-lead edits `docs/architecture/`; the main conversation runs the registry and
index commands. Before the first document, the main conversation records the
pre-migration snapshot once, in a clean worktree, with
`python -m tools.design architecture snapshot --out FILE` (refused once any diagram is
extracted or when an architecture document differs from its committed version). Then,
for each document, in a branch worktree:

| Step | Who | Action | What `check` reports afterwards |
|---|---|---|---|
| 0 | main conversation | Start from `main`; `check`, `index --check` and `architecture verify --snapshot FILE` pass | nothing |
| 1 | technical-lead | Create the document's sources in `docs/architecture/diagrams/` (names in section 12.3): front matter exactly `diagram_id`, `title` (the registry title) and `owner_document`, and exactly one Mermaid block, byte-identical to the embedded block including its fence lines | extraction pending, per source |
| 2 | main conversation | `registry extract ID --path SOURCE [...] --snapshot FILE`, then the same with `--confirm TOKEN`: only `format` and `path` change, `anchor` and `ordinal` are removed | second copy (E2), per diagram; architecture index out of date |
| 3 | technical-lead | Run `architecture copy --document DOC` (read-only) and replace each embedded block with the printed region (section 6.6) | architecture index out of date |
| 4 | main conversation | `index` (designs/ only; refreshes any feature block that names the diagram, case 1) | nothing |
| 5 | main conversation, integration-qa | `architecture verify --snapshot FILE`, the test suites, rendering before and after with the pinned Mermaid | nothing |

Every intermediate state is reported; none passes `check`. The count stays 14 in every
state. Recovery: a wrong source is corrected or removed (step 1); a refused
`registry extract` writes nothing; a wrongly applied copy is reported (E15, `verify`)
and re-applied, or the document is restored from Git in the branch worktree (back to
the step 2 state); abandoning a document uses `registry extract --revert ID --heading
ANCHOR` for each diagram, never a Git restore of the registry.

The migration is designed to be lossless: the source holds the original lines
unchanged; the generated copy is byte-for-byte the original embedded lines, blank lines
included, never a placeholder (U14); the rendering is identical; and the ID and alias
are unchanged. Byte identity is defined on LF content, which equals the Git blob (the
Windows working tree may be CRLF). `architecture verify` checks V1–V6: the 14 IDs and
their registry fields, each source's and copy's exact Mermaid and fence lines against
the snapshot, each document equal to its snapshot once the marker and comment lines are
removed (V4), the architecture index count and aliases, the legend anchor and the
absence of Mermaid on this page. V7 (`check` and `index --check`) is run separately.
V4 is a migration-time check against the pre-migration snapshot: from the commit after
the migration on, it reports every architecture document changed since then (this page
and system-architecture.md first), which is expected and not a migration defect.
The rendering comparison and the remaining steps are on the T-97 card.

**Decided for M1** (DECISIONS entry "T-97 M1 — implementation choices"):

1. The restriction on writing into `docs/architecture/` is unchanged (T-94 Phase 2
   decision 2 for tools; section 5.2). The markers in architecture documents are
   written by technical-lead as documentation work (U3).
2. Changes to architecture (document-owned) sources always go through technical-lead's
   documentation workflow; their copies are reported and applied, not refreshed (C1).
3. Legend placement and lint rules (T-82) are in
   [conventions.md section 2](conventions.md#2-diagram-types); no check is weakened to
   fit the marker.

**Uniqueness by registry identity (U9).** The architecture-document scan
(`documents()` in `tools/design/architecture.py`) skips `docs/architecture/diagrams/`,
so extracted sources are not read as documents and their diagrams are not counted
twice. Under U9:

- the catalog lists each diagram once, by its registry ID;
- standalone sources in `docs/architecture/diagrams/` are not scanned as architecture
  documents; they are listed under their owning document;
- generated blocks (between markers) are never counted as diagrams;
- validation reports missing (E1, E7), duplicate (E2) and inconsistent (E3, E8, E14,
  E15) references, and the M1 reports of section 9;
- tests prove the count stays 14 through M0 and every M1 state.

**Heading renames (U11).** Transitional `mermaid-embedded` entries depend on their
heading until their document is extracted. A heading renamed between M0 and M1 is
reported as a broken reference (E7) and needs an explicit `registry relink`; nothing is
guessed. Keeping the interval between M0 and M1 short limits this exposure.

### 12.3 Proposed IDs and names

The IDs and aliases were confirmed by M0 (`5941cfd`). The file names are confirmed for
M1 (Q1): they are used instead of names made with `slugify(title)`, and
`architecture verify` checks each extracted diagram's path against this list.

| ID | Former catalog ID (alias) | Source file (`docs/architecture/diagrams/`) |
|---|---|---|
| AD-0001 | conventions/1-implementation-status-legend | conventions_legend_implementation-status.md |
| AD-0002 | database-schema/1-current-model-built-schema-public-real-data | database-schema_data-model_current-model.md |
| AD-0003 | database-schema/2-target-model-proposed-not-built | database-schema_data-model_target-model.md |
| AD-0004 | database-schema/a-the-team-workflow | database-schema_process_team-workflow.md |
| AD-0005 | etl-workflow/the-common-pattern | etl-workflow_process_common-pattern.md |
| AD-0006 | etl-workflow/streets--road_segments | etl-workflow_process_streets-road-segments.md |
| AD-0007 | etl-workflow/wastewater--utility_lines | etl-workflow_process_wastewater-utility-lines.md |
| AD-0008 | etl-workflow/manholes--manholes | etl-workflow_process_manholes.md |
| AD-0009 | etl-workflow/safety-gates | etl-workflow_process_safety-gates.md |
| AD-0010 | system-architecture/1-current-state-the-big-picture | system-architecture_system-architecture_current-state.md |
| AD-0011 | system-architecture/credential-boundary | system-architecture_system-architecture_credential-boundary.md |
| AD-0012 | system-architecture/2-current-state-inside-the-web-app | system-architecture_system-architecture_inside-the-web-app.md |
| AD-0013 | system-architecture/3-one-map-pan-step-by-step | system-architecture_sequence_one-map-pan.md |
| AD-0014 | system-architecture/4-target-state-the-product-vision-mostly-planned | system-architecture_system-architecture_target-state.md |

### 12.4 Other diagrams

- **`docs/agents/development-status.md`** (7 planning diagrams): out of the library
  (U2): they are project planning, not architecture, and T-94 Phase 2 decision 1
  excludes `docs/agents/`.
- **Placeholder diagrams in feature specifications**: the template's example, not
  adopted. Real embedded diagrams in features use Extract to diagram source
  (section 7.7).
- **The feature template's embedded example** becomes guidance to use + → Place Diagram
  (U6).

## 13. Compatibility

- **T-97 Phase 1**: feature diagram IDs, ownership checks and the allocator stay. The
  allocator also reads registry list lines (`- diagram_id:`) and aliases, and learns
  `AD-` IDs and decoded draw.io root-cell IDs. Existing fixtures
  allocate the same IDs.
- **T-96**: markers keep working with catalog IDs (now aliases) and accept new IDs.
  Mermaid copies in feature documents change only when what their source generates
  changes (for example T-98's placeholder, a case 1 refresh). U13 supersedes T-96 decision 2 (whole-block comparison, not a fingerprint):
  start markers carry a fingerprint inside their HTML comment. Markers without one keep
  resolving; their blocks are migrated only when lossless and are otherwise preserved
  and reported (E15). U14 supersedes T-96 decision 3 for
  architecture documents only (verbatim copies, no placeholder); feature documents keep
  the blank-line rule, with T-98's `%% (blank line)` instead of the bare `%%`.
- **T-94**: the architecture catalog and index are registry-backed (M1-0): diagrams are
  counted with `architecture_diagrams()`, embedded blocks are read until their document
  is extracted, and the index gained the Source column. The architecture-document scan
  excludes `docs/architecture/diagrams/` and never counts generated blocks (U9). On the
  repository before the first M1 document, `check` output is unchanged. Exit codes are
  unchanged.
- **T-97 Phase 2 (Feature Designer)**: the menu item "Insert Existing Diagram" becomes
  Place Diagram → Add Existing Diagram; the JSON interface keeps response version 1 and
  only adds fields and the `resolve` operation. Feature Designer's tests that count 14
  architecture diagrams stay valid (same diagrams, same count; U9).
- **No format conversion.** No Mermaid diagram is converted to draw.io. Importing a
  Mermaid diagram into draw.io is only ever an explicit "new visual diagram from …"
  recorded in `created_from` (a later item, VE-3). `.mmd`, DBML and moving
  architecture diagrams to draw.io are not part of this design.
- **Change impact (T-83)**: `designs/diagrams/**` is covered by the `designs` component
  and `docs/architecture/diagrams/` by `architecture-docs` in
  `registry/components.yml`; no change was needed. `.gitattributes` is registered (the
  `repo-tooling` component), and the draw.io toolchain script is covered by the
  `feature-designer` component (`tools/feature-designer/**`).

## 14. Decisions U1–U14 (approved 2026-11-22)

U1–U14 were approved by the user on 2026-11-22, with the clarifications written into
sections 5.3, 6.4, 6.5, 6.6, 12.1 and 12.2. Decisions are recorded in
[designs/DECISIONS.md](../../designs/DECISIONS.md). What is implemented is listed in the
status note at the top of this page.

### 14.1 Approved (2026-11-22)

| # | Question | Decision |
|---|---|---|
| U1 | ID scheme for document-owned diagrams | `AD-nnnn` via the never-reuse allocator; former catalog IDs kept as permanent aliases |
| U2 | The 7 planning diagrams in `docs/agents/development-status.md` | Out of the library (project planning, not architecture) |
| U3 | What architecture documents show after extraction | The Mermaid copy only, with an invisible HTML comment naming the ID and source (rendering unchanged). The standalone source is the only authoritative, editable version; the copy is a generated representation (section 6.4) |
| U4 | Existing markers that use catalog IDs | Keep resolving via aliases; no automatic rewrite |
| U5 | Refreshing Markdown copies after a source is saved | Automatically in documents without unsaved changes (only generated lines, listed in a notification); never in documents with unsaved changes; never silently over manual changes (section 6.4) |
| U6 | Feature template's embedded example diagram | Replace with guidance to use Place Diagram, together with the registry's introduction |
| U7 | Category list (supersedes R5's `architecture`) | `system-architecture`, `data-model`, `process`, `sequence`, `state`, `ui`, `legend`, `other` |
| U8 | Migration order | M0 together with the registry's introduction (registry only), approved as the first implementation migration scope; M1 per document after the pinned-editor work and the hands-on test, each separately approved |
| U9 | Catalog scan after extraction: `documents()` in `tools/design/architecture.py` reads every Markdown file under `docs/architecture/` at any depth, so extracted sources in `docs/architecture/diagrams/` would be read as architecture documents and their diagrams counted twice | Uniqueness by registry identity: from M0 the catalog lists each diagram once, by registry ID; the architecture-document scan excludes `docs/architecture/diagrams/` (sources are listed under their owning document); generated blocks are never counted; validation reports missing (E1, E7), duplicate (E2) and inconsistent (E3, E8, E14, E15) references; a test proves the count stays 14 through M0 and M1 |
| U10 | In-file identity for document-owned diagrams | `mermaid-md` front matter `diagram_id`, `title` and `owner_document` (repository path); `.drawio.svg` root-cell properties `fd_diagram_id` and `fd_owner_document`; feature-owned diagrams keep `feature_id` / `fd_feature_id`. The owner is recorded independently of the file name; reuse never changes the owner (a reference is not ownership) |
| U11 | Heading renamed before M1 (transitional `mermaid-embedded` entries are found by owner document + heading anchor + ordinal) | `check` reports the broken reference (E7) with the candidate block it can see; the entry is re-pointed only by an explicit `registry relink`; nothing is guessed; the former catalog ID stays an alias; keeping the M0 → M1 interval short limits exposure |
| U12 | Move limits for document-owned sources | Sources stay in their approved directories: document-owned in `docs/architecture/diagrams/` (`relink` refuses other locations), feature-owned in a `diagrams/` folder under `designs/features/`; reuse across documents only through stable IDs |
| U13 | How manual modifications to generated content are detected and reconciled | Generated-content fingerprints (section 6.5): the start marker stores, inside its HTML comment, a fingerprint of the content last generated (backward compatible). Three-way classification of fingerprint, block and newly generated content: current; case 1 (source changed, copy untouched, including a relink), the only case refreshed automatically and only in documents without unsaved changes; case 2 (manual edit) and case 3 (both changed), conflicts E15 with distinct messages; a block edited to exactly the new output only updates the fingerprint. Exact content comparison (clarified 2026-11-22, DECISIONS item 25): line endings are the only normalisation; indentation and blank lines are never ignored; no diagram-type allow-list. Mark Sharp's reformatting of a generated block is a conflict (E15), reconciled explicitly; a more permissive rule only after tests show the exact need and with the user's explicit approval. Reconciliation by Discard manual change or Apply to source, each with a diff, explicit confirmation and one undoable step; Apply to source checks the source's hash before writing; document-owned sources only through technical-lead's documentation workflow; feature-owned sources only through the guarded edit of the owner's file |
| U14 | How generated copies preserve Mermaid content in architecture documents | During and after M1, generated copies in `docs/architecture/` documents are byte-for-byte the source's Mermaid lines; blank lines are not replaced by `%%`. Feature documents keep the `%%` rule where needed for Mark Sharp (section 6.6). M1 verification includes tests that all 14 architecture diagrams keep their exact original Mermaid content (byte comparison) and rendering (pinned Mermaid output before and after) |

### 14.2 Superseded decisions

- **U13 supersedes T-96 decision 2** ("check compares the whole block … not a
  fingerprint").
- **U14 supersedes T-96 decision 3 for architecture documents** (blank source lines
  written as `%%`); feature documents keep that rule.
- **DECISIONS 2026-11-29 supersedes the file-name rule of decision 19**: new names drop
  the category (section 5.1).
- **DECISIONS 2026-11-30 makes one exception to "reuse never copies"**: Save as a Copy
  in Edit Diagram (section 7.3.1).
