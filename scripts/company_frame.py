"""三合利空白图框。只在新文件中生成可编辑的毫米制模型。"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import ezdxf
from ezdxf import zoom
from sheet_tools import explicit_font


DATA = Path(__file__).resolve().parents[1] / "references" / "company_frame.json"


def new_frame(scale):
    """Create one independent model. Keep the original frame extents for each scale."""
    if type(scale) is not int or scale not in (1, 2, 3, 4, 6):
        raise ValueError("请选择整数比例 1、2、3、4 或 6")
    source = json.loads(DATA.read_bytes())
    w, h = source["sizes"][str(scale)]
    k = w / source["sizes"]["1"][0]
    doc = ezdxf.new("R2018", units=4)
    doc.linetypes.add("CENTER", [50.8, 31.75, -6.35, 6.35, -6.35])
    doc.layers.add("图框", lineweight=20)
    doc.layers.add("中心线", color=1, linetype="CENTER", lineweight=9)
    doc.layers.add("公司标志", lineweight=18)
    for name, width in (("图框文字", 0.6), ("公司名称", 0.7)):
        doc.styles.add(name, font="simsun.ttc", dxfattribs={"width": width}).set_extended_font_data("SimSun")
    model = doc.modelspace()

    def point(p):
        return p[0] * k, p[1] * k

    for kind, layer, weight, color, pos, arg, *rest in source["entities"]:
        attrs = dict(layer=layer, lineweight=weight, color=color)
        if kind == "LINE":
            if layer == "中心线":
                attrs.update(linetype="CENTER", ltscale=0.03 * k)
            model.add_line(point(pos), point(arg), dxfattribs=attrs)
        elif kind == "LWPOLYLINE":
            model.add_lwpolyline([point(p) for p in pos], close=arg, dxfattribs=attrs)
        elif kind == "CIRCLE":
            model.add_circle(point(pos), arg * k, dxfattribs=attrs)
        elif kind == "MTEXT":
            width, text = rest
            style = "公司名称" if text.replace(" ", "") == "三合利" else "图框文字"
            attrs.update(style=style, insert=point(pos), char_height=arg*k, width=width*k)
            model.add_mtext(explicit_font(text.replace("{scale}", str(scale))), dxfattribs=attrs)
        else:
            raise ValueError("未识别的图框图元")

    # The original embedded badge is represented by one ring and three solid fills.
    badge = source["emblem"]
    x, y, right, top = badge["bounds"]
    center = point(((x+right)/2, (y+top)/2))
    unit = (right-x) * k / 206
    ring = model.add_lwpolyline([(center[0]-97*unit, center[1], 1),
                                 (center[0]+97*unit, center[1], 1)],
                                format="xyb", close=True,
                                dxfattribs={"layer": "公司标志", "const_width": 12*unit})
    ring.rgb = tuple(badge["ring"])
    for poly in badge["polygons"]:
        fill = model.add_hatch(dxfattribs={"layer": "公司标志"})
        fill.rgb = tuple(badge["bars"])
        fill.paths.add_polyline_path([(x*k+u*unit, y*k+v*unit) for u, v in poly], is_closed=True)
    zoom.window(model, (-0.025*w, -0.025*h), (1.025*w, 1.025*h))
    return doc


def signature(doc):
    model = doc.modelspace()
    labels = sorted((e.plain_text(), round(e.dxf.insert.x, 6), round(e.dxf.insert.y, 6),
                     round(e.dxf.char_height, 6)) for e in model.query("MTEXT"))
    counts = Counter((e.dxftype(), e.dxf.layer) for e in model)
    return doc.units, counts, labels


def export_frame(scale, output, oda):
    output = Path(output)
    if output.suffix.lower() != ".dwg" or output.exists() or output.is_symlink():
        raise ValueError("请指定新的 DWG 文件名")
    if not oda or not Path(oda).is_absolute() or not Path(oda).is_file():
        raise ValueError("请提供现有 ODA 转换器的绝对路径")
    doc = new_frame(scale)
    with TemporaryDirectory() as folder:
        src, binary, back = [Path(folder)/name for name in ("src", "dwg", "back")]
        for path in (src, binary, back):
            path.mkdir()
        doc.saveas(src/"frame.dxf")
        for a, b, fmt, mask in [(src, binary, "DWG", "*.DXF"), (binary, back, "DXF", "*.DWG")]:
            subprocess.run([str(oda), str(a), str(b), "ACAD2018", fmt, "0", "1", mask],
                           timeout=180, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        raw = (binary/"frame.dwg").read_bytes()
        check = ezdxf.readfile(back/"frame.dxf")
        audit = check.audit()
        if (not raw.startswith(b"AC1032") or audit.errors or audit.fixes
                or signature(doc) != signature(check)):
            raise ValueError("图框回读结果不一致，请检查转换器")
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            stream.write(raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale", type=int, choices=(1, 2, 3, 4, 6))
    parser.add_argument("output", type=Path)
    parser.add_argument("--oda", default=os.environ.get("ODA_FILE_CONVERTER"))
    args = parser.parse_args()
    export_frame(args.scale, args.output, args.oda)
