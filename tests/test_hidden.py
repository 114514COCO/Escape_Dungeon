"""隱藏道具（POW／傳送門／大蘿蔔）、拔起、舉頭上、丟棄、暈厥、紅門、改名與抽取池。"""
import unittest

from game import GameError
from game.board import get_layer, transport_cells
transports = transport_cells
from game.constants import ENTRANCE_CELLS, HIDDEN_ITEMS, ITEMS, PIPES, VINES
from tests.helpers import clear_items, new_game


def hid(g, **cells):
    """g.hidden = {格: 類型}；字串 'u' 結尾表示尚未現身。"""
    g.hidden = {}
    for key, typ in cells.items():
        g.hidden[int(key[1:])] = {"type": typ, "revealed": not key.startswith("u")}


def ready(n=2, pos=None, held=None, energy=0, dice=()):
    g = new_game(n, dice=dice)
    clear_items(g)
    g.hidden = {}
    for i, p in (pos or {}).items():
        g.players[i]["position"] = p
    g.players[0]["held"] = held
    g.players[0]["energy"] = energy
    return g


def snap(g):
    d = g.to_dict()
    d.pop("log")
    return d


class RenameTests(unittest.TestCase):
    def test_new_names(self):
        self.assertEqual(ITEMS["sigh_wall"]["name"], "咚咚")
        self.assertEqual(ITEMS["rich_risk"]["name"], "幸運骰子")
        self.assertEqual(ITEMS["swap"]["name"], "大風吹")
        names = " ".join(i["name"] for i in ITEMS.values())
        for old in ("嘆息之壁", "富貴險中求", "奪捨"):
            self.assertNotIn(old, names)
        self.assertEqual({h["name"] for h in HIDDEN_ITEMS.values()}, {"POW", "傳送門", "大蘿蔔"})


class HiddenSpawnRevealTests(unittest.TestCase):
    def test_hidden_not_exposed_in_state_until_revealed(self):
        g = new_game(2)
        d = g.to_dict()
        self.assertEqual(d["hidden_revealed"], [])
        text = str(d)
        for typ in HIDDEN_ITEMS:
            self.assertNotIn(f"'type': '{typ}'", text)
        self.assertFalse(any("hidden" in k and k != "hidden_revealed" for k in d))
        for e in g.log:                                       # 刷新訊息不透露位置
            if e["type"] == "hidden_spawn":
                self.assertNotRegex(e["text"], r"\d+ 格")

    def test_arrival_reveals_with_message(self):
        g = ready(dice=[2], pos={0: 10})
        hid(g, u12="radish")
        g.roll()
        res = g.skip_item()
        self.assertEqual(g.players[0]["position"], 12)
        ev = [e for e in res["events"] if e["type"] == "hidden_reveal"]
        self.assertEqual(len(ev), 1)
        self.assertIn("此處好像有甚麼埋在地下！", ev[0]["text"])
        self.assertEqual(g.to_dict()["hidden_revealed"], [12])
        self.assertTrue(any(a["type"] == "reveal" and a["cell"] == 12 for a in res["animation"]))

    def test_no_reveal_when_not_arriving(self):
        g = ready(dice=[3], pos={0: 10})
        hid(g, u12="pow")
        g.roll(); g.skip_item()
        self.assertEqual(g.to_dict()["hidden_revealed"], [])

    def test_knockback_victim_arrival_reveals(self):
        g = ready(3, dice=[1], pos={0: 10, 1: 14, 2: 30}, energy=2)
        hid(g, u12="pow")
        g.roll()
        g.use_item("knockback", target_id=1)                  # 14 → 12
        self.assertEqual(g.players[1]["position"], 12)
        self.assertEqual(g.to_dict()["hidden_revealed"], [12])

    def test_hidden_does_not_block_sigh_wall(self):
        g = ready(dice=[1], pos={0: 11}, energy=2)
        g.players[0]["items"]["sigh_wall"] = 1
        hid(g, u10="pow")                                     # 第 10 格地下埋著東西
        g.roll()
        g.use_item("sigh_wall")
        self.assertEqual(g.barriers, {10: 0})

    def test_triggers_never_on_entrances_players_or_blocks(self):
        for seed in range(80):
            g = new_game(4, seed=seed)
            occupied = {p["position"] for p in g.players}
            self.assertEqual(len(g.hidden), 2)
            for c in g.hidden:
                self.assertNotIn(c, ENTRANCE_CELLS)
                self.assertNotIn(c, (1, 40))
                self.assertNotIn(c, occupied)
                self.assertNotIn(c, g.item_cells)

    def test_triggers_and_blocks_may_appear_on_pipe_and_vine_ends(self):
        ends = {3, 14, 23, 25, 13, 32}
        seen_h, seen_i = set(), set()
        for seed in range(400):
            g = new_game(2, seed=seed)
            seen_h |= set(g.hidden) & ends
            seen_i |= g.item_cells & ends
        self.assertEqual(seen_h, ends)                         # 六個終點都曾經長出觸發點
        self.assertEqual(seen_i, ends)                         # 也都曾經出現？方塊

    def test_stepping_on_one_trigger_grows_grass_and_cancels_the_other(self):
        g = ready(dice=[2], pos={0: 10})
        hid(g, u12="radish", u20="pow")
        g.roll(); g.skip_item()
        self.assertEqual(set(g.hidden), {12})                  # 另一個觸發點立刻失效
        self.assertTrue(g.hidden[12]["revealed"])
        self.assertEqual(g.to_dict()["hidden_revealed"], [12])
        # 之後有人踩到「已失效」的 20 不會有任何事
        g.end_turn(); g.players[1]["position"] = 19; g.rng.dice = [1]
        g.roll(); res = g.skip_item()
        self.assertEqual(g.players[1]["position"], 20)
        self.assertFalse(any(e["type"] == "hidden_reveal" for e in res["events"]))
        self.assertEqual(set(g.hidden), {12})

    def test_grass_persists_across_rounds_until_pulled(self):
        g = new_game(2, dice=[1] * 200)
        clear_items(g)
        g.hidden = {30: {"type": "pow", "revealed": True}}
        for _ in range(4 * 4):                                 # 跑 4 個以上回合（含？方塊刷新）
            g.roll(); g.skip_item(); g.end_turn()
        self.assertGreaterEqual(g.round, 5)
        self.assertEqual(set(g.hidden), {30})                  # 草沒有因刷新而消失
        self.assertTrue(g.hidden[30]["revealed"])

    def test_triggers_regenerate_after_pull_and_not_before(self):
        g = ready(pos={0: 12}, energy=1)
        hid(g, r12="pow")
        g.pull()
        self.assertEqual(len(g.hidden), 2)
        self.assertTrue(all(not h["revealed"] for h in g.hidden.values()))
        self.assertNotIn(12, g.hidden)                         # 拔起的地方站著玩家，不會重新生成在那
        for c in g.hidden:
            self.assertNotIn(c, ENTRANCE_CELLS)
        self.assertEqual(g.to_dict()["hidden_revealed"], [])

    def test_trigger_state_is_either_two_triggers_or_one_grass(self):
        g = new_game(3, dice=[1] * 100, seed=5)
        for _ in range(30):
            revealed = [c for c, h in g.hidden.items() if h["revealed"]]
            self.assertTrue((len(g.hidden) == 2 and not revealed) or (len(g.hidden) == 1 and len(revealed) == 1) or len(g.hidden) == 0)
            g.roll(); g.skip_item()
            if g.phase == "game_over":
                break
            g.end_turn()

    def test_auto_pickup_and_trigger_after_falling_or_climbing(self):
        # 管道終點 3 有？方塊：從 18 掉下去後自動拾取
        g = ready(dice=[5], pos={0: 13})
        g.item_cells = {3}
        g.rng.choices = ["swap"]
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 3)
        self.assertEqual(g.players[0]["items"]["swap"], 1)
        self.assertEqual(g.item_cells, set())
        # 藤蔓終點 25 有？方塊：爬上去後自動拾取
        g = ready(dice=[4], pos={0: 1})
        g.item_cells = {25}
        g.rng.choices = ["regret"]
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 25)
        self.assertEqual(g.players[0]["items"]["regret"], 2)
        # 管道終點 14 有觸發點：墜落後立刻長草
        g = ready(dice=[4], pos={0: 30})
        hid(g, u14="pow", u20="radish")
        g.roll(); res = g.skip_item()
        self.assertEqual(g.players[0]["position"], 14)
        self.assertEqual(set(g.hidden), {14})
        self.assertTrue(any(e["type"] == "hidden_reveal" for e in res["events"]))
        # 藤蔓終點 13 有觸發點
        g = ready(dice=[6], pos={0: 2})
        hid(g, u13="radish", u20="pow")
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 13)
        self.assertEqual(set(g.hidden), {13})


class PullHoldTests(unittest.TestCase):
    def test_pull_costs_one_energy_and_the_turn(self):
        g = ready(pos={0: 12}, energy=1)
        hid(g, r12="portal")
        res = g.pull()
        p = g.players[0]
        self.assertEqual((p["held"], p["energy"]), ("portal", 0))
        self.assertEqual(len(g.hidden), 2)                    # 觸發點重新生成
        self.assertEqual(g.phase, "turn_end")                 # 一回合用掉，不能再擲骰
        with self.assertRaises(GameError):
            g.roll()
        self.assertTrue(any(a["type"] == "pull" and a["item"] == "portal" for a in res["animation"]))

    def test_pull_errors_change_nothing(self):
        cases = {}
        g = ready(pos={0: 12}, energy=0); hid(g, r12="pow"); cases["no_energy"] = g
        g = ready(pos={0: 12}, energy=1); hid(g, u12="pow"); cases["buried"] = g
        g = ready(pos={0: 12}, energy=1); hid(g, r15="pow"); cases["elsewhere"] = g
        g = ready(pos={0: 12}, energy=1, held="pow"); hid(g, r12="radish"); cases["already_holding"] = g
        for name, g in cases.items():
            before = snap(g)
            with self.assertRaises(GameError, msg=name):
                g.pull()
            self.assertEqual(snap(g), before, name)
        g = ready(dice=[1], pos={0: 12}, energy=1); hid(g, r12="pow")
        g.roll()
        with self.assertRaises(GameError):
            g.pull()                                          # 已擲骰就不能拔

    def test_pull_info_in_state(self):
        g = ready(pos={0: 12}, energy=1); hid(g, r12="pow")
        self.assertEqual(g.to_dict()["pull_info"], {"can": True, "reason": ""})
        g.players[0]["energy"] = 0
        self.assertFalse(g.to_dict()["pull_info"]["can"])
        g = ready(pos={0: 12}, energy=1)
        self.assertIsNone(g.to_dict()["pull_info"])

    def test_holding_blocks_all_regular_items(self):
        g = ready(dice=[2], pos={0: 20}, held="pow", energy=9)
        for k in ITEMS:
            g.players[0]["items"][k] = 3
        g.roll()
        st = g.item_status()
        for k in ITEMS:
            self.assertFalse(st[k]["usable"], k)
            self.assertIn("舉著", st[k]["reason"])
        for k, kw in [("slow_walk", {"direction": "forward"}), ("regret", {}), ("knockback", {"target_id": 1}),
                      ("rich_risk", {}), ("sigh_wall", {}), ("swap", {"target_id": 1})]:
            with self.assertRaises(GameError, msg=k) as cm:
                g.use_item(k, **kw)
            self.assertEqual(cm.exception.code, "holding")
        self.assertEqual(g.players[0]["energy"], 9)
        g.skip_item()                                         # 仍可直接移動
        self.assertEqual(g.players[0]["position"], 22)

    def test_holding_cannot_climb_vines_but_can_use_pipes(self):
        g = ready(dice=[4], pos={0: 1}, held="radish")
        g.roll(); res = g.skip_item()                         # 落在藤蔓入口 5
        self.assertEqual(g.players[0]["position"], 5)
        self.assertTrue(any(e["type"] == "vine_blocked" for e in res["events"]))
        g = ready(dice=[5], pos={0: 13}, held="radish")
        g.roll(); g.skip_item()                               # 管道 18 → 3 仍會掉下去
        self.assertEqual(g.players[0]["position"], 3)
        g = ready(dice=[4], pos={0: 1}, held=None)
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 25)

    def test_discard_is_free_and_restores_vine(self):
        g = ready(dice=[4], pos={0: 1}, held="pow")
        res = g.discard_held()
        self.assertIsNone(g.players[0]["held"])
        self.assertEqual(g.phase, "await_roll")               # 丟棄不消耗回合
        self.assertEqual(res["animation"], [{"type": "discard", "player": 0, "item": "pow"}])
        g.roll(); g.skip_item()
        self.assertEqual(g.players[0]["position"], 25)        # 丟掉後又能爬藤蔓
        with self.assertRaises(GameError):
            ready().discard_held()                            # 沒東西可丟

    def test_held_actions_only_before_rolling(self):
        g = ready(dice=[2], pos={0: 20}, held="pow")
        g.roll()
        for fn in (g.discard_held, lambda: g.use_held()):
            with self.assertRaises(GameError):
                fn()

    def test_held_info(self):
        g = ready(pos={0: 20}, held="radish")
        info = g.to_dict()["players"][0]["held_info"]
        self.assertTrue(info["is_turn"] and info["can_discard"])
        self.assertFalse(info["can_use"])                    # 同層沒有別人
        g.players[1]["position"] = 15
        self.assertTrue(g.to_dict()["players"][0]["held_info"]["can_use"])
        self.assertEqual(g.to_dict()["players"][0]["held_info"]["targets"], [1])
        g.players[1]["held"] = "pow"
        self.assertFalse(g.to_dict()["players"][1]["held_info"]["can_use"])   # 非自己的回合


class PowTests(unittest.TestCase):
    def test_drop_one_layer_and_stun_others(self):
        g = ready(3, pos={0: 27, 1: 4, 2: 37}, held="pow")
        res = g.use_held()
        self.assertEqual([p["position"] for p in g.players], [14, 4, 24])   # 同欄正下方；最下層不變
        self.assertEqual([p["stun"] for p in g.players], [0, 1, 1])        # 只有別人倒地
        self.assertIsNone(g.players[0]["held"])
        self.assertEqual(g.phase, "await_roll")                # V1.4：使用後仍可擲骰
        pow_a = [a for a in res["animation"] if a["type"] == "pow"][0]
        self.assertEqual({d["player"] for d in pow_a["drops"]}, {0, 2})
        g.rng.dice = [2]
        g.roll(); g.skip_item()                                # 可以繼續擲骰移動
        self.assertEqual(g.players[0]["position"], 16)

    def test_stunned_players_skip_exactly_one_turn(self):
        g = ready(3, pos={0: 27, 1: 4, 2: 37}, held="pow")
        g.use_held()
        g.rng.dice = [1, 1, 1, 1]
        g.roll(); g.skip_item()
        res = g.end_turn()
        self.assertEqual(g.current, 0)                        # 玩家2、3 被跳過，回到玩家1
        self.assertEqual(g.round, 2)
        self.assertEqual(len([e for e in res["events"] if e["type"] == "stun_skip"]), 2)
        self.assertEqual([p["stun"] for p in g.players], [0, 0, 0])
        g.roll(); g.skip_item(); g.end_turn()
        self.assertEqual(g.current, 1)                        # 之後恢復正常輪替
        self.assertEqual([e["type"] for e in g.log].count("stun_skip"), 2)

    def test_pow_landing_on_pipe_transports_and_hidden_reveals(self):
        g = ready(2, pos={0: 40 - 17, 1: 4}, held="pow")      # 23 → 正下方 18（管道入口）→ 3
        hid(g, u15="radish")
        g.use_held()
        self.assertEqual(g.players[0]["position"], 3)
        g = ready(2, pos={0: 27, 1: 4}, held="pow")           # 27 → 14
        hid(g, u14="radish")
        g.use_held()
        self.assertEqual(g.to_dict()["hidden_revealed"], [14])

    def test_pow_bottom_layer_only_stuns(self):
        g = ready(2, pos={0: 6, 1: 7}, held="pow")
        g.use_held()
        self.assertEqual([p["position"] for p in g.players], [6, 7])
        self.assertEqual(g.players[1]["stun"], 1)


class PowBarrierTests(unittest.TestCase):
    def test_pow_cannot_drop_onto_a_barrier(self):
        g = ready(3, pos={0: 27, 1: 4, 2: 37}, held="pow")
        g.barriers = {14: 1}                                  # 27 正下方 14 有咚咚
        g.use_held()
        self.assertEqual([p["position"] for p in g.players], [27, 4, 24])
        for p in g.players:
            self.assertNotIn(p["position"], g.barriers)


class PortalTests(unittest.TestCase):
    """V1.4：傳送門依玩家顏色、每人一扇、閒置到本人使用；可選別人的門當出口；可被咚咚砸爛。"""

    def test_place_door_validation(self):
        base = lambda: ready(3, pos={0: 10, 1: 7, 2: 30}, held="portal")
        bad = {"其他層": 15, "傳送點入口": 8, "藤蔓入口": 5, "起點": 1, "玩家": 7, "？方塊": 9, "自己": 10}
        for name, c in bad.items():
            g = base(); g.item_cells = {9}
            before = snap(g)
            with self.assertRaises(GameError, msg=name) as cm:
                g.use_held(cell=c)
            self.assertIn(cm.exception.code, ("bad_cell",), name)
            self.assertEqual(snap(g), before, name)
        g = base()
        for c in (None, "7", True, 2.5):
            with self.assertRaises(GameError):
                g.use_held(cell=c)
        g = base(); g.item_cells = {9}
        res = g.use_held(cell=6)
        self.assertEqual(g.portals, {6: 0})
        self.assertEqual(g.phase, "await_roll")                # 使用後仍可擲骰
        self.assertEqual(res["animation"][0], {"type": "potion", "player": 0, "cell": 6})
        self.assertIsNone(g.players[0]["held"])
        self.assertIn("紅色的門", " ".join(e["text"] for e in res["events"]))      # 玩家1＝赤帽（紅）

    def test_door_color_follows_owner_character(self):
        for pid, color in enumerate(["紅", "綠", "粉紅", "黃"]):
            g = ready(4, pos={0: 40, 1: 30, 2: 30, 3: 30})
            g.players[pid]["position"] = 10
            g.players[pid]["held"] = "portal"
            g.current = pid
            g.phase = "await_roll"
            res = g.use_held(cell=6)
            self.assertEqual(g.portals, {6: pid})
            self.assertTrue(any(f"{color}色的門" in e["text"] for e in res["events"]), color)

    def test_one_cell_one_door_and_one_door_per_player(self):
        g = ready(3, pos={0: 10, 1: 7, 2: 30}, held="portal")
        g.portals = {6: 1}                                      # 第 6 格已有玩家2 的門
        self.assertNotIn(6, g.to_dict()["players"][0]["held_info"]["cells"])
        with self.assertRaises(GameError):
            g.use_held(cell=6)
        g = ready(3, pos={0: 10, 1: 7, 2: 30}, held="portal")
        g.portals = {2: 0, 4: 1}                                # 玩家1 在第 2 格已有一扇門
        res = g.use_held(cell=6)
        self.assertEqual(g.portals, {6: 0, 4: 1})               # 舊門消失、新門出現；別人的門不受影響
        self.assertTrue(any(a["type"] == "door_remove" and a["cell"] == 2 for a in res["animation"]))

    def test_door_candidates_and_hidden_independence(self):
        g = ready(2, pos={0: 10, 1: 30}, held="portal")
        hid(g, u6="pow", r7="radish")
        cells = g.to_dict()["players"][0]["held_info"]["cells"]
        self.assertIn(6, cells)                                 # 觸發點上可以放門
        self.assertIn(7, cells)                                 # 草上也可以放門
        for c in (1, 5, 8, 10, 11):
            self.assertNotIn(c, cells)
        self.assertIn(3, cells)
        g4 = ready(2, pos={0: 37, 1: 1}, held="portal")
        self.assertNotIn(32, g4.to_dict()["players"][0]["held_info"]["cells"])
        g.use_held(cell=7)
        self.assertEqual(set(g.hidden), {6, 7})                 # 放門完全不影響觸發點與草
        self.assertTrue(g.hidden[7]["revealed"])

    def test_door_idles_across_rounds_and_does_not_disturb_hidden(self):
        g = new_game(3, dice=[1] * 300)
        clear_items(g)
        g.hidden = {30: {"type": "pow", "revealed": True}}
        g.portals = {6: 0}
        for _ in range(4 * 3 + 3):
            if g.phase == "game_over":
                break
            g.roll()
            if g.phase == "await_portal":
                g.portal_exit(g.to_dict()["portal_options"][0])
            else:
                g.skip_item()
            if g.phase == "game_over":
                break
            g.end_turn()
        # 玩家1 在 1→… 的路上可能踩到自己的門而用掉；重點：別人的門與草不受影響，且重生觸發點機制沒被打亂
        self.assertEqual(set(g.hidden), {30})
        self.assertTrue(g.hidden[30]["revealed"])

    def test_only_the_owner_triggers_the_door(self):
        g = ready(3, pos={0: 10, 1: 4, 2: 1})
        g.portals = {6: 0}                                      # 玩家1 的門
        g.current = 1; g.rng.dice = [2]
        g.roll(); g.skip_item()                                 # 玩家2 走到第 6 格：什麼都不會發生
        self.assertEqual(g.players[1]["position"], 6)
        self.assertEqual(g.phase, "turn_end")
        self.assertEqual(g.portals, {6: 0})                     # 門還在
        g.end_turn()                                            # 玩家3
        g.rng.dice = [1]; g.roll(); g.skip_item(); g.end_turn()
        self.assertEqual(g.current, 0)
        g.players[0]["position"] = 4; g.rng.dice = [2]          # 本人抵達自己的門
        g.roll(); g.skip_item()
        self.assertEqual(g.phase, "await_portal")

    def test_exit_rules_and_energy_deferred(self):
        g = ready(2, pos={0: 4, 1: 20})
        g.item_cells = {9, 15, 22}
        g.portals = {6: 0}
        g.rng.dice = [2]
        g.roll(); g.skip_item()
        self.assertEqual(g.phase, "await_portal")
        self.assertEqual((g.players[0]["energy"], g.players[0]["energy_progress"]), (0, 0))   # 能量尚未入帳
        opts = g.to_dict()["portal_options"]
        self.assertTrue(all(2 <= c <= 30 for c in opts))
        for c in list(ENTRANCE_CELLS) + [9, 15, 22, 1, 6] + list(range(31, 41)):
            self.assertNotIn(c, opts)                           # 含自己的門（6）
        for c in (3, 13, 14, 23, 25):
            self.assertIn(c, opts)
        self.assertNotIn(32, opts)
        for bad in (None, 31, 32, 40, 1, 18, 5, 6, 9, 99, "7", True):
            with self.assertRaises(GameError):
                g.portal_exit(bad)
        with self.assertRaises(GameError):
            g.skip_item()
        res = g.portal_exit(26)
        self.assertEqual(g.players[0]["position"], 26)
        self.assertEqual(g.portals, {})                         # 自己的門消失
        self.assertEqual(g.phase, "turn_end")
        self.assertEqual(g.players[0]["energy_progress"], 2)
        self.assertTrue(any(a["type"] == "portal" and a["to"] == 26 and a["exit_owner"] is None for a in res["animation"]))

    def test_exit_through_another_players_door(self):
        g = ready(3, pos={0: 4, 1: 20, 2: 30})
        g.portals = {6: 0, 22: 1, 12: 2}                        # 三扇門
        g.rng.dice = [2]
        g.roll(); g.skip_item()
        self.assertIn(22, g.to_dict()["portal_options"])         # 可以選別人的門
        self.assertIn(12, g.to_dict()["portal_options"])
        res = g.portal_exit(22)
        self.assertEqual(g.players[0]["position"], 22)
        self.assertEqual(g.portals, {12: 2})                    # 自己的門與被使用的那扇消失，其餘不受影響
        ev = [e for e in res["events"] if e["type"] == "portal_use"][0]
        self.assertEqual(ev["exit_owner"], 1)
        self.assertIn("玩家2", ev["text"])
        self.assertTrue(any(a["type"] == "portal" and a["exit_owner"] == 1 for a in res["animation"]))

    def test_exit_on_hidden_cell_reveals(self):
        g = ready(2, pos={0: 4, 1: 20})
        g.portals = {6: 0}
        hid(g, u22="radish", u25="pow")
        g.rng.dice = [2]
        g.roll(); g.skip_item()
        g.portal_exit(22)
        self.assertEqual(g.to_dict()["hidden_revealed"], [22])

    def test_exit_may_share_cell_with_player_but_not_barrier(self):
        g = ready(2, pos={0: 4, 1: 10})
        g.portals = {6: 0}
        g.barriers = {20: 1}
        g.rng.dice = [2]
        g.roll(); g.skip_item()
        self.assertNotIn(20, g.to_dict()["portal_options"])
        self.assertIn(10, g.to_dict()["portal_options"])
        g.portal_exit(10)
        self.assertEqual(g.players[0]["position"], g.players[1]["position"])

    def test_door_does_not_trigger_when_pushed_onto(self):
        g = ready(3, pos={0: 20, 1: 8, 2: 30}, energy=2)
        g.portals = {6: 1}
        g.players[0]["items"]["knockback"] = 1
        g.rng.dice = [1]
        g.roll()
        g.use_item("knockback", target_id=1)                   # 玩家2 8→6（被擊退到自己門上：不觸發）
        self.assertEqual(g.players[1]["position"], 6)
        self.assertEqual(g.portals, {6: 1})
        self.assertNotEqual(g.phase, "await_portal")

    def test_exit_flow_continues_to_next_player(self):
        g = ready(2, pos={0: 1, 1: 20})
        g.portals = {3: 0}
        g.rng.dice = [2]
        g.roll(); g.skip_item()
        self.assertEqual(g.phase, "await_portal")
        g.portal_exit(30)
        g.end_turn()
        self.assertEqual(g.current, 1)


class RadishTests(unittest.TestCase):
    def test_hits_same_layer_player(self):
        g = ready(3, pos={0: 20, 1: 15, 2: 4}, held="radish")
        res = g.use_held(target_id=1)
        self.assertEqual(g.players[1]["position"], 13)       # 後退 2 格（13 非入口）
        self.assertEqual([p["stun"] for p in g.players], [0, 2, 0])      # 大蘿蔔：暈厥兩回合
        self.assertEqual(g.phase, "await_roll")                # V1.4：使用後仍可擲骰
        self.assertTrue(any(a["type"] == "radish" and a["target"] == 1 for a in res["animation"]))

    def test_only_same_layer_and_not_self(self):
        g = ready(3, pos={0: 20, 1: 25, 2: 4}, held="radish")
        before = snap(g)
        for t in (2, 0, None, 7, "x"):
            with self.assertRaises(GameError):
                g.use_held(target_id=t)
        self.assertEqual(snap(g), before)
        g.players[1]["position"] = 21                         # 第 3 層
        with self.assertRaises(GameError):
            g.use_held(target_id=1)

    def test_no_target_cannot_use(self):
        g = ready(2, pos={0: 20, 1: 4}, held="radish")
        with self.assertRaises(GameError) as cm:
            g.use_held(target_id=1)
        self.assertEqual(cm.exception.code, "no_target")
        self.assertEqual(g.players[0]["held"], "radish")

    def test_knockback_rules_apply(self):
        g = ready(2, pos={0: 20, 1: 20}, held="radish")
        g.players[1]["position"] = 20
        g.use_held(target_id=1)                               # 20 → 18（管道入口）→ 3
        self.assertEqual(g.players[1]["position"], 3)
        g = ready(2, pos={0: 20, 1: 15}, held="radish")
        g.barriers = {14: 0}
        g.use_held(target_id=1)                               # 後退被咚咚擋住
        self.assertEqual(g.players[1]["position"], 15)

    def test_stunned_victim_skips_two_turns(self):
        g = ready(3, pos={0: 20, 1: 15, 2: 4}, held="radish")
        g.use_held(target_id=1)
        g.rng.dice = [1, 1, 1, 1, 1, 1]
        g.roll(); g.skip_item()
        res = g.end_turn()
        self.assertEqual(g.current, 2)                        # 第一次：玩家2 被跳過，還要再休息
        self.assertEqual(g.players[1]["stun"], 1)
        self.assertTrue(any(a["type"] == "stay_down" for a in res["animation"]))
        g.rng.dice = [1, 1, 1, 1]
        g.roll(); g.skip_item(); g.end_turn()                 # 玩家3 行動 → 回到玩家1
        self.assertEqual(g.current, 0)
        g.roll(); g.skip_item()
        res = g.end_turn()                                    # 第二次：玩家2 再被跳過並站起來
        self.assertEqual(g.current, 2)
        self.assertEqual(g.players[1]["stun"], 0)
        self.assertTrue(any(a["type"] == "wake" for a in res["animation"]))
        self.assertEqual(len([e for e in g.log if e["type"] == "stun_skip" and e["player"] == 1]), 2)

    def test_pow_still_stuns_one_turn(self):
        g = ready(3, pos={0: 27, 1: 4, 2: 37}, held="pow")
        g.use_held()
        self.assertEqual([p["stun"] for p in g.players], [0, 1, 1])


if __name__ == "__main__":
    unittest.main()
