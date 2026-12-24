"""Read-only checks for selected model-space dimensions on a millimetre drawing."""
import argparse
import json
import math
from pathlib import Path
import re
import ezdxf


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("需要有限数值")
    return value


def audit(doc, plan):
    if doc.units != 4:
        raise ValueError("图纸单位必须为毫米")
    if not isinstance(plan, list) or not plan:
        raise ValueError("核对表不能为空")
    dims = list(doc.modelspace().query("DIMENSION"))
    issues = []
    for i, row in enumerate(plan, 1):
        pattern = row["match"]
        if not isinstance(pattern, str) or not pattern.strip():
            raise ValueError("匹配条件不能为空")
        expected = number(row["value"])
        tolerance = "lower" in row or "upper" in row
        if tolerance:
            if not {"lower","upper"} <= row.keys():
                raise ValueError("上下偏差必须同时给出")
            low, high = number(row["lower"]), number(row["upper"])
            if low > high:
                raise ValueError("下偏差不得大于上偏差")
        matches = [e for e in dims if re.search(pattern, e.dxf.get("text", "") or "<>")]
        if len(matches) != 1:
            issues.append([i, "匹配数量", len(matches)])
            continue
        e = matches[0]
        props = e.override()
        factor = props.get("dimlfac", 1)
        if e.dimtype not in (0, 1) or factor <= 0 or props.get("dimlim", 0):
            issues.append([i, "需人工复核类型或比例"])
            continue
        text = e.dxf.get("text", "")
        if text and "<>" not in text:
            issues.append([i, "固定文字或隐藏数值"])
        actual = float(e.get_measurement()) * factor
        if not math.isclose(actual, expected, abs_tol=1e-5, rel_tol=0):
            issues.append([i, "实测值不符", actual])
        if tolerance:
            if not props.get("dimtol", 0):
                issues.append([i, "缺少原生公差"])
                continue
            limits = (-props.get("dimtm", 0), props.get("dimtp", 0))
            if any(not math.isclose(a, b, abs_tol=1e-8, rel_tol=0)
                   for a, b in zip(limits, (low, high))):
                issues.append([i, "上下偏差不符", *limits])
    return issues


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("drawing", type=Path)
    cli.add_argument("plan", type=Path)
    args = cli.parse_args()
    if args.drawing.suffix.lower() != ".dxf":
        cli.error("请提供回读的 DXF 工作副本")
    rows = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    result = audit(ezdxf.readfile(args.drawing), rows)
    print(json.dumps({"checked": len(rows), "issues": result}, ensure_ascii=False))
    raise SystemExit(int(bool(result)))
