# Feature Designer (T-97)

A VS Code editor for the feature specifications in `designs/features/`: it shows a feature
formatted, with its Mermaid diagrams drawn, and a **"+"** beside each block (inside the six
sections) to **insert an existing diagram** from a searchable library. The Markdown file stays
the only storage, and every change goes through VS Code's document editing, so undo/redo,
unsaved changes and the other editors (text editor, Mark Sharp) keep working.

Status: version 1.0.0, the T-97 completion release. It can be installed in your everyday VS Code
from a locally built package ([Install for everyday use](#install-for-everyday-use)), or run in
**development mode**, where nothing is installed and your VS Code extensions and settings are not
changed ([Open it](#open-it-development-mode)).

## Set up (once)

From the repository root, in a terminal:

```
.venv\Scripts\python tools\feature-designer\toolchain\bootstrap.py
```

This downloads the pinned Node.js 26.13.0 (Windows x64; its SHA-256 is checked against the
value published by nodejs.org) into `tools/feature-designer/.toolchain/` and installs the
exact dependencies from `package-lock.json` with `npm ci --ignore-scripts` into
`tools/feature-designer/node_modules/`. Nothing global is installed and PATH is not changed;
both folders are ignored by Git. Add `--vscode-test` to also download the pinned VS Code
1.146.0 test build (only needed for the automated GUI tests or `dev.py --isolated`).

### draw.io, for visual diagrams (development and test profile only)

Visual diagrams (`.drawio.svg`) are edited in the draw.io extension `hediet.vscode-drawio`,
**exactly version 1.19.261106065**, the version reviewed for the diagram library
([diagram-library.md](../../docs/architecture/diagram-library.md) section 10). Until the hands-on
test of the whole workflow passes, it is installed only in Feature Designer's isolated profile:

```
.venv\Scripts\python tools\feature-designer\toolchain\bootstrap.py --vscode-test --drawio
```

`--drawio` runs `toolchain/drawio.py`, which:

- takes the VSIX from `--drawio-vsix FILE`, the `FD_DRAWIO_VSIX` environment variable or
  `.toolchain/downloads/drawio-1.19.261106065.vsix`, or else downloads it from the Visual Studio
  Marketplace, and refuses it unless its SHA-256 is
  `740eb40aa35478782154a8aac9c41f2f5872d9ef473f9c2749ae9b212556d397` (the Marketplace serves it
  gzip-compressed; the hash is of that file);
- checks every archive entry (no absolute paths, `..`, drive letters or links; size caps) and that
  the manifest is exactly `hediet.vscode-drawio` 1.19.261106065 with the `hediet.vscode-drawio-text`
  editor, then unpacks it into `.toolchain/profile/extensions/` in one rename;
- sets `"hediet.vscode-drawio.offline": true` and turns extension auto-update and update checks off
  in `.toolchain/profile/user/User/settings.json` (a settings file with comments is refused, never
  rewritten);
- is idempotent (an identical installation is left alone), replaces another draw.io version only
  if it installed it itself, and refuses any folder of your normal VS Code (`%USERPROFILE%\.vscode`,
  `%APPDATA%\Code`).

Run it on its own with other targets, as the GUI tests do:
`toolchain\drawio.py --vsix FILE --extensions-dir DIR --user-data-dir DIR` (add `--download` to
allow the Marketplace). Then use `dev.py --isolated`. Feature Designer itself **never installs,
upgrades or configures** draw.io: it only reads the installed version and the offline setting.

## Install for everyday use

These steps install Feature Designer 1.0.0 and the reviewed draw.io into your normal VS Code. Run them
in PowerShell from the repository root, after [Set up (once)](#set-up-once) (`bootstrap.py` provides the
bundled libraries the package contains). Nothing is installed by any Feature Designer command: each
`code --install-extension` below is yours to run.

1. **Build the package** (outside the repository; the command refuses a folder inside it):

   ```
   .venv\Scripts\python tools\feature-designer\toolchain\package.py --out "$env:USERPROFILE\feature-designer-release"
   ```

   It writes `feature-designer-1.0.0.vsix` and `feature-designer-1.0.0.vsix.sha256` there. The build is
   deterministic (the same sources give the same bytes), and the package holds only the runtime files:
   `package.json`, `README.md`, `src/`, `media/`, the three browser bundles the view loads (markdown-it,
   DOMPurify, Mermaid) and `THIRD-PARTY-NOTICES.md`; no tests, toolchain or development dependencies.

2. **Install it:**

   ```
   code --install-extension "$env:USERPROFILE\feature-designer-release\feature-designer-1.0.0.vsix"
   ```

3. **Install the pinned draw.io** (1.19.261106065) from the hash-verified VSIX, in the same way. First
   write the verified package, from your copy of the pinned file or downloaded from the Visual Studio
   Marketplace (either way its SHA-256 must be `740eb40a…d397`, or nothing is written):

   ```
   .venv\Scripts\python tools\feature-designer\toolchain\drawio.py --vsix "<path to drawio-1.19.261106065.vsix>" --export "$env:USERPROFILE\feature-designer-release"
   .venv\Scripts\python tools\feature-designer\toolchain\drawio.py --download --export "$env:USERPROFILE\feature-designer-release"
   ```

   (one of the two), then:

   ```
   code --install-extension "$env:USERPROFILE\feature-designer-release\hediet.vscode-drawio-1.19.261106065.vsix"
   ```

   `--export` checks the pinned hash on the file as downloaded, then writes the plain VSIX (the
   Marketplace sends it gzip-compressed, which `code --install-extension` does not read) with its own
   `.sha256`. VS Code records extensions installed from a VSIX as pinned, so neither is updated
   automatically (checked with the VS Code 1.146 command line: `"source": "vsix", "pinned": true`).

4. **Keep draw.io offline** (R1). In your user settings (Ctrl+Shift+P → *Preferences: Open User
   Settings (JSON)*) add:

   ```
   "hediet.vscode-drawio.offline": true
   ```

   It is draw.io's default, but set it explicitly: Feature Designer refuses to open draw.io when it is
   not `true` (online mode loads the editor from diagrams.net).

5. **Set the Python interpreter.** Open the repository folder, then Ctrl+Shift+P → **Feature Designer:
   Select Python Interpreter** → choose `<repository>\.venv\Scripts\python.exe`. It is saved as the
   machine-level setting `featureDesigner.pythonPath` (a workspace setting is ignored). On first use
   Feature Designer also offers the `.venv` interpreter itself (**Use and Save**).

Then open a feature: right-click it → **Open With…** → **Feature Designer**. Mark Sharp and the text
editor keep working as before. To update, build again and run the same `code --install-extension`
(add `--force` to reinstall the same version); to remove it:
`code --uninstall-extension orlando-infrastructure.feature-designer`.

## Open it (development mode)

```
.venv\Scripts\python tools\feature-designer\toolchain\dev.py
```

A new VS Code window opens on this repository with Feature Designer loaded from this folder
(`--extensionDevelopmentPath`); its title starts with "[Extension Development Host]". Your
installed extensions, including Mark Sharp, are available as usual. Close that window to
unload it. You can also pass a file: `dev.py designs\features\test1.md`.

Then open a feature: right-click it in the Explorer → **Open With…** → **Feature Designer**
(or, with the file open, the editor title's "…" → Reopen Editor With…).

- **First use:** Feature Designer runs `python -m tools.design` and asks which Python to use.
  It suggests the repository's `.venv` interpreter; choose **Use and Save** to store it in
  your user (machine-level) settings as `featureDesigner.pythonPath`. A value in workspace or
  folder settings is ignored, so a repository cannot choose the program that runs. Change it
  later with **Feature Designer: Select Python Interpreter**. The value must be an absolute path
  to an existing file named like a Python interpreter (`python.exe`, `python3`, `python3.12`,
  `pythonw.exe`); anything else is refused before it runs. If the interpreter cannot start the
  design tooling (for example it exits or never answers), the library shows the reason with
  **Retry** and **Change Interpreter…**.
- **Place a diagram:** hover beside a block, click **+** → **Place Diagram** →
  - **Add Existing Diagram…**: search the library (by name, stable ID, former catalog ID,
    category, source document or owning feature; retired diagrams are not listed), then Enter
    or **Insert**. Only a reference is inserted (the generated block with the stable ID); the
    source is never copied and its owner never changes.
  - **Make New Diagram…**: enter a name; the category is preselected from the section (1 other,
    2 data-model, 3 process, 4 and 5 system-architecture, 6 other) and can be changed; the owner
    is the feature you are editing (**Change owner…** picks another feature, after a
    confirmation naming both). The file name it will get is shown before you create it.
    **Create and Insert** runs `python -m tools.design new diagram` (the same command, lock and
    checks as on the command line), which creates and registers one standalone Mermaid source;
    the reference is then inserted and the source opens beside the view. If the document
    changed meanwhile, the diagram stays created and registered, and a notice shows its ID with
    **Add Existing Diagram…**: click **+** where it should go and it is preselected.

  Insertions are one undoable edit, below the block you hovered. Nothing is saved until you save.
- **Visual diagrams (draw.io).** In **Make New Diagram…** choose the format: **Mermaid
  (code-first)**, **draw.io (visual)**, or DBML (shown as "later"; not available). A draw.io
  diagram is created by `python -m tools.design new diagram --format drawio-svg` as one
  `.drawio.svg` (one page, white background, its stable ID on the diagram's root cell, visible in
  draw.io's Edit Data), registered, placed here, and opened in draw.io **beside** the view. Draw,
  move, connect, edit text and styles there, and save with Ctrl+S: draw.io writes the file, and
  every Feature Designer view redraws its image at once. No Markdown is written for that, because
  the block's image link points at the source itself; the block changes only when the diagram's
  title or path changes.
  - The block shows a caption (title linked to the source, stable ID, "generated image link; edit
    the diagram in draw.io, not this block") and the image **from the source file** (an `<img>`,
    never inline SVG; webview URI with `?v=<mtime>` so a save is always shown). The view may read
    only `designs/` of the repository; its content security policy is unchanged.
  - Instead of the image, a placeholder says why when the source is missing (E7), not a valid
    one-page draw.io diagram (E10), or contains content not allowed in an image (for example a
    script, reported and never removed). A retired diagram shows the retired notice.
  - **Edit Diagram (✎)** on a draw.io block opens the authoritative `.drawio.svg` in draw.io
    beside the view; a diagram owned by another feature opens that one file (reuse never copies).
    Nothing opens, with a message saying why, when the file is missing, retired, invalid or
    unsafe; when draw.io is not installed (the message gives the `bootstrap.py --drawio` command);
    or when draw.io is set to online mode (**R1**): `hediet.vscode-drawio.offline` must be `true`,
    because online mode loads the editor from diagrams.net. Fix: Settings → search "drawio
    offline" → tick "Offline" (and remove any workspace setting that turns it off). Make New still
    creates and places the diagram in that case; only opening is refused.
  - A draw.io version other than 1.19.261106065 gets a warning ("Reviewed with 1.19.261106065;
    you have X. Layout and metadata preservation were verified only for the reviewed version.")
    with **Open anyway** / Cancel, once per session and version (V4); it is never refused.
  - In **Add Existing Diagram…** every diagram has a format badge (Mermaid, draw.io); the format
    filter next to the search narrows the list, and "draw.io", "drawio" or "visual" in the search
    finds visual diagrams.
  - **Renames** of `.drawio.svg` sources in the Explorer get the same one prompt per batch as
    Mermaid sources (below); after **Update the registry** the images are shown from the new path.
- **Retire…** on a feature-owned diagram's block (or **Feature Designer: Retire Diagram…**) lists
  every reference to it (diagram blocks, `created_from` links, and, where the tooling reports them,
  hand-written links; open documents with unsaved changes are named too) in a modal; only
  **Retire** retires it, through `python -m tools.design registry retire --confirm` (the registry
  only: status retired with the date; the file is kept, and the ID is never issued again). The
  references are listed again just before, and the modal is shown again if they changed. Remaining
  references show the retired-diagram notice with Remove reference. It works for both formats.
  Architecture (document-owned) diagrams are refused here with a message: they are retired only through
  technical-lead's documentation workflow (decision accepted for T-97 lane C2, 2026-11-28).
- **Save** as usual (Ctrl+S). When a feature open in Feature Designer is saved,
  `designs/index/feature-index.md` (its Diagrams column) and `designs/index/diagram-index.md`
  (its Used by column) are brought up to date from the saved files, exactly as
  `python -m tools.design index` would write them — unless an index file has unsaved changes
  or cannot be computed, in which case it is left alone and you are told.
- **Edit Diagram (✎)** in a diagram's upper-right corner opens its authoritative source beside
  the view, at its Mermaid block, whether the block names the diagram by its stable ID or by a
  former catalog ID; another feature's diagram opens that feature's source. An architecture
  diagram opens its document with a notice: changes there go through technical-lead's
  documentation workflow, and Feature Designer never writes under `docs/architecture/`. A
  retired or missing diagram is explained instead of opened.
- **Diagrams are drawn from their sources**, as saved on disk (they are redrawn when a source,
  an architecture document or the registry changes). When the copy in the document differs,
  the block says so and nothing is hidden:
  - *out of date* (the source changed, the copy was not edited): drawn from the source; the
    old copy and the text differences can be shown (see the next item for how it is updated);
  - *changed outside its source* (edited by hand, reformatted by another editor, or made
    before fingerprints and different): the authoritative source and the document copy are
    shown side by side, with the text differences; it is never overwritten automatically;
    **Review…** resolves it (below), as does `python -m tools.design reconcile` (see
    [designs/README.md](../../designs/README.md#diagrams));
  - *retired* (E11): a placeholder with **Remove reference** (one undoable edit); *missing*
    (E6/E7) or *unknown* (E1): a placeholder with the problem and its fix. The copy in the
    document can still be shown.
- **When a diagram source changes** (saved in VS Code or changed on disk), out-of-date copies in
  open documents are updated as follows; conflicts are never touched:
  - a document with **no unsaved changes**, shown **only in Feature Designer** (not also in
    Mark Sharp or the text editor), is refreshed automatically as **one undoable edit that is
    not saved**; the status strip offers **Undo**, **Show changes** (against the saved file) and
    **Save**;
  - any other open document is left alone; the status strip says why and offers **Refresh now**
    (one undoable edit, computed on the text as it is then);
  - when more than 5 sources change within 2 seconds (for example a branch switch), nothing is
    refreshed automatically; **Refresh now** is offered instead;
  - **closed documents** (not open in any editor of this window) are offered in the status strip:
    **Update…** lists each document, the diagrams refreshed and the conflicts left alone, and
    the documents left out (open in this window, open in another Feature Designer window, or
    part of an interrupted update). Confirming writes them on disk as **one recoverable
    update**: if a document cannot be written, the documents already written are put back. It is
    not an atomic multi-file write: if the update is interrupted, or another program changes a
    document meanwhile (that document is then left alone), it is reported as partly done and the
    record lets you complete or undo it. If anything changed since the list was shown, nothing is
    written and the new list is shown. If the documents were updated but the update's record
    could not be removed afterwards (for example another program had a file of it open), the
    update is reported as done with a warning: the record holds nothing, is never carried out
    again, and its removal is retried later. Also **Feature Designer: Update Closed Documents…**;
  - **Feature Designer: Check Diagram Sources** checks again when a change was missed.
- **Review…** on a conflicting block shows both versions and the differences, then:
  - **Discard manual change** restores the generated copy here (one undoable edit; not saved;
    the source is not changed);
  - **Apply to source** (feature-owned diagrams only; never architecture diagrams) writes the
    copy into its source and saves it, then updates the block (not saved). It is refused if the
    source has unsaved changes, and if the document or the source changed since the review
    (review again). When it would replace changes made in the source, you must tick that
    explicitly. Ctrl+Z in the document reverts only the block; the saved source change is undone
    in the source file. If the source is saved but the block cannot be updated, you are told
    that it was only partly done, with **Update the block now** and **Restore the original
    source**; the original is kept (outside the repository, in VS Code's storage for this
    extension) until the operation is resolved, also across restarts (**Feature Designer:
    Resolve Interrupted Apply to Source**).
- **An interrupted update** (for example VS Code or the computer stopped part-way) keeps a
  record in `designs/diagrams/.transactions/` (ignored by Git) with every original and updated
  copy. You are told at the next start, and **Feature Designer: Resolve Interrupted Update**
  shows each document's current state and what each action would do; nothing is selected for
  you:
  - **Complete the update** writes the updated text into the documents not yet updated; it is
    refused if a diagram source or the registry changed since (then use Undo and update again);
  - **Undo the update** restores the original text of the documents already updated;
  - **Abandon the record** removes the record and its copies and changes no document; it needs
    its own acknowledgement. A record that cannot be trusted (damaged) can only be abandoned.
  - A document that changed since, or is missing, is never overwritten; one open in an editor
    must be closed first. Dismissing the notification or closing the panel keeps the record.
    Until it is resolved, the documents it holds are not refreshed or edited by Feature
    Designer or the design tooling (the strip says so), and `check` reports it (E16).
  - **An interrupted registry move** (an adoption, a `registry move` or a Move back) is shown in
    the same panel as "Registry move …", with what kind of move it was and each rename's state
    (at the old path, at the new path, at the temporary path of a case-only rename, at more than
    one path, at neither, or changed) and the registry's (the original, the replacement, changed
    by something else; a Move back never writes it). **Complete the move**, **Undo the move** and
    **Abandon the record** work as above; anything in an unexpected state is left alone and
    reported. Until it is resolved, no registry change and no diagram refresh happens in any
    document. After Complete or Undo the result says whether `diagram-index.md` was regenerated;
    it is never claimed when it was not. Record folders whose operation is over but whose removal
    did not finish are listed under **Cleanup pending**: they hold nothing.
- **Documents open in other windows.** Each Feature Designer window lists the feature documents
  it has open (and whether they have unsaved changes) in
  `designs/diagrams/.transactions/windows/`, every 5 seconds; an update never writes a document
  a window that may still be running lists, including this one (checked again by the update
  itself). Not detected: a VS Code window that does not run Feature Designer (another
  installation, Restricted Mode, the repository opened as a subfolder of the workspace folder)
  or another editor. VS Code itself reports that a file changed on disk and asks before saving
  over it; other editors may not. A Feature Designer window that stops responding (suspended,
  asleep or hung) keeps protecting its documents (shown as "has not responded for N min") until
  it closes, until a window on the same computer verifies its process has ended, or until
  `python -m tools.design transaction forget-window NAME --confirm` removes its record.
- **Renaming or moving diagram sources** (T-97 PR B2b-2b; see
  [designs/README.md](../../designs/README.md#moving-diagram-sources)). Diagram blocks refer to
  diagrams by ID, so a rename never breaks a reference, but the registry still names the old
  path until it is updated:
  - **In VS Code** (Explorer rename or move, one file or a folder): just before VS Code renames,
    Feature Designer records which registered sources are affected (a folder is expanded to the
    registered sources under it, including a parent feature folder) and each one's SHA-256. Any
    rename under `designs/` or `docs/architecture/` may therefore wait up to 4 seconds before VS
    Code carries it out. If the snapshot is not ready by then, the rename goes ahead and the flow
    continues without the checksums: the sources are identified from disk afterwards, and the
    prompt says that the content before the rename could not be recorded (the adoption then checks
    each file's ID, owner and that it is a well-formed source). VS Code cannot cancel a rename, so problems found then (a destination
    outside the approved `diagrams/` folders, under `docs/architecture/`, onto another diagram's
    registered path, through a link, a source with unsaved changes in another Feature Designer
    window, a path held by an interrupted record, a Git operation in progress) are shown
    afterwards, never prevented. After the rename, the window where it happened checks every file
    on disk (at its new path with exactly the bytes it had before; anything else is shown as
    changed and is not adopted) and shows **one prompt for the whole batch**, listing each ID with
    its old and new path, the open and closed documents that show it, and any problems. Nothing
    that writes is the default: **Not now** comes first and has the keyboard focus, and Escape or
    Cancel is the same as Not now:
    - **Not now** writes nothing (no record);
    - **Update the registry** changes only the `path` of those entries (`registry adopt-moves
      --sha256`, a recorded transaction); the ID, owner, title and category stay the same. Open
      documents then refresh their captions and links as for any source change (automatically
      only when they have no unsaved changes and are shown only in Feature Designer; a batch of
      more than five sources gives the one summary with Refresh now);
    - **Update the registry and N closed documents** does the same, then opens Update Closed
      Documents with the list, so nothing is written to them before you confirm there;
    - **Move the files back** (`registry move-back`) renames the files back to their registered
      paths as one recorded, recoverable move, only while each file is unchanged and each old path
      is free; the registry is not changed. It is offered only for files inside the approved
      folders: a file moved outside them (or under `docs/architecture/`) is moved back with
      VS Code's own Undo (Ctrl+Z in the Explorer) or by hand.
  - **Out of the workspace.** A registered source moved out of the repository folder (for example
    dragged to another folder or drive) cannot be registered where it is: no prompt is shown, only a
    notice that it left the design workspace and that the registry was not updated. Move it back
    into a `diagrams/` folder under `designs/features/` (Undo in the Explorer); until then `check`
    reports it as missing (E7).
  - **Other windows** never prompt. While the registry is not updated they show the row below, and
    after it is updated they refresh their open documents; a document with unsaved changes is
    never written in any window.
  - **Renames outside VS Code** (Git, the file explorer, another editor) and declined prompts
    show **"N moved sources: registry not updated"** in the status strip of every Feature
    Designer view, also after a restart (it is worked out from the files on disk, like `check`'s
    E6). **Review…** (or **Feature Designer: Review Moved Diagram Sources…**, which asks which
    repository when several open folders have moved sources) opens the same prompt. Without the checksum from before the rename, the adoption checks each file's ID,
    owner and that it is a well-formed source. A diagram found at two or more paths is listed with
    the candidates and never adopted; a missing source with no file holding its ID (E7) is
    reported, never guessed.
  - **Architecture sources** (`docs/architecture/`) are never adopted, moved or prompted for: a
    rename there shows "Architecture diagram sources change only through technical-lead's
    documentation workflow (M1); the registry was not changed."
  - **Limitations.** VS Code cannot veto a rename, so an unsafe rename can happen; it is then
    refused for adoption and reported. Renames by other programs are detected, not intercepted.
    The tooling never stages or commits: Git shows a moved file as a deletion and an addition until
    you stage it. Through the extension API (as opposed to the Explorer), VS Code turns a rename
    that changes only letter case into no rename at all on Windows. A move is a recoverable
    transaction, not an atomic multi-file operation; an interrupted one is resolved under
    **Resolve Interrupted Update** (below).
- **Status strip:** stays visible under the toolbar while you scroll: how many diagrams are out
  of date, in conflict or have a problem, with **Previous** / **Next** to go to each.
- **Restricted Mode:** in an untrusted workspace Feature Designer shows a notice only; it
  runs no scripts and no Python. (VS Code does not enforce the manifest's trust setting for
  development-mode extensions, so this is checked at runtime.)
- **Feature Designer: Show Log** shows what it did (Python process, insertions, new diagrams,
  index updates).

`--isolated` opens the pinned VS Code test build with an empty profile instead
(`tools/feature-designer/.toolchain/profile`), for a clean check without your extensions.

## Using it with Mark Sharp and the text editor

All three editors work on VS Code's single shared document for the file (Mark Sharp is a
text-based custom editor too), so unsaved changes made in one appear in the others, and
switching editors loses nothing. Tested in the GUI tests (real Mark Sharp 1.13.0):

- typing in the text editor or Mark Sharp shows up in Feature Designer immediately, unsaved;
- inserting a diagram while the file is also open in Mark Sharp asks first (a modal warning
  names Mark Sharp; the Designer also shows a banner), because text you are still typing in
  Mark Sharp may not have reached the shared document yet: pause typing there before inserting;
- after an insertion, if another editor's change removes the inserted block, Feature
  Designer warns you (your own Undo/Redo does not trigger this);
- **Mark Sharp reformats generated blocks when it writes the file**: in the test it added
  blank lines and removed indentation inside generated diagram blocks and re-padded the
  generated Related features table. Your own text was unchanged. `check` reports such blocks,
  Feature Designer shows a banner, and `python -m tools.design index` regenerates them
  exactly. Run `index` (and `check`) before committing, as the designs README already says.

## Tests

PowerShell, from the repository root:

```
$env:FEATURE_DESIGNER_TEST_PYTHON = "$PWD\.venv\Scripts\python.exe"
tools\feature-designer\.toolchain\node-v26.13.0-win-x64\node --test tools\feature-designer\test\unit
tools\feature-designer\.toolchain\node-v26.13.0-win-x64\node tools\feature-designer\test\gui\e2e.js
```

(The GUI test needs `bootstrap.py --vscode-test` once, and Mark Sharp 1.13.0 installed for its
interoperability checks. It drives VS Code over debugging port 9341; set `FD_GUI_PORT` to another
port when a second copy runs at the same time, for example from another worktree.)

The draw.io GUI test drives the real draw.io editor (its webview, over the same debugging
connection): Make New → draw.io; shapes, a move, a connection, text and a style; save; the
re-rendered block; close and reopen; reuse in a second document; an external change; an
Explorer rename; the missing, invalid, unsafe and retired placeholders; Retire for both formats;
R1 and the version warning; a session without draw.io; and every network request the webviews
make (none may leave the machine). It installs the pinned VSIX into its throw-away profile with
`toolchain/drawio.py`:

```
$env:FD_DRAWIO_VSIX = "<path to drawio-1.19.261106065.vsix>"
tools\feature-designer\.toolchain\node-v26.13.0-win-x64\node tools\feature-designer\test\gui\drawio-e2e.js
.venv\Scripts\python -m unittest discover -s tools\feature-designer\test\toolchain
```

Its evidence (results JSON, screenshots, the network record, the log) is in
`test/gui/.run/evidence-drawio/`. `FD_GUI_TOOLING` (test only) can point the fixture at design
tooling that is not merged yet.

The packaged smoke test checks the release as a user installs it: it builds the VSIX with
`package.py`, installs it with the VS Code test build's own command line (`--install-extension`)
into a throw-away profile together with the pinned draw.io and a copy of Mark Sharp, starts VS Code
normally (not in extension-development mode; the test helper is packaged and installed the same way),
and checks activation, the Mermaid and draw.io blocks, Make New draw.io, Edit Diagram and that the
webviews make no non-local request:

```
$env:FD_DRAWIO_VSIX = "<path to drawio-1.19.261106065.vsix>"; $env:FD_GUI_PORT = "9397"
tools\feature-designer\.toolchain\node-v26.13.0-win-x64\node tools\feature-designer\test\gui\package-smoke.js
```

`test/toolchain/test_package.py` checks the package itself (file list, manifest, exclusions,
determinism, every file the code loads at run time).

The unit tests cover edit application (identical to the Python side, CRLF, end of file,
stale edits refused), the Python process (restart, timeout, no orphan process) and the
interpreter rules. The GUI test runs the pinned VS Code test build with an isolated profile
on a throwaway fixture repository (`test/gui/.run/`, ignored by Git), drives it with real
pointer and keyboard input, and loads a small test-only helper extension
(`test/gui/helper/`, never part of Feature Designer). It copies your installed Mark Sharp
1.13.0 into the test profile (read-only) for the interoperability checks.

## How it is built

- `src/extension.js` — the custom text editor (`featureDesigner.editor`, priority "option").
- `src/bridge.js` — one long-running `python -m tools.design designer --serve` (JSON lines).
- `src/edits.js` — applies the tooling's proposed edits only to the exact text they were
  computed from (SHA-256 and line count); otherwise the edit is refused as stale.
- `src/python.js` — interpreter selection (machine-level setting, confirmed suggestion).
- `src/drawio.js` — visual diagrams (pure rules): format routing, the draw.io checks (installed,
  R1 offline, V4 version warning), placeholders, image URIs with `?v=<mtime>`, Retire's listing.
- `src/webview.js` — the view's content security policy and resource roots (pure; tested).
- `toolchain/drawio.py` — installs the pinned draw.io into the isolated profile only (above), or with
  `--export` writes the verified VSIX for `code --install-extension`.
- `toolchain/package.py` — builds the installable VSIX (standard library only; deterministic).
- `src/renames.js` — renames of diagram sources (PR B2b-2b): the pre-rename snapshot, the one
  prompt per batch, the moved-sources strip row; writes only through `src/commands.js`
  (`registry adopt-moves`, `registry move-back`).
- `media/` — the webview: rendering (markdown-it, DOMPurify, Mermaid in strict mode), the
  "+" menu and the library. Content-Security-Policy: scripts only with a per-load random
  nonce, no remote content, no command links.
