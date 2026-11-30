import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from game import Game  # noqa: E402


class FakeRng:
    """可預設骰點的亂數：dice 依序給 randint；其餘（choice）交給真正的亂數。"""

    def __init__(self, dice=(), choices=(), seed=0):
        self.dice = list(dice)
        self.choices = list(choices)
        self._real = random.Random(seed)

    def randint(self, a, b):
        if self.dice:
            return self.dice.pop(0)
        return self._real.randint(a, b)

    def choice(self, seq):
        if self.choices and self.choices[0] in seq:
            return self.choices.pop(0)
        return self._real.choice(list(seq))


def new_game(n=2, dice=(), choices=(), seed=0, chars=("red", "green", "pink", "yellow")):
    rng = FakeRng(dice, choices, seed)
    g = Game(list(chars[:n]), rng=rng)
    return g


def clear_items(g):
    g.item_cells = set()


def play_turn(g, item=None, **kw):
    """擲骰 → （使用道具 | 跳過）→ 結束回合。回傳 use_item/skip 的結果。"""
    g.roll()
    res = g.use_item(item, **kw) if item else g.skip_item()
    if g.phase == "turn_end":
        g.end_turn()
    return res
