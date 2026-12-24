"""按规格核对实长模型、原生尺寸、外六角或内六角理论跨角。只读。"""
import math
import re
import json
import argparse
from pathlib import Path
import ezdxf

def finite(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("必须输入有限数值")
    return float(value)

def check(doc, plan):
    if doc.units != 4:
        raise ValueError("需要毫米制图纸")
    model = doc.modelspace()
    issues = []
    dims = list(model.query("DIMENSION"))
    texts = [t.plain_text().strip() for t in model.query("TEXT MTEXT")]
    if not plan.get("measures"):
        raise ValueError("至少核对一条尺寸")
    for value in plan.get("cells", []):
        if texts.count(value) != 1:
            issues.append(f"表格文字缺失或重复 {value}")
    # Check insertion points only when the style and table support this convention.
    for col in plan.get("columns", []):
        x0,y0,x1,y1 = map(finite, col["rect"])
        if x0 >= x1 or y0 >= y1 or not col["rows"]:
            raise ValueError("请检查列边界与行数")
        cells = [(float(t.dxf.insert.y),t.plain_text().strip())
                 for t in model.query("TEXT MTEXT")
                 if x0 < t.dxf.insert.x < x1 and y0 < t.dxf.insert.y < y1]
        if [s for _,s in sorted(cells,reverse=True)] != col["rows"]:
            issues.append(f"表格列内容或顺序不符 {x0:g}～{x1:g}")
    measured = {}
    seen = set()
    for row in plan["measures"]:
        key = row["key"]
        if key in seen:
            raise ValueError("重复检查项")
        seen.add(key)
        found = [d for d in dims if re.search(row["match"], d.dxf.text or "<>")]
        count = row.get("count", 1)
        if type(count) is not int or count < 1:
            raise ValueError("次数须为正整数")
        if len(found) != count:
            issues.append(f"{key} 匹配 {len(found)} 条，预期 {count} 条")
            continue
        values = []
        for d in found:
            attrs = d.override()
            factor = finite(attrs.get("dimlfac", 1))
            if d.dimtype not in (0, 1) or factor <= 0 or attrs.get("dimlim", 0):
                issues.append(f"{key} 标注类型或倍率须人工复核")
                continue
            if "<>" not in (d.dxf.text or "<>"):
                issues.append(f"{key} 数值被固定文字覆盖")
            value = finite(d.get_measurement()) * factor
            values.append(value)
            if abs(value - finite(row["value"])) > 1e-5:
                issues.append(f"{key} 实测 {value:g} 不符")
            if "limits" in row:
                lo, hi = map(finite, row["limits"])
                if lo > hi:
                    raise ValueError("下限大于上限")
                if not attrs.get("dimtol", 0):
                    issues.append(f"{key} 缺少公差属性")
                else:
                    limits = value - attrs.get("dimtm", 0), value + attrs.get("dimtp", 0)
                    if abs(limits[0]-lo)>1e-5 or abs(limits[1]-hi)>1e-5:
                        issues.append(f"{key} 实际极限 {limits} 不符")
            if "corner_min" in row and 2*value/math.sqrt(3) + 1e-5 < finite(row["corner_min"]):
                issues.append(f"{key} 理论跨角不足")
        if len(values) == 1 and count == 1:
            measured[key] = values[0]
    for eq in plan.get("equations", []):
        terms = eq["terms"]
        if not terms:
            raise ValueError("空尺寸链")
        if not set(terms).issubset(measured):
            issues.append("尺寸链缺少唯一实测值")
            continue
        actual = math.fsum(finite(v)*measured[k] for k,v in terms.items())
        if abs(actual-finite(eq.get("result", 0))) > 1e-5:
            issues.append(f"尺寸链不闭合，实测 {actual:g}")
    return issues

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    errors = check(ezdxf.readfile(args.source),json.loads(args.plan.read_text(encoding="utf-8-sig")))
    print(json.dumps(errors,ensure_ascii=False))
    raise SystemExit(int(bool(errors)))
