"""與原始 M.py 逐項對照：同樣輸入，新引擎必須得到與 M.py 相同的結果。"""
import contextlib
import io
import random
import unittest

import M  # 原始程式碼（未修改）
from game import board
from game.constants import ITEMS
from tests.helpers import new_game

# 原始 M.py 的中文名稱 -> 道具 id（V1.2 起三個道具改名：嘆息之壁→咚咚、富貴險中求→幸運骰子、奪捨→大風吹）
ID_BY_NAME = {"慢走": "slow_walk", "反悔": "regret", "擊退": "knockback",
              "富貴險中求": "rich_risk", "嘆息之壁": "sigh_wall", "奪捨": "swap"}


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **k)


class ParityTests(unittest.TestCase):
    def test_board_coordinates(self):
        for n in range(0, 43):
            self.assertEqual(board.get_position(n), M.get_position(n))
        for r in range(-1, 8):
            for c in range(-1, 11):
                self.assertEqual(board.get_cell_number(r, c), M.get_cell_number(r, c))
        for n in range(1, 41):
            self.assertEqual(board.get_layer(n), M.get_layer(n))

    def test_transport_tables_and_map_markers(self):
        snakes, ladders = M.create_transports()
        from game.constants import PIPES, VINES
        self.assertEqual(PIPES, snakes)
        self.assertEqual(VINES, ladders)
        # M.create_map 中的數字標記（1~6）應恰好落在所有傳送點上
        digits = {"1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣"}
        marked = set()
        for r, row in enumerate(M.create_map()):
            for c, sym in enumerate(row):
                if sym in digits:
                    marked.add(M.get_cell_number(r, c))
        self.assertEqual(marked, board.transport_cells())

    def test_item_tables(self):
        for name, cost in M.ITEM_COSTS.items():
            self.assertEqual(ITEMS[ID_BY_NAME[name]]["cost"], cost)
        self.assertEqual(set(ID_BY_NAME), set(M.ITEM_NAMES))
        self.assertEqual({k for k, v in ITEMS.items() if v["initial"]}, {ID_BY_NAME[n] for n in ("慢走", "反悔", "擊退")})
        self.assertEqual({ITEMS[ID_BY_NAME[n]]["name"] for n in M.SPECIAL_ITEMS}, {"幸運骰子", "咚咚", "大風吹"})

    def test_move_player_with_barriers(self):
        rnd = random.Random(1)
        g = new_game(2)
        for _ in range(4000):
            old = rnd.randint(1, 40)
            steps = rnd.randint(-12, 12)
            barriers = {rnd.randint(1, 40) for _ in range(rnd.randint(0, 3))}
            barriers.discard(old)
            if old + steps > 40:                 # 超過終點：新規則（必須剛好抵達）與原始 M.py（直接停在 40）刻意不同，另有專屬測試
                continue
            mp = {"name": "x", "position": old}
            quiet(M.move_player, mp, steps, set(barriers))
            g.players[0]["position"] = old
            g.barriers = {b: 1 for b in barriers}
            g._begin()
            g._move_player(g.players[0], steps)
            self.assertEqual(g.players[0]["position"], mp["position"], (old, steps, barriers))

    def test_gain_energy(self):
        rnd = random.Random(2)
        g = new_game(2)
        for _ in range(500):
            mp = {"name": "x", "energy": rnd.randint(0, 5), "energy_progress": rnd.randint(0, 8)}
            p = g.players[0]
            p["energy"], p["energy_progress"] = mp["energy"], mp["energy_progress"]
            v = rnd.randint(1, 6)
            quiet(M.gain_energy, mp, v)
            g._begin()
            g._gain_energy(p, v)
            self.assertEqual((p["energy"], p["energy_progress"]), (mp["energy"], mp["energy_progress"]))

    def test_check_transport_all_cells(self):
        snakes, ladders = M.create_transports()
        g = new_game(2)
        for n in range(1, 41):
            mp = {"name": "x", "position": n}
            quiet(M.check_transport, mp, snakes, ladders)
            g.players[0]["position"] = n
            g._begin()
            g._check_transport(g.players[0])
            self.assertEqual(g.players[0]["position"], mp["position"], n)

    def test_sigh_wall_conditions(self):
        """咚咚的放置條件刻意比原始 M.py 寬鬆（V1.4：可放在藤蔓起點與終點、？方塊、草、閒置的門）；
        其餘情況（一般格、管道入口與終點、起終點、玩家、既有咚咚）仍須與原始行為完全一致。"""
        from game.constants import VINE_ENTRANCES, VINE_EXITS
        snakes, ladders = M.create_transports()
        rnd = random.Random(3)
        g = new_game(3)
        compared = relaxed = 0
        for _ in range(4000):
            pos = rnd.randint(1, 40)
            others = [rnd.randint(1, 40), rnd.randint(1, 40)]
            items = {rnd.randint(1, 40) for _ in range(rnd.randint(0, 5))}
            barriers = {rnd.randint(1, 40) for _ in range(rnd.randint(0, 2))}
            players = [{"name": "a", "position": pos, "placed_barriers": set()},
                       {"name": "b", "position": others[0], "placed_barriers": set()},
                       {"name": "c", "position": others[1], "placed_barriers": set()}]
            ok = quiet(M.use_sigh_wall, players[0], players, snakes, ladders, set(items), set(barriers))
            g.players[0]["position"], g.players[1]["position"], g.players[2]["position"] = pos, others[0], others[1]
            g.item_cells = set(items)
            g.hidden = {}
            g.barriers = {b: 1 for b in barriers}
            mine = g._sigh_wall_problem(g.players[0]) is None
            target = pos - 1
            if target in VINE_ENTRANCES or target in VINE_EXITS or target in items:       # 刻意放寬的情況（藤蔓起點／終點、？方塊）
                relaxed += 1
                if ok:
                    self.assertTrue(mine, (pos, others, items, barriers))     # 原始允許的，新版一定也允許
                continue
            compared += 1
            self.assertEqual(mine, bool(ok), (pos, others, items, barriers))
        self.assertGreater(compared, 1500)
        self.assertGreater(relaxed, 50)

    def test_spawn_items_follow_eligibility(self):
        """V1.3：？方塊增為 6 個（每層至少 1 個），且可生成在管道／藤蔓「終點」；入口、起終點、玩家仍不行。
        原始 M.py 的結果（只在非傳送點格子）必然是新版可生成範圍的子集。"""
        from game.constants import ENTRANCE_CELLS, EXIT_CELLS
        snakes, ladders = M.create_transports()
        seen_exit = False
        for seed in range(300):
            rnd = random.Random(seed ^ 0xABC)
            positions = [rnd.randint(1, 40) for _ in range(rnd.randint(2, 4))]
            players = [{"position": p} for p in positions]
            random.seed(seed)
            original = quiet(M.spawn_items, players, snakes, ladders)
            g = new_game(len(positions), seed=seed)
            g.rng = random.Random(seed)
            for pl, pos in zip(g.players, positions):
                pl["position"] = pos
            g.hidden = {}
            g._begin()
            g._spawn_items()
            forbidden = set(ENTRANCE_CELLS) | set(positions) | {1, 40}
            self.assertFalse(g.item_cells & forbidden, seed)
            self.assertFalse(original & forbidden, seed)
            self.assertEqual(len(g.item_cells), 6)
            seen_exit |= bool(g.item_cells & EXIT_CELLS)
        self.assertTrue(seen_exit)

    def test_rich_risk_table(self):
        from game.constants import RICH_RISK_MOVEMENT
        for roll in range(1, 7):
            mp = {"next_roll_modifier": True}
            self.assertEqual(quiet(M.apply_rich_risk, mp, roll), RICH_RISK_MOVEMENT[roll])


if __name__ == "__main__":
    unittest.main()
