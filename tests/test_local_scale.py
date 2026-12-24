import sys
import unittest
from pathlib import Path
import ezdxf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from local_scale import rank, verify


class PaperFit(unittest.TestCase):
    def test_space_for_annotations_and_balanced_margins(self):
        rows = rank((48,18),(164,90),(14,12,13,10),["3:1","2:1","3:2","1:1"])
        self.assertEqual([r[0] for r in rows], ["2:1","3:2","1:1"])
        self.assertEqual(rows[0][1:], (.75,123,58,34.5,28))
        self.assertEqual(rank((48,18),(164,90),(14,12,13,10),["3:1"],previous="3:1"), [])

    def test_smallest_not_always_best_and_no_usable_ratio(self):
        args = ((20,30),(140,100),(5,5,5,5),["3:1","2:1","1:1"])
        self.assertEqual(rank(*args)[0][0],"2:1")
        self.assertEqual(rank(*args,previous="2:1")[0][0],"1:1")
        self.assertEqual(rank((15,15),(10,10),(1,1,1,1),["1:1"]),[])
        with self.assertRaises(ValueError):
            rank(*args,target=float("nan"))

    def doc(self, value=20, tol=.1, factor=1, text="<>", label="2:1"):
        doc=ezdxf.new("R2018",setup=True,units=4)
        doc.layout().add_viewport(center=(60,30),size=(100,50),view_center_point=(20,0),view_height=25)
        m=doc.modelspace()
        m.add_text(label)
        d=m.add_linear_dim(base=(0,10),p1=(0,0),p2=(value,0),text=text)
        d["dimtol"]=1
        d["dimtp"]=tol
        d["dimtm"]=.05
        d["dimlfac"]=factor
        d.render()
        return doc

    def test_measurement_and_detail_factor(self):
        self.assertEqual(verify(self.doc(),self.doc(40,factor=.5),"2:1"),1)
        for change in [dict(value=21),dict(tol=.2),dict(text="20"),dict(label="1:1")]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                verify(self.doc(),self.doc(**change),"2:1")

    def test_scale_is_not_just_text(self):
        with self.assertRaises(ValueError):
            verify(self.doc(),self.doc(label="1:1"),"1:1")


if __name__=="__main__":
    unittest.main()
