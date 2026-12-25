"""合成参数回归。实际图号、检验参数和客户原件只留在独立工作目录。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from unified import build

BASE = dict(drawing="SIM", rev="TEST", part="-", material="DEMO", finish=None)
BUSH = dict(BASE, family="sleeve", length=13, outer=[33, -.05, .08], inner=25, bore=28,
            depth=[10, 0, .15], lead=[.2, .35], angle=17, chamfer=.25, ry=8, hrb=51,
            general=.12, degrees=2, safety=False, deburr=True)
LAND = dict(BUSH, family="collar", flange=36, land=11, relief=.4)
HEX = dict(BASE, family="socket", d=5, pitch=.8, outer=8, length=13, flats=4, depth=2,
           total=18, radius=.55, point=False, appearance=False)
LONG = dict(BASE, family="long_socket", outer=11, head=7, d=7, pitch=1, flats=5,
            length=[80, -.2, .4], thread=[17, -.6, 0], grade=9.8, hours=36, ra=1.6,
            edges=[.1, .2], envelope=False, drawing_std=None, general_limits=None,
            limits=None, stock_limits=None, rim_round=True, inner_circle=True)
TAP = dict(BASE, family="tap", outer=7, d=5, pitch=1.1, head=3, depth=2, minimum=True,
           length=17, root=3.6, tail=2.1, mouth=45, bevel=22, torque=4, hours=12, rating=7,
           rohs=False, flats=[3.5, .01, .05])
FLUSH = dict(BASE, family="flush", outer=9, d=5, pitch=.8, flats=3, length=9, total=12,
             depth=1.6, rim=.8, radius=.2, mouth=3.5, torque=12, hours=90, grade=9.8)
PIN = dict(BASE, family="rivet", outer=8, length=32, total=34.8, shank=4, bore=2.8,
           depth=4, rim=.8, sphere=5, radius=.2, coax=.15, hours=16, rating=6, shear=4000)


class TestTurned(unittest.TestCase):
    def test_native(self):
        for card in (BUSH, LAND, HEX, LONG, TAP, FLUSH, PIN):
            with self.subTest(card["family"]):
                doc, scale = build(card)
                m = doc.modelspace()
                self.assertIn(scale, [1, 2, 3, 4])
                self.assertFalse(m.query("IMAGE INSERT PDFUNDERLAY OLE2FRAME"))
                self.assertTrue(m.query('MTEXT[layer=="技术要求"]'))
                self.assertFalse(doc.audit().errors)
                self.assertGreaterEqual(len(m.query("DIMENSION")), 5)
                for d in m.query("DIMENSION"):
                    self.assertIn("<>", d.dxf.text)
                    self.assertGreater(d.get_measurement(), 0)

    def test_projection(self):
        for card, expected in [(LAND, [25, 28, 33, 10, 13, 36, 11, .4]),
                               (LONG, [5, 11, 7, 17, 80, 7]), (TAP, [7, 3.5, 17, 2, 5, 3, 3.6, 2.1])]:
            doc, _ = build(card)
            self.assertEqual(expected, [round(d.get_measurement()*d.override().get("dimlfac", 1), 5)
                                        for d in doc.modelspace().query("DIMENSION")])

    def test_block_conflicts(self):
        for card in (dict(BUSH, bore=24), dict(BUSH, lead=[.2, 2.49]), dict(BUSH, depth=14),
                     dict(BUSH, angle=91), dict(LAND, flange=31), dict(LAND, relief=4),
                     dict(HEX, flats=7), dict(TAP, minimum=1), dict(TAP, root=5),
                     dict(LONG, limits=[]), dict(LONG, general_limits="GB-mK"), dict(LONG, thread=82),
                     dict(FLUSH, rim=.3), dict(PIN, bore=4), dict(BUSH, part="../a"),
                     dict(BUSH, drawing=None), dict(TAP, flats=[3,.05,.02]), dict(PIN, x=15)):
            with self.subTest(card), self.assertRaises(ValueError):
                build(card)

    def test_partial_thread(self):
        doc, _ = build(LONG)
        teeth = doc.modelspace().query('LWPOLYLINE[layer=="螺纹"]')
        self.assertEqual(len(teeth), 2)
        for tooth in teeth:
            xs = [x for x, y in tooth.get_points("xy")]
            self.assertAlmostEqual(xs[-1]-xs[0], 17)
            self.assertAlmostEqual(xs[3]-xs[1], 1)

    def test_letter_clearance(self):
        for dia in (36, 39, 42, 43, 46):
            doc, _ = build(dict(BUSH, outer=dia, bore=dia-5, inner=dia-8))
            m = doc.modelspace()
            tag = next(t for t in m.query('MTEXT[layer=="引线"]') if t.plain_text() == "B")
            line_y = m.query('DIMENSION')[2].dxf.defpoint2.y
            self.assertGreater(line_y-tag.dxf.insert.y, tag.dxf.char_height/2+.7)

    def test_distinct_stages(self):
        stage = dict(outer=[37, 0, .01], inner=[29.04, 0, .02], length=[12.95, 0, .08],
                     depth=[10.02, 0, .1], bore=[32, 0, .02], control="SIM-R", edge=.1, route="BAR_CNC_WASH")
        raw = dict(BUSH, outer=[37, 0, .05], inner=[29, 0, .1], bore=[32, 0, .04],
                   length=[13, -.1, .1], turning=stage)
        doc, _ = build(raw)
        m = doc.modelspace()
        self.assertTrue(m.query('CIRCLE[layer=="车削轮廓"]'))
        self.assertTrue(m.query('CIRCLE[layer=="成品轮廓"]'))
        dims = [round(e.get_measurement(), 4) for e in m.query("DIMENSION")]
        self.assertEqual(dims, [29.04, 32, 37, 10.02, 12.95, 29, 32, 37, 10, 13])
        with self.assertRaises(ValueError):
            build(dict(raw, turning=dict(stage, inner=[29.09, 0, .03])))

    def test_no_order_inference(self):
        self.assertNotIn("雾黑", str([t.plain_text() for t in build(LONG)[0].modelspace().query("MTEXT")]))
        with self.assertRaises(ValueError):
            build(dict(LONG, review={"control": "SIM-R", "finish": "MATTE_ED"}))

    def test_small_flats(self):
        doc, _ = build(dict(FLUSH, flats=[2.4, 0, .12]))
        m = doc.modelspace()
        title = next(e for e in m.query('MTEXT[layer=="视图名称"]') if e.plain_text()=="端视图")
        label = m.query("DIMENSION")[1]
        self.assertGreater(label.dxf.text_midpoint.y-title.dxf.insert.y, title.dxf.char_height*2)
        self.assertLess(label.dxf.text_midpoint.x, label.dxf.defpoint2.x)
