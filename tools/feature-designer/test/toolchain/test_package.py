"""Tests of toolchain/package.py (T-97 release): the VSIX holds exactly Feature Designer's runtime files, a correct
manifest and content types, nothing excluded, every file the code loads at run time, and is byte-for-byte deterministic.

    .venv\\Scripts\\python -m unittest discover -s tools\\feature-designer\\test\\toolchain
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]                   # tools/feature-designer
sys.path.insert(0, str(HERE / "toolchain"))
import package  # noqa: E402

NS = {"m": "http://schemas.microsoft.com/developer/vsx-schema/2011"}


class PackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="fd-package-test-"))
        cls.result = package.build(cls.tmp / "a")
        cls.zip = zipfile.ZipFile(cls.result["path"])
        cls.names = cls.zip.namelist()

    @classmethod
    def tearDownClass(cls):
        cls.zip.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_file_list_is_exactly_the_runtime_files(self):
        src = sorted(f"extension/src/{p.name}" for p in (HERE / "src").iterdir() if p.is_file())
        media = sorted(f"extension/media/{p.name}" for p in (HERE / "media").iterdir() if p.is_file())
        mods = sorted(f"extension/node_modules/{m}/{f}" for m, fs in package.RUNTIME_MODULES.items() for f in fs)
        licences = sorted(f"extension/node_modules/{m}/{n}" for m in package.RUNTIME_MODULES
                          for n in (p.name for p in (HERE / "node_modules" / m).iterdir()) if package.LICENSE_FILE.match(n))
        expected = ["extension.vsixmanifest", "[Content_Types].xml"] + sorted(
            ["extension/package.json", "extension/README.md", f"extension/{package.NOTICES}", *src, *media, *mods, *licences])
        self.assertEqual(self.names, expected)
        self.assertEqual(self.names[:2], ["extension.vsixmanifest", "[Content_Types].xml"])   # then sorted
        self.assertEqual(self.names[2:], sorted(self.names[2:]))

    def test_exclusions(self):
        for n in self.names:
            self.assertFalse(re.match(r"extension/(test|toolchain|\.toolchain|\.vscode-test)(/|$)", n), n)
            self.assertNotIn("..", n.split("/"))
            self.assertFalse(n.startswith("/") or "\\" in n, n)
            if n.startswith("extension/node_modules/"):
                module = n.split("/")[2]
                self.assertIn(module, package.RUNTIME_MODULES, n)      # no devDependency (playwright, @vscode/test-electron)
        pkg = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
        for dev in pkg.get("devDependencies", {}):
            self.assertFalse(any(n.startswith(f"extension/node_modules/{dev}/") for n in self.names), dev)
        self.assertFalse(any("__pycache__" in n or n.endswith(".pyc") for n in self.names))
        self.assertNotIn("extension/package-lock.json", self.names)

    def test_manifest(self):
        root = ET.fromstring(self.zip.read("extension.vsixmanifest"))
        ident = root.find("m:Metadata/m:Identity", NS)
        pkg = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
        self.assertEqual((ident.get("Publisher"), ident.get("Id"), ident.get("Version")), ("orlando-infrastructure", "feature-designer", pkg["version"]))
        self.assertEqual(pkg["version"], "1.0.0")
        props = {p.get("Id"): p.get("Value") for p in root.findall("m:Metadata/m:Properties/m:Property", NS)}
        self.assertEqual(props["Microsoft.VisualStudio.Code.Engine"], pkg["engines"]["vscode"])
        self.assertEqual(root.find("m:Installation/m:InstallationTarget", NS).get("Id"), "Microsoft.VisualStudio.Code")
        assets = {a.get("Type"): a.get("Path") for a in root.findall("m:Assets/m:Asset", NS)}
        self.assertEqual(assets["Microsoft.VisualStudio.Code.Manifest"], "extension/package.json")
        self.assertEqual(root.find("m:Metadata/m:DisplayName", NS).text, pkg["displayName"])
        self.assertEqual(json.loads(self.zip.read("extension/package.json")), pkg)      # the manifest is package.json itself

    def test_content_types_cover_every_file(self):
        root = ET.fromstring(self.zip.read("[Content_Types].xml"))
        ns = {"t": "http://schemas.openxmlformats.org/package/2006/content-types"}
        defaults = {d.get("Extension") for d in root.findall("t:Default", ns)}
        overrides = {o.get("PartName") for o in root.findall("t:Override", ns)}
        for n in self.names:
            if n == "[Content_Types].xml":
                continue
            ext = Path(n).suffix.lower()
            self.assertTrue(ext in defaults or f"/{n}" in overrides, n)
        self.assertIn('<Override PartName="/extension/x/LICENSE" ContentType="text/plain" />', package.content_types(["extension/x/LICENSE"]))

    def test_every_runtime_reference_is_packaged(self):
        src = "\n".join((HERE / "src" / n).read_text(encoding="utf-8") for n in ("extension.js", "updates.js", "webview.js"))
        refs = set()
        for m in re.finditer(r'uri\(((?:"[^"]+",\s*)*"[^"]+")\)', src):            # html(): uri("node_modules", ...), uri("media", ...)
            parts = re.findall(r'"([^"]+)"', m.group(1))
            if parts[0] in ("node_modules", "media"):
                refs.add("/".join(parts))
            else:                                                               # updates.js: uri("x.js") is under media/
                refs.add("media/" + "/".join(parts))
        for m in re.finditer(r'require\("\./([^"]+)"\)', src + (HERE / "src" / "renames.js").read_text(encoding="utf-8")):
            refs.add(f"src/{m.group(1)}.js")
        self.assertTrue({"node_modules/markdown-it/dist/markdown-it.min.js", "node_modules/dompurify/dist/purify.min.js",
                         "node_modules/mermaid/dist/mermaid.min.js", "media/core.js", "media/designer.js", "media/designer.css",
                         "media/updates.js", "media/updates.css", "media/movestates.js"} <= refs, refs)
        for r in refs:
            self.assertIn(f"extension/{r}", self.names, r)
        pkg = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
        self.assertIn("extension/" + pkg["main"].lstrip("./"), self.names)
        for dep in pkg["dependencies"]:                                         # every runtime dependency is shipped
            self.assertIn(dep, package.RUNTIME_MODULES)
        external = set()
        for n in self.names:
            if n.startswith("extension/src/"):
                for m in re.finditer(r'require\("([^".][^"]*)"\)', self.zip.read(n).decode("utf-8")):
                    external.add(m.group(1))
        self.assertLessEqual(external, {"vscode", "fs", "path", "crypto", "child_process", "os", "readline"}, external)  # no node_modules needed by the host

    def test_deterministic(self):
        again = package.build(self.tmp / "b")
        self.assertEqual(Path(again["path"]).read_bytes(), Path(self.result["path"]).read_bytes())
        self.assertEqual(again["sha256"], self.result["sha256"])
        self.assertEqual((self.tmp / "a" / "feature-designer-1.0.0.vsix.sha256").read_text(),
                         f"{self.result['sha256']}  feature-designer-1.0.0.vsix\n")
        for info in self.zip.infolist():
            self.assertEqual(info.date_time, package.FIXED_TIME, info.filename)
            self.assertEqual(info.external_attr >> 16, 0o100644, info.filename)
        self.assertEqual(hashlib.sha256(Path(self.result["path"]).read_bytes()).hexdigest(), self.result["sha256"])

    def test_text_files_are_packaged_with_lf(self):
        for n in self.names:
            if n.startswith(("extension/src/", "extension/media/")) or n in ("extension/package.json", "extension/README.md"):
                self.assertNotIn(b"\r\n", self.zip.read(n), n)
        crlf = {"package.json": b'{\r\n  "name": "x", "publisher": "p", "version": "1.0.0", "engines": {"vscode": "^1.90.0"}\r\n}\r\n'}
        d = self.tmp / "crlf"
        d.mkdir()
        (d / "package.json").write_bytes(crlf["package.json"])
        (d / "package2.json").write_bytes(crlf["package.json"].replace(b"\r\n", b"\n"))
        files = package.folder_files(d)
        self.assertEqual(files["package.json"], files["package2.json"])

    def test_refusals(self):
        with self.assertRaisesRegex(package.PackageError, "inside the repository"):
            package.check_out(package.REPO / "out")
        with self.assertRaisesRegex(package.PackageError, "no engines.vscode"):
            package.manifest({"publisher": "p", "name": "n", "version": "1"})
        notices = self.zip.read(f"extension/{package.NOTICES}").decode("utf-8")
        for m in package.RUNTIME_MODULES:
            self.assertIn(f"## {m} ", notices)
        self.assertIn("MIT", notices)
        self.assertIn("MPL-2.0 OR Apache-2.0", notices)

    def test_other_extension_folder_is_packaged_whole(self):
        r = package.build(self.tmp / "helper", HERE / "test" / "gui" / "helper")
        with zipfile.ZipFile(r["path"]) as z:
            self.assertEqual(z.namelist(), ["extension.vsixmanifest", "[Content_Types].xml", "extension/extension.js", "extension/package.json"])
        self.assertEqual(r["id"], "orlando-infrastructure-tests.feature-designer-test-helper")


if __name__ == "__main__":
    unittest.main()
