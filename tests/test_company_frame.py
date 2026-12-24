from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import ezdxf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from company_frame import new_frame, export_frame, signature


class FrameTests(unittest.TestCase):
    def test_four_original_sizes_and_open_fields(self):
        sizes = [(285.13429135, 195.57947782), (142.31052015, 97.61371418),
                 (95.34804850, 65.40118850), (71.51103637, 49.05089138)]
        for scale, (w, h) in enumerate(sizes, 1):
            with self.subTest(scale=scale):
                doc = new_frame(scale)
                m = doc.modelspace()
                self.assertEqual(doc.units, 4)
                self.assertEqual(Counter(e.dxftype() for e in m),
                                 dict(LINE=44, CIRCLE=2, LWPOLYLINE=8, MTEXT=58, HATCH=3))
                self.assertTrue(all(not doc.layers.get(e.dxf.layer).is_locked() for e in m))
                boxes = [e for e in m.query("LWPOLYLINE") if e.closed and len(e) == 4]
                self.assertEqual(len(boxes), 5)
                outer = max(boxes, key=lambda e: max(p[0] for p in e))
                self.assertAlmostEqual(max(p[0] for p in outer), w, 6)
                self.assertAlmostEqual(max(p[1] for p in outer), h, 6)
                labels = {e.plain_text().replace(" ", "") for e in m.query("MTEXT")}
                self.assertTrue({"三合利", "变更原因", "判定依据", "第三角投影法", "客户图号",
                                 "客户料号", "产品料号", "未注明允许公差（ISO2768-1-m）",
                                 "客户原图", "客户确认图", "日期", f"{scale}:1", "mm"} <= labels)
                for e in m.query("LINE"):
                    if e.dxf.start.y > 0.9*h:
                        self.assertTrue(e.dxf.start.x == e.dxf.end.x or e.dxf.start.y == e.dxf.end.y)

    def test_model_round_trip_and_edit(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/"check.dxf"
            doc = new_frame(3)
            doc.modelspace().query("MTEXT")[0].text = "编辑测试"
            doc.saveas(dest)
            copy = ezdxf.readfile(dest)
            self.assertEqual(signature(doc), signature(copy))
            self.assertNotIn("编辑测试", [e.plain_text() for e in new_frame(3).modelspace().query("MTEXT")])

    def test_invalid_scale_and_no_overwrite(self):
        for value in (0, 5, True, "1", 1.5):
            with self.assertRaises(ValueError):
                new_frame(value)
        with TemporaryDirectory() as tmp:
            occupied = Path(tmp)/"blank.dwg"
            occupied.write_bytes(b"original")
            with self.assertRaises(ValueError):
                export_frame(2, occupied, None)
            self.assertEqual(occupied.read_bytes(), b"original")
