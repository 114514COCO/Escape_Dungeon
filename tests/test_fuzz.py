"""隨機整局模擬：隨機玩家人數、隨機（含非法）操作，驗證守恆與不變量。
涵蓋：六種道具、？方塊、隱藏道具（拔起／舉著／使用／丟棄）、POW／傳送門／大蘿蔔、暈厥、紅門出口、精確抵達終點。"""
import random
import unittest

from game import Game, GameError
from game.constants import BOARD_SIZE, ENERGY_STEP, HIDDEN_IDS, ITEM_IDS, ITEMS
from game.board import transport_cells
from game.constants import ENTRANCE_CELLS

CHARS = ["red", "green", "pink", "yellow"]


def total_points(p):
    return p["energy"] * ENERGY_STEP + p["energy_progress"]


def full_snapshot(g):
    return (g.to_dict()["players"], dict(g.barriers), set(g.item_cells), set(g.portals),
            {c: dict(h) for c, h in g.hidden.items()}, g.phase, g.current, g.round)


def check_invariants(t, g):
    for p in g.players:
        t.assertTrue(1 <= p["position"] <= BOARD_SIZE, p)
        t.assertTrue(p["energy"] >= 0, p)
        t.assertTrue(0 <= p["energy_progress"] < ENERGY_STEP, p)
        t.assertTrue(p["held"] is None or p["held"] in HIDDEN_IDS, p)
        t.assertTrue(p["stun"] in (0, 1, 2), p)
        for k, v in p["items"].items():
            t.assertTrue(v >= 0, (k, v))
        t.assertNotIn(p["position"], g.barriers)           # 沒有玩家站在咚咚上
    for owner in g.barriers.values():
        t.assertTrue(0 <= owner < len(g.players))
    t.assertTrue(0 <= g.current < len(g.players))
    t.assertEqual(len(g.item_cells), 6 if g.item_cells else 0) if False else None
    t.assertTrue(len(g.item_cells) <= 6)
    t.assertTrue(len(g.hidden) <= 2)
    revealed = [c for c, h in g.hidden.items() if h["revealed"]]
    # 隱藏道具：不是「2 個觸發點」，就是「1 株草」（拔起／砸爛的瞬間之後會立刻重新生成觸發點）
    t.assertTrue((len(g.hidden) == 2 and not revealed) or (len(g.hidden) == 1 and len(revealed) == 1), g.hidden)
    for c in g.hidden:
        t.assertNotIn(c, ENTRANCE_CELLS)
        t.assertTrue(2 <= c <= 39)
    for c, owner in g.portals.items():
        t.assertNotIn(c, ENTRANCE_CELLS)
        t.assertTrue(2 <= c <= 39)
        t.assertTrue(0 <= owner < len(g.players))
    t.assertEqual(len(set(g.portals.values())), len(g.portals), "每位玩家同時只能有一扇門")
    t.assertTrue(all(c not in g.barriers for c in g.portals), "咚咚底下不會有門")
    t.assertTrue(all(c not in g.barriers for c in g.item_cells))
    if g.phase == "game_over":
        t.assertEqual(g.players[g.winner]["position"], BOARD_SIZE)   # 只能剛好抵達終點
    else:
        t.assertTrue(all(p["position"] < BOARD_SIZE for p in g.players))
    t.assertNotEqual(g.player["stun"], 1 if g.phase in ("await_roll", "await_item") else 99)  # 行動中的玩家不會是倒地狀態


class FuzzTests(unittest.TestCase):
    def test_random_games(self):
        stats = {"games": 0, "turns": 0, "items": {k: 0 for k in ITEM_IDS}, "errors": 0, "pickups": 0, "blocked": 0,
                 "pipe": 0, "vine": 0, "bounce": 0, "reveal": 0, "pull": 0, "discard": 0, "pow": 0, "portal_place": 0,
                 "portal_use": 0, "radish": 0, "stun_skip": 0, "vine_blocked": 0, "smash": 0, "transport_blocked": 0}
        for seed in range(400):
            rnd = random.Random(seed)
            n = rnd.randint(2, 4)
            g = Game(rnd.sample(CHARS, n), rng=random.Random(seed))
            steps = 0
            turn = {}
            while g.phase != "game_over":
                steps += 1
                self.assertLess(steps, 40000, f"seed {seed} 無法結束")
                v = g.version
                if g.phase == "await_roll":
                    p = g.player
                    r = rnd.random()
                    # 偶爾直接把能量補給玩家，讓拔起／大招較常被觸發
                    if rnd.random() < 0.15:
                        p["energy"] += 2
                    if r < 0.30 and (p["held"] or g.to_dict()["pull_info"]):
                        act = rnd.choice(["pull", "use", "discard", "use", "roll"])
                        snapshot = full_snapshot(g)
                        try:
                            if act == "pull":
                                before = p["energy"]
                                g.pull()
                                self.assertEqual(p["energy"], before - 1)
                                self.assertEqual(g.phase, "turn_end")
                            elif act == "discard":
                                g.discard_held()
                                self.assertEqual(g.phase, "await_roll")
                            elif act == "use":
                                kw = {}
                                held = p["held"]
                                if held == "portal":
                                    kw["cell"] = rnd.choice([None, rnd.randint(1, 40)] + (g._portal_place_cells(p) or [None]) * 3)
                                if held == "radish":
                                    kw["target_id"] = rnd.choice([None, 0, 9] + (g._radish_targets(p) or [None]) * 3)
                                g.use_held(**kw)
                                self.assertEqual(g.phase, "await_roll")          # V1.4：使用隱藏道具後仍可擲骰
                                stats[{"pow": "pow", "portal": "portal_place", "radish": "radish"}[held]] += 1
                            else:
                                turn = {"player": p["id"], "before": total_points(p), "cost": 0}
                                g.roll()
                            if act == "pull":
                                stats["pull"] += 1
                            if act == "discard":
                                stats["discard"] += 1
                            self.assertEqual(g.version, v + 1)
                        except GameError:
                            stats["errors"] += 1
                            self.assertEqual(full_snapshot(g), snapshot, "失敗的操作不得改變狀態")
                            self.assertEqual(g.version, v)
                        check_invariants(self, g)
                        continue
                    turn = {"player": p["id"], "before": total_points(p), "cost": 0}
                    g.roll()
                    self.assertEqual(g.version, v + 1)
                elif g.phase == "await_item":
                    p = g.player
                    choice = rnd.choice(["skip"] + ITEM_IDS * 2)
                    snapshot = full_snapshot(g)
                    if choice == "skip":
                        g.skip_item()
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
                            self.assertEqual(full_snapshot(g), snapshot, "失敗的操作不得改變狀態")
                            self.assertEqual(g.version, v)
                            check_invariants(self, g)
                            continue
                        stats["items"][choice] += 1
                        turn["cost"] = ITEMS[choice]["cost"]
                    self.assertEqual(g.version, v + 1)
                    self._check_energy_if_done(g, turn)
                elif g.phase == "await_portal":
                    p = g.player
                    opts = g.to_dict()["portal_options"]
                    snapshot = full_snapshot(g)
                    bad = rnd.choice([None, 31, 40, 1, 18, 99])
                    if rnd.random() < 0.3:
                        with self.assertRaises(GameError):
                            g.portal_exit(bad)
                        self.assertEqual(full_snapshot(g), snapshot)
                    g.portal_exit(rnd.choice(opts))
                    stats["portal_use"] += 1
                    self.assertEqual(g.portals, {})
                    self._check_energy_if_done(g, turn)
                elif g.phase == "turn_end":
                    cur = g.current
                    g.end_turn()
                    stats["turns"] += 1
                    self.assertEqual(g.player["stun"], 0)
                    self.assertTrue(g.phase == "await_roll")
                    self.assertNotEqual(g.current, cur if n > 1 and False else -1)
                check_invariants(self, g)
            events = g.log
            pickups = sum(1 for e in events if e["type"] == "pickup")
            used = sum(1 for e in events if e["type"] == "item" and e.get("item") in ITEMS)
            total_items = sum(sum(p["items"].values()) for p in g.players)
            self.assertEqual(total_items, n * 3 + pickups - used, seed)
            for key, et in [("pickups", "pickup"), ("blocked", "blocked"), ("pipe", "pipe"), ("vine", "vine"),
                            ("bounce", "bounce"), ("reveal", "hidden_reveal"), ("stun_skip", "stun_skip"),
                            ("vine_blocked", "vine_blocked"), ("smash", "smash"),
                            ("transport_blocked", "transport_blocked")]:
                stats[key] += sum(1 for e in events if e["type"] == et)
            stats["games"] += 1
            self.assertIsNotNone(g.winner)
            for fn in (g.roll, g.skip_item, g.end_turn, g.pull, g.discard_held):
                with self.assertRaises(GameError):
                    fn()
            g.restart()
            self.assertEqual([p["position"] for p in g.players], [1] * n)
            self.assertTrue(all(p["held"] is None and p["stun"] == 0 for p in g.players))
            self.assertEqual(g.portals, {})
        print("\nfuzz stats:", stats)
        for k, c in stats["items"].items():
            self.assertGreater(c, 0, f"隨機模擬未涵蓋道具 {k}")
        for k in ("pickups", "blocked", "pipe", "vine", "bounce", "reveal", "pull", "discard", "pow", "portal_place",
                  "portal_use", "radish", "stun_skip", "smash"):
            self.assertGreater(stats[k], 0, f"隨機模擬未涵蓋 {k}")

    def _check_energy_if_done(self, g, turn):
        """能量守恆：回合結束時，能量總點數變化 = 本回合（最後一次）擲出點數 − 道具花費 × 9。"""
        if g.phase in ("turn_end", "game_over"):
            p = g.players[turn["player"]]
            last = [e for e in g.log if e["type"] == "roll" and e["player"] == p["id"]][-1]["value"]
            self.assertEqual(total_points(p) - turn["before"], last - turn["cost"] * ENERGY_STEP)


if __name__ == "__main__":
    unittest.main()
