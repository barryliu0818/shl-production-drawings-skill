"""模拟卡片，不含真实图号和受控工艺。"""
import sys
from pathlib import Path
from unittest import TestCase
from copy import deepcopy

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from production import parse, table
from unified import build

BASE=dict(control="TEST",part="SIM",rev="B",drawing="DEMO",product="D1",material="TEST",
          outer=10,length=9,radius=.2,coax=.15)
R=dict(BASE,family="short_rivet",head=2,shank=5.5,bore=3.8,depth=5.25,rim=.9,
       sphere=15,rating=7,hours=12,shear=7123)
S=dict(BASE,family="through12",head=6,length=16,d=7,pitch=.75,inner=4,inner_pitch=.65,
       shank=6.2,bore=3.45,tip=5.6,neck=2,depth=3,flats=6,mouth=6.3,throat=8,
       chamfer=.3,angle=35,rz=20,torque=15,exit=[4.6,0,.1])
P=dict(layout="paired_rivet",date="TEST",basis=["TEST","SIM","B","D1"],stock="TEST",coat="TEST",
       label="TEST",groups=[["复核",["测试"]]],edge=.3,roundness=None,
       form=dict(head=1.8,shank=5.4,outer=9.9,bore=3.9,depth=5.1,length=8.8),finish={})
D=dict(R,process=P,shared_basis="TEST",columns=[[9,"D1",8.8],[10,"D2",9.9]])


class ProductionTest(TestCase):
    def test_blind(self):
        for c in (R,S):
            self.assertIsNone(parse(c).form)
            m=build(c)[0].modelspace()
            self.assertGreaterEqual(len(m.query("DIMENSION")),7)
            self.assertFalse(m.query('*[layer=="成型轮廓"]'))

    def test_two_stages(self):
        sheet,n=build(D)
        self.assertEqual(n,2)
        m=sheet.modelspace()
        self.assertTrue(m.query('*[layer=="成型轮廓"]'))
        self.assertEqual(len(m.query("DIMENSION")),14)
        self.assertEqual(table(parse(D))["rows"][2],["成型长度L1","8.8","9.9"])

    def test_shared_invalid(self):
        for extra in (dict(shared_basis=None),dict(columns=[[9,"D1",9],[10,"D2",8]]),
                      dict(columns=[[9,"D1",8.8],[11,"D1",10.7]]),dict(process=None),
                      dict(control="A"),dict(rev="C"),dict(part="OTHER"),dict(product="D2")):
            with self.assertRaises(ValueError):
                parse(dict(D,**extra))

    def test_missing_process(self):
        d=deepcopy(D)
        del d["process"]["form"]["depth"]
        with self.assertRaises(ValueError):
            parse(d)

    def test_invalid_geometry(self):
        for extra in (dict(exit=8),dict(depth=6),dict(x=45),dict(angle=99)):
            with self.assertRaises(ValueError):
                parse(dict(S,**extra))

    def test_controlled_thread(self):
        process=dict(P,layout="paired",roundness=.04,edge=.3,
                     details=dict(name="DEMO",step=.18,upper=.2,draft=3,edge=.1,gauge=True,
                                  bore_coax=.18,angle_tol=6),
                     form=dict(head=5.9,length=15.8,outer=9.95,flats=6.1,depth=3,
                               tip=5.5,shank=4.3,d=6.5,neck=2,mouth=6.4,bore=3.5,exit=4.2),
                     finish=dict(flats=6.05,neck=1.1,depth=3,bore=3.5,d=7))
        doc,n=build(dict(S,process=process))
        dims=doc.modelspace().query("DIMENSION")
        self.assertTrue(any(abs(d.override().get("dimlfac",1)-n/6)<1e-7 for d in dims))
        del process["details"]
        with self.assertRaises(ValueError):
            parse(dict(S,process=process))
