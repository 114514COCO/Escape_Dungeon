import unittest

from tests.helpers import FakeRng, clear_items, new_game  # noqa: F401
from game import Game, GameError
from game.board import get_cell_number, get_layer, get_position
from game.constants import ITEMS, ITEM_REFRESH_INTERVAL, PIPES, VINES, ITEM_IDS


def transports():
    from game.board import transport_cells
    return transport_cells()


def entrances():
    from game.constants import ENTRANCE_CELLS
    return ENTRANCE_CELLS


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
        for seed in range(60):
            g = new_game(4, seed=seed)
            self.assertEqual(len(g.item_cells), 6)                       # 場上 6 個？方塊
            layers = {get_layer(c) for c in g.item_cells}
            self.assertEqual(layers, {1, 2, 3, 4}, "每層至少要有一個")
            for c in g.item_cells:
                self.assertNotIn(c, entrances())                        # 入口不行；管道／藤蔓終點可以
                self.assertNotIn(c, (1, 40))
                self.assertNotIn(c, {p["position"] for p in g.players})
            self.assertEqual(len(g.hidden), 2)                           # 2 個隱藏道具的觸發點
            for c, h in g.hidden.items():
                self.assertNotIn(c, entrances())
                self.assertNotIn(c, (1, 40))
                self.assertNotIn(c, g.item_cells)
                self.assertFalse(h["revealed"])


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

    def test_exact_finish_wins(self):
        g = new_game(2, dice=[4])
        clear_items(g)
        g.players[0]["position"] = 36
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 40)
        self.assertEqual(g.phase, "game_over")
        self.assertEqual(g.winner, 0)
        for fn in (g.roll, g.skip_item, g.end_turn):
            with self.assertRaises(GameError):
                fn()

    def test_overshoot_returns_to_start_and_walks_remaining(self):
        # 38 + 6：走 2 步到 40，剩 4 步 → 傳送回起點再走 4 格 → 第 5 格（藤蔓入口）→ 25
        g = new_game(2, dice=[6])
        clear_items(g)
        g.players[0]["position"] = 38
        g.roll()
        self.assertEqual(g.to_dict()["pending"]["preview_cell"], 5)
        res = g.skip_item()
        self.assertEqual(g.players[0]["position"], 25)
        self.assertIsNone(g.winner)
        self.assertEqual(g.phase, "turn_end")
        kinds = [a["kind"] for a in res["animation"] if a["type"] == "move"]
        self.assertEqual(kinds, ["walk", "return", "walk", "vine"])
        self.assertTrue(any(e["type"] == "bounce" for e in res["events"]))

    def test_overshoot_variants(self):
        for pos, d, expect in [(39, 2, 2), (39, 6, 6), (37, 4, 2), (35, 6, 2), (36, 5, 2), (38, 4, 3)]:
            # 剩餘 = pos + d - 40；落點 = 1 + 剩餘（可能再遇到傳送）
            g = new_game(2, dice=[d])
            clear_items(g)
            g.players[0]["position"] = pos
            g.roll(); g.skip_item()
            remain = pos + d - 40
            land = 1 + remain
            from game.constants import PIPES, VINES
            land = {**PIPES, **VINES}.get(land, land)
            self.assertEqual(g.players[0]["position"], land, (pos, d))

    def test_land_exactly_on_39_does_not_win(self):
        g = new_game(2, dice=[1])
        clear_items(g)
        g.players[0]["position"] = 38
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 39)
        self.assertIsNone(g.winner)

    def test_walking_backward_from_start_never_wraps_to_goal(self):
        g = new_game(2, dice=[1])
        clear_items(g)
        g.players[0]["next_roll_modifier"] = True          # 1 → -9
        g.players[0]["position"] = 1
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 1)
        g = new_game(2, dice=[1])
        clear_items(g)
        g.players[0]["next_roll_modifier"] = True
        g.players[0]["position"] = 5
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 1)       # 後退停在起點，不會回到終點

    def test_overshoot_second_leg_blocked_by_barrier(self):
        g = new_game(2, dice=[6])
        clear_items(g)
        g.players[0]["position"] = 38
        g.barriers = {4: 1}                                  # 起點後第 2 段路徑上有咚咚
        g.roll()
        self.assertEqual(g.to_dict()["pending"]["preview_cell"], 3)
        g.skip_item()
        self.assertEqual(g.players[0]["position"], 3 if 3 not in PIPES and 3 not in VINES else 3)

    def test_overshoot_first_leg_blocked_by_barrier_no_bounce(self):
        g = new_game(2, dice=[6])
        clear_items(g)
        g.players[0]["position"] = 36
        g.barriers = {39: 1}
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 38 if 38 not in PIPES else 23)

    def test_slow_walk_forward_from_39_wins(self):
        g = new_game(2, dice=[3])
        clear_items(g)
        g.players[0]["position"] = 39
        g.players[0]["energy"] = 1
        g.roll()
        g.use_item("slow_walk", direction="forward")
        self.assertEqual(g.winner, 0)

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
        for item in ITEM_IDS:                                # ？方塊可抽到全部六種道具
            g = new_game(2, dice=[3], choices=[item])
            g.item_cells = {4}
            before = g.players[0]["items"][item]
            g.roll(); g.skip_item()
            p = g.players[0]
            self.assertEqual(p["items"][item], before + 1, item)
            self.assertNotIn(4, g.item_cells)

    def test_pickup_pool_covers_all_six(self):
        got = set()
        for seed in range(200):
            g = new_game(2, dice=[3], seed=seed)
            g.item_cells = {4}
            g.hidden = {}
            g.roll(); g.skip_item()
            p = g.players[0]
            initial = {k: ITEMS[k]["initial"] for k in ITEM_IDS}
            extra = {k for k in ITEM_IDS if p["items"][k] > initial[k]}
            self.assertEqual(len(extra), 1)
            got |= extra
        self.assertEqual(got, set(ITEM_IDS))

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

    def test_refresh_interval_is_four_rounds(self):
        self.assertEqual(ITEM_REFRESH_INTERVAL, 4)
        g = new_game(2, dice=[1] * 80)
        spawn_rounds, hidden_rounds = [], []
        for _ in range(9 * 2):
            before = len(g.log)
            rnd = g.round
            g.roll(); g.skip_item()
            if g.phase == "game_over":
                break
            g.end_turn()
            for e in g.log[before:]:
                if e["type"] == "spawn":
                    spawn_rounds.append(rnd)
                if e["type"] == "hidden_spawn":
                    hidden_rounds.append(rnd)
        self.assertEqual(spawn_rounds, [4, 8])
        self.assertEqual(hidden_rounds, [])                    # 隱藏道具不再依回合刷新（改為觸發點機制）

    def test_refresh_keeps_six_blocks_one_per_layer(self):
        for seed in range(40):
            g = new_game(4, dice=[1] * 200, seed=seed)
            for _ in range(4 * 4):                         # 4 回合 x 4 人
                g.roll(); g.skip_item(); g.end_turn()
            self.assertEqual(g.round, 5)
            self.assertEqual(len(g.item_cells), 6, seed)
            self.assertEqual({get_layer(c) for c in g.item_cells}, {1, 2, 3, 4}, seed)
            for c in g.item_cells:
                self.assertNotIn(c, entrances())
                self.assertNotIn(c, (1, 40))
            revealed = [c for c, h in g.hidden.items() if h["revealed"]]
            # 新規則：不是「2 個觸發點」，就是「1 株已長出的草」
            self.assertTrue((len(g.hidden) == 2 and not revealed) or (len(g.hidden) == 1 and len(revealed) == 1), seed)
            for c in g.hidden:
                self.assertNotIn(c, g.item_cells)
                self.assertNotIn(c, entrances())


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

    def test_energy_from_this_roll_cannot_pay_but_is_credited_after_move(self):
        # 進度 8 + 骰 1 會湊滿 1 能量，但要等移動後才入帳 → 本回合不能用來發動道具
        g = new_game(2, dice=[1])
        clear_items(g)
        p = g.players[0]
        p["energy_progress"] = 8
        g.roll()
        with self.assertRaises(GameError) as cm:
            g.use_item("slow_walk", direction="forward")
        self.assertEqual(cm.exception.code, "no_energy")
        self.assertEqual((p["energy"], p["energy_progress"]), (0, 8))
        # 已持有 1 能量時可發動；移動後本次骰點才計入（8+1=9 → +1 能量）
        g = new_game(2, dice=[1])
        clear_items(g)
        p = g.players[0]
        p["energy"], p["energy_progress"] = 1, 8
        g.roll()
        g.use_item("slow_walk", direction="forward")
        self.assertEqual((p["energy"], p["energy_progress"]), (1, 0))    # -1 付費 +1 入帳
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
        # M.py：幸運骰子在「第一次擲骰」即被消耗，重擲不再套用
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
        g = self.start(4); cases["pipe_out"] = g       # 身後 3（管道終點）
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


class SighWallV13Tests(unittest.TestCase):
    """咚咚可放在藤蔓起點、？方塊（砸爛）、已長出的草（砸爛）。"""

    def start(self, pos, energy=2, dice=1, n=3):
        g = new_game(n, dice=[dice])
        clear_items(g)
        g.hidden = {}
        p = g.players[0]
        p["energy"], p["position"] = energy, pos
        p["items"]["sigh_wall"] = 1
        for i in range(1, n):
            g.players[i]["position"] = 1
        g.roll()
        return g

    def test_can_seal_a_vine_entrance(self):
        for entrance in (5, 8, 29):
            g = self.start(entrance + 1)
            g.use_item("sigh_wall")
            self.assertEqual(g.barriers, {entrance: 0}, entrance)

    def test_sealed_vine_cannot_be_used(self):
        # 咚咚在藤蔓起點 5：從 1 走 4 步會被擋在第 4 格，不會爬藤蔓
        g = new_game(3, dice=[4])
        clear_items(g)
        g.barriers = {5: 1}
        g.players[0]["position"] = 1
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 4)
        # 從上方往回退也過不去
        g = new_game(3, dice=[2])
        clear_items(g)
        g.barriers = {8: 1}
        g.players[0]["position"] = 12
        g.players[0]["next_roll_modifier"] = True            # 2 → -6：12-6=6 會越過 8
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 9)

    def test_smashes_question_block(self):
        g = self.start(10)
        g.item_cells = {9, 22}
        res = g.use_item("sigh_wall")
        self.assertEqual(g.item_cells, {22})                  # 9 號？方塊被砸爛
        self.assertEqual(g.barriers, {9: 0})
        self.assertTrue(any(e["type"] == "smash" and e["what"] == "qblock" for e in res["events"]))
        self.assertEqual([a["smash"] for a in res["animation"] if a["type"] == "barrier"], [["qblock"]])

    def test_smash_does_not_give_the_item(self):
        g = self.start(10)
        g.item_cells = {9}
        before = dict(g.players[0]["items"])
        g.use_item("sigh_wall")
        after = g.players[0]["items"]
        self.assertEqual({k: before[k] - after[k] for k in before}, {"slow_walk": 0, "regret": 0, "knockback": 0, "rich_risk": 0, "sigh_wall": 1, "swap": 0})

    def test_smashes_revealed_sprout_and_respawns_triggers(self):
        g = self.start(10)
        g.hidden = {9: {"type": "pow", "revealed": True}}
        res = g.use_item("sigh_wall")
        self.assertNotIn(9, g.hidden)
        self.assertEqual(len(g.hidden), 2)                    # 草被砸爛：觸發點重新生成
        self.assertTrue(all(not h["revealed"] for h in g.hidden.values()))
        self.assertEqual(g.barriers, {9: 0})
        self.assertNotIn(9, g.hidden)
        self.assertEqual([a["smash"] for a in res["animation"] if a["type"] == "barrier"], [["sprout"]])

    def test_unrevealed_trigger_is_not_smashed(self):
        g = self.start(10)
        g.hidden = {9: {"type": "pow", "revealed": False}, 20: {"type": "radish", "revealed": False}}
        g.use_item("sigh_wall")
        self.assertEqual(set(g.hidden), {9, 20})              # 地下的觸發點不受影響

    def test_pipe_cells_always_forbidden_even_with_block_or_sprout(self):
        """V1.4：管道的入口與終點一律不能放咚咚（即使上面有？方塊或草）。"""
        for pos, why in [(19, "管道入口 18"), (35, "管道入口 34"), (39, "管道入口 38"), (4, "管道終點 3"),
                         (15, "管道終點 14"), (24, "管道終點 23")]:
            for extra in ("none", "block", "sprout"):
                g = self.start(pos)
                if extra == "block":
                    g.item_cells = {pos - 1}
                if extra == "sprout":
                    g.hidden = {pos - 1: {"type": "pow", "revealed": True}}
                with self.assertRaises(GameError, msg=f"{why}/{extra}") as cm:
                    g.use_item("sigh_wall")
                self.assertEqual(cm.exception.code, "bad_condition", f"{why}/{extra}")
                self.assertEqual(g.barriers, {}, f"{why}/{extra}")
                self.assertEqual(g.players[0]["energy"], 2)

    def test_vine_exit_allowed_and_vine_becomes_unusable(self):
        """V1.4：咚咚可放在藤蔓終點，藤蔓就無法使用，玩家抵達藤蔓起點只會停在該格。"""
        for exit_cell, entrance in ((25, 5), (13, 8), (32, 29)):
            for extra in ("none", "block", "sprout"):
                g = self.start(exit_cell + 1)
                if extra == "block":
                    g.item_cells = {exit_cell}
                if extra == "sprout":
                    g.hidden = {exit_cell: {"type": "pow", "revealed": True}}
                g.use_item("sigh_wall")
                self.assertEqual(g.barriers, {exit_cell: 0}, (exit_cell, extra))
                self.assertNotIn(exit_cell, g.item_cells)
            # 對手走到藤蔓起點：停住、不能爬
            g = new_game(3, dice=[entrance - 1 if entrance - 1 <= 6 else 3])
            clear_items(g)
            g.barriers = {exit_cell: 1}
            start = entrance - (entrance - 1 if entrance - 1 <= 6 else 3)
            g.players[0]["position"] = start
            g.roll(); res = g.skip_item()
            self.assertEqual(g.players[0]["position"], entrance, (exit_cell, entrance))
            self.assertTrue(any(e["type"] == "transport_blocked" for e in res["events"]))

    def test_door_is_smashed_by_sigh_wall(self):
        g = self.start(10)
        g.portals = {9: 1, 22: 2}
        res = g.use_item("sigh_wall")
        self.assertEqual(g.portals, {22: 2})                   # 只有被砸的那扇消失
        self.assertEqual([a["smash"] for a in res["animation"] if a["type"] == "barrier"], [["door"]])
        self.assertTrue(any(e["type"] == "smash" and e["what"] == "door" and e["owner"] == 1 for e in res["events"]))


    def test_pipe_exit_blocked_by_barrier(self):
        g = new_game(2, dice=[5])
        clear_items(g)
        g.barriers = {3: 1}                                    # 出口 3 被咚咚堵住
        g.players[0]["position"] = 13
        g.roll(); res = g.skip_item()
        self.assertEqual(g.players[0]["position"], 18)         # 留在入口，沒掉進去
        self.assertTrue(any(e["type"] == "transport_blocked" for e in res["events"]))
        self.assertNotIn(g.players[0]["position"], g.barriers)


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
        self.assertIn("咚咚", st["sigh_wall"]["reason"])

    def test_unknown_item(self):
        g = new_game(2, dice=[2])
        g.roll()
        with self.assertRaises(GameError):
            g.use_item("fireball")


class EnergyTimingTests(unittest.TestCase):
    """所有道具（含反悔）都只能用「擲骰前已入帳」的能量；本次骰點在移動後才入帳。"""

    def test_every_item_rejects_energy_that_this_roll_would_complete(self):
        for item, kw, cost in [("slow_walk", {"direction": "forward"}, 1), ("regret", {}, 1),
                               ("knockback", {"target_id": 1}, 2), ("rich_risk", {}, 1),
                               ("sigh_wall", {}, 2), ("swap", {"target_id": 1}, 3)]:
            g = new_game(2, dice=[6])
            clear_items(g)
            p = g.players[0]
            p["energy"] = cost - 1                 # 差 1 點
            p["energy_progress"] = 8               # 本次骰 6 會湊滿 1 點，但不算
            p["position"] = 10
            p["items"][item] = 1
            g.roll()
            with self.assertRaises(GameError, msg=item) as cm:
                g.use_item(item, **kw)
            self.assertEqual(cm.exception.code, "no_energy", item)
            self.assertFalse(g.item_status()[item]["usable"], item)
            self.assertEqual((p["energy"], p["energy_progress"]), (cost - 1, 8), item)

    def test_energy_credit_happens_after_movement_events(self):
        g = new_game(2, dice=[6])
        clear_items(g)
        p = g.players[0]
        p["energy_progress"] = 8
        g.roll()
        res = g.skip_item()
        types = [e["type"] for e in res["events"]]
        self.assertLess(types.index("move"), types.index("energy"))
        self.assertEqual((p["energy"], p["energy_progress"]), (1, 5))
        # 下一個回合才能用
        g.end_turn(); g.rng.dice = [2]; g.roll(); g.skip_item(); g.end_turn()
        g.rng.dice = [2]
        g.roll()
        self.assertTrue(g.item_status()["slow_walk"]["usable"])

    def test_item_movement_also_credits_after_move(self):
        g = new_game(2, dice=[5])
        clear_items(g)
        p = g.players[0]
        p["energy"] = 1
        g.roll()
        res = g.use_item("slow_walk", direction="forward")
        types = [e["type"] for e in res["events"]]
        self.assertLess(types.index("move"), types.index("status"))
        self.assertEqual((p["energy"], p["energy_progress"]), (0, 5))


class PreviewTests(unittest.TestCase):
    def preview(self, pos, dice, modifier=False, barriers=None):
        g = new_game(2, dice=[dice])
        clear_items(g)
        g.players[0]["position"] = pos
        g.players[0]["next_roll_modifier"] = modifier
        g.barriers = dict(barriers or {})
        g.roll()
        return g.to_dict()["pending"]["preview_cell"], g

    def test_plain_destination(self):
        self.assertEqual(self.preview(10, 3)[0], 13)
        self.assertEqual(self.preview(36, 4)[0], 40)        # 剛好抵達終點
        self.assertEqual(self.preview(38, 6)[0], 5)         # 超過終點 → 回起點再走剩下 4 格（落在藤蔓入口 5）
        self.assertEqual(self.preview(3, 6)[0], 9)

    def test_preview_is_transport_entrance_not_exit(self):
        self.assertEqual(self.preview(1, 4)[0], 5)           # 藤蔓入口 5（不是 25）
        self.assertEqual(self.preview(13, 5)[0], 18)         # 管道入口 18（不是 3）
        self.assertEqual(self.preview(30, 4)[0], 34)
        # 預覽不會改變實際狀態
        c, g = self.preview(1, 4)
        self.assertEqual(g.players[0]["position"], 1)

    def test_preview_respects_barrier_and_rich_risk(self):
        self.assertEqual(self.preview(6, 6, barriers={11: 1})[0], 10)
        self.assertEqual(self.preview(20, 1, modifier=True)[0], 11)      # -9
        self.assertEqual(self.preview(20, 6, modifier=True)[0], 29)      # +9 → 29（藤蔓入口）
        self.assertEqual(self.preview(4, 1, modifier=True)[0], 1)        # 下限 1
        c, g = self.preview(15, 1, modifier=True, barriers={10: 1})
        self.assertEqual(c, 11)                                          # -9 被屏障擋在 10+1

    def test_preview_matches_actual_landing_before_transport(self):
        for pos in (1, 9, 13, 25, 33):
            for d in range(1, 7):
                c, g = self.preview(pos, d)
                g.skip_item()
                landed = g.players[0]["position"]
                from game.constants import PIPES, VINES
                self.assertEqual(landed, {**PIPES, **VINES}.get(c, c), (pos, d))

    def test_roll_event_carries_movement(self):
        g = new_game(2, dice=[2])
        g.players[0]["next_roll_modifier"] = True
        res = g.roll()
        ev = [e for e in res["events"] if e["type"] == "roll"][0]
        self.assertEqual((ev["value"], ev["movement"], ev["modified"]), (2, -6, True))
        self.assertTrue(any(e["type"] == "modifier" for e in res["events"]))

    def test_barrier_remove_animation(self):
        g = new_game(2, dice=[1, 1, 1])
        clear_items(g)
        g.barriers = {9: 0}
        res = g.roll()
        self.assertEqual([a for a in res["animation"] if a["type"] == "barrier_remove"],
                         [{"type": "barrier_remove", "cell": 9}])


class CheatTests(unittest.TestCase):
    """隱藏的開發者指令：目前玩家所有道具各 +5、能量 +20，只限輪到自己時。"""

    def test_cheat_gives_items_and_energy_to_current_player_only(self):
        g = new_game(3, dice=[3])
        clear_items(g)
        before1 = dict(g.players[1]["items"])
        res = g.cheat()
        p = g.players[0]
        self.assertEqual(p["energy"], 20)
        self.assertEqual(p["items"], {"slow_walk": 6, "regret": 6, "knockback": 6, "rich_risk": 5, "sigh_wall": 5, "swap": 5})
        self.assertEqual(g.players[1]["items"], before1)
        self.assertEqual(g.players[1]["energy"], 0)
        self.assertTrue(any(e["type"] == "cheat" for e in res["events"]))
        self.assertEqual(g.phase, "await_roll")

    def test_cheat_also_works_after_rolling_and_stacks(self):
        g = new_game(2, dice=[3])
        clear_items(g)
        g.roll()
        g.cheat(); g.cheat()
        self.assertEqual(g.players[0]["energy"], 40)
        self.assertEqual(g.players[0]["items"]["swap"], 10)
        self.assertEqual(g.phase, "await_item")
        self.assertTrue(g.item_status()["swap"]["usable"])

    def test_cheat_refused_outside_own_turn(self):
        g = new_game(2, dice=[3])
        clear_items(g)
        g.roll(); g.skip_item()                                # turn_end
        before = snap_energy(g)
        with self.assertRaises(GameError):
            g.cheat()
        self.assertEqual(snap_energy(g), before)
        g.players[0]["position"] = 39
        g.phase = "game_over"
        with self.assertRaises(GameError):
            g.cheat()


def snap_energy(g):
    return [(p["energy"], dict(p["items"])) for p in g.players]


class RestartTests(unittest.TestCase):
    def test_restart_resets_everything(self):
        g = new_game(3, dice=[6, 5, 4, 3, 2, 1], seed=3)
        g.players[0]["energy"] = 4
        g.players[0]["items"]["swap"] = 5
        g.players[0]["next_roll_modifier"] = True
        g.barriers[7] = 1
        g.players[1]["held"] = "pow"
        g.players[2]["stun"] = 1
        g.portals = {12: 0}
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
        self.assertEqual(len(g.item_cells), 6)
        self.assertEqual(len(g.hidden), 2)
        self.assertFalse(any(h["revealed"] for h in g.hidden.values()))
        self.assertEqual(g.portals, {})
        self.assertIsNone(g.pending_portal)
        for p in g.players:
            self.assertIsNone(p["held"])
            self.assertEqual(p["stun"], 0)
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
