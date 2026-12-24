"""三合利模型空间图框与 AutoCAD 实测文字检查，仅对本次生成的可信工作件运行。"""
import argparse
from collections import Counter
import json
from math import hypot, isfinite
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import ezdxf
from ezdxf import bbox
from company_frame import DATA, new_frame
from sheet_tools import inspect_labels, reserved, shared_table, SHARED


def point(p):
    return (round(float(p[0]), 5), round(float(p[1]), 5))


def feature(e):
    a = e.dxf
    kind = e.dxftype()
    common = (kind, a.layer, a.lineweight, e.rgb if e.rgb is not None else a.color, a.linetype.lower())
    if kind == "LINE":
        return common + (point(a.start), point(a.end), round(a.ltscale, 5))
    if kind == "CIRCLE":
        return common + (point(a.center), round(a.radius, 5))
    if kind == "LWPOLYLINE":
        return common + (e.closed, round(a.const_width, 5),
                         tuple(tuple(round(float(x), 5) for x in p) for p in e.get_points("xyb")))
    if kind == "HATCH":
        paths = tuple(tuple(point(p) for p in getattr(path, "vertices", [])) for path in e.paths)
        return common + (a.solid_fill, paths)
    if kind == "MTEXT":
        return common + (point(a.insert), e.plain_text(), a.style, round(a.char_height, 5),
                         a.attachment_point, round(e.get_rotation() % 360, 5))
    return None


def check(doc, scale, measured, blank=False, shared=None):
    """Compare at the template origin. All drawing data stays local."""
    expected = new_frame(scale)
    ref = expected.modelspace()
    model = doc.modelspace()
    issues = []
    if doc.units != 4:
        issues.append("单位不是毫米")
    metrics = json.loads(DATA.with_name("frame_metrics.json").read_bytes())[str(scale)]
    pairs = list(zip(ref.query("MTEXT"), metrics, strict=True))
    cells = []
    if shared is not None:
        if blank:
            raise ValueError("空白框不可带共表")
        cells = shared_table(expected, **shared)
    elif any(e.dxf.layer == SHARED for e in model):
        issues.append("未提供本件共表依据")
    missing = Counter(map(feature, ref)) - Counter(map(feature, model))
    for kind, count in Counter(item[0] for item in missing.elements()).items():
        issues.append(f"图框或投影标志不符 {kind} × {count}")
    for name in ("图框", "公司标志", "中心线"):
        if not doc.layers.has_entry(name):
            issues.append("缺少图层 " + name)
            continue
        obj = doc.layers.get(name)
        ref_layer = expected.layers.get(name)
        if (obj.color != ref_layer.color or obj.dxf.lineweight != ref_layer.dxf.lineweight
                or obj.dxf.linetype.lower() != ref_layer.dxf.linetype.lower()
                or obj.is_locked() or obj.is_off() or obj.is_frozen() or not obj.dxf.plot):
            issues.append("图框图层设置差异 " + name)
    for name in ("图框文字", "公司名称"):
        if not doc.styles.has_entry(name):
            issues.append("缺少文字样式 " + name)
            continue
        style = doc.styles.get(name).dxf
        # AutoCAD 保存后可能将宋体集合名改写为字体名。仍需逐项核对实测宽高。
        family = doc.styles.get(name).get_extended_font_data()
        valid = (style.font.casefold() in ("simsun.ttc", "simsun.ttf")
                 and family == ("SimSun", False, False))
        if (not valid or
                abs(style.width - expected.styles.get(name).dxf.width) > 1e-6):
            issues.append("字体或宽度因子改变 " + name)
    for label, (width, height) in pairs:
        if not label.is_alive:
            continue
        pos = label.dxf.insert
        rows = [(w, h) for x, y, w, h in measured if hypot(x-pos.x, y-pos.y)*scale <= .005]
        if len(rows) != 1 or not all(isfinite(a) and abs(a-b)*scale <= .05
                                     for a, b in zip(rows[0], (width, height))):
            issues.append("文字位置、字宽或字高不符 " + label.plain_text())
    if any(e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "图框" and e.closed and len(e) == 4
           for e in model):
        issues.extend(inspect_labels(doc, measured, cells))
        table_x, table_y = reserved(doc)
    else:
        issues.append("图框不完整")
        return issues
    if blank:
        if len(model) != len(ref):
            issues.append("空白框有多余或缺失的对象")
        return issues

    dims = model.query("DIMENSION")
    if not dims:
        issues.append("缺少原生尺寸")
    for dim in dims:
        if dim.dimtype in (0, 1) and "<>" not in (dim.dxf.text or "<>"):
            issues.append("线性尺寸被固定文字覆盖 " + dim.dxf.handle)
    if not model.query("LINE ARC CIRCLE LWPOLYLINE SPLINE ELLIPSE").filter(
            lambda e: e.dxf.layer not in {"图框", "公司标志", "中心线", "0"}):
        issues.append("缺少独立分层的零件轮廓")
    for layer in {e.dxf.layer for e in model}:
        if doc.layers.has_entry(layer):
            obj = doc.layers.get(layer)
            if obj.is_locked() or obj.is_off() or obj.is_frozen():
                issues.append("不可见或锁定的图层 " + layer)
    if model.query("INSERT IMAGE OLE2FRAME PDFUNDERLAY"):
        issues.append("有需人工核查的整块或外部对象")
    sizes = json.loads(DATA.read_bytes())["sizes"]
    w, h = sizes[str(scale)]
    k = w / sizes["1"][0]
    for e in model:
        if e.dxftype() not in ("DIMENSION", "LEADER", "MULTILEADER", "TOLERANCE"):
            continue
        bb = bbox.extents([e])
        if not bb.has_data:
            issues.append("无法计算标注范围 " + e.dxf.handle)
            continue
        left, low = bb.extmin.x, bb.extmin.y
        if (left < 0 or bb.extmax.x > w or low < 26.97171*k or bb.extmax.y > 185.80050*k
                or (left < table_x and low < table_y)):
            issues.append("标注可能越界或压入资料栏 " + e.dxf.handle)
    return issues


# Fixed commands, no customer text or file paths interpolated into AutoLISP.
SCRIPT = """_.REGEN
(setq fp (open "sizes.txt" "w"))
(setq ss (ssget "_X" '((410 . "Model")(0 . "MTEXT"))) ix 0)
(repeat (sslength ss) (setq ed (entget (ssname ss ix)) ix (1+ ix) xy (cdr (assoc 10 ed))) (write-line (vl-princ-to-string (list (car xy) (cadr xy) (cdr (assoc 42 ed)) (cdr (assoc 43 ed)))) fp))
(close fp)
_.QUIT
_N
"""


def inspect(source, scale, oda, console, blank=False, shared=None):
    source = Path(source)
    if source.suffix.lower() != ".dwg" or not source.is_file():
        raise ValueError("需要已生成的 DWG 工作副本")
    for tool in (oda, console):
        if not tool or not Path(tool).is_absolute() or not Path(tool).is_file():
            raise ValueError("请提供现有转换器和 AutoCAD Core Console 的绝对路径")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        src, back = root/"input", root/"readback"
        src.mkdir()
        back.mkdir()
        shutil.copyfile(source, src/"test.dwg")
        (root/"probe.scr").write_text(SCRIPT, encoding="ascii")

        def run(cmd):
            subprocess.run(cmd, cwd=root, capture_output=True, timeout=120, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        run([str(oda), str(src), str(back), "ACAD2018", "DXF", "0", "1", "*.DWG"])
        doc = ezdxf.readfile(back/"test.dxf")
        shutil.copyfile(src/"test.dwg", root/"probe.dwg")
        run([str(console), "/i", str(root/"probe.dwg"), "/s", str(root/"probe.scr"), "/l", "en-US"])
        rows = []
        for line in (root/"sizes.txt").read_text(encoding="ascii").splitlines():
            values = line.strip(" ()").split()
            if len(values) == 4 and "nil" not in values:
                rows.append(tuple(map(float, values)))
        if len(rows) < 58:
            raise ValueError("AutoCAD 未返回完整的图框文字测量结果")
        return check(doc, scale, rows, blank, shared)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dwg", type=Path)
    cli.add_argument("scale", type=int, choices=(1, 2, 3, 4, 6))
    cli.add_argument("--oda", default=os.environ.get("ODA_FILE_CONVERTER"))
    cli.add_argument("--console", required=True)
    cli.add_argument("--frame-only", action="store_true", help="仅用于独立空白框")
    cli.add_argument("--shared", type=Path, help="经确认的共表参数，仅在本地使用")
    args = cli.parse_args()
    shared = json.loads(args.shared.read_bytes()) if args.shared else None
    issues = inspect(args.dwg, args.scale, args.oda, args.console, args.frame_only, shared)
    print(json.dumps({"检查差异": issues}, ensure_ascii=False))
    raise SystemExit(int(bool(issues)))
