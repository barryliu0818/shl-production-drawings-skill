from datetime import datetime
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from draw import build
from find_drawings import find
from layout_check import check
from simplify import pending, simplify


class PortableTests(unittest.TestCase):
    def test_relative_names_and_inclusive_year(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            inner = root / "输入"
            inner.mkdir()
            for year, name in [(2023, "old.dwg"), (2024, "DEMO.DWG"), (2025, "skip.txt")]:
                f = inner / name
                f.write_text("sample", encoding="utf-8")
                stamp = datetime(year, 6, 1, 12).timestamp()
                os.utime(f, (stamp, stamp))
            self.assertEqual(list(find(root, [".dwg"], 2024)), [("2024-06-01", "输入/DEMO.DWG")])
            with self.assertRaises(ValueError):
                list(find(root, ["  "]))

    def test_autocad_probe_inputs_and_language(self):
        doc = build(json.loads((ROOT / "tests/autocad.json").read_text(encoding="utf-8")))
        model = doc.modelspace()
        self.assertEqual(len(model.query("CIRCLE")), 1)
        self.assertEqual(sum(t.dxf.text == "示例 / 初稿" for t in model.query("TEXT")), 1)
        self.assertEqual(sum(d.dxf.text == "<>" for d in model.query("DIMENSION")), 1)
        self.assertEqual(check(doc, {"dimensions": [["^<>$", 32]]}), [])
        note = model.add_text("圖紙")
        self.assertTrue(pending(doc))
        simplify(doc)
        self.assertEqual(note.dxf.text, "图纸")
        self.assertFalse(pending(doc))
