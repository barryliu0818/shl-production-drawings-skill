"""成型与成品、共表及多站排版。排版坐标从图框左上角向右、向下，单位为纸面毫米。"""
from dataclasses import dataclass
from math import cos, sin, pi, sqrt, isfinite


@dataclass(frozen=True)
class View:
    label: float
    end: float
    side: float
    y: float

    def model(self, k):
        """返回标题、端视中心、主视起点横坐标和轴线高度。"""
        if not isfinite(k) or k <= 0:
            raise ValueError("图框换算无效")
        return self.label*k, self.end*k, self.side*k, (195.57947782-self.y)*k


def stations(layout, *, confirmed=False):
    """给出建议位置。分站数据缺失时仅绘成品，不能据此推算工序尺寸。"""
    if layout == "薄头":
        views = (View(28, 91, 143, 48.5), View(28, 91, 143, 124))
    elif layout == "沉头":
        views = (View(34, 86, 136, 44), View(34, 86, 136, 98))
    elif layout == "四站":
        views = tuple(View(*xs, y) for y in (37, 87)
                      for xs in ((18, 53, 82), (154, 180, 209)))
    else:
        raise ValueError("未知版式")
    if confirmed is True:
        return views
    return (View(views[0].label, views[0].end, views[0].side, 76),)


def _positive(*args):
    if not all(isfinite(x) and x > 0 for x in args):
        raise ValueError("尺寸必须为正数")


def cross_slot(x, y, half_span, half_width):
    """十字槽端视示意。外伸量和半宽分别给出，不能从量规读数反推。"""
    a, b = half_span, half_width
    _positive(a, b)
    if a <= 1.7*b:
        raise ValueError("槽肩互相重叠")
    path = []
    for j in range(4):
        for u, v in ((a, -b), (a, b), (1.7*b, b), (b, 1.7*b)):
            for _ in range(j):
                u, v = -v, u
            path.append((x+u, y+v))
    return path


def hex_socket(x, y, across_flats, angle=0):
    _positive(across_flats)
    r = across_flats/sqrt(3)
    return [(x+r*cos(angle+i*pi/3), y+r*sin(angle+i*pi/3)) for i in range(6)]


def countersink(x, shoulder, shaft_radius, head_radius, rim_limit):
    """90 度沉头，保留圆角余地。其他角度需另算。"""
    _positive(shoulder-x, shaft_radius, head_radius-shaft_radius, rim_limit)
    rim = shoulder-(head_radius-shaft_radius)
    _positive(rim-x)
    return rim, min(rim_limit, (rim-x)*.48)


def thread_interval(shoulder, end, land, chamfer):
    """从头下留空段之后开始，到尾端倒角之前结束。"""
    if not all(map(isfinite, (shoulder, end, land, chamfer))) or min(land, chamfer) < 0:
        raise ValueError("无效的留牙或倒角")
    a, b = shoulder+land, end-chamfer
    _positive(b-a)
    return a, b


def table_grid(rows, widths, height, *, confirmed=False, model_column=None, wide=False):
    """共表需要明确依据。列号从 1 开始，排除左侧名称列。返回表宽、上缘、各格中心。"""
    if confirmed is not True or type(model_column) is not int or not 1 <= model_column < len(widths):
        raise ValueError("须确认共表及对应模型列")
    _positive(height, *widths)
    if (len(widths) < 3 or not rows or any(len(row) != len(widths) for row in rows)
            or any(not isinstance(v, str) or not v.strip() for row in rows for v in row)
            or len({row[0] for row in rows}) != len(rows)):
        raise ValueError("每列独立填写，缺项写待核，项目名不能重复")
    width, top = sum(widths), 26.93+height*len(rows)
    if width > (206 if wide is True else 119) or top > (74 if wide is True else 100) or height < 5 or min(widths) < 8:
        raise ValueError("共表需重新排版")
    cells = [(sum(widths[:j])+widths[j]/2, 195.58-top+(i+.5)*height, widths[j], value)
             for i, row in enumerate(rows) for j, value in enumerate(row)]
    return width, top, cells
