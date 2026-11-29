"""T-97 lane C1: visual diagrams (drawio-svg) in the design tooling.

Parsing and safety (hardened XML, compressed and uncompressed pages, unsafe SVG content), the
identity on the root cell, `new diagram --format drawio-svg`, registry checks (E3, E4, E5, E10,
E13, E14), diagram blocks (caption plus image link), format-neutral operations (move, adopt-moves,
relink, retire, library), the allocator, `drawio-diff` and `setup-git-diff`. The two fixtures in
fixtures/drawio/ are real files saved by the pinned draw.io extension (proof of concept, 2026-11-27).
"""

import base64
import html
import io
import json
import os
import re
import subprocess
import sys
import unittest
import zlib
from pathlib import Path
from unittest import mock

from tools.design import designer_api, diagrams, drawio, ownership, registry, workspace
from tools.design.tests.test_design import REPO_ROOT, Workspace, cmd
from tools.design.tests.test_registry import check, insert, marker_line
from tools.design.workspace import DesignError, new_feature

FIX = Path(__file__).resolve().parent / "fixtures" / "drawio"
FLOW = (FIX / "flow-saved.drawio.svg").read_bytes()          # one page, compressed, transparent background, no ID
TWO = (FIX / "two-pages-saved.drawio.svg").read_bytes()      # two pages, compressed, ID on the root cell
TEMPLATE = (REPO_ROOT / drawio.TEMPLATE).read_bytes()
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false"]


def svg_with(content_mx: str, extra: str = "", body: str = "<g/>") -> bytes:
    esc = html.escape(content_mx, quote=True)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" {extra} '
            f'content="{esc}">{body}</svg>').encode("utf-8")


def model(root_cells='<mxCell id="0"/><mxCell id="1" parent="0"/>', bg='background="#ffffff"'):
    return f'<mxGraphModel {bg}><root>{root_cells}</root></mxGraphModel>'


def mxfile(*pages, compressed=False):
    out = []
    for i, m in enumerate(pages):
        out.append(f'<diagram id="p{i}" name="Page-{i + 1}">{drawio.compress(m) if compressed else m}</diagram>')
    return "<mxfile>" + "".join(out) + "</mxfile>"


def outside_content(data: bytes) -> bytes:
    """The file with the value of the svg `content` attribute removed (everything else, byte for byte)."""
    return re.sub(rb'\scontent="[^"]*"', b' content=""', data, count=1)


def decoded_without_root(d: drawio.Drawing) -> str:
    """The first page's graph with its root cell's start tag (and a UserObject wrapper) removed."""
    xml = d.pages[0].model_xml if d.pages[0].compressed else re.search(
        r"<mxGraphModel\b.*</mxGraphModel>", d.mxfile, re.S).group(0)
    xml = re.sub(r'<UserObject [^>]*id="0"[^>]*><mxCell/></UserObject>', "<ROOT/>", xml, count=1)
    return re.sub(r'<mxCell id="0"/>', "<ROOT/>", xml, count=1)


class Parsing(unittest.TestCase):
    def test_real_saved_files_decode(self):
        flow = drawio.read(FLOW)
        self.assertEqual((flow.problem, len(flow.pages), flow.pages[0].compressed, flow.identity), ("", 1, True, {}))
        self.assertEqual(len(drawio._cells(flow.pages[0].model)), 9)
        two = drawio.read(TWO)
        self.assertEqual(two.identity, {"fd_diagram_id": "FD-0001-D7", "fd_feature_id": "FD-0001"})
        self.assertEqual([p.compressed for p in two.pages], [True, True])
        self.assertEqual((flow.unsafe, two.unsafe), ([], []))            # draw.io's own output is safe

    def test_compress_round_trip_matches_draw_io(self):
        page = drawio.read(FLOW).pages[0]
        self.assertEqual(drawio.decompress(drawio.compress(page.model_xml)), page.model_xml)
        for text in ("<a b=\"é ü → 中\"/>", "100% & <tags> 'quotes' (x)", ""):
            self.assertEqual(drawio.decompress(drawio.compress(text)), text)

    def test_uncompressed_and_compressed_read_the_same(self):
        m = model('<UserObject label="" fd_diagram_id="FD-0002-D3" fd_feature_id="FD-0002" id="0"><mxCell/></UserObject>'
                  '<mxCell id="1" parent="0"/>')
        plain, packed = drawio.read(svg_with(mxfile(m))), drawio.read(svg_with(mxfile(m, compressed=True)))
        self.assertEqual(plain.identity, packed.identity)
        self.assertEqual((plain.pages[0].compressed, packed.pages[0].compressed), (False, True))
        # compression is editor noise: the readable diff of both forms is identical (no line for it)
        self.assertEqual(drawio.textconv(svg_with(mxfile(m))), drawio.textconv(svg_with(mxfile(m, compressed=True))))

    def test_dtd_and_entities_are_refused_before_parsing(self):
        bomb = ('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;">]>'
                '<svg xmlns="http://www.w3.org/2000/svg" content="&b;"/>').encode()
        d = drawio.read(bomb)
        self.assertIn("declares a DOCTYPE or an entity", d.problem)
        ext = b'<!DOCTYPE svg SYSTEM "http://example.invalid/x.dtd"><svg xmlns="http://www.w3.org/2000/svg"/>'
        self.assertIn("DOCTYPE", drawio.read(ext).problem)
        inner = svg_with('<!DOCTYPE mxfile [<!ENTITY x "y">]><mxfile/>')       # inside the content attribute too
        self.assertIn("declares a DOCTYPE or an entity", drawio.read(inner).problem)

    def test_malformed_input_gives_messages_never_tracebacks(self):
        cases = {b"": "not well-formed", b"\xff\xfe\x00": "not UTF-8", b"<svg": "not well-formed",
                 b"<html/>": "not an SVG", b'<svg xmlns="http://www.w3.org/2000/svg"/>': "no embedded draw.io graph",
                 svg_with("<notmx/>"): "not an <mxfile>",
                 svg_with('<mxfile><diagram id="a">@@@notbase64@@@</diagram></mxfile>'): "not valid base64",
                 svg_with('<mxfile><diagram id="a">/////w==</diagram></mxfile>'): "cannot be inflated",
                 svg_with("<mxfile><diagram>" + base64.b64encode(zlib.compress(b"x")[2:-4]).decode()
                          + "</diagram></mxfile>"): "not well-formed",
                 b"x" * (drawio.MAX_BYTES + 1): "larger than"}
        for data, want in cases.items():
            with self.subTest(want=want):
                d = drawio.read(data)
                self.assertIn(want, d.problem)
                self.assertIn("(E10)", d.problem)
                self.assertIn("drawio-diff", drawio.textconv(data))       # textconv never fails either

    def test_decompression_is_capped(self):
        big = "<mxGraphModel><root>" + "<mxCell id='x'/>" * 10 + "</root></mxGraphModel>" + " " * 3000
        packed = drawio.compress(big)
        with mock.patch.object(drawio, "MAX_GRAPH_BYTES", 1000):
            with self.assertRaisesRegex(drawio.DrawioError, "larger than 1000 bytes when decompressed"):
                drawio.decompress(packed)

    def test_e10_pages_graph_and_background(self):
        self.assertIn("has 2 pages", " ".join(drawio.read(TWO).graph_problems))
        self.assertIn("transparent background", " ".join(drawio.read(FLOW).graph_problems))
        for bg in ('', 'background="none"', 'background="transparent"'):
            self.assertIn("transparent background", " ".join(drawio.read(svg_with(mxfile(model(bg=bg)))).graph_problems))
        self.assertEqual(drawio.read(svg_with(mxfile(model()))).graph_problems, [])
        bad = {"its graph has 2 root cells": '<mxCell id="0"/><mxCell id="9"/>',
               "repeats the cell id 1": '<mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="1" parent="0"/>',
               "whose parent does not exist": '<mxCell id="0"/><mxCell id="1" parent="7"/>'}
        for want, cells in bad.items():
            self.assertIn(want, " ".join(drawio.read(svg_with(mxfile(model(cells)))).graph_problems))
        self.assertIn("has 0 pages", " ".join(drawio.read(svg_with("<mxfile/>")).graph_problems))
        self.assertIn("no <root>", " ".join(drawio.read(svg_with(mxfile("<mxGraphModel/>"))).graph_problems))


class QAFollowUps(unittest.TestCase):
    """C1 QA (bbd6d76): B1 deep nesting, N1 obfuscated schemes and CSS escapes, N2 time, N3 adopt."""

    @staticmethod
    def deep_model(levels):
        return model('<mxCell id="0"/><mxCell id="1" parent="0">' + "<a>" * levels + "</a>" * levels + "</mxCell>")

    def assert_clean_problem(self, data, seconds=5.0):
        import time
        t0 = time.perf_counter()
        d = drawio.read(data)
        took = time.perf_counter() - t0
        self.assertLess(took, seconds)
        self.assertIn("nested too deeply to read", d.problem)
        self.assertIn("(E10)", d.problem)
        self.assertIn("drawio-diff", drawio.textconv(data))
        with self.assertRaises(drawio.DrawioError):
            drawio.set_identity(data, "FD-0001-D1", feature_id="FD-0001")
        return d

    def test_b1_deeply_nested_pages_and_svg_give_a_problem_not_a_traceback(self):
        plain = svg_with(mxfile(self.deep_model(5000)))
        self.assertLess(len(plain), 200_000)
        self.assert_clean_problem(plain)
        self.assert_clean_problem(svg_with(mxfile(self.deep_model(5000), compressed=True)))
        deep_svg = ('<svg xmlns="http://www.w3.org/2000/svg">' + "<g>" * 200_000 + "</g>" * 200_000 + "</svg>").encode()
        self.assert_clean_problem(deep_svg, seconds=3.0)                      # N2: was 22 s
        self.assertEqual(drawio.read(svg_with(mxfile(self.deep_model(300)))).problem, "")   # deep but allowed

    def test_b1_read_catches_recursion_and_memory_errors(self):
        for exc in (RecursionError, MemoryError):
            with mock.patch.object(drawio, "_read", side_effect=exc()):
                self.assertIn(f"cannot be read ({exc.__name__})", drawio.read(TEMPLATE).problem)

    def test_b1_check_and_drawio_info_report_it(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            made = drawio.new_diagram(ws.root, "FD-0001", "Flow")
            (ws.root / made.path).write_bytes(svg_with(mxfile(self.deep_model(5000))))
            code, out, err = cmd(ws.root, "check")
            self.assertEqual(code, 1, err)
            self.assertNotIn("Traceback", out + err)
            self.assertIn("nested too deeply to read", out)
            r, code = designer_api.handle(ws.root, {"version": 1, "op": "drawio-info", "path": made.path})
            self.assertEqual(code, 0, r)
            self.assertIn("nested too deeply to read", r["problem"])
            self.assertTrue(any("nested too deeply" in p for p in r["problems"]))

    def test_b1_uncompressed_pages_keep_their_source_text(self):
        text = ('<mxGraphModel background="#ffffff"  dx="1"><root><mxCell id="0"/>'
                '<mxCell id="1" parent="0" value="a &amp; b"/></root></mxGraphModel>')
        d = drawio.read(svg_with(mxfile(text)))
        self.assertEqual(d.pages[0].model_xml, text)                         # exactly as written, not re-serialised

    def test_n1_obfuscated_schemes_are_reported(self):
        illegal = drawio.read(svg_with(mxfile(model()), body='<a href="&#x01;javascript:x"><g/></a>'))
        self.assertIn("not well-formed", illegal.problem)                   # XML forbids it: refused as unreadable
        for href in ("jav&#x09;ascript:alert(1)", "jav&#x0A;ascript:alert(1)", "&#x20;&#x09;javascript:alert(1)",
                     "JaVa&#x0D;Script:alert(1)", " vb&#9;script:x"):
            with self.subTest(href=href):
                found = drawio.read(svg_with(mxfile(model()), body=f'<a href="{href}"><g/></a>')).unsafe
                self.assertTrue(any("javascript: URL" in u for u in found), found)
        found = drawio.read(svg_with(mxfile(model()), body='<image href="ht&#x09;tps://example.invalid/x.png"/>')).unsafe
        self.assertTrue(any("loads an external resource" in u for u in found), found)
        ok = drawio.read(svg_with(mxfile(model()), body='<image href=" data:image/png;base64,iVBORw0KGgo="/>')).unsafe
        self.assertEqual(ok, [])

    def test_n1_css_escapes_are_resolved(self):
        cases = {'<rect style="fill: \\75rl(http://example.invalid/a.svg#g)"/>': "url(http://example.invalid/a.svg#g)",
                 '<rect style="fill: \\000075 rl(http://example.invalid/b)"/>': "url(http://example.invalid/b)",
                 '<style>\\40 import url(https://x.invalid/c.css);</style>': "@import",
                 '<style>@\\69mport "https://x.invalid/d.css";</style>': "@import",
                 '<rect style="fill: u\\rl(http://example.invalid/e)"/>': "url(http://example.invalid/e)"}
        for body, want in cases.items():
            with self.subTest(body=body):
                found = drawio.read(svg_with(mxfile(model()), body=body)).unsafe
                self.assertTrue(any(want in u for u in found), found)
        self.assertEqual(drawio.read(svg_with(mxfile(model()), body='<rect style="fill: \\75rl(#grad)"/>')).unsafe, [])

    def test_n3_adopt_refuses_unsafe_files(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            folder = ws.root / "designs/features/diagrams"
            folder.mkdir(parents=True)
            unsafe = drawio.set_identity(TEMPLATE, "FD-0001-D3", feature_id="FD-0001").replace(
                b"<g/></svg>", b'<g/><script>alert(1)</script></svg>')
            for name, data, extra in (("known.drawio.svg", unsafe, []),
                                      ("plain.drawio.svg", TEMPLATE.replace(b"<g/></svg>", b'<g onload="x()"/></svg>'),
                                       ["--feature", "FD-0001"])):
                (folder / name).write_bytes(data)
                before = (ws.root / registry.REGISTRY).read_bytes()
                code, out, err = cmd(ws.root, "registry", "adopt", f"designs/features/diagrams/{name}", "--category",
                                     "ui", "--title", "X", *extra)
                self.assertEqual(code, 2, out)
                self.assertIn("has unsafe SVG content", err)
                self.assertIn("it is not registered", err)
                self.assertEqual((ws.root / registry.REGISTRY).read_bytes(), before)
                self.assertEqual((folder / name).read_bytes(), data)                # never changed


class SafeSvg(unittest.TestCase):
    def unsafe(self, body="", extra=""):
        return drawio.read(svg_with(mxfile(model()), extra=extra, body=body)).unsafe

    def test_unsafe_content_is_reported(self):
        cases = {
            "<script>alert(1)</script>": "<script>",
            '<g onclick="x()"/>': "event handler attribute onclick",
            '<a xlink:href="javascript:alert(1)"><g/></a>': "javascript: URL",
            '<a href=" JavaScript:alert(1)"><g/></a>': "javascript: URL",
            '<image href="https://example.invalid/x.png"/>': "loads an external resource",
            '<image xlink:href="//example.invalid/x.png"/>': "loads an external resource",
            '<image href="file:///C:/x.png"/>': "loads an external resource",
            '<use href="other.svg#a"/>': "loads an external resource",
            '<image href="data:text/html;base64,PHNjcmlwdD4="/>': "loads an external resource",
            '<foreignObject><div xmlns="http://www.w3.org/1999/xhtml"><img src="http://example.invalid/t.gif"/>'
            '</div></foreignObject>': "loads an external resource",
            '<foreignObject><iframe xmlns="http://www.w3.org/1999/xhtml" src="x"/></foreignObject>': "<iframe>",
            '<style>@import url(https://fonts.example.invalid/f.css);</style>': "@import",
            '<rect style="fill: url(https://example.invalid/p.svg#a)"/>': "url(https://example.invalid/p.svg#a)",
            '<rect fill="url(http://example.invalid/#g)"/>': "external resource through CSS url",
        }
        for body, want in cases.items():
            with self.subTest(body=body):
                found = self.unsafe(body)
                self.assertTrue(any(want in u for u in found), found)
        self.assertTrue(self.unsafe(extra='onload="x()"'))
        self.assertIn("xml-stylesheet", " ".join(drawio.read(
            b'<?xml-stylesheet href="http://example.invalid/s.css"?>' + svg_with(mxfile(model()))).unsafe))

    def test_safe_content_is_not_reported(self):
        for body in ('<image href="data:image/png;base64,iVBORw0KGgo="/>', '<use href="#a"/>',
                     '<rect fill="url(#grad)" marker-end="url(\'#m\')"/>', '<a href="https://example.org"><g/></a>',
                     '<switch><foreignObject requiredFeatures="http://www.w3.org/TR/SVG11/feature#Extensibility">'
                     '<div xmlns="http://www.w3.org/1999/xhtml" style="color: var(--x, #000)">Box</div>'
                     '</foreignObject></switch>'):
            with self.subTest(body=body):
                self.assertEqual(self.unsafe(body), [])

    def test_unsafe_files_are_reported_by_check_and_never_changed(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            made = drawio.new_diagram(ws.root, "FD-0001", "Flow")
            path = ws.root / made.path
            bad = path.read_bytes().replace(b"<g/></svg>", b'<g/><script>alert(1)</script></svg>')
            path.write_bytes(bad)
            self.assertIn("unsafe SVG content: has a <script>", "\n".join(check(ws)))
            self.assertEqual(path.read_bytes(), bad)


class Identity(unittest.TestCase):
    def test_set_identity_on_a_real_compressed_file_changes_only_the_root_cell(self):
        one = FLOW                                                             # a real draw.io save
        out = drawio.set_identity(one, "FD-0003-D2", feature_id="FD-0003")
        before, after = drawio.read(one), drawio.read(out)
        self.assertEqual(after.identity, {"fd_diagram_id": "FD-0003-D2", "fd_feature_id": "FD-0003"})
        self.assertEqual(outside_content(out), outside_content(one))         # every byte outside `content`
        self.assertEqual(decoded_without_root(after), decoded_without_root(before))   # every other cell, exactly
        self.assertTrue(after.pages[0].compressed)
        self.assertEqual(len(drawio._cells(after.pages[0].model)), len(drawio._cells(before.pages[0].model)))
        self.assertIn('<UserObject label="" fd_diagram_id="FD-0003-D2" fd_feature_id="FD-0003" id="0"><mxCell/>'
                      '</UserObject>', after.pages[0].model_xml)          # the form draw.io itself writes

    def test_set_identity_on_the_template_and_again_on_a_user_object(self):
        out = drawio.set_identity(TEMPLATE, "FD-0001-D1", feature_id="FD-0001")
        self.assertEqual(outside_content(out), outside_content(TEMPLATE))
        again = drawio.set_identity(out, "AD-0042", owner_document="docs/architecture/a&b.md")
        d = drawio.read(again)
        self.assertEqual(d.identity, {"fd_diagram_id": "AD-0042", "fd_owner_document": "docs/architecture/a&b.md"})
        self.assertNotIn("fd_feature_id", d.mxfile)                          # exactly one owner (U10)
        self.assertEqual(decoded_without_root(d), decoded_without_root(drawio.read(TEMPLATE)))

    def test_set_identity_refuses_what_it_cannot_rewrite_exactly(self):
        with self.assertRaisesRegex(drawio.DrawioError, "one-page"):
            drawio.set_identity(TWO, "FD-0001-D8", feature_id="FD-0001")
        with self.assertRaisesRegex(drawio.DrawioError, "exactly one owner"):
            drawio.set_identity(TEMPLATE, "FD-0001-D8")
        child = svg_with(mxfile(model('<mxCell id="0"><mxGeometry/></mxCell><mxCell id="1" parent="0"/>')))
        with self.assertRaisesRegex(drawio.DrawioError, "root cell has content"):
            drawio.set_identity(child, "FD-0001-D8", feature_id="FD-0001")
        late = svg_with(mxfile(model('<mxCell id="1" parent="0"/><mxCell id="0"/>')))
        with self.assertRaisesRegex(drawio.DrawioError, "it is not rewritten"):
            drawio.set_identity(late, "FD-0001-D8", feature_id="FD-0001")

    def test_the_template_is_a_valid_one_page_white_diagram_without_identity(self):
        d = drawio.read(TEMPLATE)
        self.assertEqual((d.problem, d.graph_problems, d.unsafe, d.identity, len(d.pages)), ("", [], [], {}, 1))
        self.assertEqual(d.background, "#ffffff")
        self.assertEqual(drawio.template_bytes(REPO_ROOT), TEMPLATE)


class MakeNew(unittest.TestCase):
    def test_new_diagram_format_drawio_svg(self):
        with Workspace() as ws:
            new_feature(ws.root, "test1")
            code, out, err = cmd(ws.root, "new", "diagram", "--feature", "FD-0001", "--title", "One Map Pan",
                                 "--category", "system-architecture", "--format", "drawio-svg", "--json")
            self.assertEqual(code, 0, err)
            made = json.loads(out)
            self.assertEqual(made, {"path": "designs/features/diagrams/test1_system-architecture_one-map-pan.drawio.svg",
                                    "diagram_id": "FD-0001-D1", "owner": "FD-0001", "category": "system-architecture",
                                    "format": "drawio-svg"})
            d = drawio.read_file(ws.root, made["path"])
            self.assertEqual(d.identity, {"fd_diagram_id": "FD-0001-D1", "fd_feature_id": "FD-0001"})
            self.assertEqual((d.graph_problems, d.unsafe, d.background), ([], [], "#ffffff"))
            e = registry.load(ws.root).by_id()["FD-0001-D1"]
            self.assertEqual((e.format, e.category, e.path, e.title), ("drawio-svg", "system-architecture", made["path"],
                                                                      "One Map Pan"))
            self.assertIn("| `FD-0001-D1` | One Map Pan | drawio-svg | system-architecture | FD-0001 | active |",
                          ws.text(registry.DIAGRAM_INDEX))
            self.assertEqual(check(ws), [])
            # exclusive: the same name again is refused and nothing changes
            reg = (ws.root / registry.REGISTRY).read_bytes()
            code, out, err = cmd(ws.root, "new", "diagram", "--feature", "FD-0001", "--title", "One Map Pan",
                                 "--category", "system-architecture", "--format", "drawio-svg")
            self.assertEqual(code, 2)
            self.assertIn("already exists; nothing was overwritten", err)
            self.assertEqual((ws.root / registry.REGISTRY).read_bytes(), reg)
            # Mermaid and visual share the allocator: the next diagram is D2 whatever its format
            self.assertEqual(ownership.new_diagram(ws.root, "FD-0001", "Next").diagram_id, "FD-0001-D2")

    def test_rollback_leaves_nothing(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            before = (ws.root / registry.REGISTRY).read_bytes()
            with mock.patch.object(registry, "save", side_effect=DesignError("disk full (simulated)")):
                with self.assertRaisesRegex(DesignError, "disk full .*was not kept"):
                    drawio.new_diagram(ws.root, "FD-0001", "X")
            self.assertEqual(list((ws.root / "designs/features/diagrams").iterdir()), [])
            self.assertEqual((ws.root / registry.REGISTRY).read_bytes(), before)
            self.assertFalse((ws.root / registry.LOCK).exists())

    def test_the_allocator_reads_decoded_draw_io_ids_in_the_tree_and_in_history(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            folder = ws.root / "designs/features/diagrams"
            folder.mkdir(parents=True)
            (folder / "stray.drawio.svg").write_bytes(drawio.set_identity(TEMPLATE, "FD-0001-D5", feature_id="FD-0001"))
            self.assertEqual(drawio.new_diagram(ws.root, "FD-0001", "X").diagram_id, "FD-0001-D6")   # working tree
            (folder / "old.drawio.svg").write_bytes(drawio.set_identity(FLOW, "FD-0001-D9", feature_id="FD-0001"))
            ws.git("add", "-A")
            ws.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "c")
            (folder / "old.drawio.svg").unlink()
            (folder / "stray.drawio.svg").unlink()
            self.assertIn("FD-0001-D9", __import__("tools.design.ids", fromlist=["x"]).committed_ids(ws.root))
            self.assertEqual(drawio.new_diagram(ws.root, "FD-0001", "Y").diagram_id, "FD-0001-D10")  # history


class Checks(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace().__enter__()
        self.addCleanup(self.ws.__exit__, None, None, None)
        new_feature(self.ws.root, "A")
        new_feature(self.ws.root, "B")
        self.made = drawio.new_diagram(self.ws.root, "FD-0001", "Flow", "process")
        self.path = self.ws.root / self.made.path

    def test_clean(self):
        self.assertEqual(check(self.ws), [])

    def test_e3_identity_differs(self):
        self.path.write_bytes(drawio.set_identity(TEMPLATE, "FD-0001-D4", feature_id="FD-0001"))
        self.assertIn("holds FD-0001-D4 but the registry maps FD-0001-D1 to it (E3)", "\n".join(check(self.ws)))
        self.path.write_bytes(drawio.set_identity(TEMPLATE, "FD-0001-D1", feature_id="FD-0002"))
        self.assertIn("fd_feature_id is FD-0002 but the registry's owner of FD-0001-D1 is FD-0001", "\n".join(check(self.ws)))
        self.path.write_bytes(TEMPLATE)
        self.assertIn("registered as FD-0001-D1 but its root cell has no fd_diagram_id; open draw.io's Edit Data", "\n".join(check(self.ws)))

    def test_e4_copy_and_e5_unregistered(self):
        folder = self.path.parent
        (folder / "copy.drawio.svg").write_bytes(self.path.read_bytes())
        found = "\n".join(check(self.ws))
        self.assertIn("copy.drawio.svg: is a copy of FD-0001-D1", found)
        self.assertIn("(E4)", found)
        (folder / "copy.drawio.svg").unlink()
        (folder / "known.drawio.svg").write_bytes(drawio.set_identity(TEMPLATE, "FD-0001-D7", feature_id="FD-0001"))
        self.assertIn("FD-0001-D7 is not registered: run `python -m tools.design registry adopt "
                      "designs/features/diagrams/known.drawio.svg --category <category> --title <title>` (E5)",
                      "\n".join(check(self.ws)))
        (folder / "known.drawio.svg").unlink()
        (folder / "none.drawio.svg").write_bytes(TEMPLATE)
        self.assertIn("none.drawio.svg: is not registered and has no diagram ID", "\n".join(check(self.ws)))

    def test_e10_and_unreadable(self):
        self.path.write_bytes(TWO)                       # a real draw.io save with a second page
        found = "\n".join(check(self.ws))
        self.assertIn("has 2 pages", found)
        self.path.write_bytes(b"<svg")
        self.assertIn("is not well-formed XML", "\n".join(check(self.ws)))

    def test_e13_hand_written_image_link(self):
        spec = self.ws.root / "designs/features/b.md"
        text = spec.read_text(encoding="utf-8")
        spec.write_text(text + "\n![Flow](diagrams/a_process_flow.drawio.svg)\n\n<img src=\"diagrams/a_process_flow.drawio.svg\">\n",
                        encoding="utf-8")
        found = [p for p in check(self.ws) if "(E13)" in p]
        self.assertEqual(len(found), 2, found)
        self.assertIn("links designs/features/diagrams/a_process_flow.drawio.svg directly: use a diagram block "
                      "(<!-- diagram:start FD-0001-D1 -->)", found[0])

    def test_outside_the_approved_folders(self):
        (self.ws.root / "designs/features/loose.drawio.svg").write_bytes(TEMPLATE)
        self.assertIn("a visual diagram outside the approved folders", "\n".join(check(self.ws)))

    def test_drawio_files_without_svg_are_never_read_or_changed(self):
        target = self.ws.root / "designs/index/orlando-infrastructure-schema.drawio"
        target.write_bytes(b"<mxfile><not valid")
        other = self.ws.root / "designs/features/diagrams/sketch.drawio"
        other.write_bytes(b"\x00 binary junk")
        before = (target.stat().st_mtime_ns, other.stat().st_mtime_ns)
        self.assertEqual(check(self.ws), [])
        code, out, err = cmd(self.ws.root, "index")
        self.assertEqual(code, 0, err)
        self.assertEqual(check(self.ws), [])
        self.assertEqual((target.read_bytes(), other.read_bytes()), (b"<mxfile><not valid", b"\x00 binary junk"))
        self.assertEqual((target.stat().st_mtime_ns, other.stat().st_mtime_ns), before)


class Blocks(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace().__enter__()
        self.addCleanup(self.ws.__exit__, None, None, None)
        self.feature = new_feature(self.ws.root, "A")
        self.made = drawio.new_diagram(self.ws.root, "FD-0001", "Flow", "process")
        insert(self.ws, self.feature.path, self.made.diagram_id)
        assert cmd(self.ws.root, "index")[0] == 0           # the feature and diagram indexes list the block

    def block(self):
        lines = self.ws.text(self.feature.path).split("\n")
        i = marker_line(self.ws, self.feature.path, self.made.diagram_id) - 1
        return lines[i:i + 4]

    def test_caption_plus_image_link(self):
        b = self.block()
        self.assertRegex(b[0], r"^<!-- diagram:start FD-0001-D1 sha256:[0-9a-f]{16} -->$")
        self.assertEqual(b[1], "**🔷 Proposed: [Flow](diagrams/a_process_flow.drawio.svg)** · `FD-0001-D1` · "
                               "generated image link; edit the diagram in draw.io, not this block")
        self.assertEqual(b[2], "![Flow](diagrams/a_process_flow.drawio.svg)")
        self.assertEqual(b[3], diagrams.END)
        self.assertEqual(check(self.ws), [])

    def test_content_changes_never_make_the_block_stale(self):
        (self.ws.root / self.made.path).write_bytes(drawio.set_identity(FLOW, "FD-0001-D1", feature_id="FD-0001"))
        found = check(self.ws)
        self.assertEqual([p for p in found if "a.md" in p], [])            # the block is not stale
        self.assertTrue(any("transparent background" in p for p in found))  # only the file's own E10
        code, out, err = cmd(self.ws.root, "index", "--check")
        self.assertNotIn("a.md", out)

    def test_title_and_path_changes_make_it_stale_and_index_refreshes(self):
        registry.relink(self.ws.root, self.made.diagram_id, title="Flow v2")
        self.assertIn("is out of date with its source", "\n".join(check(self.ws)))
        new = "designs/features/diagrams/renamed.drawio.svg"
        os.rename(self.ws.root / self.made.path, self.ws.root / new)
        self.assertIn("(E6)", "\n".join(check(self.ws)))
        registry.relink(self.ws.root, self.made.diagram_id, path=new)
        self.assertIn("stale image path in the FD-0001-D1 block of designs/features/a.md: expected "
                      "diagrams/renamed.drawio.svg; run `python -m tools.design index` or Refresh (E14)",
                      "\n".join(check(self.ws)))
        self.assertEqual(cmd(self.ws.root, "index")[0], 0)
        self.assertEqual(self.block()[2], "![Flow v2](diagrams/renamed.drawio.svg)")
        self.assertEqual(check(self.ws), [])

    def test_manual_edit_is_a_conflict_apply_to_source_is_refused_discard_works(self):
        p = self.ws.root / self.feature.path
        p.write_text(p.read_text(encoding="utf-8").replace("![Flow](", "![Edited](", 1), encoding="utf-8")
        self.assertIn("was edited by hand", "\n".join(check(self.ws)))
        line = marker_line(self.ws, self.feature.path, self.made.diagram_id)
        with self.assertRaisesRegex(ValueError, "is a draw.io diagram: .*nothing to apply to its source"):
            diagrams.plan_reconcile(self.ws.root, self.feature.path, line, "apply-to-source")
        code, out, err = cmd(self.ws.root, "reconcile", "--file", self.feature.path, "--line", str(line), "--discard")
        token = re.search(r"--confirm (\w+)", out).group(1)
        self.assertEqual(cmd(self.ws.root, "reconcile", "--file", self.feature.path, "--line", str(line), "--discard",
                             "--confirm", token)[0], 0)
        self.assertEqual(check(self.ws), [])

    def test_designer_api_blocks_library_resolve_and_drawio(self):
        text = self.ws.text(self.feature.path)
        r, code = designer_api.handle(self.ws.root, {"version": 1, "op": "blocks", "path": self.feature.path, "text": text})
        self.assertEqual(code, 0, r)
        b = r["blocks"][0]
        self.assertEqual((b["state"], b["source"]["format"], b["source"]["editor"]), ("current", "drawio-svg", "drawio"))
        lib, _ = designer_api.handle(self.ws.root, {"version": 1, "op": "library"})
        item = lib["features"][0]["diagrams"][0]
        self.assertEqual((item["id"], item["format"], item["category"], item["line"]), ("FD-0001-D1", "drawio-svg",
                                                                                       "process", 0))
        name, _ = designer_api.handle(self.ws.root, {"version": 1, "op": "diagram-name", "owner": "FD-0001",
                                                     "title": "Next One", "category": "ui", "format": "drawio-svg"})
        self.assertEqual((name["path"], name["problem"]), ("designs/features/diagrams/a_ui_next-one.drawio.svg", ""))
        info, code = designer_api.handle(self.ws.root, {"version": 1, "op": "drawio", "diagram_id": "FD-0001-D1"})
        self.assertEqual(code, 0, info)
        self.assertEqual((info["valid"], info["safe"], info["pages"], info["identity"]["fd_diagram_id"],
                          info["editor"]["view_type"], info["identity_problems"]),
                         (True, True, 1, "FD-0001-D1", "hediet.vscode-drawio-text", []))
        refused, code = designer_api.handle(self.ws.root, {"version": 1, "op": "drawio", "diagram_id": "AD-0001"})
        self.assertEqual(code, 1, refused)


class FormatNeutral(unittest.TestCase):
    def test_registry_move_and_retire(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            made = drawio.new_diagram(ws.root, "FD-0001", "Flow")
            data = (ws.root / made.path).read_bytes()
            dest = "designs/features/moved/diagrams/flow.drawio.svg"
            code, out, err = cmd(ws.root, "registry", "move", made.diagram_id, "--to", dest)
            self.assertEqual(code, 1, out + err)
            token = re.search(r"--confirm (\w+)", out).group(1)
            code, out, err = cmd(ws.root, "registry", "move", made.diagram_id, "--to", dest, "--confirm", token)
            self.assertEqual(code, 0, out + err)
            self.assertEqual((ws.root / dest).read_bytes(), data)                   # moved byte for byte
            self.assertFalse((ws.root / made.path).exists())
            self.assertEqual(registry.load(ws.root).by_id()[made.diagram_id].path, dest)
            self.assertEqual(check(ws), [])
            e, refs, done = registry.retire(ws.root, made.diagram_id, confirm=True)
            self.assertTrue(done)
            self.assertEqual(e.status, "retired")
            self.assertEqual(check(ws), [])
            self.assertIn("| retired", ws.text(registry.DIAGRAM_INDEX))

    def test_retire_lists_blocks_and_hand_written_image_links_as_json(self):
        with Workspace() as ws:
            feature = new_feature(ws.root, "A")
            made = drawio.new_diagram(ws.root, "FD-0001", "Flow")
            insert(ws, feature.path, made.diagram_id)
            spec = ws.root / feature.path
            spec.write_text(spec.read_text(encoding="utf-8") + "\n![Flow](diagrams/a_other_flow.drawio.svg)\n",
                            encoding="utf-8")
            r, code = designer_api.handle(ws.root, {"version": 1, "op": "references", "diagram_id": made.diagram_id})
            self.assertEqual(code, 0, r)
            self.assertEqual((r["diagram_id"], r["format"], r["status"], r["retired"]),
                             (made.diagram_id, "drawio-svg", "active", None))
            self.assertEqual(len(r["references"]), 2, r["references"])
            self.assertTrue(any("diagram block FD-0001-D1" in x for x in r["references"]))
            self.assertTrue(any("hand-written image link to designs/features/diagrams/a_other_flow.drawio.svg" in x
                                for x in r["references"]))
            code, out, err = cmd(ws.root, "registry", "retire", made.diagram_id, "--json")
            self.assertEqual(code, 1, err)                                   # listed only
            listed = json.loads(out)
            self.assertEqual((listed["retired"], listed["date"], listed["references"]), (False, None, r["references"]))
            code, out, err = cmd(ws.root, "registry", "retire", made.diagram_id, "--confirm", "--json")
            self.assertEqual(code, 0, err)
            done = json.loads(out)
            self.assertTrue(done["retired"])
            self.assertRegex(done["date"], r"^\d{4}-\d{2}-\d{2}$")
            missing, code = designer_api.handle(ws.root, {"version": 1, "op": "references", "diagram_id": "FD-0009-D1"})
            self.assertEqual(code, 1, missing)

    def test_drawio_info_by_path_and_new_diagram_json_shape(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            made = drawio.new_diagram(ws.root, "FD-0001", "Flow")
            r, code = designer_api.handle(ws.root, {"version": 1, "op": "drawio-info", "path": made.path})
            self.assertEqual(code, 0, r)
            self.assertEqual((r["fd_diagram_id"], r["fd_feature_id"], r["fd_owner_document"], r["pages"],
                              r["background"], r["problems"], r["safe"]),
                             ("FD-0001-D1", "FD-0001", "", 1, "#ffffff", [], True))
            loose = ws.root / "designs/features/diagrams/loose.drawio.svg"
            loose.write_bytes(TWO.replace(b"<g>", b"<g onclick=\"x()\">", 1))
            r, code = designer_api.handle(ws.root, {"version": 1, "op": "drawio-info",
                                                    "path": "designs/features/diagrams/loose.drawio.svg"})
            self.assertEqual(code, 0, r)
            self.assertFalse(r["safe"])
            self.assertTrue(any("has 2 pages" in p for p in r["problems"]))
            self.assertTrue(any(p.startswith("unsafe SVG content:") for p in r["problems"]))
            bad, code = designer_api.handle(ws.root, {"version": 1, "op": "drawio-info", "path": "x.md"})
            self.assertEqual(code, 2, bad)
            # new diagram --json: the same shape for both formats, with "format"
            code, out, err = cmd(ws.root, "new", "diagram", "--feature", "FD-0001", "--title", "Code", "--json")
            self.assertEqual(code, 0, err)
            self.assertEqual(sorted(json.loads(out)), ["category", "diagram_id", "format", "owner", "path"])
            self.assertEqual(json.loads(out)["format"], "mermaid-md")

    def test_case_only_move_uses_a_visual_intermediate(self):
        from tools.design import moves
        self.assertEqual(moves._intermediate("designs/features/diagrams/A.drawio.svg", "FD-0001-D1"),
                         "designs/features/diagrams/.FD-0001-D1.move.drawio.svg")

    def test_adopt_moves_and_relink(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            made = drawio.new_diagram(ws.root, "FD-0001", "Flow")
            new = "designs/features/diagrams/elsewhere.drawio.svg"
            os.rename(ws.root / made.path, ws.root / new)
            code, out, err = cmd(ws.root, "registry", "adopt-moves")
            self.assertEqual(code, 1, out + err)
            token = re.search(r"--confirm (\w+)", out).group(1)
            self.assertEqual(cmd(ws.root, "registry", "adopt-moves", "--confirm", token)[0], 0)
            self.assertEqual(registry.load(ws.root).by_id()[made.diagram_id].path, new)
            back = made.path
            os.rename(ws.root / new, ws.root / back)
            self.assertEqual(registry.relink(ws.root, made.diagram_id, path=back).path, back)
            self.assertEqual(check(ws), [])

    def test_adopt_with_and_without_id(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            folder = ws.root / "designs/features/diagrams"
            folder.mkdir(parents=True)
            (folder / "known.drawio.svg").write_bytes(drawio.set_identity(TEMPLATE, "FD-0001-D3", feature_id="FD-0001"))
            before = (folder / "known.drawio.svg").read_bytes()
            code, out, err = cmd(ws.root, "registry", "adopt", "designs/features/diagrams/known.drawio.svg",
                                 "--category", "ui", "--title", "Known")
            self.assertEqual(code, 0, err)
            self.assertEqual((folder / "known.drawio.svg").read_bytes(), before)    # a file with an ID is not touched
            # without an ID: needs --feature, gets a never-used ID on its root cell; nothing else changes
            (folder / "plain.drawio.svg").write_bytes(FLOW)         # E10 (transparent): never adopted
            self.assertIn("has a transparent background", cmd(ws.root, "registry", "adopt",
                                                              "designs/features/diagrams/plain.drawio.svg", "--category",
                                                              "ui", "--title", "P", "--feature", "FD-0001")[2])
            (folder / "plain.drawio.svg").write_bytes(TEMPLATE)
            code, out, err = cmd(ws.root, "registry", "adopt", "designs/features/diagrams/plain.drawio.svg",
                                 "--category", "ui", "--title", "Plain")
            self.assertEqual(code, 2)
            self.assertIn("give its owner with --feature", err)
            code, out, err = cmd(ws.root, "registry", "adopt", "designs/features/diagrams/plain.drawio.svg",
                                 "--category", "ui", "--title", "Plain", "--feature", "FD-0001")
            self.assertEqual(code, 0, err)
            d = drawio.read_file(ws.root, "designs/features/diagrams/plain.drawio.svg")
            self.assertEqual(d.identity, {"fd_diagram_id": "FD-0001-D4", "fd_feature_id": "FD-0001"})
            self.assertEqual(outside_content((folder / "plain.drawio.svg").read_bytes()), outside_content(TEMPLATE))
            self.assertEqual(check(ws), [])
            # a copy of a registered ID is refused (E4)
            (folder / "copy.drawio.svg").write_bytes(before)
            code, out, err = cmd(ws.root, "registry", "adopt", "designs/features/diagrams/copy.drawio.svg",
                                 "--category", "ui", "--title", "Copy")
            self.assertEqual(code, 2)
            self.assertIn("(E4)", err)

    def test_adopt_rollback_restores_the_original_bytes(self):
        with Workspace() as ws:
            new_feature(ws.root, "A")
            folder = ws.root / "designs/features/diagrams"
            folder.mkdir(parents=True)
            (folder / "plain.drawio.svg").write_bytes(TEMPLATE)
            with mock.patch.object(registry, "save", side_effect=DesignError("disk full (simulated)")):
                with self.assertRaisesRegex(DesignError, "disk full"):
                    registry.adopt(ws.root, "designs/features/diagrams/plain.drawio.svg", "ui", title="P",
                                   feature="FD-0001")
            self.assertEqual((folder / "plain.drawio.svg").read_bytes(), TEMPLATE)


class GitDiff(unittest.TestCase):
    def test_drawio_diff_is_stable_and_readable(self):
        out = drawio.textconv(FLOW)
        self.assertIn('value="Box B v2"', out)
        self.assertNotIn("host=", out)
        self.assertEqual(out, drawio.textconv(FLOW))
        with Workspace() as ws:
            p = ws.root / "x.drawio.svg"
            p.write_bytes(FLOW)
            buf = io.StringIO()
            from tools.design import cli
            self.assertEqual(cli.main(["drawio-diff", str(p)], stdout=buf, stderr=io.StringIO()), 0)
            self.assertEqual(buf.getvalue(), out)

    def test_setup_git_diff_is_local_idempotent_and_shown(self):
        with Workspace() as ws:
            code, out, err = cmd(ws.root, "setup-git-diff", "--dry-run")
            self.assertEqual(code, 0, err)
            self.assertIn("diff.drawio.textconv", out)
            self.assertNotIn("drawio", ws.git("config", "--local", "--list"))
            code, out, err = cmd(ws.root, "setup-git-diff")
            self.assertEqual(code, 0, err)
            self.assertIn("written", out)
            value = ws.git("config", "--local", "--get", "diff.drawio.textconv").strip()
            self.assertEqual(value, drawio.textconv_command())
            code, out, err = cmd(ws.root, "setup-git-diff")
            self.assertIn("already set; nothing was changed", out)
            ws.git("config", "--local", "diff.drawio.textconv", "other")
            code, out, err = cmd(ws.root, "setup-git-diff")
            self.assertEqual(code, 1)
            self.assertEqual(ws.git("config", "--local", "--get", "diff.drawio.textconv").strip(), "other")
            self.assertEqual(cmd(ws.root, "setup-git-diff", "--replace")[0], 0)

    def test_git_diff_uses_the_textconv_from_a_subfolder(self):
        """A real `git diff` with .gitattributes and the setting: two real edits show as readable lines."""
        with Workspace() as ws:
            shutil_copy = __import__("shutil").copytree
            shutil_copy(REPO_ROOT / "tools" / "design", ws.root / "tools" / "design",
                        ignore=__import__("shutil").ignore_patterns("__pycache__", "tests"))
            (ws.root / "tools" / "__init__.py").write_text("", encoding="utf-8")
            (ws.root / ".gitattributes").write_bytes((REPO_ROOT / ".gitattributes").read_bytes())
            p = ws.root / "designs" / "x.drawio.svg"
            p.write_bytes(FLOW)
            ws.git("add", "-A")
            ws.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
            self.assertEqual(cmd(ws.root, "setup-git-diff")[0], 0)
            page = drawio.read(FLOW).pages[0].model_xml.replace('value="Box A"', 'value="Box A!"')
            mx = drawio.read(FLOW).mxfile
            body = re.search(r"(<diagram[^>]*>)(.*?)(</diagram>)", mx, re.S)
            new_mx = mx[:body.start(2)] + drawio.compress(page) + mx[body.end(2):]
            p.write_bytes(re.sub(rb'content="[^"]*"', ('content="' + html.escape(new_mx, quote=True) + '"').encode(),
                                 FLOW, count=1))
            r = subprocess.run(GIT + ["-C", str(ws.root / "designs"), "diff"], capture_output=True, timeout=120)
            text = r.stdout.decode("utf-8", "replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            changed = [line for line in text.split("\n") if line and line[0] in "+-" and not line.startswith(("+++", "---"))]
            self.assertEqual(len(changed), 2, text)
            self.assertIn('value="Box A!"', changed[1])
            raw = subprocess.run(GIT + ["-C", str(ws.root), "diff", "--no-textconv"], capture_output=True, timeout=60)
            self.assertIn(b"content=", raw.stdout)                                 # the allocator's view: raw


if __name__ == "__main__":
    unittest.main()
