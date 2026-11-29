"""Closed-document updates as recoverable transactions (T-97 PR B2b-1, decisions D1-D8).

`python -m tools.design refresh-blocks` refreshes the out-of-date diagram blocks (case 1 only;
never a conflict) of several feature documents that are not open in an editor. Every listed
document is updated, or the update is rolled back; this is a recoverable transaction, not an
atomic multi-file write. A crash part-way through leaves a durable record from which the update
can be completed or undone, by an explicit action only, and a rollback or recovery that meets a
document changed by another program leaves that document alone and reports the update as
partly done (the record and every original are kept), so partial states are possible and are
always reported.

The record (D1) is a folder `designs/diagrams/.transactions/<id>/` (ignored by Git):
  journal.json  the format, version, state, process, registry and source revisions, and for
                every file its path, the SHA-256 of its original and of its replacement bytes,
                the diagram IDs refreshed, and a checksum over the whole journal;
  <n>.orig      the exact original bytes of file n;
  <n>.new       the exact replacement bytes of file n.

Protocol (all under the registry lock, which every cooperating writer takes; D3):
  0. refuse while a Git operation is in progress (D4), while an unresolved or unreadable record
     holds any of the files, while a Feature Designer window lists one of them as open (D6), or
     when a file changed since it was listed;
  1. prepare in `<id>.preparing/` (bytes and journal written and flushed to disk), then rename
     it to `<id>/` (state "prepared"; no document has been touched);
  2. commit (state "committing"): for each file, check its bytes are still the original ones,
     replace it (a flushed temporary file renamed over it) and verify the result;
  3. state "committed", then the record is renamed `<id>.done/` and removed.
A failure during step 2 undoes the files already replaced (only those still exactly as written;
one changed by another program meanwhile is left alone and reported, and the record is kept).

Recovery judges every file only by its current bytes: the replacement (updated), the original
(not updated), or anything else (changed by someone since: never overwritten). Complete writes
the replacement over originals, Undo writes the original over replacements; both are idempotent
and can be repeated after an interruption, including one during recovery itself. Complete first
revalidates the registry and every source the replacement was computed from. A record is removed
only when every file is in the state the action leads to, or by an explicit abandonment (D8).

Limits (stated, not hidden):
- Between checking a file's bytes and renaming the replacement over it (a temporary file is
  written and flushed, then renamed), another program that does not take the registry lock can
  still write that file; such a write is then replaced. The window is short (milliseconds) but
  real. No absolute atomicity against non-cooperating programs is claimed.
- Windows has no directory flush; the renames rely on the file system's own metadata journal.
- Open documents are known only from Feature Designer windows (decision D6): a VS Code window
  without the extension (another installation, Restricted Mode, the repository opened as a
  subfolder) or another editor is not seen; a document opened in the last moment before the
  check (a window publishes within about 0.1 s of a change, and every 5 s) may be missed. A
  window that stops responding (suspended, asleep, hung) keeps protecting the documents it
  listed: its record is never ignored because of its age, only removed by its window, by a
  Feature Designer window that verified its process has ended (same computer), or by an
  explicit `transaction forget-window`.
- Git operations are checked by the update and by recovery (D4), not by `index`, `new feature`
  or `reconcile`.

Registry moves (T-97 PR B2b-2a, decisions G1-G12, architecture diagram-library.md section 7.5)
share this record folder with a second, independently read record version:
  version 1  `tool: refresh-blocks` (above), written and recovered exactly as before;
  version 2  `tool: registry-move`, with explicit operations: `rename` (a feature-owned diagram
             source from one path to another, optionally through a recorded intermediate path in
             the destination folder, for case-only renames; `observed` when another program
             already renamed it and only the registry follows) and one final `registry` operation
             (the exact original and replacement bytes of designs/diagrams/registry.yml). Its
             write set is narrow: sources in a `diagrams/` folder under designs/features/ and the
             registry file; never docs/architecture/.
             Mode `restore` (T-97 PR B2b-2b, "Move the files back"): tool-initiated renames of
             sources that another program renamed while the registry still names their old paths,
             back to those registered paths. It has renames only and no `registry` operation: the
             registry is never written; its SHA-256 when the record was prepared (`registry_sha`)
             is recorded, and Complete is refused if it changed since.
Any other version, or a record that does not validate, is never used: it can only be abandoned,
and until then it blocks every writer, as in B2b-1.

While a move record is unresolved (Q1), every registry writer and every refresh of generated
text is refused, so nothing is ever derived from a partly committed identity state; read-only
diagnostics and `transaction status|complete|undo|abandon` stay available (recovery writes the
registry through its own compare-and-swap, so it can always release the hold). A move is a
recoverable transaction, not an atomic multi-file operation: each rename is judged only by what
is on disk (at the old, new or intermediate path, at more than one, at none, or changed), and a
path in an unexpected state is never overwritten or deleted.
"""

from __future__ import annotations

import hashlib
import math
import json
import os
import platform
import posixpath
import re
import secrets
import stat
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from .workspace import DesignError, Problem

TX_ROOT = "designs/diagrams/.transactions"
WINDOWS = TX_ROOT + "/windows"
FEATURES = "designs/features/"
JOURNAL = "journal.json"
FORMAT, VERSION = "feature-design-transaction", 1
WINDOW_FORMAT = "feature-designer-window"
ID_RE = re.compile(r"tx-\d{8}T\d{6}Z-[0-9a-f]{8}\Z")
WINDOW_RE = re.compile(r"[0-9a-f]{16}\.json\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
BLOB_RE = re.compile(r"(\d+)\.(orig|new)\Z")
STATES = ("prepared", "committing", "rolling-back", "completing", "undoing", "needs-attention", "committed")
MAX_FILES = 200
MAX_BYTES = 8 << 20
MAX_JOURNAL = 1 << 20
WINDOW_LIVE = 120.0            # a window rewrites its file every 5 s; one silent for longer is "not responding"
WINDOW_OTHER_HOST = 600.0      # another computer's clock may differ: its window is "responding" for longer
WINDOW_FUTURE = 300.0          # a heartbeat further ahead than this is not believed (bad clock or damaged record)
# A window record is never ignored because of its age (it may be suspended or hung with unsaved changes):
# see window_records().
GIT_MARKERS = ("index.lock", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge", "rebase-apply",
               "sequencer")
CODE = "E16"
MOVE_VERSION, MOVE_TOOL = 2, "registry-move"
MOVE_MODES = ("move", "adopt", "restore")      # restore: Move the files back (B2b-2b); renames only, registry unchanged
DIAGRAM_ID_RE = re.compile(r"[A-Z]{2}-\d{4}(?:-D\d+)?\Z")
REGISTRY_BLOBS = ("registry.orig", "registry.new")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------- test fault points

def _fault_here(root: Path) -> bool:
    """Whether DESIGN_TEST_FAULT_ROOT names this repository (compared as the file system does)."""
    named = os.environ.get("DESIGN_TEST_FAULT_ROOT")
    return bool(named) and os.path.normcase(str(Path(named).resolve())) == os.path.normcase(str(Path(root).resolve()))


def _fault(root: Path, point: str) -> None:
    """Crash injection for the automated tests only: inert unless DESIGN_TEST_FAULT names this
    point and DESIGN_TEST_FAULT_ROOT names this repository exactly."""
    if os.environ.get("DESIGN_TEST_FAULT") != point or not _fault_here(root):
        return
    if os.environ.get("DESIGN_TEST_FAULT_MODE") == "sleep":   # the test then terminates the process itself
        sys.stderr.write(f"FAULT {point}\n")
        sys.stderr.flush()
        time.sleep(120)
    os._exit(97)


# --------------------------------------------------------------------------- paths

def _is_link(p: Path) -> bool:
    """A symbolic link, a junction or any other reparse point (never followed)."""
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & 0x400)     # FILE_ATTRIBUTE_REPARSE_POINT


def _clean_rel(rel) -> str:
    if not isinstance(rel, str) or not rel or len(rel) > 400 or "\\" in rel or "\0" in rel or ":" in rel:
        raise DesignError(f"{rel!r} is not a repository path")
    if rel.startswith("/") or posixpath.normpath(rel) != rel or any(p in ("", ".", "..") for p in rel.split("/")):
        raise DesignError(f"{rel!r} is not a normalised repository path")
    return rel


def safe_path(root: Path, rel, feature: bool = True) -> Path:
    """`rel` inside the repository, with no symbolic link or junction on the way. With `feature`
    (every document this module writes): a feature document under designs/features/, never
    docs/architecture/ or any other file. Without it (a diagram source that is only read, which
    may be an architecture document): any repository path."""
    rel = _clean_rel(rel)
    if feature and (rel == "docs/architecture" or rel.startswith("docs/architecture/")):
        raise DesignError(f"{rel} is under docs/architecture/; nothing is written there")
    if feature and not (rel.startswith(FEATURES) and rel.endswith(".md")):
        raise DesignError(f"{rel} is not a feature document under {FEATURES}")
    root = Path(root)
    p = root
    for part in rel.split("/"):
        p = p / part
        if _is_link(p):
            raise DesignError(f"{rel} goes through a symbolic link or junction ({p.relative_to(root).as_posix()}); "
                              "nothing is written there")
    real, base = os.path.realpath(p), os.path.realpath(root)
    if os.path.normcase(real) != os.path.normcase(os.path.join(base, *rel.split("/"))):
        raise DesignError(f"{rel} does not resolve inside the repository")
    return p


def _tx_root(root: Path, create: bool) -> Path | None:
    p = Path(root)
    for part in TX_ROOT.split("/"):
        p = p / part
        if _is_link(p):
            raise DesignError(f"{TX_ROOT} goes through a symbolic link or junction; nothing was changed ({CODE})")
    if not p.is_dir():
        if not create:
            return None
        p.mkdir(parents=True, exist_ok=True)
    return p


# --------------------------------------------------------------------------- durable writes

def _write_new(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o644)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    finally:
        os.close(fd)


def _fsync_dir(path: Path) -> None:
    if sys.platform == "win32":            # no directory flush on Windows (NTFS journals the rename)
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _replace(target: Path, data: bytes, prefix: str = ".feature.") -> None:
    """Replace `target` with exactly `data`: a flushed temporary file beside it, renamed over it."""
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=prefix, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    _fsync_dir(target.parent)


def _canonical(data: dict) -> bytes:
    return json.dumps({k: v for k, v in data.items() if k != "checksum"}, sort_keys=True,
                      ensure_ascii=True, separators=(",", ":")).encode("ascii")


def _save_journal(folder: Path, data: dict) -> None:
    data = dict(data)
    data["checksum"] = _sha(_canonical(data))
    tmp = folder / ".journal.tmp"
    if tmp.exists():
        tmp.unlink()
    _write_new(tmp, json.dumps(data, sort_keys=True, indent=1, ensure_ascii=True).encode("ascii"))
    os.replace(tmp, folder / JOURNAL)
    _fsync_dir(folder)


# --------------------------------------------------------------------------- Git (D4)

def _git_dir(root: Path) -> Path | None:
    dot = Path(root) / ".git"
    if dot.is_dir():
        return dot
    if dot.is_file():
        try:
            line = dot.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return None
        if line.startswith("gitdir:"):
            p = Path(line[7:].strip())
            return p if p.is_absolute() else (Path(root) / p)
    return None


def git_busy(root: Path) -> str:
    """The Git operation in progress in this working tree ('' when none)."""
    gd = _git_dir(root)
    if gd is None:
        return ""
    for name in GIT_MARKERS:
        if (gd / name).exists():
            return name
    return ""


class GitBusy(DesignError):
    """A Git operation is in progress (D4). `marker` names what was found in the Git folder."""

    def __init__(self, message: str, marker: str):
        super().__init__(message)
        self.marker = marker


def _git_ready(root: Path) -> None:
    for attempt in range(8):               # index.lock is also taken briefly by `git status` (VS Code)
        busy = git_busy(root)
        if not busy:
            return
        if busy != "index.lock" or attempt == 7:
            break
        time.sleep(0.25)
    raise GitBusy(f"a Git operation is in progress ({busy} in the Git folder); nothing was changed. "
                  "Finish or abort it, then try again", busy)


# --------------------------------------------------------------------------- open documents (D6)

def _key(rel: str) -> str:
    """Paths compared as the file system does (Windows ignores letter case)."""
    return rel.casefold() if sys.platform == "win32" else rel


def window_records(root: Path) -> list[dict]:
    """Every Feature Designer window record: {name, state, pid, host, age, documents, problem}.

    `state` is "responding" (a heartbeat within WINDOW_LIVE seconds, or WINDOW_OTHER_HOST for
    another computer), "not responding" (older, or implausibly far in the future: the window may
    be suspended, asleep or hung, or have ended without removing its record) or "unreadable"
    (the record cannot be parsed, or its heartbeat is not a finite number). This package cannot tell whether a
    process is running (it runs no process API), so a record is never dropped because of its
    age: only its window removes it, a Feature Designer window removes the records of windows on
    the same computer whose process it verified has ended, or `forget_window` removes it on an
    explicit, informed request. Until then the documents it lists are never written."""
    folder = Path(root) / WINDOWS
    out: list[dict] = []
    try:
        if not folder.is_dir() or _is_link(folder) or _is_link(folder.parent):
            return out
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    now = time.time()
    me = platform.node().lower()
    for name in names:
        if not WINDOW_RE.match(name):
            continue
        p = folder / name
        entry = {"name": name[:-5], "state": "unreadable", "pid": None, "host": "", "age": None, "documents": [],
                 "problem": ""}
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            continue                            # removed by its window (closed) since the folder was listed
        except OSError as exc:
            entry["problem"] = f"cannot be inspected ({exc.strerror or exc})"
            out.append(entry)
            continue
        try:
            if _is_link(p) or not stat.S_ISREG(st.st_mode) or st.st_size > (256 << 10):
                raise ValueError("not a plain file")
            raw = None
            for attempt in range(5):           # the window may be replacing its file at this instant (Windows refuses the read)
                try:
                    raw = p.read_bytes()
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.05)
            data = json.loads(raw.decode("utf-8"))
            if not (isinstance(data, dict) and data.get("format") == WINDOW_FORMAT and data.get("version") == 1
                    and isinstance(data.get("pid"), int) and isinstance(data.get("host"), str)
                    and isinstance(data.get("heartbeat"), (int, float)) and isinstance(data.get("documents"), list)):
                raise ValueError("not a window record")
            if not math.isfinite(float(data["heartbeat"])):
                raise ValueError("its heartbeat is not a valid time")
        except FileNotFoundError:
            continue
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            entry["problem"] = f"cannot be read ({exc})"
            entry["age"] = max(0.0, now - st.st_mtime)
            out.append(entry)
            continue
        last = max(float(data["heartbeat"]), st.st_mtime)
        limit = WINDOW_OTHER_HOST if data["host"].lower() != me else WINDOW_LIVE
        # QA (pre-merge): a heartbeat far in the future would stay "responding" forever and could
        # never be forgotten; it is not believed (the documents stay protected, the record can be forgotten).
        future = last - now > WINDOW_FUTURE
        age = max(0.0, now - last)
        entry.update(state="not responding" if future or age >= limit else "responding", pid=data["pid"], host=data["host"],
                     age=age, other_host=data["host"].lower() != me, future=future,
                     stamp=(st.st_ino, st.st_size, st.st_mtime_ns),
                     documents=[{"path": d["path"], "dirty": bool(d.get("dirty"))} for d in data["documents"]
                                if isinstance(d, dict) and isinstance(d.get("path"), str)])
        out.append(entry)
    return out


def _describe_window(w: dict, dirty: bool = False) -> str:
    desc = f"a VS Code window (process {w['pid']}" + (f" on {w['host']}" if w.get("other_host") else "") + ")"
    if dirty:
        desc += " with unsaved changes"
    if w["state"] == "not responding":
        when = "whose heartbeat is in the future" if w.get("future") else f"that has not responded for {int(w['age'] // 60)} min"
        desc += (f" {when} (it may be suspended or hung; if it has ended, see "
                 f"`python -m tools.design transaction windows`)")
    return desc


def open_documents(root: Path, exclude_window: str = "") -> tuple[dict[str, list[str]], list[str]]:
    """Feature documents that Feature Designer windows that may still be running list as open:
    {path: [description]}, and the windows whose record cannot be read (these block every update,
    because what they have open is unknown). A window that has stopped responding still counts
    (conservative: it may be suspended or hung with unsaved changes)."""
    found: dict[str, list[str]] = {}
    unknown: list[str] = []
    for w in window_records(root):
        if w["name"] == exclude_window:
            continue
        if w["state"] == "unreadable":
            unknown.append(w["name"])
            continue
        for d in w["documents"]:
            found.setdefault(_key(d["path"]), []).append(_describe_window(w, d["dirty"]))
    return found, unknown


def forget_window(root: Path, name: str, confirm: bool) -> dict:
    """Remove the record of a window that is not responding or cannot be read, only on an explicit
    request (`confirm`). A responding window's record is never removed. Read only without `confirm`."""
    from . import registry
    root = Path(root).resolve()
    if not WINDOW_RE.match(f"{name}.json"):
        raise DesignError(f"{name!r} is not a window record name (16 hexadecimal characters)")
    match = [w for w in window_records(root) if w["name"] == name]
    if not match:
        return {"ok": True, "removed": False, "message": f"{name}: no such window record; nothing to do"}
    w = match[0]
    if w["state"] == "responding":
        limit = int(WINDOW_OTHER_HOST if w.get("other_host") else WINDOW_LIVE)
        raise DesignError(f"{name}: {_describe_window(w)} is still responding (heartbeat {int(w['age'])} s ago); "
                          "its record is removed by the window itself when it closes. A window whose process has "
                          f"just ended still shows as responding for up to {limit} s: wait until `transaction windows` "
                          "shows it as not responding, then repeat. Nothing was changed")
    if not confirm:
        return {"ok": False, "removed": False, "window": w,
                "message": f"{name}: nothing was changed. Remove this record only if no such window is open (check that "
                           "the process has ended or close that VS Code window): the documents it lists may have unsaved "
                           f"changes there. To remove it, repeat with --confirm"}
    with registry.lock(root):
        p = Path(root) / WINDOWS / f"{name}.json"
        if _is_link(p.parent) or _is_link(p.parent.parent):
            raise DesignError(f"{WINDOWS} goes through a symbolic link or junction; nothing was changed ({CODE})")
        again = [x for x in window_records(root) if x["name"] == name]
        if again and again[0]["state"] == "responding":
            raise DesignError(f"{name}: the window has just responded again; nothing was changed")
        try:
            st = os.lstat(p)
            # QA (pre-merge): the window does not take the registry lock; a record it rewrote since the
            # check (a new file renamed over it) is not removed
            if again and again[0].get("stamp") and (st.st_ino, st.st_size, st.st_mtime_ns) != again[0]["stamp"]:
                raise DesignError(f"{name}: the window rewrote its record just now; nothing was changed")
            os.unlink(p)
        except FileNotFoundError:
            pass
    return {"ok": True, "removed": True, "message": f"{name}: the window record was removed"}


# --------------------------------------------------------------------------- reading records

class Record:
    """One transaction record, validated. `problem` is '' when it can be used."""

    def __init__(self, folder: Path, data: dict | None, problem: str):
        self.folder, self.data, self.problem = folder, data, problem
        self.id = folder.name

    @property
    def version(self) -> int | None:
        return self.data.get("version") if self.data else None

    @property
    def is_move(self) -> bool:
        return self.version == MOVE_VERSION

    @property
    def files(self) -> list[dict]:
        """Version 1: the documents it replaces (version 2 records hold none)."""
        return self.data["files"] if self.data and not self.is_move else []

    @property
    def renames(self) -> list[dict]:
        return [o for o in self.data["ops"] if o["kind"] == "rename"] if self.is_move else []

    @property
    def restores(self) -> bool:
        """A Move back (mode restore): renames only; the registry is never written."""
        return self.is_move and self.data.get("mode") == "restore"

    @property
    def registry_op(self) -> dict | None:
        """The final `registry` operation (None for a Move back, which has none)."""
        return self.data["ops"][-1] if self.is_move and not self.restores else None


def _read_record(root: Path, folder: Path) -> Record:
    def bad(why: str) -> Record:
        return Record(folder, None, why)
    try:
        if _is_link(folder):
            return bad("the record folder is a symbolic link or junction")
        if not ID_RE.match(folder.name):
            return bad("the record folder has an unexpected name")
        names = set(os.listdir(folder))
        jp = folder / JOURNAL
        if JOURNAL not in names:
            return bad("journal.json is missing")
        if _is_link(jp) or jp.stat().st_size > MAX_JOURNAL:
            return bad("journal.json is not a plain file of a plausible size")
        data = json.loads(jp.read_bytes().decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return bad(f"journal.json cannot be read ({type(exc).__name__})")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return bad("journal.json is not a transaction record")
    version = data.get("version")
    if version == MOVE_VERSION and type(version) is int:
        return _read_v2(root, folder, data, names)
    if version != VERSION or type(version) is not int:
        return bad(f"journal.json has an unknown record version ({version!r}); it is never used")
    if data.get("checksum") != _sha(_canonical(data)):
        return bad("journal.json does not match its checksum (it was changed or damaged)")
    if data.get("id") != folder.name or data.get("tool") != "refresh-blocks" or data.get("state") not in STATES:
        return bad("journal.json names another record, tool or an unknown state")
    if not isinstance(data.get("pid"), int) or not isinstance(data.get("host"), str):
        return bad("journal.json does not record its process")
    if not isinstance(data.get("history", []), list) or not isinstance(data.get("action", ""), str):
        return bad("journal.json has a malformed history")
    reg_sha = data.get("registry_sha")
    if reg_sha is not None and not (isinstance(reg_sha, str) and HEX64.match(reg_sha)):
        return bad("the registry revision is malformed")
    sources = data.get("sources")
    if not isinstance(sources, dict) or len(sources) > 1000:
        return bad("the source revisions are malformed")
    for p, h in sources.items():
        try:
            _clean_rel(p)
        except DesignError:
            return bad(f"source path {p!r} is not a repository path")
        if not (isinstance(h, str) and HEX64.match(h)):
            return bad(f"the revision of {p} is malformed")
    files = data.get("files")
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        return bad("the file list is malformed")
    expected = {JOURNAL, ".journal.tmp"}
    seen = set()
    for i, f in enumerate(files):
        if not isinstance(f, dict):
            return bad("a file entry is malformed")
        try:
            safe_path(root, f.get("path"))
        except DesignError as exc:
            return bad(f"file {i + 1}: {exc}")
        if _key(f["path"]) in seen:
            return bad(f"{f['path']} is listed twice")
        seen.add(_key(f["path"]))
        for key in ("before_sha", "after_sha"):
            if not (isinstance(f.get(key), str) and HEX64.match(f[key])):
                return bad(f"{f['path']}: {key} is malformed")
        if f["before_sha"] == f["after_sha"]:
            return bad(f"{f['path']}: the original and the replacement are the same")
        if f.get("orig") != f"{i}.orig" or f.get("new") != f"{i}.new":
            return bad(f"{f['path']}: unexpected data file names")
        if not isinstance(f.get("blocks"), list) or not all(isinstance(b, str) for b in f["blocks"]):
            return bad(f"{f['path']}: the block list is malformed")
        for key, want in (("orig", "before_sha"), ("new", "after_sha")):
            bp = folder / f[key]
            try:
                if _is_link(bp) or not bp.is_file() or bp.stat().st_size > MAX_BYTES:
                    return bad(f"{f[key]} (for {f['path']}) is missing or not a plain file")
                if _sha(bp.read_bytes()) != f[want]:
                    return bad(f"{f[key]} (for {f['path']}) does not match its recorded checksum")
            except OSError:
                return bad(f"{f[key]} (for {f['path']}) cannot be read")
        expected.update((f["orig"], f["new"]))
    extra = names - expected
    if extra:
        return bad(f"unexpected files in the record: {', '.join(sorted(extra))}")
    return Record(folder, data, "")


def _move_rel(rel) -> str:
    """A path a registry move may touch (G5, G12): a `.md` or `.drawio.svg` file in a `diagrams/`
    folder under designs/features/; never docs/architecture/. String checks only (links:
    safe_move_path)."""
    rel = _clean_rel(rel)
    parts = rel.split("/")
    if rel == "docs/architecture" or rel.startswith("docs/architecture/"):
        raise DesignError(f"{rel} is under docs/architecture/; a move never touches it")
    if not (rel.startswith(FEATURES) and len(parts) >= 4 and parts[-2] == "diagrams"
            and rel.endswith((".md", ".drawio.svg"))):
        raise DesignError(f"{rel} is not a feature-owned diagram source (a .md or .drawio.svg file in a diagrams/ "
                          f"folder under {FEATURES})")
    return rel


def safe_move_path(root: Path, rel) -> Path:
    """`rel` (in the move write set) inside the repository, with no symbolic link or junction on
    the way (the parts that exist)."""
    return safe_path(root, _move_rel(rel), feature=False)


def _read_v2(root: Path, folder: Path, data: dict, names: set) -> Record:
    def bad(why: str) -> Record:
        return Record(folder, None, why)
    from . import registry
    if data.get("checksum") != _sha(_canonical(data)):
        return bad("journal.json does not match its checksum (it was changed or damaged)")
    if data.get("id") != folder.name or data.get("tool") != MOVE_TOOL or data.get("state") not in STATES:
        return bad("journal.json names another record, tool or an unknown state")
    if data.get("mode") not in MOVE_MODES:
        return bad("journal.json has an unknown move mode")
    if not isinstance(data.get("pid"), int) or not isinstance(data.get("host"), str):
        return bad("journal.json does not record its process")
    hist = data.get("history", [])
    if not isinstance(hist, list) or not all(isinstance(h, dict) for h in hist) or not isinstance(data.get("action", ""), str):
        return bad("journal.json has a malformed history")
    ops = data.get("ops")
    restore = data["mode"] == "restore"
    if not isinstance(ops, list) or not (1 if restore else 2) <= len(ops) <= MAX_FILES + (0 if restore else 1) or \
            not all(isinstance(o, dict) for o in ops):
        return bad("the operation list is malformed")
    if restore:                                          # Move back (B2b-2b): renames only, the registry is never written
        renames, reg = list(ops), None
        if any(o.get("kind") != "rename" for o in renames):
            return bad("a move back holds renames only (it never writes the registry)")
        if not (isinstance(data.get("registry_sha"), str) and HEX64.match(data["registry_sha"])):
            return bad("the registry revision of the move back is malformed")
    else:
        *renames, reg = ops
        if reg.get("kind") != "registry" or any(o.get("kind") != "rename" for o in renames):
            return bad("the operations must be renames followed by one registry operation")
    observed = data["mode"] == "adopt"
    claimed: dict[str, int] = {}                         # every path, as the file system compares it -> op
    for i, o in enumerate(renames):
        n = i + 1
        if set(o) != {"kind", "diagram_id", "from", "to", "via", "sha", "observed"}:
            return bad(f"rename {n} has unexpected or missing fields")
        if not (isinstance(o["diagram_id"], str) and DIAGRAM_ID_RE.match(o["diagram_id"])):
            return bad(f"rename {n}: the diagram ID is malformed")
        if not (isinstance(o["sha"], str) and HEX64.match(o["sha"])):
            return bad(f"rename {n}: the SHA-256 is malformed")
        if o["observed"] is not observed:
            return bad(f"rename {n}: observed does not match the record's mode")
        try:
            for key in ("from", "to"):
                safe_move_path(root, o[key])
            if o["via"] is not None:
                safe_move_path(root, o["via"])
        except DesignError as exc:
            return bad(f"rename {n}: {exc}")
        if o["from"] == o["to"]:
            return bad(f"rename {n}: the old and new paths are the same")
        case_only = o["from"].casefold() == o["to"].casefold()
        if o["via"] is not None:
            if observed or posixpath.dirname(o["via"]) != posixpath.dirname(o["to"]) or \
                    not posixpath.basename(o["via"]).startswith("."):
                return bad(f"rename {n}: the intermediate path is not a hidden file beside the destination")
        elif case_only and not observed:
            return bad(f"rename {n}: a case-only rename needs a recorded intermediate path")
        for key in ("from", "to", "via"):
            if o[key] is None:
                continue
            k = o[key].casefold()
            if k in claimed and not (claimed[k] == i and case_only and key in ("from", "to")):
                return bad(f"rename {n}: {o[key]} is also used by rename {claimed[k] + 1}")
            claimed[k] = i
    if restore:
        extra = names - {JOURNAL, ".journal.tmp"}
        if extra:
            return bad(f"unexpected files in the record: {', '.join(sorted(extra))}")
        return Record(folder, data, "")
    if set(reg) != {"kind", "path", "before_sha", "after_sha", "orig", "new"}:
        return bad("the registry operation has unexpected or missing fields")
    if reg["path"] != registry.REGISTRY or (reg["orig"], reg["new"]) != REGISTRY_BLOBS:
        return bad("the registry operation names another file")
    for key in ("before_sha", "after_sha"):
        if not (isinstance(reg[key], str) and HEX64.match(reg[key])):
            return bad(f"the registry {key} is malformed")
    if reg["before_sha"] == reg["after_sha"]:
        return bad("the registry original and replacement are the same")
    for blob, want in (("orig", "before_sha"), ("new", "after_sha")):
        bp = folder / reg[blob]
        try:
            if _is_link(bp) or not bp.is_file() or bp.stat().st_size > MAX_BYTES:
                return bad(f"{reg[blob]} is missing or not a plain file")
            if _sha(bp.read_bytes()) != reg[want]:
                return bad(f"{reg[blob]} does not match its recorded checksum")
        except OSError:
            return bad(f"{reg[blob]} cannot be read")
    extra = names - {JOURNAL, ".journal.tmp", *REGISTRY_BLOBS}
    if extra:
        return bad(f"unexpected files in the record: {', '.join(sorted(extra))}")
    why = _registry_change_problem((folder / reg["orig"]).read_bytes(), (folder / reg["new"]).read_bytes(), renames)
    if why:
        return bad(why)
    return Record(folder, data, "")


def _plain(value):
    """A parsed YAML value as plain Python (for exact comparison)."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _registry_change_problem(before: bytes, after: bytes, renames: list[dict]) -> str:
    """'' when `after` is `before` with exactly the renamed entries' `path` changed from `from` to
    `to` and nothing else (QA m3: a record never carries any other registry change)."""
    from . import registry
    try:
        old = _plain(registry._rt_yaml().load(before.decode("utf-8")))
        new = _plain(registry._rt_yaml().load(after.decode("utf-8")))
    except Exception as exc:                            # any parse failure: the record is not used
        return f"the preserved registry copies cannot be read ({type(exc).__name__})"
    if not (isinstance(old, dict) and isinstance(new, dict) and isinstance(old.get("diagrams"), list)
            and isinstance(new.get("diagrams"), list) and len(old["diagrams"]) == len(new["diagrams"])):
        return "the preserved registry copies do not have the same entries"
    if {k: v for k, v in old.items() if k != "diagrams"} != {k: v for k, v in new.items() if k != "diagrams"}:
        return "the registry replacement changes more than paths"
    moves = {o["diagram_id"]: (o["from"], o["to"]) for o in renames}
    seen = set()
    for a, b in zip(old["diagrams"], new["diagrams"]):
        if not (isinstance(a, dict) and isinstance(b, dict)) or a.get("diagram_id") != b.get("diagram_id"):
            return "the preserved registry copies do not have the same entries"
        ident = a.get("diagram_id")
        if ident in moves:
            if (a.get("path"), b.get("path")) != moves[ident]:
                return f"the registry replacement does not move {ident} from {moves[ident][0]} to {moves[ident][1]}"
            a, b = {k: v for k, v in a.items() if k != "path"}, {k: v for k, v in b.items() if k != "path"}
            seen.add(ident)
        if a != b:
            return f"the registry replacement changes {ident} beyond its path"
    if seen != set(moves):
        return "the registry replacement does not hold every moved diagram"
    return ""


def records(root: Path) -> list[Record]:
    """Every unresolved transaction record (valid or not), oldest first. Read only."""
    tx = _tx_root(root, create=False)
    if tx is None:
        return []
    out = []
    for name in sorted(os.listdir(tx)):
        p = tx / name
        if name == "windows" or name.endswith(".preparing") or name.endswith(".done") or name.startswith("."):
            continue
        if not ID_RE.match(name):                      # not a record this tooling made: never read or used
            continue
        if p.is_dir() or _is_link(p):
            r = _read_record(root, p)
            if not r.problem and r.data["state"] == "committed":
                continue                               # verified complete; only its removal was interrupted
            out.append(r)
    return out


def file_state(root: Path, f: dict) -> str:
    """updated (the replacement), original, changed (anything else) or missing."""
    try:
        p = safe_path(root, f["path"])
    except DesignError:
        return "changed"
    if not p.is_file():
        return "missing"
    try:
        h = _sha(p.read_bytes())
    except OSError:
        return "changed"
    return "updated" if h == f["after_sha"] else "original" if h == f["before_sha"] else "changed"


def _entry_sha(root: Path, rel: str) -> str | None:
    """SHA-256 of the file at exactly `rel` (its letter case as listed by its folder), "" for
    something else there (a folder, a link, unreadable), None when nothing has exactly that name."""
    try:
        p = safe_move_path(root, rel)
    except DesignError:
        return ""
    try:
        if p.name not in os.listdir(p.parent):
            return None
    except FileNotFoundError:
        return None
    except OSError:
        return ""
    try:
        if _is_link(p) or not stat.S_ISREG(os.lstat(p).st_mode):
            return ""
        return _sha(p.read_bytes())
    except OSError:
        return ""


def _rename_where(root: Path, op: dict) -> tuple[list[str], list[str]]:
    """(the paths holding exactly the source's bytes, the paths holding something else)."""
    match, other = [], []
    for name, rel in (("old", op["from"]), ("new", op["to"]), ("temp", op["via"])):
        if rel is None:
            continue
        h = _entry_sha(root, rel)
        if h is None:
            continue
        (match if h == op["sha"] else other).append(name)
    return match, other


def rename_state(root: Path, op: dict) -> str:
    """Where one rename stands, judged only by where the source's exact bytes are: old, new or temp
    (the recorded intermediate path) when at exactly that one; both when at more than one; changed
    when nowhere but something else is at one of its paths (the source was edited, or replaced);
    neither when nothing is at any of its paths. Something unrelated at another of its paths
    (`occupied`) is reported separately and is never overwritten."""
    match, other = _rename_where(root, op)
    if len(match) > 1:
        return "both"
    if match:
        return match[0]
    return "changed" if other else "neither"


def _same_file_at(root: Path, op: dict) -> list[str] | None:
    """When the source's bytes are at more than one of its paths and every one of them is the same
    file (a hard link: the interrupted link-then-unlink of a POSIX rename, QA M2), those location
    names; otherwise None (real copies are never removed)."""
    match, _other = _rename_where(root, op)
    if len(match) < 2:
        return None
    where = {"old": op["from"], "new": op["to"], "temp": op["via"]}
    try:
        first = safe_move_path(root, where[match[0]])
        if all(os.path.samefile(first, safe_move_path(root, where[m])) for m in match[1:]):
            return match
    except (OSError, DesignError):
        return None
    return None


def rename_occupied(root: Path, op: dict) -> list[str]:
    """Paths of this rename that hold something other than the source (never overwritten)."""
    _match, other = _rename_where(root, op)
    return [{"old": op["from"], "new": op["to"], "temp": op["via"]}[n] for n in other]


def registry_state(root: Path, op: dict) -> str:
    """original, replacement, or changed (anything else, including missing)."""
    h = _registry_sha(root)
    return "original" if h == op["before_sha"] else "replacement" if h == op["after_sha"] else "changed"


def restore_registry_state(root: Path, rec: Record) -> str:
    """For a Move back (never writes the registry): unchanged (still what it was when the record was
    prepared, so it still names the paths the sources go back to) or changed."""
    return "unchanged" if _registry_sha(root) == rec.data["registry_sha"] else "changed"


def _registry_sha(root: Path) -> str | None:
    from . import registry
    p = Path(root) / registry.REGISTRY
    return _sha(p.read_bytes()) if p.is_file() else None


def _source_changes(root: Path, rec: Record) -> list[str]:
    """What changed since the replacement bytes were computed (requirement 5)."""
    out = []
    if _registry_sha(root) != rec.data.get("registry_sha"):
        out.append("the diagram registry")
    for p, h in sorted(rec.data["sources"].items()):
        try:
            q = safe_path(root, p, feature=False)
            now = _sha(q.read_bytes()) if q.is_file() else None
        except (DesignError, OSError):
            now = None
        if now != h:
            out.append(p)
    return out


def describe(root: Path, rec: Record, live: bool | None = None) -> dict:
    """Everything the person deciding needs: each file's current state and what Complete, Undo
    and Abandon would do, and a token that changes whenever any of it changes."""
    root = Path(root)
    if live is None:
        live = _other_holds_lock(root)
    out = {"id": rec.id, "valid": not rec.problem, "problem": rec.problem, "live": live}
    if rec.problem:
        try:
            listing = sorted((n, os.lstat(rec.folder / n).st_size) for n in os.listdir(rec.folder))
        except OSError:
            listing = []
        out.update(files=[], complete={"possible": False, "reason": "the record cannot be trusted: " + rec.problem},
                   undo={"possible": False, "reason": "the record cannot be trusted: " + rec.problem},
                   abandon={"possible": not live, "effect": "removes the unreadable record; no document is changed"})
        out["token"] = _sha(json.dumps([rec.id, rec.problem, listing, live]).encode())[:16]
        return out
    if rec.is_move:
        return _describe_move(root, rec, live, out)
    d = rec.data
    files = [{"path": f["path"], "blocks": f["blocks"], "state": file_state(root, f)} for f in rec.files]
    changes = _source_changes(root, rec)
    to_write = [f["path"] for f in files if f["state"] == "original"]
    to_undo = [f["path"] for f in files if f["state"] == "updated"]
    left = [f["path"] for f in files if f["state"] in ("changed", "missing")]
    opened, unknown = open_documents(root)                # D6 also holds for recovery: never under an open editor
    busy = sorted({p for p in to_write + to_undo if _key(p) in opened})
    for f in files:
        f["open"] = "; ".join(opened.get(_key(f["path"]), []))
    if live:
        complete = undo = {"possible": False, "reason": "the registry lock is held by a process that may still be "
                                                       "running (or cannot be verified from here: another computer, "
                                                       "an unreadable lock file); wait for it, or check it with "
                                                       "`python -m tools.design registry unlock`"}
    elif busy or unknown:
        why = (f"close {', '.join(busy)} first: open in " + "; ".join(sorted({w for p in busy for w in opened[_key(p)]}))
               if busy else "a Feature Designer window's list of open documents cannot be read; try again in a moment")
        complete = {"possible": False, "reason": why, "writes": to_write, "left_alone": left}
        undo = {"possible": False, "reason": why, "restores": to_undo, "left_alone": left}
    else:
        complete = {"possible": not (to_write and changes), "writes": to_write, "left_alone": left,
                    "reason": (f"refused: {', '.join(changes)} changed since the update was prepared, so its "
                               "replacement text may be out of date; use Undo, then update again") if to_write and changes else ""}
        undo = {"possible": True, "restores": to_undo, "left_alone": left, "reason": ""}
    out.update(state=d["state"], action=d.get("action") or "", created=d.get("created", ""), pid=d["pid"],
               host=d["host"], files=files, source_changes=changes, complete=complete, undo=undo,
               abandon={"possible": not live, "effect": "removes the record and the preserved original and replacement "
                                                        "copies; every document stays exactly as it is now"})
    out["token"] = _sha(json.dumps([d["checksum"], [(f["path"], f["state"], bool(f["open"])) for f in files], changes, live,
                                    bool(unknown)], sort_keys=True).encode())[:16]
    return out


def _move_paths(rec: Record) -> list[str]:
    return [p for o in rec.renames for p in (o["from"], o["to"], o["via"]) if p is not None]


def _describe_move(root: Path, rec: Record, live: bool, out: dict) -> dict:
    """describe() for a version 2 (registry-move) record. `files` keeps the version 1 shape (one
    row per rename, and one for the registry) so every existing reader can show it."""
    d = rec.data
    reg = rec.registry_op
    adopt = d["mode"] == "adopt"
    rows = [{"path": f"{o['from']} -> {o['to']}", "blocks": [o["diagram_id"]], "state": rename_state(root, o),
             "occupied": rename_occupied(root, o),
             "rename": {"from": o["from"], "to": o["to"], "via": o["via"], "observed": o["observed"]}} for o in rec.renames]
    from . import registry
    restore = rec.restores
    rstate = restore_registry_state(root, rec) if restore else registry_state(root, reg)
    rows.append({"path": registry.REGISTRY, "blocks": [], "state": rstate})
    def blocked(o: dict, row: dict, goal: str) -> bool:
        """This rename cannot reach `goal` now: its file is in an unexpected state, an observed
        rename is not where it was found, or its next path is occupied (never overwritten)."""
        st = row["state"]
        if st == "both" and _same_file_at(root, o) is not None:
            return False                               # an interrupted rename: one file, resolvable
        if st in ("both", "neither", "changed"):
            return True
        if o["observed"]:
            return goal == "new" and st != "new"
        if st == goal:
            return False
        nxt = o["via"] if (o["via"] is not None and st != "temp") else (o["to"] if goal == "new" else o["from"])
        return nxt in row["occupied"]
    pairs = list(zip(rec.renames, rows[:-1]))
    stuck = [r["path"] for o, r in pairs if blocked(o, r, "new")]
    stuck_undo = [r["path"] for o, r in pairs if blocked(o, r, "old") and not o["observed"]]
    to_new = [r["path"] for o, r in pairs if r["state"] in ("old", "temp", "both") and not o["observed"]
              and r["path"] not in stuck]
    to_old = [r["path"] for o, r in pairs if r["state"] in ("new", "temp", "both") and not o["observed"]
              and r["path"] not in stuck_undo]
    opened, unknown = open_documents(root)
    busy = sorted({p for p in _move_paths(rec) if _key(p) in opened})
    for r in rows[:-1]:
        r["open"] = "; ".join(sorted({w for p in (r["rename"]["from"], r["rename"]["to"]) for w in opened.get(_key(p), [])}))
    rows[-1]["open"] = ""
    if live:
        complete = undo = {"possible": False, "reason": "the registry lock is held by a process that may still be "
                                                       "running (or cannot be verified from here); wait for it, or "
                                                       "check it with `python -m tools.design registry unlock`"}
    elif busy or unknown:
        why = (f"close {', '.join(busy)} first: open in " + "; ".join(sorted({w for p in busy for w in opened[_key(p)]}))
               if busy else "a Feature Designer window's list of open documents cannot be read; try again in a moment")
        complete = {"possible": False, "reason": why, "writes": to_new, "left_alone": stuck}
        undo = {"possible": False, "reason": why, "restores": to_old, "left_alone": stuck_undo}
    elif restore:                                      # Move back: renames only; the registry is never written
        complete = {"possible": rstate != "changed", "writes": to_new,
                    "left_alone": stuck + ([registry.REGISTRY] if rstate == "changed" else []),
                    "reason": ("refused: the registry changed since this move back was prepared, so it may no longer "
                               "name the paths the sources would go back to. Use Undo (the sources go back to where "
                               "they were found), or Abandon after checking the registry") if rstate == "changed" else
                              ("partly possible: the renames listed as left alone cannot reach their registered path "
                               "now (both, neither, changed, or the path is occupied)") if stuck else ""}
        undo = {"possible": True, "restores": to_old, "left_alone": stuck_undo, "reason": ""}
    else:
        reg_write = [] if rstate == "replacement" or stuck else [reg["path"]]
        complete = {"possible": rstate != "changed", "writes": to_new + reg_write,
                    "left_alone": stuck + ([reg["path"]] if rstate == "changed" else []),
                    "reason": ("refused: the registry was changed by something else since this move was prepared; it "
                               "is never overwritten. Use Undo for the files, or Abandon after checking the registry")
                              if rstate == "changed" else
                              ("partly possible: the renames listed as left alone cannot reach their new path now (both, "
                               "neither, changed, not where an observed rename was found, or the next path is "
                               "occupied), so the registry replacement is not written until every source is at its "
                               "new path") if stuck else ""}
        undo = {"possible": True, "restores": to_old + ([reg["path"]] if rstate == "replacement" else []),
                "left_alone": stuck_undo + ([reg["path"]] if rstate == "changed" else []),
                "reason": ""}
    out.update(tool=MOVE_TOOL, mode=d["mode"], state=d["state"], action=d.get("action") or "",
               created=d.get("created", ""), pid=d["pid"], host=d["host"], files=rows, source_changes=[],
               registry=rstate, complete=complete, undo=undo,
               abandon={"possible": not live, "effect": ("removes the record; every source and the registry stay "
                                                         "exactly as they are now") if restore else
                                                        ("removes the record and its copies of the registry; every "
                                                         "source and the registry stay exactly as they are now")})
    out["token"] = _sha(json.dumps([d["checksum"], [(r["path"], r["state"], r.get("occupied", []), bool(r["open"]))
                                                    for r in rows], live, bool(unknown)], sort_keys=True).encode())[:16]
    return out


def status(root: Path) -> list[dict]:
    """Every unresolved record with its description. Read only (used by `check`, the Feature
    Designer and `transaction status`)."""
    root = Path(root).resolve()
    live = _other_holds_lock(root)
    return [describe(root, r, live) for r in records(root)]


def held(root: Path) -> tuple[set[str], list[str]]:
    """Paths held by unresolved records, and the IDs of records that hold everything: records
    that cannot be read (what they cover is unknown) and unresolved registry moves (Q1: the
    registry and every generated text derived from it). A move also holds its source,
    destination and intermediate paths and the registry file."""
    from . import registry
    paths: set[str] = set()
    bad: list[str] = []
    for r in records(root):
        if r.problem:
            bad.append(r.id)
        elif r.is_move:
            bad.append(r.id)
            paths.update(_move_paths(r))
            paths.add(registry.REGISTRY)
        else:
            paths.update(f["path"] for f in r.files)
    return paths, bad


def pending_moves(root: Path) -> list[str]:
    """IDs of unresolved registry-move records (valid ones)."""
    return [r.id for r in records(root) if not r.problem and r.is_move]


def blocker_message(root: Path, ids: list[str]) -> str:
    """Why everything is held: an unreadable record, or an unresolved registry move."""
    moves = set(pending_moves(root))
    mv = [i for i in ids if i in moves]
    unreadable = [i for i in ids if i not in moves]
    parts = []
    if unreadable:
        parts.append(f"an update record cannot be read ({', '.join(unreadable)})")
    if mv:
        parts.append(f"a registry move is unresolved ({', '.join(mv)})")
    return " and ".join(parts)


def registry_guard(root: Path) -> None:
    """For every registry writer except recovery (Q1): refuse while a registry move is unresolved
    or a record cannot be read (it could be one)."""
    _paths, bad = held(root)
    if bad:
        raise DesignError(f"{blocker_message(root, bad)}, so the diagram registry is not changed until it is "
                          f"resolved: run `python -m tools.design transaction status` ({CODE})")


def problems(root: Path) -> list[Problem]:
    """For `check`: one problem per unresolved record (E16)."""
    out = []
    for r in records(root):
        if not r.problem and r.is_move:
            held_ids = ", ".join(f"{o['diagram_id']} ({o['from']} -> {o['to']})" for o in r.renames)
            out.append(Problem(f"{TX_ROOT}/{r.id}", f"a registry move was interrupted ({r.data['state']}) and holds "
                               f"{held_ids}: no registry change and no refresh of generated text until it is resolved: "
                               f"run `python -m tools.design transaction status` ({CODE})"))
            continue
        what = (f"cannot be read ({r.problem})" if r.problem else
                f"was interrupted ({r.data['state']}) and holds {len(r.files)} document(s): "
                + ", ".join(f['path'] for f in r.files))
        out.append(Problem(f"{TX_ROOT}/{r.id}", f"an update of closed documents {what}; nothing is written to those "
                           f"documents until it is resolved: run `python -m tools.design transaction status` ({CODE})"))
    return out


def guard(root: Path, paths=None) -> None:
    """For every cooperating writer (D3), inside the registry lock: refuse to write a document
    held by an unresolved record (paths None: any feature document). Folders no running process
    can own are removed first (only while this process holds the lock)."""
    from . import registry
    if registry.holds_lock(root):
        _remove_debris(root)
    hold, bad = held(root)
    if bad:
        raise DesignError(f"{blocker_message(root, bad)}, so no feature document is written until "
                          f"it is resolved: run `python -m tools.design transaction status` ({CODE})")
    hit = sorted(hold if paths is None else hold & set(paths))
    if hit:
        raise DesignError(f"{', '.join(hit)} {'is' if len(hit) == 1 else 'are'} part of an interrupted update; nothing "
                          f"was written. Resolve it first: `python -m tools.design transaction status` ({CODE})")


# --------------------------------------------------------------------------- locking

def _other_holds_lock(root: Path) -> bool:
    """Whether another process that may still be running holds the registry lock: the same check
    as `registry unlock` (the operating-system lock its process holds until it ends)."""
    from . import registry
    if registry.holds_lock(root):
        return False
    if not (Path(root) / registry.LOCK).exists():
        return False
    return not registry.unlock(root, confirm=False, patient=False).removable   # one instant: never keep the file open


def _remove_flat(folder: Path) -> None:
    """Remove a record folder (it only ever holds plain files)."""
    for name in sorted(os.listdir(folder)):
        p = folder / name
        if p.is_dir() and not _is_link(p):
            raise DesignError(f"{folder.name} contains a folder ({name}); remove it by hand")
        os.unlink(p)
    os.rmdir(folder)


def _remove_debris(root: Path) -> list[str]:
    """Inside the lock: folders no running process can own. `<id>.preparing` (no document was
    touched yet), `<id>.done` (resolved, being removed), and records whose state is "committed"
    (every document was verified)."""
    tx = _tx_root(root, create=False)
    done = []
    if tx is None:
        return done
    for name in sorted(os.listdir(tx)):
        p = tx / name
        if _is_link(p) or not p.is_dir():
            continue
        try:                                           # pre-PR review: best effort; what cannot be removed now stays
            if (name.endswith(".preparing") or name.endswith(".done")) and ID_RE.match(name.rsplit(".", 1)[0]):
                _remove_flat(p)                        # pending (`transaction status` lists it) and never blocks
                done.append(name)                      # the command that is running
            elif ID_RE.match(name):
                r = _read_record(root, p)
                if not r.problem and r.data["state"] == "committed":
                    if r.is_move:
                        _regenerate_index(root)
                    _finish(root, r)
                    done.append(name)
        except (OSError, DesignError):
            continue
    return done


def _regenerate_index(root: Path) -> str:
    """G4: diagram-index.md is derived from the registry and regenerated, never journalled. Best
    effort (QA m4): if it cannot be written now, `check` reports it stale and `index` rewrites it;
    it never blocks or reverses the move, recovery or another writer. Returns '' when it was
    written (or was already up to date), otherwise why not (pre-PR review: reported, never claimed)."""
    from . import registry
    try:
        registry.write_diagram_index(root)
    except Exception as exc:                           # derived output only: nothing depends on it here
        return f"{type(exc).__name__}: {exc}"[:300]
    return ""


def index_warning(problem: str) -> str:
    return (f"{DIAGRAM_INDEX_NAME} could not be regenerated ({problem}); the identity change above is complete and is "
            "not affected. `check` reports the index as out of date until `python -m tools.design index` rewrites it")


DIAGRAM_INDEX_NAME = "designs/index/diagram-index.md"


def _finish_safely(root: Path, rec: Record) -> str:
    """Remove a resolved record after its primary operation was verified (pre-PR review). Returns ''
    when removed, otherwise why not: the failure is reported as pending cleanup, never as a failure
    of the operation, and the removal is retried by later diagram commands."""
    try:
        _finish(root, rec)
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"[:300]
    return ""


def cleanup_warning(rec: Record, problem: str, action: str) -> str:
    """What a pending cleanup means: whether the record is still listed (and what that holds) or only
    its removal is unfinished. Never promises when the removal will succeed."""
    listed = rec.folder.is_dir() and rec.data is not None and rec.data.get("state") != "committed"
    if listed:
        what = ("the registry" if rec.is_move else "its documents")
        return (f"removing the record {rec.id} failed ({problem}). It is still listed by `python -m tools.design "
                f"transaction status` and holds {what} until it is removed: repeating {action.capitalize()} changes "
                "nothing more and tries the removal again. It may stay pending until the cause (for example another "
                "program using the folder) is removed")
    return (f"removing the record {rec.id} failed ({problem}). It is marked as completed: it holds nothing and is never "
            "carried out again. Later diagram commands retry the removal, which may stay pending until the cause (for "
            "example another program using the folder) is removed; `python -m tools.design transaction status` lists it "
            "meanwhile")


def pending_cleanup(root: Path) -> list[dict]:
    """Record folders whose operation is over but whose removal is unfinished (read only): completed
    and verified records, resolved records being removed (`.done`), and preparations that never
    started (`.preparing`). None of them holds anything or is ever carried out again."""
    tx = _tx_root(root, create=False)
    out: list[dict] = []
    if tx is None:
        return out
    for name in sorted(os.listdir(tx)):
        p = tx / name
        if name == "windows" or _is_link(p) or not p.is_dir():
            continue
        if name.endswith(".done") or name.endswith(".preparing"):
            base, kind = name.rsplit(".", 1)[0], ("resolved; its removal is unfinished" if name.endswith(".done") else
                                                   "never started (interrupted while it was prepared); nothing was changed")
        else:
            base = name
            r = _read_record(root, p) if ID_RE.match(name) else None
            if r is None or r.problem or r.data["state"] != "committed":
                continue
            kind = "completed and verified; its removal is unfinished"
        if ID_RE.match(base):
            out.append({"id": base, "folder": name, "kind": kind})
    return out


def _finish(root: Path, rec: Record) -> None:
    """Remove a resolved record: renamed first, so an interruption leaves only `<id>.done`."""
    done = rec.folder.with_name(rec.id + ".done")
    os.rename(rec.folder, done)
    _fault(root, "after-done-rename")
    for i, name in enumerate(sorted(os.listdir(done))):
        os.unlink(done / name)
        _fault(root, f"during-cleanup:{i + 1}")
    os.rmdir(done)


def _set(root: Path, rec: Record, **changes) -> None:
    rec.data.update(changes)
    rec.data.setdefault("history", []).append({"time": _now(), "state": rec.data["state"],
                                               "action": rec.data.get("action") or ""})
    _save_journal(rec.folder, rec.data)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- planning

def sources_token(root: Path, known=None) -> str:
    """Changes whenever the registry or any diagram source changes (what the listed documents'
    replacement text is computed from)."""
    from . import diagrams
    known = diagrams.sources(root) if known is None else known
    body = {k: [s.kind, s.title, s.path, s.anchor, list(s.lines), s.legend, s.closed, s.problem]
            for k, s in sorted(known.items())}
    return _sha(json.dumps([_registry_sha(root), body], sort_keys=True, ensure_ascii=True).encode())[:16]


def affected(root: Path, exclude_window: str = "") -> dict:
    """Feature documents on disk whose diagram blocks `refresh-blocks` would refresh, with their
    hashes, the conflicts it would leave alone, and why a document would be excluded. Read only."""
    from . import diagrams
    from .workspace import discover
    root = Path(root).resolve()
    known = diagrams.sources(root)
    hold, bad = held(root)
    opened, unknown = open_documents(root, exclude_window)
    docs = []
    features, _ = discover(root)
    for f in features:
        if not f.meta_ok:
            continue
        try:
            p = safe_path(root, f.path)
            data = p.read_bytes()
            text = data.decode("utf-8")
        except (DesignError, OSError, UnicodeDecodeError):
            continue
        blocks, _ = diagrams.scan(text)
        if not blocks or diagrams.blocking(text, f.path, known):
            continue
        todo = diagrams.regenerated(text, f.path, known)
        if not todo:
            continue
        lines = text.replace("\r\n", "\n").split("\n")
        ids = [diagrams.START.match(new[0]).group("id") for _s, _e, new in todo]
        conflicts = [b.diagram_id for b in blocks if diagrams._usable(b, known) and diagrams.classify(
            b, lines[b.start + 1:b.end], diagrams.render(known[b.diagram_id], f.path)) in diagrams.CONFLICTS]
        excluded = ((blocker_message(root, bad) + ": resolve it first") if bad else
                    "part of an update that is running or was interrupted" if f.path in hold else
                    "open in " + "; ".join(opened[_key(f.path)]) if _key(f.path) in opened else "")
        docs.append({"path": f.path, "sha256": _sha(data), "blocks": ids, "conflicts": conflicts, "excluded": excluded})
    return {"documents": docs, "sources_token": sources_token(root, known), "unknown_windows": unknown,
            "unreadable_records": bad}


# --------------------------------------------------------------------------- the update

def update(root: Path, requests: list[tuple[str, str]], expect_token: str | None = None) -> dict:
    """Refresh the listed documents (path, expected SHA-256) as one transaction."""
    from . import diagrams, registry
    from .workspace import discover
    root = Path(root).resolve()
    if not requests:
        raise DesignError("no document to update")
    paths = [p for p, _ in requests]
    if len(set(paths)) != len(paths):
        raise DesignError("a document is listed twice")
    if len(paths) > MAX_FILES:
        raise DesignError(f"at most {MAX_FILES} documents per update")
    with registry.lock(root):
        _git_ready(root)
        _remove_debris(root)
        guard(root, paths)
        features = {f.path: f for f in discover(root)[0]}
        for p in paths:
            safe_path(root, p)
            if p not in features or not features[p].meta_ok:
                raise DesignError(f"{p} is not a feature specification with valid metadata; nothing was changed")
        opened, unknown = open_documents(root)          # every window, the caller's too (it may have opened one since)
        if unknown:
            raise DesignError("a Feature Designer window's list of open documents cannot be read "
                              f"({', '.join(unknown)}), so no document is updated now. Try again in a moment; if it "
                              "stays unreadable, see `python -m tools.design transaction windows`")
        busy_docs = [f"{p} is open in {'; '.join(opened[_key(p)])}" for p in paths if _key(p) in opened]
        if busy_docs:
            raise DesignError("; ".join(busy_docs) + ". Documents open in an editor are updated there, not on disk; "
                              "nothing was changed")
        known = diagrams.sources(root)
        token = sources_token(root, known)
        if expect_token is not None and expect_token != token:
            raise DesignError("a diagram source or the registry changed since the documents were listed; nothing was "
                              "changed. List them again")
        plan = []
        for p, expect in requests:
            data = safe_path(root, p).read_bytes()
            if _sha(data) != expect:
                raise DesignError(f"{p} changed since it was listed; nothing was changed. List the documents again")
            text = data.decode("utf-8")
            if diagrams.blocking(text, p, known):
                raise DesignError(f"{p} has a diagram problem that must be fixed first; nothing was changed")
            todo = diagrams.regenerated(text, p, known)
            new = diagrams.apply(text, p, known).encode("utf-8")
            if not todo or new == data:
                raise DesignError(f"{p} has no out-of-date diagram block; nothing was changed. List the documents again")
            ids = [diagrams.START.match(n[0]).group("id") for _s, _e, n in todo]
            plan.append((p, data, new, ids, sorted({known[i].path for i in ids})))
        src_revs = {}
        for _p, _d, _n, _ids, srcs in plan:
            for s in srcs:
                q = safe_path(root, s, feature=False)
                src_revs[s] = _sha(q.read_bytes())
        rec = _prepare(root, plan, src_revs)
        # D4 and requirement 5: the repository, the registry and the sources once more, just before writing
        try:
            _git_ready(root)
            if sources_token(root) != token or _source_changes(root, rec):
                raise DesignError("a diagram source or the registry changed while the update was prepared")
        except DesignError as exc:
            cleanup = _finish_safely(root, rec)        # no document was touched
            raise DesignError(f"{exc}; nothing was changed"
                              + (f"; {cleanup_warning(rec, cleanup, 'abandon')}" if cleanup else "")) from None
        return _commit(root, rec)


def _prepare(root: Path, plan, src_revs: dict) -> Record:
    tx = _tx_root(root, create=True)
    tx_id = f"tx-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"
    staging = tx / (tx_id + ".preparing")
    staging.mkdir()
    files = []
    for i, (p, data, new, ids, _srcs) in enumerate(plan):
        _write_new(staging / f"{i}.orig", data)
        _fault(root, f"after-orig:{i + 1}")
        _write_new(staging / f"{i}.new", new)
        _fault(root, f"after-new:{i + 1}")
        files.append({"path": p, "before_sha": _sha(data), "after_sha": _sha(new), "before_size": len(data),
                      "after_size": len(new), "orig": f"{i}.orig", "new": f"{i}.new", "blocks": ids})
    data = {"format": FORMAT, "version": VERSION, "id": tx_id, "tool": "refresh-blocks", "pid": os.getpid(),
            "host": platform.node(), "created": _now(), "state": "prepared", "action": "",
            "registry_sha": _registry_sha(root), "sources": src_revs, "files": files,
            "history": [{"time": _now(), "state": "prepared", "action": ""}]}
    _fault(root, "before-journal")
    _save_journal(staging, data)
    _fault(root, "after-journal")
    os.rename(staging, tx / tx_id)
    _fsync_dir(tx)
    _fault(root, "after-prepare")
    rec = _read_record(root, tx / tx_id)
    if rec.problem:                                    # what was just written must read back exactly
        raise DesignError(f"the update record could not be verified ({rec.problem}); no document was changed")
    return rec


def _write_file(root: Path, rec: Record, f: dict, want: str, blob: str) -> str:
    """Replace one document with `blob`, only if it currently has `want` (compare and swap).
    "skipped": not written (it did not have `want`); "written": replaced and verified;
    "unverified": replaced, but the file read back is not what was written."""
    _git_ready(root)
    p = safe_path(root, f["path"])
    if not p.is_file() or _sha(p.read_bytes()) != want:
        return "skipped"
    data = (rec.folder / f[blob]).read_bytes()
    if _sha(data) != f["after_sha" if blob == "new" else "before_sha"]:
        raise DesignError(f"the preserved copy {f[blob]} no longer matches its checksum; nothing was written to {f['path']}")
    _replace(p, data)
    return "written" if _sha(p.read_bytes()) == _sha(data) else "unverified"


def _commit(root: Path, rec: Record) -> dict:
    _set(root, rec, state="committing")
    _fault(root, "after-committing-mark")
    failure = ""
    replaced = set()                                   # the documents this update wrote
    for i, f in enumerate(rec.files):
        try:
            if os.environ.get("DESIGN_TEST_FAULT") == f"change-before-replace:{i + 1}" and _fault_here(root):
                with open(safe_path(root, f["path"]), "ab") as h:      # a concurrent external edit (tests only)
                    h.write(b"\nexternal edit\n")
            _fault(root, f"before-replace:{i + 1}")
            done = _write_file(root, rec, f, f["before_sha"], "new")
            if done == "skipped":
                failure = f"{f['path']} changed during the update"
                break
            replaced.add(f["path"])
            if done == "unverified":
                failure = f"{f['path']} was replaced, but what is on disk now is not what was written"
                break
            _fault(root, f"after-replace:{i + 1}")
        except (OSError, DesignError) as exc:
            failure = f"{f['path']} could not be written ({exc})"
            replaced.add(f["path"])                    # it may or may not have been replaced
            break
    if not failure:
        _fault(root, "before-committed-mark")
        _set(root, rec, state="committed")
        _fault(root, "after-committed-mark")
        out = {"ok": True, "id": rec.id, "files": [{"path": f["path"], "blocks": f["blocks"], "state": "updated"}
                                                   for f in rec.files], "warnings": []}
        cleanup = _finish_safely(root, rec)            # pre-PR review: the update is complete and verified either way
        if cleanup:
            out["warnings"].append(cleanup_warning(rec, cleanup, "complete"))
        return out
    _set(root, rec, state="rolling-back", action="rollback")
    for i, f in enumerate(rec.files):
        try:
            if file_state(root, f) == "updated":
                _write_file(root, rec, f, f["after_sha"], "orig")
        except (OSError, DesignError):
            pass
        _fault(root, f"rollback-after:{i + 1}")
    states = {f["path"]: file_state(root, f) for f in rec.files}
    # Resolved when no document still holds this update's text, and every document it wrote is back
    # to its original; a document it never wrote that someone else changed is theirs, not this update's.
    ours = [p for p, st in states.items() if st == "updated" or (p in replaced and st != "original")]
    if not ours:
        cleanup = _finish_safely(root, rec)
        others = [p for p, st in states.items() if st != "original"]
        raise DesignError(f"{failure}; every document this update wrote is back to its original, so this update "
                          "changed nothing" + (f" ({', '.join(others)} was changed by another program before this "
                                               "update wrote it)" if others else "")
                          + (f"; {cleanup_warning(rec, cleanup, 'undo')}" if cleanup else ""))
    _set(root, rec, state="needs-attention")
    left = ", ".join(f"{p} ({states[p]})" for p in ours)
    raise DesignError(f"{failure}; PARTLY DONE: not every document could be put back ({left}). The record "
                      f"{rec.id} keeps every original: run `python -m tools.design transaction status` ({CODE})")


# --------------------------------------------------------------------------- recovery

def _stale_lock(root: Path) -> str:
    """Before an explicit recovery action: remove a registry lock that no process holds (the
    process that took it was terminated), with the same verification as `registry unlock`."""
    from . import registry
    if not (Path(root) / registry.LOCK).exists():
        return ""
    st = registry.unlock(root, confirm=False)
    if not st.removable:
        return ""
    registry.unlock(root, confirm=True)
    return f"removed the registry lock left by process {st.pid}, which has ended"


def resolve(root: Path, tx_id: str, action: str, token: str) -> dict:
    """Complete, Undo or Abandon one record, only on the state the person saw (`token`)."""
    from . import diagrams, registry
    root = Path(root).resolve()
    if action not in ("complete", "undo", "abandon"):
        raise DesignError("the action must be complete, undo or abandon")
    if not isinstance(tx_id, str) or not ID_RE.match(tx_id):
        raise DesignError(f"{tx_id!r} is not an update record ID")
    note = _stale_lock(root)
    with registry.lock(root):
        _git_ready(root)
        _remove_debris(root)
        tx = _tx_root(root, create=False)
        folder = tx / tx_id if tx is not None else None
        if folder is None or not (folder.is_dir() or _is_link(folder)):
            return {"ok": True, "id": tx_id, "action": action, "already": True, "note": note,
                    "message": "this update was already resolved (here or in another window, by Complete, Undo or "
                               "Abandon); nothing was done now. Check the documents"}
        rec = _read_record(root, folder)
        now = describe(root, rec, live=False)
        if now["token"] != token:
            raise DesignError("the documents or the record changed since they were shown; nothing was changed. Show "
                              "the update again and decide on what it shows now")
        if action == "abandon":
            if _is_link(folder):                    # only the link itself: never anything it points to
                try:
                    os.unlink(folder)
                except OSError:
                    os.rmdir(folder)                     # a directory junction (Windows)
            elif rec.problem:
                done = folder.with_name(tx_id + ".done")
                os.rename(folder, done)
                _remove_flat(done)
            else:
                _finish(root, rec)
            return {"ok": True, "id": tx_id, "action": action, "note": note, "files": now["files"],
                    "message": "the record was removed; no document was changed"}
        if rec.problem:
            raise DesignError(f"the record cannot be trusted ({rec.problem}): only Abandon is possible")
        if rec.is_move:
            return _resolve_move(root, rec, action, now, note)
        if action == "undo" and not now["undo"]["possible"]:
            raise DesignError(now["undo"]["reason"])
        if action == "complete":
            if not now["complete"]["possible"]:
                raise DesignError(now["complete"]["reason"])
            known = diagrams.sources(root)                     # the replacement is still exactly what `index` would write
            for f in rec.files:
                if file_state(root, f) == "original":
                    orig = (rec.folder / f["orig"]).read_bytes().decode("utf-8")
                    if diagrams.apply(orig, f["path"], known).encode("utf-8") != (rec.folder / f["new"]).read_bytes():
                        raise DesignError(f"the replacement for {f['path']} is no longer what its sources generate; "
                                          "use Undo, then update again. Nothing was changed")
            _set(root, rec, state="completing", action="complete")
            _fault(root, "complete-after-mark")
            for i, f in enumerate(rec.files):
                if file_state(root, f) == "original":
                    _write_file(root, rec, f, f["before_sha"], "new")
                _fault(root, f"complete-after:{i + 1}")
            goal = "updated"
        else:
            _set(root, rec, state="undoing", action="undo")
            _fault(root, "undo-after-mark")
            for i, f in enumerate(rec.files):
                if file_state(root, f) == "updated":
                    _write_file(root, rec, f, f["after_sha"], "orig")
                _fault(root, f"undo-after:{i + 1}")
            goal = "original"
        files = [{"path": f["path"], "blocks": f["blocks"], "state": file_state(root, f)} for f in rec.files]
        if all(f["state"] == goal for f in files):
            if goal == "updated":
                _set(root, rec, state="committed")
            message = ("completed: every document is updated" if goal == "updated" else
                       "undone: every document is as it was before the update")
            out = {"ok": True, "id": tx_id, "action": action, "note": note, "files": files, "warnings": []}
            cleanup = _finish_safely(root, rec)        # pre-PR review: the documents are verified either way
            if cleanup:
                out["warnings"].append(cleanup_warning(rec, cleanup, action))
                message += "; warning: " + out["warnings"][-1]
            out["message"] = message
            return out
        _set(root, rec, state="needs-attention")
        return {"ok": False, "id": tx_id, "action": action, "note": note, "files": files,
                "message": "partly done: the documents marked changed or missing were left alone; the record is kept"}


# --------------------------------------------------------------------------- registry moves (version 2)

def _move_rename(root: Path, src: str, dst: str, sha: str) -> str:
    """Rename exactly `src` to `dst`, only if `src` has exactly the expected bytes and nothing is at
    `dst` (in any letter case; never overwritten). "skipped" (not done), "done" (verified), or
    "unverified" (renamed, but the result is not as expected)."""
    _git_ready(root)
    ps, pd = safe_move_path(root, src), safe_move_path(root, dst)
    if _entry_sha(root, src) != sha:
        return "skipped"
    if os.path.lexists(pd) and not (os.path.normcase(str(ps)) == os.path.normcase(str(pd))
                                    and _entry_sha(root, dst) is None):
        return "skipped"
    pd.parent.mkdir(parents=True, exist_ok=True)       # a new diagrams/ folder; folders are never removed (Q2)
    safe_move_path(root, dst)                          # nothing on the way became a link
    if sys.platform == "win32":
        os.rename(ps, pd)                              # fails if the destination exists
    else:
        os.link(ps, pd)                                # fails if the destination exists (no silent overwrite)
        os.unlink(ps)
    _fsync_dir(pd.parent)
    if ps.parent != pd.parent:
        _fsync_dir(ps.parent)
    return "done" if _entry_sha(root, dst) == sha and _entry_sha(root, src) is None else "unverified"


def _drive(root: Path, rec: Record, i: int, op: dict, goal: str, tag: str) -> str:
    """Move one rename's file to `goal` (old or new), through its intermediate path when it has
    one. Only a file found in exactly one expected place is moved; anything else is left alone.
    Returns the state afterwards."""
    where = {"old": op["from"], "new": op["to"], "temp": op["via"]}
    st = rename_state(root, op)
    if st == "both":                                   # QA M2: one file at two paths (an interrupted POSIX rename)
        same = _same_file_at(root, op)
        if same is None:
            return st                                  # real copies: left alone
        keep = goal if goal in same else "temp" if "temp" in same else same[0]
        _git_ready(root)                               # QA S1 minor: as before every other change of a path
        for name in same:
            if name != keep:
                drop = safe_move_path(root, where[name])
                if os.path.samefile(drop, safe_move_path(root, where[keep])):   # checked again just before
                    os.unlink(drop)
        _fsync_dir(safe_move_path(root, where[keep]).parent)
        st = rename_state(root, op)
    if st == goal or st not in where or where[st] is None:
        return st
    if op["via"] is not None and st != "temp":
        if _move_rename(root, where[st], op["via"], op["sha"]) != "done":
            return rename_state(root, op)
        _fault(root, f"{tag}-temp:{i + 1}")
        st = "temp"
    _move_rename(root, where[st], where[goal], op["sha"])
    return rename_state(root, op)


def _write_registry(root: Path, rec: Record, want: str, blob: str) -> str:
    """Compare-and-swap of the registry file: replaced only while it has `want`."""
    from . import registry
    reg = rec.registry_op
    _git_ready(root)
    p = safe_path(root, registry.REGISTRY, feature=False)
    if _registry_sha(root) != want:
        return "skipped"
    data = (rec.folder / reg[blob]).read_bytes()
    if _sha(data) != reg["after_sha" if blob == "new" else "before_sha"]:
        raise DesignError(f"the preserved copy {reg[blob]} no longer matches its checksum; the registry was not written")
    _replace(p, data, prefix=".registry.")
    return "written" if _registry_sha(root) == _sha(data) else "unverified"


def prepare_move(root: Path, mode: str, renames: list[dict], registry_before: bytes, registry_after: bytes) -> Record:
    """Write and verify a version 2 record (inside the registry lock; the caller validated the
    batch). `renames`: diagram_id, from, to, via (or None), sha. Nothing outside the record is
    touched. A Move back (mode restore) records `registry_before`'s SHA-256 only: it never writes
    the registry, so it keeps no copies of it (`registry_after` is ignored)."""
    from . import registry
    if mode not in MOVE_MODES:
        raise DesignError(f"unknown move mode {mode!r}")
    if not registry.holds_lock(root):
        raise DesignError("a registry move is prepared only inside the registry lock")
    registry_guard(root)                               # QA M1: never a second move, or beside an unreadable record
    if not isinstance(renames, list) or not 1 <= len(renames) <= MAX_FILES:   # QA m5: the shape, before anything is written
        raise DesignError("a move needs 1 to %d renames" % MAX_FILES)
    for r in renames:
        if not (isinstance(r, dict) and {"diagram_id", "from", "to", "sha"} <= set(r) <= {"diagram_id", "from", "to", "sha", "via"}
                and all(isinstance(r[k], str) for k in ("diagram_id", "from", "to", "sha"))
                and isinstance(r.get("via"), (str, type(None)))):
            raise DesignError(f"a rename is malformed: {r!r}")
    if not (isinstance(registry_before, bytes) and isinstance(registry_after, bytes)):
        raise DesignError("the registry copies must be bytes")
    tx = _tx_root(root, create=True)
    tx_id = f"tx-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}"
    staging = tx / (tx_id + ".preparing")
    staging.mkdir()
    restore = mode == "restore"
    if not restore:
        _write_new(staging / "registry.orig", registry_before)
        _fault(root, "move-after-orig")
        _write_new(staging / "registry.new", registry_after)
        _fault(root, "move-after-new")
    ops = [{"kind": "rename", "diagram_id": r["diagram_id"], "from": r["from"], "to": r["to"], "via": r.get("via"),
            "sha": r["sha"], "observed": mode == "adopt"} for r in renames]
    if not restore:
        ops.append({"kind": "registry", "path": registry.REGISTRY, "before_sha": _sha(registry_before),
                    "after_sha": _sha(registry_after), "orig": "registry.orig", "new": "registry.new"})
    data = {"format": FORMAT, "version": MOVE_VERSION, "id": tx_id, "tool": MOVE_TOOL, "mode": mode,
            "pid": os.getpid(), "host": platform.node(), "created": _now(), "state": "prepared", "action": "",
            "ops": ops, "history": [{"time": _now(), "state": "prepared", "action": ""}]}
    if restore:
        data["registry_sha"] = _sha(registry_before)
    _fault(root, "move-before-journal")
    _save_journal(staging, data)
    _fault(root, "move-after-journal")
    os.rename(staging, tx / tx_id)
    _fsync_dir(tx)
    _fault(root, "move-after-prepare")
    rec = _read_record(root, tx / tx_id)
    if rec.problem:
        _remove_flat(tx / tx_id)                       # nothing outside the record was touched
        raise DesignError(f"the move record could not be verified ({rec.problem}); nothing was changed")
    return rec


def commit_move(root: Path, rec: Record) -> dict:
    """Carry out a prepared move record (inside the registry lock): the renames in order (an
    observed one is only verified), then the registry. On a failure, what this move did is put
    back where it is still exactly as it left it; otherwise the record is kept (needs-attention)."""
    _set(root, rec, state="committing")
    _fault(root, "move-after-committing-mark")
    failure = ""
    for i, op in enumerate(rec.renames):
        try:
            if op["observed"]:
                st = rename_state(root, op)
                if st != "new":
                    failure = f"{op['to']} no longer holds {op['diagram_id']} as it was found ({st})"
                    break
                continue
            _fault(root, f"move-before-rename:{i + 1}")
            st = _drive(root, rec, i, op, "new", "move")
            if st != "new":
                failure = f"{op['from']} could not be moved to {op['to']} ({st})"
                break
            _fault(root, f"move-after-rename:{i + 1}")
        except (OSError, DesignError) as exc:
            failure = f"{op['from']} could not be moved to {op['to']} ({exc})"
            break
    wrote_registry = False
    if not failure and rec.restores:                   # Move back: the registry is never written, only checked
        if restore_registry_state(root, rec) != "unchanged":
            failure = "the registry changed while the sources were moved back"
    elif not failure:
        try:
            _fault(root, "move-before-registry")
            done = _write_registry(root, rec, rec.registry_op["before_sha"], "new")
            wrote_registry = done != "skipped"
            if done != "written":
                failure = ("the registry changed while the move ran" if done == "skipped" else
                           "the registry was replaced, but what is on disk now is not what was written")
            else:
                _fault(root, "move-after-registry")
        except (OSError, DesignError) as exc:
            failure = f"the registry could not be written ({exc})"
            wrote_registry = True                      # it may or may not have been replaced
    if not failure:
        _fault(root, "move-before-committed-mark")
        _set(root, rec, state="committed")
        _fault(root, "move-after-committed-mark")
        # The identity change is complete and verified from here on; what follows is secondary (pre-PR review).
        index = _regenerate_index(root)                # before the record goes: a crash while removing it leaves nothing stale
        _fault(root, "move-before-cleanup")
        cleanup = _finish_safely(root, rec)
        return {"ok": True, "id": rec.id, "renames": [{"diagram_id": o["diagram_id"], "from": o["from"], "to": o["to"]}
                                                       for o in rec.renames],
                "index": {"regenerated": not index, "problem": index},
                "warnings": ([index_warning(index)] if index else []) +
                            ([cleanup_warning(rec, cleanup, "complete")] if cleanup else [])}
    _set(root, rec, state="rolling-back", action="rollback")
    try:
        if not rec.restores and registry_state(root, rec.registry_op) == "replacement":
            _write_registry(root, rec, rec.registry_op["after_sha"], "orig")
    except (OSError, DesignError):
        pass
    for i, op in reversed(list(enumerate(rec.renames))):
        if op["observed"]:
            continue
        try:
            _drive(root, rec, i, op, "old", "move-rollback")      # also an interrupted POSIX rename (one file, two paths)
        except (OSError, DesignError):
            pass
        _fault(root, f"move-rollback-after:{i + 1}")
    # Resolved when every source this move renamed is back at its old path and the registry holds
    # nothing this move wrote; a registry another program changed before this move wrote it is theirs.
    reg_now = ("original" if restore_registry_state(root, rec) == "unchanged" else "changed") if rec.restores else \
        registry_state(root, rec.registry_op)
    back = all(op["observed"] or rename_state(root, op) == "old" for op in rec.renames)
    if back and (reg_now == "original" or (reg_now == "changed" and not wrote_registry)):
        cleanup = _finish_safely(root, rec)
        raise DesignError(f"{failure}; every source this move renamed is back at its old path and this move did not "
                          "change the registry" + (" (another program changed it meanwhile; it was left as it is)"
                                                   if reg_now == "changed" else "") + ", so this move changed nothing"
                          + (f"; {cleanup_warning(rec, cleanup, 'undo')}" if cleanup else ""))
    _set(root, rec, state="needs-attention")
    raise DesignError(f"{failure}; PARTLY DONE: not everything could be put back. The record {rec.id} keeps the "
                      f"original registry: run `python -m tools.design transaction status` ({CODE})")


def _move_clean(root: Path, rec: Record, goal: str) -> bool:
    """Every rename this move carries out at `goal` (observed ones: at new for completion, any for
    undo) and the registry at the matching state (a Move back never writes it: any state)."""
    want_reg = "replacement" if goal == "new" else "original"
    if not rec.restores and registry_state(root, rec.registry_op) != want_reg:
        return False
    for op in rec.renames:
        st = rename_state(root, op)
        if op["observed"]:
            if goal == "new" and st != "new":
                return False
        elif st != goal:
            return False
    return True


def _resolve_move(root: Path, rec: Record, action: str, now: dict, note: str) -> dict:
    """Complete or Undo a version 2 record (inside the registry lock, on the state that was shown).
    Complete: the renames still at the old or intermediate path go to the new path, then the
    registry replacement, written only while the registry is still the original and every source
    is at its new path. Undo: the renames at the new or intermediate path go back, then the
    registry original, written only while the registry is exactly the replacement. Anything in
    another state is left alone. Both can be repeated."""
    failure = ""
    side = now["complete"] if action == "complete" else now["undo"]
    if not side["possible"]:                           # refused before anything is marked or changed
        raise DesignError(side["reason"])
    try:
        goal = _carry_out(root, rec, action, now)
    except OSError as exc:                             # QA m2: e.g. a file locked by another program
        goal, failure = ("new" if action == "complete" else "old"), f"{type(exc).__name__}: {exc}"
    except GitBusy as exc:                             # a Git operation started while recovering
        goal = "new" if action == "complete" else "old"
        failure = f"a Git operation started while this ran ({exc.marker} in the Git folder), so the remaining steps were not carried out"
    rows = describe(root, rec, live=False)["files"]
    clean = _move_clean(root, rec, goal)
    if not failure and clean:
        if goal == "new":
            _set(root, rec, state="committed")
        # verified from here on; the index and the record's removal are secondary (pre-PR review)
        index = _regenerate_index(root)
        cleanup = _finish_safely(root, rec)
        warnings = ([index_warning(index)] if index else []) + ([cleanup_warning(rec, cleanup, action)] if cleanup else [])
        if rec.restores:
            message = ("completed: every source is back at its registered path; the registry was not changed"
                       if goal == "new" else
                       "undone: every source is back where it was found; the registry was not changed and still "
                       "names the old paths, so `check` reports them as moved (E6)")
        else:
            message = ("completed: every source is at its new path and the registry names it" if goal == "new" else
                       ("undone: the registry is as it was before the move" +
                        ("; the sources stay where they were found (an observed rename): `check` reports them (E6)"
                         if rec.data["mode"] == "adopt" else "; every source is back at its old path")))
        return {"ok": True, "id": rec.id, "action": action, "note": note, "files": rows,
                "index": {"regenerated": not index, "problem": index}, "warnings": warnings,
                "message": message + "".join(f"; warning: {w}" for w in warnings)}
    try:
        _set(root, rec, state="needs-attention")
    except OSError:                                    # the journal itself cannot be written now (pre-PR review): the
        pass                                           # result below is still reported; the record keeps its last state
    if failure and clean:
        # QA S1 minor: the error came after the last step it could affect, so everything is already where
        # this action leads; the record is still kept, because the error is not explained by what is on disk.
        return {"ok": False, "id": rec.id, "action": action, "note": note, "files": rows, "effectively_done": True,
                "message": f"stopped by an error ({failure}), but every source and the registry are now exactly as "
                           f"{action.capitalize()} leaves them. The record is "
                           f"kept because the error was not explained: check that no other program is using these files, "
                           f"then repeat `python -m tools.design transaction {action} {rec.id}` (it changes nothing more "
                           "and removes the record)"}
    return {"ok": False, "id": rec.id, "action": action, "note": note, "files": rows,
            "message": (f"partly done ({failure}): " if failure else "partly done: ") +
                       "what could not be renamed or written was left alone; the record is kept. Repeat the action "
                       "once the cause is removed (`python -m tools.design transaction status`)"}


def _carry_out(root: Path, rec: Record, action: str, now: dict) -> str:
    if action == "complete":
        _set(root, rec, state="completing", action="complete")
        _fault(root, "move-complete-after-mark")
        for i, op in enumerate(rec.renames):
            if not op["observed"] and rename_state(root, op) in ("old", "temp", "both"):
                _drive(root, rec, i, op, "new", "move-complete")
            _fault(root, f"move-complete-after:{i + 1}")
        if not rec.restores and registry_state(root, rec.registry_op) == "original" and \
                all(rename_state(root, op) == "new" for op in rec.renames):
            _write_registry(root, rec, rec.registry_op["before_sha"], "new")
            _fault(root, "move-complete-after-registry")
        goal = "new"
    else:
        _set(root, rec, state="undoing", action="undo")
        _fault(root, "move-undo-after-mark")
        if not rec.restores and registry_state(root, rec.registry_op) == "replacement":
            _write_registry(root, rec, rec.registry_op["after_sha"], "orig")
            _fault(root, "move-undo-after-registry")
        for i, op in reversed(list(enumerate(rec.renames))):
            if not op["observed"] and rename_state(root, op) in ("new", "temp", "both"):
                _drive(root, rec, i, op, "old", "move-undo")
            _fault(root, f"move-undo-after:{i + 1}")
        goal = "old"
    return goal
