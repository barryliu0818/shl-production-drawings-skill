"""Generate an editable, dimensioned profile study from explicit millimetre stations."""
from pathlib import Path
import argparse
import json
import math
import re
import ezdxf


def validate(data):
    rows = data["views"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5:
        raise ValueError("Supply one to five operations")
    for row in rows:
        if not re.fullmatch(r"[A-Za-z0-9 _-]{1,36}", row["stage"]):
            raise ValueError("Use a short ASCII stage identifier")
        segments = row["segments"]
        if not 1 <= len(segments) <= 20:
            raise ValueError("Check segment count")
        for length, d1, d2 in segments:
            for value in (length, d1, d2):
                if type(value) not in (float, int) or not math.isfinite(value) or not 0 < value <= 2000:
                    raise ValueError("Need positive finite lengths and diameters, in mm")
        socket = row.get("socket_af")
        if socket is not None:
            if type(socket) not in (int, float) or not 0 < socket < segments[0][1]*math.cos(math.pi/6):
                raise ValueError("Hexagon cannot fit at the left end")
    return rows


def build(data):
    rows = validate(data)
    doc = ezdxf.new("R2018", setup=True, units=4)
    model = doc.modelspace()
    for layer, weight in (("PROFILE", 35), ("AXIS", 13), ("DIMS", 18), ("LABEL", 18)):
        doc.layers.add(layer, lineweight=weight)
    max_d = max(max(s[1:]) for r in rows for s in r["segments"])
    max_l = max(sum(s[0] for s in r["segments"]) for r in rows)
    space = max_d + 30
    for i, row in enumerate(rows):
        y = (len(rows)-1-i)*space
        segments = row["segments"]
        profile = {"layer": "PROFILE"}
        x = 0.
        outline = []
        for length, d1, d2 in segments:
            if not outline or outline[-1] != (x, d1/2):
                outline.append((x, d1/2))
            x += length
            outline.append((x, d2/2))
        vertices = [(u, y+v) for u, v in outline] + [(u, y-v) for u, v in reversed(outline)]
        model.add_lwpolyline(vertices, close=True, dxfattribs=profile)
        for u, v in outline[1:-1]:
            if u != x and v == max(h for t, h in outline if t == u):
                inside = min(h for t, h in outline if t == u)
                model.add_line((u, y-inside), (u, y+inside), dxfattribs=profile)
        cx = -max_d/2-14
        model.add_circle((cx, y), segments[0][1]/2, dxfattribs=profile)
        if "socket_af" in row:
            radius = row["socket_af"]/math.sqrt(3)
            model.add_lwpolyline([(cx+radius*math.cos(k*math.pi/3), y+radius*math.sin(k*math.pi/3))
                                  for k in range(6)], close=True, dxfattribs=profile)
        axis = {"layer": "AXIS", "linetype": "CENTER"}
        model.add_line((cx-max_d/2-2, y), (x+2, y), dxfattribs=axis)
        model.add_line((cx, y-max_d/2-2), (cx, y+max_d/2+2), dxfattribs=axis)
        model.add_text(row["stage"] + " / DRAFT", height=2.4, dxfattribs={"layer": "LABEL"}).set_placement(
            (cx-max_d/2, y+max_d/2+5))
        def linear(base, p1, p2, angle, text):
            model.add_linear_dim(base, p1, p2, angle=angle, text=text, dimstyle="EZDXF",
                                 override={"dimdec": 3, "dimtxt": 2, "dimasz": 1.5, "dimgap": 0.6,
                                           "dimscale": 1, "dimlfac": 1},
                                 dxfattribs={"layer": "DIMS"}).render()
        r0, r1 = segments[0][1]/2, segments[-1][2]/2
        linear((0, y-max_d/2-7), (0, y-r0), (x, y-r1), 0, "<>")
        linear((x+6, y), (x, y-r1), (x, y+r1), 90, "%%c<>")
        linear((-7, y), (0, y-r0), (0, y+r0), 90, "%%c<>")
    doc.set_modelspace_vport(height=max(len(rows)*space, (max_d+max_l+90)*0.85),
                             center=((max_l-max_d-14)/2, (len(rows)-1)*space/2))
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".dxf":
        parser.error("Use a scratch .dxf path")
    doc = build(json.loads(args.profile.read_text(encoding="utf-8-sig")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        doc.write(out)
