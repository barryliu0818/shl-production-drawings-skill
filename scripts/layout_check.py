"""Read-only checks on a DXF working copy. Rectangles use model-space mm."""
import argparse
import json
import math
import re
from pathlib import Path
from itertools import combinations
import ezdxf
from ezdxf import bbox


def overlap(a, b, gap=0.0):
    return min(a[2], b[2]) - max(a[0], b[0]) > -gap and min(a[3], b[3]) - max(a[1], b[1]) > -gap


def chain(parts, total, tol=1e-5):
    if not parts or not all(math.isfinite(n) for n in [*parts, total, tol]) or tol < 0:
        raise ValueError("Invalid chain")
    return abs(math.fsum(parts) - total) <= tol


def check(doc, plan):
    if doc.units != 4:
        raise ValueError("Expected millimetres")
    errors = []
    dims = []
    items = list(doc.modelspace())
    for ent in doc.modelspace().query("DIMENSION"):
        if ent.dimtype not in (0, 1):
            errors.append(f"需手工复核尺寸类型 {ent.dimtype}")
            continue
        v = float(ent.get_measurement()) * ent.override().get("dimlfac", 1)
        dims.append((ent.dxf.text, v))
        blk = ent.get_geometry_block()
        if blk is None:
            errors.append("标注缺少图形块")
        else:
            items.extend(list(blk))
    if not dims:
        errors.append("未找到线性尺寸")
    for check_item in plan.get("dimensions", []):
        pattern, expected = check_item
        vals = [v for name, v in dims if re.search(pattern, name)]
        if not vals or not all(math.isclose(v, expected, rel_tol=0, abs_tol=1e-4) for v in vals):
            errors.append(f"尺寸 {pattern} 期望 {expected}，实测 {vals}")
    for parts, total in plan.get("chains", []):
        if not chain(parts, total):
            errors.append(f"尺寸链未闭合 {parts} / {total}")
    for zone in plan.get("reserved", []):
        rect = zone["rect"]
        if rect[0] >= rect[2] or rect[1] >= rect[3]:
            raise ValueError("Invalid reserved rectangle")
        for e in items:
            if e.dxf.layer not in zone["layers"] or e.dxftype() == "DIMENSION":
                continue
            segments = list(e.virtual_entities()) if e.dxftype() == "LWPOLYLINE" else [e]
            for segment in segments:
                bb = bbox.extents([segment], fast=True)
                if bb.has_data and (bb.extmax.x > rect[0]+1e-5 and bb.extmin.x < rect[2]-1e-5
                                    and bb.extmax.y > rect[1]+1e-5 and bb.extmin.y < rect[3]-1e-5):
                    errors.append(f"{zone['name']} 与 {e.dxf.layer} {e.dxf.handle} 外框相交，复核")
                    break
    for (s, a), (t, b) in combinations(plan.get("labels", []), 2):
        if overlap(a, b, plan.get("gap", 0.0)):
            errors.append(f"标注净距不足 {s} / {t}")
    return errors


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("plan", type=Path)
    args = p.parse_args()
    issues = check(ezdxf.readfile(args.source), json.loads(args.plan.read_text(encoding="utf-8-sig")))
    for msg in issues:
        print(msg)
    raise SystemExit(int(bool(issues)))
