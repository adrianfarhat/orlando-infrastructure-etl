"""Tests of toolchain/drawio.py (T-97 lane C2): the pinned draw.io VSIX is installed only into an isolated
profile, only after its SHA-256 is verified, safely extracted, idempotently, with the offline setting.

    .venv\\Scripts\\python -m unittest discover -s tools\\feature-designer\\test\\toolchain

With FD_DRAWIO_VSIX set to the real pinned VSIX, the last test also installs it into a temporary profile.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "toolchain"))
import drawio  # noqa: E402


def fake_vsix(version=drawio.VERSION, extra=(), editors=("hediet.vscode-drawio-text",), link=None, gz=True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("extension.vsixmanifest", "<PackageManifest/>")
        z.writestr("extension/package.json", json.dumps({
            "publisher": drawio.PUBLISHER, "name": drawio.NAME, "version": version,
            "contributes": {"customEditors": [{"viewType": v} for v in editors]}}))
        z.writestr("extension/dist/extension/index.js", "module.exports = {};")
        for name, data in extra:
            z.writestr(name, data)
        if link:
            info = zipfile.ZipInfo(link)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, "/etc/passwd")
    data = buf.getvalue()
    return gzip.compress(data) if gz else data


class Pinned:
    """Treat `data` as the pinned VSIX (its hash replaces the real one for the test)."""
    def __init__(self, data): self.p = mock.patch.object(drawio, "VSIX_SHA256", hashlib.sha256(data).hexdigest())
    def __enter__(self): self.p.start()
    def __exit__(self, *a): self.p.stop()


class DrawioToolchainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fd-drawio-test-"))
        self.exts, self.user = self.tmp / "exts", self.tmp / "user"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_hash_is_verified_before_anything_is_read(self):
        data = fake_vsix()
        with self.assertRaisesRegex(drawio.InstallError, "expected 740eb40a"):
            drawio.install_extension(data, self.exts)
        self.assertFalse(self.exts.exists())

    def test_installs_gzip_or_plain_vsix_idempotently(self):
        for gz in (True, False):
            data = fake_vsix(gz=gz)
            with Pinned(data):
                self.assertEqual(drawio.install_extension(data, self.exts), "installed")
                self.assertEqual(drawio.install_extension(data, self.exts), "unchanged")
            folder = self.exts / drawio.FOLDER
            self.assertTrue((folder / "package.json").is_file())
            self.assertTrue((folder / "dist" / "extension" / "index.js").is_file())
            self.assertFalse((folder / "extension.vsixmanifest").exists())          # only extension/ is extracted
            self.assertEqual(json.loads((folder / drawio.MARKER).read_text())["version"], drawio.VERSION)
            self.assertEqual(sorted(p.name for p in self.exts.iterdir()), [drawio.FOLDER])   # no leftover staging folder
            import shutil
            shutil.rmtree(self.exts)

    def test_unsafe_archives_are_refused(self):
        for extra, link, why in [((("extension/../../evil.js", "x"),), None, "unsafe path"),
                                 ((("/abs.js", "x"),), None, "unsafe path"),
                                 ((("extension/C:/x.js", "x"),), None, "unsafe path"),
                                 ((("extension/dist/../../../up.js", "x"),), None, "unsafe path"),   # zipfile turns "\" into "/" on Windows
                                 ((), "extension/link", "a link")]:
            data = fake_vsix(extra=extra, link=link)
            with Pinned(data), self.assertRaisesRegex(drawio.InstallError, why):
                drawio.install_extension(data, self.exts)
            self.assertFalse((self.exts / drawio.FOLDER).exists())
            self.assertFalse((self.tmp / "evil.js").exists())

    def test_manifest_must_be_exactly_the_pinned_extension(self):
        for data, why in [(fake_vsix(version="1.20.0"), "expected hediet.vscode-drawio 1.19.261106065"),
                          (fake_vsix(editors=("other",)), "does not contribute the hediet.vscode-drawio-text editor")]:
            with Pinned(data), self.assertRaisesRegex(drawio.InstallError, why):
                drawio.install_extension(data, self.exts)
        bad = gzip.compress(b"not a zip")
        with Pinned(bad), self.assertRaisesRegex(drawio.InstallError, "not a VSIX"):
            drawio.install_extension(bad, self.exts)

    def test_another_version_is_replaced_only_if_this_script_installed_it(self):
        foreign = self.exts / "hediet.vscode-drawio-1.20.0"
        foreign.mkdir(parents=True)
        (foreign / "package.json").write_text("{}")
        data = fake_vsix()
        with Pinned(data), self.assertRaisesRegex(drawio.InstallError, "was not installed by this script"):
            drawio.install_extension(data, self.exts)
        self.assertTrue(foreign.is_dir())                                       # left exactly as it was
        (foreign / drawio.MARKER).write_text(json.dumps({"version": "1.20.0"}))
        with Pinned(data):
            self.assertEqual(drawio.install_extension(data, self.exts), "installed")
        self.assertEqual(sorted(p.name for p in self.exts.iterdir()), [drawio.FOLDER])

    def test_extensions_json_is_updated_only_when_the_profile_has_one(self):
        data = fake_vsix()
        self.exts.mkdir(parents=True)
        listing = self.exts / "extensions.json"
        listing.write_text(json.dumps([{"identifier": {"id": "jonathan-yeung.mark-sharp"}, "version": "1.13.0"},
                                       {"identifier": {"id": "Hediet.vscode-drawio"}, "version": "1.18.0"}]))
        with Pinned(data):
            drawio.install_extension(data, self.exts)
        entries = json.loads(listing.read_text())
        self.assertEqual([e["identifier"]["id"] for e in entries], ["jonathan-yeung.mark-sharp", "hediet.vscode-drawio"])
        ours = entries[1]
        self.assertEqual((ours["version"], ours["relativeLocation"], ours["metadata"]["pinned"]), (drawio.VERSION, drawio.FOLDER, True))
        other = self.tmp / "exts2"
        with Pinned(data):
            drawio.install_extension(data, other)
        self.assertFalse((other / "extensions.json").exists())                 # VS Code scans the folder

    def test_settings_offline_true_and_no_auto_update(self):
        (self.user / "User").mkdir(parents=True)
        path = self.user / "User" / "settings.json"
        path.write_text(json.dumps({"workbench.startupEditor": "none", "hediet.vscode-drawio.offline": False}))
        self.assertEqual(drawio.configure(self.user), "configured")
        s = json.loads(path.read_text())
        self.assertEqual(s, {"workbench.startupEditor": "none", "hediet.vscode-drawio.offline": True,
                             "extensions.autoUpdate": False, "extensions.autoCheckUpdates": False})
        self.assertEqual(drawio.configure(self.user), "unchanged")
        path.write_text('{\n  // a comment\n  "a": 1\n}')
        with self.assertRaisesRegex(drawio.InstallError, "not plain JSON"):
            drawio.configure(self.user)
        self.assertIn("// a comment", path.read_text())                          # never rewritten
        fresh = self.tmp / "fresh"
        self.assertEqual(drawio.configure(fresh), "configured")
        self.assertTrue(json.loads((fresh / "User" / "settings.json").read_text())["hediet.vscode-drawio.offline"])

    def test_normal_profiles_are_refused(self):
        home = Path(os.path.expanduser("~"))
        for target in (home / ".vscode" / "extensions", home / ".vscode"):
            with self.assertRaisesRegex(drawio.InstallError, "normal VS Code profile"):
                drawio.check_target(target)
        if os.environ.get("APPDATA"):
            with self.assertRaisesRegex(drawio.InstallError, "normal VS Code profile"):
                drawio.configure(Path(os.environ["APPDATA"]) / "Code")
        self.assertEqual(drawio.check_target(self.exts), self.exts.resolve())

    def test_sources_explicit_env_cache_download(self):
        data = fake_vsix()
        f = self.tmp / "x.vsix"
        f.write_bytes(data)
        with Pinned(data):
            self.assertEqual(drawio.find_vsix(str(f), False), data)
            with mock.patch.dict(os.environ, {"FD_DRAWIO_VSIX": str(f)}):
                self.assertEqual(drawio.find_vsix(None, False), data)
        with mock.patch.dict(os.environ, {"FD_DRAWIO_VSIX": ""}), mock.patch.object(drawio, "TOOLCHAIN", self.tmp / "tc"):
            with self.assertRaisesRegex(drawio.InstallError, "add --download"):
                drawio.find_vsix(None, False)

            class Resp(io.BytesIO):
                def __enter__(self): return self
                def __exit__(self, *a): pass
            urls = []
            opener = lambda url, timeout: urls.append(url) or Resp(data)          # noqa: E731
            with Pinned(data):
                self.assertEqual(drawio.find_vsix(None, True, opener), data)
                self.assertEqual(urls, [drawio.VSIX_URL])
                self.assertEqual(drawio.find_vsix(None, False), data)            # cached now
            bad = lambda url, timeout: Resp(b"tampered")                          # noqa: E731
            (self.tmp / "tc" / "downloads" / drawio.VSIX_FILE).unlink()
            with self.assertRaisesRegex(drawio.InstallError, "expected"):
                drawio.find_vsix(None, True, bad)
            self.assertFalse((self.tmp / "tc" / "downloads" / drawio.VSIX_FILE).exists())   # never cached

    def test_export_writes_the_verified_unwrapped_vsix_outside_the_repository(self):
        data = fake_vsix(gz=True)
        f = self.tmp / "x.vsix"
        f.write_bytes(data)
        with Pinned(data):
            r = drawio.export(str(f), self.tmp / "out", out=lambda *_: None)
            plain = Path(r["path"]).read_bytes()
            self.assertEqual(plain[:4], b"PK\x03\x04")                          # a plain VSIX that `code --install-extension` takes
            self.assertEqual(plain, gzip.decompress(data))
            self.assertEqual(Path(r["path"]).name, f"{drawio.EXTENSION_ID}-{drawio.VERSION}.vsix")
            self.assertEqual((self.tmp / "out" / f"{Path(r['path']).name}.sha256").read_text(),
                             f"{hashlib.sha256(plain).hexdigest()}  {Path(r['path']).name}\n")
            with self.assertRaisesRegex(drawio.InstallError, "inside the repository"):
                drawio.export(str(f), drawio.HERE / "out", out=lambda *_: None)
        with self.assertRaisesRegex(drawio.InstallError, "expected 740eb40a"):  # the real pin: a tampered file is refused
            drawio.export(str(f), self.tmp / "out2", out=lambda *_: None)
        self.assertFalse((self.tmp / "out2").exists())

    @unittest.skipUnless(os.environ.get("FD_DRAWIO_VSIX"), "FD_DRAWIO_VSIX not set (the real pinned VSIX)")
    def test_real_pinned_vsix(self):
        result = drawio.install(None, self.exts, self.user, out=lambda *_: None)
        self.assertEqual((result["extension"], result["settings"]), ("installed", "configured"))
        pkg = json.loads((self.exts / drawio.FOLDER / "package.json").read_text(encoding="utf-8"))
        self.assertEqual((pkg["publisher"], pkg["name"], pkg["version"]), (drawio.PUBLISHER, drawio.NAME, drawio.VERSION))
        self.assertIn("hediet.vscode-drawio-text", [e["viewType"] for e in pkg["contributes"]["customEditors"]])
        again = drawio.install(None, self.exts, self.user, out=lambda *_: None)
        self.assertEqual((again["extension"], again["settings"]), ("unchanged", "unchanged"))


if __name__ == "__main__":
    unittest.main()
