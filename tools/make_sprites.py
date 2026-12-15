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
    im = Img(32, 32)
    im.poly([(10, 4), (20, 4), (21, 17), (9, 17)], BROWN)                        # 靴筒
    im.rect(9, 4, 21, 7, ("#e8d6a0", "#cdb36a", "#8c7430"), edge="auto")         # 靴口翻邊
    im.poly([(9, 16), (21, 16), (27, 21), (28, 26), (7, 26)], BROWN)             # 靴身
    im.rect(7, 24, 29, 28, ("#7a7a88", "#51515f", "#2c2c38"))                    # 鞋底
    for y in (10, 13):
        im.rect(12, y, 18, y + 1, YELLOW, edge=None)
    im.rect(4, 12, 8, 13, TEAL, edge=None)                                        # 慢速線
    im.rect(2, 16, 7, 17, TEAL, edge=None)
    im.rect(4, 20, 8, 21, TEAL, edge=None)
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
    im = Img(40, 64)
    FR = ("#5a5490", "#3a3566", "#1d1940")
    im.rect(0, 20, 40, 64, FR)
    im.ellipse(20, 22, 20, 20, FR)
    glow = ("#d8ecff", "#7aa8e0", "#3a5a98")
    im.rect(6, 22, 34, 60, glow, edge=DARK, bevel=False)
    im.ellipse(20, 24, 14, 16, glow, edge=DARK)
    for x in range(6, 34):
        for y in range(8, 60):
            if im.p[y][x] and im.p[y][x] != DARK:
                t = (y - 8) / 52
                im.p[y][x] = mix("#cfe6ff", "#4a6aa8", t)
    im.rect(19, 8, 21, 60, "#1d1940", edge=None)
    im.rect(6, 36, 34, 38, "#1d1940", edge=None)
    im.outline()
    return im


def torch_sheet():
    """火把：兩格火焰並排（每格 16x32），CSS 以 steps(2) 切換形成搖曳。"""
    im = Img(32, 32)
    for f in (0, 1):
        ox = f * 16
        im.rect(ox + 6, 14, ox + 10, 28, ("#9a9aa8", "#6a6a7c", "#3a3a4a"))
        im.rect(ox + 3, 10, ox + 13, 15, ("#7a7a8c", "#52526a", "#2a2a3a"))
        im.rect(ox + 5, 26, ox + 11, 31, ("#7a7a8c", "#52526a", "#2a2a3a"))
        sway = 1 if f else -1
        im.ellipse(ox + 8 + sway * 0.6, 6, 4.2, 6.4, ("#ffe27a", "#ff9a24", "#c8381c"))
        im.ellipse(ox + 8 + sway * 0.4, 7.4, 2.2, 3.6, ("#ffffff", "#fff3a0", "#ffd24a"), edge=None)
    im.outline()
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
    data["bg"]["window"] = arch_window()
    data["bg"]["torch"] = torch_sheet()
    data["bg"]["chain"] = chain()
    data["bg"]["banner"] = banner()
    data["bg"]["floor"] = floor_tile()
    data["ui"]["item"] = ui_item_icon()
    data["ui"]["move"] = ui_move_icon()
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
