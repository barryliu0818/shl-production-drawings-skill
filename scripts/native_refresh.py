"""在新副本中让 AutoCAD 重建模型空间线性尺寸的显示块。只处理本次生成的可信图。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import subprocess

SCRIPT = """(setq picks (ssget "_X" '((0 . "DIMENSION")(410 . "Model"))) i 0 n 0)
(if picks (repeat (sslength picks) (setq en (ssname picks i) ed (entget en) i (1+ i)) (if (and (member (logand 7 (cdr (assoc 70 ed))) '(0 1)) (assoc 1 ed) (entmod (subst (cons 1 (cdr (assoc 1 ed))) (assoc 1 ed) ed)) (entupd en)) (setq n (1+ n)))))
_.REGEN
_.QSAVE
(setq fp (open "count.txt" "w"))
(write-line (itoa n) fp)
(close fp)
_.QUIT
_N
"""


def refresh(console, source, target, expected):
    """目标不能已存在。操作后仍须回读测量值、公差和打印画面。"""
    src, dst = Path(source).resolve(), Path(target).resolve()
    if type(expected) is not int or expected <= 0 or not src.is_file():
        raise ValueError("需要输入工作副本和线性尺寸数目")
    if src.suffix.lower() != ".dwg" or dst.suffix.lower() != ".dwg" or dst.exists():
        raise ValueError("需要源 DWG 和全新目标 DWG")
    with TemporaryDirectory(dir=dst.parent) as temp:
        root = Path(temp)
        probe = root/"part.dwg"
        shutil.copyfile(src, probe)
        script = root/"refresh.scr"
        script.write_text(SCRIPT, encoding="ascii")
        subprocess.run([str(Path(console).resolve()), "/i", str(probe), "/s", str(script),
                        "/l", "en-US"], cwd=root, timeout=120, check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if (not (root/"count.txt").exists() or int((root/"count.txt").read_text()) != expected
                or probe.read_bytes() == src.read_bytes()):
            raise ValueError("未完成全部尺寸重建和保存")
        with dst.open("xb") as out, probe.open("rb") as stream:
            shutil.copyfileobj(stream, out)


def compare(before, after):
    """回读两个 DXF。显式落点逐个核对，自动落点须看校样。单独报告图形块文字变化，不能据此跳过显示复核。"""
    import ezdxf
    import dwg

    def values(path):
        data = dwg.inspect(Path(path))
        blocks = data.pop("dimensions")
        data["定义点与测量值"] = sorted(row[:-1] for row in blocks)
        dims = ezdxf.readfile(path).modelspace().query("DIMENSION")
        attrs = ("dimlfac", "dimtol", "dimlim", "dimtp", "dimtm", "dimdec",
                 "dimtdec", "dimtfac", "dimzin", "dimtzin", "dimpost")
        records = []
        for d in dims:
            override = d.override()
            records.append((d.dxf.text, dwg.point(d.dxf.defpoint2), dwg.point(d.dxf.defpoint3),
                            round(d.dxf.angle % 360, 6),
                            dwg.point(d.dxf.text_midpoint) if d.dxf.dimtype & 128 else '自动',
                            tuple(override.get(key, override.dimstyle.dxf.dxf_default_value(key)) for key in attrs)))
        data["公差与落点"] = sorted(records, key=repr)
        return data, blocks

    a, x = values(before)
    b, y = values(after)
    return [name for name in a if a[name] != b[name]], x != y
