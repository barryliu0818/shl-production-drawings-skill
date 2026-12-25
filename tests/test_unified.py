"""纯合成小样，不含业务输入。"""
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import dwg
from part_card import unique, validate
from unified import build

BASE = dict(drawing="DEMO", material="TEST", finish=None, tensile=None)
RING = dict(BASE, family="ring", inner=[18, 0, .3], wire=[1.6, -.04, .04], gap=42,
            general=.12, part="MODEL", rev="X")
SCREW = dict(BASE, d=5, pitch=.8, fit="6g", length=[17, -.4, .4], outer=8,
             depth=1.7, head=3, shank=5, thread=14)
BUTTON = dict(SCREW, family="button", flats=3.5, radius=.5, grade=8.8, critical=False,
              hrc=[24, 31], mark="TEST", general=[[12, .3, 45]], chamfer=.2, clean=True,
              rev="X", part="DEMO")
WASHER = dict(SCREW, family="washer", drive="TEST", major=4, valley=2.8,
              tip=.32, flange=12, thick=1.2)
STUD = dict(BASE, family="stud", d=7, pitch=1, fit="6g", length=[160, -.4, .4],
            left=14, right=21, shank=6.7, key=["right", "length"], alt="TEST",
            hrb=[72, 80], salt=3, hours=48, pull=600, deburr=True, rev="S",
            finish="ORDER", options=["PLATE", "GREY"], first=2, general=[[200, .15, 30]],
            blank_pd=[6, 6.2], blank_od=[6.7, 6.8], final_pd=[6.1, 6.3], final_od=[6.8, 6.9])
NUT = dict(BASE, family="nut", d=10, pitch=1.5, fit="6H", length=22, outer=16, depth=5,
           flats=[10, .02, .06], corners=11.55, mouth=10.4, radius=.4, angle=110,
           perp=.1, rz=12, coat=[6, 0, 2], hand=[-.8, 0], equivalent=False,
           no_copper=True, deburr=True, small_r=False, standard="TEST", finish="EN")


def measures(doc):
    return [round(d.get_measurement()*d.override().get("dimlfac", 1), 5)
            for d in doc.modelspace().query("DIMENSION")]


class TestUnified(unittest.TestCase):
    def test_roundtrip_and_order(self):
        with TemporaryDirectory() as tmp:
            for card in (RING, BUTTON, NUT, WASHER, STUD):
                output = Path(tmp)/"part.dxf"
                doc, scale = build(card)
                doc.saveas(output)
                before = dwg.inspect(output)
                other, again = build(dict(reversed(list(card.items()))))
                other.saveas(output)
                self.assertEqual(scale, again)
                self.assertEqual(before, dwg.inspect(output))

    def test_angle_and_wire(self):
        doc, _ = build(RING)
        self.assertCountEqual(measures(doc), [18, 1.6, 42])
        self.assertEqual(len(doc.modelspace().query("ARC[layer=='成品轮廓']")), 2)

    def test_detail_and_pitch(self):
        doc, _ = build(BUTTON)
        self.assertEqual(measures(doc).count(1.7), 2)
        self.assertIn(14, measures(doc))
        profile = doc.modelspace().query("LWPOLYLINE[layer=='螺纹']")[0]
        self.assertAlmostEqual(profile[3][0]-profile[1][0], .8)

    def test_positive_lower(self):
        doc, _ = build(NUT)
        d = next(e for e in doc.modelspace().query("DIMENSION") if e.override().get("dimtol", 0))
        self.assertAlmostEqual(d.override().get("dimtm"), -.02)
        self.assertAlmostEqual(d.override().get("dimtp"), .06)

    def test_stud(self):
        doc, scale = build(STUD)
        self.assertEqual(scale, 1)
        self.assertCountEqual(measures(doc), [160, 14, 21, 6.7])
        self.assertEqual(sum("*" in d.dxf.text for d in doc.modelspace().query("DIMENSION")), 2)
        self.assertEqual(len(doc.modelspace().query("MTEXT[layer=='螺纹检验']")), 9)
        with self.assertRaises(ValueError):
            build(dict(STUD, left=150))
        with self.assertRaises(ValueError):
            build(dict(STUD, blank_pd=[6, 6.8]))

    def test_bad_parameters(self):
        for bad in (dict(BUTTON, scale=3), dict(NUT, fit="7g"), dict(NUT, radius=10),
                    dict(RING, gap=True), dict(RING, inner=[4, .1, -.1]), dict(RING, gap=0),
                    dict(BUTTON, pitch=None), dict(NUT, drawing="%<FIELD>"),
                    dict(BUTTON, thread=90), dict(RING, wire=float("nan")), dict(RING, family="other")):
            with self.assertRaises(ValueError):
                validate(bad)
        with self.assertRaises(ValueError):
            unique([("gap", 12), ("gap", 33)])
        with self.assertRaises(ValueError):
            build(dict(RING, inner=300))
