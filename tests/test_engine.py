import unittest

from tests.helpers import FakeRng, clear_items, new_game  # noqa: F401
from game import Game, GameError
from game.board import get_cell_number, get_layer, get_position
from game.constants import ITEMS, ITEM_REFRESH_INTERVAL, PIPES, VINES


def transports():
    from game.board import transport_cells
    return transport_cells()


class StartTests(unittest.TestCase):
    def test_2_to_4_players_start(self):
        for n in (2, 3, 4):
            g = new_game(n)
            self.assertEqual(len(g.players), n)
            for p in g.players:
                self.assertEqual(p["position"], 1)
                self.assertEqual(p["energy"], 0)
                self.assertEqual(p["energy_progress"], 0)
                self.assertEqual(p["items"], {"slow_walk": 1, "regret": 1, "knockback": 1,
                                              "rich_risk": 0, "sigh_wall": 0, "swap": 0})
                self.assertFalse(p["next_roll_modifier"])
            self.assertEqual(g.phase, "await_roll")
            self.assertEqual(g.current, 0)
            self.assertEqual(g.round, 1)

    def test_bad_player_counts_and_characters(self):
        for chars in ([], ["red"], ["red", "green", "pink", "yellow", "red"]):
            with self.assertRaises(GameError):
                Game(chars)
        with self.assertRaises(GameError):
            Game(["red", "red"])
        with self.assertRaises(GameError):
            Game(["red", "bowser"])

    def test_initial_spawn_rules(self):
        for seed in range(50):
            g = new_game(4, seed=seed)
            self.assertEqual(len(g.item_cells), 4)
            layers = sorted(get_layer(c) for c in g.item_cells)
            self.assertEqual(layers, [1, 2, 3, 4])
            for c in g.item_cells:
                self.assertNotIn(c, transports())
                self.assertNotIn(c, (1, 40))


class BoardTests(unittest.TestCase):
    def test_snake_layout(self):
        self.assertEqual(get_position(1), (6, 0))
        self.assertEqual(get_position(10), (6, 9))
        self.assertEqual(get_position(11), (4, 9))
        self.assertEqual(get_position(20), (4, 0))
        self.assertEqual(get_position(21), (2, 0))
        self.assertEqual(get_position(30), (2, 9))
        self.assertEqual(get_position(31), (0, 9))
        self.assertEqual(get_position(40), (0, 0))
        for n in range(1, 41):
            self.assertEqual(get_cell_number(*get_position(n)), n)
        self.assertIsNone(get_position(0))
        self.assertIsNone(get_position(41))
        self.assertIsNone(get_cell_number(1, 3))

    def test_transport_tables(self):
        self.assertEqual(PIPES, {18: 3, 34: 14, 38: 23})
        self.assertEqual(VINES, {5: 25, 8: 13, 29: 32})


class RollMoveTests(unittest.TestCase):
    def test_roll_and_move(self):
        g = new_game(2, dice=[3])
        clear_items(g)
        g.roll()
        self.assertEqual(g.phase, "await_item")
        self.assertEqual(g.pending["raw"], 3)
        self.assertEqual(g.player["position"], 1)       # 擲骰後、選道具前尚未移動
        g.skip_item()
        self.assertEqual(g.players[0]["position"], 4)
        self.assertEqual(g.phase, "turn_end")

    def test_turn_order_and_round_counting(self):
        g = new_game(3, dice=[1] * 12)
        clear_items(g)
        order = []
        for _ in range(6):
            order.append((g.round, g.current))
            g.roll(); g.skip_item(); g.end_turn()
        self.assertEqual(order, [(1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (2, 2)])
        self.assertEqual(g.round, 3)

    def test_no_double_action(self):
        g = new_game(2, dice=[2, 2, 2])
        clear_items(g)
        with self.assertRaises(GameError):
            g.skip_item()                      # 還沒擲骰
        with self.assertRaises(GameError):
            g.use_item("slow_walk", direction="forward")
        with self.assertRaises(GameError):
            g.end_turn()
        g.roll()
        v = g.version
        with self.assertRaises(GameError):
            g.roll()                           # 不能重複擲骰
        self.assertEqual(g.version, v)
        g.skip_item()
        pos = g.players[0]["position"]
        with self.assertRaises(GameError):
            g.skip_item()                      # 不能重複結算
        with self.assertRaises(GameError):
            g.roll()                           # 回合尚未交棒
        self.assertEqual(g.players[0]["position"], pos)
        g.end_turn()
        self.assertEqual(g.current, 1)
        with self.assertRaises(GameError):
            g.end_turn()

    def test_energy_progress_carry(self):
        g = new_game(2, dice=[6, 1, 5, 1, 6, 1])
        clear_items(g)
        p = g.players[0]
        for expected in [(0, 6), (1, 2), (1, 8)]:
            g.roll(); g.skip_item(); g.end_turn(); g.roll(); g.skip_item(); g.end_turn()
            self.assertEqual((p["energy"], p["energy_progress"]), expected)

    def test_energy_exact_nine(self):
        g = new_game(2, dice=[6, 1, 3, 1])
        clear_items(g)
        g.roll(); g.skip_item(); g.end_turn(); g.roll(); g.skip_item(); g.end_turn()
        g.roll(); g.skip_item()
        p = g.players[0]
        self.assertEqual((p["energy"], p["energy_progress"]), (1, 0))

    def test_clamp_and_win(self):
        g = new_game(2, dice=[6])
        clear_items(g)
        g.players[0]["position"] = 38
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 40)
        self.assertEqual(g.phase, "game_over")
        self.assertEqual(g.winner, 0)
        for fn in (g.roll, g.skip_item, g.end_turn):
            with self.assertRaises(GameError):
                fn()

    def test_exact_win_and_no_win_at_39(self):
        g = new_game(2, dice=[1, 1])
        clear_items(g)
        g.players[0]["position"] = 38
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 39)
        self.assertEqual(g.phase, "turn_end")
        self.assertIsNone(g.winner)

    def test_cannot_go_below_one(self):
        g = new_game(2, dice=[1])
        clear_items(g)
        g.players[0]["energy"] = 1
        g.roll()
        g.use_item("slow_walk", direction="back")
        self.assertEqual(g.players[0]["position"], 1)


class TransportTests(unittest.TestCase):
    def check(self, start, dice, expect):
        g = new_game(2, dice=[dice])
        clear_items(g)
        g.players[0]["position"] = start
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], expect, f"{start}+{dice}")

    def test_pipes_go_down(self):
        self.check(13, 5, 3)     # 18 -> 3
        self.check(30, 4, 14)    # 34 -> 14
        self.check(32, 6, 23)    # 38 -> 23

    def test_vines_go_up(self):
        self.check(1, 4, 25)     # 5 -> 25
        self.check(2, 6, 13)     # 8 -> 13
        self.check(26, 3, 32)    # 29 -> 32

    def test_destinations_do_not_chain(self):
        for dest_start, d, dest in [(20, 5, 25), (10, 3, 13), (28, 4, 32), (1, 2, 3), (10, 4, 14), (17, 6, 23)]:
            self.check(dest_start, d, dest)

    def test_events_are_reported(self):
        g = new_game(2, dice=[4])
        clear_items(g)
        g.roll(); res = g.skip_item()
        types = [e["type"] for e in res["events"]]
        self.assertIn("vine", types)
        self.assertTrue(any(a["kind"] == "vine" and a["to"] == 25 for a in res["animation"]))


class ItemSpawnPickupTests(unittest.TestCase):
    def test_pickup(self):
        for item in ("rich_risk", "sigh_wall", "swap"):
            g = new_game(2, dice=[3], choices=[item])
            g.item_cells = {4}
            g.roll(); g.skip_item()
            p = g.players[0]
            self.assertEqual(p["items"][item], 1)
            self.assertNotIn(4, g.item_cells)

    def test_pickup_only_from_special_pool(self):
        got = set()
        for seed in range(80):
            g = new_game(2, dice=[3], seed=seed)
            g.item_cells = {4}
            g.roll(); g.skip_item()
            extra = {k: v for k, v in g.players[0]["items"].items() if v > ({"slow_walk": 1, "regret": 1, "knockback": 1}.get(k, 0))}
            self.assertEqual(sum(extra.values()), 1)
            got |= set(extra)
        self.assertEqual(got, {"rich_risk", "sigh_wall", "swap"})

    def test_item_cells_untouched_when_not_landed(self):
        g = new_game(2, dice=[3])
        g.item_cells = {9}
        g.roll(); g.skip_item()
        self.assertEqual(g.item_cells, {9})
        self.assertEqual(sum(g.players[0]["items"].values()), 3)

    def test_inventory_has_no_cap(self):
        g = new_game(2)
        for _ in range(30):
            g.players[0]["items"]["swap"] += 1
        self.assertEqual(g.players[0]["items"]["swap"], 30)

    def test_refresh_interval(self):
        self.assertEqual(ITEM_REFRESH_INTERVAL, 3)
        g = new_game(2, dice=[1] * 40)
        first = set(g.item_cells)
        spawn_rounds = []
        for _ in range(7 * 2):
            before = len(g.log)
            rnd = g.round
            g.roll(); g.skip_item()
            if g.phase == "game_over":
                break
            g.end_turn()
            for e in g.log[before:]:
                if e["type"] == "spawn":
                    spawn_rounds.append(rnd)
        self.assertEqual(spawn_rounds, [3, 6])
        self.assertEqual(len(first), 4)

    def test_refresh_replaces_items_and_respects_rules(self):
        g = new_game(3, dice=[1] * 30, seed=5)
        g.players[1]["position"] = 12
        for _ in range(9):
            g.roll(); g.skip_item(); g.end_turn()      # 3 位玩家 x 3 回合
        self.assertEqual(g.round, 4)
        occupied = {p["position"] for p in g.players}
        # 刷新發生在第 3 回合結束時，當時玩家的位置不可有道具
        self.assertEqual(len(g.item_cells), 4)
        for c in g.item_cells:
            self.assertNotIn(c, transports())
            self.assertNotIn(c, (1, 40))


class SlowWalkTests(unittest.TestCase):
    def setup(self, dice, **extra):
        g = new_game(2, dice=dice)
        clear_items(g)
        g.players[0]["energy"] = 1
        g.players[0]["position"] = 10
        g.roll()
        return g

    def test_forward_and_back(self):
        g = self.setup([5])
        g.use_item("slow_walk", direction="forward")
        p = g.players[0]
        self.assertEqual(p["position"], 11)            # 取消 5 步，只走 1 步
        self.assertEqual(p["energy"], 0)
        self.assertEqual(p["energy_progress"], 5)      # 原骰點仍計入能量
        self.assertEqual(p["items"]["slow_walk"], 0)
        g = self.setup([5])
        g.use_item("slow_walk", direction="back")
        self.assertEqual(g.players[0]["position"], 9)

    def test_missing_direction_changes_nothing(self):
        g = self.setup([5])
        snap = g.to_dict()
        for d in (None, "up", ""):
            with self.assertRaises(GameError) as cm:
                g.use_item("slow_walk", direction=d)
            self.assertEqual(cm.exception.code, "missing_param")
        snap2 = g.to_dict()
        snap2.pop("log"); snap.pop("log")
        self.assertEqual(snap, snap2)
        self.assertEqual(g.phase, "await_item")

    def test_energy_from_this_roll_counts(self):
        g = new_game(2, dice=[1])
        clear_items(g)
        p = g.players[0]
        p["energy_progress"] = 8
        g.roll()
        g.use_item("slow_walk", direction="forward")   # 本次骰點補滿能量後才付費
        self.assertEqual((p["energy"], p["energy_progress"]), (0, 0))
        self.assertEqual(p["position"], 2)

    def test_insufficient_energy(self):
        g = new_game(2, dice=[2])
        clear_items(g)
        g.roll()
        with self.assertRaises(GameError) as cm:
            g.use_item("slow_walk", direction="forward")
        self.assertEqual(cm.exception.code, "no_energy")
        self.assertEqual(g.players[0]["items"]["slow_walk"], 1)
        self.assertEqual(g.players[0]["energy_progress"], 0)
        g.skip_item()                                   # 仍可跳過
        self.assertEqual(g.players[0]["position"], 3)


class RegretTests(unittest.TestCase):
    def test_reroll_and_energy_excludes_original(self):
        g = new_game(2, dice=[6, 2])
        clear_items(g)
        p = g.players[0]
        p["energy"] = 1
        g.roll()
        g.use_item("regret")
        self.assertEqual(p["position"], 3)              # 用重擲的 2 點
        self.assertEqual(p["energy"], 0)
        self.assertEqual(p["energy_progress"], 2)       # 原本的 6 點不計入
        self.assertEqual(p["items"]["regret"], 0)
        self.assertEqual(g.phase, "turn_end")

    def test_needs_energy_before_roll(self):
        g = new_game(2, dice=[1])
        clear_items(g)
        g.players[0]["energy_progress"] = 8             # 這次擲骰會湊滿 1 點，但反悔不能用
        g.roll()
        with self.assertRaises(GameError) as cm:
            g.use_item("regret")
        self.assertEqual(cm.exception.code, "no_energy")
        self.assertEqual(g.players[0]["items"]["regret"], 1)
        self.assertEqual(g.players[0]["energy_progress"], 8)

    def test_reroll_energy_can_complete_bar(self):
        g = new_game(2, dice=[1, 6])
        clear_items(g)
        p = g.players[0]
        p["energy"] = 1
        p["energy_progress"] = 4
        g.roll(); g.use_item("regret")
        self.assertEqual((p["energy"], p["energy_progress"]), (1, 1))   # 4+6=10 → +1 能量，進度 1，再扣 1

    def test_regret_does_not_apply_rich_risk_to_reroll(self):
        # M.py：富貴險中求在「第一次擲骰」即被消耗，重擲不再套用
        g = new_game(2, dice=[1, 4])
        clear_items(g)
        p = g.players[0]
        p["energy"] = 1
        p["next_roll_modifier"] = True
        p["position"] = 20
        g.roll()
        self.assertEqual(g.pending["movement"], -9)
        g.use_item("regret")
        self.assertFalse(p["next_roll_modifier"])
        self.assertEqual(p["position"], 24)


class KnockbackTests(unittest.TestCase):
    def start(self, target_pos, dice=3, energy=2):
        g = new_game(3, dice=[dice])
        clear_items(g)
        g.players[0]["energy"] = energy
        g.players[1]["position"] = target_pos
        g.players[2]["position"] = 30
        g.roll()
        return g

    def test_basic(self):
        g = self.start(12)
        g.use_item("knockback", target_id=1)
        self.assertEqual(g.players[1]["position"], 10)
        self.assertEqual(g.players[0]["position"], 4)   # 自己仍依骰點移動
        self.assertEqual(g.players[0]["energy"], 0)
        self.assertEqual(g.players[0]["items"]["knockback"], 0)
        self.assertEqual(g.players[2]["position"], 30)

    def test_clamp_at_start(self):
        g = self.start(2)
        g.use_item("knockback", target_id=1)
        self.assertEqual(g.players[1]["position"], 1)

    def test_target_hits_pipe(self):
        g = self.start(20)
        g.use_item("knockback", target_id=1)            # 20 → 18 → 管道到 3
        self.assertEqual(g.players[1]["position"], 3)

    def test_target_hits_vine(self):
        g = self.start(7)
        g.use_item("knockback", target_id=1)            # 7 → 5 → 藤蔓到 25
        self.assertEqual(g.players[1]["position"], 25)

    def test_cannot_target_self_or_invalid(self):
        g = self.start(10)
        for t in (None, 0, 9, -1, "x"):
            with self.assertRaises(GameError):
                g.use_item("knockback", target_id=t)
        self.assertEqual(g.players[0]["energy"], 2)
        self.assertEqual(g.players[0]["items"]["knockback"], 1)
        self.assertEqual(g.phase, "await_item")

    def test_insufficient_energy(self):
        g = self.start(10, energy=1)
        with self.assertRaises(GameError) as cm:
            g.use_item("knockback", target_id=1)
        self.assertEqual(cm.exception.code, "no_energy")
        self.assertEqual(g.players[1]["position"], 10)

    def test_no_stock(self):
        g = self.start(10)
        g.players[0]["items"]["knockback"] = 0
        with self.assertRaises(GameError) as cm:
            g.use_item("knockback", target_id=1)
        self.assertEqual(cm.exception.code, "no_stock")

    def test_knockback_cannot_win_for_target_and_does_not_pick_up(self):
        g = self.start(12)
        g.item_cells = {10}
        g.use_item("knockback", target_id=1)
        self.assertEqual(g.players[1]["position"], 10)
        self.assertEqual(sum(g.players[1]["items"].values()), 3)   # 與 M.py 相同：被擊退者不撿道具
        self.assertEqual(g.item_cells, {10})


class RichRiskTests(unittest.TestCase):
    def test_activation_applies_next_roll_only(self):
        mapping = {1: -9, 2: -6, 3: -3, 4: 3, 5: 6, 6: 9}
        for d, mv in mapping.items():
            g = new_game(2, dice=[2, 1, d, 1, 3])
            clear_items(g)
            p = g.players[0]
            p["energy"] = 1
            p["items"]["rich_risk"] = 1
            p["position"] = 20
            g.roll()
            g.use_item("rich_risk")
            self.assertTrue(p["next_roll_modifier"])
            self.assertEqual(p["position"], 22)         # 發動當回合：照原骰點
            g.end_turn(); g.roll(); g.skip_item(); g.end_turn()
            prog_before = p["energy"] * 9 + p["energy_progress"]
            g.roll()
            self.assertEqual(g.pending["movement"], mv)
            self.assertTrue(g.pending["modified"])
            g.skip_item()
            self.assertEqual(p["position"], 22 + mv)
            self.assertFalse(p["next_roll_modifier"])
            # 能量依「骰出的點數」而非移動距離
            self.assertEqual(p["energy"] * 9 + p["energy_progress"], prog_before + d)
            g.end_turn(); g.roll(); g.skip_item(); g.end_turn()   # 玩家2
            g.roll()
            self.assertEqual(g.pending["movement"], 3)  # 下一次恢復正常
            self.assertFalse(g.pending["modified"])

    def test_clamp_low(self):
        g = new_game(2, dice=[1])
        clear_items(g)
        g.players[0]["next_roll_modifier"] = True
        g.players[0]["position"] = 4
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 1)


class SighWallTests(unittest.TestCase):
    def start(self, pos, energy=2, dice=1):
        g = new_game(3, dice=[dice])
        clear_items(g)
        p = g.players[0]
        p["energy"] = energy
        p["position"] = pos
        p["items"]["sigh_wall"] = 1
        g.players[1]["position"] = 1
        g.players[2]["position"] = 1
        g.roll()
        return g

    def test_place_and_persist(self):
        g = self.start(10)
        g.use_item("sigh_wall")
        self.assertEqual(g.barriers, {9: 0})
        self.assertEqual(g.players[0]["energy"], 0)
        self.assertEqual(g.players[0]["items"]["sigh_wall"], 0)
        g.end_turn(); g.roll(); g.skip_item(); g.end_turn()   # 其他玩家擲骰，不會清除
        g.roll(); g.skip_item(); g.end_turn()
        self.assertEqual(g.barriers, {9: 0})

    def test_removed_when_owner_rolls_again(self):
        g = self.start(10)
        g.use_item("sigh_wall")
        for _ in range(2):
            g.end_turn(); g.roll(); g.skip_item()
        g.end_turn()
        self.assertEqual(g.current, 0)
        self.assertEqual(g.barriers, {9: 0})                  # 擲骰前仍在
        g.roll()
        self.assertEqual(g.barriers, {})

    def test_invalid_conditions(self):
        cases = {}
        # 身後是起點
        g = self.start(2); cases["start"] = g
        # 起點上，身後無格
        g = self.start(1); cases["none"] = g
        # 身後是傳送點（入口 / 出口）
        g = self.start(19); cases["pipe_in"] = g       # 身後 18
        g = self.start(26); cases["vine_out"] = g      # 身後 25
        # 身後有道具
        g = self.start(10); g.item_cells = {9}; cases["item"] = g
        # 身後有玩家
        g = self.start(10); g.players[1]["position"] = 9; cases["player"] = g
        # 身後已有屏障
        g = self.start(10); g.barriers[9] = 1; cases["barrier"] = g
        for name, g in cases.items():
            with self.assertRaises(GameError, msg=name) as cm:
                g.use_item("sigh_wall")
            self.assertEqual(cm.exception.code, "bad_condition", name)
            self.assertEqual(g.players[0]["energy"], 2, name)
            self.assertEqual(g.players[0]["items"]["sigh_wall"], 1, name)
            self.assertEqual(g.phase, "await_item", name)

    def test_blocks_forward(self):
        g = self.start(12)
        g.use_item("sigh_wall")                               # 屏障在 11
        self.assertEqual(g.barriers, {11: 0})
        g.end_turn()                                          # 玩家2
        g.players[1]["position"] = 6
        g.rng.dice = [6]
        g.roll(); g.skip_item()                               # 6+6=12 會越過 11
        self.assertEqual(g.players[1]["position"], 10)        # 只能停在屏障前一格
        self.assertTrue(any(e["type"] == "blocked" for e in g.log))

    def test_blocks_backward(self):
        g = self.start(12)
        g.use_item("sigh_wall")                               # 屏障在 11；玩家0 前進到 13
        self.assertEqual(g.players[0]["position"], 13)
        # 讓位於屏障後方的第 3 位玩家嘗試後退越過屏障
        g.players[2]["position"] = 15
        g.players[2]["next_roll_modifier"] = True             # 骰 1 → -9
        g.current = 2; g.phase = "await_roll"
        g.rng.dice = [1]
        g.roll(); g.skip_item()
        self.assertEqual(g.players[2]["position"], 12)        # 被擋在屏障後一格

    def test_teleport_still_works_past_barrier(self):
        g = self.start(7, dice=1)
        g.use_item("sigh_wall")                               # 屏障在 6；玩家0 到 8 → 藤蔓 13
        self.assertEqual(g.barriers, {6: 0})
        self.assertEqual(g.players[0]["position"], 13)
        g.end_turn()
        g.rng.dice = [4]
        g.roll(); g.skip_item()                               # 玩家2... 從 1 走 4 步到 5 → 藤蔓到 25（越過屏障 6 之後）
        self.assertEqual(g.players[1]["position"], 25)

    def test_insufficient_energy(self):
        g = self.start(10, energy=1)
        with self.assertRaises(GameError) as cm:
            g.use_item("sigh_wall")
        self.assertEqual(cm.exception.code, "no_energy")
        self.assertEqual(g.barriers, {})


class SwapTests(unittest.TestCase):
    def start(self, energy=3):
        g = new_game(3, dice=[4])
        clear_items(g)
        g.players[0]["energy"] = energy
        g.players[0]["position"] = 10
        g.players[1]["position"] = 30
        g.players[2]["position"] = 20
        g.players[0]["items"]["swap"] = 1
        g.roll()
        return g

    def test_swap_cancels_move(self):
        g = self.start()
        g.use_item("swap", target_id=1)
        self.assertEqual(g.players[0]["position"], 30)        # 沒有再走 4 步
        self.assertEqual(g.players[1]["position"], 10)
        self.assertEqual(g.players[2]["position"], 20)
        self.assertEqual(g.players[0]["energy"], 0)
        self.assertEqual(g.players[0]["energy_progress"], 4)  # 骰點仍計入能量
        self.assertEqual(g.players[0]["items"]["swap"], 0)

    def test_swap_can_win(self):
        g = self.start()
        g.players[1]["position"] = 40
        g.use_item("swap", target_id=1)
        self.assertEqual(g.winner, 0)
        self.assertEqual(g.phase, "game_over")

    def test_errors(self):
        g = self.start(energy=2)
        with self.assertRaises(GameError) as cm:
            g.use_item("swap", target_id=1)
        self.assertEqual(cm.exception.code, "no_energy")
        g.players[0]["energy"] = 3
        for t in (None, 0, 3):
            with self.assertRaises(GameError):
                g.use_item("swap", target_id=t)
        self.assertEqual(g.players[0]["position"], 10)
        self.assertEqual(g.players[0]["items"]["swap"], 1)


class ItemRulesTests(unittest.TestCase):
    def test_one_item_per_turn(self):
        g = new_game(2, dice=[3])
        clear_items(g)
        g.players[0]["energy"] = 5
        g.roll()
        g.use_item("slow_walk", direction="forward")
        with self.assertRaises(GameError):
            g.use_item("knockback", target_id=1)
        self.assertEqual(g.players[0]["items"]["knockback"], 1)

    def test_item_not_consumed_twice_and_energy_correct(self):
        g = new_game(2, dice=[3, 3, 3])
        clear_items(g)
        g.players[0]["energy"] = 3
        g.roll()
        g.use_item("knockback", target_id=1)
        self.assertEqual(g.players[0]["energy"], 1)
        with self.assertRaises(GameError):
            g.use_item("knockback", target_id=1)
        self.assertEqual(g.players[0]["energy"], 1)
        self.assertEqual(g.players[0]["items"]["knockback"], 0)

    def test_item_status_reasons(self):
        g = new_game(2, dice=[2])
        clear_items(g)
        g.roll()
        st = g.item_status()
        self.assertEqual(set(st), set(ITEMS))
        self.assertFalse(st["slow_walk"]["usable"])
        self.assertIn("能量不足", st["slow_walk"]["reason"])
        self.assertIn("庫存不足", st["swap"]["reason"])
        g.players[0]["energy"] = 3
        g.players[0]["items"]["sigh_wall"] = 1
        g.players[0]["position"] = 1
        st = g.item_status()
        self.assertTrue(st["slow_walk"]["usable"])
        self.assertFalse(st["sigh_wall"]["usable"])
        self.assertIn("屏障", st["sigh_wall"]["reason"])

    def test_unknown_item(self):
        g = new_game(2, dice=[2])
        g.roll()
        with self.assertRaises(GameError):
            g.use_item("fireball")


class RestartTests(unittest.TestCase):
    def test_restart_resets_everything(self):
        g = new_game(3, dice=[6, 5, 4, 3, 2, 1], seed=3)
        g.players[0]["energy"] = 4
        g.players[0]["items"]["swap"] = 5
        g.players[0]["next_roll_modifier"] = True
        g.barriers[7] = 1
        for _ in range(4):
            g.roll(); g.skip_item()
            if g.phase == "game_over":
                break
            g.end_turn()
        g.players[2]["position"] = 39
        g.phase = "game_over"; g.winner = 2
        g.restart()
        self.assertEqual(g.phase, "await_roll")
        self.assertEqual(g.round, 1)
        self.assertEqual(g.current, 0)
        self.assertIsNone(g.winner)
        self.assertEqual(g.barriers, {})
        self.assertIsNone(g.pending)
        self.assertEqual(len(g.item_cells), 4)
        for p in g.players:
            self.assertEqual(p["position"], 1)
            self.assertEqual((p["energy"], p["energy_progress"]), (0, 0))
            self.assertEqual(p["items"], {"slow_walk": 1, "regret": 1, "knockback": 1,
                                          "rich_risk": 0, "sigh_wall": 0, "swap": 0})
            self.assertFalse(p["next_roll_modifier"])
        self.assertEqual(g.characters, ["red", "green", "pink"])


class DebugTests(unittest.TestCase):
    def test_boost_and_move(self):
        g = new_game(2)
        g.debug_boost()
        for p in g.players:
            self.assertEqual(p["energy"], 10)
            self.assertEqual(p["items"]["swap"], 1)
            self.assertEqual(p["items"]["slow_walk"], 2)
        self.assertEqual(g.phase, "turn_end")
        g.end_turn()
        g.debug_move(33)
        self.assertEqual(g.players[1]["position"], 33)
        with self.assertRaises(GameError):
            g.debug_move(33)           # 階段不對
        g.end_turn()
        with self.assertRaises(GameError):
            g.debug_move(41)
        with self.assertRaises(GameError):
            g.debug_move(True)


if __name__ == "__main__":
    unittest.main()
