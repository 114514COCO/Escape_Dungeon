"""隨機整局模擬：隨機玩家人數、隨機（含非法）操作，驗證守恆與不變量。"""
import random
import unittest

from game import Game, GameError
from game.constants import BOARD_SIZE, ITEMS, ITEM_IDS, ENERGY_STEP, PICKUP_ITEM_IDS

CHARS = ["red", "green", "pink", "yellow"]


def total_points(p):
    return p["energy"] * ENERGY_STEP + p["energy_progress"]


def check_invariants(t, g):
    for p in g.players:
        t.assertTrue(1 <= p["position"] <= BOARD_SIZE, p)
        t.assertTrue(p["energy"] >= 0, p)
        t.assertTrue(0 <= p["energy_progress"] < ENERGY_STEP, p)
        for k, v in p["items"].items():
            t.assertTrue(v >= 0, (k, v))
        t.assertNotIn(p["position"], g.barriers)           # 沒有玩家站在屏障上
    for owner in g.barriers.values():
        t.assertTrue(0 <= owner < len(g.players))
    t.assertTrue(0 <= g.current < len(g.players))
    t.assertTrue(len(g.item_cells) <= 4)
    if g.phase == "game_over":
        t.assertTrue(g.players[g.winner]["position"] == BOARD_SIZE)
    else:
        t.assertTrue(all(p["position"] < BOARD_SIZE for p in g.players))


class FuzzTests(unittest.TestCase):
    def test_random_games(self):
        stats = {"games": 0, "turns": 0, "items": {k: 0 for k in ITEM_IDS}, "errors": 0,
                 "pickups": 0, "blocked": 0, "pipe": 0, "vine": 0}
        for seed in range(400):
            rnd = random.Random(seed)
            n = rnd.randint(2, 4)
            g = Game(rnd.sample(CHARS, n), rng=random.Random(seed))
            item_events = 0
            pickups = 0
            initial_items = n * 3
            steps = 0
            while g.phase != "game_over":
                steps += 1
                self.assertLess(steps, 20000, f"seed {seed} 無法結束")
                v = g.version
                if g.phase == "await_roll":
                    cur = g.current
                    g.roll()
                    self.assertEqual(g.current, cur)
                    self.assertEqual(g.version, v + 1)
                elif g.phase == "await_item":
                    p = g.player
                    before = total_points(p)
                    # 隨機嘗試（可能是非法的）操作
                    choice = rnd.choice(["skip"] + ITEM_IDS * 2)
                    snapshot = ([dict(q, items=dict(q["items"])) for q in g.players], dict(g.barriers), set(g.item_cells))
                    pending = dict(g.pending)
                    if choice == "skip":
                        g.skip_item()
                        self.assertEqual(total_points(p) - before, pending["raw"])
                    else:
                        kw = {}
                        if ITEMS[choice]["needs"] == "direction":
                            kw["direction"] = rnd.choice(["forward", "back", None])
                        if ITEMS[choice]["needs"] == "target":
                            kw["target_id"] = rnd.choice([None] + list(range(-1, n + 1)))
                        try:
                            g.use_item(choice, **kw)
                        except GameError:
                            stats["errors"] += 1
                            after = ([dict(q, items=dict(q["items"])) for q in g.players], dict(g.barriers), set(g.item_cells))
                            self.assertEqual(snapshot, after, "失敗的操作不得改變狀態")
                            self.assertEqual(g.version, v)
                            check_invariants(self, g)
                            continue
                        stats["items"][choice] += 1
                        item_events += 1
                        cost = ITEMS[choice]["cost"]
                        # 能量守恆：本次入帳點數 - 花費 * 9（regret 入帳的是重擲點數，其餘為原骰點）
                        last_roll = [e for e in g.log if e["type"] == "roll" and e["player"] == p["id"]][-1]["value"]
                        self.assertEqual(total_points(p) - before, last_roll - cost * ENERGY_STEP,
                                         (seed, choice))
                    self.assertEqual(g.version, v + 1)
                elif g.phase == "turn_end":
                    cur = g.current
                    g.end_turn()
                    self.assertEqual(g.current, (cur + 1) % n)
                    stats["turns"] += 1
                check_invariants(self, g)
                # 道具總量守恆 = 初始 + 撿到 - 使用
            events = g.log
            pickups = sum(1 for e in events if e["type"] == "pickup")
            used = sum(1 for e in events if e["type"] == "item" and e.get("item"))
            total_items = sum(sum(p["items"].values()) for p in g.players)
            self.assertEqual(total_items, initial_items + pickups - used, seed)
            stats["pickups"] += pickups
            stats["blocked"] += sum(1 for e in events if e["type"] == "blocked")
            stats["pipe"] += sum(1 for e in events if e["type"] == "pipe")
            stats["vine"] += sum(1 for e in events if e["type"] == "vine")
            stats["games"] += 1
            self.assertIsNotNone(g.winner)
            # 勝者之後不能再行動
            for fn in (g.roll, g.skip_item, g.end_turn):
                with self.assertRaises(GameError):
                    fn()
            # 重新開始
            g.restart()
            self.assertEqual([p["position"] for p in g.players], [1] * n)
        print("\nfuzz stats:", stats)
        for k, c in stats["items"].items():
            self.assertGreater(c, 0, f"隨機模擬未涵蓋道具 {k}")
        self.assertGreater(stats["pickups"], 0)
        self.assertGreater(stats["blocked"], 0)
        self.assertGreater(stats["pipe"], 0)
        self.assertGreater(stats["vine"], 0)


if __name__ == "__main__":
    unittest.main()
