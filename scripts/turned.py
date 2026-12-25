"""车削件与内六角紧固件。输入只包含图纸事实，按模型毫米绘制。"""
import math
import re
from types import SimpleNamespace
from ezdxf.math import Vec2 as V
from part_card import require, number, interval
from stage_layout import hex_socket
from profiles import thread

FIELDS = {
    "rivet": "shank bore depth rim sphere radius total coax hours rating shear",
    "flush": "d pitch flats depth rim radius total mouth torque hours grade",
    "sleeve": "inner bore depth lead angle chamfer ry hrb general degrees safety deburr",
    "collar": "inner bore depth lead angle chamfer ry hrb general degrees safety deburr flange land relief",
    "socket": "d pitch depth flats radius total point appearance",
    "long_socket": "d pitch flats head thread hours grade ra edges general_limits drawing_std envelope rim_round inner_circle limits stock_limits",
    "tap": "d pitch flats head depth minimum root tail mouth bevel torque hours rating rohs",
}
NAMES = {"rivet": "半空心铆钉", "flush": "沉头内六角螺丝", "sleeve": "套筒", "collar": "带肩套筒", "socket": "平头内六角螺丝",
         "long_socket": "平头内六角螺丝", "tap": "内六角自攻调节螺丝"}
FINISH = {"BLUE": "蓝白锌", "ED": "黑锌加亮黑电泳", "RAW": "本色", "BLACK_ZN": "镀黑锌", "ZN": "镀锌", None: "待核"}
SIZES = "length outer inner bore depth flange land d flats total head thread root tail shank rim".split()


def f(v):
    return f"{v:.4f}".rstrip("0").rstrip(".")


def parse(raw):
    family = raw["family"]
    keys = ("family material finish drawing rev part length outer "+FIELDS[family]).split()
    raw = raw.copy()
    stage, review = raw.pop("turning", None), raw.pop("review", None)
    require(set(keys) == set(raw), "核对缺项或多余字段 "+str(sorted(set(raw)^set(keys))))
    vals, tol = {}, {}
    for key in keys:
        v = raw[key]
        if key in ("family", "material", "drawing", "part", "rev"):
            require(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9._+-]{1,24}", v), "核对代号 "+key)
        elif key == "finish":
            require((v is None or isinstance(v, str)) and v in FINISH, "表面处理超出范围")
        elif key in ("safety", "deburr", "point", "minimum", "rohs", "envelope", "appearance", "rim_round", "inner_circle"):
            require(type(v) is bool, "需确认 "+key)
        elif key == "drawing_std":
            require(v in (None, "ISO2768-mK"), "公差标准须另核")
        elif key == "stock_limits":
            if v is not None:
                require(isinstance(v, list) and len(v) == 4, "核对型材公差")
                v = [number(x, key) for x in v]
        elif key == "limits":
            if v is not None:
                require(isinstance(v, list) and len(v) == 7, "核对一般公差分区")
                for row, size in zip(v, (6, 5, 4, 6, 3, 3, 1)):
                    require(isinstance(row, list) and len(row) == size, "核对一般公差栏数")
                    for x in row:
                        number(x, key)
        elif key == "general_limits":
            require(v in (None, "GB-mK"), "一般公差表须另核")
        elif key in ("edges", "lead"):
            v = interval(v, key)
        else:
            if key in SIZES and isinstance(v, list):
                tol[key] = interval(v[1:], key, signed=True)
                v = v[0]
            v = number(v, key)
            require(v + tol.get(key, (0, 0))[0] > 0, "尺寸下限无效 "+key)
        vals[key] = v
    c = SimpleNamespace(**vals, tol=tol)
    def lo(key):
        return getattr(c, key)+tol.get(key, (0, 0))[0]
    def hi(key):
        return getattr(c, key)+tol.get(key, (0, 0))[1]
    if family in ("sleeve", "collar"):
        require(0 < c.angle < 90 and hi("inner") < lo("bore") and hi("depth") < lo("length"),
                "孔径阶差或台阶长度无效")
        require((lo("outer")-hi("bore"))/2 > c.lead[1]+c.chamfer
                and c.lead[1]/math.tan(math.radians(c.angle)) < lo("depth"), "导角与内孔相交")
        if family == "collar":
            require(lo("flange") > hi("outer") and hi("land") < lo("length")
                    and 2*c.relief < lo("land") and (lo("outer")-hi("bore"))/2 > c.relief, "退刀槽无效")
    elif family == "rivet":
        require(hi("bore") < lo("shank") and hi("shank") < lo("outer")
                and hi("depth") < lo("length") and 0 < c.total-c.length-c.rim < c.outer/2,
                "铆钉孔径、孔深或头部不成立")
    else:
        require(c.pitch < c.d/2 and hi("flats")*2/math.sqrt(3) < lo("outer")
                and hi("d") < lo("outer"), "螺纹或对边超界")
        if family == "socket":
            require(c.depth < c.total-c.length and 2*c.radius < c.total-c.length, "孔深与头高冲突")
        elif family == "flush":
            require(c.total > c.length+c.rim and 2*c.radius < c.rim
                    and hi("depth") < c.total-c.length and c.mouth < c.outer, "沉头或孔深冲突")
        elif family == "tap":
            require(hi("root") < lo("d") and hi("depth") < lo("head")
                    and hi("tail")+c.pitch < lo("length") and 0 < c.bevel < 90 and c.mouth == 45,
                    "自攻牙根、牙长或孔形冲突")
        else:
            require(not c.stock_limits or c.limits, "型材数据缺通用表")
            require(bool(c.limits) == bool(c.general_limits), "须成组录入公差表")
            require(not c.envelope or c.drawing_std, "包容要求缺标准")
            require(c.pitch <= lo("thread") and hi("thread") < lo("length") and c.thread/c.pitch >= 2, "牙长冲突")
    c.turning, c.review = None, review
    if stage is not None or review is not None:
        info = stage if stage is not None else review
        require(isinstance(info, dict) and isinstance(info.get("control"), str)
                and re.fullmatch(r"[A-Za-z0-9._+-]{1,22}", info["control"]), "缺工序版次")
    if stage is not None:
        dims = {"length", "inner", "outer", "depth", "bore"}
        require(family == "sleeve" and review is None and set(stage) == dims | {"control", "edge", "route"}
                and stage["route"] == "BAR_CNC_WASH", "仅支持直套筒的棒料数控车削和清洗")
        for key in dims:
            value = stage[key]
            require(isinstance(value, list) and len(value) == 3 and key in tol, "两道工序均需偏差")
            target = number(value[0], key)
            low, high = interval(value[1:], key, signed=True)
            require(lo(key)-1e-8 <= target+low and target+high <= hi(key)+1e-8, "车削极限超出成品范围 "+key)
        c.turning = parse(dict(raw, **{k: stage[k] for k in dims}))
        c.edge, c.control = number(stage["edge"], "edge"), stage["control"]
        require(max(c.outer, c.turning.outer) <= 43 and min(c.inner, c.turning.inner) >= 28
                and max(c.length, c.turning.length) <= 17 and c.outer-c.inner <= 9, "双排版式空间不足")
    if review is not None:
        if family == "long_socket":
            require(set(review) == {"control", "finish", "hours"} and review["finish"] == "MATTE_ED",
                    "核对订单和表处依据")
            number(review["hours"], "hours")
        else:
            require(set(review) == {"control", "flag"} and isinstance(review["flag"], str)
                    and review["flag"] in FLAGS, "复核项目无效")
    return c


FLAGS = {"TABLE": "共图对边及孔深公差待核", "STRENGTH": "强度等级、孔口及扭矩冲突",
         "BORE": "材质、孔同轴度及尾口待核", "TURN": "车削工序及原材待核"}


def scale(c):
    if c.family in ("sleeve", "collar"):
        possible = [1] if getattr(c, "flange", c.outer) <= 49 and c.length < 26 else []
    elif c.family == "rivet":
        possible = [n for n in (2, 1) if c.total*n <= 98 and c.outer*n <= 22]
    elif c.family == "long_socket":
        possible = [n for n in (3, 2, 1) if (c.head+c.length)*n < 116 and c.outer*n < 37]
    else:
        possible = [n for n in (4, 3, 2, 1) if n*getattr(c, "total", c.length+getattr(c, "head", 0)) < 104
                    and n*c.outer <= 48]
    require(possible, "版式不足")
    return possible[0]


def hatch(s, points):
    h = s.m.add_hatch(dxfattribs={"layer": "剖面线"})
    h.set_pattern_fill("ANSI31", angle=0, scale=.8*s.k)
    h.paths.add_polyline_path(points, is_closed=True)


def section(s, y, staged, upper=False):
    c, k = s.c, s.k
    a, o = s.p(84, y), s.p(166, y)
    length, r, ri, rb = c.length, c.outer/2, c.inner/2, c.bore/2
    rf = getattr(c, "flange", c.outer)/2
    step = length-c.depth
    lead = sum(c.lead)/2
    run = lead/math.tan(math.radians(c.angle))
    for rad in sorted({ri, rb, r, rf}):
        s.circle(o, rad)
    s.axis(o, rf)
    s.line(a-s.p(5, 0), a+V(length+5*k, 0), "轴线")
    def q(x, z):
        return a+V(x, z)
    for sign in (-1, 1):
        def t(x, z):
            return q(x, sign*z)
        points = [t(0, ri), t(step, ri), t(step, rb), t(length-c.chamfer, rb),
                  t(length, rb+c.chamfer), t(length, r-lead), t(length-run, r)]
        if c.family == "collar":
            x, g = length-c.land, c.relief
            pts = [t(x+2*g, r)]
            s.poly(points+pts)
            s.arc(t(x+g, r), g, 180 if sign > 0 else 0, 360 if sign > 0 else 180)
            end = [t(x, r), t(x, rf), t(0, rf), points[0]]
            s.poly(end)
            points.extend(t(x+g+g*math.cos(i*math.pi/18), r-g*math.sin(i*math.pi/18)) for i in range(19))
            points.extend(end[1:3])
        else:
            points.append(t(0, r))
            s.poly(points, close=True)
        hatch(s, points)
    s.dim("inner", q(0, -ri), q(0, ri), 71, True, "%%c<>")
    s.dim("bore", q(length-c.chamfer, -rb), q(length-c.chamfer, rb), 116, True, "%%c<>")
    s.dim("outer", q(length-run, -r), q(length-run, r), 128, True, "%%c<>")
    s.dim("depth", q(step, rb), q(length, rb+c.chamfer), y+30, pos=(117, y+34))
    s.dim("length", q(0, -rf), q(length, lead-r), y-35 if staged else 35,
          pos=(117, y-31 if staged else 39))
    if c.family == "collar":
        s.dim("flange", q(0, -rf), q(0, rf), 58, True, "%%c<>")
        s.dim("land", q(length-c.land, -rf), q(length, lead-r), 46, pos=(117, 50))
        s.leader(q(length-c.land+c.relief, c.relief-r), 79, 51, "R"+f(c.relief), -11)
    s.leader(q(length-c.chamfer/2, rb+c.chamfer/2), 104, y+10, "C"+f(c.chamfer), 8)
    if not staged or upper:
        # 将字顶留在外径尺寸界线下方，避免直径较大时界线穿过代号。
        by = min(y-24, y-r/k-5.8)
        s.leader(q(length-run/2, lead/2-r), 104, by, "B", 7)
        s.leader(q(0, ri), 79, min(y+11, y+ri/k-5.3), "A", -6)
    if not staged:
        s.title(24, y, "成品图")
        s.title(166, 43, "端视图")
    else:
        s.title(24, 130 if upper else 70, "车削图" if upper else "成品图")
    return lead, run


def sleeve(s):
    c = s.c
    staged = c.turning is not None
    if staged:
        from copy import copy
        station = copy(s)
        station.c = c.turning
        marker = len(s.m)
        section(station, 148, True, True)
        s.doc.layers.add("车削轮廓", lineweight=35)
        for item in list(s.m)[marker:]:
            if item.dxf.layer == "成品轮廓":
                item.dxf.layer = "车削轮廓"
    lead, run = section(s, 72 if staged else 78, staged)
    detail(s, lead, run)
    rows = ["材料  "+c.material, "表面  "+FINISH[c.finish], "硬度  HRB≥"+f(c.hrb),
            "粗糙度  Ry "+f(c.ry), "未注公差  ±"+f(c.general)+"   ±"+f(c.degrees)+"°"]
    if c.deburr:
        rows.append("各部不得有毛边")
    if c.safety:
        rows.append("重要保安部件")
    proof = ["客户版次  "+c.rev, "未注公差以客户图为准"]
    if staged:
        proof.extend(["工序依据  "+c.control, "棒料 → 数控车削 → 清洗",
                      "左端内外棱去料上限  "+f(c.edge), "工序稿待核，禁止投产"])
    else:
        proof.append("工序及内控待核")
    s.panel([("技术要求", rows), ("成品检验", ["孔口  C"+f(c.chamfer),
              "外缘导角  "+f(c.angle)+"°", "径向落差  "+"～".join(map(f, c.lead)),
              "深度从大孔端面量起"]), ("图纸依据", proof)])


def detail(s, lead, run):
    c = s.c
    mag = 5/s.scale
    staged = c.turning is not None
    places = (("A", 11, 154), ("B", 31, 99)) if staged else (("A", 55, 142), ("B", 153, 142))
    for label, x, y in places:
        b = s.p(x, y)
        def v(dx, dz):
            return b+V(dx*mag, dz*mag)
        wall = (c.outer-c.bore)/2
        if label == "B":
            pts = [v(-5, 0), v(-run, 0), v(0, lead), v(0, wall-c.chamfer),
                   v(-c.chamfer, wall), v(-5, wall)]
            s.poly(pts, "局部放大")
            hatch(s, pts)
            s.leader(v(-run/2, lead/2), x+5, y-9, f(c.angle)+"°"+("±"+f(c.degrees)+"°" if staged else ""), 16)
            s.leader(v(0, lead), x+5, y+4, "～".join(map(f, c.lead)), 20)
            s.leader(v(-c.chamfer/2, wall-c.chamfer/2), x+4, y+19, "C"+f(c.chamfer), 16)
        else:
            base = c.length-c.depth
            bottom = (getattr(c, "flange", c.outer)-c.outer)/2
            top = (c.outer-c.inner)/2
            stop = max(base+1.5, 5)
            pts = [v(0, -bottom)]
            if c.family == "collar":
                start, g = c.length-c.land, c.relief
                pts += [v(start, -bottom), v(start, 0)]
                s.poly(pts, "局部放大")
                s.arc(v(start+g, 0), g*mag, 0, 180, "局部放大")
                s.leader(v(start+g, g), 75, 134, "R"+f(g), 11)
                s.dim("relief", v(start, 0), v(start+g, g), 45, True, mag=mag, pos=(41, 130))
                pts += [v(start+g-g*math.cos(i*math.pi/18), g*math.sin(i*math.pi/18)) for i in range(1, 19)]
            end = [v(stop, 0), v(stop, wall), v(base, wall), v(base, top), v(0, top), pts[0]]
            s.poly([pts[-1]]+end, "局部放大")
            hatch(s, pts+end[:-1])
        s.title((24 if label == "A" else 23) if staged else x,
                (145 if label == "A" else 83) if staged else 120, label+" 部放大  5∶1")


def socket(s):
    c, k = s.c, s.k
    long = c.family == "long_socket"
    y = 127
    o = s.p(37 if long else 43, y)
    a = s.p(69 if long else 85, y)
    h = c.head if long else c.total-c.length
    r, g, end = c.outer/2, c.flats/2, h+c.length
    rad = (min((r-g)*.15, h*.1) if c.rim_round else 0) if long else c.radius
    if long and rad:
        s.circle(o, r-rad, "细实线")
        s.line(a+V(rad, rad-r), a+V(rad, r-rad), "细实线")
    if long and c.inner_circle:
        s.circle(o, g, "细实线")
    d = c.d/2
    s.circle(o, r)
    s.poly(hex_socket(*o, c.flats, math.pi/6), close=True)
    s.axis(o, r)
    s.dim("flats", o+V(-g, -g/math.sqrt(3)), o+V(g, -g/math.sqrt(3)), 94)
    s.dim("outer", o-V(0, r), o+V(0, r), 9, True, "%%c<>", pos=(5, 104) if long else None)
    s.title(o.x/k, 84, "端视图")
    def q(x, z):
        return a+V(x, z)
    s.line(q(-4*k, 0), q(end+4*k, 0), "轴线")
    first = end-c.thread if long else h
    root = d-.61*c.pitch
    for sign in (-1, 1):
        back = 0 if long else rad
        s.line(q(rad, sign*r), q(h-back, sign*r))
        if rad:
            s.arc(q(rad, sign*(r-rad)), rad, 90 if sign > 0 else 180, 180 if sign > 0 else 270)
            if back:
                s.arc(q(h-back, sign*(r-back)), back, 0 if sign > 0 else 270, 90 if sign > 0 else 360)
        s.line(q(h, sign*(r-back)), q(h, sign*d))
        s.line(q(h, sign*d), q(first, sign*d))
        s.line(q(first, sign*d), q(first, sign*root), "螺纹")
    s.line(q(0, rad-r), q(0, r-rad))
    if not long:
        s.poly([q(0, g), q(c.depth, g), q(c.depth, -g), q(0, -g)], "不可见轮廓")
        if c.point:
            s.poly([q(c.depth, g), q(c.depth+(h-c.depth)*.65, 0), q(c.depth, -g)], "不可见轮廓")
        s.dim("depth", q(0, g), q(c.depth, g), 159, pos=(71, 163))
        s.dim("total", q(0, r-rad), q(end, root), 176)
        s.leader(q(rad, -r), 77, 91, "R"+f(rad), -15)
        s.panel([("技术要求", ["材料  "+c.material, "表面处理  "+FINISH[c.finish],
                  "版次  "+c.rev]+(["外观无明显缺陷", "螺纹配合完整，功能正常"] if c.appearance else [])), ("尺寸说明", ["头高由总长减头下长确定", "孔底锥形依原图示意",
                  "牙形示意，螺距按标注", "工序待核"])])
    else:
        s.dim("head", q(0, r), q(h, r), 161, pos=(56, 165))
        s.dim("thread", q(first, -d), q(end, -root), 102, pos=(first/k+a.x/k-14, 106))
        notes = ["材料  "+c.material, "性能等级  "+f(c.grade),
                 "表面处理  "+FINISH[c.finish], "盐雾试验  "+f(c.hours)+" h",
                 "粗糙度  Ra "+f(c.ra), "客户版次  "+c.rev]
        lo, hi = map(f, c.edges)
        edges = ["ISO 13715", "外棱  -"+hi+" 至 -"+lo, "内棱  +"+lo+" 至 +"+hi]
        if c.drawing_std:
            notes.append(c.drawing_std+("  包容要求" if c.envelope else ""))
        if c.general_limits:
            notes.extend(["GB/T 1804-m   GB/T 1184-K", "未注公差按客户原表", "倒圆及倒角参见 GB 6403.4"])
        s.panel([("技术要求", notes), ("边缘要求", edges), ("图纸依据", [
                 "内六角深度未注，待核", "光杆外径按公称值示意", "工序尺寸待核"]+(["头部圆边半径未注，示意"] if rad else []))])
        if c.general_limits:
            s.title(129, 79, "未注公差按客户图分段表优先")
            if c.stock_limits:
                s.text(52, 72, "每米限值  直型扭曲 / 挤制弯曲 / 板型扭曲 / 压制弯曲    "+" / ".join(map(f, c.stock_limits)), 2.4)
            rows = (("线性 ±", "0.5 起 至 3 / 6 / 30 / 120 / 400 / 1000"),
                    ("角度 ± 分", "10 / 50 / 120 / 400 / 以上"),
                    ("倒角 ±", "0.5 起 至 3 / 6 / 30 / 以上"),
                    ("直线度及平面度", "10 / 30 / 100 / 300 / 1000 / 3000"),
                    ("垂直度", "短边 100 / 300 / 3000"),
                    ("对称度", "100 / 300 / 3000"), ("圆跳动", "全段"))
            for i, ((key, segment), values) in enumerate(zip(rows, c.limits)):
                y = 67-i*5.45
                s.text(51, y, key, 2.4)
                s.text(82, y, segment, 2.4)
                s.text(145, y, " / ".join(map(f, values)), 2.4)
                s.line(s.p(50, y-2), s.p(201, y-2), "细实线")
    s.dim("length", q(h, r-rad), q(end, root), 161)
    rows, flanks = thread(a.x+first, a.x+end, a.y, d, c.pitch, d-root)
    for row in rows:
        s.poly(row, "螺纹")
    for u, v in flanks:
        s.line(V(u), V(v), "细实线")
    s.line(q(end, -root), q(end, root))
    x = first+(math.floor((end-first)/c.pitch+1e-8)-.5)*c.pitch
    s.dim("d", q(x, -d), q(x, d), (a.x+end)/k+13, True, "M<>×"+f(c.pitch),
          pos=((a.x+end)/k+9, 106) if long else None)
    s.title((a.x+end/2)/k, 87, "成品图")

def drive(s):
    c, k = s.c, s.k
    tap = c.family == "tap"
    o, a = s.p(40, 129), s.p(83, 129)
    h = c.head if tap else c.total-c.length
    end, r, g = h+c.length, c.outer/2, c.flats/2
    d, root = c.d/2, (c.root/2 if tap else c.d/2-.61*c.pitch)
    edge = end-c.tail if tap else end
    s.circle(o, r)
    s.poly(hex_socket(*o, c.flats, math.pi/6), close=True)
    s.circle(o, (g/math.cos(math.pi/6) if tap else c.mouth/2), "细实线")
    s.axis(o, r)
    s.dim("outer", o-V(0, r), o+V(0, r), 9, True, "%%c<>")
    s.dim("flats", o+V(-g, -g/math.sqrt(3)), o+V(g, -g/math.sqrt(3)), 90,
          label="*<>" if tap else "<>", pos=None if tap else (24, 94))
    s.title(40, 80, "端视图")
    def q(x, z):
        return a+V(x, z)
    s.line(q(-4*k, 0), q(end+4*k, 0), "轴线")
    s.line(q(0, g), q(0, -g))
    for sign in (-1, 1):
        def t(x, z):
            return q(x, z*sign)
        if tap:
            z = min(h*.24, (r-g)*.5)
            s.arc(t(z, r-z), z, 90 if sign > 0 else 180, 180 if sign > 0 else 270)
            s.poly([t(z, r), t(h, r), t(h, root)])
            s.line(t(0, g), t(0, r-z))
            run = min(c.tail*.2, root*.25)
            s.poly([t(edge, root), t(end-run, root),
                    t(end, root-run*math.tan(math.radians(c.bevel)))])
        else:
            z = c.radius
            s.line(t(0, g), t(0, r-z))
            s.arc(t(z, r-z), z, 90 if sign > 0 else 180, 180 if sign > 0 else 270)
            s.line(t(z, r), t(c.rim-z, r))
            s.arc(t(c.rim-z, r-z), z, 0 if sign > 0 else 270, 90 if sign > 0 else 360)
            s.poly([t(c.rim, r-z), t(h, d), t(h, root)])
        s.line(t(0, g), t(c.depth, g), "不可见轮廓")
    s.line(q(c.depth, g), q(c.depth, -g), "不可见轮廓")
    rows, lines = thread(a.x+h, a.x+edge, a.y, d, c.pitch, d-root)
    for row in rows:
        s.poly(row, "螺纹")
    for b, e in lines:
        s.line(V(b), V(e), "细实线")
    tip = root-run*math.tan(math.radians(c.bevel)) if tap else root
    s.line(q(end, -tip), q(end, tip))
    s.dim("length", q(h, d), q(end, tip), 159, label="*<>" if tap else "<>")
    s.dim("depth", q(0, g), q(c.depth, g), 159, label="<> MIN" if tap and c.minimum else "<>",
          pos=(66, 163))
    crest = h+(math.floor((edge-h)/c.pitch+1e-8)-.5)*c.pitch
    s.dim("d", q(crest, -d), q(crest, d), 194, True, "%%c<>" if tap else "M<>×"+f(c.pitch))
    if tap:
        s.dim("head", q(0, r), q(h, r), 174, pos=(66, 178))
        s.dim("root", q(end-run, -root), q(end-run, root), 181, True, "%%c<>", pos=(177, 99))
        s.dim("tail", q(edge, -root), q(end, -tip), 101, label="<> 光面", pos=((a.x+edge)/k-14, 105))
        s.leader(q(end, tip), (a.x+end)/k+3, 146, f(c.bevel)+"°", 10)
        checks = ["自攻牙螺距  "+f(c.pitch), "末端光面不得有毛刺", "* 为重点管控项目",
                  "* 破坏扭矩≥"+f(c.torque)+" N·m",
                  "盐雾 "+f(c.hours)+" h 达 "+f(c.rating)+" 级以上"]
        if c.rohs:
            checks.append("符合 RoHS 要求")
    else:
        s.dim("total", q(0, r), q(end, tip), 174)
        s.dim("rim", q(0, -r), q(c.rim, -r), 94, pos=(69, 98))
        s.leader(q(c.rim, z-r), 110, 96, "2×R"+f(c.radius), 17)
        checks = ["孔口直径  φ"+f(c.mouth), "口部倒角取消",
                  "六角扭力试验  "+f(c.torque)+" N·m", "等级  "+f(c.grade),
                  "中性盐雾≥"+f(c.hours)+" h"]
    s.title(133, 85, "成品图")
    mag = 8/s.scale
    b = s.p(82, 54)
    def v(x, z):
        return b+V(x*mag, z*mag)
    lip = g*(1/math.cos(math.pi/6)-1) if tap else 0
    for sign in (-1, 1):
        far = g+min(r-g, 1.2)
        boundary = [v(0, sign*far), v(0, sign*(g+lip))]
        if tap:
            boundary.append(v(lip, sign*g))
        boundary.extend([v(c.depth, sign*g), v(c.depth+(0 if tap else .35), 0), v(h, 0), v(h, sign*far)])
        s.poly(boundary, "局部放大")
        hatch(s, boundary)
    s.line(v(-.5, 0), v(h+.5, 0), "轴线")
    s.title(157, 62, "孔部剖视  8∶1")
    if tap:
        s.leader(v(lip/2, g+lip/2), 71, 76, f(c.mouth)+"°", -12)
    s.text(137, 50, "孔底轮廓为示意")
    s.panel([("技术要求", ["材料  "+c.material, "表面  "+FINISH[c.finish]]+checks),
             ("图纸依据", ["版本  "+c.rev, "工序及成型尺寸待核"])])

def rivet(s):
    c, k = s.c, s.k
    y = 133
    a, o = s.p(42, y), s.p(20, y)
    h, r, shaft, hole = c.total-c.length, c.outer/2, c.shank/2, c.bore/2
    end, bottom, z = c.total, c.total-c.depth, c.radius
    cap = h-c.rim
    sr = (r*r+cap*cap)/(2*cap)
    angle = math.degrees(math.asin(r/sr))
    def q(x, v):
        return a+V(x, v)
    s.circle(o, r)
    s.axis(o, r)
    s.arc(q(sr, 0), sr, 180-angle, 180+angle)
    s.line(q(cap, r), q(cap, -r), "细实线")
    s.line(q(-2*k, 0), q(end+3*k, 0), "轴线")
    for sign in (-1, 1):
        s.line(q(cap, sign*r), q(h, sign*r))
        s.line(q(h, sign*r), q(h, sign*(shaft+z)))
        s.arc(q(h+z, sign*(shaft+z)), z, 180 if sign > 0 else 90, 270 if sign > 0 else 180)
        s.line(q(h+z, sign*shaft), q(end, sign*shaft))
        s.line(q(end, sign*shaft), q(end, sign*hole))
        s.line(q(end, sign*hole), q(bottom, sign*hole))
        s.line(q(bottom, sign*hole), q(bottom-hole*.6, 0))
        hatch(s, [q(bottom-2*hole, sign*shaft), q(end, sign*shaft), q(end, sign*hole),
                  q(bottom, sign*hole), q(bottom-hole*.6, 0), q(bottom-2*hole, 0)])
    s.line(q(bottom, -hole), q(bottom, hole), "细实线")
    s.line(q(bottom-2*hole, -shaft), q(bottom-2*hole, shaft), "细实线")
    s.dim("outer", o-V(0, r), o+V(0, r), 8, True, "%%c<>", pos=(5, 105))
    s.dim("rim", q(cap, r), q(h, r), 160, label="(<>)", pos=(32, 164))
    s.dim("length", q(h, -r), q(end, -shaft), 99)
    s.dim("total", q(0, 0), q(end, -shaft), 85)
    s.dim("bore", q(end, -hole), q(end, hole), 153, True, "%%c<>", pos=(149, 107))
    s.dim("shank", q(end, -shaft), q(end, shaft), 172, True, "%%c<>", pos=(168, 107))
    s.dim("depth", q(bottom, hole), q(end, hole), 159, pos=(114, 163))
    s.leader(q(cap*.3, (2*sr*cap*.3-(cap*.3)**2)**.5), 38, 149, "SR"+f(c.sphere)+" 参考", -22)
    s.leader(q(h, shaft+z), 64, 153, "R"+f(z)+" 参考", 20)
    s.title(110, 75, "成品图")
    s.line(q(h+c.length*.55, -shaft), s.p((a.x+h+c.length*.55)/k, 115), "形位公差")
    x = (a.x+h+c.length*.55)/k
    s.circle(s.p(x, 112), 3*k, "形位公差")
    s.text(x, 112, "A", 2.6, "形位公差", True)
    s.line(o+V(0, r), s.p(20, 176), "形位公差")
    for left, right, val in ((20, 28, "◎"), (28, 42, "φ"+f(c.coax)), (42, 50, "A")):
        s.poly([s.p(left, 172), s.p(right, 172), s.p(right, 180), s.p(left, 180)], "形位公差", True)
        s.text((left+right)/2, 176, val, 2.8, "形位公差", True)
    s.panel([("技术要求", ["材料  "+c.material, "表面无瑕疵，"+FINISH[c.finish],
             "盐雾 "+f(c.hours)+" h 达 "+f(c.rating)+" 级以上", "订单另有要求按订单执行",
             "开口平齐，翻边圆滑无裂纹", "实心段双面剪切力≥"+f(c.shear)+" N"]),
             ("图纸依据", ["客户版次  "+(c.rev if c.rev != "-" else "未注"), "球面及头部直边按参考值示意", "孔底锥角待核", "工序及成型余量待核"])])

def draw(s):
    if s.c.family in ("sleeve", "collar"):
        sleeve(s)
    elif s.c.family in ("socket", "long_socket"):
        socket(s)
    elif s.c.family == 'rivet':
        rivet(s)
    else:
        drive(s)

    if s.c.review:
        ref = s.c.review
        if s.c.family == "long_socket":
            s.text(70, 178, "待核禁产   订单表处与客图冲突")
            s.text(125, 178, "参照  "+ref["control"])
            s.text(70, 171, "订单电着雾黑，除氢，"+f(ref["hours"])+" h 无红锈")
            s.text(125, 171, "内六角及头厚按受控图复核")
        else:
            y = 40 if s.c.family in ("collar", "sleeve") else 56
            s.text(210, y, "对照 "+ref["control"]+"    禁止投产")
            s.text(210, y-6, FLAGS[ref["flag"]])
