"""記憶體內的遊戲存放區（單機多人輪流操作；以 game_id 區分）。

注意：狀態存在行程記憶體，部署時請使用單一 worker（見 README / render.yaml）。
"""
import threading
from collections import OrderedDict

from .engine import Game, GameError


class GameStore:
    def __init__(self, max_games=200):
        self._games = OrderedDict()
        self._lock = threading.RLock()
        self.max_games = max_games

    def create(self, characters, rng=None):
        game = Game(characters, rng=rng)
        with self._lock:
            self._games[game.game_id] = game
            while len(self._games) > self.max_games:
                self._games.popitem(last=False)
        return game

    def get(self, game_id):
        with self._lock:
            game = self._games.get(game_id)
            if game is None:
                raise GameError("no_game", "找不到這場遊戲（伺服器可能已重新啟動），請重新開始。", 404)
            self._games.move_to_end(game_id)
            return game

    def run(self, game_id, fn, expected_version=None):
        """在鎖內對某場遊戲執行 fn(game)；可用 expected_version 擋掉過期／重複的請求。"""
        with self._lock:
            game = self.get(game_id)
            if expected_version is not None and expected_version != game.version:
                raise GameError("stale", "畫面資料已過期（可能重複點擊），已為你更新。", 409)
            return game, fn(game)

    def delete(self, game_id):
        with self._lock:
            self._games.pop(game_id, None)

    def clear(self):
        with self._lock:
            self._games.clear()
