"""Generate an editable, dimensioned profile study from explicit millimetre stations."""
from pathlib import Path
import argparse
import json
import math
import re
import ezdxf
from profiles import dashed, end_hex_radius, lobes, thread, tip_station


def validate(data):
    rows = data["views"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5:
        raise ValueError("Supply one to five operations")
    for row in rows:
        if not re.fullmatch(r"[A-Za-z0-9一-鿿 _-]{1,36}", row["stage"]):
            raise ValueError("Use a short stage identifier")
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
        if "lobes" in row:
            if socket is not None or len(row["lobes"]) != 3:
                raise ValueError("Choose one drive type")
            lobes(*row["lobes"])
        if "socket_depth" in row or "lobes" in row:
            span = row["lobes"][0] if "lobes" in row else end_hex_radius(socket or 0)
            if not 0 < span < min(segments[0][1:])/2:
                raise ValueError("Drive must fit inside the head")
            if not 0 < row.get("socket_depth", 0) < segments[0][0]:
                raise ValueError("Specify a depth inside the head")
        if "thread" in row:
            p = row["thread"]
            length, left, right = segments[-1]
            bearing = sum(s[0] for s in segments[:-1])
            end, _ = tip_station(bearing, length, p["tip"])
            if left != right or p["start"] < bearing or p["start"] < row.get("socket_depth", 0):
                raise ValueError("Keep the thread on an isolated cylindrical end")
            thread(p["start"], end, 0, right/2, p["pitch"], p["depth"])
    return rows


def build(data):
    rows = validate(data)
    doc = ezdxf.new("R2018", setup=True, units=4)
    model = doc.modelspace()
    doc.styles.add('DRAFT_CN', font='simsun.ttc')
    for layer, weight in (("PROFILE", 35), ("AXIS", 13), ("DIMS", 18), ("LABEL", 18), ("DRIVE", 18), ("THREAD", 18)):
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
        shoulders = outline[1:-1]
        if "thread" in row:
            p = row["thread"]
            end = x-p["tip"]
            radius = segments[-1][2]/2
            top, lines = thread(p["start"], end, 0, radius, p["pitch"], p["depth"])
            outline.pop()
            if p["start"] > outline[-1][0]:
                outline.append((p["start"], radius))
            outline.extend(top[1])
            outline.append((end, radius))
            if x > end:
                outline.append((x, radius))
            for (a, b), (c, d) in lines:
                model.add_line((a, y+b), (c, y+d), dxfattribs={"layer": "THREAD"})
        vertices = [(u, y+v) for u, v in outline] + [(u, y-v) for u, v in reversed(outline)]
        model.add_lwpolyline(vertices, close=True, dxfattribs=profile)
        for u, v in shoulders:
            if u != x and v == max(h for t, h in outline if t == u):
                inside = min(h for t, h in outline if t == u)
                model.add_line((u, y-inside), (u, y+inside), dxfattribs=profile)
        cx = -max_d/2-14
        model.add_circle((cx, y), segments[0][1]/2, dxfattribs=profile)
        if "socket_af" in row:
            radius = end_hex_radius(row["socket_af"])
            model.add_lwpolyline([(cx+radius*math.cos((k+0.5)*math.pi/3), y+radius*math.sin((k+0.5)*math.pi/3))
                                  for k in range(6)], close=True, dxfattribs=profile)
        drive = {"layer": "DRIVE"}
        if "lobes" in row:
            for a, b, r, start, stop in lobes(*row["lobes"]):
                model.add_arc((cx+a, y+b), r, start, stop, dxfattribs=drive)
        if "socket_depth" in row:
            depth = row["socket_depth"]
            half = row["socket_af"]/2 if "socket_af" in row else row["lobes"][1]
            path = [(0, y-half), (depth, y-half), (depth, y+half), (0, y+half)]
            for a, b in zip(path, path[1:]):
                for start, stop in dashed(a, b):
                    model.add_line(start, stop, dxfattribs=drive)
        axis = {"layer": "AXIS", "linetype": "CENTER"}
        model.add_line((cx-max_d/2-2, y), (x+2, y), dxfattribs=axis)
        model.add_line((cx, y-max_d/2-2), (cx, y+max_d/2+2), dxfattribs=axis)
        model.add_text(row["stage"] + " / 初稿", height=2.4, dxfattribs={"layer": "LABEL", "style": "DRAFT_CN"}).set_placement(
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
