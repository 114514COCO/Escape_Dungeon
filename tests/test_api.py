import os
import unittest

os.environ.pop("ESCAPE_DEBUG", None)

import app as app_module  # noqa: E402
from tests.helpers import FakeRng  # noqa: E402


class ApiBase(unittest.TestCase):
    def setUp(self):
        app_module.app.config["DEBUG_TOOLS"] = False
        app_module.store.clear()
        self.c = app_module.app.test_client()

    def new(self, chars=("red", "green"), dice=()):
        r = self.c.post("/api/new", json={"characters": list(chars)})
        self.assertEqual(r.status_code, 200, r.get_json())
        st = r.get_json()["state"]
        game = app_module.store.get(st["game_id"])
        game.rng = FakeRng(dice)
        game.item_cells = set()
        return game, game.to_dict()

    def post(self, path, game, **kw):
        body = {"game_id": game.game_id, "version": game.version}
        body.update(kw)
        return self.c.post(path, json=body)


class ConfigAndPages(ApiBase):
    def test_index_and_static(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("逃離地宮", html)
        for path in ("/static/css/style.css", "/static/js/main.js", "/static/data/sprites.json"):
            self.assertEqual(self.c.get(path).status_code, 200, path)

    def test_config(self):
        cfg = self.c.get("/api/config").get_json()
        self.assertEqual(len(cfg["layout"]["cells"]), 40)
        by_num = {c["number"]: c for c in cfg["layout"]["cells"]}
        self.assertEqual((by_num[1]["row"], by_num[1]["col"]), (6, 0))
        self.assertEqual((by_num[40]["row"], by_num[40]["col"]), (0, 0))
        self.assertEqual({int(k): v for k, v in cfg["pipes"].items()}, {18: 3, 34: 14, 38: 23})
        self.assertEqual({int(k): v for k, v in cfg["vines"].items()}, {5: 25, 8: 13, 29: 32})
        self.assertEqual(len(cfg["items"]), 6)
        self.assertEqual(len(cfg["characters"]), 4)
        self.assertFalse(cfg["debug"])
        self.assertEqual({c["layer"] for c in cfg["layout"]["cells"]}, {1, 2, 3, 4})
        self.assertEqual(sum(1 for c in cfg["layout"]["cells"] if c["layer"] == 2), 10)

    def test_healthz(self):
        self.assertEqual(self.c.get("/healthz").get_json(), {"ok": True})


class NewGame(ApiBase):
    def test_player_counts(self):
        for n in (2, 3, 4):
            r = self.c.post("/api/new", json={"characters": ["red", "green", "pink", "yellow"][:n]})
            self.assertEqual(r.status_code, 200)
            st = r.get_json()["state"]
            self.assertEqual(len(st["players"]), n)
            self.assertEqual(st["phase"], "await_roll")
            self.assertEqual(st["round"], 1)
            self.assertEqual(len(st["item_cells"]), 6)
            self.assertEqual(st["hidden_revealed"], [])

    def test_rejects_bad(self):
        for body in ({"characters": ["red"]}, {"characters": ["red"] * 2},
                     {"characters": ["red", "green", "pink", "yellow", "red"]},
                     {"characters": ["red", "wario"]}, {"characters": "red"}, {}):
            r = self.c.post("/api/new", json=body)
            self.assertEqual(r.status_code, 400, body)
            self.assertFalse(r.get_json()["ok"])
        r = self.c.post("/api/new", data="not json", content_type="text/plain")
        self.assertEqual(r.status_code, 400)


class Flow(ApiBase):
    def test_full_turn_flow_and_events(self):
        g, _ = self.new(dice=[3, 2])
        r = self.post("/api/roll", g)
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(j["state"]["phase"], "await_item")
        self.assertEqual(j["state"]["pending"]["raw"], 3)
        self.assertEqual(j["state"]["players"][0]["position"], 1)
        self.assertIsNotNone(j["state"]["item_status"])
        r = self.post("/api/skip_item", g)
        j = r.get_json()
        self.assertEqual(j["state"]["players"][0]["position"], 4)
        self.assertEqual(j["animation"][0], {"type": "move", "kind": "walk", "player": 0, "from": 1, "to": 4})
        self.assertEqual(j["state"]["phase"], "turn_end")
        r = self.post("/api/end_turn", g)
        self.assertEqual(r.get_json()["state"]["current_player"], 1)

    def test_duplicate_click_is_rejected(self):
        g, _ = self.new(dice=[3, 3])
        v = g.version
        r1 = self.c.post("/api/roll", json={"game_id": g.game_id, "version": v})
        r2 = self.c.post("/api/roll", json={"game_id": g.game_id, "version": v})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.get_json()["code"], "stale")
        # 沒帶 version 也不能重複擲骰
        r3 = self.c.post("/api/roll", json={"game_id": g.game_id})
        self.assertEqual(r3.status_code, 409)
        self.assertEqual(r3.get_json()["code"], "bad_phase")

    def test_wrong_phase_errors(self):
        g, _ = self.new(dice=[3])
        for path in ("/api/skip_item", "/api/end_turn"):
            self.assertEqual(self.post(path, g).status_code, 409)
        self.assertEqual(self.post("/api/use_item", g, item="swap").status_code, 409)

    def test_use_item_via_api(self):
        g, _ = self.new(dice=[2])
        g.players[0]["energy"] = 2
        g.players[1]["position"] = 12
        self.post("/api/roll", g)
        # 缺目標 → 400，狀態不變
        v = g.version
        r = self.post("/api/use_item", g, item="knockback")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(g.version, v)
        r = self.post("/api/use_item", g, item="knockback", target=1)
        j = r.get_json()
        self.assertEqual(j["state"]["players"][1]["position"], 10)
        self.assertEqual(j["state"]["players"][0]["energy"], 0)
        self.assertEqual(j["state"]["players"][0]["items"]["knockback"], 0)

    def test_item_error_messages(self):
        g, _ = self.new(dice=[2])
        self.post("/api/roll", g)
        r = self.post("/api/use_item", g, item="swap")
        self.assertEqual(r.get_json()["code"], "no_stock")
        r = self.post("/api/use_item", g, item="knockback", target=1)
        self.assertEqual(r.get_json()["code"], "no_energy")
        self.assertIn("能量不足", r.get_json()["error"])
        r = self.post("/api/use_item", g, item="nope")
        self.assertEqual(r.status_code, 400)

    def test_unknown_game_and_missing_id(self):
        r = self.c.post("/api/roll", json={"game_id": "zzz"})
        self.assertEqual(r.status_code, 404)
        r = self.c.post("/api/roll", json={})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.c.get("/api/state?game_id=zzz").status_code, 404)

    def test_state_endpoint(self):
        g, _ = self.new()
        r = self.c.get(f"/api/state?game_id={g.game_id}")
        self.assertEqual(r.get_json()["state"]["game_id"], g.game_id)

    def test_win_and_restart(self):
        g, _ = self.new(dice=[6])
        g.players[0]["position"] = 34
        self.post("/api/roll", g)
        j = self.post("/api/skip_item", g).get_json()
        self.assertEqual(j["state"]["phase"], "game_over")
        self.assertEqual(j["state"]["winner"], 0)
        self.assertEqual(self.post("/api/roll", g).status_code, 409)
        self.assertEqual(self.post("/api/end_turn", g).status_code, 409)
        j = self.post("/api/restart", g).get_json()
        st = j["state"]
        self.assertEqual(st["phase"], "await_roll")
        self.assertIsNone(st["winner"])
        self.assertEqual(st["round"], 1)
        for p in st["players"]:
            self.assertEqual(p["position"], 1)
            self.assertEqual((p["energy"], p["energy_progress"]), (0, 0))
            self.assertEqual(p["items"], {"slow_walk": 1, "regret": 1, "knockback": 1,
                                          "rich_risk": 0, "sigh_wall": 0, "swap": 0})
        self.assertEqual(st["barriers"], [])
        self.assertGreater(st["version"], 0)


class CheatApi(ApiBase):
    def test_cheat_route(self):
        g, _ = self.new(dice=[2])
        j = self.post("/api/cheat", g).get_json()
        self.assertTrue(j["ok"])
        me = j["state"]["players"][0]
        self.assertEqual(me["energy"], 20)
        self.assertEqual(me["items"]["swap"], 5)
        self.assertEqual(j["state"]["players"][1]["energy"], 0)
        self.assertTrue(self.c.get("/api/config").get_json()["cheat_enabled"])
        self.post("/api/roll", g); self.post("/api/skip_item", g)
        self.assertEqual(self.post("/api/cheat", g).status_code, 409)       # turn_end：不是行動階段

    def test_cheat_can_be_disabled(self):
        app_module.app.config["CHEAT_ENABLED"] = False
        try:
            g, _ = self.new()
            self.assertEqual(self.post("/api/cheat", g).status_code, 404)
            self.assertFalse(self.c.get("/api/config").get_json()["cheat_enabled"])
        finally:
            app_module.app.config["CHEAT_ENABLED"] = True


class DebugGate(ApiBase):
    def test_disabled_by_default(self):
        g, _ = self.new()
        self.assertEqual(self.post("/api/debug/boost", g).status_code, 404)
        self.assertEqual(self.post("/api/debug/move", g, position=5).status_code, 404)

    def test_enabled(self):
        app_module.app.config["DEBUG_TOOLS"] = True
        try:
            g, _ = self.new()
            j = self.post("/api/debug/boost", g).get_json()
            self.assertEqual(j["state"]["players"][0]["energy"], 10)
            self.assertTrue(self.c.get("/api/config").get_json()["debug"])
            self.post("/api/end_turn", g)
            j = self.post("/api/debug/move", g, position=30).get_json()
            self.assertEqual(j["state"]["players"][1]["position"], 30)
            self.assertEqual(self.post("/api/debug/move", g, position=30).status_code, 409)
        finally:
            app_module.app.config["DEBUG_TOOLS"] = False


if __name__ == "__main__":
    unittest.main()
