"""纸面选比与重排复核。仅读取工作副本，不改图。"""
import argparse
from collections import Counter
from fractions import Fraction
from math import isclose, isfinite


def ratio(text):
    a, b = text.split(":")
    x, y = Fraction(a), Fraction(b)
    if min(x, y) <= 0:
        raise ValueError("比例必须为正数")
    return float(x / y)


def rank(model, slot, extra, scales, target=.75, previous=None):
    """按含标注的较大方向占比排序。预留量依次为左、下、右、上。"""
    w, h = model
    width, height = slot
    left, bottom, right, top = extra
    if (not all(isfinite(x) for x in (w,h,width,height,left,bottom,right,top,target))
            or min(w,h,width,height) <= 0 or min(extra) < 0 or not 0 < target < 1):
        raise ValueError("请检查模型、纸面净区、标注预留量和目标占比")
    limit = ratio(previous) if previous else float("inf")
    result = []
    for label in scales:
        s = ratio(label)
        if s >= limit:
            continue
        u, v = w*s + left + right, h*s + bottom + top
        fill = max(u/width, v/height)
        if fill >= 1:
            continue
        # 按整组外框居中，给出模型包围框左下角相对净区原点的位置。
        x, y = (width-u)/2 + left, (height-v)/2 + bottom
        result.append((label, fill, u, v, x, y))
    return sorted(result, key=lambda row: (abs(row[1]-target), row[1]))


def dimensions(doc):
    if doc.units != 4:
        raise ValueError("需要毫米制图纸")
    values = Counter()
    for d in doc.modelspace().query("DIMENSION"):
        attrs = d.override()
        text = d.dxf.text or "<>"
        factor = float(attrs.get("dimlfac", 1))
        if (d.dimtype not in (0, 1) or "<>" not in text or attrs.get("dimlim", 0)
                or not isfinite(factor) or factor <= 0):
            raise ValueError(f"请人工复核标注 {d.dxf.handle} 的类型、覆盖文字或倍率")
        value = d.get_measurement() * factor
        if not isfinite(value):
            raise ValueError("无效尺寸")
        tol = tuple(attrs.get(k, 0) for k in ("dimtol","dimtp","dimtm","dimdec","dimtdec"))
        values[(d.dxf.layer, text, round(value, 5), tol)] += 1
    if not values:
        raise ValueError("缺少模型空间原生线性尺寸")
    return values


def verify(before, after, label):
    """仅用于单主视口，比例文字单独成项的毫米制图纸。"""
    dims = dimensions(before)
    if dims != dimensions(after):
        raise ValueError("重排前后尺寸、标识、图层、数量、精度或公差不一致")
    layout = after.layout()
    views = [v for v in layout.query("VIEWPORT") if v.dxf.id > 1]
    if len(views) != 1 or views[0].dxf.view_height <= 0:
        raise ValueError("需人工确认主视口")
    view = views[0].dxf
    if not isclose(view.height/view.view_height, ratio(label), rel_tol=1e-6):
        raise ValueError("视口比例不符")
    labels = [t.plain_text().strip() for space in (after.modelspace(), layout)
              for t in space.query("TEXT MTEXT")]
    if labels.count(label) != 1:
        raise ValueError("比例文字缺失或重复，请检查标题栏")
    return sum(dims.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="cmd")
    p = sub.add_parser("plan")
    for name, count in (("model",2),("slot",2),("extra",4)):
        p.add_argument("--"+name, type=float, nargs=count, required=True)
    p.add_argument("--scales", nargs="+", required=True)
    p.add_argument("--previous")
    p.add_argument("--target", type=float, default=.75)
    p = sub.add_parser("verify")
    p.add_argument("before")
    p.add_argument("after")
    p.add_argument("scale")
    args = parser.parse_args()
    try:
        if args.cmd == "plan":
            rows = rank(args.model,args.slot,args.extra,args.scales,args.target,args.previous)
            if not rows:
                raise ValueError("无候选比例可用，请重新分配视图空间或扩大允许的比例范围")
            for label, fill, u, v, x, y in rows:
                print(f"{label}  占比 {fill:.1%}  含标注 {u:.2f}×{v:.2f} mm  模型左下角 ({x:.2f}, {y:.2f})")
        else:
            import ezdxf
            n = verify(ezdxf.readfile(args.before), ezdxf.readfile(args.after), args.scale)
            print(f"线性尺寸 {n} 项一致，比例文字与主视口符合 {args.scale}。仍需核对模型实长和图面。")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
