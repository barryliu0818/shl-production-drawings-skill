import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from exact_check import compare, sections


def sample():
    fields = {"HEADER": "9\n$TDUPDATE\n40\n1.1\n9\n$LTSCALE\n40\n1.0\n",
              "TABLES": "0\nLAYER\n2\nA\n62\n7\n",
              "BLOCKS": "0\nMTEXT\n1\n<>\n",
              "ENTITIES": "0\nDIMENSION\n10\n1.00000\n1000\nDSTYLE\n1040\n0.0500\n",
              "OBJECTS": "0\nDICTIONARYVAR\n1\n100\n"}
    return ("".join("0\nSECTION\n2\n"+k+"\n"+v+"0\nENDSEC\n" for k, v in fields.items())
            + "0\nEOF\n").encode()


def profile():
    return dict(protocol=1, scale=1, dwg="file", raster="pixels", shape=[3, 3, 3],
                sections=sections(sample()), text="widths", entities=1, dimensions=1)


class ExactCheckTests(unittest.TestCase):
    def test_clock_and_binary_are_separate(self):
        a = profile()
        b = dict(a, dwg="resaved", sections=sections(sample().replace(b"1.1\n", b"2.1\n")))
        result = compare(a, b)
        self.assertTrue(result["图面与结构一致"])
        self.assertFalse(result["文件逐字节一致"])
        self.assertTrue(compare(a, a)["文件逐字节一致"])

    def test_hidden_changes(self):
        a = profile()
        for old, new, part in [(b"1.00000", b"1.0000001", "ENTITIES"),
                               (b"0.0500", b"0.0501", "ENTITIES"),
                               (b"<>", b"12", "BLOCKS"), (b"62\n7", b"62\n3", "TABLES"),
                               (b"1.0\n0\nENDSEC", b"1.2\n0\nENDSEC", "HEADER"),
                               (b"100\n0", b"101\n0", "OBJECTS")]:
            b = dict(a, sections=sections(sample().replace(old, new)))
            self.assertIn(part, compare(a, b)["差异"])

    def test_missing_evidence(self):
        with self.assertRaises(ValueError):
            sections(sample()[:-6])
        with self.assertRaises(ValueError):
            compare(profile(), {})
        a = profile()
        for k in ("raster", "shape", "text", "scale", "dimensions", "entities"):
            self.assertIn(k, compare(a, dict(a, **{k: None}))["差异"])

