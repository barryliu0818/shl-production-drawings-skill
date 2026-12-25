"""从参数卡生成三合利单规格可编辑待核图。所有布置均为程序规则。"""
import argparse
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from ezdxf.math import Vec2 as V

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from company_frame import new_frame
from part_card import COATINGS, load, require, validate
from profiles import thread, lobes
import turned
import production
from sheet_tools import factor, fill, linear, note
from stage_layout import hex_socket, stations

EDGE, THIN, HIDDEN, AXIS = "成品轮廓", "细实线", "不可见轮廓", "轴线"
LEAD, CUT, TOOTH, LIMIT, DETAIL = "引线", "剖面线", "螺纹", "形位公差", "局部放大"
NAMES = dict(stud="双头牙快拆杆", button="圆头内六角螺丝", nut="内六角拉杆螺母", ring="止环", washer="内六瓣带垫螺钉")
FINISH = {"ORDER": "依订单", "ZN": "镀锌", "EN": "化学镀镍", None: "待核"}


def fmt(x):
    return f"{x:.4f}".rstrip("0").rstrip(".")


def limits(c, key):
    values = c.tol.get(key)
    if not values:
        return fmt(getattr(c, key))
    low, high = sorted(getattr(c, key)+d for d in values)
    return fmt(low) + "～" + fmt(high)


def layout(c):
    if c.family in production.TYPES:
        return production.scale(c)
    if c.family in turned.FIELDS:
        return turned.scale(c)
    if c.family == "stud":
        require(100 <= c.length <= 210 and max(c.d, c.shank) <= 12
                and max(c.left, c.right) < c.length*.38, "超出双头杆布置范围")
        return 1
    if c.family == "ring":
        width = height = c.inner+2*c.wire
        options = [n for n in (4, 3, 2, 1) if height*n <= 88 and c.wire*n <= 20]
    else:
        width = c.length + getattr(c, "head", 0)
        height = getattr(c, "flange", c.outer)
        options = [n for n in (6, 4, 3, 2, 1) if width*n <= 96 and height*n <= 54]
    require(options and min(width, height)*options[0] >= 14, "当前版式容纳不下或视图过小")
    return options[0]


def polar(angle, radius):
    return V.from_deg_angle(angle, radius)


class Sheet:
    """纸面坐标由 p 换算。零件与尺寸定义点直接用模型实长。"""
    def __init__(self, c):
        self.c = c
        self.scale = layout(c)
        self.doc = new_frame(self.scale)
        self.m = self.doc.modelspace()
        k = self.k = factor(self.doc)
        self.doc.layers.add("标注线", lineweight=18)
        self.doc.linetypes.add("AX", pattern=[13*k, 8*k, -1.9*k, 1.2*k, -1.9*k])
        self.doc.linetypes.add("HID", pattern=[3*k, 2*k, -k])
        for layer, weight in ((EDGE, 35), (THIN, 15), (HIDDEN, 18), (AXIS, 13),
                              (TOOTH, 20), (CUT, 13), (LEAD, 18), (LIMIT, 20), (DETAIL, 25)):
            self.doc.layers.add(layer, lineweight=weight,
                                linetype={AXIS: "AX", HIDDEN: "HID"}.get(layer, "Continuous"))
        if c.family in production.TYPES:
            production.title(self)
            return
        if c.family in turned.FIELDS:
            if c.family in ("sleeve", "collar"):
                spec = "φ"+"×".join(fmt(t) for t in (getattr(c, "flange", c.outer), c.inner, c.length))
            elif c.family == "rivet":
                spec = "φ"+fmt(c.shank)+"×"+fmt(c.length)
            else:
                spec = ("φ" if c.family == "tap" else "M")+fmt(c.d)+"×"+fmt(c.total if c.family == "flush" else c.length)
            fill(self.doc, {"客户图号": c.drawing, "客户料号": c.part if c.part != "-" else "待核",
                            "材料": c.material, "规格": spec, "表面处理": turned.FINISH[c.finish],
                            "品名": turned.NAMES[c.family], "图号": "待核"})
            return
        if c.family == "ring":
            spec = "φ" + fmt(c.inner) + "×" + fmt(c.wire)
        else:
            self.callout = "M" + fmt(c.d) + "×" + fmt(c.pitch) + "-" + c.fit
            spec = "M" + fmt(c.d) + "×" + fmt(c.length)
        material = c.material + ("相当" if getattr(c, "equivalent", False) else "")
        fill(self.doc, {"客户图号": c.drawing, "客户料号": c.part if c.family == "ring" else "待核",
                        "材料": material, "规格": spec, "表面处理": FINISH[c.finish],
                        "品名": NAMES[c.family], "图号": "待核"})
        self.y = round(stations("薄头")[0].model(k)[3]/k) + 6

    def p(self, x, y):
        return V(x*self.k, y*self.k)

    def line(self, a, b, layer=EDGE):
        if not a.isclose(b):
            self.m.add_line(a, b, dxfattribs={"layer": layer})

    def poly(self, points, layer=EDGE, close=False):
        self.m.add_lwpolyline(points, close=close, dxfattribs={"layer": layer})

    def circle(self, centre, r, layer=EDGE):
        self.m.add_circle(centre, r, dxfattribs={"layer": layer})

    def arc(self, centre, r, a, b, layer=EDGE):
        self.m.add_arc(centre, r, a, b, dxfattribs={"layer": layer})

    def axis(self, o, r):
        for v in (V(r+3*self.k, 0), V(0, r+3*self.k)):
            self.line(o-v, o+v, AXIS)

    def text(self, x, y, value, h=2.75, layer="技术要求", centre=False):
        note(self.doc, x*self.k, y*self.k, value, h*self.k, layer=layer, center=centre)

    def title(self, x, y, value):
        self.text(x, y, value, 3.15, "视图名称", True)

    def leader(self, tip, x, y, label, span):
        bend = self.p(x, y)
        d = (bend-tip).normalize(self.k)
        n = d.orthogonal()*.36
        self.m.add_solid([tip, tip+2*d+n, tip+2*d-n], dxfattribs={"layer": LEAD})
        self.line(tip, bend, LEAD)
        self.line(bend, bend+self.p(span, 0), LEAD)
        self.text(x+span/2, y+2.6, label, 2.65, LEAD, True)

    def dim(self, key, a, b, offset, vertical=False, label="<>", pos=None, mag=1):
        i = int(vertical)
        actual = abs(a[i]-b[i])/mag
        nominal = getattr(self.c, key)
        require(abs(actual-nominal) < 1e-7, "尺寸与投影不符 " + key)
        tol = self.c.tol.get(key)
        decimals = max(2, *(len(fmt(x).partition(".")[2]) for x in (nominal, *(tol or ()))))
        if pos and vertical:
            near = min((a.y, b.y), key=lambda y: abs(y-pos[1]*self.k))
            side = -1 if pos[1]*self.k < near else 1
            self.line(self.p(offset, pos[1]+side*9), V(offset*self.k, near), "标注线")
        if pos and not vertical:
            near = min((a.x, b.x), key=lambda x: abs(x-pos[0]*self.k))
            side = -1 if pos[0]*self.k < near else 1
            self.line(self.p(pos[0]+side*8, offset), V(near, offset*self.k), "标注线")
        linear(self.doc, a, b, V(offset*self.k, a.y) if vertical else V(a.x, offset*self.k),
               label, vertical=vertical, deviations=tol, decimals=decimals, enlargement=mag,
               position=self.p(*pos) if pos else None)

    def panel(self, groups, top=175):
        y = top
        for title, rows in groups:
            self.text(210, y, title, 3.2)
            self.line(self.p(210, y-3.4), self.p(278, y-3.4), THIN)
            y -= 9
            for row in rows:
                require(sum(1 if ord(t) > 127 else .6 for t in row) <= 23, "说明行过长")
                self.text(210, y, row)
                y -= 5.8
            y -= 5
        require(y >= 19, "说明栏溢出")

    def stud(self):
        c, k = self.c, self.k
        y = 137
        a = self.p(143, y)-V(c.length/2, 0)
        b = a+V(c.length, 0)
        r, s, root = c.d/2, c.shank/2, c.d/2-.61*c.pitch
        x1, x2 = a.x+c.left, b.x-c.right
        self.line(a-self.p(4, 0), b+self.p(4, 0), AXIS)
        for sign in (-1, 1):
            self.line(V(x1, a.y+sign*s), V(x2, a.y+sign*s))
        for key, x, z in (("left", a.x, x1), ("right", x2, b.x)):
            rows, flanks = thread(x, z, a.y, r, c.pitch, r-root)
            for profile in rows:
                self.poly(profile, TOOTH)
            for p, q in flanks:
                self.line(V(p), V(q), THIN)
            outside = x if key == "left" else z
            inside = z if key == "left" else x
            self.line(V(outside, a.y-root), V(outside, a.y+root))
            self.line(V(inside, a.y-s), V(inside, a.y+s), TOOTH)
            label = "*<>" if key in c.key else "<>"
            self.dim(key, V(x, a.y+r), V(z, a.y+r), 158, label=label,
                     pos=((z/k+15 if key == "left" else x/k-15), 162)
                     if (z-x)/k < 22 else None)
            mid = (x+z)/2
            self.leader(V(mid, a.y-r), mid/k, 120, self.callout, 28 if key == "left" else -28)
        self.dim("length", a+V(0, r), b+V(0, r), 175,
                 label="*<>" if "length" in c.key else "<>")
        self.dim("shank", self.p(143, y)-V(0, s), self.p(143, y)+V(0, s), 143,
                 True, ("*" if "shank" in c.key else "")+"%%c<>", pos=(139, 152))
        self.title(143, 119, "成品图")
        self.title(123, 105, "螺纹检验  "+self.callout)
        table = [("工序", "有效径", "外径")]
        for name, pd, od in (("毛坯", c.blank_pd, c.blank_od), ("电镀后", c.final_pd, c.final_od)):
            table.append((name, "～".join(map(fmt, pd)), "～".join(map(fmt, od))))
        columns = [52, 84, 139, 194]
        for x in columns:
            self.line(self.p(x, 69), self.p(x, 99), THIN)
        for j in range(4):
            self.line(self.p(52, 99-j*10), self.p(194, 99-j*10), THIN)
        for j, row in enumerate(table):
            for i, value in enumerate(row):
                self.text((columns[i]+columns[i+1])/2, 94-j*10, value, 2.9, "螺纹检验", True)
        self.text(53, 62, "一般公差    长度 / 角度", 3.1)
        low = c.first
        for j, (upper, mm, minute) in enumerate(c.general):
            self.text(53+69*(j//3), 54-7*(j%3),
                      f"{fmt(low)}～{fmt(upper)}    ±{fmt(mm)}    ±{fmt(minute)}′")
            low = upper
        rows = ["原图版本  "+c.rev, "材料  "+c.material+" ("+c.alt+")",
                "硬度  HRB "+"～".join(map(fmt, c.hrb)), "拉力  ≥"+fmt(c.pull)+" kgf",
                "表处依订单  "+"、".join(COATINGS[t] for t in c.options),
                fmt(c.salt)+"% 中性盐雾  ≥"+fmt(c.hours)+" h", "* 为重点管控尺寸"]
        if c.deburr:
            rows.append("边角光滑无毛刺")
        if c.tensile:
            rows.append(self.material()[-1])
        self.panel([("技术要求", rows)], top=103)

    def ring(self):
        c, k = self.c, self.k
        ri, t, a = c.inner/2, c.wire/2, c.gap/2
        ro = ri+c.wire
        o, side = self.p(58, 119), self.p(151, 119)
        for r in (ri, ro):
            self.arc(o, r, a, 360-a)
        for angle in (a, -a):
            self.line(o+polar(angle, ri), o+polar(angle, ro))
        self.axis(o, ro)
        for sign in (-1, 1):
            self.circle(side+V(0, sign*(ri+t)), t)
            self.line(side+V(sign*t, ri+t), side+V(sign*t, -ri-t))
        self.line(side-V(0, ro+3*k), side+V(0, ro+3*k), AXIS)
        self.line(side-self.p(7, 0), side+self.p(7, 0), AXIS)
        self.dim("inner", side+V(0, -ri), side+V(0, ri), 183, True, "%%c<>")
        self.dim("wire", side+V(-t, -ri-t), side+V(t, -ri-t), 61, label="%%c<>", pos=(174, 65))
        arc = self.m.add_angular_dim_3p(o+V(ro+13*k, 0), o, o+polar(-a, ro), o+polar(a, ro),
                                       dimstyle="Standard", dxfattribs={"layer": "标注线"},
                                       override=dict(dimtxt=2.6*k, dimasz=1.6*k, dimexe=k,
                                                     dimexo=.6*k, dimgap=.6*k, dimtad=1,
                                                     dimadec=4, dimazin=2, dimscale=1))
        arc.render()
        self.title(58, 61, "成品图")
        self.title(151, 51, "侧视图")
        self.panel([("成品检查", ["内径  φ"+limits(c, "inner"), "线径  φ"+limits(c, "wire"),
                                "开口夹角  "+fmt(c.gap)+"°"]),
                    ("技术要求", self.material()+["一般公差  ±"+fmt(c.general)]),
                    ("图纸依据", ["客户原图修订  "+c.rev, "开口朝向按端视图", "工序及成型余量待核"])])

    def material(self):
        c = self.c
        rows = ["材料  "+c.material+("相当" if getattr(c, "equivalent", False) else ""),
                "表面处理  "+FINISH[c.finish]]
        if c.tensile:
            lo, hi = c.tensile
            rows.append("抗拉强度  "+("≥"+fmt(lo) if hi is None else fmt(lo)+"～"+fmt(hi))+" N/mm²")
        return rows

    def screw(self):
        c, k, y = self.c, self.k, self.y
        button = c.family == "button"
        o = self.p(44, y)
        r, h, s = c.outer/2, c.head, c.shank/2
        a = self.p(86, y)
        end, start = h+c.length, h+c.length-c.thread
        root = c.d/2 - .61*c.pitch
        self.circle(o, r)
        if button:
            f = c.flats/2
            self.poly(hex_socket(*o, c.flats), close=True)
            self.dim("flats", o+V(-f/math.sqrt(3), -f), o+V(-f/math.sqrt(3), f), 12, True)
            self.dim("outer", o-V(0, r), o+V(0, r), 74, True, "%%c<>")
            self.axis(o, r)
            self.title(44, 87, "六角孔端视图")
            self.dim("head", a+V(0, f), a+V(h, r), 172, pos=(69, 176))
            self.dim("depth", a+V(0, f), a+V(c.depth, f), 158, pos=(69, 162))
            self.dim("shank", a+V(start, -s), a+V(start, s),
                     86+(start+h+c.radius)/(2*k), True, "%%c<>",
                     pos=(82+(start+h+c.radius)/(2*k), 98))
            self.leader(a+V(h+c.radius, s+c.radius)+polar(225, c.radius),
                        115, 149, "R"+fmt(c.radius)+" 最大", 20)
            self.button_detail()
        else:
            f = c.major/2
            self.circle(o, c.flange/2)
            self.axis(o, c.flange/2)
            for x, z, radius, alpha, beta in lobes(f, c.valley/2, c.tip):
                self.arc(o+V(x, z), radius, alpha, beta)
            self.dim("flange", o-V(0, c.flange/2), o+V(0, c.flange/2), 9, True, "%%c<>")
            self.leader(o+V(0, f), 60, 163, c.drive, 18)
            self.title(44, 84, "六瓣孔端视图")
            self.poly([a+V(dx, dz) for dx in (h, h+c.thick)
                       for dz in ((-c.flange/2, c.flange/2) if dx == h else
                                  (c.flange/2, -c.flange/2))], close=True)
            self.dim("head", a+V(0, f), a+V(h, r), 172, pos=(70, 176))
            self.dim("depth", a+V(0, -f), a+V(c.depth, -f), 84, pos=(68, 88))
            self.dim("thick", a+V(h, -c.flange/2), a+V(h+c.thick, -c.flange/2), 71,
                     pos=(81, 75))
            self.dim("outer", o-V(0, r), o+V(0, r), 77, True, "%%c<>")
        face = max(f, r-h*.84)
        self.line(a-V(0, face), a+V(0, face))
        self.line(a+V(c.depth, -f), a+V(c.depth, f), HIDDEN)
        for sign in (-1, 1):
            def q(x, z):
                return a+V(x, sign*z)
            self.line(q(0, f), q(c.depth, f), HIDDEN)
            crown = min(h*.84, r-f)
            centre = q(crown, r-crown)
            self.arc(centre, crown, 90 if sign > 0 else 180, 180 if sign > 0 else 270)
            self.line(q(crown, r), q(h, r))
            if button:
                fillet = c.radius
                self.line(q(h, r), q(h, s+fillet))
                self.arc(q(h+fillet, s+fillet), fillet, 180 if sign > 0 else 90,
                         270 if sign > 0 else 180)
                self.line(q(h+fillet, s), q(start, s))
            else:
                self.line(q(h+c.thick, s), q(start, s))
            self.line(q(start, s), q(start, root), TOOTH)
        self.line(a+V(-3*k, 0), a+V(end+3*k, 0), AXIS)
        profiles, flanks = thread(a.x+start, a.x+end, a.y, c.d/2, c.pitch, c.d/2-root)
        for profile in profiles:
            self.poly(profile, TOOTH)
        for b, e in flanks:
            self.line(V(b), V(e), THIN)
        self.line(a+V(end, -root), a+V(end, root), TOOTH)
        self.dim("length", a+V(h, r), a+V(end, root), 172)
        self.dim("thread", a+V(start, -s), a+V(end, -root), 94 if button else 82)
        crest = start+(math.floor(c.thread/c.pitch+1e-9)-.5)*c.pitch
        self.dim("d", a+V(crest, -c.d/2), a+V(crest, c.d/2), 196, True,
                 ("*" if getattr(c, "critical", False) else "")+"M<>×"+fmt(c.pitch)+"-"+c.fit)
        self.title(146, 83 if button else 66, "成品图")
        if button:
            rows = self.material()+[fmt(c.grade)+" 级   "+c.mark,
                                    "硬度  HRC "+fmt(c.hrc[0])+"～"+fmt(c.hrc[1]),
                                    "未注倒角  C"+fmt(c.chamfer)]
            if c.clean:
                rows.append("表面不得有碰伤、毛刺")
            if c.critical:
                rows.append("* 为重点管控尺寸")
            table, low = [], 0
            for bound, tol, minutes in c.general:
                table.append(f"{fmt(low)}＜L≤{fmt(bound)}    ±{fmt(tol)}    ±{fmt(minutes)}′")
                low = bound
            self.panel([("技术要求", rows), ("原图一般公差  长度 / 角度", table),
                        ("图纸依据", ["客户原图版本  "+c.rev, "客户规格代号  "+c.part,
                                  "头型及牙形按示意绘制",
                                  "成型及工序尺寸待核"])])
        else:
            self.dim("shank", a+V(start, -s), a+V(start, s),
                     86+(start+h+c.thick)/(2*k), True, "%%c<>",
                     pos=(82+(start+h+c.thick)/(2*k), 93))
            self.panel([("技术要求", self.material()), ("孔型及螺纹", [c.drive, self.callout,
                        "六瓣外径  "+limits(c, "major"), "谷径  "+limits(c, "valley"),
                        "瓣顶半径  "+fmt(c.tip), "长度含垫片", "头型及牙形为示意", "工序待核"])])

    def button_detail(self):
        c = self.c
        detail = next((n for n in (10, 8, 6, 5, 4, 3, 2) if n > self.scale
                       and c.head*n <= 36 and c.flats*n <= 32), None)
        if not detail:
            return
        mag = detail/self.scale
        origin = self.p(95, 59)
        f, h, d = c.flats*mag/2, c.head*mag, c.depth*mag
        self.poly([origin+V(x, z) for x, z in [(0, f), (d, f), (d, -f), (0, -f)]], DETAIL)
        self.line(origin+V(h, -f), origin+V(h, f), THIN)
        self.line(origin-self.p(4, 0), origin+V(h+4*self.k, 0), AXIS)
        self.dim("depth", origin+V(0, -f), origin+V(d, -f), 35, mag=mag, pos=(81, 39))
        self.dim("flats", origin+V(0, -f), origin+V(0, f), 69, True, mag=mag)
        self.title(161, 62, "孔深放大图  "+fmt(mag*self.scale)+"∶1")
        self.text(141, 52, "右侧细线为头下基面")
        self.text(141, 45, "孔底形状待核")

    def nut(self):
        c, k, y = self.c, self.k, self.y
        o, origin = self.p(43, y), self.p(86, y)
        r, f, l, h, rad = c.outer/2, c.flats, c.length, c.depth, c.radius
        corner = f/math.sqrt(3)
        minor, major = c.d/2-.541266*c.pitch, c.d/2
        for radius in (r, r-rad, minor):
            self.circle(o, radius, THIN if radius == r-rad else EDGE)
        self.poly(hex_socket(*o, f, math.pi/6), close=True)
        self.axis(o, r)
        self.dim("flats", o-V(f/2, corner/2), o+V(f/2, -corner/2), 84)
        self.leader(o+V(0, corner), 25, 164, "("+fmt(c.corners)+")", -16)
        self.title(43, 74, "六角孔端视图")
        self.line(o+self.p(0, r/k+1), o+self.p(0, 34), LEAD)
        self.line(o+self.p(r/k+1, 0), o+self.p(34, 0), LEAD)
        self.leader(o+self.p(0, 33), 50, y+33, "A", 7)
        self.leader(o+self.p(33, 0), 76, y-9, "A", 6)

        def q(x, z):
            return origin+V(x, z)

        for sign in (-1, 1):
            self.line(q(rad, r*sign), q(l-rad, r*sign))
            self.arc(q(rad, (r-rad)*sign), rad, 90 if sign > 0 else 180, 180 if sign > 0 else 270)
            self.arc(q(l-rad, (r-rad)*sign), rad, 0 if sign > 0 else 270, 90 if sign > 0 else 360)
        mouth = c.mouth/2
        self.line(q(0, rad-r), q(0, corner))
        self.line(q(l, rad-r), q(l, mouth))
        tangent = math.tan(math.radians(c.angle/2))
        start = h+(major-minor)/tangent
        stop = l-(mouth-minor)/tangent
        require(start < stop and r-rad > corner, "半剖面不成立")
        face = [q(0, corner), q(h, corner), q(h, major), q(start, minor), q(stop, minor), q(l, mouth)]
        self.poly(face)
        self.line(q(h, major), q(l-(mouth-major)/tangent, major), TOOTH)
        for x, z in ((h, corner), (start, minor), (stop, minor), (rad, -r), (l-rad, -r)):
            self.line(q(x, z), q(x, 0), THIN)
        self.line(q(0, corner/2), q(h, corner/2), THIN)
        self.line(q(-3*k, 0), q(l+3*k, 0), AXIS)
        for x, angle in ((l-rad, 0), (rad, 90)):
            face.extend(q(x, r-rad)+polar(angle+i*9, rad) for i in range(11))
        hatch = self.m.add_hatch(dxfattribs={"layer": CUT})
        hatch.set_pattern_fill("ANSI31", angle=0, scale=.8*k)
        hatch.paths.add_polyline_path(face, is_closed=True)
        self.dim("outer", q(l-rad, -r), q(l-rad, r), 202, True, "%%c<>")
        self.dim("mouth", q(l, -mouth), q(l, mouth), 191, True, "%%c<>")
        self.dim("depth", q(0, corner), q(h, corner), 167, pos=(75, 171))
        self.dim("length", q(0, rad-r), q(l, rad-r), 83)
        self.title(139, 75, "成品图  A—A 半剖")
        self.leader(q(l*.44, major), 86+.45*l/k, 161, self.callout, 27)
        self.leader(q(l-rad, rad-r)+polar(-45, rad), 188, 93, "R"+fmt(rad)+" 最大", 18)
        self.datum(q(l, r), c.perp)
        self.assembly()
        notes = self.material()+["镀层  "+limits(c, "coat")+" μm"]
        if c.no_copper:
            notes.append("不得使用铜底层")
        if c.deburr:
            notes.append("六角孔端面不得有毛刺")
        if c.small_r:
            notes.append("右端外圆角尽量小")
        self.panel([("技术要求", notes+["粗糙度  Rz "+fmt(c.rz), "一般公差  "+c.standard]),
                    ("成品检查", ["内螺纹  "+self.callout, "对边  "+limits(c, "flats"),
                                  "两端外圆角  R≤"+fmt(rad), "两孔口角度  ≤"+fmt(c.angle)+"°",
                                  "手紧配合按下图检查"]),
                    ("图纸依据", ["括号内为参考尺寸", "内螺纹小径为示意", "成型及工序尺寸待核"])])

    def datum(self, tip, perp):
        x = tip.x/self.k
        self.line(tip-self.p(0, 2), self.p(x, 178), LIMIT)
        self.m.add_solid([self.p(x, 172), self.p(x+3, 170.5), self.p(x+3, 173.5)],
                         dxfattribs={"layer": LIMIT})
        self.line(self.p(x+3, 172), self.p(x+8, 172), LIMIT)
        self.line(self.p(x-6, 172), self.p(x, 172), LIMIT)
        for a, b, text in [(-32, -25, "⊥"), (-25, -13, fmt(perp)), (-13, -6, "A"), (8, 15, "A")]:
            self.poly([self.p(x+t, z) for t, z in ((a, 168.5), (a, 175.5), (b, 175.5), (b, 168.5))],
                      LIMIT, True)
            self.text(x+(a+b)/2, 172, text, 2.7, LIMIT, True)

    def assembly(self):
        low, high = self.c.hand
        self.poly([self.p(x, y) for x, y in ((63, 49), (63, 43), (111, 43), (111, 61),
                                            (63, 61), (63, 55), (100, 55), (100, 49))], THIN, True)
        self.poly([self.p(x, y) for x, y in ((100, 49), (125, 49), (125, 55), (100, 55))], THIN)
        self.line(self.p(59, 52), self.p(128, 52), AXIS)
        for left, right, y, label in ((63, 111, 36, "C"), (100, 111, 67, "B")):
            for x in (left, right):
                self.line(self.p(x, 43 if y < 52 else 55), self.p(x, y), THIN)
            self.line(self.p(left, y), self.p(right, y), THIN)
            self.text((left+right)/2, y+2.7, label, 2.65, LEAD, True)
        self.title(158, 60, "手紧配合示意")
        self.text(136, 50, "C−B  偏差  "+fmt(low)+"～"+fmt(high))
        self.text(136, 43, "示意图不按比例")


def build(raw):
    if isinstance(raw, dict) and str(raw.get("family")) in production.TYPES:
        sheet = Sheet(production.parse(raw))
        production.draw(sheet)
        return sheet.doc, sheet.scale
    if isinstance(raw, dict) and str(raw.get("family")) in turned.FIELDS:
        c = turned.parse(raw)
        sheet = Sheet(c)
        turned.draw(sheet)
        return sheet.doc, sheet.scale
    c = validate(raw)
    sheet = Sheet(c)
    {"stud": sheet.stud, "button": sheet.screw, "washer": sheet.screw, "ring": sheet.ring, "nut": sheet.nut}[c.family]()
    return sheet.doc, sheet.scale


def export(raw, target, oda, console):
    import appearance
    import dwg
    import native_refresh
    import subprocess

    require(target.suffix.lower() == ".dwg" and not target.exists(), "请指定全新 DWG 文件")
    for exe in (oda, console):
        require(exe.is_absolute() and exe.is_file(), "请指定现有 CAD 工具的绝对路径")
    doc, scale = build(raw)
    count = sum(d.dimtype in (0, 1) for d in doc.modelspace().query("DIMENSION"))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        before, stage = root/"part.dxf", root/"part.dwg"
        folder, back = root/"out", root/"back"
        folder.mkdir()
        back.mkdir()
        doc.saveas(before)
        dwg.convert(oda, before, stage, root/"records"/"check.json")
        result = folder/"part.dwg"
        native_refresh.refresh(console, stage, result, count)
        subprocess.run([str(oda), str(folder), str(back), "ACAD2018", "DXF", "0", "1", "*.DWG"],
                       timeout=180, check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        issues, changed = native_refresh.compare(before, back/before.name)
        shared = production.table(production.parse(raw)) if raw.get("family") in production.TYPES else None
        issues.extend(appearance.inspect(result, scale, oda, console, shared=shared))
        require(not issues, "回读或图面异常 " + str(issues))
        with target.open("xb") as out:
            out.write(result.read_bytes())
        return scale, changed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--oda", type=Path, required=True)
    parser.add_argument("--console", type=Path, required=True)
    args = parser.parse_args()
    scale, changed = export(load(args.card), args.output, args.oda, args.console)
    print("待核稿，比例", scale, "尺寸显示块变化", changed, "请用副本试改并复核校样")
