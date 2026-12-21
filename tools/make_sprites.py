"""產生 static/data/sprites.json —— 16-bit 風格（SNES 馬力歐式）原創像素圖。

以小型「像素繪圖器」程序化繪製：橢圓／矩形／多邊形，自帶三階陰影（亮／中／暗，光源在左上）
與外框，最後整體再描一圈深色輪廓。不使用外部圖檔或付費 AI。
用法：python tools/make_sprites.py [--preview out.png]
"""
import json
import math
import os
import string
import sys

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "static", "data", "sprites.json")
DARK = "#1c1226"


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexc(t):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in t)


def mix(a, b, t):
    A, B = rgb(a), rgb(b)
    return hexc(tuple(A[i] * (1 - t) + B[i] * t for i in range(3)))


def ramp(base, hi=None, lo=None):
    return (hi or mix(base, "#ffffff", .42), base, lo or mix(base, "#1a0a30", .42))


# ---- 色階（亮, 中, 暗）----
SKIN = ("#ffe3c4", "#f8b98c", "#d68a5e")
RED = ("#ff7a66", "#e32d20", "#98120e")
GREEN = ("#8ae88a", "#2fb84a", "#16692a")
BLUE = ("#78a8ff", "#2f68e2", "#1a3a98")
BROWN = ("#b98452", "#7d4c24", "#472810")
WHITE = ("#ffffff", "#f1f1f8", "#b4b4cc")
YELLOW = ("#fff59a", "#f8c81c", "#c28606")
PINK = ("#ffb0d8", "#f46fae", "#bf3a7f")
GOLDHAIR = ("#fff3a0", "#f6d054", "#c9951c")
GRAY = ("#d4d9e2", "#a2a9b6", "#666d7c")
PURPLE = ("#c09cff", "#8a58dc", "#4d2a96")
TEAL = ("#9af4fa", "#3fc6d6", "#1c7e90")
ORANGE = ("#ffc070", "#f08a24", "#a8520e")
LEAF = ("#9cf28a", "#38c85a", "#1a7a34")
PIPEG = ("#8cf6a0", "#25b84a", "#0f6a2a")
STONE = ("#4a4570", "#332f55", "#221f3c")


class Img:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.p = [[None] * w for _ in range(h)]

    def put(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.p[y][x] = c

    def _paint(self, mask, rp, edge, bevel=None):
        if not mask:
            return
        if isinstance(rp, str):
            rp = (rp, rp, rp)
        xs = [m[0] for m in mask]
        ys = [m[1] for m in mask]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        cx, cy = (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2
        rx, ry = max(1, (x1 - x0 + 1) / 2), max(1, (y1 - y0 + 1) / 2)
        for (x, y) in mask:
            if bevel:
                c = rp[1]
                if (x, y - 1) not in mask or (x - 1, y) not in mask:
                    c = rp[0]
                if (x, y + 1) not in mask or (x + 1, y) not in mask:
                    c = rp[2]
            else:
                l = ((x + .5 - cx) / rx + (y + .5 - cy) / ry) / 2
                c = rp[0] if l < -.38 else (rp[2] if l > .30 else rp[1])
            self.put(x, y, c)
        if edge:
            for (x, y) in mask:
                if any((x + dx, y + dy) not in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    self.put(x, y, edge)

    @staticmethod
    def _edge(rp, edge):
        if edge != "auto":
            return edge
        return mix((rp if isinstance(rp, str) else rp[2]), DARK, .55)

    def ellipse(self, cx, cy, rx, ry, rp, edge="auto"):
        mask = {(x, y) for y in range(self.h) for x in range(self.w)
                if ((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1}
        self._paint(mask, rp, self._edge(rp, edge))

    def rect(self, x0, y0, x1, y1, rp, edge="auto", bevel=True):
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        mask = {(x, y) for y in range(y0, y1) for x in range(x0, x1)}
        self._paint(mask, rp, self._edge(rp, edge), bevel=bevel)

    def poly(self, pts, rp, edge="auto"):
        mask = set()
        for y in range(self.h):
            for x in range(self.w):
                px, py = x + .5, y + .5
                inside = False
                j = len(pts) - 1
                for i in range(len(pts)):
                    xi, yi = pts[i]
                    xj, yj = pts[j]
                    if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi:
                        inside = not inside
                    j = i
                if inside:
                    mask.add((x, y))
        self._paint(mask, rp, self._edge(rp, edge))

    def dots(self, pts, c):
        for x, y in pts:
            self.put(x, y, c)

    def blit(self, other, ox, oy):
        for y in range(other.h):
            for x in range(other.w):
                if other.p[y][x]:
                    self.put(ox + x, oy + y, other.p[y][x])

    def outline(self, color=DARK):
        add = []
        for y in range(self.h):
            for x in range(self.w):
                if self.p[y][x] is None and any(
                        0 <= x + dx < self.w and 0 <= y + dy < self.h and self.p[y + dy][x + dx] is not None
                        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    add.append((x, y))
        for x, y in add:
            self.p[y][x] = color

    def export(self):
        colors = []
        for row in self.p:
            for c in row:
                if c and c not in colors:
                    colors.append(c)
        symbols = [c for c in string.ascii_letters + string.digits + "!#$%&()*+,-/:;<=>?@[]^_{|}~"]
        assert len(colors) <= len(symbols), len(colors)
        cmap = {c: symbols[i] for i, c in enumerate(colors)}
        rows = ["".join(cmap[c] if c else "." for c in row) for row in self.p]
        return {"w": self.w, "h": self.h, "rows": rows, "palette": {v: k for k, v in cmap.items()}}


# =====================================================================
# 角色（32x32）
# =====================================================================
def adventurer(cap, overall, shirt, emblem_col):
    im = Img(32, 32)
    # 鞋
    im.ellipse(10.5, 29.2, 5, 2.8, BROWN)
    im.ellipse(21.5, 29.2, 5, 2.8, BROWN)
    # 腿
    im.rect(9, 25, 15, 29, overall)
    im.rect(17, 25, 23, 29, overall)
    # 手臂（襯衫）與手套
    im.ellipse(6, 23.5, 3, 3.6, shirt)
    im.ellipse(26, 23.5, 3, 3.6, shirt)
    # 身體：吊帶褲
    im.ellipse(16, 23.6, 8, 4.6, overall)
    im.rect(8, 21, 11, 24, shirt, edge=None)
    im.rect(21, 21, 24, 24, shirt, edge=None)
    im.rect(12, 19, 20, 27, overall, bevel=True)
    im.rect(11, 18, 14, 22, overall, edge=None)
    im.rect(18, 18, 21, 22, overall, edge=None)
    im.ellipse(12.5, 22, 1.3, 1.3, YELLOW)
    im.ellipse(19.5, 22, 1.3, 1.3, YELLOW)
    im.ellipse(5.4, 27.2, 2.3, 2.3, WHITE)
    im.ellipse(26.6, 27.2, 2.3, 2.3, WHITE)
    # 頭
    im.ellipse(7.8, 14.5, 1.8, 2.4, SKIN)
    im.ellipse(24.2, 14.5, 1.8, 2.4, SKIN)
    im.ellipse(16, 13.5, 8, 7, SKIN)
    im.ellipse(9.5, 11.5, 2.4, 3.2, BROWN)
    im.ellipse(22.5, 11.5, 2.4, 3.2, BROWN)
    # 帽子
    im.ellipse(16, 7.6, 8.8, 5.6, cap)
    im.ellipse(16, 10.9, 9.8, 2.5, (cap[1], cap[2], mix(cap[2], DARK, .35)))
    im.ellipse(16, 6.2, 3.3, 2.9, WHITE)
    im.ellipse(16, 6.3, 1.7, 1.5, emblem_col, edge=None)
    # 臉
    im.ellipse(13, 15, 1.7, 2.2, WHITE, edge=DARK)
    im.ellipse(19, 15, 1.7, 2.2, WHITE, edge=DARK)
    im.dots([(13, 15), (13, 16), (19, 15), (19, 16)], "#243a8a")
    im.ellipse(16, 17.2, 2.6, 1.9, ("#ffd2ac", "#f0a074", "#d68a5e"), edge=None)
    im.ellipse(12.6, 19.3, 3.3, 1.6, BROWN)
    im.ellipse(19.4, 19.3, 3.3, 1.6, BROWN)
    im.outline()
    return im


def princess():
    im = Img(32, 32)
    im.ellipse(16, 17, 10.8, 12.5, GOLDHAIR)                    # 長髮（背景）
    im.poly([(10, 21), (22, 21), (29.5, 31), (2.5, 31)], PINK)  # 裙
    im.rect(3, 29, 29, 32, ("#ffd4ea", "#f98ac0", "#c03a80"), edge=None)
    im.ellipse(16, 25.5, 7.6, 4.8, PINK)
    im.rect(11, 19, 21, 24, PINK, edge=None)
    im.ellipse(7.6, 22, 3, 2.7, ("#ffc4e2", "#f98ac0", "#c8488a"))   # 泡泡袖
    im.ellipse(24.4, 22, 3, 2.7, ("#ffc4e2", "#f98ac0", "#c8488a"))
    im.ellipse(5.8, 25.4, 2.2, 2.4, WHITE)
    im.ellipse(26.2, 25.4, 2.2, 2.4, WHITE)
    im.ellipse(16, 21.8, 1.7, 1.7, BLUE)
    im.ellipse(16, 13.6, 7.4, 6.8, SKIN)                        # 臉
    im.ellipse(16, 8.6, 8.4, 4.2, GOLDHAIR)                     # 瀏海
    im.ellipse(8.6, 15, 2.3, 5.2, GOLDHAIR)
    im.ellipse(23.4, 15, 2.3, 5.2, GOLDHAIR)
    im.poly([(10.5, 8), (11.5, 3), (14, 6), (16, 1.5), (18, 6), (20.5, 3), (21.5, 8)], YELLOW)  # 皇冠
    im.ellipse(16, 5.6, 1.1, 1.1, RED, edge=None)
    im.ellipse(12, 6.6, .9, .9, BLUE, edge=None)
    im.ellipse(20, 6.6, .9, .9, BLUE, edge=None)
    im.ellipse(13, 14.2, 1.5, 2.1, WHITE, edge=DARK)
    im.ellipse(19, 14.2, 1.5, 2.1, WHITE, edge=DARK)
    im.dots([(13, 14), (13, 15), (19, 14), (19, 15)], "#2a62d8")
    im.dots([(12, 12), (18, 12)], DARK)
    im.ellipse(16, 18.3, 1.8, .9, ("#ff8aa8", "#e8486a", "#a82040"), edge=None)
    im.dots([(10, 17), (11, 17), (21, 17), (22, 17)], "#ff9ab8")
    im.outline()
    return im


def mushroom_kid():
    """小型冒險家：蘑菇帽（黃底白點）+ 藍背心。"""
    im = Img(32, 32)
    im.ellipse(12.5, 30, 3.6, 2, BROWN)
    im.ellipse(19.5, 30, 3.6, 2, BROWN)
    im.rect(11, 26.5, 15, 30, WHITE)
    im.rect(17, 26.5, 21, 30, WHITE)
    im.ellipse(9.2, 24.4, 2.1, 2.4, SKIN)
    im.ellipse(22.8, 24.4, 2.1, 2.4, SKIN)
    im.rect(10.5, 20.5, 21.5, 27.5, BLUE)                      # 背心
    im.rect(14, 20.5, 18, 27, WHITE, edge=None)
    im.rect(10.5, 26, 21.5, 27.4, ("#ffe08a", "#f8c81c", "#b88006"), edge=None)   # 腰帶
    im.ellipse(16, 19.6, 6, 4.8, SKIN)                          # 臉
    im.ellipse(16, 10.2, 13.6, 9.4, YELLOW)                     # 蘑菇傘蓋
    im.ellipse(16, 15.6, 13, 2.6, ("#f8c81c", "#d99a0c", "#8a5806"))   # 傘蓋下緣
    im.ellipse(16, 4.8, 4.2, 2.7, WHITE)                        # 白點
    im.ellipse(6.4, 10.4, 3.1, 3.7, WHITE)
    im.ellipse(25.6, 10.4, 3.1, 3.7, WHITE)
    im.ellipse(11.2, 13, 1.7, 1.7, WHITE, edge=None)
    im.ellipse(20.8, 13, 1.7, 1.7, WHITE, edge=None)
    im.ellipse(14, 19.8, 1.2, 1.9, DARK, edge=None)
    im.ellipse(18, 19.8, 1.2, 1.9, DARK, edge=None)
    im.dots([(14, 19), (18, 19)], "#ffffff")
    im.dots([(15, 22), (16, 22), (17, 22)], "#c25a4a")
    im.dots([(12, 21), (20, 21)], "#ff9a8a")
    im.outline()
    return im


# =====================================================================
# 道具圖示（32x32）
# =====================================================================
def icon_slow():
    """慢走：V1.13 改為龜殼（32x32）。綠色圓頂殼、六角形殼片、米白色殼緣、左上的高光。"""
    im = Img(32, 32)
    m = _sphere_mask(im, [(16, 18, 12.5)])
    m = {k: v for k, v in m.items() if k[1] <= 21}                                  # 上半圓頂
    _paint_shaded(im, m, ["#0e4a1c", "#167a2c", "#22a03a", "#46c85a", "#9af0a0"], outline="#0a2a10")
    # 殼片：中央一個六角形＋周圍一圈（深色縫）
    seam = "#0c3a16"
    hexs = [(16, 13), (9, 17), (23, 17), (12, 9), (20, 9)]
    for (hx, hy) in hexs:
        pts = [(hx + 4.2 * math.cos(math.radians(a)), hy + 3.6 * math.sin(math.radians(a))) for a in range(0, 360, 60)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
            for k in range(n + 1):
                t = k / max(1, n)
                x, y = round(x0 + (x1 - x0) * t), round(y0 + (y1 - y0) * t)
                if (x, y) in m:
                    im.put(x, y, seam)
    # 米白色殼緣（下緣一圈）
    im.rect(3, 20, 29, 24, ("#fff8e0", "#ead8a8", "#a8925a"))
    for x in range(5, 28, 4):
        im.put(x, 22, "#c8b07a")
    # 高光
    for (x, y) in [(10, 8), (11, 7), (12, 7), (9, 9), (13, 6), (14, 6)]:
        im.put(x, y, "#e8ffe8")
    # 慢速線
    im.rect(0, 12, 3, 13, TEAL, edge=None)
    im.rect(0, 16, 2, 17, TEAL, edge=None)
    im.outline()
    return im


def icon_regret():
    im = Img(32, 32)
    cx = cy = 15.5
    mask = set()
    for y in range(32):
        for x in range(32):
            dx, dy = x + .5 - cx, y + .5 - cy
            r = math.hypot(dx, dy)
            ang = (math.degrees(math.atan2(dy, dx)) + 360) % 360
            if 8.2 <= r <= 12.6 and not (200 <= ang <= 262):
                mask.add((x, y))
    im._paint(mask, TEAL, mix(TEAL[2], DARK, .55))
    im.poly([(5, 8), (13, 8.5), (8.5, 16)], TEAL)    # 箭頭（逆時針回溯）
    im.outline()
    return im


def icon_knock():
    im = Img(32, 32)
    cx = cy = 15.5
    mask, inner = set(), set()
    for y in range(32):
        for x in range(32):
            dx, dy = x + .5 - cx, y + .5 - cy
            r = math.hypot(dx, dy)
            th = math.atan2(dy, dx)
            if r <= 9.4 + 5.2 * abs(math.cos(4.5 * th)) ** 1.6:
                mask.add((x, y))
    im._paint(mask, ORANGE, mix(ORANGE[2], DARK, .5))
    im.ellipse(15.5, 15.5, 9, 9, YELLOW)
    im.ellipse(16, 17, 6.6, 6, RED)                  # 紅色拳套
    im.ellipse(11.5, 13.5, 2.6, 2.2, RED, edge="auto")
    im.rect(12, 21, 21, 25, WHITE)
    im.outline()
    return im


def icon_risk():
    im = Img(32, 32)
    im.poly([(4, 10), (22, 10), (28, 5), (10, 5)], ("#ff9a8a", "#ee5a48", "#b02a20"))   # 上面
    im.poly([(22, 10), (28, 5), (28, 22), (22, 27)], ("#c8281c", "#a21a12", "#6a0c08"))  # 右面
    im.rect(4, 10, 22, 27, RED)                                                        # 正面
    for (x, y) in [(8.5, 14.5), (17.5, 14.5), (13, 18.5), (8.5, 22.5), (17.5, 22.5)]:
        im.ellipse(x, y, 1.8, 1.8, YELLOW)
    for (x, y) in [(25, 12), (25, 17)]:
        im.ellipse(x, y, 1.0, 1.0, YELLOW, edge=None)
    im.poly([(27, 18), (29, 22), (27, 26), (25, 22)], YELLOW, edge=None)   # 閃光
    im.outline()
    return im


def icon_swap():
    im = Img(32, 32)
    im.rect(4, 7, 20, 13, PURPLE)
    im.poly([(19, 3), (29, 10), (19, 17)], PURPLE)
    im.rect(12, 19, 28, 25, ("#ffb0d8", "#f46fae", "#bf3a7f"))
    im.poly([(13, 15), (3, 22), (13, 29)], ("#ffb0d8", "#f46fae", "#bf3a7f"))
    im.outline()
    return im


def thwomp(size=32, angry=True):
    """大笨石（Thwomp）：灰色石塊、尖刺、憤怒表情。"""
    im = Img(size, size)
    for x in (5, 11, 17, 23):                                       # 上方尖刺
        im.poly([(x, 4.5), (x + 3, 0.2), (x + 6, 4.5)], GRAY)
    for x in (5, 11, 17, 23):                                       # 下方尖刺
        im.poly([(x, 28), (x + 3, 31.8), (x + 6, 28)], GRAY)
    im.rect(2, 3, 30, 29, GRAY)
    im.rect(4, 5, 28, 27, ("#bfc5d0", "#9aa1b0", "#7a8090"), edge=None, bevel=False)
    for (x, y) in [(5, 7), (27, 7), (5, 25), (27, 25)]:             # 鉚釘
        im.ellipse(x, y, 1.5, 1.5, ("#e4e8ef", "#8a91a0", "#4a5060"))
    # 眉毛（憤怒斜眉）
    im.poly([(6, 8), (15, 13), (15, 16), (6, 12.5)], ("#6a7080", "#454a58", "#2a2e3a"))
    im.poly([(26, 8), (17, 13), (17, 16), (26, 12.5)], ("#6a7080", "#454a58", "#2a2e3a"))
    # 眼睛
    im.ellipse(11, 18, 3.4, 3.6, WHITE, edge=DARK)
    im.ellipse(21, 18, 3.4, 3.6, WHITE, edge=DARK)
    im.ellipse(12, 19, 1.5, 1.9, RED, edge=None)
    im.ellipse(20, 19, 1.5, 1.9, RED, edge=None)
    # 嘴 + 尖牙
    im.rect(8, 23, 24, 27, ("#5a2030", "#3a1020", "#1c0810"), edge=DARK, bevel=False)
    for x in (9, 13, 17, 21):
        im.poly([(x, 23), (x + 2.6, 23), (x + 1.3, 26)], WHITE, edge=None)
    im.outline()
    return im


# =====================================================================
# 棋盤素材
# =====================================================================
def brick_fill(im, x0, y0, x1, y1, base, mortar, hi, lo):
    """16x8 磚塊紋理（交錯），帶高光與陰影。"""
    for y in range(y0, y1):
        for x in range(x0, x1):
            row = (y - y0) // 8
            off = 0 if row % 2 == 0 else 8
            lx = (x - x0 + off) % 16
            ly = (y - y0) % 8
            if ly == 0 or lx == 0:
                c = mortar
            elif ly == 1 or lx == 1:
                c = hi
            elif ly == 7:
                c = lo
            else:
                c = base
            im.put(x, y, c)


def cell_tile(base, mortar, hi, lo, frame_hi="#fff1b8", frame_lo="#5a2a0c", grass=True, w=32):
    im = Img(w, w)
    brick_fill(im, 0, 0, w, w, base, mortar, hi, lo)
    if grass:
        g = LEAF
        for y in range(0, 9):
            for x in range(w):
                edge = 6 + (2 if (x // 3) % 2 == 0 else 0) + (1 if (x % 7) == 0 else 0)
                if y < edge:
                    im.put(x, y, g[0] if y < 2 else (g[1] if y < edge - 2 else g[2]))
        for x in range(2, w, 5):
            im.put(x, 1, "#d6ffb8")
    # 外框（以外框區隔每一格）
    for i in range(w):
        im.put(i, 0, DARK); im.put(i, w - 1, DARK)
        im.put(0, i, DARK); im.put(w - 1, i, DARK)
    for i in range(1, w - 1):
        im.put(i, 1, frame_hi); im.put(1, i, frame_hi)
        im.put(i, w - 2, frame_lo); im.put(w - 2, i, frame_lo)
    return im


def wall_tile():
    im = Img(32, 32)
    brick_fill(im, 0, 0, 32, 32, "#2c2650", "#17122c", "#3a336a", "#211c40")
    for (x, y) in [(5, 4), (21, 12), (11, 20), (27, 28)]:
        im.put(x, y, "#463e80")
    return im


def brick_tile():
    im = Img(32, 32)
    brick_fill(im, 0, 0, 32, 32, "#d0702e", "#6e2e0e", "#e89a58", "#a8501a")
    return im


def ladder():
    im = Img(32, 48)
    for rail_x in (5, 22):
        im.rect(rail_x, 0, rail_x + 5, 48, ("#d9a55c", "#a8702e", "#6a4016"))
    for y in range(3, 48, 11):
        im.rect(9, y, 23, y + 4, ("#f0c882", "#c98a3e", "#7a4a1c"))
    im.outline()
    return im


def arrow_up():
    im = Img(24, 24)
    im.poly([(12, 1), (22, 12), (16, 12), (16, 22), (8, 22), (8, 12), (2, 12)], YELLOW)
    im.outline()
    return im


def pipe_cap():
    im = Img(32, 16)
    im.rect(0, 0, 32, 16, PIPEG)
    im.rect(3, 1, 29, 5, ("#0d3a1a", "#06200d", "#020c05"), edge=None, bevel=False)   # 管口開口
    im.rect(3, 5, 29, 6, "#1a8a3a", edge=None)
    im.rect(4, 7, 8, 15, ("#d6ffe0", "#a8f8c0", "#8cf6a0"), edge=None, bevel=False)
    im.rect(22, 7, 28, 15, ("#0f6a2a", "#0f6a2a", "#0f6a2a"), edge=None, bevel=False)
    im.outline()
    return im


def pipe_body():
    im = Img(24, 16)
    for y in range(16):
        for x in range(24):
            c = PIPEG[1]
            if x in (0, 23):
                c = DARK
            elif x in (1, 2):
                c = PIPEG[0]
            elif 3 <= x <= 5:
                c = "#5ee684"
            elif 17 <= x <= 22:
                c = PIPEG[2] if x >= 19 else "#18903a"
            im.put(x, y, c)
    return im


def vine_body():
    im = Img(16, 16)
    for y in range(16):
        x = round(8 + 2.4 * math.sin(2 * math.pi * y / 16))
        im.put(x - 2, y, DARK); im.put(x + 2, y, DARK)
        im.put(x - 1, y, LEAF[0]); im.put(x, y, LEAF[1]); im.put(x + 1, y, LEAF[2])
    # 葉片（上下可銜接）
    for (cx, cy, d) in [(4, 4, -1), (12, 12, 1)]:
        for y in range(cy - 2, cy + 3):
            for x in range(cx - 4, cx + 5):
                if ((x + .5 - cx) / 3.6) ** 2 + ((y + .5 - cy) / 1.9) ** 2 <= 1:
                    c = LEAF[0] if (y < cy and x * d >= cx * d - 2) else LEAF[1]
                    if y > cy:
                        c = LEAF[2] if x * d > cx * d else LEAF[1]
                    im.put(x, y, c)
        for y in range(cy - 3, cy + 4):
            for x in range(cx - 5, cx + 6):
                if 0 <= x < 16 and 0 <= y < 16 and im.p[y][x] is None:
                    near = any(im.p[y + dy][x + dx] in (LEAF[0], LEAF[1], LEAF[2])
                               for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                               if 0 <= y + dy < 16 and 0 <= x + dx < 16)
                    if near and abs(x - cx) > 1:
                        im.put(x, y, DARK)
    return im


def vine_top():
    im = Img(16, 16)
    im.ellipse(8, 9, 5.5, 5.5, LEAF)
    im.ellipse(8, 5, 2.6, 3.4, ("#ffe6f0", "#ff9ac0", "#c04a7a"))   # 花苞
    im.rect(7, 12, 10, 16, LEAF, edge=None)
    im.outline()
    return im


def qblock():
    im = Img(32, 32)
    im.rect(0, 0, 32, 32, ("#ffe27a", "#f6b81c", "#a8680a"), edge=DARK)
    im.rect(2, 2, 30, 30, ("#ffd24a", "#f6b81c", "#c88a0c"), edge=None, bevel=True)
    im.rect(3, 3, 29, 29, ("#ffd24a", "#f2ae14", "#d49a10"), edge=None, bevel=False)
    for (x, y) in [(5, 5), (26, 5), (5, 26), (26, 26)]:
        im.ellipse(x + .5, y + .5, 1.5, 1.5, ("#fff0b0", "#c88a0c", "#6a4008"), edge=None)
    bmp = ["..######..", ".########.", "###....###", "###....###", ".......###", "......###.",
           ".....###..", "....###...", "....###...", "..........", "....###...", "....###..."]
    for dy, row in enumerate(bmp):
        for dx, ch in enumerate(row):
            if ch == "#":
                im.put(11 + dx + 1, 8 + dy + 1, "#8a4a08")
    for dy, row in enumerate(bmp):
        for dx, ch in enumerate(row):
            if ch == "#":
                im.put(11 + dx, 8 + dy, "#ffffff" if dy < 6 else "#fff6d0")
    return im


def castle():
    im = Img(48, 48)
    S = ("#d8dce6", "#aab0c0", "#6c7388")
    R = ("#ff7a66", "#d83a2c", "#8a1a14")
    im.rect(4, 14, 14, 44, S); im.rect(34, 14, 44, 44, S)           # 左右塔
    im.rect(12, 22, 36, 44, S)                                       # 主堡
    for x in (4, 8, 12): im.rect(x, 10, x + 3, 15, S)                # 垛口
    for x in (34, 38, 42): im.rect(x, 10, x + 3, 15, S)
    for x in (13, 19, 25, 31): im.rect(x, 18, x + 4, 23, S)
    im.poly([(2, 14), (9, 1), (16, 14)], R)                          # 紅色尖頂
    im.poly([(32, 14), (39, 1), (46, 14)], R)
    im.rect(8, 0, 9, 2, DARK, edge=None)
    im.rect(21, 28, 27, 44, ("#a86a30", "#6a3c14", "#3a1c08"))        # 城門
    im.ellipse(24, 30, 3, 3, ("#a86a30", "#6a3c14", "#3a1c08"))
    for (x, y) in [(7, 20), (39, 20), (17, 30), (29, 30)]:
        im.rect(x, y, x + 3, y + 5, ("#8ad8f0", "#2a86b8", "#14486a"))
    im.rect(0, 43, 48, 48, ("#7a8098", "#565c72", "#34384a"), edge=None)
    im.outline()
    return im


def flag():
    im = Img(32, 32)
    im.rect(7, 3, 10, 29, ("#fff6c0", "#e8c84a", "#a8801a"))
    im.ellipse(8.5, 3, 2.6, 2.6, YELLOW)
    im.poly([(10, 5), (27, 10), (10, 16)], RED)
    im.ellipse(15, 10.5, 1.8, 1.8, WHITE, edge=None)
    im.rect(3, 28, 15, 32, ("#a8a8b8", "#7a7a8c", "#4a4a5c"))
    im.outline()
    return im


def btn(ok):
    im = Img(24, 24)
    rp = ("#9af09a", "#2fb84a", "#16692a") if ok else ("#ff9a8a", "#e03a2a", "#8a1410")
    im.rect(1, 1, 23, 23, rp)
    if ok:
        im.poly([(5, 12.5), (8.5, 9), (11, 12), (17, 5.5), (20, 9), (11, 18)], WHITE, edge=DARK)
    else:
        im.poly([(5, 8), (8, 5), (12, 9), (16, 5), (19, 8), (15, 12), (19, 16), (16, 19), (12, 15), (8, 19), (5, 16), (9, 12)],
                WHITE, edge=DARK)
    return im


# =====================================================================
# V1.2：赤帽／翠帽重繪（正常比例）、攀爬幀、球蓋姆、隱藏道具與紅門
# =====================================================================
def adventurer2(cap, overall, shirt, emblem_col):
    """正常比例的冒險家（約 2.3 頭身）：頭較小、身體與腿較長。"""
    im = Img(32, 32)
    im.ellipse(12.4, 30, 3.7, 2.1, BROWN)                     # 鞋
    im.ellipse(19.6, 30, 3.7, 2.1, BROWN)
    im.rect(11, 24, 15.6, 29.5, overall)                      # 腿
    im.rect(16.4, 24, 21, 29.5, overall)
    im.ellipse(8.2, 18.6, 2.3, 4.4, shirt)                    # 手臂（襯衫袖）
    im.ellipse(23.8, 18.6, 2.3, 4.4, shirt)
    im.ellipse(7.7, 23, 2.0, 2.0, WHITE)                      # 手套
    im.ellipse(24.3, 23, 2.0, 2.0, WHITE)
    im.ellipse(16, 18.8, 6.2, 5, shirt)                       # 上身
    im.rect(11.5, 18, 20.5, 25, overall)                      # 吊帶褲
    im.rect(11.5, 14.5, 14.3, 19, overall, edge=None)
    im.rect(17.7, 14.5, 20.5, 19, overall, edge=None)
    im.ellipse(12.9, 18.8, 1.0, 1.0, YELLOW, edge=None)
    im.ellipse(19.1, 18.8, 1.0, 1.0, YELLOW, edge=None)
    im.ellipse(9.6, 11.6, 1.3, 1.8, SKIN)                     # 耳
    im.ellipse(22.4, 11.6, 1.3, 1.8, SKIN)
    im.ellipse(16, 9.7, 6.4, 5.8, SKIN)                       # 頭
    im.ellipse(10.8, 9.2, 1.7, 2.6, BROWN)                    # 鬢角
    im.ellipse(21.2, 9.2, 1.7, 2.6, BROWN)
    im.ellipse(16, 6.2, 7.0, 4.6, cap)                        # 帽子
    im.ellipse(16, 9.1, 7.8, 1.9, (cap[1], cap[2], mix(cap[2], DARK, .35)))
    im.ellipse(16, 5.3, 2.4, 2.0, WHITE)
    im.ellipse(16, 5.4, 1.2, 1.0, emblem_col, edge=None)
    im.ellipse(14, 11.3, 1.1, 1.6, WHITE, edge=DARK)          # 臉
    im.ellipse(18, 11.3, 1.1, 1.6, WHITE, edge=DARK)
    im.dots([(14, 11), (14, 12), (18, 11), (18, 12)], "#243a8a")
    im.ellipse(16, 12.9, 1.9, 1.4, ("#ffd2ac", "#f0a074", "#d68a5e"), edge=None)
    im.ellipse(13.7, 14.1, 2.4, 1.1, BROWN)
    im.ellipse(18.3, 14.1, 2.4, 1.1, BROWN)
    im.outline()
    return im


def _raised(im, side, rp_arm, rp_glove=WHITE):
    """舉起的手臂（攀爬用）。side: -1 左、+1 右。"""
    x = 16 + side * 7.4
    im.ellipse(x, 10.5, 2.2, 4.8, rp_arm)
    im.ellipse(x, 5.2, 2.1, 2.1, rp_glove)


def _lower(im, side, rp_arm, rp_glove=WHITE):
    x = 16 + side * 7.4
    im.ellipse(x, 18.5, 2.2, 3.8, rp_arm)
    im.ellipse(x, 22.4, 2.0, 2.0, rp_glove)


def climb_adventurer(cap, overall, shirt, frame):
    im = Img(32, 32)
    lift = (frame == 0)                                        # frame 0：左腳＋右手上
    im.ellipse(12.4, 30 - (3 if lift else 0), 3.7, 2.1, BROWN)
    im.ellipse(19.6, 30 - (0 if lift else 3), 3.7, 2.1, BROWN)
    im.rect(11, 24 - (3 if lift else 0), 15.6, 29.5 - (3 if lift else 0), overall)
    im.rect(16.4, 24 - (0 if lift else 3), 21, 29.5 - (0 if lift else 3), overall)
    _raised(im, 1 if lift else -1, shirt)
    _lower(im, -1 if lift else 1, shirt)
    im.ellipse(16, 18.8, 6.2, 5, shirt)
    im.rect(11.5, 18, 20.5, 25, overall)
    im.poly([(11.5, 14.5), (14.5, 14.5), (20.5, 20), (17.5, 20)], overall, edge=None)   # 背後交叉吊帶
    im.poly([(17.5, 14.5), (20.5, 14.5), (14.5, 20), (11.5, 20)], overall, edge=None)
    im.ellipse(9.6, 11.6, 1.3, 1.8, SKIN)
    im.ellipse(22.4, 11.6, 1.3, 1.8, SKIN)
    im.ellipse(16, 10.2, 6.3, 5.4, BROWN)                      # 後腦（頭髮）
    im.ellipse(16, 6.4, 7.0, 4.8, cap)                         # 帽子（背面）
    im.ellipse(16, 8.9, 6.8, 1.3, (cap[1], cap[2], mix(cap[2], DARK, .35)))
    im.outline()
    return im


def climb_princess(frame):
    im = Img(32, 32)
    lift = (frame == 0)
    im.ellipse(16, 16, 10.8, 13.5, GOLDHAIR)
    im.poly([(10, 21), (22, 21), (29, 31.5), (3, 31.5)], PINK)
    im.rect(3, 29.5, 29, 32, ("#ffd4ea", "#f98ac0", "#c03a80"), edge=None)
    im.ellipse(16, 24.5, 7.4, 4.8, PINK)
    _raised(im, 1 if lift else -1, ("#ffc4e2", "#f98ac0", "#c8488a"))
    _lower(im, -1 if lift else 1, ("#ffc4e2", "#f98ac0", "#c8488a"))
    im.ellipse(16, 22.6, 4, 2.4, BLUE)                          # 背後蝴蝶結
    im.ellipse(12.4, 22.4, 2.2, 2.0, BLUE)
    im.ellipse(19.6, 22.4, 2.2, 2.0, BLUE)
    im.ellipse(16, 11.5, 7.8, 7.6, GOLDHAIR)                    # 後腦長髮
    im.poly([(10.5, 6.5), (11.5, 2.5), (14, 5), (16, 1.2), (18, 5), (20.5, 2.5), (21.5, 6.5)], YELLOW)
    im.outline()
    return im


def climb_mushroom(frame):
    im = Img(32, 32)
    lift = (frame == 0)
    im.ellipse(12.5, 30 - (2 if lift else 0), 3.6, 2, BROWN)
    im.ellipse(19.5, 30 - (0 if lift else 2), 3.6, 2, BROWN)
    im.rect(11, 26.5 - (2 if lift else 0), 15, 30 - (2 if lift else 0), WHITE)
    im.rect(17, 26.5 - (0 if lift else 2), 21, 30 - (0 if lift else 2), WHITE)
    x1 = 16 + (1 if lift else -1) * 6.8
    x2 = 16 + (-1 if lift else 1) * 6.8
    im.ellipse(x1, 11, 2.0, 4.6, SKIN)
    im.ellipse(x1, 6.2, 1.9, 1.9, SKIN)
    im.ellipse(x2, 22, 2.0, 2.6, SKIN)
    im.rect(10.5, 19.5, 21.5, 27.5, BLUE)
    im.rect(10.5, 26, 21.5, 27.4, ("#ffe08a", "#f8c81c", "#b88006"), edge=None)
    im.ellipse(16, 11, 13.6, 9.6, YELLOW)                       # 背面的蘑菇傘蓋
    im.ellipse(16, 16, 12, 2.2, ("#f8c81c", "#d99a0c", "#8a5806"))
    im.ellipse(16, 5, 4.2, 2.7, WHITE)
    im.ellipse(6.4, 11, 3.1, 3.7, WHITE)
    im.ellipse(25.6, 11, 3.1, 3.7, WHITE)
    im.ellipse(16, 12.6, 3.2, 2.6, WHITE, edge=None)
    im.outline()
    return im


def lakitu():
    """球蓋姆：戴護目鏡、乘著雲的龜。（40x32）"""
    im = Img(40, 32)
    CLOUD = ("#ffffff", "#e6ecf8", "#aab4d0")
    im.ellipse(20, 25, 16, 5.2, CLOUD)
    im.ellipse(8, 22.5, 6, 5, CLOUD)
    im.ellipse(32, 22.5, 6, 5, CLOUD)
    im.ellipse(20, 21, 9, 5.6, CLOUD)
    im.ellipse(23.5, 13.5, 8.5, 6.8, GREEN)                    # 龜殼
    im.ellipse(20, 12.6, 6.6, 6.2, ("#f4f8c0", "#d8e690", "#98aa50"))   # 頭
    im.ellipse(17.2, 10.6, 3.3, 3.4, YELLOW)                   # 護目鏡外圈
    im.ellipse(23, 10.6, 3.3, 3.4, YELLOW)
    im.ellipse(17.2, 10.6, 2.2, 2.3, WHITE, edge=DARK)
    im.ellipse(23, 10.6, 2.2, 2.3, WHITE, edge=DARK)
    im.dots([(17, 11), (17, 10), (23, 11), (23, 10)], DARK)
    im.ellipse(20, 15.2, 2.4, 1.3, ORANGE, edge="auto")         # 嘴
    im.rect(10, 9, 14, 11, YELLOW, edge=None)                   # 護目鏡帶
    im.outline()
    return im


def pow_block():
    im = Img(32, 32)
    BL = ("#8ab8ff", "#2f6ae0", "#183a9a")
    im.rect(0, 0, 32, 32, BL, edge=DARK)
    im.rect(2, 2, 30, 30, ("#6a9cff", "#2f6ae0", "#2457c8"), edge=None, bevel=False)
    letters = {
        "P": ["###", "#.#", "###", "#..", "#.."],
        "O": ["###", "#.#", "#.#", "#.#", "###"],
        "W": ["#...#", "#...#", "#.#.#", "#.#.#", ".#.#."],
    }
    x = 3
    for ch in "POW":
        rows = letters[ch]
        for (shadow, col) in ((1, "#0c1f66"), (0, "#ffffff")):
            for dy, row in enumerate(rows):
                for dx, c in enumerate(row):
                    if c == "#":
                        for yy in range(2):
                            for xx in range(2):
                                im.put(x + dx * 2 + xx + shadow, 10 + dy * 2 + yy + shadow, col)
        x += len(rows[0]) * 2 + 2
    for (x, y) in [(4, 4), (27, 4), (4, 27), (27, 27)]:
        im.ellipse(x + .5, y + .5, 1.4, 1.4, ("#d0e4ff", "#7aa6ff", "#2a4fb0"), edge=None)
    return im


def potion():
    im = Img(32, 32)
    GLASS = ("#e8faff", "#a8d8f0", "#5a98c0")
    im.ellipse(16, 21, 9.6, 8.8, GLASS)
    im.rect(13, 6, 19, 14, GLASS)
    im.ellipse(16, 23, 8, 6.8, ("#ffb0e8", "#d44ce0", "#7a1a98"), edge=None)    # 藥水
    im.rect(12, 3, 20, 7, ("#d9a55c", "#a8702e", "#6a4016"))                     # 軟木塞
    im.ellipse(12.4, 18.4, 1.8, 2.6, WHITE, edge=None)
    im.dots([(21, 20), (20, 24), (14, 26)], "#ffe8ff")
    im.outline()
    return im


def radish():
    im = Img(32, 32)
    im.poly([(16, 11), (6, 2), (9, 1), (16, 8)], LEAF)
    im.poly([(16, 11), (16, 0.5), (19, 0.5), (18, 11)], LEAF)
    im.poly([(16, 11), (26, 2), (23, 1), (16, 8)], LEAF)
    WHT = ("#ffffff", "#f4f2ee", "#b8b2a8")
    im.ellipse(16, 17, 8.4, 7.6, WHT)
    im.ellipse(16, 24, 5.4, 7.2, WHT)
    im.ellipse(16, 29.2, 2.2, 2.6, WHT)
    im.rect(10, 10.4, 22, 12.2, ("#c8f0b0", "#8ed070", "#4a8a3a"), edge=None)    # 蘿蔔頭綠圈
    im.dots([(13, 20), (19, 22), (15, 26)], "#d8d2c8")
    im.outline()
    return im


def sprout():
    im = Img(32, 32)
    im.ellipse(16, 29.2, 11, 3.6, ("#b98452", "#7d4c24", "#472810"))              # 土堆
    im.poly([(14, 29), (6, 8), (11, 10), (16, 29)], LEAF)                          # 草葉
    im.poly([(16, 29), (14, 3), (19, 5), (18, 29)], LEAF)
    im.poly([(17, 29), (24, 9), (27, 13), (20, 29)], LEAF)
    im.poly([(15, 29), (3, 17), (6, 20), (16, 29)], ("#b4f89a", "#52d070", "#22803c"))
    im.poly([(18, 29), (28, 19), (25, 24), (17, 29)], ("#b4f89a", "#52d070", "#22803c"))
    im.outline()
    return im


def red_door():
    im = Img(32, 48)
    im.rect(2, 4, 30, 48, ("#a8601c", "#6a3410", "#3a1a08"))                       # 門框
    im.ellipse(16, 8, 14, 7, ("#a8601c", "#6a3410", "#3a1a08"))
    DOOR = ("#ff8a7a", "#e02a1c", "#8a0e08")
    im.rect(5, 8, 27, 48, DOOR)
    im.ellipse(16, 10, 11, 6, DOOR)
    im.rect(8, 14, 24, 26, ("#c81c10", "#b01408", "#780a04"), edge="auto", bevel=True)    # 門板
    im.rect(8, 30, 24, 44, ("#c81c10", "#b01408", "#780a04"), edge="auto", bevel=True)
    im.ellipse(23, 30, 1.9, 1.9, YELLOW)                                              # 門把
    im.poly([(16, 2), (17.6, 5.4), (21, 5.8), (18.4, 8), (19.2, 11.4), (16, 9.6), (12.8, 11.4), (13.6, 8), (11, 5.8), (14.4, 5.4)],
            YELLOW, edge="auto")
    im.outline()
    return im


# =====================================================================
# V1.4：四色傳送門、側面走路、黑暗城堡背景、介面圖示
# =====================================================================
def colored_door(door):
    im = Img(32, 48)
    FRAME = ("#a8601c", "#6a3410", "#3a1a08")
    im.rect(2, 4, 30, 48, FRAME)
    im.ellipse(16, 8, 14, 7, FRAME)
    im.rect(5, 8, 27, 48, door)
    im.ellipse(16, 10, 11, 6, door)
    panel = (mix(door[1], "#000000", .08), door[1], mix(door[2], "#000000", .15))
    im.rect(8, 14, 24, 26, panel, edge="auto", bevel=True)
    im.rect(8, 30, 24, 44, panel, edge="auto", bevel=True)
    im.ellipse(23, 30, 1.9, 1.9, YELLOW)
    im.poly([(16, 2), (17.6, 5.4), (21, 5.8), (18.4, 8), (19.2, 11.4), (16, 9.6), (12.8, 11.4), (13.6, 8), (11, 5.8), (14.4, 5.4)],
            YELLOW, edge="auto")
    im.outline()
    return im


def side_adventurer(cap, overall, shirt, emblem_col, frame):
    """側面（面向右）走路的冒險家。frame 0／1 為兩個步伐。"""
    im = Img(32, 32)
    fwd = (frame == 0)
    # 後腿 / 前腿
    bx, fx = (10.5, 16.2) if fwd else (15.2, 11.2)
    im.rect(int(round(bx)), 24, int(round(bx)) + 4, 28 if fwd else 29, overall)
    im.ellipse(bx + 2.4, 29.4 if fwd else 30, 3.5, 1.9, BROWN)
    im.rect(int(round(fx)), 24, int(round(fx)) + 4, 29, overall)
    im.ellipse(fx + 3, 30, 3.7, 2.0, BROWN)
    # 遠側手臂（在身後）
    ax = 11.4 if fwd else 19.2
    im.ellipse(ax, 19.6, 2.0, 4.0, shirt)
    # 軀幹
    im.ellipse(15.6, 19.2, 5.2, 5.2, shirt)
    im.rect(11.8, 18, 19.6, 25, overall)
    im.rect(12, 14.5, 14.6, 19, overall, edge=None)
    im.ellipse(13.4, 19, 0.9, 0.9, YELLOW, edge=None)
    # 近側手臂（擺動）
    nx = 19.2 if fwd else 11.6
    im.ellipse(nx, 19.2, 2.2, 4.4, shirt)
    im.ellipse(nx + (1 if fwd else -1), 23.4, 1.9, 1.9, WHITE)
    # 頭（側面）
    im.ellipse(12.6, 10.8, 1.2, 1.7, SKIN)
    im.ellipse(12.2, 9.4, 2.4, 3.4, BROWN)
    im.ellipse(16, 9.8, 5.8, 5.6, SKIN)
    im.ellipse(21.6, 11, 1.8, 1.5, ("#ffd2ac", "#f0a074", "#d68a5e"))
    im.ellipse(18.8, 9.4, 1.0, 1.5, WHITE, edge=DARK)
    im.dots([(19, 9), (19, 10)], "#243a8a")
    im.ellipse(20.4, 13.3, 2.6, 1.1, BROWN)
    im.ellipse(15, 6, 6.6, 4.4, cap)
    im.ellipse(20.8, 8.3, 4.6, 1.5, (cap[1], cap[2], mix(cap[2], DARK, .35)))
    im.ellipse(15, 5.2, 2.0, 1.7, WHITE)
    im.ellipse(15, 5.3, 1.0, .8, emblem_col, edge=None)
    im.outline()
    return im


def side_princess(frame):
    im = Img(32, 32)
    sway = 1 if frame == 0 else -1
    im.ellipse(12, 15, 6.4, 11, GOLDHAIR)                                    # 長髮（在身後）
    im.poly([(11, 21), (20, 21), (27 + sway, 31), (5 - sway, 31)], PINK)       # 裙（隨步伐擺動）
    im.rect(4, 29, 28, 32, ("#ffd4ea", "#f98ac0", "#c03a80"), edge=None)
    im.ellipse(15, 24.5, 6, 4.6, PINK)
    nx = 18.6 if frame == 0 else 12
    im.ellipse(nx, 21.4, 2.4, 2.4, ("#ffc4e2", "#f98ac0", "#c8488a"))
    im.ellipse(nx + (1 if frame == 0 else -1), 25, 1.8, 2.0, WHITE)
    im.ellipse(15.6, 22, 1.5, 1.5, BLUE)
    im.ellipse(15.8, 13.2, 5.4, 6.2, SKIN)                                   # 臉（側面）
    im.ellipse(20.8, 14.6, 1.6, 1.4, ("#ffd2ac", "#f0a074", "#d68a5e"), edge=None)
    im.ellipse(15, 8.6, 6.4, 4.2, GOLDHAIR)
    im.ellipse(11.8, 14, 2.2, 5.2, GOLDHAIR)
    im.poly([(11, 8), (12, 3), (14.6, 6), (16.4, 1.6), (18.4, 6), (20.4, 3.2), (21, 8)], YELLOW)
    im.ellipse(16, 5.8, 1.0, 1.0, RED, edge=None)
    im.ellipse(18.6, 12.6, 1.2, 1.9, WHITE, edge=DARK)
    im.dots([(19, 12), (19, 13)], "#2a62d8")
    im.ellipse(20.2, 16.8, 1.4, .8, ("#ff8aa8", "#e8486a", "#a82040"), edge=None)
    im.outline()
    return im


def side_mushroom(frame):
    im = Img(32, 32)
    fwd = (frame == 0)
    bx, fx = (11, 16) if fwd else (15, 12)
    im.rect(bx, 26.5, bx + 3.6, 30 if fwd else 29, WHITE)
    im.ellipse(bx + 2.4, 30.4, 3.3, 1.8, BROWN)
    im.rect(fx, 26.5, fx + 3.6, 30, WHITE)
    im.ellipse(fx + 3, 30.4, 3.5, 1.9, BROWN)
    ax = 11.4 if fwd else 19
    im.ellipse(ax, 24.2, 1.9, 2.3, SKIN)
    im.rect(11, 20.5, 20, 27.5, BLUE)
    im.rect(15, 20.5, 17.4, 27, WHITE, edge=None)
    im.rect(11, 26, 20, 27.4, ("#ffe08a", "#f8c81c", "#b88006"), edge=None)
    nx = 19 if fwd else 11.6
    im.ellipse(nx, 24.4, 2.0, 2.4, SKIN)
    im.ellipse(17.5, 19.6, 5, 4.6, SKIN)                                     # 臉（側面）
    im.ellipse(16, 10.2, 13.2, 9.4, YELLOW)
    im.ellipse(16, 15.6, 12.6, 2.6, ("#f8c81c", "#d99a0c", "#8a5806"))
    im.ellipse(16, 4.8, 4.2, 2.7, WHITE)
    im.ellipse(6.4, 10.4, 3.1, 3.7, WHITE)
    im.ellipse(25.6, 10.4, 3.1, 3.7, WHITE)
    im.ellipse(11.2, 13, 1.7, 1.7, WHITE, edge=None)
    im.ellipse(20.8, 13, 1.7, 1.7, WHITE, edge=None)
    im.ellipse(20.2, 19.8, 1.0, 1.8, DARK, edge=None)
    im.dots([(20, 19)], "#ffffff")
    im.dots([(21, 22), (22, 22)], "#c25a4a")
    im.outline()
    return im


def pillar_shaft():
    im = Img(32, 16)
    for y in range(16):
        for x in range(32):
            c = "#3a3566"
            if x in (0, 31): c = "#14102a"
            elif x in (1, 2): c = "#5a5490"
            elif x in (3, 4): c = "#48427a"
            elif 26 <= x <= 29: c = "#2a2550"
            elif x == 30: c = "#1d1940"
            elif x in (12, 20): c = "#302b58"
            im.put(x, y, c)
    return im


def pillar_cap(base=False):
    im = Img(40, 16)
    S = ("#6a64a4", "#4a4480", "#2a2550")
    if base:
        im.rect(0, 8, 40, 16, S)
        im.rect(4, 0, 36, 9, S)
    else:
        im.rect(0, 0, 40, 8, S)
        im.rect(4, 7, 36, 16, S)
    im.outline()
    return im


def arch_window():
    """V1.11 重繪：50x80 的哥德式拱窗。石塊拼成的拱圈與窗台、鉛條分隔的彩繪玻璃、
    由上往下漸暗的月光、窗外一彎月亮與兩顆星、玻璃上的反光。"""
    W, H = 50, 80
    im = Img(W, H)
    cx, top, spring, bottom = 25, 4, 26, 70          # 拱頂、起拱線、窗台
    R_out, R_in = 23, 15

    def in_arch(x, y, r):
        if y >= spring:
            return abs(x + .5 - cx) <= r
        return ((x + .5 - cx) ** 2 + ((y + .5 - spring) * 1.0) ** 2) <= r * r and y >= spring - r - 1
    # 外圈石塊（拱圈＋側牆），每一塊有亮面、暗面與縫
    stone = ["#2a2648", "#3e3868", "#56508a", "#7470aa", "#9a96c8"]
    for y in range(0, bottom):
        for x in range(W):
            if in_arch(x, y, R_out) and not in_arch(x, y, R_in):
                if y < spring:                              # 拱圈：依角度切成楔形石
                    ang = math.atan2(spring - y - .5, x + .5 - cx)
                    seg = int((ang / math.pi) * 9)
                    edge_a = abs((ang / math.pi) * 9 - round((ang / math.pi) * 9)) < .09
                    d = ((x + .5 - cx) ** 2 + (y + .5 - spring) ** 2) ** .5
                    t = .62 - .5 * ((d - R_in) / (R_out - R_in)) + (.12 if seg % 2 else 0) - .25 * ((x + .5 - cx) / R_out)
                    im.put(x, y, "#1a1636" if edge_a else _dither(stone, max(0, min(1, t)), x, y))
                else:                                       # 側牆：一排排錯開的石磚
                    row = (y - spring) // 6
                    off = 3 if row % 2 else 0
                    seam = (y - spring) % 6 == 5 or (x + off) % 8 == 0
                    t = .55 - .35 * ((x + .5 - cx) / R_out) - .25 * (((y - spring) % 6) / 6)
                    im.put(x, y, "#1a1636" if seam else _dither(stone, max(0, min(1, t)), x, y))
    # 玻璃：月光由上往下漸暗，鉛條分成菱形格
    for y in range(0, bottom):
        for x in range(W):
            if in_arch(x, y, R_in):
                t = (y - (spring - R_in)) / (bottom - (spring - R_in))
                c = mix("#e8f4ff", "#5a78b8", min(1, t * 1.1))
                if (x + y) % 9 == 0 or (x - y) % 9 == 0:
                    c = "#2a2a4e"                           # 鉛條
                im.put(x, y, c)
    # 窗外的月亮與星星（在玻璃上方）
    for y in range(H):
        for x in range(W):
            d1 = ((x + .5 - 31) ** 2 + (y + .5 - 18) ** 2) ** .5
            d2 = ((x + .5 - 33.5) ** 2 + (y + .5 - 16.5) ** 2) ** .5
            if d1 <= 5 and d2 > 4.2 and in_arch(x, y, R_in - 1):
                im.put(x, y, "#fff8d8" if d1 < 4 else "#f0d890")
    for (sx, sy) in [(18, 16), (21, 24)]:
        for (dx, dy) in [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]:
            if in_arch(sx + dx, sy + dy, R_in - 1):
                im.put(sx + dx, sy + dy, "#ffffff" if (dx, dy) == (0, 0) else "#c8dcff")
    # 中央豎框與橫框（石造）
    for y in range(spring - R_in, bottom):
        for x in (24, 25):
            if in_arch(x, y, R_in):
                im.put(x, y, "#3e3868" if x == 25 else "#7470aa")
    for x in range(cx - R_in, cx + R_in + 1):
        for y in (44, 45):
            if in_arch(x, y, R_in):
                im.put(x, y, "#7470aa" if y == 44 else "#3e3868")
    # 玻璃反光（左上斜線）
    for k in range(10):
        for (x, y) in [(14 + k, 50 - k * 2), (15 + k, 50 - k * 2)]:
            if in_arch(x, y, R_in) and im.p[y][x] != "#2a2a4e":
                im.p[y][x] = mix(im.p[y][x], "#ffffff", .45)
    # 窗台（突出的石板）
    im.rect(1, bottom, W - 1, bottom + 5, ("#9a96c8", "#56508a", "#2a2648"))
    im.rect(4, bottom + 5, W - 4, bottom + 9, ("#56508a", "#3e3868", "#1a1636"))
    # 拱心石
    im.poly([(cx - 4, 1), (cx + 4, 1), (cx + 3, 9), (cx - 3, 9)], ("#b4b0dc", "#7470aa", "#3e3868"))
    im.outline("#120e24")
    return im


def ceiling_grate():
    """V1.12：天花板上的排水口鐵格柵（64x24）：石框、鏽鐵條、縫隙透出地面的光、青苔與水漬。"""
    im = Img(64, 24)
    im.rect(0, 0, 64, 24, ("#7470aa", "#56508a", "#2a2648"))                 # 石框
    for x in range(0, 64, 9):
        for y in range(0, 24):
            if y in (0, 23) or (x + y * 3) % 17 == 0:
                im.put(x, y, "#3e3868")
    im.rect(6, 5, 58, 19, ("#fffbe0", "#e8f0d0", "#b8d0b0"), edge="#1a1636", bevel=False)   # 縫隙透出的光
    for bx in range(10, 58, 6):                                                 # 鏽鐵條
        im.rect(bx, 5, bx + 3, 19, ("#a07a5a", "#6a4a36", "#3a2418"), edge=None)
        im.put(bx + 1, 8, "#c88a4a"); im.put(bx + 2, 14, "#c88a4a")
    im.rect(6, 11, 58, 13, ("#a07a5a", "#6a4a36", "#3a2418"), edge=None)
    for (mx, my) in [(2, 20), (3, 21), (4, 21), (60, 2), (61, 3), (59, 21), (60, 21)]:
        im.put(mx, my, "#4a8a3a")                                               # 青苔
    for y in range(19, 24):
        im.put(31, y, "#5a7aa8"); im.put(44, y, "#5a7aa8")                      # 水漬
    im.outline("#120e24")
    return im


def prison_cell():
    """V1.12：牆上的牢房（48x64）：石砌拱門、裡面一片漆黑、生鏽的鐵柵欄與橫條、門鎖。"""
    im = Img(48, 64)
    stone = ("#7470aa", "#56508a", "#2a2648")
    im.rect(0, 10, 48, 64, stone)
    im.ellipse(24, 14, 24, 14, stone)
    for y in range(12, 64, 7):                                                  # 石磚縫
        for x in range(0, 48):
            if y < 63:
                im.put(x, y, "#3e3868") if (x < 5 or x > 42) else None
    for y in range(0, 64):                                                      # 漆黑的牢房內部（上方有一點點微光）
        for x in range(6, 42):
            inside = (y >= 16) or (((x + .5 - 24) / 18) ** 2 + ((y + .5 - 16) / 12) ** 2 <= 1)
            if inside and y >= 4:
                im.put(x, y, mix("#2a2240", "#05030a", min(1, (y - 4) / 22)))
    for bx in range(9, 41, 5):                                                  # 鐵柵欄
        for y in range(5 if 14 <= bx <= 34 else 9, 64):
            if ((bx + .5 - 24) / 18) ** 2 + ((y + .5 - 16) / 12) ** 2 <= 1 or y >= 16:
                im.put(bx, y, "#8a8aa0"); im.put(bx + 1, y, "#4a4a5c")
    for yy in (24, 46):                                                         # 橫條
        for x in range(6, 42):
            im.put(x, yy, "#9a9ab0"); im.put(x, yy + 1, "#4a4a5c")
    im.rect(33, 32, 39, 38, ("#e0b050", "#a87a2a", "#5a3a10"))                  # 門鎖
    im.put(36, 35, "#1a0a00")
    for x in range(36, 42):                                                      # 生鏽痕跡
        im.put(x - 26, 26, "#a0603a")
    im.outline("#120e24")
    return im


def glow_eyes():
    """V1.12：牢房深處的一雙發光眼睛（20x8），貓一樣的細長瞳孔。"""
    im = Img(20, 8)
    for cx in (4.5, 15.5):
        im.ellipse(cx, 4, 3.6, 2.8, ("#fff6a0", "#ffd23a", "#d08a10"), edge="#5a3000")
        for y in range(2, 7):
            im.put(int(cx), y, "#2a1000")
        im.put(int(cx) - 1, 3, "#ffffff")
    return im


def tomb_niche():
    """V1.12：墓穴壁龕（44x40）：凹進牆裡的拱形小龕，裡面放著骷髏頭與骨頭（蠟燭另外疊上去做動畫）。"""
    im = Img(44, 40)
    stone = ("#7470aa", "#56508a", "#2a2648")
    im.rect(0, 12, 44, 40, stone)
    im.ellipse(22, 14, 22, 14, stone)
    for y in range(4, 36):                                                      # 凹進去的陰影
        for x in range(5, 39):
            if y >= 14 or ((x + .5 - 22) / 17) ** 2 + ((y + .5 - 14) / 10) ** 2 <= 1:
                im.put(x, y, mix("#1e1a36", "#0c0a18", (y - 4) / 32))
    im.rect(2, 34, 42, 40, ("#9a96c8", "#56508a", "#2a2648"))                   # 龕的底板
    bone = ("#ffffff", "#e6dfcf", "#a8a090")
    im.ellipse(14, 26, 6, 5.4, bone, edge="#2a1a10")                            # 骷髏頭（側放）
    im.rect(10, 29, 18, 34, bone, edge="#2a1a10")
    for (ex, ey) in [(11, 25), (12, 25), (11, 26), (12, 26), (15, 25), (16, 25), (15, 26), (16, 26)]:
        im.put(ex, ey, "#1a0a08")
    for tx in (11, 13, 15, 17):
        im.put(tx, 31, "#2a1a10")
    im.poly([(20, 32), (36, 30), (36, 32), (20, 34)], bone, edge="#2a1a10")      # 骨頭
    im.ellipse(20, 33, 1.6, 1.8, bone, edge="#2a1a10"); im.ellipse(36, 31, 1.6, 1.8, bone, edge="#2a1a10")
    im.outline("#120e24")
    return im


def candle_sheet():
    """V1.12：蠟燭燃燒，4 幀（每格 10x26）：白蠟、流下的蠟淚、燭芯、搖曳的火焰。"""
    FW, FH = 10, 26
    im = Img(FW * 4, FH)
    for f, (sway, dh) in enumerate([(0, 0), (.6, -1), (-.3, .5), (-.6, -.5)]):
        ox = f * FW
        im.rect(ox + 3, 13, ox + 8, 26, ("#fffaf0", "#ece2cc", "#b8a888"))
        im.put(ox + 3, 15, "#fffaf0"); im.put(ox + 3, 16, "#fffaf0"); im.put(ox + 7, 18, "#ece2cc")   # 蠟淚
        im.put(ox + 5, 12, "#2a1a10"); im.put(ox + 5, 11, "#2a1a10")                                 # 燭芯
        fx = ox + 5.5 + sway
        im.ellipse(fx, 7 + dh * .5, 2.4, 4.4 + dh * .3, ("#ff8a2a", "#e8561c", "#a82410"), edge=None)
        im.ellipse(fx - sway * .3, 8, 1.3, 2.6, ("#fff6c0", "#ffe27a", "#ffb030"), edge=None)
        im.put(int(fx + sway * 1.5), int(2 + dh), "#ff8a2a")
    im.outline()
    return im


def stone_relief():
    """V1.12：遠古石刻浮雕（96x48，原創圖案）：四個小人往右逃、後面一顆有臉的大石頭追著滾，上方太陽與箭頭符號。"""
    im = Img(96, 48)
    im.rect(0, 0, 96, 48, ("#8a86b8", "#66609a", "#3a3466"))
    im.rect(3, 3, 93, 45, ("#5a5490", "#6a64a0", "#8a86b8"), bevel=True)       # 凹陷的刻面（光從左上來，亮暗反過來）
    carve, hi = "#2a2650", "#a8a4d4"
    def line(pts, c=carve):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
            for k in range(n):
                t = k / max(1, n - 1)
                x, y = round(x0 + (x1 - x0) * t), round(y0 + (y1 - y0) * t)
                im.put(x, y, c); im.put(x + 1, y + 1, hi)
    # 追著滾的大石頭（有一張生氣的臉）
    for a in range(0, 360, 8):
        r = math.radians(a)
        im.put(round(18 + 10 * math.cos(r)), round(30 + 10 * math.sin(r)), carve)
    line([(13, 27), (16, 29)]); line([(23, 27), (20, 29)]); line([(14, 34), (22, 34)])
    line([(4, 40), (8, 40)]); line([(4, 36), (7, 36)])                              # 速度線
    # 四個小人（不同的帽子：尖帽、圓帽、皇冠、蘑菇頭）
    for i, hat in enumerate(["cap", "round", "crown", "mush"]):
        x = 38 + i * 13
        for a in range(0, 360, 30):
            r = math.radians(a)
            im.put(round(x + 2.6 * math.cos(r)), round(22 + 2.6 * math.sin(r)), carve)
        line([(x, 25), (x - 1, 32)]); line([(x - 1, 32), (x - 4, 38)]); line([(x - 1, 32), (x + 3, 38)])
        line([(x - 1, 27), (x + 4, 25)]); line([(x - 1, 27), (x - 5, 29)])
        if hat == "cap": line([(x - 3, 19), (x + 4, 19)]); line([(x + 4, 19), (x + 6, 20)])
        elif hat == "round": line([(x - 3, 19), (x, 17), (x + 3, 19)])
        elif hat == "crown": line([(x - 2, 19), (x - 2, 17), (x, 18), (x + 2, 17), (x + 2, 19)])
        else: line([(x - 4, 20), (x - 2, 17), (x + 2, 17), (x + 4, 20)])
    line([(84, 30), (90, 30)]); line([(88, 27), (90, 30), (88, 33)])               # 箭頭（出口）
    for a in range(0, 360, 45):                                                     # 太陽符號
        r = math.radians(a)
        line([(round(30 + 3 * math.cos(r)), round(10 + 3 * math.sin(r))), (round(30 + 6 * math.cos(r)), round(10 + 6 * math.sin(r)))])
    for (cx_, cy_) in [(62, 6), (88, 41)]:                                          # 裂紋
        line([(cx_, cy_), (cx_ + 3, cy_ + 2), (cx_ + 2, cy_ + 5)])
    im.outline("#120e24")
    return im


def torch_sheet():
    """V1.11 重繪：牆上的鐵製火炬座＋火盆，火焰 4 幀（每格 20x40）。CSS 以 steps 依序切換。
    火焰分外焰（紅橘）、內焰（黃）、焰心（白）三層，加上飄起的火星。"""
    FW, FH = 20, 40
    im = Img(FW * 4, FH)
    iron = ("#8a8aa0", "#5a5a72", "#2a2a3a")
    flames = [(0, 0, 1.0), (.7, -1, 1.06), (-.4, .5, .95), (-.8, -.5, 1.03)]   # (左右擺動, 高度變化, 粗細)
    sparks = [[(6, 4), (13, 1)], [(12, 3), (8, 0)], [(5, 2), (14, 5)], [(10, 1), (7, 6)]]
    for f, (sway, dh, fat) in enumerate(flames):
        ox = f * FW
        # 牆上的固定座與斜撐
        im.rect(ox + 8, 30, ox + 12, 40, iron)
        im.rect(ox + 6, 34, ox + 14, 36, iron)
        im.poly([(ox + 9, 30), (ox + 11, 30), (ox + 15, 24), (ox + 13, 24)], iron)
        # 火盆（上寬下窄、邊緣有鉚釘）
        im.poly([(ox + 3, 19), (ox + 17, 19), (ox + 14, 26), (ox + 6, 26)], ("#a8a8bc", "#6a6a82", "#33334a"))
        im.rect(ox + 2, 18, ox + 18, 20, ("#c8c8da", "#8a8aa0", "#44445a"))
        for rx in (5, 10, 15):
            im.put(ox + rx, 22, "#d8d8e8")
        # 火焰
        fx = ox + 10 + sway
        im.ellipse(fx, 11.5 + dh * .5, 5.6 * fat, 8.6 + dh * .4, ("#ff7a2a", "#e8461c", "#a82410"), edge="#6a1408")
        im.poly([(fx - 3, 8), (fx + sway * 1.5, 0 + dh), (fx + 3, 8)], ("#ff7a2a", "#e8461c", "#a82410"), edge=None)
        im.ellipse(fx - sway * .2, 13 + dh * .3, 3.6 * fat, 6 + dh * .3, ("#ffe27a", "#ffb030", "#ff8a1a"), edge=None)
        im.ellipse(fx - sway * .3, 15, 1.8, 3.2, ("#ffffff", "#fff6c0", "#ffe27a"), edge=None)
        for (sx, sy) in sparks[f]:
            im.put(ox + sx, sy, "#ffe27a")
    im.outline()
    return im


def secret_note():
    """V1.13：球蓋姆拋出的泛黃小紙條（24x18）：捲起的角、潦草的字跡、污漬。"""
    im = Img(24, 18)
    im.poly([(1, 2), (21, 0), (23, 15), (2, 17)], ("#fff4c8", "#f0dc96", "#c8a860"), edge="#7a5a22")
    for (y, x0, x1) in [(5, 4, 17), (8, 4, 19), (11, 5, 14)]:
        for x in range(x0, x1):
            if (x * 3 + y) % 5:
                im.put(x, y + (1 if x % 4 == 0 else 0), "#5a3a1a")       # 潦草的字
    im.poly([(18, 12), (22, 12), (21, 16)], ("#e8d088", "#c8a860", "#8a6a2a"), edge="#7a5a22")   # 捲起的角
    for (x, y) in [(6, 14), (7, 14), (7, 13), (15, 3)]:
        im.put(x, y, "#c8a050")                                            # 污漬
    im.outline("#4a3010")
    return im


def skull_sign():
    """V1.11：插在洞邊的木製告示牌（32x44）：木板、木紋、釘子、畫著骷髏頭，表示危險。"""
    im = Img(32, 44)
    wood = ("#d8a060", "#a8682e", "#5a3414")
    im.rect(14, 18, 18, 44, wood)                                    # 木樁
    for y in range(20, 44, 5):
        im.put(15, y, "#7a461a")
    im.poly([(2, 3), (30, 1), (31, 22), (1, 24)], wood)              # 微微歪斜的木板
    for y in (8, 14, 19):
        for x in range(4, 29):
            if (x * 7 + y) % 11 > 2:
                im.put(x, y + (1 if x > 16 else 0), "#8a5424")       # 木紋
    for (nx, ny) in [(4, 4), (27, 3), (4, 21), (28, 20)]:
        im.put(nx, ny, "#d8d8e8"); im.put(nx + 1, ny + 1, "#5a5a72")  # 釘子
    # 骷髏頭（白骨＋黑眼窩＋牙齒），下方交叉的骨頭
    im.ellipse(16, 10, 6.2, 5.4, ("#ffffff", "#ece6d8", "#b8b0a0"), edge="#2a1a10")
    im.rect(12, 13, 21, 17, ("#ffffff", "#ece6d8", "#b8b0a0"), edge="#2a1a10")
    for (ex, ey) in [(13, 9), (14, 9), (13, 10), (14, 10), (18, 9), (19, 9), (18, 10), (19, 10)]:
        im.put(ex, ey, "#1a0a08")
    im.put(16, 12, "#1a0a08")
    for tx in (13, 15, 17, 19):
        im.put(tx, 15, "#2a1a10")
    bone = ("#ffffff", "#ece6d8", "#b8b0a0")
    im.poly([(7, 17), (9, 16), (25, 21), (23, 22)], bone, edge="#2a1a10")      # 交叉的骨頭（兩端有骨節）
    im.poly([(23, 16), (25, 17), (9, 22), (7, 21)], bone, edge="#2a1a10")
    for (bx, by) in [(7, 16), (25, 16), (7, 22), (25, 22)]:
        im.ellipse(bx, by, 1.8, 1.6, bone, edge="#2a1a10")
    im.ellipse(16, 10, 6.2, 5.4, ("#ffffff", "#ece6d8", "#b8b0a0"), edge="#2a1a10")   # 骷髏頭畫在骨頭上面
    im.rect(12, 13, 21, 17, ("#ffffff", "#ece6d8", "#b8b0a0"), edge="#2a1a10")
    for (ex, ey) in [(13, 9), (14, 9), (13, 10), (14, 10), (18, 9), (19, 9), (18, 10), (19, 10)]:
        im.put(ex, ey, "#1a0a08")
    im.put(16, 12, "#1a0a08")
    for tx in (13, 15, 17, 19):
        im.put(tx, 15, "#2a1a10")
    im.outline("#2a1408")
    return im


def chain():
    im = Img(12, 16)
    for y in range(16):
        if y % 8 < 5:
            for x in (4, 7):
                im.put(x, y, "#8a8aa0")
            im.put(3, y, DARK); im.put(8, y, DARK)
        else:
            for x in range(4, 8):
                im.put(x, y, "#8a8aa0")
            for x in (3, 8):
                im.put(x, y, DARK)
    return im


def banner():
    im = Img(24, 48)
    im.rect(0, 0, 24, 5, ("#d9a55c", "#a8702e", "#6a4016"))
    im.poly([(2, 5), (22, 5), (22, 44), (12, 36), (2, 44)], ("#ff6a5a", "#b01c14", "#6a0c08"))
    im.poly([(12, 12), (14, 17), (19, 17.6), (15.4, 21), (16.4, 26), (12, 23.4), (7.6, 26), (8.6, 21), (5, 17.6), (10, 17)], YELLOW, edge="auto")
    im.outline()
    return im


def floor_tile():
    im = Img(32, 32)
    for y in range(32):
        for x in range(32):
            c = "#2a2548"
            if y in (0, 16) or x in (0, 16 if y < 16 else 0):
                c = "#14102a"
            elif y in (1, 17):
                c = "#3a3566"
            elif y in (15, 31):
                c = "#201c3c"
            im.put(x, y, c)
    return im


def ui_item_icon():
    """左側按鈕：道具袋。"""
    im = Img(32, 32)
    im.ellipse(16, 20, 10, 9.5, ("#ffb070", "#d9742f", "#8a3f14"))
    im.rect(11, 8, 21, 13, ("#ffb070", "#d9742f", "#8a3f14"))
    im.rect(9, 6, 23, 10, ("#e8d6a0", "#cdb36a", "#8c7430"))
    im.poly([(16, 14), (17.6, 18), (22, 18.4), (18.6, 21), (19.6, 25), (16, 23), (12.4, 25), (13.4, 21), (10, 18.4), (14.4, 18)], YELLOW, edge="auto")
    im.outline()
    return im


def ui_move_icon():
    """右側按鈕：直接移動（腳印箭頭）。"""
    im = Img(32, 32)
    im.poly([(3, 12), (17, 12), (17, 5), (30, 16), (17, 27), (17, 20), (3, 20)], ("#9af09a", "#2fb84a", "#16692a"))
    im.outline()
    return im


# =====================================================================
# V1.7：選角場景（晴天地面）、過場、結局用的圖
# =====================================================================
GOLD = ("#fff6a8", "#f8c81c", "#b07a08")


def coin(frame):
    """旋轉的金幣：0 正面、1 斜、2 側面、3 斜（另一邊）。"""
    im = Img(16, 16)
    rx = [6.5, 4.2, 1.6, 4.2][frame]
    im.ellipse(8, 8, rx, 7.2, GOLD)
    if frame in (0, 1, 3):
        w = max(1, int(round(rx / 3)))
        im.rect(8 - w // 2 - (1 if frame == 0 else 0), 4, 8 + (w + 1) // 2 + (1 if frame == 0 else 0) - 0, 12, ("#c88a0c", "#c88a0c", "#c88a0c"), edge=None, bevel=False)
        im.put(int(8 - rx / 2), 5, "#ffffff")
    im.outline()
    return im


def ground_top():
    """金牌馬力歐風的地表：草皮＋泥土（簡潔、可左右銜接）。"""
    im = Img(16, 16)
    for y in range(16):
        for x in range(16):
            c = "#d8925a" if y >= 5 else "#5ad04a"
            if y == 4 or (y == 5 and x % 4 == 1):
                c = "#2c8a32"
            if y in (0,):
                c = "#9cf07a"
            if y >= 6 and (x * 7 + y * 3) % 11 == 0:
                c = "#b06a38"
            if y == 15:
                c = "#c27a44"
            im.put(x, y, c)
    for x in range(0, 16, 4):
        im.put(x, 1, "#9cf07a"); im.put(x + 2, 2, "#3fb03a")
    return im


def ground_fill():
    im = Img(16, 16)
    for y in range(16):
        for x in range(16):
            c = "#d8925a"
            if (x * 7 + y * 3) % 11 == 0 or (x * 5 + y * 13) % 17 == 0:
                c = "#b06a38"
            im.put(x, y, c)
    return im


def cloud():
    im = Img(32, 18)
    W = ("#ffffff", "#ffffff", "#c8e4ff")
    im.ellipse(9, 11, 7, 6, W); im.ellipse(17, 8, 8, 7.5, W); im.ellipse(25, 11, 6.5, 6, W)
    im.rect(5, 11, 28, 17, W, edge=None, bevel=False)
    for x in range(5, 28):
        im.put(x, 16, "#c8e4ff")
    im.outline("#5a8ad8")
    return im


def hill():
    im = Img(64, 32)
    H = ("#8ce87a", "#4cc048", "#2a8a34")
    im.ellipse(32, 32, 31, 30, H)
    for (x, y) in [(22, 14), (40, 18), (30, 24), (16, 26), (46, 27)]:
        im.ellipse(x, y, 1.6, 2.6, ("#1e6a28", "#1e6a28", "#1e6a28"), edge=None)
    return im


def bush():
    im = Img(32, 14)
    B = ("#8ce87a", "#38c040", "#1e7a2a")
    im.ellipse(8, 9, 7, 6, B); im.ellipse(16, 7, 7.5, 7, B); im.ellipse(24, 9, 7, 6, B)
    im.rect(2, 9, 30, 14, B, edge=None, bevel=False)
    im.outline()
    return im


def star():
    """無敵星星（顏色在前端以濾鏡循環變換）。"""
    im = Img(16, 16)
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 7.6 if i % 2 == 0 else 3.4
        pts.append((8 + r * math.cos(a), 8.6 + r * math.sin(a)))
    im.poly(pts, ("#fffbd0", "#ffd21c", "#d08a06"))
    im.rect(6, 7, 7, 10, DARK, edge=None, bevel=False); im.rect(9, 7, 10, 10, DARK, edge=None, bevel=False)
    im.outline()
    return im


def coin_pile():
    """閃閃發光的金幣山。"""
    im = Img(64, 32)
    im.poly([(1, 31), (10, 18), (22, 8), (32, 3), (42, 8), (54, 18), (63, 31)], GOLD)
    for (x, y) in [(18, 22), (30, 14), (40, 22), (26, 26), (48, 27), (12, 28), (34, 8), (22, 16), (44, 14)]:
        im.ellipse(x, y, 3.2, 2.4, ("#fffbd0", "#ffd84a", "#c88a0c"))
    for (x, y) in [(31, 6), (20, 20), (44, 18)]:
        im.put(x, y, "#ffffff"); im.put(x + 1, y, "#ffffff")
    im.outline()
    return im


def used_block():
    """隱形磚塊被頂到後現形的樣子（已用過的方塊）。"""
    im = Img(32, 32)
    im.rect(0, 0, 32, 32, ("#d89a5a", "#a8642a", "#5a3010"), edge=DARK)
    im.rect(3, 3, 29, 29, ("#c27e40", "#a8642a", "#7a4418"), edge=None, bevel=True)
    for (x, y) in [(5, 5), (26, 5), (5, 26), (26, 26)]:
        im.ellipse(x + .5, y + .5, 1.5, 1.5, ("#f0c088", "#7a4418", "#3a1c08"), edge=None)
    return im


# =====================================================================
# V1.8：精緻化的地面／天空／樹林／城堡／旗幟／星星（較高解析度，前端以 2 倍顯示）
# =====================================================================
BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def _dither(pal, v, x, y):
    """v∈[0,1] → 調色盤中的顏色（4x4 有序抖動，讓漸層像 16-bit 遊戲）。"""
    n = len(pal) - 1
    f = max(0.0, min(1.0, v)) * n
    i = int(f)
    if i >= n:
        return pal[n]
    return pal[i + 1] if (f - i) > (BAYER4[y % 4][x % 4] + .5) / 16 else pal[i]


def _sphere_mask(im, circles):
    mask = {}
    for (cx, cy, r) in circles:
        for y in range(max(0, int(cy - r - 1)), min(im.h, int(cy + r + 2))):
            for x in range(max(0, int(cx - r - 1)), min(im.w, int(cx + r + 2))):
                d = ((x + .5 - cx) ** 2 + (y + .5 - cy) ** 2) ** .5
                if d <= r:
                    nx, ny = (x + .5 - cx) / r, (y + .5 - cy) / r
                    nz = max(0.0, 1 - nx * nx - ny * ny) ** .5
                    light = -.45 * nx - .62 * ny + .64 * nz
                    if (x, y) not in mask or light > mask[(x, y)]:
                        mask[(x, y)] = light
    return mask


def _paint_shaded(im, mask, pal, lo=-.55, hi=1.0, outline=None):
    for (x, y), l in mask.items():
        im.put(x, y, _dither(pal, (l - lo) / (hi - lo), x, y))
    if outline:
        for (x, y) in mask:
            if any((x + dx, y + dy) not in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                im.put(x, y, outline)


def _rnd(seed):
    st = [seed]

    def r():
        st[0] = (st[0] * 1103515245 + 12345) & 0x7fffffff
        return st[0] / 0x7fffffff
    return r


DIRT = ["#7a4422", "#9a5a30", "#b8723e", "#cf8a4e", "#e4a462"]


def _dirt(im, y0, y1, seed, dark=0.0, wrap=True):
    r = _rnd(seed)
    for y in range(y0, y1):
        for x in range(im.w):
            v = .62 - dark + .06 * math.sin((x * .7 + y * 1.3)) * .5
            im.put(x, y, _dither(DIRT, v, x, y))
    for _ in range(9):                                   # 小石子（可左右銜接）
        cx, cy = r() * im.w, y0 + 2 + r() * (y1 - y0 - 4)
        rx, ry = 1.2 + r() * 1.6, 1 + r() * 1.1
        for y in range(int(cy - 3), int(cy + 4)):
            for x in range(int(cx - 4), int(cx + 5)):
                xx = x % im.w if wrap else x
                if not (y0 <= y < y1) or not (0 <= xx < im.w):
                    continue
                d = ((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2
                if d <= 1:
                    c = "#f0c48a" if (y + .5 < cy - ry * .2 and x + .5 < cx) else ("#8a5028" if y + .5 > cy + ry * .3 else "#d89a5e")
                    im.put(xx, y, c)
                elif d <= 1.6 and y + .5 > cy:
                    im.put(xx, y, "#7a4422")


GRASS = ["#1d5a24", "#2a7a2e", "#3e9e38", "#5cc046", "#8ee05a", "#c4f48a"]


def ground_top2():
    """草地地表（32x32，顯示為 64px）：起伏的草尖、葉片紋理、垂下的草緣、層次分明的泥土與小石子。"""
    im = Img(32, 32)
    _dirt(im, 9, 32, 11)
    r = _rnd(5)
    top = [2 + int(1.2 * math.sin(x * .8) + 1.2 * math.sin(x * .33 + 1)) for x in range(32)]
    for x in range(32):
        for y in range(top[x], 10):
            v = .78 - (y - top[x]) * .07
            if (x + y * 2) % 7 == 0:
                v += .18
            im.put(x, y, _dither(GRASS, v, x, y))
        im.put(x, top[x], GRASS[5] if x % 3 else GRASS[4])
    for x in range(0, 32, 4):                            # 草尖
        h = 1 + (x * 7) % 3
        for k in range(h):
            im.put(x + (k % 2), top[x] - 1 - k, GRASS[4] if k else GRASS[3])
    # 垂下的草緣（鋸齒）與陰影
    for x in range(32):
        d = 10 + (2 if x % 6 in (1, 2) else (1 if x % 6 in (0, 3) else 0))
        for y in range(9, d):
            im.put(x, y, GRASS[2] if y < d - 1 else GRASS[1])
        im.put(x, d, "#5a2e14")
        if x % 6 in (1, 2):
            im.put(x, d + 1, "#7a4422")
    return im


def ground_fill2():
    im = Img(32, 32)
    _dirt(im, 0, 32, 23)
    return im


def pit_fill():
    """空隙（洞）內壁：比地面更深的泥土，越往下越暗。"""
    im = Img(32, 32)
    PIT = ["#140a06", "#24120a", "#3a1e10", "#4e2a16", "#62361c"]
    r = _rnd(31)
    for y in range(32):
        for x in range(32):
            v = .55 + .12 * math.sin(x * .9 + y * .4)
            im.put(x, y, _dither(PIT, v, x, y))
    for _ in range(6):
        cx, cy = r() * 32, r() * 32
        for k in range(5):
            im.put(int(cx + k) % 32, int(cy + k * .5) % 32, "#24120a")
    return im


def cloud2():
    """蓬鬆的雲（64x32）：多球體疊合＋有序抖動陰影＋柔和藍色外框。"""
    im = Img(64, 32)
    pal = ["#9cb4e4", "#bccff2", "#d8e4fa", "#eef4ff", "#ffffff"]
    circles = [(14, 21, 9), (26, 15, 11.5), (40, 13, 12.5), (52, 20, 9.5), (33, 23, 9), (20, 24, 7), (46, 24, 7)]
    m = _sphere_mask(im, circles)
    m = {k: v for k, v in m.items() if k[1] < 31}
    _paint_shaded(im, m, pal, lo=-.4, hi=.85, outline="#7a96d0")
    for x in range(8, 58):                               # 底部平整的陰影線
        if (x, 30) in m:
            im.put(x, 30, "#7a96d0")
    return im


def hill2():
    """遠方山丘（128x64）。"""
    im = Img(128, 64)
    pal = ["#2a7a3e", "#3a9448", "#4eae52", "#68c45e", "#8ad870", "#b0ea8c"]
    m = {}
    for y in range(64):
        for x in range(128):
            nx, ny = (x + .5 - 64) / 62, (y + .5 - 66) / 62
            if nx * nx + ny * ny <= 1:
                nz = max(0, 1 - nx * nx - ny * ny) ** .5
                m[(x, y)] = -.5 * nx - .45 * ny + .55 * nz
    _paint_shaded(im, m, pal, lo=-.3, hi=.9, outline="#1d5a2e")
    r = _rnd(9)
    for _ in range(14):                                  # 小灌木點綴
        x, y = int(20 + r() * 88), int(18 + r() * 40)
        if (x, y) in m and (x + 3, y + 2) in m:
            for (dx, dy, c) in [(0, 0, "#2a7a3e"), (1, 0, "#2a7a3e"), (2, 0, "#2a7a3e"), (1, -1, "#3a9448"), (0, 1, "#1d5a2e"), (1, 1, "#1d5a2e"), (2, 1, "#1d5a2e")]:
                im.put(x + dx, y + dy, c)
    return im


def bush2():
    """草叢（64x28）：葉團、亮面葉片、深色葉縫。"""
    im = Img(64, 28)
    pal = ["#1a5a22", "#267a2c", "#38a03a", "#56c04a", "#86dc66", "#b6f08e"]
    circles = [(10, 18, 8), (22, 13, 10), (36, 11, 11), (50, 15, 9.5), (58, 20, 6), (30, 20, 8)]
    m = _sphere_mask(im, circles)
    m = {k: v for k, v in m.items() if k[1] <= 26}
    _paint_shaded(im, m, pal, lo=-.5, hi=.95, outline="#123e18")
    r = _rnd(17)
    for _ in range(22):                                  # 葉片紋理
        x, y = int(r() * 64), int(r() * 26)
        if (x, y) in m and (x + 2, y) in m and m[(x, y)] > .1:
            im.put(x, y, "#b6f08e"); im.put(x + 1, y, "#86dc66"); im.put(x + 1, y + 1, "#267a2c")
    for x in range(64):
        if (x, 26) in m:
            im.put(x, 26, "#123e18")
    return im


def tree_far():
    """最遠的樹林剪影（48x96，淡藍綠）。"""
    im = Img(48, 96)
    pal = ["#5c9a92", "#6aaa9e", "#7cbaa8", "#92caba"]
    m = {}
    for y in range(96):
        for x in range(48):
            cy = y / 96
            w = 4 + cy * 20 + 3 * math.sin(y * .55)
            if abs(x + .5 - 24) <= w and y >= 4:
                m[(x, y)] = -.6 * (x + .5 - 24) / max(1, w) + .1
    _paint_shaded(im, m, pal, lo=-.6, hi=.7)
    return im


def tree_mid():
    """中景的樹（64x112）：圓潤樹冠、樹幹、葉團陰影。"""
    im = Img(64, 112)
    for y in range(70, 112):                             # 樹幹
        for x in range(26, 38):
            v = .25 + (37 - x) / 14
            im.put(x, y, _dither(["#3a2010", "#5a3418", "#7a4a22", "#9a6232"], v * .8, x, y))
    for (x0, y0) in [(24, 80), (38, 86)]:
        for k in range(8):
            im.put(x0 - k if x0 < 32 else x0 + k, y0 - k // 2, "#5a3418")
    pal = ["#14482a", "#1d5e32", "#2a783c", "#3a9448", "#54ae56", "#7cc86a"]
    circles = [(32, 26, 19), (16, 44, 15), (48, 44, 15), (24, 62, 14), (42, 62, 14), (32, 48, 17)]
    m = _sphere_mask(im, circles)
    _paint_shaded(im, m, pal, lo=-.55, hi=.95, outline="#0e3a1e")
    r = _rnd(41)
    for _ in range(40):
        x, y = int(r() * 64), int(r() * 80)
        if (x, y) in m and m[(x, y)] > .15 and (x + 1, y + 1) in m:
            im.put(x, y, "#9ee08a"); im.put(x + 1, y + 1, "#2a783c")
    return im


def forest_band(seed, pal, outline, h=72):
    """可左右銜接的樹林帶（128 x h）：一排圓潤樹冠，越往下越暗。"""
    im = Img(128, h)
    r = _rnd(seed)
    circles = []
    x = 0
    while x < 128 + 16:
        rr = 10 + r() * 9
        circles.append((x, 8 + rr + r() * 10, rr))
        x += rr * 1.25
    full = []
    for (cx, cy, rr) in circles:                         # 左右各複製一份，確保銜接
        full += [(cx, cy, rr), (cx - 128, cy, rr), (cx + 128, cy, rr)]
    m = _sphere_mask(im, full)
    for y in range(h):
        for xx in range(128):
            if y > h * .55:
                m.setdefault((xx, y), -.2 - (y - h * .55) / h)
    _paint_shaded(im, m, pal, lo=-.7, hi=.9)
    if outline:
        for (xx, y) in list(m):
            if (xx, y - 1) not in m and y > 0:
                im.put(xx, y, outline)
    return im


def castle_big():
    """雲上的白色大城堡（96x96，顯示為 4 倍）。中央主塔頂端（x=48, y=8）放旗桿。"""
    im = Img(96, 96)
    STONE = ["#8a90a8", "#a8aec4", "#c8cede", "#e4e8f2", "#ffffff"]
    ROOF = ["#1e3a8a", "#2a52b8", "#3a70e0", "#6a9cff", "#a8c8ff"]

    def wall(x0, y0, x1, y1, seed):
        for y in range(y0, y1):
            for x in range(x0, x1):
                v = .72 - (x - x0) / max(1, (x1 - x0)) * .38
                row = (y - y0) // 4
                mortar = (y - y0) % 4 == 3 or ((x - x0 + (4 if row % 2 else 0)) % 8 == 7)
                c = _dither(STONE, v, x, y)
                if mortar:
                    c = STONE[1] if v > .5 else STONE[0]
                im.put(x, y, c)
        for y in range(y0, y1):
            im.put(x0, y, "#5a6078"); im.put(x1 - 1, y, "#5a6078")

    def crenel(x0, x1, y):
        for x in range(x0, x1, 6):
            wall(x, y - 4, min(x + 4, x1), y, 0)

    def cone(cx, base_y, half, h):
        for y in range(base_y - h, base_y):
            t = (y - (base_y - h)) / h
            w = half * t
            for x in range(int(cx - w), int(cx + w) + 1):
                v = .85 - (x - (cx - w)) / max(1, 2 * w) * .6
                im.put(x, y, _dither(ROOF, v, x, y))
            if w >= 1:
                im.put(int(cx - w), y, "#14286a"); im.put(int(cx + w), y, "#14286a")
        for x in range(int(cx - half), int(cx + half) + 1):
            im.put(x, base_y, "#14286a")

    def window(x, y, w=4, h=7):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                arch = yy - y < 2 and (xx == x or xx == x + w - 1)
                if not arch:
                    im.put(xx, yy, "#2a3a6a" if yy < y + 3 else "#1a2448")
        im.put(x + 1, y + 2, "#8ac8ff")

    wall(8, 34, 26, 92, 1); crenel(8, 26, 34); cone(17, 30, 11, 22)        # 左塔
    wall(70, 34, 88, 92, 2); crenel(70, 88, 34); cone(79, 30, 11, 22)      # 右塔
    wall(22, 52, 74, 92, 3); crenel(22, 74, 52)                             # 城牆
    wall(36, 24, 60, 56, 4); crenel(36, 60, 24); cone(48, 20, 13, 14)      # 中央主塔
    for (x, y) in [(15, 44), (77, 44), (15, 62), (77, 62), (42, 32), (50, 32), (30, 62), (62, 62)]:
        window(x, y)
    for y in range(66, 92):                                                 # 城門
        for x in range(40, 56):
            if y < 70 and abs(x + .5 - 48) > (8 - (70 - y) * 1.6):
                continue
            im.put(x, y, "#5a3418" if (x - 40) % 4 else "#3a2010")
    for x in range(40, 56):
        im.put(x, 66, "#5a6078")
    for x in range(4, 92):                                                  # 地基
        for y in range(92, 96):
            im.put(x, y, _dither(STONE, .35, x, y))
    im.outline("#3a4058")
    return im


def flag_frame(col, f):
    """隨風飄動的旗幟（32x22），4 幀。"""
    im = Img(32, 22)
    base = rgb(col)
    pal = [hexc(tuple(c * .45 for c in base)), hexc(tuple(c * .7 for c in base)), col,
           hexc(tuple(min(255, c * 1.12 + 30) for c in base)), hexc(tuple(min(255, c * .6 + 120) for c in base))]
    ph = f * math.pi / 2
    for x in range(30):
        off = 2.2 * math.sin(x * .32 - ph) * (x / 29)
        shade = math.cos(x * .32 - ph)
        y0, y1 = 2 + off, 19 + off - x * .12
        for y in range(int(round(y0)), int(round(y1))):
            v = .55 + .32 * shade - (y - y0) / 40
            im.put(x, y, _dither(pal, v, x, y))
    # 白色星形徽章
    cx, cy = 13, 10.5 + 2.2 * math.sin(13 * .32 - ph) * (13 / 29)
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = 4.6 if i % 2 == 0 else 2.0
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    im.poly(pts, ("#ffffff", "#ffffff", "#e8e8f0"), edge=None)
    im.outline(hexc(tuple(c * .3 for c in base)))
    return im


def flagpole():
    im = Img(6, 100)
    for y in range(6, 100):
        for x in range(1, 5):
            im.put(x, y, ["#8a8a9a", "#e8e8f0", "#c8c8d4", "#7a7a8a"][x - 1])
    im.ellipse(3, 3.2, 2.9, 2.9, ("#fff6a8", "#f8c81c", "#a87806"))
    im.outline("#3a3a48")
    return im


def star2():
    """無敵星星（32x32）：圓潤的五角形、細外框、柔和的高光與可愛的眼睛。"""
    im = Img(32, 32)
    pal = ["#e08a10", "#f4a818", "#ffc828", "#ffe25a", "#fff4a8", "#ffffff"]
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = 15 if i % 2 == 0 else 7.6
        pts.append((16 + rr * math.cos(a), 17 + rr * math.sin(a)))
    mask = set()
    for y in range(32):
        for x in range(32):
            px, py = x + .5, y + .5
            inside = False
            j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]; xj, yj = pts[j]
                if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi:
                    inside = not inside
                j = i
            if inside:
                mask.add((x, y))
    # 磨圓尖角：去掉只有 1～2 個鄰居的像素
    for _ in range(2):
        mask = {p for p in mask if sum((p[0] + dx, p[1] + dy) in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) >= 2}
    m = {}
    for (x, y) in mask:
        m[(x, y)] = -.55 * (x + .5 - 16) / 15 - .7 * (y + .5 - 17) / 15
    _paint_shaded(im, m, pal, lo=-.8, hi=.8, outline="#c86a10")
    for (x, y) in [(12, 9), (13, 9), (12, 10)]:
        im.put(x, y, "#ffffff")
    for ex in (13, 19):                                  # 眼睛
        for y in range(14, 19):
            im.put(ex, y, "#3a2410"); im.put(ex + 1, y, "#3a2410")
        im.put(ex, 14, "#ffffff")
    return im


def sprout_frame(f):
    """草（32x32）4 幀：葉片尖端依序隨風擺動。"""
    im = Img(32, 32)
    im.ellipse(16, 29.2, 11, 3.6, ("#b98452", "#7d4c24", "#472810"))
    sway = [0, 1.6, 2.6, 1.2][f]
    L2 = ("#b4f89a", "#52d070", "#22803c")
    blades = [((14, 29), (6, 8), (11, 10), (16, 29), LEAF, 1.0), ((16, 29), (14, 3), (19, 5), (18, 29), LEAF, 1.3),
              ((17, 29), (24, 9), (27, 13), (20, 29), LEAF, 0.9), ((15, 29), (3, 17), (6, 20), (16, 29), L2, 0.6),
              ((18, 29), (28, 19), (25, 24), (17, 29), L2, 0.6)]
    for (a, b, c, d, col, k) in blades:
        dx = sway * k
        im.poly([a, (b[0] + dx, b[1] + abs(dx) * .3), (c[0] + dx, c[1] + abs(dx) * .3), d], col)
    im.outline()
    return im


def lakitu2():
    """球蓋姆（56x48）：黃皮膚、綠色龜殼與白色殼緣、黑框護目鏡，坐在笑臉的雲上，手持釣竿。
    釣竿頂端在 (2, 2)。"""
    im = Img(56, 48)
    CLOUD = ["#9cb4e4", "#c8d8f6", "#eef4ff", "#ffffff"]
    m = _sphere_mask(im, [(18, 38, 9), (30, 35, 11), (42, 38, 9), (30, 41, 9), (13, 41, 5), (48, 41, 5)])
    m = {k: v for k, v in m.items() if k[1] <= 46}
    # 釣竿（在身體後面）
    for t in range(0, 101):
        x = 2 + (24 - 2) * t / 100
        y = 2 + (25 - 2) * t / 100
        im.put(int(round(x)), int(round(y)), "#7a4a22")
        im.put(int(round(x)) + 1, int(round(y)), "#c8884a")
    im.ellipse(2.5, 2.5, 1.6, 1.6, ("#ffffff", "#d8d8e0", "#8a8a98"))
    # 龜殼
    SHELL = ["#14602a", "#1e8a38", "#38b04a", "#6ad46a"]
    sm = _sphere_mask(im, [(36, 20, 9)])
    _paint_shaded(im, sm, SHELL, outline="#0c3a18")
    for y in range(11, 30):
        for x in range(26, 46):
            d = ((x + .5 - 36) / 9.6) ** 2 + ((y + .5 - 20) / 9.6) ** 2
            if .78 < d <= 1.0:
                im.put(x, y, "#f4f4ec" if y < 22 else "#c8c8bc")
    # 頭與手
    SK = ["#c89a20", "#e8c040", "#f8dc6a", "#fff0a8"]
    hm = _sphere_mask(im, [(27, 17, 8)])
    _paint_shaded(im, hm, SK, outline="#7a5a10")
    hand = _sphere_mask(im, [(24, 26, 3)])
    _paint_shaded(im, hand, SK, outline="#7a5a10")
    for y in range(18, 23):                              # 嘴（喙）
        for x in range(30, 36):
            if ((x + .5 - 31) / 4.5) ** 2 + ((y + .5 - 20.5) / 2.2) ** 2 <= 1:
                im.put(x, y, "#f8dc6a" if y < 20 else "#c89a20")
    # 護目鏡：黑框白鏡＋眼睛
    for (gx, gy) in [(24, 13), (31, 13)]:
        for y in range(gy - 3, gy + 4):
            for x in range(gx - 3, gx + 4):
                d = ((x + .5 - gx) / 3.4) ** 2 + ((y + .5 - gy) / 3.4) ** 2
                if d <= 1:
                    im.put(x, y, "#1c1c24" if d > .55 else "#ffffff")
        im.put(gx, gy, "#1c1c24"); im.put(gx, gy + 1, "#1c1c24")
    for x in range(19, 22):
        im.put(x, 13, "#1c1c24")
    # 雲（最前面）與笑臉
    _paint_shaded(im, m, CLOUD, lo=-.4, hi=.85, outline="#6a86c4")
    for (ex) in (24, 34):
        for y in range(37, 41):
            im.put(ex, y, "#1c1c24"); im.put(ex + 1, y, "#1c1c24")
    for x in range(26, 34):
        y = 42 + (1 if 27 < x < 32 else 0)
        im.put(x, y, "#1c1c24")
    im.put(22, 42, "#ff9ab8"); im.put(23, 42, "#ff9ab8"); im.put(36, 42, "#ff9ab8"); im.put(37, 42, "#ff9ab8")
    return im


# ---- V1.8：選角手勢（和平手勢／嚇一跳／敬禮） ----
def adventurer_pose(cap, overall, shirt, emblem_col, pose):
    im = Img(32, 32)
    spread = 1.2 if pose == "startled" else 0
    im.ellipse(12.4 - spread, 30, 3.7, 2.1, BROWN)
    im.ellipse(19.6 + spread, 30, 3.7, 2.1, BROWN)
    im.rect(11 - spread, 24, 15.6 - spread, 29.5, overall)
    im.rect(16.4 + spread, 24, 21 + spread, 29.5, overall)
    if pose == "startled":                                   # 雙手舉高
        _raised(im, -1, shirt); _raised(im, 1, shirt)
    else:
        im.ellipse(8.2, 18.6, 2.3, 4.4, shirt)
        im.ellipse(7.7, 23, 2.0, 2.0, WHITE)
    im.ellipse(16, 18.8, 6.2, 5, shirt)
    im.rect(11.5, 18, 20.5, 25, overall)
    im.rect(11.5, 14.5, 14.3, 19, overall, edge=None)
    im.rect(17.7, 14.5, 20.5, 19, overall, edge=None)
    im.ellipse(12.9, 18.8, 1.0, 1.0, YELLOW, edge=None)
    im.ellipse(19.1, 18.8, 1.0, 1.0, YELLOW, edge=None)
    im.ellipse(9.6, 11.6, 1.3, 1.8, SKIN)
    im.ellipse(22.4, 11.6, 1.3, 1.8, SKIN)
    im.ellipse(16, 9.7, 6.4, 5.8, SKIN)
    im.ellipse(10.8, 9.2, 1.7, 2.6, BROWN)
    im.ellipse(21.2, 9.2, 1.7, 2.6, BROWN)
    lift = 1.5 if pose == "startled" else 0                  # 嚇到帽子彈起來
    im.ellipse(16, 6.2 - lift, 7.0, 4.6, cap)
    im.ellipse(16, 9.1 - lift, 7.8, 1.9, (cap[1], cap[2], mix(cap[2], DARK, .35)))
    im.ellipse(16, 5.3 - lift, 2.4, 2.0, WHITE)
    im.ellipse(16, 5.4 - lift, 1.2, 1.0, emblem_col, edge=None)
    if pose == "startled":                                   # 瞪大眼睛、張嘴
        im.ellipse(13.8, 11.4, 1.5, 2.1, WHITE, edge=DARK)
        im.ellipse(18.2, 11.4, 1.5, 2.1, WHITE, edge=DARK)
        im.dots([(14, 11), (18, 11)], "#243a8a")
    else:
        im.ellipse(14, 11.3, 1.1, 1.6, WHITE, edge=DARK)
        im.ellipse(18, 11.3, 1.1, 1.6, WHITE, edge=DARK)
        if pose == "peace":                                  # 眨眼
            for x in (17, 18, 19):
                im.put(x, 11, DARK); im.put(x, 12, SKIN[1])
            im.dots([(14, 11), (14, 12)], "#243a8a")
        else:
            im.dots([(14, 11), (14, 12), (18, 11), (18, 12)], "#243a8a")
    im.ellipse(16, 12.9, 1.9, 1.4, ("#ffd2ac", "#f0a074", "#d68a5e"), edge=None)
    im.ellipse(13.7, 14.1, 2.4, 1.1, BROWN)
    im.ellipse(18.3, 14.1, 2.4, 1.1, BROWN)
    if pose == "startled":
        im.ellipse(16, 16, 1.2, 1.1, ("#6a1a10", "#4a0c08", "#2a0604"), edge=None)
    if pose == "peace":                                      # 右手舉到頭旁比 YA
        im.poly([(22.5, 17), (25.5, 16), (27, 9.5), (24.5, 9)], shirt)
        im.ellipse(25.8, 8.2, 2.1, 2.0, WHITE)
        for (fx, lean) in ((24.6, -0.5), (27.0, 0.5)):
            for k in range(4):
                im.put(int(round(fx + lean * k * .5)), 5 - k, WHITE[1])
        im.dots([(26, 3), (26, 4), (25, 6)], "#b4b4cc")
    elif pose != "startled":
        im.ellipse(23.8, 18.6, 2.3, 4.4, shirt)
        im.ellipse(24.3, 23, 2.0, 2.0, WHITE)
    im.outline()
    return im


def princess_salute():
    im = Img(32, 32)
    im.ellipse(16, 17, 10.8, 12.5, GOLDHAIR)
    im.poly([(10, 21), (22, 21), (29.5, 31), (2.5, 31)], PINK)
    im.rect(3, 29, 29, 32, ("#ffd4ea", "#f98ac0", "#c03a80"), edge=None)
    im.ellipse(16, 25.5, 7.6, 4.8, PINK)
    im.rect(11, 19, 21, 24, PINK, edge=None)
    im.ellipse(7.6, 22, 3, 2.7, ("#ffc4e2", "#f98ac0", "#c8488a"))
    im.ellipse(5.8, 25.4, 2.2, 2.4, WHITE)
    im.ellipse(16, 21.8, 1.7, 1.7, BLUE)
    im.ellipse(16, 13.6, 7.4, 6.8, SKIN)
    im.ellipse(16, 8.6, 8.4, 4.2, GOLDHAIR)
    im.ellipse(8.6, 15, 2.3, 5.2, GOLDHAIR)
    im.ellipse(23.4, 15, 2.3, 5.2, GOLDHAIR)
    im.poly([(10.5, 8), (11.5, 3), (14, 6), (16, 1.5), (18, 6), (20.5, 3), (21.5, 8)], YELLOW)
    im.ellipse(16, 5.6, 1.1, 1.1, RED, edge=None)
    im.ellipse(12, 6.6, .9, .9, BLUE, edge=None)
    im.ellipse(20, 6.6, .9, .9, BLUE, edge=None)
    im.ellipse(13, 14.2, 1.5, 2.1, WHITE, edge=DARK)
    im.ellipse(19, 14.2, 1.5, 2.1, WHITE, edge=DARK)
    im.dots([(13, 14), (13, 15), (19, 14), (19, 15)], "#2a62d8")
    im.dots([(12, 12), (18, 12)], DARK)
    im.ellipse(16, 18.3, 1.8, .9, ("#ff8aa8", "#e8486a", "#a82040"), edge=None)
    im.dots([(10, 17), (11, 17), (21, 17), (22, 17)], "#ff9ab8")
    # 右手敬禮：泡泡袖在肩上，前臂斜上，手套貼在右眉上方
    im.ellipse(24.6, 20.2, 3, 2.6, ("#ffc4e2", "#f98ac0", "#c8488a"))
    im.poly([(23.5, 19), (26.5, 18.5), (24.5, 11), (21.8, 11.5)], ("#ffe3c4", "#f8b98c", "#d68a5e"))
    im.ellipse(22.6, 10.4, 2.6, 1.7, WHITE)
    im.outline()
    return im


# =====================================================================
# V1.9：草皮、管道出入口（內外壁分開）、球蓋姆（三根頭髮）、雲層遠景、金幣山
# =====================================================================
def ground_top3():
    """草皮（32x32）：上方只有草（不露出泥土），草葉尖端、亮面、深色草根與垂下的草緣。"""
    im = Img(32, 32)
    _dirt(im, 12, 32, 11)
    G = ["#1a5220", "#246c2a", "#348a34", "#4aa63e", "#66c44c", "#8ede62", "#b8f084"]
    top = [3 + int(round(1.1 * math.sin(x * .9) + .8 * math.sin(x * .37 + 1.3))) for x in range(32)]
    for x in range(32):
        for y in range(top[x], 12):
            v = .86 - (y - top[x]) * .075 + (.1 if (x * 3 + y) % 5 == 0 else 0)
            im.put(x, y, _dither(G, v, x, y))
        im.put(x, top[x], G[6] if x % 2 else G[5])
    for x in range(1, 32, 3):                             # 草葉尖端
        h = 2 + (x * 5) % 3
        for k in range(h):
            xx = (x + (1 if k > 1 else 0)) % 32
            im.put(xx, top[x] - 1 - k, G[5] if k < h - 1 else G[6])
    for x in range(32):                                   # 垂下的草緣與陰影
        d = 12 + [0, 1, 2, 2, 1, 0, 1, 3, 2, 0][x % 10]
        for y in range(11, d):
            im.put(x, y, G[2] if y < d - 1 else G[1])
        im.put(x, d, "#4a2410")
        im.put(x, d + 1, "#6a3418")
    return im


PIPE_PAL = ["#0a4a1e", "#12662a", "#1f8a3a", "#36ae4e", "#62d070", "#a8f4b0"]


def _pipe_face(im, y0, y1, x0=0, x1=32):
    for y in range(y0, y1):
        for x in range(x0, x1):
            t = (x - x0) / (x1 - x0)
            v = .95 - abs(t - .18) * 1.25 if t < .55 else .4 - (t - .55) * .7
            im.put(x, y, _dither(PIPE_PAL, v, x, y))
    for y in range(y0, y1):
        im.put(x0, y, DARK); im.put(x1 - 1, y, DARK)
    for x in range(x0, x1):
        im.put(x, y0, DARK); im.put(x, y1 - 1, DARK)


def pipe_mouth(facing, part):
    """管道口（32x16）。facing: up＝入口（開口朝上）、down＝出口（開口朝下）。
    part: back＝內壁與開口（畫在角色後面）、front＝外壁（畫在角色前面）。"""
    im = Img(32, 16)
    up = facing == "up"
    if part == "front":
        if up:
            _pipe_face(im, 4, 16)
            for x in range(1, 31):                        # 前緣的亮線
                im.put(x, 5, PIPE_PAL[5] if 3 < x < 12 else PIPE_PAL[3])
        else:
            _pipe_face(im, 0, 12)
            for x in range(1, 31):
                im.put(x, 10, PIPE_PAL[1])
    else:
        rows = range(0, 5) if up else range(11, 16)
        cy = 2.5 if up else 13.5
        for y in rows:
            for x in range(0, 32):
                d = ((x + .5 - 16) / 16) ** 2 + ((y + .5 - cy) / 2.6) ** 2
                if d <= 1:
                    inner = ((x + .5 - 16) / 13.5) ** 2 + ((y + .5 - cy) / 1.7) ** 2
                    if inner <= 1:
                        # 內壁：靠外側（入口的上半、出口的下半）看得到一點綠色管壁，越深越黑
                        depth = (y + .5 - (cy - 1.7)) / 3.4 if up else ((cy + 1.7) - (y + .5)) / 3.4
                        im.put(x, y, _dither(["#020a04", "#06180a", "#0c2a12", "#1a4a22", "#2a6a34"], .9 - depth * 1.1, x, y))
                    else:
                        im.put(x, y, PIPE_PAL[4] if x < 14 else PIPE_PAL[2])
                    if d > .82:
                        im.put(x, y, DARK)
    return im


def lakitu3():
    """球蓋姆（56x48）：大頭、黃皮膚、頭上三根頭髮、黑框護目鏡、綠殼白邊，坐在笑臉的雲上，手持釣竿（竿頂在 (2,2)）。"""
    im = Img(56, 48)
    for t in range(0, 101):                               # 釣竿
        x = 2 + (21 - 2) * t / 100
        y = 2 + (27 - 2) * t / 100
        im.put(int(round(x)), int(round(y)), "#6a3c18")
        im.put(int(round(x)) + 1, int(round(y)), "#c8884a")
    im.ellipse(2.5, 2.5, 1.7, 1.7, ("#ffffff", "#d8d8e0", "#8a8a98"))
    SHELL = ["#0c5222", "#17783a", "#2aa04a", "#58c860"]
    sm = _sphere_mask(im, [(37, 25, 9.5)])
    _paint_shaded(im, sm, SHELL, outline="#0a3418")
    for y in range(14, 36):
        for x in range(26, 48):
            d = ((x + .5 - 37) / 10.1) ** 2 + ((y + .5 - 25) / 10.1) ** 2
            if .8 < d <= 1.0:
                im.put(x, y, "#f6f6ee" if y < 27 else "#cacabe")
    SK = ["#b8860c", "#e0b030", "#f6d45a", "#fff0a0"]
    hm = _sphere_mask(im, [(28, 18, 10)])
    _paint_shaded(im, hm, SK, outline="#6a4a08")
    # 三根頭髮（從頭頂往上捲）
    for (bx, lean) in ((25, -1), (28, 0), (31, 1)):
        pts = [(bx, 8), (bx + lean * .5, 6), (bx + lean, 4.5), (bx + lean * 1.8, 3.4), (bx + lean * 2.6, 3.2)]
        for (px, py) in pts:
            im.put(int(round(px)), int(round(py)), "#3a2a10")
        im.put(int(round(bx + lean * 2.6 + lean)), 4, "#3a2a10")
    hand = _sphere_mask(im, [(22, 29, 3.2)])
    _paint_shaded(im, hand, SK, outline="#6a4a08")
    for y in range(20, 26):                               # 喙
        for x in range(31, 39):
            if ((x + .5 - 33.5) / 5) ** 2 + ((y + .5 - 22.8) / 2.4) ** 2 <= 1:
                im.put(x, y, "#f6d45a" if y < 23 else "#b8860c")
    im.put(37, 22, "#6a4a08")
    for (gx, gy) in [(24, 15), (32, 15)]:                 # 護目鏡
        for y in range(gy - 4, gy + 5):
            for x in range(gx - 4, gx + 5):
                d = ((x + .5 - gx) / 3.8) ** 2 + ((y + .5 - gy) / 3.8) ** 2
                if d <= 1:
                    im.put(x, y, "#18181e" if d > .5 else "#ffffff")
        im.put(gx, gy, "#18181e"); im.put(gx, gy + 1, "#18181e"); im.put(gx - 1, gy - 1, "#dfe8ff")
    for x in range(17, 21):
        im.put(x, 15, "#18181e")
    CLOUD = ["#9cb4e4", "#c8d8f6", "#eef4ff", "#ffffff"]
    m = _sphere_mask(im, [(18, 39, 8.5), (30, 36, 10.5), (42, 39, 8.5), (30, 42, 8.5), (12, 42, 5), (48, 42, 5)])
    m = {k: v for k, v in m.items() if k[1] <= 47}
    _paint_shaded(im, m, CLOUD, lo=-.4, hi=.85, outline="#6a86c4")
    for ex in (24, 34):
        for y in range(38, 42):
            im.put(ex, y, "#18181e"); im.put(ex + 1, y, "#18181e")
    for x in range(26, 34):
        im.put(x, 43 + (1 if 27 < x < 32 else 0), "#18181e")
    for x in (21, 22, 37, 38):
        im.put(x, 43, "#ff9ab8")
    return im


def coin_pile2():
    """金幣山（96x48）：一枚一枚的金幣疊成，帶高光與反光。"""
    im = Img(96, 48)
    base = {}
    for y in range(48):
        for x in range(96):
            h = 44 * max(0.0, 1 - abs(x + .5 - 48) / 47) ** 1.3
            if 47 - y <= h:
                base[(x, y)] = -.4 * (x + .5 - 48) / 48 - .5 * (y + .5 - 24) / 24
    _paint_shaded(im, base, ["#8a5a06", "#b07a08", "#d89e14", "#f4c42a", "#ffe066"], lo=-.7, hi=.7, outline="#6a4404")
    r = _rnd(77)
    coins = []
    for _ in range(70):
        x, y = 6 + r() * 84, 6 + r() * 40
        if (int(x), int(y)) in base and (int(x), int(y) + 2) in base:
            coins.append((x, y))
    coins.sort(key=lambda c: c[1])
    for (x, y) in coins:
        for yy in range(int(y - 2), int(y + 3)):
            for xx in range(int(x - 4), int(x + 5)):
                d = ((xx + .5 - x) / 3.8) ** 2 + ((yy + .5 - y) / 2.2) ** 2
                if d <= 1 and 0 <= xx < 96 and 0 <= yy < 48:
                    c = "#fff6b0" if (yy + .5 < y - .6 and xx + .5 < x) else ("#c88a0c" if yy + .5 > y + .7 else "#ffd84a")
                    if d > .7:
                        c = "#8a5a06"
                    im.put(xx, yy, c)
    for (x, y) in [(46, 6), (30, 22), (62, 20), (20, 36), (74, 34), (50, 28)]:
        im.put(x, y, "#ffffff"); im.put(x + 1, y, "#ffffff"); im.put(x, y - 1, "#ffffff")
    return im


# =====================================================================
# V1.10：連貫場景用的刺球與前景花草
# =====================================================================
def spiky_ball():
    """球蓋姆丟的刺球（原創造型，24x24）：紫色圓球、白色短刺、一隻生氣的眼睛。"""
    im = Img(24, 24)
    for i in range(8):
        a = i * math.pi / 4
        tip = (12 + 11 * math.cos(a), 12 + 11 * math.sin(a))
        b1 = (12 + 7 * math.cos(a - .32), 12 + 7 * math.sin(a - .32))
        b2 = (12 + 7 * math.cos(a + .32), 12 + 7 * math.sin(a + .32))
        im.poly([b1, tip, b2], ("#ffffff", "#e8e8f4", "#a8a8c0"), edge=None)
    m = _sphere_mask(im, [(12, 12, 7.6)])
    _paint_shaded(im, m, ["#3a1458", "#5a2482", "#7a3cae", "#a466d8", "#d0a8f4"], outline="#24083a")
    for (x, y) in [(13, 10), (14, 10), (13, 11), (14, 11), (15, 11)]:
        im.put(x, y, "#ffffff")
    im.put(14, 11, "#1a0a24"); im.put(15, 10, "#1a0a24")
    for x in range(12, 17):
        im.put(x, 8 + (1 if x < 14 else 0), "#1a0a24")
    im.outline("#1a0a24")
    return im


def fg_tuft(seed):
    """前景的大草叢與小花（48x32），放在畫面最下方、比地面移動得快。"""
    im = Img(48, 32)
    r = _rnd(seed)
    for k in range(9):
        bx = 4 + k * 5 + r() * 2
        h = 16 + r() * 14
        lean = (r() - .5) * 8
        im.poly([(bx - 2, 32), (bx + lean, 32 - h), (bx + 2, 32)], ("#7ad860", "#38a03a", "#1d5a24"), edge=None)
    for k in range(3):
        fx, fy = 8 + r() * 32, 6 + r() * 10
        col = ["#ff6a8a", "#ffe066", "#ffffff"][k % 3]
        for (dx, dy) in [(0, -1.6), (1.6, 0), (0, 1.6), (-1.6, 0)]:
            im.ellipse(fx + dx, fy + dy, 1.4, 1.4, (col, col, "#c05070" if col == "#ff6a8a" else "#c8a020"), edge=None)
        im.ellipse(fx, fy, 1, 1, ("#ffb020", "#ff9a10", "#c06a00"), edge=None)
    im.outline("#123e18")
    return im


# =====================================================================
# V1.14：跳起單手舉拳頂方塊、蹲下拔草（2 幀）、更細緻的 4 幀攀爬、大一點細邊的星星
# =====================================================================
SLEEVE_P = ("#ffc4e2", "#f98ac0", "#c8488a")


def _arm_to(im, sx, sy, hx, hy, rp, w=2.2):
    """從肩膀 (sx, sy) 到手 (hx, hy) 的手臂（用一串圓畫出粗線）。"""
    n = int(max(abs(hx - sx), abs(hy - sy)) * 1.5) + 1
    for k in range(n + 1):
        t = k / n
        im.ellipse(sx + (hx - sx) * t, sy + (hy - sy) * t, w, w, rp, edge=None)


def _fist(im, x, y, glove=WHITE):
    im.ellipse(x, y, 2.4, 2.2, glove)
    im.put(int(x) - 1, int(y), glove[2]); im.put(int(x) + 1, int(y), glove[2])   # 指節


def _adv_head(im, cap, emblem_col, dy=0, face="normal"):
    im.ellipse(9.6, 11.6 + dy, 1.3, 1.8, SKIN)
    im.ellipse(22.4, 11.6 + dy, 1.3, 1.8, SKIN)
    im.ellipse(16, 9.7 + dy, 6.4, 5.8, SKIN)
    im.ellipse(10.8, 9.2 + dy, 1.7, 2.6, BROWN)
    im.ellipse(21.2, 9.2 + dy, 1.7, 2.6, BROWN)
    im.ellipse(16, 6.2 + dy, 7.0, 4.6, cap)
    im.ellipse(16, 9.1 + dy, 7.8, 1.9, (cap[1], cap[2], mix(cap[2], DARK, .35)))
    im.ellipse(16, 5.3 + dy, 2.4, 2.0, WHITE)
    im.ellipse(16, 5.4 + dy, 1.2, 1.0, emblem_col, edge=None)
    y = int(11 + dy)
    if face == "strain":                                         # 用力：眼睛擠成 > <
        for (x0, d) in ((13, 1), (19, -1)):
            im.put(x0, y, DARK); im.put(x0 + d, y + 1, DARK); im.put(x0, y + 2, DARK)
    elif face == "determined":                                   # 專注：眉毛下壓
        im.ellipse(14, 11.3 + dy, 1.1, 1.6, WHITE, edge=DARK)
        im.ellipse(18, 11.3 + dy, 1.1, 1.6, WHITE, edge=DARK)
        im.dots([(14, y), (14, y + 1), (18, y), (18, y + 1)], "#243a8a")
        im.dots([(12, y - 2), (13, y - 2), (14, y - 1), (18, y - 1), (19, y - 2), (20, y - 2)], DARK)
    else:
        im.ellipse(14, 11.3 + dy, 1.1, 1.6, WHITE, edge=DARK)
        im.ellipse(18, 11.3 + dy, 1.1, 1.6, WHITE, edge=DARK)
        im.dots([(14, y), (14, y + 1), (18, y), (18, y + 1)], "#243a8a")
    im.ellipse(16, 12.9 + dy, 1.9, 1.4, ("#ffd2ac", "#f0a074", "#d68a5e"), edge=None)
    im.ellipse(13.7, 14.1 + dy, 2.4, 1.1, BROWN)
    im.ellipse(18.3, 14.1 + dy, 2.4, 1.1, BROWN)
    if face == "strain":
        im.rect(14, int(15.5 + dy), 18, int(16.5 + dy), WHITE, edge=DARK, bevel=False)   # 咬緊的牙


def punch_adventurer(cap, overall, shirt, emblem_col):
    """跳起來、右手握拳高舉頂方塊：左膝抬起、右腳往下伸，左手往後擺。"""
    im = Img(32, 32)
    im.ellipse(19.8, 30.2, 3.6, 2.0, BROWN)                     # 右腳往下伸
    im.rect(16.6, 23.5, 21.2, 29.6, overall)
    im.ellipse(10.6, 26.2, 3.4, 2.0, BROWN)                     # 左膝抬起（腳收在下面）
    im.poly([(11.2, 22.5), (15.6, 22.5), (13.6, 27.5), (9.2, 26.5)], overall)
    _arm_to(im, 9.5, 16.8, 6.2, 21.5, shirt)                    # 左手往後下擺
    im.ellipse(5.8, 22.6, 2.0, 2.0, WHITE)
    im.ellipse(16, 18.8, 6.2, 5, shirt)
    im.rect(11.5, 18, 20.5, 24.5, overall)
    im.rect(11.5, 14.5, 14.3, 19, overall, edge=None)
    im.rect(17.7, 14.5, 20.5, 19, overall, edge=None)
    im.ellipse(12.9, 18.8, 1.0, 1.0, YELLOW, edge=None)
    im.ellipse(19.1, 18.8, 1.0, 1.0, YELLOW, edge=None)
    _adv_head(im, cap, emblem_col, dy=1, face="determined")
    _arm_to(im, 22.6, 16.5, 24.6, 5.0, shirt, w=2.1)            # 右手筆直往上
    _fist(im, 24.8, 2.6)
    im.outline()
    return im


def punch_princess():
    im = Img(32, 32)
    im.ellipse(16, 17.5, 10.6, 12, GOLDHAIR)
    im.poly([(10.5, 21), (21.5, 21), (30, 29.5), (2, 29.5)], PINK)      # 裙擺在空中撐開
    im.rect(2, 28, 30, 30.5, ("#ffd4ea", "#f98ac0", "#c03a80"), edge=None)
    im.ellipse(12, 31, 2.4, 1.2, ("#ff8ac8", "#e04a98", "#9a2060"))     # 鞋尖
    im.ellipse(16, 25.5, 7.6, 4.4, PINK)
    im.rect(11, 19, 21, 24, PINK, edge=None)
    im.ellipse(7.6, 22, 3, 2.7, SLEEVE_P)
    im.ellipse(5.8, 25.4, 2.2, 2.4, WHITE)
    im.ellipse(16, 21.8, 1.7, 1.7, BLUE)
    im.ellipse(16, 14.1, 7.4, 6.8, SKIN)
    im.ellipse(16, 9.1, 8.4, 4.2, GOLDHAIR)
    im.ellipse(8.6, 15.5, 2.3, 5.2, GOLDHAIR)
    im.ellipse(23.4, 15.5, 2.3, 5.2, GOLDHAIR)
    im.poly([(10.5, 8.5), (11.5, 3.5), (14, 6.5), (16, 2), (18, 6.5), (20.5, 3.5), (21.5, 8.5)], YELLOW)
    im.ellipse(16, 6.1, 1.1, 1.1, RED, edge=None)
    im.ellipse(13, 14.7, 1.5, 2.1, WHITE, edge=DARK)
    im.ellipse(19, 14.7, 1.5, 2.1, WHITE, edge=DARK)
    im.dots([(13, 15), (19, 15)], "#2a62d8")
    im.dots([(11, 12), (12, 12), (19, 12), (20, 12)], DARK)            # 認真的眉毛
    im.ellipse(16, 18.6, 1.4, .8, ("#ff8aa8", "#e8486a", "#a82040"), edge=None)
    im.ellipse(24.4, 20.6, 3, 2.6, SLEEVE_P)                            # 右手：泡泡袖＋筆直往上的手臂
    _arm_to(im, 25, 18.5, 26.2, 5.5, ("#ffe3c4", "#f8b98c", "#d68a5e"), w=1.7)
    _fist(im, 26.4, 3.2)
    im.outline()
    return im


def punch_mushroom():
    im = Img(32, 32)
    im.ellipse(19.5, 30.4, 3.4, 1.9, BROWN)
    im.rect(17, 26.5, 21, 30, WHITE)
    im.ellipse(11.5, 28, 3.2, 1.9, BROWN)                               # 左膝抬起
    im.rect(11, 25.5, 15, 28, WHITE)
    im.ellipse(8.4, 24.6, 2.1, 2.4, SKIN)
    im.rect(10.5, 20.5, 21.5, 27.5, BLUE)
    im.rect(14, 20.5, 18, 27, WHITE, edge=None)
    im.rect(10.5, 26, 21.5, 27.4, ("#ffe08a", "#f8c81c", "#b88006"), edge=None)
    im.ellipse(16, 19.6, 6, 4.8, SKIN)
    im.ellipse(16, 10.2, 13.6, 9.4, YELLOW)
    im.ellipse(16, 15.6, 13, 2.6, ("#f8c81c", "#d99a0c", "#8a5806"))
    im.ellipse(16, 4.8, 4.2, 2.7, WHITE)
    im.ellipse(6.4, 10.4, 3.1, 3.7, WHITE)
    im.ellipse(25.6, 10.4, 3.1, 3.7, WHITE)
    im.ellipse(14, 19.8, 1.2, 1.9, DARK, edge=None)
    im.ellipse(18, 19.8, 1.2, 1.9, DARK, edge=None)
    im.dots([(13, 17), (14, 17), (18, 17), (19, 17)], DARK)
    im.dots([(15, 22), (16, 22), (17, 22)], "#c25a4a")
    _arm_to(im, 22, 21, 27.2, 6, SKIN, w=1.9)                          # 右手從傘蓋前面往上
    _fist(im, 27.6, 3.4, SKIN)
    im.outline()
    return im


def pull_adventurer(cap, overall, shirt, emblem_col, f):
    """蹲下拔草：f=0 蹲低、雙手抓住草；f=1 身體往後仰、用力往上拉。"""
    im = Img(32, 32)
    dy = 5 if f == 0 else 3.5
    hy = 28.2 if f == 0 else 25.8
    im.ellipse(8.6, 30.2, 3.4, 1.9, BROWN); im.ellipse(23.4, 30.2, 3.4, 1.9, BROWN)   # 兩腳張開
    im.poly([(11, 22.5 + dy * .3), (15, 23 + dy * .3), (10.6, 30), (7, 29.5)], overall)   # 彎曲的腿
    im.poly([(17, 23 + dy * .3), (21, 22.5 + dy * .3), (25, 29.5), (21.4, 30)], overall)
    im.ellipse(16, 18.8 + dy * .8, 6.2, 5, shirt)
    im.rect(11.5, 18 + dy * .8, 20.5, min(25.5, 25 + dy * .8), overall)
    im.rect(11.5, 14.5 + dy * .8, 14.3, 19 + dy * .8, overall, edge=None)
    im.rect(17.7, 14.5 + dy * .8, 20.5, 19 + dy * .8, overall, edge=None)
    lean = 0 if f == 0 else -1
    _adv_head(im, cap, emblem_col, dy=dy + lean, face="strain")
    _arm_to(im, 10, 17 + dy * .8, 14.3, hy, shirt, w=2.0)                 # 雙手往下抓住草
    _arm_to(im, 22, 17 + dy * .8, 17.7, hy, shirt, w=2.0)
    im.ellipse(14.2, hy + .6, 1.9, 1.8, WHITE); im.ellipse(17.8, hy + .6, 1.9, 1.8, WHITE)
    if f == 1:
        im.ellipse(25.5, 6.5, 1.1, 1.6, ("#e8f6ff", "#9ad0ff", "#4a8ad8"))    # 汗
    im.outline()
    return im


def pull_princess(f):
    im = Img(32, 32)
    dy = 5 if f == 0 else 3.5
    hy = 28.4 if f == 0 else 26
    im.ellipse(16, 17 + dy, 10.6, 11, GOLDHAIR)
    im.poly([(9, 21 + dy * .6), (23, 21 + dy * .6), (31.5, 31), (.5, 31)], PINK)   # 蹲下時裙子攤開
    im.rect(.5, 29.5, 31.5, 32, ("#ffd4ea", "#f98ac0", "#c03a80"), edge=None)
    im.rect(11, 19 + dy * .7, 21, 24 + dy * .5, PINK, edge=None)
    im.ellipse(16, 21.8 + dy * .7, 1.7, 1.7, BLUE)
    im.ellipse(16, 13.6 + dy, 7.4, 6.8, SKIN)
    im.ellipse(16, 8.6 + dy, 8.4, 4.2, GOLDHAIR)
    im.ellipse(8.6, 15 + dy, 2.3, 5.2, GOLDHAIR)
    im.ellipse(23.4, 15 + dy, 2.3, 5.2, GOLDHAIR)
    im.poly([(10.5, 8 + dy), (11.5, 3 + dy), (14, 6 + dy), (16, 1.5 + dy), (18, 6 + dy), (20.5, 3 + dy), (21.5, 8 + dy)], YELLOW)
    y = int(14 + dy)
    for (x0, d) in ((12, 1), (19, -1)):                                     # 用力閉眼
        im.put(x0, y, DARK); im.put(x0 + d, y + 1, DARK); im.put(x0, y + 2, DARK)
    im.ellipse(16, 18 + dy, 1.4, 1.0, ("#ff8aa8", "#e8486a", "#a82040"), edge=None)
    im.ellipse(8, 20 + dy * .6, 2.6, 2.3, SLEEVE_P); im.ellipse(24, 20 + dy * .6, 2.6, 2.3, SLEEVE_P)
    _arm_to(im, 9, 21.5 + dy * .6, 14.2, hy, ("#ffe3c4", "#f8b98c", "#d68a5e"), w=1.6)
    _arm_to(im, 23, 21.5 + dy * .6, 17.8, hy, ("#ffe3c4", "#f8b98c", "#d68a5e"), w=1.6)
    im.ellipse(14.2, hy + .5, 1.8, 1.7, WHITE); im.ellipse(17.8, hy + .5, 1.8, 1.7, WHITE)
    if f == 1:
        im.ellipse(26, 9, 1.1, 1.6, ("#e8f6ff", "#9ad0ff", "#4a8ad8"))
    im.outline()
    return im


def pull_mushroom(f):
    im = Img(32, 32)
    dy = 4 if f == 0 else 2.5
    hy = 28.4 if f == 0 else 26.2
    im.ellipse(9, 30.3, 3.2, 1.8, BROWN); im.ellipse(23, 30.3, 3.2, 1.8, BROWN)
    im.rect(9, 27, 13, 30, WHITE); im.rect(19, 27, 23, 30, WHITE)
    im.rect(10.5, 20.5 + dy * .6, 21.5, 27.5, BLUE)
    im.rect(14, 20.5 + dy * .6, 18, 27, WHITE, edge=None)
    im.ellipse(16, 19.6 + dy, 6, 4.8, SKIN)
    im.ellipse(16, 10.2 + dy, 13.6, 9.4, YELLOW)
    im.ellipse(16, 15.6 + dy, 13, 2.6, ("#f8c81c", "#d99a0c", "#8a5806"))
    im.ellipse(16, 4.8 + dy, 4.2, 2.7, WHITE)
    im.ellipse(6.4, 10.4 + dy, 3.1, 3.7, WHITE)
    im.ellipse(25.6, 10.4 + dy, 3.1, 3.7, WHITE)
    y = int(19 + dy)
    for (x0, d) in ((13, 1), (18, -1)):
        im.put(x0, y, DARK); im.put(x0 + d, y + 1, DARK); im.put(x0, y + 2, DARK)
    im.dots([(15, y + 3), (16, y + 3), (17, y + 3)], "#c25a4a")
    _arm_to(im, 10.5, 22 + dy * .5, 14.3, hy, SKIN, w=1.8)
    _arm_to(im, 21.5, 22 + dy * .5, 17.7, hy, SKIN, w=1.8)
    if f == 1:
        im.ellipse(28, 8, 1.1, 1.6, ("#e8f6ff", "#9ad0ff", "#4a8ad8"))
    im.outline()
    return im


# 攀爬 4 幀（背面）：(右手高度, 左手高度, 左腳抬高, 右腳抬高, 身體上移)
CLIMB4 = [(4.5, 17.5, 3.5, 0, 0), (9, 12, 1.8, 1.8, -1), (17.5, 4.5, 0, 3.5, 0), (12, 9, 1.8, 1.8, -1)]


def _climb_arm(im, side, hand_y, rp_arm, glove=WHITE, sh_y=16.5):
    x = 16 + side * 7.2
    hx = x + side * .6
    _arm_to(im, x, sh_y, hx, hand_y + 1.6, rp_arm, w=2.0)
    im.ellipse(hx, hand_y, 2.1, 2.0, glove)                      # 抓住的手（看得到手指）
    for k in (-1, 0, 1):
        im.put(int(hx) + k, int(hand_y) - 1, glove[2])


def climb4_adventurer(cap, overall, shirt, f):
    hr, hl, fl, fr, by = CLIMB4[f]
    im = Img(32, 32)
    im.ellipse(12.4, 30 - fl + by, 3.7, 2.1, BROWN); im.ellipse(19.6, 30 - fr + by, 3.7, 2.1, BROWN)
    im.rect(12.2, 31 - fl + by, 13.2, 31.6 - fl + by, ("#3a2010",) * 3, edge=None)   # 鞋底
    im.rect(11, 24 - fl + by, 15.6, 29.5 - fl + by, overall)
    im.rect(16.4, 24 - fr + by, 21, 29.5 - fr + by, overall)
    im.ellipse(16, 18.8 + by, 6.2, 5, shirt)
    im.rect(11.5, 18 + by, 20.5, 25 + by, overall)
    im.poly([(11.5, 14.5 + by), (14.5, 14.5 + by), (20.5, 20 + by), (17.5, 20 + by)], overall, edge=None)
    im.poly([(17.5, 14.5 + by), (20.5, 14.5 + by), (14.5, 20 + by), (11.5, 20 + by)], overall, edge=None)
    im.ellipse(16, 23.5 + by, 1.6, 1.0, overall[0], edge=None)                   # 褲子後口袋的光
    _climb_arm(im, 1, hr + by, shirt, sh_y=16.5 + by)
    _climb_arm(im, -1, hl + by, shirt, sh_y=16.5 + by)
    im.ellipse(9.6, 11.6 + by, 1.3, 1.8, SKIN); im.ellipse(22.4, 11.6 + by, 1.3, 1.8, SKIN)
    im.ellipse(16, 10.2 + by, 6.3, 5.4, BROWN)
    im.ellipse(16, 6.4 + by, 7.0, 4.8, cap)
    im.ellipse(16, 8.9 + by, 6.8, 1.3, (cap[1], cap[2], mix(cap[2], DARK, .35)))
    im.outline()
    return im


def climb4_princess(f):
    hr, hl, fl, fr, by = CLIMB4[f]
    sway = (fr - fl) * .35
    im = Img(32, 32)
    im.ellipse(16, 16 + by, 10.8, 13.5, GOLDHAIR)
    im.poly([(10, 21 + by), (22, 21 + by), (29 + sway, 31.5), (3 + sway, 31.5)], PINK)
    im.rect(3 + sway, 29.5, 29 + sway, 32, ("#ffd4ea", "#f98ac0", "#c03a80"), edge=None)
    im.ellipse(16, 24.5 + by, 7.4, 4.8, PINK)
    for x in (9, 13, 17, 21, 25):                                                  # 裙子的褶
        im.put(int(x + sway), 29, "#d0508e")
    _climb_arm(im, 1, hr + by, ("#ffe3c4", "#f8b98c", "#d68a5e"), sh_y=19 + by)
    _climb_arm(im, -1, hl + by, ("#ffe3c4", "#f8b98c", "#d68a5e"), sh_y=19 + by)
    im.ellipse(8.4, 19.5 + by, 2.6, 2.3, SLEEVE_P); im.ellipse(23.6, 19.5 + by, 2.6, 2.3, SLEEVE_P)
    im.ellipse(16, 22.6 + by, 4, 2.4, BLUE)
    im.ellipse(12.4, 22.4 + by, 2.2, 2.0, BLUE); im.ellipse(19.6, 22.4 + by, 2.2, 2.0, BLUE)
    im.ellipse(16, 11.5 + by, 7.8, 7.6, GOLDHAIR)
    for x in (12, 15, 18):                                                          # 髮絲
        im.put(x, int(14 + by), "#c9951c"); im.put(x, int(15 + by), "#c9951c")
    im.poly([(10.5, 6.5 + by), (11.5, 2.5 + by), (14, 5 + by), (16, 1.2 + by), (18, 5 + by), (20.5, 2.5 + by), (21.5, 6.5 + by)], YELLOW)
    im.outline()
    return im


def climb4_mushroom(f):
    hr, hl, fl, fr, by = CLIMB4[f]
    im = Img(32, 32)
    im.ellipse(12.5, 30 - fl * .7 + by, 3.6, 2, BROWN); im.ellipse(19.5, 30 - fr * .7 + by, 3.6, 2, BROWN)
    im.rect(11, 26.5 - fl * .7 + by, 15, 30 - fl * .7 + by, WHITE)
    im.rect(17, 26.5 - fr * .7 + by, 21, 30 - fr * .7 + by, WHITE)
    im.rect(10.5, 19.5 + by, 21.5, 27.5 + by, BLUE)
    im.rect(10.5, 26 + by, 21.5, 27.4 + by, ("#ffe08a", "#f8c81c", "#b88006"), edge=None)
    im.ellipse(16, 11 + by, 13.6, 9.6, YELLOW)
    im.ellipse(16, 16 + by, 12, 2.2, ("#f8c81c", "#d99a0c", "#8a5806"))
    im.ellipse(16, 5 + by, 4.2, 2.7, WHITE)
    im.ellipse(6.4, 11 + by, 3.1, 3.7, WHITE)
    im.ellipse(25.6, 11 + by, 3.1, 3.7, WHITE)
    im.ellipse(16, 12.6 + by, 3.2, 2.6, WHITE, edge=None)
    for side, hy in ((1, hr), (-1, hl)):                                           # 手臂畫在傘蓋外側，伸出傘蓋抓住上方
        x = 16 + side * 12.2
        _arm_to(im, 16 + side * 6, 20 + by, x, hy + by + 1.5, SKIN, w=1.8)
        im.ellipse(x, hy + by, 2.0, 1.9, SKIN)
    im.outline()
    return im


def star3():
    """V1.14：大一點、邊緣細一點的無敵星星（64x64：外框只有 1 像素，放大後邊緣更細）。"""
    S = 64
    im = Img(S, S)
    pal = ["#e08a10", "#f4a818", "#ffc828", "#ffe25a", "#fff4a8", "#ffffff"]
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = 30.5 if i % 2 == 0 else 15.4
        pts.append((32 + rr * math.cos(a), 34 + rr * math.sin(a)))
    mask = set()
    for y in range(S):
        for x in range(S):
            px, py = x + .5, y + .5
            inside = False
            j = len(pts) - 1
            for i in range(len(pts)):
                xi, yi = pts[i]; xj, yj = pts[j]
                if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi:
                    inside = not inside
                j = i
            if inside:
                mask.add((x, y))
    for _ in range(3):                                                             # 磨圓尖角
        mask = {p for p in mask if sum((p[0] + dx, p[1] + dy) in mask for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) >= 3}
    m = {(x, y): -.55 * (x + .5 - 32) / 30 - .7 * (y + .5 - 34) / 30 for (x, y) in mask}
    _paint_shaded(im, m, pal, lo=-.8, hi=.8, outline="#d0781a")
    for (x, y) in [(23, 17), (24, 17), (25, 17), (23, 18), (24, 18), (23, 19), (22, 20)]:
        im.put(x, y, "#ffffff")
    for ex in (26, 37):                                                            # 眼睛
        for y in range(28, 37):
            for dx in (0, 1, 2):
                im.put(ex + dx, y, "#3a2410")
        im.put(ex, 28, "#ffffff"); im.put(ex + 1, 28, "#ffffff"); im.put(ex, 29, "#ffffff")
    return im


def build():
    data = {"characters": {}, "items": {}, "tiles": {}, "climb": {}, "hidden": {}, "fx": {}, "walk": {}, "bg": {}, "ui": {}}
    data["characters"]["red"] = adventurer2(RED, BLUE, RED, "#e32d20")
    data["characters"]["green"] = adventurer2(GREEN, ("#6a8cff", "#3a56c8", "#1e2a86"), GREEN, "#2fb84a")
    data["characters"]["pink"] = princess()
    data["characters"]["yellow"] = mushroom_kid()
    data["items"]["slow_walk"] = icon_slow()
    data["items"]["regret"] = icon_regret()
    data["items"]["knockback"] = icon_knock()
    data["items"]["rich_risk"] = icon_risk()
    data["items"]["sigh_wall"] = thwomp()
    data["items"]["swap"] = icon_swap()
    BLUE2 = ("#6a8cff", "#3a56c8", "#1e2a86")
    for f in (0, 1):
        data["climb"][f"red_{f}"] = climb_adventurer(RED, BLUE, RED, f)
        data["climb"][f"green_{f}"] = climb_adventurer(GREEN, BLUE2, GREEN, f)
        data["climb"][f"pink_{f}"] = climb_princess(f)
        data["climb"][f"yellow_{f}"] = climb_mushroom(f)
    data["hidden"]["pow"] = pow_block()
    data["hidden"]["portal"] = potion()
    data["hidden"]["radish"] = radish()
    data["fx"]["sprout"] = sprout()
    DOORS = {"red": ("#ff8a7a", "#e02a1c", "#8a0e08"), "green": ("#9af09a", "#2fb84a", "#16692a"),
             "pink": ("#ffb0d8", "#f46fae", "#bf3a7f"), "yellow": ("#fff59a", "#f8c81c", "#b88006")}
    for ch, rp in DOORS.items():
        data["fx"]["door_" + ch] = colored_door(rp)
    data["fx"]["lakitu"] = lakitu()
    for f in (0, 1):
        data["walk"][f"red_{f}"] = side_adventurer(RED, BLUE, RED, "#e32d20", f)
        data["walk"][f"green_{f}"] = side_adventurer(GREEN, BLUE2, GREEN, "#2fb84a", f)
        data["walk"][f"pink_{f}"] = side_princess(f)
        data["walk"][f"yellow_{f}"] = side_mushroom(f)
    data["bg"]["pillar_shaft"] = pillar_shaft()
    data["bg"]["pillar_cap"] = pillar_cap(False)
    data["bg"]["pillar_base"] = pillar_cap(True)
    data["bg"]["grate"] = ceiling_grate()          # V1.12：地宮沒有窗戶，改成天花板排水口、牢房、壁龕、浮雕
    data["bg"]["cell"] = prison_cell()
    data["bg"]["eyes"] = glow_eyes()
    data["bg"]["niche"] = tomb_niche()
    data["bg"]["candle"] = candle_sheet()
    data["bg"]["relief"] = stone_relief()
    data["bg"]["torch"] = torch_sheet()
    data["bg"]["chain"] = chain()
    data["bg"]["banner"] = banner()
    data["bg"]["floor"] = floor_tile()
    data["ui"]["item"] = ui_item_icon()
    data["ui"]["move"] = ui_move_icon()
    data["scene"] = {}
    for f in range(4):
        data["scene"][f"coin_{f}"] = coin(f)
    data["scene"]["skull_sign"] = skull_sign()
    data["scene"]["note"] = secret_note()
    data["scene"]["ground_top"] = ground_top()
    data["scene"]["ground_fill"] = ground_fill()
    data["scene"]["cloud"] = cloud()
    data["scene"]["hill"] = hill()
    data["scene"]["bush"] = bush()
    data["scene"]["star"] = star()
    data["scene"]["coin_pile"] = coin_pile()
    data["scene"]["used_block"] = used_block()
    # V1.8：精緻化
    data["scene"]["ground_top"] = ground_top2()
    data["scene"]["ground_fill"] = ground_fill2()
    data["scene"]["pit_fill"] = pit_fill()
    data["scene"]["cloud"] = cloud2()
    data["scene"]["hill"] = hill2()
    data["scene"]["bush"] = bush2()
    data["scene"]["forest_far"] = forest_band(3, ["#4a8a86", "#5a9c94", "#6aaea2", "#80c0b0"], None)
    data["scene"]["forest_mid"] = forest_band(8, ["#1e5a3a", "#28704a", "#348656", "#46a064", "#62b874"], "#164a30", h=80)
    data["scene"]["tree_mid"] = tree_mid()
    data["scene"]["castle_big"] = castle_big()
    data["scene"]["flagpole"] = flagpole()
    for cid, col in (("red", "#e8392d"), ("green", "#2fb84a"), ("pink", "#f46fae"), ("yellow", "#f5c518")):   # 與 game/constants.py 的角色顏色一致
        for f in range(4):
            data["scene"][f"flag_{cid}_{f}"] = flag_frame(col, f)
    data["scene"]["star"] = star2()
    for f in range(4):
        data["fx"][f"sprout_{f}"] = sprout_frame(f)
    data["fx"]["lakitu"] = lakitu2()
    data["scene"]["ground_top"] = ground_top3()
    for facing in ("up", "down"):
        for part in ("back", "front"):
            data["tiles"][f"pipe_{'in' if facing == 'up' else 'out'}_{part}"] = pipe_mouth(facing, part)
    data["fx"]["lakitu"] = lakitu3()
    data["scene"]["cloud_far"] = forest_band(13, ["#a8c4ec", "#b8d0f2", "#c8dcf6", "#d8e6fa"], None)
    data["scene"]["cloud_mid"] = forest_band(21, ["#c4d6f4", "#d6e4fa", "#e8f0fe", "#f6faff", "#ffffff"], "#a8bce4", h=80)
    data["scene"]["coin_pile"] = coin_pile2()
    data["scene"]["spiky"] = spiky_ball()
    data["scene"]["fg_tuft_0"] = fg_tuft(3)
    data["scene"]["fg_tuft_1"] = fg_tuft(9)
    data["punch"] = {                                   # V1.14：跳起單手舉拳頂方塊
        "red": punch_adventurer(RED, BLUE, RED, "#e32d20"),
        "green": punch_adventurer(GREEN, ("#6a8cff", "#3a56c8", "#1e2a86"), GREEN, "#2fb84a"),
        "pink": punch_princess(),
        "yellow": punch_mushroom(),
    }
    data["pull"] = {}                                   # V1.14：蹲下拔草（2 幀）
    for f in (0, 1):
        data["pull"][f"red_{f}"] = pull_adventurer(RED, BLUE, RED, "#e32d20", f)
        data["pull"][f"green_{f}"] = pull_adventurer(GREEN, ("#6a8cff", "#3a56c8", "#1e2a86"), GREEN, "#2fb84a", f)
        data["pull"][f"pink_{f}"] = pull_princess(f)
        data["pull"][f"yellow_{f}"] = pull_mushroom(f)
    for f in range(4):                                  # V1.14：攀爬改為 4 幀（覆蓋原本的 2 幀）
        data["climb"][f"red_{f}"] = climb4_adventurer(RED, BLUE, RED, f)
        data["climb"][f"green_{f}"] = climb4_adventurer(GREEN, ("#6a8cff", "#3a56c8", "#1e2a86"), GREEN, f)
        data["climb"][f"pink_{f}"] = climb4_princess(f)
        data["climb"][f"yellow_{f}"] = climb4_mushroom(f)
    data["scene"]["star"] = star3()                     # V1.14：大一點、邊緣細一點
    data["gesture"] = {
        "red": adventurer_pose(RED, BLUE, RED, "#e32d20", "peace"),
        "green": adventurer_pose(GREEN, ("#6a8cff", "#3a56c8", "#1e2a86"), GREEN, "#2fb84a", "startled"),
        "pink": princess_salute(),
    }
    t = data["tiles"]
    t["qblock"] = qblock()
    t["thwomp"] = thwomp()
    t["castle"] = castle()
    t["flag"] = flag()
    t["cell_a"] = cell_tile("#d9742f", "#74300f", "#f0a05c", "#ac521a")
    t["cell_b"] = cell_tile("#c9603a", "#6a2414", "#e8886a", "#9a3e22")
    t["cell_start"] = cell_tile("#e8c040", "#82600c", "#fff0a0", "#b8901c", frame_hi="#ffffff", frame_lo="#7a5a08")
    t["cell_goal"] = cell_tile("#a8aec2", "#4a5068", "#d8dcea", "#7a8098", frame_hi="#ffe98a", frame_lo="#9a7a14", grass=False)
    t["wall"] = wall_tile()
    t["brick"] = brick_tile()
    t["ladder"] = ladder()
    t["arrow_up"] = arrow_up()
    t["pipe_cap"] = pipe_cap()
    t["pipe_body"] = pipe_body()
    t["vine_body"] = vine_body()
    t["vine_top"] = vine_top()
    t["btn_ok"] = btn(True)
    t["btn_no"] = btn(False)
    return {g: {k: v.export() for k, v in d.items()} for g, d in data.items()}


def main():
    data = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")
    if "--preview" in sys.argv:
        from PIL import Image
        path = sys.argv[sys.argv.index("--preview") + 1]
        scale = 6
        rows = []
        for g in ("characters", "climb", "walk", "items", "hidden", "fx", "bg", "ui", "tiles"):
            rows.append(list(data[g].values()))
        W = max(sum(s["w"] + 4 for s in r) for r in rows) * scale
        H = sum(max(s["h"] for s in r) + 4 for r in rows) * scale
        img = Image.new("RGB", (W, H), (70, 90, 140))
        y0 = 0
        for r in rows:
            x0 = 0
            for sp in r:
                for y, row in enumerate(sp["rows"]):
                    for x, ch in enumerate(row):
                        if ch == ".":
                            continue
                        c = rgb(sp["palette"][ch])
                        for dy in range(scale):
                            for dx in range(scale):
                                img.putpixel(((x0 + x) * scale + dx, (y0 + y) * scale + dy), c)
                x0 += sp["w"] + 4
            y0 += max(s["h"] for s in r) + 4
        img.save(path)
        print("preview", path, img.size)


if __name__ == "__main__":
    main()
