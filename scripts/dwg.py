"""Convert one local, model-space drawing and check the round trip before release to staging."""
from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
import argparse
import datetime
import hashlib
import json
import shutil
import subprocess

import ezdxf


def require(ok, message):
    if not ok:
        raise ValueError(message)


def point(v):
    return tuple(round(float(x), 5) for x in v)


def inspect(path):
    doc = ezdxf.readfile(path)
    audit = doc.audit()
    require(not audit.errors and not audit.fixes, f"{path.name} needs audit/repair")
    require(doc.units == 4, "Expected mm")
    model = doc.modelspace()
    require(not model.query("IMAGE OLE2FRAME PDFUNDERLAY DGNUNDERLAY DWFUNDERLAY INSERT"),
            "Expected editable independent model entities, no references or block inserts")
    require(all(not doc.layers.get(e.dxf.layer).is_locked() for e in model), "Locked layer")
    require(len(model.query("DIMENSION")) and len(model.query("TEXT MTEXT")), "Missing annotations")
    dims = []
    angular = []
    for e in model.query("DIMENSION"):
        require(e.dimtype in (0, 1, 5), "Extend the comparison for this dimension type before use")
        if e.dimtype == 5:
            angular.append((e.dxf.text, point(e.dxf.defpoint), point(e.dxf.defpoint4),
                            point(e.dxf.defpoint2), point(e.dxf.defpoint3)))
        block = e.get_geometry_block()
        require(block is not None, "Missing dimension geometry")
        dims.append((e.dxf.layer, e.dxf.text,
                     round(e.get_measurement() * e.override().get("dimlfac", 1), 5),
                     point(e.dxf.defpoint2), point(e.dxf.defpoint3),
                     tuple(t.plain_text() for t in block.query("TEXT MTEXT"))))
    return dict(entities=Counter((e.dxftype(), e.dxf.layer) for e in model),
                texts=sorted((t.plain_text(), t.dxf.layer, point(t.dxf.insert))
                             for t in model.query("TEXT MTEXT")),
                dimensions=sorted(dims), angular=sorted(angular),
                lines=sorted((e.dxf.layer, point(e.dxf.start), point(e.dxf.end))
                             for e in model.query("LINE")),
                outlines=sorted((e.dxf.layer, e.closed, tuple(map(point, e.get_points("xyb"))))
                                for e in model.query("LWPOLYLINE")),
                circles=sorted((e.dxf.layer, point(e.dxf.center), round(e.dxf.radius, 5))
                               for e in model.query("CIRCLE")),
                arcs=sorted((e.dxf.layer, point(e.dxf.center),
                             point((e.dxf.radius, e.dxf.start_angle, e.dxf.end_angle)))
                            for e in model.query("ARC")),
                viewports=sorted(point((v.dxf.height, v.dxf.view_height))
                                 for v in doc.layout().query("VIEWPORT") if v.dxf.id > 1))


def verify(source, dwg, back):
    raw = dwg.read_bytes()
    require(raw[:6] == b"AC1032", "Expected AC1032 DWG")
    a, b = inspect(source), inspect(back)
    changed = [k for k in a if a[k] != b[k]]
    require(not changed, f"{dwg.name} changed: {changed}")
    return dict(file=dwg.name, sha256=hashlib.sha256(raw).hexdigest(),
                dimensions=len(b["dimensions"]), entities=sum(b["entities"].values()),
                checked_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())


def convert(exe, source, output, record):
    require(exe.is_file() and source.is_file() and source.suffix.lower() == ".dxf", "Check input")
    require(output.suffix.lower() == ".dwg" and record.suffix.lower() == ".json", "Check output")
    require(not output.exists() and not record.exists(), "Choose new staging and record paths")
    require(output.resolve().parent != record.resolve().parent, "Keep records outside delivery")
    with TemporaryDirectory() as tmp:
        original, binary, back = [Path(tmp) / name for name in ("original", "binary", "back")]
        for p in original, binary, back:
            p.mkdir()
        shutil.copyfile(source, original / "part.dxf")
        for src, dst, fmt, mask in [(original, binary, "DWG", "*.DXF"), (binary, back, "DXF", "*.DWG")]:
            subprocess.run([str(exe.resolve()), str(src), str(dst), "ACAD2018", fmt, "0", "1", mask],
                           timeout=180, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        result = verify(original / "part.dxf", binary / "part.dwg", back / "part.dxf")
        result["file"] = output.name
        for p in output, record:
            p.parent.mkdir(parents=True, exist_ok=True)
        with record.open("x", encoding="utf-8") as log:
            with output.open("xb") as dest:
                dest.write((binary / "part.dwg").read_bytes())
            require(hashlib.sha256(output.read_bytes()).hexdigest() == result["sha256"], "Copy mismatch")
            json.dump(result, log, ensure_ascii=False, indent=2)
        return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("converter", "input_dxf", "output_dwg", "record_json"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    print(convert(args.converter, args.input_dxf, args.output_dwg, args.record_json))
