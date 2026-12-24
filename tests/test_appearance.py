import sys
from pathlib import Path
import unittest
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from appearance import check
from company_frame import DATA, new_frame


def sample():
    doc = new_frame(2)
    m = doc.modelspace()
    doc.layers.add("轮廓", lineweight=35)
    doc.layers.add("标注", lineweight=18)
    m.add_lwpolyline([(42, 58), (74, 58), (74, 66), (42, 66)],
                     close=True, dxfattribs={"layer": "轮廓"})
    m.add_circle((28, 62), 4, dxfattribs={"layer": "轮廓"})
    m.add_linear_dim(base=(42, 50), p1=(42, 58), p2=(74, 58),
                     dimstyle="Standard", text="<>", dxfattribs={"layer": "标注"},
                     override={"dimtxt": 1.5, "dimasz": 1.2, "dimdec": 2, "dimtol": 1,
                               "dimtp": .1, "dimtm": .1, "dimlfac": 1,
                               "dimtxsty": "图框文字"}).render()
    return doc


def sizes(scale):
    ref = new_frame(scale)
    table = json.loads(DATA.with_name("frame_metrics.json").read_bytes())
    return [(t.dxf.insert.x, t.dxf.insert.y, w, h)
            for t, (w, h) in zip(ref.modelspace().query("MTEXT"), table[str(scale)], strict=True)]


class AppearanceTests(unittest.TestCase):
    def test_blank_requires_explicit_mode(self):
        for scale in (1, 2, 3, 4):
            self.assertEqual(check(new_frame(scale), scale, sizes(scale), True), [])
            self.assertTrue(check(new_frame(scale), scale, sizes(scale)))

    def test_dimensioned_drawing(self):
        self.assertEqual(check(sample(), 2, sizes(2)), [])

    def test_font_drift(self):
        rows = sizes(2)
        x, y, w, h = rows[0]
        rows[0] = (x, y, w+.1, h)
        self.assertTrue(any("字宽" in s for s in check(sample(), 2, rows)))
        doc = sample()
        doc.styles.get("图框文字").dxf.width = .9
        self.assertTrue(any("宽度因子" in s for s in check(doc, 2, sizes(2))))

    def test_frame_shift_and_ratio(self):
        doc = sample()
        doc.modelspace().query("MTEXT")[0].translate(.1, 0, 0)
        self.assertTrue(check(doc, 2, sizes(2)))
        self.assertTrue(check(sample(), 1, sizes(2)))

    def test_intrusion_and_override(self):
        doc = sample()
        d = doc.modelspace().query("DIMENSION")[0]
        d.dxf.text = "32"
        d.translate(0, -42, 0)
        d.render()
        result = check(doc, 2, sizes(2))
        self.assertTrue(any("固定" in s for s in result))
        self.assertTrue(any("越界" in s for s in result))
