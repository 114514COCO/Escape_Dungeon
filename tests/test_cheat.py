"""作弊選單（V1.6）：a 全套道具＋能量、b 自選隱藏道具舉頭上、c 指定格數傳送（球蓋姆吊起）。"""
import unittest

from tests.helpers import new_game, clear_items
from game.engine import GameError


class CheatMenuTests(unittest.TestCase):
    def test_default_mode_is_all(self):
        g = new_game(2, dice=[3]); clear_items(g)
        g.cheat()
        self.assertEqual(g.players[0]["energy"], 20)

    def test_all_explicit_and_bad_mode(self):
        g = new_game(2); clear_items(g)
        g.cheat("all")
        self.assertEqual(g.players[0]["items"]["swap"], 5)
        with self.assertRaises(GameError) as cm:
            g.cheat("nope")
        self.assertEqual(cm.exception.code, "bad_cheat")

    def test_hidden_item_each_type(self):
        for hid in ("pow", "portal", "radish"):
            g = new_game(3); clear_items(g)
            res = g.cheat("hidden", item=hid)
            self.assertEqual(g.players[0]["held"], hid)
            self.assertEqual(g.players[1]["held"], None)
            self.assertEqual(g.phase, "await_roll")
            self.assertTrue(any(e["type"] == "cheat" for e in res["events"]))

    def test_hidden_item_replaces_existing_and_validates(self):
        g = new_game(2); clear_items(g)
        g.cheat("hidden", item="pow"); g.cheat("hidden", item="radish")
        self.assertEqual(g.players[0]["held"], "radish")
        for bad in (None, "xx", 3):
            with self.assertRaises(GameError) as cm:
                g.cheat("hidden", item=bad)
            self.assertEqual(cm.exception.code, "bad_item")
        self.assertEqual(g.players[0]["held"], "radish")

    def test_held_item_is_usable_afterwards(self):
        g = new_game(2); clear_items(g)
        g.cheat("hidden", item="pow")
        self.assertEqual(g.players[0]["held"], "pow")
        g.discard_held()
        self.assertIsNone(g.players[0]["held"])

    def test_teleport_moves_player_and_ends_turn(self):
        """V1.10：被球蓋姆吊過去就算這回合的行動，不能再擲骰。"""
        g = new_game(3, dice=[2]); clear_items(g); g.hidden = {}
        res = g.cheat("teleport", cell=27)
        self.assertEqual(g.players[0]["position"], 27)
        self.assertEqual(g.phase, "turn_end")
        anim = [a for a in res["animation"] if a["type"] == "lakitu_carry"]
        self.assertEqual(anim, [{"type": "lakitu_carry", "player": 0, "from": 1, "to": 27}])
        with self.assertRaises(GameError) as cm:
            g.roll()
        self.assertEqual(cm.exception.status, 409)
        g.end_turn()
        self.assertEqual(g.current, 1)

    def test_teleport_bounds(self):
        for bad in (0, 40, 41, -3, "5", None, 2.5, True):
            g = new_game(2); clear_items(g)
            with self.assertRaises(GameError) as cm:
                g.cheat("teleport", cell=bad)
            self.assertEqual(cm.exception.code, "bad_cell", bad)
            self.assertEqual(g.players[0]["position"], 1)
        g = new_game(2); clear_items(g)
        g.cheat("teleport", cell=1)                 # 原地：不產生動畫，但同樣算一回合
        self.assertEqual(g.phase, "turn_end")
        g = new_game(2); clear_items(g)
        g.cheat("teleport", cell=39)
        self.assertEqual(g.players[0]["position"], 39)

    def test_teleport_blocked_by_barrier(self):
        g = new_game(2); clear_items(g)
        g.barriers[15] = 1
        with self.assertRaises(GameError):
            g.cheat("teleport", cell=15)
        self.assertEqual(g.players[0]["position"], 1)

    def test_teleport_triggers_pickup_and_grass_reveal(self):
        g = new_game(2); clear_items(g)
        g.item_cells = {12}
        g.hidden = {}
        g.cheat("teleport", cell=12)
        self.assertEqual(sum(g.players[0]["items"].values()) , sum(new_game(2).players[0]["items"].values()) + 1)
        g2 = new_game(2); clear_items(g2)
        g2.hidden = {13: {"type": "pow", "revealed": False}}
        res = g2.cheat("teleport", cell=13)
        self.assertTrue(g2.hidden[13]["revealed"])
        self.assertTrue(any(a["type"] == "reveal" for a in res["animation"]))

    def test_teleport_and_hidden_only_before_rolling(self):
        g = new_game(2, dice=[3]); clear_items(g)
        g.roll()                                    # await_item
        for kw in ({"mode": "teleport", "cell": 9}, {"mode": "hidden", "item": "pow"}):
            with self.assertRaises(GameError) as cm:
                g.cheat(**kw)
            self.assertEqual(cm.exception.status, 409)
        g.cheat("all")                              # 但全套道具在行動階段也可用
        self.assertEqual(g.players[0]["energy"], 20)


class CheatMenuApi(unittest.TestCase):
    def setUp(self):
        import app as app_module
        from tests.helpers import FakeRng
        self.m = app_module
        self.c = app_module.app.test_client()
        r = self.c.post("/api/new", json={"characters": ["red", "green"]}).get_json()["state"]
        self.g = app_module.store.get(r["game_id"])
        self.g.rng = FakeRng([2]); self.g.item_cells = set(); self.g.hidden = {}

    def post(self, **kw):
        body = {"game_id": self.g.game_id, "version": self.g.version}; body.update(kw)
        return self.c.post("/api/cheat", json=body)

    def test_hidden_via_api(self):
        j = self.post(mode="hidden", item="portal").get_json()
        self.assertEqual(j["state"]["players"][0]["held"], "portal")

    def test_teleport_via_api_returns_animation(self):
        j = self.post(mode="teleport", cell=22).get_json()
        self.assertEqual(j["state"]["players"][0]["position"], 22)
        self.assertEqual([a["type"] for a in j["animation"]], ["lakitu_carry"])

    def test_bad_inputs_are_400(self):
        self.assertEqual(self.post(mode="teleport", cell=99).status_code, 400)
        self.assertEqual(self.post(mode="hidden", item="x").status_code, 400)
        self.assertEqual(self.post(mode="zzz").status_code, 400)
        self.assertEqual(self.g.players[0]["position"], 1)

    def test_disabled_blocks_all_modes(self):
        self.m.app.config["CHEAT_ENABLED"] = False
        try:
            self.assertEqual(self.post(mode="teleport", cell=9).status_code, 404)
        finally:
            self.m.app.config["CHEAT_ENABLED"] = True


if __name__ == "__main__":
    unittest.main()
