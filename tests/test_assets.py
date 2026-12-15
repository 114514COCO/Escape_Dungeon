"""素材資料檢查：sprites.json 必須包含所有遊戲需要的圖，且規格符合設計。"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    with open(os.path.join(ROOT, "static", "data", "sprites.json"), encoding="utf-8") as f:
        return json.load(f)


def px(sp, x, y):
    ch = sp["rows"][y][x]
    return None if ch == "." else sp["palette"][ch]


def lum(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.3 * r + 0.59 * g + 0.11 * b


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.d = load()

    def test_required_sprites_exist(self):
        for c in ("red", "green", "pink", "yellow"):
            self.assertIn(c, self.d["characters"])
        for i in ("slow_walk", "regret", "knockback", "rich_risk", "sigh_wall", "swap"):
            self.assertIn(i, self.d["items"])
        for t in ("qblock", "thwomp", "castle", "flag", "cell_a", "cell_b", "cell_start", "cell_goal", "wall", "brick",
                  "ladder", "arrow_up", "pipe_cap", "pipe_body", "vine_body", "vine_top", "btn_ok", "btn_no"):
            self.assertIn(t, self.d["tiles"])

    def test_sprite_integrity(self):
        for g, group in self.d.items():
            for name, sp in group.items():
                self.assertEqual(len(sp["rows"]), sp["h"], (g, name))
                for r in sp["rows"]:
                    self.assertEqual(len(r), sp["w"], (g, name))
                    for ch in r:
                        self.assertTrue(ch == "." or ch in sp["palette"], (g, name, ch))

    def test_16bit_detail_level(self):
        for c, sp in self.d["characters"].items():
            self.assertGreaterEqual(sp["w"], 32)
            self.assertGreaterEqual(len(sp["palette"]), 14, c)         # 多階層陰影，色數遠多於 8-bit 版
        for i, sp in self.d["items"].items():
            self.assertGreaterEqual(sp["w"], 32, i)

    def test_cell_tiles_have_outer_frame(self):
        """每格貼圖最外圈必須是不透明的深色外框（以外框區隔每一格）。"""
        for name in ("cell_a", "cell_b", "cell_start", "cell_goal"):
            sp = self.d["tiles"][name]
            w, h = sp["w"], sp["h"]
            ring = [px(sp, x, 0) for x in range(w)] + [px(sp, x, h - 1) for x in range(w)] \
                + [px(sp, 0, y) for y in range(h)] + [px(sp, w - 1, y) for y in range(h)]
            self.assertTrue(all(c is not None and lum(c) < 60 for c in ring), name)

    def test_mushroom_kid_cap_is_wide_and_spotted(self):
        sp = self.d["characters"]["yellow"]
        # 蘑菇傘蓋：上半部寬度幾乎占滿整個圖，且有白色圓點
        widths = [sum(1 for x in range(sp["w"]) if px(sp, x, y)) for y in range(4, 14)]
        self.assertGreaterEqual(max(widths), 28)
        white = [c for c in sp["palette"].values() if c.lower() == "#ffffff"]
        self.assertTrue(white)

    def test_thwomp_is_gray_stone(self):
        sp = self.d["tiles"]["thwomp"]
        grays = [c for c in sp["palette"].values()
                 if abs(int(c[1:3], 16) - int(c[3:5], 16)) < 25 and abs(int(c[3:5], 16) - int(c[5:7], 16)) < 30 and lum(c) > 90]
        self.assertGreaterEqual(len(grays), 3)


if __name__ == "__main__":
    unittest.main()
