"""V1.10：倒地／暈厥中的人不會爬藤蔓（站起來的回合才被動往上爬）；掉進管道照常、出來後繼續躺著。"""
import unittest

from tests.helpers import new_game, clear_items
from game.constants import VINES, PIPES


def setup(n=3):
    g = new_game(n, dice=[1, 1, 1, 1, 1, 1, 1, 1]); clear_items(g); g.hidden = {}
    return g


class PowOntoVine(unittest.TestCase):
    def pow_onto_5(self):
        g = setup(3)
        g.players[0]["position"] = 30          # 使用者在別處（第 30 格的正下方是 11，不是傳送點）
        g.players[1]["position"] = 16          # 16 的正下方是 5（藤蔓起點 5→25）
        g.players[2]["position"] = 24
        g.players[0]["held"] = "pow"
        res = g.use_held()
        return g, res

    def test_stunned_player_does_not_climb(self):
        g, res = self.pow_onto_5()
        self.assertEqual(g.players[1]["position"], 5, "倒地時停在藤蔓起點，不會往上爬")
        self.assertFalse(any(a["type"] == "move" and a.get("kind") == "vine" for a in res["animation"]))
        self.assertTrue(any(e["type"] == "vine_wait" for e in res["events"]))
        self.assertIn(1, g.climb_on_wake)

    def test_climbs_passively_on_the_wake_turn_and_cannot_act(self):
        g, _ = self.pow_onto_5()
        g.roll(); g.skip_item()                 # 使用者照常行動
        res = g.end_turn()                      # 輪到玩家 1：這回合站起來、被動爬藤蔓，然後直接換下一位
        self.assertEqual(g.players[1]["position"], VINES[5])
        types = [a["type"] for a in res["animation"]]
        self.assertIn("wake", types)
        wake_i = types.index("wake")
        vine = [i for i, a in enumerate(res["animation"]) if a["type"] == "move" and a.get("kind") == "vine"]
        self.assertTrue(vine and vine[0] > wake_i, "先站起來，再往上爬")
        self.assertEqual(g.current, 0, "站起來的那個回合不能行動（玩家 2 也被 POW 擊倒，所以回到玩家 0）")
        self.assertNotIn(1, g.climb_on_wake)

    def test_no_climb_if_vine_blocked_at_wake(self):
        g, _ = self.pow_onto_5()
        g.roll(); g.skip_item()
        g.barriers[VINES[5]] = 0                # 站起來之前藤蔓終點被咚咚堵住（咚咚在放置者下次擲骰時才升回去）
        res = g.end_turn()
        self.assertTrue(any(e["type"] == "transport_blocked" for e in res["events"]))
        self.assertEqual(g.players[1]["position"], 5)

    def test_no_climb_if_moved_away_before_wake(self):
        g, _ = self.pow_onto_5()
        g.players[1]["position"] = 9            # 例如被大風吹換走
        g.roll(); g.skip_item()
        g.end_turn()
        self.assertEqual(g.players[1]["position"], 9)


class RadishOntoVine(unittest.TestCase):
    def test_radish_target_waits_two_turns_then_climbs(self):
        g = setup(2)
        g.players[0]["position"] = 3
        g.players[1]["position"] = 7            # 後退 2 格 → 5（藤蔓起點）
        g.players[0]["held"] = "radish"
        res = g.use_held(target_id=1)
        self.assertEqual(g.players[1]["position"], 5)
        self.assertEqual(g.players[1]["stun"], 2)
        self.assertFalse(any(a["type"] == "move" and a.get("kind") == "vine" for a in res["animation"]))
        g.roll(); g.skip_item()
        r1 = g.end_turn()                       # 第 1 次跳過（仍暈）：不爬
        self.assertEqual(g.players[1]["position"], 5)
        self.assertIn("stay_down", [a["type"] for a in r1["animation"]])
        self.assertEqual(g.current, 0)
        g.roll(); g.skip_item()
        r2 = g.end_turn()                       # 第 2 次：站起來並被動往上爬
        self.assertEqual(g.players[1]["position"], VINES[5])
        self.assertEqual(g.current, 0)


class PowIntoPipe(unittest.TestCase):
    def test_stunned_player_still_falls_into_pipe_and_anim_marks_stunned(self):
        g = setup(3)
        g.players[0]["position"] = 30
        g.players[1]["position"] = 23           # 23 的正下方是 18（管道入口 18→3）
        g.players[2]["position"] = 24
        g.players[0]["held"] = "pow"
        res = g.use_held()
        self.assertEqual(g.players[1]["position"], PIPES[18])
        pipe = [a for a in res["animation"] if a["type"] == "move" and a.get("kind") == "pipe"]
        self.assertEqual(len(pipe), 1)
        self.assertTrue(pipe[0]["stunned"], "動畫要知道他還在暈：出來後繼續躺著")
        self.assertEqual(g.players[1]["stun"], 1)

    def test_normal_pipe_is_not_marked_stunned(self):
        g = setup(2)
        g.players[0]["position"] = 16
        g.rng.dice = [2]
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 3)


if __name__ == "__main__":
    unittest.main()
