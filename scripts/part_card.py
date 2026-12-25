"""校验并规范化客户参数，禁止输入布局、命令、路径和自由标注。"""
import json
import math
import re
from types import SimpleNamespace

BASE = "family drawing material finish tensile"
SCREW = " d pitch fit length outer depth"
COATINGS = {"PLATE": "电镀", "BLACK": "黑磷", "GREY": "灰磷"}
FIELDS = {
    "stud": (" d pitch fit length shank left right rev hrb pull salt hours deburr key"
             " blank_pd blank_od final_pd final_od alt options general first"),
    "button": SCREW + " flats head shank thread radius chamfer grade hrc mark critical clean general rev part",
    "nut": SCREW + " flats corners mouth radius angle perp rz coat hand equivalent no_copper deburr small_r standard",
    "ring": " inner wire gap general part rev",
    "washer": SCREW + " head shank thread drive major valley tip flange thick",
}
SIZES = set("left right inner wire length outer depth flats head shank thread mouth coat major valley flange thick".split())
FLAGS = set("critical clean equivalent no_copper deburr small_r".split())
CODES = set("drawing material alt fit mark part rev standard drive".split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "重复字段 " + k)
        result[k] = v
    return result


def load(path):
    require(path.stat().st_size <= 32768, "参数文件过大")
    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique)


def number(x, key, positive=True):
    require(type(x) in (float, int) and abs(x) < 100000 and math.isfinite(x)
            and (not positive or x > 0) and round(x, 4) == x, "检查数值 " + key)
    return float(x) if x else 0.0


def interval(value, key, *, signed=False, allow_min=False):
    require(type(value) is list and len(value) == 2, "检查范围 " + key)
    low = number(value[0], key, not signed)
    if allow_min and value[1] is None:
        return low, None
    high = number(value[1], key, not signed)
    require(low <= high, "上下限次序错误 " + key)
    return low, high


def validate(raw):
    require(type(raw) is dict and str(raw.get("family")) in FIELDS, "未支持的零件类型")
    family = raw["family"]
    keys = (BASE + FIELDS[family]).split()
    require(set(raw) == set(keys), "参数缺失或多余 " + str(sorted(set(keys) ^ set(raw))))
    values, tol = {}, {}
    for key in keys:
        v = raw[key]
        if key == "family":
            pass
        elif key == "finish":
            if family == "stud":
                require(v == "ORDER", "此长杆规则要求订单指定表处")
            else:
                require(v in (None, "ZN", "EN"), "表处代号需复核")
        elif key in ("options", "key"):
            choices = list(COATINGS) if key == "options" else ["length", "left", "right", "shank"]
            require(type(v) is list and v and all(t in choices for t in v)
                    and len(v) == len(set(v)), "检查选项 " + key)
            if key == "key":
                v = sorted(v)
        elif key in CODES:
            require(isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,17}", v),
                    "检查代号 " + key)
        elif key in FLAGS:
            require(type(v) is bool, "需要明确真假 " + key)
        elif key == "tensile":
            if v is not None:
                v = interval(v, key, allow_min=True)
        elif key in ("hand", "hrc", "hrb", "blank_pd", "blank_od", "final_pd", "final_od"):
            v = interval(v, key, signed=key == "hand")
        elif key == "general" and family in ("stud", "button"):
            require(type(v) is list and 1 <= len(v) <= 6, "检查一般公差行数")
            rows = []
            for row in v:
                require(type(row) is list and len(row) == 3, "检查一般公差分段")
                stop, mm, minutes = (number(x, key) for x in row)
                require(not rows or stop > rows[-1][0], "一般公差区间倒置")
                rows.append((stop, mm, minutes))
            v = rows
        else:
            if key in SIZES and type(v) is list:
                low, high = interval(v[1:], key, signed=True)
                tol[key] = (low, high)
                v = v[0]
            v = number(v, key)
            require(v + tol.get(key, (0, 0))[0] > 0, "下限必须为正 " + key)
        values[key] = v
    c = SimpleNamespace(**values, tol=tol)
    def bound(name, idx):
        return getattr(c, name)+tol.get(name, (0, 0))[idx]

    if family == "ring":
        require(12 <= c.gap <= 100 and c.wire < c.inner/2, "开口或线径超出版式范围")
        return c
    require(c.pitch < c.d/2, "螺距超出范围")
    require(re.fullmatch(r"\d{1,2}" + ("[A-Z]" if family == "nut" else "[a-z]"), c.fit),
            "检查螺纹公差带")
    if family == "stud":
        require(bound("left", 1)+bound("right", 1) < bound("length", 0)
                and min(bound("left", 0), bound("right", 0)) >= c.pitch, "左右牙长冲突")
        require(c.first < c.general[0][0] and c.salt <= 100, "检查公差或浓度")
        require(c.blank_pd[1] < c.blank_od[0] and c.final_pd[1] < c.final_od[0],
                "有效径与外径交叠")
        return c
    require(c.d < c.outer and c.depth < c.length, "孔深或外径冲突")
    if family != "washer":
        require(2*bound("flats", 1)/math.sqrt(3) < bound("outer", 0), "六角孔穿出外壁")
    if family == "nut":
        require(c.d <= bound("mouth", 0) and bound("mouth", 1) < bound("outer", 0)-2*c.radius and 60 <= c.angle < 180,
                "孔口、外圆角或角度不符")
        require(abs(c.corners-2*c.flats/math.sqrt(3)) <= .1, "参考对角与对边不符")
        require(c.d <= 2*c.flats/math.sqrt(3) and c.depth+2*c.pitch < c.length, "内孔过渡冲突")
        require(c.finish == "EN", "此镀层说明仅适用化学镀镍")
    else:
        require(c.pitch <= c.thread <= c.length and c.depth < c.head
                and bound("depth", 1) < bound("head", 0) and bound("shank", 1) < bound("outer", 0)
                and bound("thread", 1) <= bound("length", 0),
                "牙长、孔底或头高冲突")
        if family == "button":
            require(c.radius < (c.outer-c.shank)/2 and c.radius <= c.length-c.thread
                    and c.head > c.outer/2-c.flats/2, "头部过渡需复核")
        else:
            require(bound("thick", 1) + bound("thread", 1) <= bound("length", 0) and c.flange > c.outer > c.major > c.valley
                    and c.tip < c.valley/2, "组合件尺寸冲突")
    return c
