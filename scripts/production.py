"""通过孔双螺纹件和短铆钉。图面由结构及分站数据驱动。"""
import math
import re
from types import SimpleNamespace
from ezdxf.math import Vec2 as V
from part_card import require, number, interval
from sheet_tools import fill, shared_table
from turned import f, hatch

TYPES = {"through12": "梅花平头螺丝", "short_rivet": "伞头铆钉"}
BASE = "family material drawing part rev product control outer length head radius coax"
FACTS = {"through12": "bore flats depth mouth throat shank tip d pitch inner inner_pitch neck chamfer rz angle torque",
         "short_rivet": "shank bore depth rim sphere rating hours shear"}
LIMITS = set("outer length head flats depth mouth shank tip d bore neck throat exit".split())


def parse(raw):
    raw = dict(raw)
    process = raw.pop("process", None)
    coat=raw.pop("customer_coat","待核")
    literal(coat)
    basis = raw.pop("shared_basis",None)
    columns = raw.pop("columns", None)
    kind = raw["family"]
    keys = set((BASE+" "+FACTS[kind]).split())
    if kind=="through12" and "exit" in raw:
        keys.add("exit")
    require(set(raw) == keys, "核对参数项 "+str(set(raw)^keys))
    values, tol = {}, {}
    for key in keys:
        x = raw[key]
        if key in ("family", "drawing", "part", "rev", "product", "control", "material"):
            require(isinstance(x, str) and re.fullmatch("[a-zA-Z0-9._+-]{1,24}", x), "核对代号 "+key)
        else:
            if key in LIMITS and isinstance(x, list):
                require(len(x) == 3, "须有名义尺寸和上下偏差")
                tol[key] = interval(x[1:], key, signed=True)
                x = x[0]
            x = number(x, key)
            require(x+tol.get(key, (0, 0))[0] > 0, "下限无效")
        values[key] = x
    c = SimpleNamespace(**values, tol=tol, customer_coat=coat)
    require(c.outer > c.shank > c.bore and c.radius < (c.outer-c.shank)/2, "径向结构冲突")
    if kind == "through12":
        require(c.depth+.5 < c.head and c.head < c.length and
                c.inner <= getattr(c,"exit",c.inner) <= c.tip < c.d and c.bore < c.inner and
                c.flats <= c.mouth < c.throat < c.outer and c.flats/math.cos(math.pi/6)<c.throat
                and c.neck < c.length and c.angle < 90, "阶差、螺纹或孔形冲突")
    else:
        require(c.rim < c.head and c.sphere > c.outer/2 and
                c.depth+c.bore*.3 < c.length, "头高或孔深无效")
    c.process, c.columns, c.form = process, columns, None
    if process is not None:
        require(isinstance(process,dict) and process.get("basis")==[c.control,c.part,c.rev,c.product],
                "工艺依据与图号、料号或客户版本不一致")
        require(set(process)==({"details"} if kind=="through12" else set()) | {"basis","form","finish","groups","stock","coat","edge","roundness","label","layout","date"},
                "核对工序字段")
        require(isinstance(process["groups"],list) and 1 <= len(process["groups"]) <= 4, "工序分组")
        for group in process["groups"]:
            require(isinstance(group,list) and len(group)==2 and isinstance(group[1],list),"技术说明分组")
            for text in [group[0],*group[1]]:
                literal(text)
        for field in ("stock","coat","label"):
            literal(process[field])
        for key in ("edge","roundness"):
            if process[key] is not None:
                number(process[key],key)
        mode=process["layout"]
        literal(process["date"])
        if kind=="through12":
            detail=process["details"]
            require(set(detail)=={"name","step","upper","draft","edge","gauge","bore_coax","angle_tol"},"需有本件放大图尺寸及检具依据")
            literal(detail["name"])
            for key in ("step","upper","draft","edge","bore_coax","angle_tol"):
                number(detail[key],key)
            require(type(detail["gauge"]) is bool,"核对检具表")
            require(mode in ("paired","paired_exit") and process["edge"] and process["roundness"],"核对双排工艺")
            require(set(process["form"])==set("outer head length mouth shank d tip bore flats depth neck exit".split())
                    and set(process["finish"])==set("flats depth neck bore d".split()) | ({"tip","exit"} if mode=="paired_exit" else set()),"分站尺寸不完整")
            c.form = parse(dict(raw,**process["form"]))
            c.final = parse(dict(raw,**process["finish"]))
            require(c.form.d<c.d and c.form.tip<c.form.d and c.form.bore<c.inner and c.final.d==c.d,
                    "成型径或成品牙径有误")
        else:
            require(mode in ("combined","paired_rivet") and not process["finish"],"核对铆钉成型项")
            dual=mode=="paired_rivet"
            require(set(process["form"])==({"head","shank","length","outer","bore","depth"} if dual else {"head","shank"}),"核对铆钉分站")
            require(not dual or (columns and process["edge"]), "须有受控分站表及端部上限")
            c.form = parse(dict(raw,**process["form"]))
    require(columns is not None or basis is None,"共表依据无对应数据")
    if columns is not None:
        require(kind=="short_rivet" and type(columns) is list and basis==c.control and c.control!="-" and 2<=len(columns)<=10, "须确认共表")
        codes, lengths = [], []
        for row in columns:
            require(type(row) is list and len(row)==3 and isinstance(row[1],str)
                    and re.fullmatch("[a-zA-Z0-9.-]{1,20}",row[1]), "列数据无效")
            lengths.append(number(row[0],"长度"))
            codes.append(row[1])
            if row[2] is not None:
                number(row[2],"端部上限")
        require(len(codes)==len(set(codes))==len(set(lengths)) and c.product in codes
                and lengths[codes.index(c.product)]==c.length,"共表列或长度与模型不符")
        require(process is not None or all(t[2] is None for t in columns),"没有依据不能填入内控")
    if columns and process and process["layout"]=="paired_rivet":
        require(all(row[2] for row in columns) and c.form.length==columns[codes.index(c.product)][2],"成型长度必须逐列对应")
    return c


def literal(value):
    require(isinstance(value,str) and 1<=len(value)<=52 and
            re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9 °φØ×，、。→～±≥≤（）：＋－：；·△μ/().,+%-]+",value),
            "只允许简体技术条目，不允许命令及格式符")


def table(c):
    if not c.columns:
        return None
    cols = c.columns
    p = c.process
    rows = [["表面处理"]+[p["coat"] if p else c.customer_coat]*len(cols),
            ["线材"]+[p["stock"] if p else c.material]*len(cols)]
    dual = p and p["layout"]=="paired_rivet"
    if p and not dual:
        rows += [["线材硬度"]+[p["label"]]*len(cols)]
    rows += [["成型长度L1"]+[f(t[2]) for t in cols],["成品长度L"]+[f(t[0]) for t in cols]] if dual else [["L1"]+[f(t[2])+" MAX" if t[2] else "待核" for t in cols],
             ["L"]+[f(t[0]) for t in cols]]
    rows += [["规格"]+["φ"+f(c.shank)+"×"+f(t[0]) for t in cols],
             ["产品编号"]+[t[1] for t in cols]]
    return dict(rows=rows,widths=[17]+[min(30,188/len(cols))]*len(cols),height=6.4,confirmed=True,
                model_column=1+[t[1] for t in cols].index(c.product),wide=len(cols)>3)


def scale(c):
    if c.process and c.process["layout"]=="paired_rivet":
        require(c.length<=16 and c.outer<=12.5,"双排空间不足")
        return 2
    wide = c.family == "through12"
    for n in ((3, 2, 1) if wide else (4, 3, 2)):
        if n*c.outer <= (47 if wide else 49) and n*(c.head+c.length) < (86 if wide else 88):
            return n
    raise ValueError("版面不足")


def title(s):
    c = s.c
    screw = c.family == "through12"
    if c.columns:
        shared_table(s.doc,**table(c))
        fill(s.doc,{"图号":c.control, "品名":"铆钉" if c.process and c.process["layout"]=="paired_rivet" else TYPES[c.family], **({"日期":c.process["date"]} if c.process else {}), "客户品名":"φ"+f(c.shank)+"铆钉"})
        return
    fill(s.doc, {**({"日期":c.process["date"],"客户品名":c.process["details"]["name"]} if c.process and screw else {}), "客户图号": c.drawing, "客户料号": c.part, "产品料号": c.product,
                 "图号": c.control, "材料": c.process["stock"] if c.process else c.material, "品名": TYPES[c.family],
                 "规格": ("M"+f(c.d)+"×"+f(c.pitch) if screw else "φ"+f(c.shank))+"×"+f(c.length),
                 "表面处理": c.process["coat"] if c.process else c.customer_coat})


def frame(s, x, y, tip, text, datum="A"):
    layer = "形位公差"
    width=19 if x<25 else 26
    for a, b, value in ((0, 5, "◎"), (5, width-5, text), (width-5, width, datum)):
        s.poly([s.p(x+t, y+v) for t, v in ((a,-3),(b,-3),(b,3),(a,3))], layer, True)
        s.text(x+(a+b)/2, y, value, 2.55, layer, True)
    edge = min(max(tip.x/s.k,x),x+width)
    ey = y+3 if tip.y>y*s.k else y-3
    s.poly([s.p(edge,ey),V(tip.x,ey*s.k),tip],layer)


def rivet(s,y=135,station=None):
    c,k = s.c,s.k
    dual=station is not None
    o = s.p(50 if dual else 38, y)
    a = s.p(92, y)
    def q(x,r):
        return a+V(x,r)
    h,r,b,d = c.head,c.outer/2,c.bore/2,c.shank/2
    t = h-c.rim
    sr = (r*r+t*t)/(2*t)
    ang = math.degrees(math.asin(r/sr))
    end = h+c.length
    bottom = end-c.depth
    xt = (a.x+end)/k
    s.circle(o,r)
    s.axis(o,r)
    s.line(q(-4*k,0),q(end+5*k,0),"轴线")
    s.arc(q(sr,0),sr,180-ang,180+ang)
    s.line(q(t,r),q(t,-r),"细实线")
    for sign in (1,-1):
        def p(x,z):
            return q(x,z*sign)
        s.poly([p(t,r),p(h,r),p(h,d+c.radius)])
        s.arc(p(h+c.radius,d+c.radius),c.radius,180 if sign>0 else 90,270 if sign>0 else 180)
        s.poly([p(h+c.radius,d),p(end,d),p(end,b),p(bottom,b),p(bottom-.6*b,0)])
        cut = bottom-.82*b
        hatch(s,[p(cut,d),p(end,d),p(end,b),p(bottom,b),p(bottom-.6*b,0),p(cut,0)])
    s.line(q(cut,-d),q(cut,d),"细实线")
    s.line(q(bottom,b),q(bottom,-b),"细实线")
    if dual:
        rivet_row(s,station,o,q,xt,h,r,b,d,t,sr,end,bottom,y)
        return
    s.dim("outer",o-V(r,0),o+V(r,0),95,label="(1)%%c<>")
    s.dim("head",q(0,0),q(h,-r),95,pos=(78,99),label="(3)<>")
    s.dim("rim",q(t,-r),q(h,-r),106,pos=(110,109),label="(5)<> 参考")
    s.dim("length",q(h,-r),q(end,-d),95,label="(6)L=<>")
    s.dim("depth",q(bottom,-b),q(end,-b),114,pos=(xt-10,117),label="(7)<>")
    s.dim("bore",q(end,-b),q(end,b),xt+12,True,"(8)%%c<>",pos=(xt+8,106))
    s.dim("shank",q(end,-d),q(end,d),xt+24,True,"(9)%%c<>",pos=(xt+20,106))
    s.leader(q(t*.55, math.sqrt(1.1*sr*t-(.55*t)**2)),82,158,"(17)R"+f(c.sphere)+" 参考",-21)
    s.leader(q(h,d+c.radius),109,162,"(12)R"+f(c.radius)+" 参考",21)
    s.text(20,85,"(2)",2.45,"形位公差",True)
    s.text(xt-8,84,"(16)",2.45,"形位公差",True)
    frame(s,25,85,o-V(r,0),"φ"+f(c.coax))
    frame(s,xt-2,84,q(end,-b),"φ"+f(c.coax))
    tx = 92+(h+c.length*.55)/k
    s.line(s.p(tx,y+d/k),s.p(tx,151),"形位公差")
    s.circle(s.p(tx,154),3*k,"形位公差")
    s.text(tx,154,"A",2.6,"形位公差",True)
    if c.form:
        from copy import copy
        station = copy(s)
        station.c=c.form
        station.dim("head",q(0,0),q(c.form.head,-r),85,pos=(78,89),label="(4)<> 成型")
        a1=c.form.shank/2
        station.dim("shank",q(end,-a1),q(end,a1),xt+35,True,"(10)%%c<> 成型",pos=(xt+31,106))
    if c.columns:
        s.title(189,94,"B 部  2∶1")
        s.circle(q(end,0),d+1.4*k,"局部放大")
        s.leader(q(end,d),xt+2,158,"B",7)
        mag=2/s.scale
        ox=187
        for sign in (-1,1):
            path=[s.p(ox,135)+V(xx*mag,sign*zz*mag) for xx,zz in [(-4,d),(0,d),(0,b),(-4,b)]]
            s.poly(path,"局部放大")
            hatch(s,path)
        s.line(s.p(ox-8,135-b*2),s.p(ox-8,135+b*2),"细实线")
        s.leader(s.p(ox,135-b*2),191,114,"(11)L1",12)
    if c.process:
        s.panel(c.process["groups"],top=164)
        return
    s.panel([("技术要求",["表面处理 "+c.customer_coat,"盐雾 "+f(c.hours)+" h 不低于 "+f(c.rating)+" 级",

            "实心段双面剪切力≥"+f(c.shear)+" N"]),("复核",["基准为杆身，孔及头部分别控制",
            "头部圆弧按参考值示意","孔底锥角未标","成型及工序要求待核"])],top=160)


def rivet_row(s,station,o,q,xt,h,r,b,d,t,sr,end,bottom,y):
    top,edge=station
    def num(n,m):
        return f"({n if top else m})"
    s.title(16,y,"成型图" if top else "成品图")
    s.dim("outer",o-V(r,0),o+V(r,0),y-21,label=num(1,13)+"%%c<>")
    s.dim("head",q(0,0),q(h,-r),y-21,pos=(77,y-18),label=num(3,14)+"<>")
    s.dim("rim",q(t,-r),q(h,-r),y-14,pos=(77,y-11),label="(4)<> 参考")
    s.dim("length",q(h,-r),q(end,-d),y-23,pos=(xt-8,y-19),label=num(5,15)+("L1=<>" if top else "L=<>"))
    s.dim("depth",q(bottom,-b),q(end,-b),y-13,label=num(6,16)+"<>",pos=(xt-6,y-10))
    s.dim("bore",q(end,-b),q(end,b),xt+10,True,num(7,17)+"%%c<>",pos=(xt+6,y-14))
    s.dim("shank",q(end,-d),q(end,d),xt+22,True,num(9,18)+"%%c<>",pos=(xt+18,y-14))
    s.leader(q(t*.55, math.sqrt(1.1*sr*t-(.55*t)**2)),85,y+14,"(11)R"+f(s.c.sphere)+" 参考",-19)
    s.leader(q(h,d+s.c.radius),99,y+14,"(10)R"+f(s.c.radius)+" 参考",18)
    frame(s,9,y-10,o-V(r,0),f(s.c.coax))
    frame(s,xt+6,y+14,q(end,b),f(s.c.coax))
    s.line(q(end-2,d),q(end-2,d+3),"形位公差")
    s.text(xt-4,y+11,"A",2.8,"形位公差",True)
    s.circle(q(end,0),d+1.2*s.k,"局部放大")
    s.title(xt+2,y+9,"B")
    s.text(5,y-10,"(2)",2.25,"形位公差",True)
    s.text(xt+36,y+14,"(8)",2.25,"形位公差",True)
    ox=179
    s.title(ox,y-19,"B 部 2∶1")
    for sign in (1,-1):
        pts=[s.p(ox,y)+V(u,sign*v) for u,v in [(-2,d),(0,d),(0,b),(-2,b)]]
        s.poly(pts,"局部放大")
        hatch(s,pts)
    s.line(s.p(ox,y+2*b),s.p(ox-2*edge,y-2*b),"细实线")
    s.leader(s.p(ox-2*edge,y-2*b),ox+3,y-12,"(12)"+f(edge)+" MAX",17)


def paired_rivet(s):
    from copy import copy
    s.doc.layers.add("成型轮廓",lineweight=35)
    for top, y in [(True,155),(False,98)]:
        v=copy(s)
        v.c=s.c.form if top else s.c
        start=len(s.m)
        rivet(v,y,(top,s.c.process["edge"]))
        if top:
            for e in list(s.m)[start:]:
                if e.dxf.layer=="成品轮廓":
                    e.dxf.layer="成型轮廓"
    s.panel(s.c.process["groups"],top=170)


def flange(s):
    c,k = s.c,s.k
    from copy import copy
    parent=s.c
    if parent.process:
        for y,obj,top in [(152,parent.form,True),(93,parent.final,False)]:
            view=copy(s)
            view.c=obj
            begin=len(s.m)
            section(view,y,top,parent)
            if top:
                s.doc.layers.add("成型轮廓",lineweight=35)
                for e in list(s.m)[begin:]:
                    if e.dxf.layer=="成品轮廓":
                        e.dxf.layer="成型轮廓"
        s.panel(parent.process["groups"],top=177)
    else:
        section(s,95,False,parent)
        s.panel([("技术要求",["材料  "+c.material, "粗糙度  Rz "+f(c.rz),
                 "孔口 120°±5°，十二角","最小破坏扭矩 "+f(c.torque)+" N·m",
                 "内牙 M"+f(c.inner)+"×"+f(c.inner_pitch),"外牙按标示螺距控制","表面处理 "+c.customer_coat]),
                 ("图纸依据",["客户版本 "+c.rev,"底孔按螺纹示意，孔径待核","成型及内控待核"])])
    details(s)


def section(s,y,top,parent):
    c,k=s.c,s.k
    known=bool(parent.process)
    alt=known and parent.process["layout"]=="paired_exit"
    step=parent.process["details"]["step"] if known else 0
    hole=c.bore if top else c.inner
    rim=(hole-c.bore)/2 if not top else min(.4,(c.tip-hole)/2)
    mouth=hole/2+rim if top else hole/2
    if hasattr(c,"exit"):
        mouth=c.exit/2
        rim=mouth-c.bore/2
    o,a = s.p(48,y),s.p(89,y)
    R,g,m,b,r = c.outer/2,c.flats/2,c.mouth/2,c.bore/2,c.shank/2
    d,h,l = c.d/2,c.head,c.length
    if top:
        r=d
    x0 = c.depth
    end = h+l
    if known and alt and not top:
        r=parent.form.d/2
    t = end-(d-c.tip/2)/math.tan(math.radians(c.angle/2))
    q = lambda x,z: a+V(x,z)
    ex = 89+end/k
    s.title(10,y,"成型图" if top else "成品图")
    for z in (R,m,b):
        s.circle(o,z)
    s.poly([o+V.from_deg_angle(i*15,g/math.cos(math.pi/(6 if i%2==0 else 12))) for i in range(24)],"细实线",True)
    if not top:
        s.arc(o,c.inner/2,25,295,"螺纹")
    s.axis(o,R)
    s.line(q(-3*k,0),q(end+4*k,0),"轴线")
    for sign in (1,-1):
        def p(x,z):
            return q(x,sign*z)
        path = [p(0,R-c.chamfer),p(c.chamfer,R),p(h,R),p(h,r+c.radius)]
        arc = [p(h+c.radius-c.radius*math.cos(i*math.pi/24),r+c.radius-c.radius*math.sin(i*math.pi/24)) for i in range(13)]
        tail = [p(h+c.neck,r),p(h+c.neck+d-r,d),p(t,d),p(end,c.tip/2),
                p(end,mouth),p(end-rim,b),p(x0+step+rim,b),
                p(x0+step,c.shank/2 if top else c.inner/2),p(x0+step,c.throat/2),p(x0,c.throat/2),p(x0,g),p(c.chamfer,g),p(0,m)]
        s.poly(path)
        s.arc(p(h+c.radius,r+c.radius),c.radius,180 if sign>0 else 90,270 if sign>0 else 180)
        s.poly([arc[-1]]+tail+[path[0]])
        hatch(s,path+arc[1:]+tail)
        for fz in (.25,.52,.79):
            s.line(p(.1,g*fz),p(x0,g*fz),"细实线")
        if not top:
            s.line(p(x0+step,c.inner/2),p(end,c.inner/2),"螺纹")
            s.line(p(h+c.neck+.4,d-.55*c.pitch),p(end-.5,d-.55*c.pitch),"螺纹")
    for xx,zz in [(x0,g),(x0+step,c.shank/2 if top else c.inner/2),(end-rim,b)]:
        s.line(q(xx,zz),q(xx,-zz),"细实线")
    s.dim("outer",o-V(R,0),o+V(R,0),y-29 if alt else y-28,pos=(48,y-26.6) if alt else (16,y-25),label="(3)%%c<>" if top else "(24)%%c<>")
    s.dim("flats",o-V(g,0),o+V(g,0),y-24 if alt else y-20,pos=(16,y-19 if alt else y-16),label=("(2)SW<>" if top else "(23)SW<>") + ("" if known else " D12"))
    s.dim("mouth",o-V(m,0),o+V(m,0),y+26,pos=(16,y+21),label="(19)%%c<>" if top else ("(31)%%c<>" if alt else "(30)%%c<>"))
    s.text(12,y+8,"(1)120° 参考",2.35,"视图名称",True)
    frame(s,1,y-8,o-V(R,0),"φ"+f(c.coax))
    s.dim("head",q(0,-R+c.chamfer),q(h,-R),y-29,pos=(77,y-26.5),label="(5)<>" if top else "(25)<>")
    s.dim("length",q(h,-R),q(end,-c.tip/2),y-29,label="(6)<>" if top else "(26)<>")
    s.dim("depth",q(0,-g),q(x0,-g),y-24 if alt else y-20,label="(4)<>",pos=(77,y-21 if alt else y-17))
    if not top:
        s.dim("neck",q(h,-r),q(h+c.neck,-r),y-23,label=("(30)<>" if alt else "(27)<>") if known else "<> MAX",pos=(138,y-19))
    s.dim("throat",q(x0,-c.throat/2),q(x0,c.throat/2),83,True,"(16)%%c<> MAX")
    if top:
        s.dim("shank",q(x0+step,-c.shank/2),q(x0+step,c.shank/2),120,True,"(18)%%c<>" if alt else "(14)%%c<>",pos=(116,y+21))
    elif not known:
        s.leader(q(h+c.neck*.47,r),118,y+23,"φ"+f(c.shank),14)
    for i,(key,x,lab) in enumerate((("bore",end-rim,"(7)%%c<>" if alt else "(13)%%c<>") if top else ("inner",end,("(27)" if alt else "(28)")+"M<>×"+f(c.inner_pitch)),
                                     ("tip",end,(("(9)" if top else "(28)") if alt else "(10)")+"%%c<>"),("d",t,("(10)%%c<>" if alt else "(11)%%c<>") if top else "(29)M<>×"+f(c.pitch)))):
        z=getattr(c,key)/2
        line=ex+8+i*9 if not (top and i==0) else 133
        s.dim(key,q(x,-z),q(x,z),line,True,lab,pos=(line-3.5,y) if alt and (i!=0 or not top) else ((line-3.5,y+22 if top and i==0 else y-22) if i!=2 else (line-3.5,y+20)))
    if (top or not known) and hasattr(c,"exit"):
        loc=ex+8 if top else ex+37
        s.dim("exit",q(end,-mouth),q(end,mouth),loc,True,("(8)" if alt else "(9)")+"%%c<>" if top else "%%c<>",pos=(loc-3.5,y if alt else y-22))
    s.leader(q(t,d),ex-10,y+23,("(11)" if alt else "(12)")+f(c.angle)+"° +10°/0",22)
    s.leader(q(h,r+c.radius),108,y+25,("(12)" if alt else "(8)")+"R"+f(c.radius),-13)
    s.leader(q(0,R-c.chamfer),82,y+25,("(15)-" if alt else "(15)R")+f(c.chamfer) if known else "C"+f(c.chamfer),-15)
    if known:
        s.text(12,y+14,("(17)" if alt else "(18)")+"120°±"+f(parent.process["details"]["angle_tol"])+"°",2.3,"视图名称",True)
    if known:
        s.text(118,y+21 if not top else y-19,("(13) -" if alt else "(7) -")+f(parent.process["edge"]),2.25)
        s.text(ex+28,y,"○ "+f(parent.process["roundness"]),2.25,"形位公差")
    if known and (not top or alt):
        error=parent.process["details"]["bore_coax"] if top else parent.coax
        s.text(141,y+20 if not top else y-19,"◎ "+f(error)+" A",2.35,"形位公差",True)
    s.line(s.p(ex+26,y-d/k),s.p(ex+26,y-17),"形位公差")
    s.text(ex+26,y-20,"A",2.75,"形位公差",True)
    s.poly([s.p(ex+x,y+v) for x,v in [(24,-17),(28,-17),(28,-23),(24,-23)]],"形位公差",True)
    if known and top:
        for name,xx,zz in [("B",x0,g),("C",end,c.tip/2)]:
            s.circle(q(xx,zz),4*k,"局部放大")
            s.title(89+xx/k, y+zz/k+6, name)


def details(s):
    c=s.c.form or s.c
    if not s.c.process:
        return
    detail=s.c.process["details"]
    step=detail["step"]
    z=6/s.scale
    y=42
    def p(x,r):
        return s.p(82,y)+V(x*z,r*z)
    s.poly([p(-2,1.5),p(0,1.5),p(0,.2),p(step,.2),p(step,-.6),p(1,-1.4),p(3,-1.4)],"局部放大")
    s.poly([p(-2,1.1),p(-.3,1.1),p(-.3,-2)],"局部放大")
    s.line(p(1,-1.4),p(1,-2.2),"局部放大")
    s.line(p(-2,.55),p(-.3,.55),"细实线")
    s.leader(p(step,.2),88,48,"(21)+"+f(detail["edge"]),14)
    s.leader(p(0,.2),73,51,"(22)"+f(step)+" +"+f(detail["upper"])+"/0",-22)
    s.leader(p(step,-.55),72,35,"(20)"+f(detail["draft"])+"° MAX",-19)
    s.title(98,31,"B 部 6∶1")
    alt=s.c.process["layout"]=="paired_exit"
    r,b,d=c.d/2,c.bore/2,c.tip/2
    run=(r-d)/math.tan(math.radians(c.angle/2))
    def q(x,h):
        return s.p(135,50)+V(-h*z,x*z)
    for sign in (-1,1):
        pts=[q(-run-1,sign*r),q(-run,sign*r),q(0,sign*d),q(0,sign*c.exit/2),q(b-c.exit/2,sign*b),q(-run-1,sign*b)]
        s.poly(pts,"局部放大")
        hatch(s,pts)
    s.line(q(-1.3,0),q(.4,0),"轴线")
    from copy import copy
    t=copy(s)
    t.c=c
    t.dim("tip",q(0,d),q(0,-d),57,label="(9)%%c<>" if alt else "(10)%%c<>",mag=z)
    s.text(136,36,"C 部 6∶1",2.7,"视图名称",True)
    s.text(136,31,"旋转90°",2.35,"视图名称",True)
    for px,label in [(135-d*6,"a"),(135,"b"),(135+d*6,"c")]:
        s.text(px+2,52,label,2,"局部放大",True)
    if detail["gauge"]:
        gauge_table(s)
    else:
        s.text(171,46,"（9）取测量线交点",2.5)
        s.text(171,39,"按 ab、bc 延伸线测量",2.5)


def gauge_table(s):
    items=[["序号","检验项目","量具"]]
    for tag in (29,28,24,11,3):
        radial=tag in (29,11)
        spec="○ "+f(s.c.process["roundness"]) if radial else "◎ "+f(s.c.coax)+" A"
        items.append([str(tag),spec,"千分尺" if radial else "同心仪"])
    x=[166,175,192,207]
    for i,row in enumerate(items):
        y=61-5.5*i
        for j,txt in enumerate(row):
            s.text((x[j]+x[j+1])/2,y-2.75,txt,2.2,"技术要求",True)
    for col in x:
        s.line(s.p(col,28),s.p(col,61),"细实线")
    for i in range(7):
        s.line(s.p(166,61-5.5*i),s.p(207,61-5.5*i),"细实线")


def draw(s):
    if s.c.family=="through12":
        flange(s)
    elif s.c.process and s.c.process["layout"]=="paired_rivet":
        paired_rivet(s)
    else:
        rivet(s)
