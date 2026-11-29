"""Install the pinned draw.io extension into Feature Designer's isolated profile (T-97 lane C2).

    .venv\\Scripts\\python tools\\feature-designer\\toolchain\\drawio.py [--vsix FILE] [--download]
                                         [--extensions-dir DIR --user-data-dir DIR]

(or `bootstrap.py --drawio`, which runs this with its defaults.)

- Installs `hediet.vscode-drawio` **1.19.261106065**, the version reviewed for the diagram library
  (docs/architecture/diagram-library.md section 10), into an isolated VS Code profile only. The default
  profile is the one `dev.py --isolated` uses (tools/feature-designer/.toolchain/profile); the GUI tests
  pass their own throw-away profile. Your normal VS Code (%USERPROFILE%\\.vscode, %APPDATA%\\Code) is
  refused as a target and never touched.
- The VSIX is verified against its pinned SHA-256 before anything is read from it. It comes from
  --vsix, the FD_DRAWIO_VSIX environment variable, the cached copy in .toolchain/downloads/, or, only
  with --download, the Visual Studio Marketplace (the file it serves is the pinned one). A file with
  another hash is refused and nothing is installed.
- Every archive entry is checked before extraction (no absolute paths, no "..", no drive letters, no
  links, a size cap), the manifest must name exactly the pinned publisher, name and version, and the
  files are extracted to a temporary folder and moved into place in one rename.
- In that profile's user settings it sets `"hediet.vscode-drawio.offline": true` (R1: the bundled
  editor, never diagrams.net) and turns extension auto-update and update checks off.
- Idempotent: a matching installation (same version, same VSIX hash recorded in
  .fd-drawio.json) and matching settings are left as they are. Another draw.io version in that
  profile is replaced only if this script installed it; otherwise the script refuses.

Feature Designer itself never installs or upgrades extensions; it only reads the version and the
offline setting (diagram library section 10).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parents[1]                 # tools/feature-designer
TOOLCHAIN = HERE / ".toolchain"
PUBLISHER, NAME, VERSION = "hediet", "vscode-drawio", "1.19.261106065"
EXTENSION_ID = f"{PUBLISHER}.{NAME}"
VSIX_SHA256 = "740eb40aa35478782154a8aac9c41f2f5872d9ef473f9c2749ae9b212556d397"
VSIX_FILE = f"drawio-{VERSION}.vsix"
VSIX_URL = (f"https://marketplace.visualstudio.com/_apis/public/gallery/publishers/{PUBLISHER}/vsextensions/"
            f"{NAME}/{VERSION}/vspackage")
FOLDER = f"{EXTENSION_ID}-{VERSION}"
MARKER = ".fd-drawio.json"                                 # what this script installed, and from which VSIX
MAX_VSIX = 200_000_000                                     # bytes, compressed or not
MAX_ENTRY = 100_000_000
MAX_TOTAL = 400_000_000
SETTINGS = {"hediet.vscode-drawio.offline": True, "extensions.autoUpdate": False, "extensions.autoCheckUpdates": False}


class InstallError(Exception):
    """Refused or failed; nothing was installed (or the previous state was kept)."""


def default_profile() -> tuple[Path, Path]:
    profile = TOOLCHAIN / "profile"                        # dev.py --isolated
    return profile / "extensions", profile / "user"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normal_profile_dirs() -> list[Path]:
    home = Path(os.path.expanduser("~"))
    out = [home / ".vscode", home / ".vscode-insiders"]
    for var in ("APPDATA", "LOCALAPPDATA"):
        if os.environ.get(var):
            out += [Path(os.environ[var]) / "Code", Path(os.environ[var]) / "Code - Insiders"]
    return [p.resolve() for p in out]


def check_target(path: Path) -> Path:
    """The resolved target folder; refuses a normal VS Code profile (or a folder inside one)."""
    p = Path(path).resolve()
    for normal in _normal_profile_dirs():
        if p == normal or normal in p.parents:
            raise InstallError(f"{p} belongs to a normal VS Code profile; draw.io is installed only in an isolated "
                               "Feature Designer profile (diagram library section 10)")
    return p


# --------------------------------------------------------------------------- the VSIX

def read_vsix(data: bytes) -> zipfile.ZipFile:
    """The VSIX archive from its verified bytes. The Marketplace serves it gzip-compressed (the pinned hash is of
    that file); a plain .vsix (zip) is accepted too."""
    if _sha256(data) != VSIX_SHA256:
        raise InstallError(f"the VSIX has SHA-256 {_sha256(data)}, expected {VSIX_SHA256}; nothing was installed")
    if data[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as g:
            data = g.read(MAX_VSIX + 1)
        if len(data) > MAX_VSIX:
            raise InstallError("the decompressed VSIX is larger than expected; nothing was installed")
    if data[:4] != b"PK\x03\x04":
        raise InstallError("the VSIX is not a VSIX archive; nothing was installed")
    return zipfile.ZipFile(io.BytesIO(data))


def safe_members(z: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    """The files under extension/ with their relative paths; refuses anything that could escape the target."""
    out, total = [], 0
    for info in z.infolist():
        name = info.filename
        if "\\" in name or "\0" in name or name.startswith("/") or ":" in name:
            raise InstallError(f"unsafe path in the VSIX: {name!r}")
        parts = PurePosixPath(name).parts
        if any(p in ("..", ".") for p in parts):
            raise InstallError(f"unsafe path in the VSIX: {name!r}")
        mode = (info.external_attr >> 16) & 0o170000
        if mode == stat.S_IFLNK:
            raise InstallError(f"a link in the VSIX: {name!r}")
        if info.file_size > MAX_ENTRY:
            raise InstallError(f"an entry larger than expected in the VSIX: {name!r}")
        total += info.file_size
        if total > MAX_TOTAL:
            raise InstallError("the VSIX expands to more than expected; nothing was installed")
        if parts and parts[0] == "extension" and len(parts) > 1 and not info.is_dir():
            out.append((info, PurePosixPath(*parts[1:])))
    return out


def check_manifest(z: zipfile.ZipFile) -> dict:
    try:
        pkg = json.loads(z.read("extension/package.json").decode("utf-8"))
    except (KeyError, ValueError, UnicodeDecodeError) as exc:
        raise InstallError(f"the VSIX has no readable extension/package.json ({exc})") from None
    got = (pkg.get("publisher"), pkg.get("name"), pkg.get("version"))
    if got != (PUBLISHER, NAME, VERSION):
        raise InstallError(f"the VSIX is {'.'.join(map(str, got[:2]))} {got[2]}, expected {EXTENSION_ID} {VERSION}")
    editors = [e.get("viewType") for e in (pkg.get("contributes") or {}).get("customEditors") or []]
    if "hediet.vscode-drawio-text" not in editors:
        raise InstallError("the VSIX does not contribute the hediet.vscode-drawio-text editor Feature Designer opens")
    return pkg


def find_vsix(explicit: str | None, download: bool, opener=urllib.request.urlopen) -> bytes:
    """The verified VSIX bytes. Sources, in order: --vsix, FD_DRAWIO_VSIX, the cached download, the Marketplace
    (only with --download; cached in .toolchain/downloads/ after verification)."""
    for given in (explicit, os.environ.get("FD_DRAWIO_VSIX")):
        if given:
            p = Path(given)
            if not p.is_file():
                raise InstallError(f"{p} does not exist")
            data = p.read_bytes()
            read_vsix(data)                                 # verified before anything else
            return data
    cached = TOOLCHAIN / "downloads" / VSIX_FILE
    if cached.is_file():
        data = cached.read_bytes()
        if _sha256(data) == VSIX_SHA256:
            return data
        raise InstallError(f"{cached} has an unexpected SHA-256; delete it and run again")
    if not download:
        raise InstallError(f"no VSIX: pass --vsix FILE (the pinned {VSIX_FILE}, SHA-256 {VSIX_SHA256[:16]}…), set "
                           "FD_DRAWIO_VSIX, or add --download to fetch it from the Visual Studio Marketplace")
    print(f"downloading {VSIX_URL}")
    with opener(VSIX_URL, timeout=300) as response:
        data = response.read(MAX_VSIX + 1)
    if len(data) > MAX_VSIX:
        raise InstallError("the download is larger than expected; nothing was installed")
    read_vsix(data)
    cached.parent.mkdir(parents=True, exist_ok=True)
    tmp = cached.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(cached)
    return data


# --------------------------------------------------------------------------- the profile

def _marker(folder: Path) -> dict | None:
    try:
        return json.loads((folder / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def install_extension(data: bytes, extensions_dir: Path) -> str:
    """Extract the verified VSIX into <extensions_dir>/hediet.vscode-drawio-<version>. 'installed' or 'unchanged'."""
    extensions_dir = check_target(extensions_dir)
    z = read_vsix(data)
    check_manifest(z)
    members = safe_members(z)
    extensions_dir.mkdir(parents=True, exist_ok=True)
    final = extensions_dir / FOLDER
    mine = _marker(final)
    if mine and mine.get("vsix_sha256") == VSIX_SHA256 and (final / "package.json").is_file():
        _register(extensions_dir, final)
        return "unchanged"
    for other in extensions_dir.glob(f"{EXTENSION_ID}-*"):         # another version (or a partial copy) there
        if other == final and not other.exists():
            continue
        if not _marker(other):
            raise InstallError(f"{other} was not installed by this script; remove it yourself first (nothing was changed)")
    stage = Path(tempfile.mkdtemp(prefix=".fd-drawio-", dir=extensions_dir))
    try:
        root = stage.resolve()
        for info, rel in members:
            target = (stage / Path(*rel.parts)).resolve()
            if root not in target.parents:
                raise InstallError(f"unsafe path in the VSIX: {info.filename!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
        (stage / MARKER).write_text(json.dumps({"extension": EXTENSION_ID, "version": VERSION, "vsix_sha256": VSIX_SHA256,
                                                "installed_by": "tools/feature-designer/toolchain/drawio.py"}, indent=2),
                                    encoding="utf-8")
        for other in extensions_dir.glob(f"{EXTENSION_ID}-*"):     # only folders this script made (checked above)
            shutil.rmtree(other)
        stage.replace(final)
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
    _register(extensions_dir, final)
    return "installed"


def _register(extensions_dir: Path, folder: Path) -> None:
    """If the profile lists its extensions (extensions.json), list this one, pinned (no auto-update). Without that
    file VS Code scans the folder and finds it."""
    listing = extensions_dir / "extensions.json"
    if not listing.is_file():
        return
    try:
        entries = json.loads(listing.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise InstallError(f"{listing} is not valid JSON ({exc}); nothing more was changed") from None
    if not isinstance(entries, list):
        raise InstallError(f"{listing} is not a list; nothing more was changed")
    keep = [e for e in entries if not (isinstance(e, dict) and str((e.get("identifier") or {}).get("id", "")).lower() == EXTENSION_ID)]
    posix = folder.resolve().as_posix()
    keep.append({"identifier": {"id": EXTENSION_ID}, "version": VERSION,
                 "location": {"$mid": 1, "path": ("/" + posix[0].lower() + posix[1:]) if posix[1:2] == ":" else posix, "scheme": "file"},
                 "relativeLocation": folder.name,
                 "metadata": {"installedTimestamp": int(time.time() * 1000), "source": "vsix", "pinned": True,
                              "isPreReleaseVersion": True, "targetPlatform": "undefined", "updated": False}})
    if keep != entries:
        _write_atomic(listing, json.dumps(keep, indent=1))


def configure(user_data_dir: Path) -> str:
    """Set the R1 offline setting and turn extension updates off in <user_data_dir>/User/settings.json.
    'configured' or 'unchanged'. A settings file that is not plain JSON (comments) is refused, never rewritten."""
    user_data_dir = check_target(user_data_dir)
    path = user_data_dir / "User" / "settings.json"
    current = {}
    if path.is_file():
        text = path.read_text(encoding="utf-8-sig")
        if text.strip():
            try:
                current = json.loads(text)
            except ValueError:
                raise InstallError(f"{path} is not plain JSON (it may have comments); set {json.dumps(SETTINGS)} "
                                   "there yourself") from None
        if not isinstance(current, dict):
            raise InstallError(f"{path} is not a JSON object")
    if all(current.get(k) == v for k, v in SETTINGS.items()):
        return "unchanged"
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(path, json.dumps({**current, **SETTINGS}, indent=2))
    return "configured"


def _write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def install(vsix: str | None = None, extensions_dir: Path | None = None, user_data_dir: Path | None = None,
            download: bool = False, out=print) -> dict:
    ext_default, user_default = default_profile()
    ext_dir = check_target(extensions_dir or ext_default)
    user_dir = check_target(user_data_dir or user_default)
    data = find_vsix(vsix, download)
    out(f"verified the draw.io VSIX {EXTENSION_ID} {VERSION} (SHA-256 {VSIX_SHA256[:16]}…)")
    ext_state = install_extension(data, ext_dir)
    out(f"{EXTENSION_ID} {VERSION}: {ext_state} in {ext_dir}")
    settings_state = configure(user_dir)
    out(f"settings ({', '.join(f'{k}: {json.dumps(v)}' for k, v in SETTINGS.items())}): {settings_state} in "
        f"{user_dir / 'User' / 'settings.json'}")
    return {"extension": ext_state, "settings": settings_state, "extensions_dir": str(ext_dir), "user_data_dir": str(user_dir)}


def export(vsix: str | None, out_dir: Path, download: bool = False, out=print) -> dict:
    """--export DIR (T-97 release, for `code --install-extension` in a normal profile): the verified VSIX, unwrapped from
    the Marketplace's gzip transfer encoding, written to DIR/hediet.vscode-drawio-<version>.vsix with its SHA-256. The
    pinned hash is checked on the original bytes first; the written file is a plain VSIX (zip) that VS Code installs."""
    data = find_vsix(vsix, download)
    z = read_vsix(data)                                     # verifies the pinned SHA-256, unwraps with a size cap
    check_manifest(z)
    safe_members(z)
    plain = data
    if data[:2] == bytes([0x1F, 0x8B]):                    # gzip-wrapped (the Marketplace transfer encoding)
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as g:
            plain = g.read(MAX_VSIX + 1)
    out_dir = Path(out_dir).resolve()
    repo = HERE.parents[1].resolve()
    if out_dir == repo or repo in out_dir.parents:
        raise InstallError(f"{out_dir} is inside the repository; export the VSIX elsewhere")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{EXTENSION_ID}-{VERSION}.vsix"
    tmp = target.with_suffix(".vsix.part")
    tmp.write_bytes(plain)
    os.replace(tmp, target)
    digest = _sha256(plain)
    (out_dir / f"{target.name}.sha256").write_text(f"{digest}  {target.name}\n", encoding="utf-8", newline="\n")
    out(f"verified {EXTENSION_ID} {VERSION} (pinned SHA-256 {VSIX_SHA256[:16]}… of the downloaded file) and wrote "
        f"{target} (SHA-256 {digest}); install it with: code --install-extension \"{target}\"")
    return {"path": str(target), "sha256": digest, "pinned_sha256": VSIX_SHA256}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--vsix", help=f"the pinned {VSIX_FILE} (default: FD_DRAWIO_VSIX, then the cached download)")
    parser.add_argument("--download", action="store_true", help="fetch the VSIX from the Visual Studio Marketplace if no "
                                                                "copy is given or cached (hash-verified)")
    parser.add_argument("--extensions-dir", type=Path, help="the isolated profile's extensions folder "
                                                            "(default: the dev.py --isolated profile)")
    parser.add_argument("--user-data-dir", type=Path, help="the isolated profile's user data folder (default: the "
                                                           "dev.py --isolated profile)")
    parser.add_argument("--export", type=Path, metavar="DIR", help="instead of installing: write the verified, unwrapped "
                                                                    "VSIX to DIR (outside the repository) for `code --install-extension`")
    args = parser.parse_args(argv)
    try:
        if args.export:
            export(args.vsix, args.export, args.download)
            return 0
        install(args.vsix, args.extensions_dir, args.user_data_dir, args.download)
    except InstallError as exc:
        print(f"drawio: {exc}", file=sys.stderr)
        return 2
    print("done: draw.io is installed in that isolated profile only; Feature Designer never installs extensions itself.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
