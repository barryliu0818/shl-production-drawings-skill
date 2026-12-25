"""可编辑的图面文字、工序资料和空白框净区检查。所有坐标均为模型毫米。"""
from math import hypot, isfinite
from unicodedata import east_asian_width
from ezdxf import bbox
from stage_layout import table_grid

SHARED = "共用参数表"

FONT = r"{\fSimSun|b0|i0|c134|p2;"
TABLE = "图面资料"
EXTRA = "工序资料"
CELLS = {
    "客户料号": (18.41, 55.68, 45.22, 62.86),
    "表面处理": (18.41, 48.50, 45.22, 55.68),
    "材料": (18.41, 41.33, 45.22, 48.50),
    "规格": (18.41, 34.15, 45.22, 41.33),
    "产品料号": (18.41, 26.97, 45.22, 34.15),
    "客户图号": (66.98, 10, 93.95, 18.48),
    "客户品名": (93.95, 10, 119.34, 18.48),
    "品名": (250.65, 18.48, 285.13, 26.97),
    "图号": (250.65, 10, 285.13, 18.48),
    "日期": (250.65, 0, 285.13, 10),
}


def explicit_font(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("文字为空")
    if any(c in text for c in "\\{}\r\n") or "%<" in text or "%%" in text:
        raise ValueError("仅接受单行文字，不接受图纸字段或格式控制码")
    return FONT + text + "}"


def factor(doc):
    edges = [p for p in doc.modelspace().query('LWPOLYLINE[layer=="图框"]')
             if p.closed and len(p) == 4]
    if not edges:
        raise ValueError("缺少内置图框")
    xmax = max(float(v[0]) for p in edges for v in p)
    return xmax / 285.13429135


def note(doc, x, y, text, height, layer="技术要求", center=False, width=0):
    if not all(isfinite(v) for v in (x, y, height, width)) or height <= 0 or width < 0:
        raise ValueError("文字坐标或大小无效")
    if not doc.layers.has_entry(layer):
        doc.layers.add(layer, lineweight=18)
    return doc.modelspace().add_mtext(explicit_font(text), dxfattribs={
        "insert": (x, y), "style": "图框文字", "layer": layer,
        "attachment_point": 5 if center else 4, "char_height": height, "width": width})


def cell(doc, rect, text, layer=TABLE):
    x0, y0, x1, y1 = rect
    k = factor(doc)
    width, height = x1-x0, y1-y0
    units = sum(1 if east_asian_width(c) in "WF" else .56 for c in text)
    size = min(2.8*k, height*.45, (width-1.6*k)/max(1, units*.9))
    if size < 1.75*k:
        raise ValueError("文字过长，请扩列或将详细内容移到说明区")
    return note(doc, (x0+x1)/2, (y0+y1)/2, text, size, layer, True, width-1.2*k)


def fill(doc, fields, stations=()):
    """只填有来源的字段。可选工序行按从上到下的顺序排列。"""
    if set(fields) - CELLS.keys() or len(stations) > 4:
        raise ValueError("未知栏位或工序表需独立排版")
    m = doc.modelspace()
    if any(e.dxf.layer in (TABLE, EXTRA) for e in m):
        raise ValueError("请从未填过的图框起稿")
    k = factor(doc)
    if any(e.dxf.layer == SHARED for e in m) and (stations or set(fields) & set(list(CELLS)[:5])):
        raise ValueError("共表已占用左下资料栏")
    for key, text in fields.items():
        cell(doc, tuple(k*v for v in CELLS[key]), text)
    if stations:
        if not doc.layers.has_entry(EXTRA):
            doc.layers.add(EXTRA, lineweight=20)
        for row, (label, value) in enumerate(reversed(stations)):
            a, b = (62.8587+row*7.18)*k, (62.8587+(row+1)*7.18)*k
            for x in (18.41*k, 45.22*k):
                m.add_line((x, a), (x, b), dxfattribs={"layer": EXTRA})
            m.add_line((0, b), (45.22*k, b), dxfattribs={"layer": EXTRA})
            cell(doc, (0, a, 18.41*k, b), label, EXTRA)
            cell(doc, (18.41*k, a, 45.22*k, b), value, EXTRA)
    return reserved(doc)


def shared_table(doc, rows, widths, height, *, confirmed=False, model_column=None, wide=False):
    """只在新建图框上替换五行资料栏。禁止与原资料或工序表重叠。"""
    width, _, _ = table_grid(rows, widths, height, confirmed=confirmed, model_column=model_column, wide=wide)
    m, k = doc.modelspace(), factor(doc)
    if any(e.dxf.layer in (TABLE, EXTRA, SHARED) for e in m):
        raise ValueError("请先排共表，再填右下标题")
    selected = []
    for e in m.query('*[layer=="图框"]'):
        kind = e.dxftype()
        if kind == "LINE":
            points = (e.dxf.start, e.dxf.end)
        elif kind == "LWPOLYLINE":
            points = e.get_points("xy")
        elif kind == "MTEXT":
            points = [e.dxf.insert]
        else:
            continue
        if (all(-.01 <= x[0]/k <= 46 and 26.8 <= x[1]/k <= 64 for x in points)
                and any(x[1]/k > 27.5 for x in points)):
            selected.append(e)
    if len(selected) != 12 or sum(e.dxftype() == "MTEXT" for e in selected) != 5:
        raise ValueError("资料栏版本不符")
    doc.layers.add(SHARED, lineweight=20)
    bottom = 26.97171098*k
    top = bottom+len(rows)*height*k
    rects = []
    for i, row in enumerate(rows):
        y = top-i*height*k
        m.add_line((0, y), (width*k, y), dxfattribs={"layer": SHARED})
        x = 0
        for j, value in enumerate(row):
            right = x+widths[j]*k
            rect = x, y-height*k, right, y
            cell(doc, rect, value, SHARED)
            rects.append(rect)
            if i == 0:
                m.add_line((right, top), (right, bottom), dxfattribs={"layer": SHARED})
            x = right
    for e in selected:
        m.delete_entity(e)
    return rects


def reserved(doc):
    k = factor(doc)
    top = max([62.8587*k] + [e.dxf.end.y for e in doc.modelspace().query('LINE[layer=="工序资料"]')])
    grid = doc.modelspace().query('LINE[layer=="共用参数表"]')
    if grid:
        return max(e.dxf.end.x for e in grid), max(e.dxf.start.y for e in grid)
    return 45.221*k, top


def inspect_labels(doc, measured, shared_cells=()):
    """实际宽高由 AutoCAD 重生成后读取，不依赖数据转换器的估算。"""
    issues = []
    k = factor(doc)
    m = doc.modelspace()
    fixed = [tuple(k*v for v in r) for r in CELLS.values()]
    seen = set()
    left, top = reserved(doc)
    for e in m:
        layer = e.dxf.layer
        if e.dxftype() in ("TEXT", "MTEXT"):
            if layer not in (TABLE, EXTRA, SHARED, "图框"):
                continue
            if e.dxftype() != "MTEXT" or not e.text.startswith(FONT):
                issues.append("中文栏位缺少显式宋体 " + e.dxf.handle)
                continue
            if layer == "图框":
                continue
            x, y, _ = e.dxf.insert
            rows = [(w, h) for u, v, w, h in measured if hypot(u-x, v-y) < .005*k]
            if layer == SHARED:
                rects = shared_cells
            elif layer == EXTRA:
                j = round((y/k-62.8587)/7.18-.5)
                a = (62.8587+j*7.18)*k
                rects = [(0, a, 18.41*k, a+7.18*k), (18.41*k, a, left, a+7.18*k)]
                if j < 0 or a+7.18*k > top+.001*k:
                    rects = []
            else:
                rects = fixed[5:] if shared_cells else fixed
            key = (round(x/k, 3), round(y/k, 3))
            if (key in seen or e.dxf.attachment_point != 5 or len(rows) != 1
                    or abs(e.get_rotation()) > .001):
                issues.append("表格文字重复、未居中或缺少实测值 " + e.dxf.handle)
            else:
                width, height = rows[0]
                if not any(hypot(x-(l+r)/2, y-(b+t)/2) <= .02*k
                           and 0 < width < r-l-.4*k and 0 < height < t-b-.4*k
                           for l, b, r, t in rects):
                    issues.append("表格文字越界或偏离格心 " + e.dxf.handle)
            seen.add(key)
        elif (layer not in ("图框", "中心线", "公司标志", EXTRA, SHARED, "变更", "变更记录")
              and e.dxftype() in ("LINE", "ARC", "CIRCLE", "LWPOLYLINE", "HATCH", "SOLID")):
            box = bbox.extents([e])
            if box.has_data and (box.extmin.y < 26.97*k or box.extmax.y > 185.801*k
                                 or (box.extmin.x < left and box.extmin.y < top)):
                issues.append("轮廓或引线侵入图框保留区 " + e.dxf.handle)
    return issues

def linear(doc, first, second, base, label="<>", *, vertical=False, deviations=None,
           decimals=2, position=None, enlargement=1, layer="标注线"):
    """按模型实长标注。deviations 为有符号下偏差、上偏差，局部图填相对主图放大倍数。"""
    if (label.count("<>") != 1 or not isfinite(enlargement) or enlargement <= 0
            or type(decimals) is not int or not 0 <= decimals <= 8):
        raise ValueError("检查尺寸占位符、局部比例或精度")
    if first[int(vertical)] == second[int(vertical)]:
        raise ValueError("尺寸投影长度为零")
    k = factor(doc)
    if layer not in doc.layers:
        doc.layers.add(layer, lineweight=18)
    if "数字" not in doc.styles:
        doc.styles.add("数字", font="arial.ttf", dxfattribs={"width": .8}).set_extended_font_data("Arial")
    opts = dict(dimtxt=2.25*k, dimasz=1.55*k, dimexo=.55*k, dimexe=1.05*k, dimtad=1,
                dimatfit=3, dimzin=8, dimdsep=46, dimscale=1, dimlfac=1/enlargement,
                dimtxsty="数字", dimtih=0, dimtoh=0, dimtmove=2, dimdec=decimals,
                dimgap=(1.65 if deviations is not None else .58)*k)
    if deviations is not None:
        low, high = deviations
        if (not isfinite(low) or not isfinite(high) or low > high
                or any(abs(v-round(v, decimals)) > 1e-10 for v in deviations)):
            raise ValueError("公差方向或小数位不符")
        opts.update(dimtol=1, dimtp=high, dimtm=-low, dimtdec=decimals,
                    dimtfac=.76, dimtolj=1, dimtzin=8)
    result = doc.modelspace().add_linear_dim(base, first, second, text=label,
                                             angle=90 if vertical else 0, dimstyle="Standard",
                                             override=opts, dxfattribs={"layer": layer})
    if position is not None:
        result.set_location(position, relative=False, leader=False)
    result.render()
    return result.dimension
