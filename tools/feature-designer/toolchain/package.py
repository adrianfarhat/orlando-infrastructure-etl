"""Build Feature Designer's installable VSIX (T-97 release), with the Python standard library only (no vsce).

    .venv\\Scripts\\python tools\\feature-designer\\toolchain\\package.py --out DIR

Writes DIR/feature-designer-<version>.vsix and DIR/feature-designer-<version>.vsix.sha256. DIR must be outside the
repository (a built package is never written into the working tree).

- `extension/` holds exactly the runtime files: package.json, README.md, src/**, media/**, and from node_modules only
  the three browser bundles the webview loads (markdown-it, DOMPurify, Mermaid `dist/*.min.js`), with their licence
  files when the installed packages have them, and THIRD-PARTY-NOTICES.md (name, version, licence, source and
  integrity of each, from package-lock.json; the bundles also carry their licence banners).
- Never included: test/, toolchain/, .toolchain/, .vscode-test/, devDependencies, any other node_modules file, or
  anything outside tools/feature-designer/. Symbolic links and junctions inside src/ or media/ are refused.
- Deterministic: entries sorted, fixed timestamps (1980-01-01), fixed permissions, fixed compression; repository text
  files are packaged with LF line endings (as Git stores them), so a checkout's CRLF conversion does not change the
  package. The same sources always give the same bytes.

`--extension-dir DIR` packages another extension folder (every file under it, package.json required); the packaged
GUI smoke test uses it for its test-only helper. It is never used for Feature Designer itself.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parents[1]                 # tools/feature-designer
REPO = HERE.parents[1]
FIXED_TIME = (1980, 1, 1, 0, 0, 0)
# The node_modules files the extension loads at run time (src/extension.js html(): uri("node_modules", ...)); nothing else
RUNTIME_MODULES = {"markdown-it": ["dist/markdown-it.min.js"], "dompurify": ["dist/purify.min.js"], "mermaid": ["dist/mermaid.min.js"]}
LICENSE_FILE = re.compile(r"^(licen[cs]e|copying|notice)(\.(md|txt))?$", re.I)
TEXT_SUFFIXES = {".js", ".css", ".md", ".json", ".txt", ".html"}
CONTENT_TYPES = {".json": "application/json", ".js": "application/javascript", ".css": "text/css", ".md": "text/markdown",
                 ".txt": "text/plain", ".html": "text/html", ".vsixmanifest": "text/xml", ".svg": "image/svg+xml",
                 ".png": "image/png", ".xml": "text/xml"}
NOTICES = "THIRD-PARTY-NOTICES.md"


class PackageError(Exception):
    """Refused; nothing was written."""


def _read_repo_file(path: Path) -> bytes:
    data = path.read_bytes()
    return data.replace(b"\r\n", b"\n") if path.suffix.lower() in TEXT_SUFFIXES else data


def _walk(top: Path, base: Path) -> list[tuple[str, Path]]:
    out = []
    for dirpath, dirnames, filenames in os.walk(top):
        d = Path(dirpath)
        for name in list(dirnames):
            if (d / name).is_symlink() or _is_junction(d / name):
                raise PackageError(f"{(d / name).relative_to(base).as_posix()} is a link or junction; refusing to package it")
        dirnames[:] = sorted(n for n in dirnames if n != "__pycache__")
        for name in sorted(filenames):
            p = d / name
            if p.is_symlink():
                raise PackageError(f"{p.relative_to(base).as_posix()} is a link; refusing to package it")
            out.append((p.relative_to(base).as_posix(), p))
    return out


def _is_junction(p: Path) -> bool:
    try:
        return bool(getattr(os.path, "isjunction", lambda _: False)(p))
    except OSError:
        return False


def runtime_files(root: Path = HERE) -> dict[str, bytes]:
    """{path inside extension/: bytes} of Feature Designer's runtime files."""
    root = Path(root)
    files: dict[str, bytes] = {}
    for name in ("package.json", "README.md"):
        files[name] = _read_repo_file(root / name)
    for folder in ("src", "media"):
        for rel, p in _walk(root / folder, root):
            files[rel] = _read_repo_file(p)
    lock = json.loads((root / "package-lock.json").read_text(encoding="utf-8")).get("packages", {})
    notes = ["# Third-party notices", "",
             "Feature Designer's webview loads these bundled files (their licence banners are at the top of each file).", ""]
    for module, wanted in sorted(RUNTIME_MODULES.items()):
        mdir = root / "node_modules" / module
        for rel in wanted:
            p = mdir / rel
            if not p.is_file():
                raise PackageError(f"node_modules/{module}/{rel} is missing: run toolchain/bootstrap.py first")
            files[f"node_modules/{module}/{rel}"] = p.read_bytes()
        licences = sorted(n for n in os.listdir(mdir) if LICENSE_FILE.match(n) and (mdir / n).is_file())
        for n in licences:
            files[f"node_modules/{module}/{n}"] = (mdir / n).read_bytes()
        info = lock.get(f"node_modules/{module}", {})
        notes += [f"## {module} {info.get('version', '?')}", "",
                  f"- Licence: {info.get('license', 'see the file banner')}",
                  f"- Source: {info.get('resolved', '?')}",
                  f"- Integrity: {info.get('integrity', '?')}",
                  f"- Files: {', '.join(wanted)}" + (f"; licence text: {', '.join(licences)}" if licences else
                                                     "; licence text: not in the installed package (see the source above)"), ""]
    files[NOTICES] = ("\n".join(notes)).encode("utf-8")
    return files


def folder_files(folder: Path) -> dict[str, bytes]:
    """Every file of another extension folder (--extension-dir; test helpers only)."""
    folder = Path(folder)
    if not (folder / "package.json").is_file():
        raise PackageError(f"{folder} has no package.json")
    return {rel: _read_repo_file(p) for rel, p in _walk(folder, folder)}


def manifest(pkg: dict) -> str:
    """extension.vsixmanifest for package.json `pkg`."""
    for key in ("publisher", "name", "version"):
        if not isinstance(pkg.get(key), str) or not pkg[key]:
            raise PackageError(f"package.json has no {key}")
    engine = (pkg.get("engines") or {}).get("vscode")
    if not engine:
        raise PackageError("package.json has no engines.vscode")
    a = quoteattr
    props = [("Microsoft.VisualStudio.Code.Engine", engine),
             ("Microsoft.VisualStudio.Code.ExtensionDependencies", ",".join(pkg.get("extensionDependencies") or [])),
             ("Microsoft.VisualStudio.Code.ExtensionPack", ",".join(pkg.get("extensionPack") or [])),
             ("Microsoft.VisualStudio.Code.ExtensionKind", "workspace"),
             ("Microsoft.VisualStudio.Code.LocalizedLanguages", ""),
             ("Microsoft.VisualStudio.Services.Content.Pricing", "Free")]
    return "\n".join([
        '<?xml version="1.0" encoding="utf-8"?>',
        '<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" '
        'xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">',
        "  <Metadata>",
        f'    <Identity Language="en-US" Id={a(pkg["name"])} Version={a(pkg["version"])} Publisher={a(pkg["publisher"])} />',
        f"    <DisplayName>{escape(pkg.get('displayName') or pkg['name'])}</DisplayName>",
        f'    <Description xml:space="preserve">{escape(pkg.get("description") or "")}</Description>',
        "    <Tags></Tags>",
        "    <Categories>Other</Categories>",
        "    <Properties>",
        *[f"      <Property Id={a(k)} Value={a(v)} />" for k, v in props],
        "    </Properties>",
        "  </Metadata>",
        "  <Installation>",
        '    <InstallationTarget Id="Microsoft.VisualStudio.Code" />',
        "  </Installation>",
        "  <Dependencies />",
        "  <Assets>",
        '    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true" />',
        '    <Asset Type="Microsoft.VisualStudio.Services.Content.Details" Path="extension/README.md" Addressable="true" />'
        if pkg.get("_has_readme", True) else "",
        "  </Assets>",
        "</PackageManifest>", ""]).replace("\n\n", "\n")


def content_types(names: list[str]) -> str:
    """[Content_Types].xml: a Default per file extension, an Override for a file without one."""
    defaults, overrides = {}, []
    for n in names:
        base = n.rsplit("/", 1)[-1]
        ext = os.path.splitext(base)[1].lower()
        if ext:
            defaults[ext] = CONTENT_TYPES.get(ext, "application/octet-stream")
        else:
            overrides.append(f'  <Override PartName={quoteattr("/" + n)} ContentType="text/plain" />')
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
             *[f"  <Default Extension={quoteattr(e)} ContentType={quoteattr(t)} />" for e, t in sorted(defaults.items())],
             *sorted(overrides), "</Types>", ""]
    return "\n".join(lines)


def build_bytes(files: dict[str, bytes]) -> tuple[bytes, dict]:
    """The VSIX bytes for {path inside extension/: bytes}, and its package.json."""
    pkg = json.loads(files["package.json"].decode("utf-8"))
    pkg["_has_readme"] = "README.md" in files
    names = sorted(f"extension/{n}" for n in files)
    entries = [("extension.vsixmanifest", manifest(pkg).encode("utf-8")),
               ("[Content_Types].xml", content_types(["extension.vsixmanifest", *names]).encode("utf-8"))]
    entries += [(n, files[n[len("extension/"):]]) for n in names]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3                          # fixed, whatever the platform building it
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    pkg.pop("_has_readme", None)
    return buf.getvalue(), pkg


def check_out(out: Path) -> Path:
    out = Path(out).resolve()
    repo = REPO.resolve()
    if out == repo or repo in out.parents:
        raise PackageError(f"{out} is inside the repository; write the package elsewhere (--out)")
    return out


def build(out: Path, extension_dir: Path | None = None) -> dict:
    out = check_out(out)
    files = folder_files(extension_dir) if extension_dir else runtime_files()
    data, pkg = build_bytes(files)
    out.mkdir(parents=True, exist_ok=True)
    name = f"{pkg['name']}-{pkg['version']}.vsix"
    target = out / name
    tmp = target.with_suffix(".vsix.part")
    tmp.write_bytes(data)
    os.replace(tmp, target)
    digest = hashlib.sha256(data).hexdigest()
    (out / f"{name}.sha256").write_text(f"{digest}  {name}\n", encoding="utf-8", newline="\n")
    return {"path": str(target), "bytes": len(data), "sha256": digest, "files": sorted(files),
            "id": f"{pkg['publisher']}.{pkg['name']}", "version": pkg["version"]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, type=Path, help="the folder to write the .vsix and its .sha256 into "
                                                                "(outside the repository)")
    parser.add_argument("--extension-dir", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)
    try:
        r = build(args.out, args.extension_dir)
    except (PackageError, OSError) as exc:
        print(f"package: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(r, sort_keys=True))
    else:
        print(f"wrote {r['path']} ({r['bytes']} bytes, {len(r['files'])} files), SHA-256 {r['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
