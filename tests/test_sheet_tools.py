import math
from pathlib import Path
import sys
import json
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from company_frame import DATA, new_frame
import appearance
import stage_layout as stage
import sheet_tools as sheet
import native_refresh


def measured(doc):
    metrics = json.loads(DATA.with_name("frame_metrics.json").read_bytes())["6"]
    labels = new_frame(6).modelspace().query("MTEXT")
    lookup = {tuple(e.dxf.insert): value for e, value in zip(labels, metrics, strict=True)}
    return [(e.dxf.insert.x, e.dxf.insert.y, *lookup.get(tuple(e.dxf.insert), (1, .4)))
            for e in doc.modelspace().query("MTEXT")]


def sample():
    doc = new_frame(6)
    doc.layers.add("轮廓")
    doc.modelspace().add_circle((22, 20), 3, dxfattribs={"layer": "轮廓"})
    sheet.linear(doc, (19, 20), (25, 20), (19, 14), "%%c<>", deviations=(-.05, .12))
    return doc


class SheetTests(unittest.TestCase):
    def test_scaled_blank_and_inline_font(self):
        doc = new_frame(6)
        self.assertEqual(appearance.check(doc, 6, measured(doc), True), [])
        obj = doc.modelspace().query("MTEXT")[0]
        obj.text = obj.plain_text()
        self.assertTrue(any("宋体" in m for m in appearance.check(doc, 6, measured(doc), True)))

    def test_invalid_fields(self):
        for s in ["", "A\nB", "%<x>", "%%c", "{abc}", r"\P"]:
            with self.assertRaises(ValueError):
                sheet.explicit_font(s)
        with self.assertRaises(ValueError):
            sheet.fill(sample(), {"材料": "过长"*40})

    def test_title_and_extra(self):
        doc = sample()
        w, h = sheet.fill(doc, {"品名": "试件", "图号": "待核"}, [("下料", "待核")])
        self.assertEqual(appearance.check(doc, 6, measured(doc)), [])
        with self.assertRaises(ValueError):
            sheet.fill(doc, {"规格": "重复"})
        doc.modelspace().add_line((w-1, h-.2), (w+1, h+.3), dxfattribs={"layer": "轮廓"})
        self.assertTrue(any("侵入" in m for m in appearance.check(doc, 6, measured(doc))))

    def test_title_position_and_actual_width(self):
        doc = sample()
        sheet.fill(doc, {"规格": "试件"})
        rows = measured(doc)
        rows[-1] = (*rows[-1][:2], 99, 1)
        self.assertTrue(appearance.check(doc, 6, rows))
        doc.modelspace().query('MTEXT[layer=="图面资料"]')[0].translate(.2, 0, 0)
        self.assertTrue(appearance.check(doc, 6, measured(doc)))

    def test_shared_requires_evidence_and_columns(self):
        doc = sample()
        grid = dict(rows=[["规格", "甲", "乙", "丙"], ["工序", "一", "二", "三"]],
                    widths=[18, 23, 23, 23], height=7, model_column=2)
        with self.assertRaises(ValueError):
            sheet.shared_table(doc, **grid)
        grid["confirmed"] = True
        self.assertEqual(len(sheet.shared_table(doc, **grid)), 8)
        sheet.fill(doc, {"图号": "待核"})
        self.assertTrue(appearance.check(doc, 6, measured(doc)))
        self.assertEqual(appearance.check(doc, 6, measured(doc), shared=grid), [])
        grid["rows"][0][2] = "错列"
        self.assertTrue(appearance.check(doc, 6, measured(doc), shared=grid))
        grid["rows"][0].pop()
        with self.assertRaises(ValueError):
            stage.table_grid(**grid)

    def test_station_and_holes(self):
        self.assertEqual(len(stage.stations("四站")), 1)
        self.assertEqual(len(stage.stations("四站", confirmed=True)), 4)
        self.assertEqual(len(stage.stations("薄头", confirmed=True)), 2)
        self.assertEqual(len(stage.cross_slot(0, 0, 3, .4)), 16)
        pts = stage.hex_socket(0, 0, 5, math.pi/6)
        self.assertAlmostEqual(max(x for x, y in pts), 2.5)
        self.assertEqual(stage.thread_interval(3, 14, 1, 2), (4, 12))
        self.assertEqual(stage.countersink(0, 8, 2, 6, 1), (4, 1))
        with self.assertRaises(ValueError):
            stage.thread_interval(3, 6, 2, 1)
        with self.assertRaises(ValueError):
            stage.cross_slot(1, 1, .2, 3)

    def test_native_dimension(self):
        doc = sample()
        e = sheet.linear(doc, (20, 19), (20, 25), (15, 19), vertical=True,
                         deviations=(.01, .05), enlargement=3)
        self.assertAlmostEqual(e.get_measurement()*e.override().get("dimlfac"), 2)
        self.assertEqual(e.override().get("dimtm"), -.01)
        for bad in [dict(label="6"), dict(deviations=(.2, .1)), dict(deviations=(0, .001))]:
            with self.assertRaises(ValueError):
                sheet.linear(doc, (20, 19), (26, 19), (20, 15), **bad)

    def test_no_overwrite_and_tolerance_drift(self):
        with TemporaryDirectory() as temp:
            f = Path(temp)/"test.dwg"
            f.write_bytes(b"before")
            with self.assertRaises(ValueError):
                native_refresh.refresh("unused", f, f, 1)
            self.assertEqual(f.read_bytes(), b"before")
            a, b = Path(temp)/"a.dxf", Path(temp)/"b.dxf"
            doc = sample()
            doc.saveas(a)
            self.assertEqual(native_refresh.compare(a, a), ([], False))
            over = doc.modelspace().query("DIMENSION")[0].override()
            over["dimtp"] = .38
            over.commit()
            doc.saveas(b)
            self.assertIn("公差与落点", native_refresh.compare(a, b)[0])
