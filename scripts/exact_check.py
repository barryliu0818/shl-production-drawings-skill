"""在两端分别用 AutoCAD 检查可信的工作副本。基准文件只在内部保存。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import ezdxf

import appearance
from company_frame import DATA


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sections(raw):
    """不舍入坐标。保留图元顺序、样式、图层、尺寸显示块及扩展属性。"""
    rows = raw.splitlines()
    if len(rows) % 2 or rows[-2:] not in ([b"  0", b"EOF"], [b"0", b"EOF"]):
        raise ValueError("DXF 未完整回读")
    parts = {}
    name = None
    kind = None
    timing = {b"$TDUPDATE", b"$TDUUPDATE", b"$TDINDWG", b"$TDUSRTIMER"}
    for i in range(0, len(rows)-2, 2):
        code, value = int(rows[i]), rows[i+1]
        if code == 0 and value == b"SECTION":
            if name or int(rows[i+2]) != 2:
                raise ValueError("DXF 分区无效")
            name = rows[i+3].decode("ascii")
            if name in parts:
                raise ValueError("DXF 分区重复")
            parts[name] = []
        if name is None:
            raise ValueError("DXF 存在分区外数据")
        if code == 0:
            kind = value
        if name == "HEADER" and i >= 2 and int(rows[i-2]) == 9:
            field = rows[i-1]
            if ((field in timing and code == 40)
                    or (field in (b"$VERSIONGUID", b"$FINGERPRINTGUID") and code == 2)):
                value = b""
        if (name == "OBJECTS" and kind == b"DICTIONARYVAR" and code == 1
                and re.fullmatch(rb"\d+\.\d+\.\d+ @ \d{4}-\d\d-\d\dT[0-9:.+-]+", value)):
            value = value.split(b" @ ")[0]
        parts[name].append((code, value))
        if code == 0 and value == b"ENDSEC":
            name = None
    if name or not {"HEADER", "TABLES", "BLOCKS", "ENTITIES", "OBJECTS"} <= parts.keys():
        raise ValueError("缺少分区")
    if "CLASSES" in parts:
        groups = []
        for tag in parts["CLASSES"][2:-1]:
            if tag == (0, b"CLASS"):
                groups.append([])
            groups[-1].append(tag)
        parts["CLASSES"] = sorted(groups)
    return {k: digest(repr(v).encode("ascii")) for k, v in parts.items()}


def pixels(path):
    import numpy as np
    import pypdfium2 as pdf

    with pdf.PdfDocument(path) as pages:
        if len(pages) != 1:
            raise ValueError("校样须为单页")
        page = pages[0]
        image = page.render(scale=300/72).to_numpy().copy()
        if image.shape != (2480, 3509, 3):
            raise ValueError(f"校样纸幅不符 {image.shape}")
        if np.count_nonzero(image < 180) < 10000:
            raise ValueError("校样内容缺失")
        return digest(image.tobytes()), list(image.shape)


def capture(source, scale, oda, console, shared=None):
    """简体中文 A4 内置图框工作流，仅对可信 DWG 运行，原件保持只读。"""
    if not all(p.is_file() and p.is_absolute() for p in (oda, console)):
        raise ValueError("请指定已安装工具的绝对路径")
    if source.suffix.lower() != ".dwg" or source.read_bytes()[:6] != b"AC1032":
        raise ValueError("需要 AutoCAD 2018 格式的 DWG")
    width, height = json.loads(DATA.read_bytes())["sizes"][str(scale)]
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        src, back = work/"input", work/"back"
        src.mkdir()
        back.mkdir()
        sample = src/"test.dwg"
        shutil.copyfile(source, sample)
        binary = digest(sample.read_bytes())

        def run(args):
            subprocess.run(list(map(str, args)), cwd=work, check=True, timeout=120,
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        run([oda, src, back, "ACAD2018", "DXF", "0", "1", "*.DWG"])
        path = back/"test.dxf"
        doc = ezdxf.readfile(path)
        audit = doc.audit()
        if audit.errors or audit.fixes:
            raise ValueError("回读图需要修复")
        margin = 6/scale
        plot = ("_.TILEMODE\n1\n_.ZOOM\n_E\n_.-PLOT\n_Y\nModel\nDWG To PDF.pc3\n"
                "ISO full bleed A4 (297.00 x 210.00 毫米)\n_M\n_L\n_N\n_W\n"
                f"{-margin:.6f},{-margin:.6f}\n{width+margin:.6f},{height+margin:.6f}\n"
                "_F\n_C\n_Y\nmonochrome.ctb\n_Y\n_A\nproof.pdf\n_N\n_Y\n_.QUIT\n_N\n")
        script = work/"check.scr"
        script.write_text(appearance.SCRIPT.split("_.QUIT")[0]+plot, encoding="gbk")
        run([console, "/i", sample, "/s", script, "/l", "en-US"])
        sizes = [tuple(map(float, line.strip(" ()").split()))
                 for line in (work/"sizes.txt").read_text("ascii").splitlines() if "nil" not in line]
        issues = appearance.check(doc, scale, sizes, shared=shared)
        if issues:
            raise ValueError("成图检查未通过 " + "、".join(issues[:3]))
        raster, shape = pixels(work/"proof.pdf")
        return dict(protocol=1, scale=scale, dwg=binary, sections=sections(path.read_bytes()),
                    raster=raster, shape=shape, text=digest(repr(sorted(sizes)).encode("ascii")),
                    entities=len(doc.modelspace()), dimensions=len(doc.modelspace().query("DIMENSION")))


def compare(ref, actual):
    fields = {"protocol", "scale", "dwg", "raster", "shape", "sections", "text", "entities", "dimensions"}
    if any(set(record) != fields or record["protocol"] != 1 for record in (ref, actual)):
        raise ValueError("基准文件版本或字段不符")
    diff = [k for k in sorted(fields-{"dwg", "sections"}) if ref[k] != actual[k]]
    a, b = ref["sections"], actual["sections"]
    diff.extend(k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k))
    return {"图面与结构一致": not diff, "文件逐字节一致": ref["dwg"] == actual["dwg"], "差异": diff}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("drawing", type=Path)
    cli.add_argument("scale", type=int, choices=(1, 2, 3, 4, 6))
    cli.add_argument("--oda", type=Path, required=True)
    cli.add_argument("--console", type=Path, required=True)
    cli.add_argument("--shared", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--save", type=Path)
    mode.add_argument("--check", type=Path)
    cli.add_argument("--binary", action="store_true", help="另要求 DWG 文件字节一致")
    args = cli.parse_args()
    profile = capture(args.drawing, args.scale, args.oda, args.console,
                      json.loads(args.shared.read_bytes()) if args.shared else None)
    if args.save:
        with args.save.open("x", encoding="utf8") as stream:
            json.dump(profile, stream, indent=2)
    else:
        result = compare(json.loads(args.check.read_bytes()), profile)
        print(json.dumps(result, ensure_ascii=False))
        raise SystemExit(int(bool(result["差异"]) or (args.binary and not result["文件逐字节一致"])))

