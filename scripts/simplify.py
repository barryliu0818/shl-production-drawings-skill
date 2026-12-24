"""Convert editable annotations and layer names to Simplified Chinese on a work copy."""
from opencc import OpenCC
from pathlib import Path
import argparse
import ezdxf

_convert = OpenCC("t2s").convert


def fields(doc):
    for entity in doc.entitydb.values():
        if not entity.is_alive:
            continue
        kind = entity.dxftype()
        if kind == "MTEXT":
            yield entity, "text"
        elif kind in ("TEXT", "DIMENSION", "ATTRIB", "ATTDEF"):
            yield entity.dxf, "text"
    for layer in doc.layers:
        yield layer.dxf, "name"


def pending(doc):
    return [getattr(o, key) for o, key in fields(doc)
            if getattr(o, key, None) and getattr(o, key) != _convert(getattr(o, key))]


def simplify(doc):
    names = [_convert(layer.dxf.name).casefold() for layer in doc.layers]
    if len(set(names)) != len(names):
        raise ValueError("图层转换后重名，请先处理")
    for layer in list(doc.layers):
        new = _convert(layer.dxf.name)
        if new != layer.dxf.name:
            layer.rename(new)
    for obj, key in fields(doc):
        old = getattr(obj, key, None)
        if old and key == "text" and _convert(old) != old:
            setattr(obj, key, _convert(old))
    if pending(doc):
        raise ValueError("存在未转换的文字")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".dxf":
        parser.error("仅在工作区操作 DXF")
    drawing = ezdxf.readfile(args.source)
    simplify(drawing)
    audit = drawing.audit()
    if audit.errors or audit.fixes:
        raise ValueError("请先核对图元")
    with args.output.open("x", encoding=drawing.output_encoding) as stream:
        drawing.write(stream)
