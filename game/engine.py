"""逃離地宮 遊戲引擎。

規則忠實移植自原始 M.py（蛇梯棋終端機版），差異處皆以註解標示「規格」並記錄於 README。
引擎只處理狀態與規則，不處理任何畫面；所有狀態結算都在一次 API 呼叫內同步完成，
前端動畫只是播放結果，不會影響結算。
"""
import random
import uuid

from .board import get_layer, transport_cells
from .constants import (
    BOARD_SIZE, CHARACTERS, ENERGY_STEP, ITEM_IDS, ITEM_REFRESH_INTERVAL,
    ITEMS, MAX_PLAYERS, MIN_PLAYERS, PICKUP_ITEM_IDS, PIPES,
    RICH_RISK_MOVEMENT, VINES,
)

PHASE_ROLL = "await_roll"      # 等待目前玩家擲骰
PHASE_ITEM = "await_item"      # 已擲骰，詢問是否使用道具
PHASE_END = "turn_end"         # 玩家行動完畢，等待換下一位
PHASE_OVER = "game_over"       # 有人抵達終點


class GameError(Exception):
    """可預期的操作錯誤（會轉成 JSON 錯誤回應，不會改變遊戲狀態）。"""

    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class Game:
    def __init__(self, characters, rng=None, game_id=None):
        characters = list(characters or [])
        if not MIN_PLAYERS <= len(characters) <= MAX_PLAYERS:
            raise GameError("bad_players", f"玩家人數必須是 {MIN_PLAYERS}～{MAX_PLAYERS} 人。")
        for c in characters:
            if c not in CHARACTERS:
                raise GameError("bad_character", f"未知的角色：{c}")
        if len(set(characters)) != len(characters):
            raise GameError("dup_character", "每位玩家必須選擇不同的角色。")
        self.characters = characters
        self.rng = rng or random.Random()
        self.game_id = game_id or uuid.uuid4().hex[:12]
        self.version = 0
        self._reset()

    # ------------------------------------------------------------------
    # 初始化 / 重新開始
    # ------------------------------------------------------------------
    def _reset(self):
        self.players = []
        for i, ch in enumerate(self.characters):
            self.players.append({
                "id": i,
                "name": f"玩家{i + 1}",
                "character": ch,
                "position": 1,
                "energy": 0,
                "energy_progress": 0,
                "items": {k: ITEMS[k]["initial"] for k in ITEM_IDS},
                "next_roll_modifier": False,
            })
        self.round = 1
        self.current = 0
        self.phase = PHASE_ROLL
        self.pending = None
        self.item_cells = set()
        self.barriers = {}          # 格子編號 -> 放置者 id
        self.winner = None
        self.log = []
        self._seq = 0
        self._events = []
        self._anim = []
        self._emit("system", "遊戲開始！目標：比其他玩家更早抵達第 40 格的城堡。")
        self._spawn_items(initial=True)
        self._emit("turn", f"第 {self.round} 回合開始，輪到 {self.players[0]['name']}。",
                   player=0)
        self.version += 1
        self._events, self._anim = [], []

    def restart(self):
        """重新開始：位置、道具、能量全部恢復初始狀態，角色設定保留。"""
        self._reset()
        return self._result()

    # ------------------------------------------------------------------
    # 內部輔助
    # ------------------------------------------------------------------
    @property
    def player(self):
        return self.players[self.current]

    def _begin(self):
        self._events, self._anim = [], []

    def _result(self):
        self.version += 1
        return {"events": list(self._events), "animation": list(self._anim)}

    def _emit(self, etype, text, player=None, **extra):
        self._seq += 1
        ev = {"seq": self._seq, "round": self.round, "type": etype,
              "text": text, "player": player}
        ev.update(extra)
        self.log.append(ev)
        self._events.append(ev)
        return ev

    def _require_phase(self, *phases):
        if self.phase == PHASE_OVER:
            raise GameError("game_over", "遊戲已經結束，請重新開始。", 409)
        if self.phase not in phases:
            raise GameError("bad_phase", self._phase_hint(), 409)

    def _phase_hint(self):
        return {
            PHASE_ROLL: "現在要先擲骰。",
            PHASE_ITEM: "已經擲過骰了，請選擇使用道具或跳過。",
            PHASE_END: "本回合行動已完成，請按「下一位玩家」。",
            PHASE_OVER: "遊戲已經結束。",
        }[self.phase]

    def _other_players(self, player):
        return [p for p in self.players if p["id"] != player["id"]]

    def _get_target(self, player, target_id):
        if target_id is None:
            raise GameError("missing_target", "請先選擇目標玩家。")
        try:
            target_id = int(target_id)
        except (TypeError, ValueError):
            raise GameError("bad_target", "無效的目標玩家。")
        if not 0 <= target_id < len(self.players) or target_id == player["id"]:
            raise GameError("bad_target", "必須指定一名「其他」玩家。")
        return self.players[target_id]

    # ------------------------------------------------------------------
    # 能量（原 gain_energy）
    # ------------------------------------------------------------------
    @staticmethod
    def energy_after(player, dice_value):
        """回傳 (能量, 進度, 本次獲得能量)，不修改玩家。"""
        progress = player["energy_progress"] + dice_value
        energy = player["energy"]
        gained = 0
        while progress >= ENERGY_STEP:
            progress -= ENERGY_STEP
            energy += 1
            gained += 1
        return energy, progress, gained

    def _gain_energy(self, player, dice_value):
        energy, progress, gained = self.energy_after(player, dice_value)
        player["energy"], player["energy_progress"] = energy, progress
        for _ in range(gained):
            self._emit("energy", f"⚡ {player['name']} 獲得 1 點能量！", player=player["id"])
        return gained

    # ------------------------------------------------------------------
    # 移動 / 傳送 / 拾取（原 move_player / check_transport / pickup_item）
    # ------------------------------------------------------------------
    def _move_player(self, player, steps, kind="walk"):
        old = player["position"]
        target = max(1, min(BOARD_SIZE, old + steps))
        barriers = set(self.barriers)

        if target > old:                                   # 前進：不能越過屏障
            for b in sorted(barriers):
                if old < b <= target:
                    target = b - 1
                    self._emit("blocked", f"🚫 前方第 {b} 格有屏障！只能停在第 {target} 格。",
                               player=player["id"], cell=b)
                    break
        elif target < old:                                 # 後退：不能越過屏障
            for b in sorted(barriers, reverse=True):
                if target <= b < old:
                    target = b + 1
                    self._emit("blocked", f"🚫 後方第 {b} 格有屏障！只能停在第 {target} 格。",
                               player=player["id"], cell=b)
                    break

        player["position"] = target
        self._emit("move", f"{player['name']}：第 {old} 格 → 第 {target} 格",
                   player=player["id"], frm=old, to=target)
        if old != target:
            self._anim.append({"type": "move", "kind": kind, "player": player["id"],
                               "from": old, "to": target})

    def _check_transport(self, player):
        pos = player["position"]
        if pos in PIPES:
            dest = PIPES[pos]
            self._emit("pipe", f"🟢 踩到綠色管道！第 {pos} 格 → 第 {dest} 格（向下傳送）",
                       player=player["id"], frm=pos, to=dest)
            player["position"] = dest
            self._anim.append({"type": "move", "kind": "pipe", "player": player["id"],
                               "from": pos, "to": dest})
        elif pos in VINES:
            dest = VINES[pos]
            self._emit("vine", f"🌿 攀上藤蔓！第 {pos} 格 → 第 {dest} 格（向上攀升）",
                       player=player["id"], frm=pos, to=dest)
            player["position"] = dest
            self._anim.append({"type": "move", "kind": "vine", "player": player["id"],
                               "from": pos, "to": dest})

    def _pickup(self, player):
        pos = player["position"]
        if pos not in self.item_cells:
            return
        self.item_cells.discard(pos)
        item_id = self.rng.choice(PICKUP_ITEM_IDS)
        player["items"][item_id] = player["items"].get(item_id, 0) + 1
        self._emit("pickup", f"❔ {player['name']} 撿到了道具：「{ITEMS[item_id]['name']}」！",
                   player=player["id"], item=item_id, cell=pos)
        self._anim.append({"type": "pickup", "player": player["id"], "cell": pos})

    # ------------------------------------------------------------------
    # 道具刷新（原 spawn_items）：每層各刷新 1 個，排除傳送點 / 玩家 / 起終點
    # ------------------------------------------------------------------
    def _spawn_items(self, initial=False):
        transports = transport_cells()
        occupied = {p["position"] for p in self.players}
        new_cells = set()
        for layer in range(4):
            start, end = layer * 10 + 1, layer * 10 + 10
            eligible = [c for c in range(start, end + 1)
                        if c not in occupied and c not in transports
                        and c not in (1, BOARD_SIZE) and c not in new_cells]
            if eligible:
                new_cells.add(self.rng.choice(eligible))
        self.item_cells = new_cells
        cells = "、".join(str(c) for c in sorted(new_cells))
        self._emit("spawn", ("❔ 初始道具已刷新" if initial else "❔ 道具刷新完成")
                   + f"：第 {cells} 格出現道具方塊。", cells=sorted(new_cells))

    # ------------------------------------------------------------------
    # 屏障（原 use_sigh_wall 的條件）
    # ------------------------------------------------------------------
    def _sigh_wall_problem(self, player):
        pos = player["position"] - 1
        if pos < 1:
            return "身後沒有可放置屏障的格子。"
        if pos == 1 or pos == BOARD_SIZE:
            return "起點或終點不能放置屏障。"
        if pos in transport_cells():
            return f"第 {pos} 格是傳送點，不能放置屏障。"
        if pos in self.item_cells:
            return f"第 {pos} 格有道具，不能放置屏障。"
        if pos in self.barriers:
            return f"第 {pos} 格已有屏障。"
        for other in self.players:
            if other["position"] == pos:
                return f"第 {pos} 格有玩家，不能放置屏障。"
        return None

    def _clear_barriers_of(self, player):
        owned = [c for c, owner in self.barriers.items() if owner == player["id"]]
        if owned:
            self._emit("barrier_clear", f"🚫 {player['name']} 再次輪到自己！", player=player["id"])
            for c in sorted(owned):
                del self.barriers[c]
                self._emit("barrier_clear", f"第 {c} 格的屏障已消失。", player=player["id"], cell=c)

    # ------------------------------------------------------------------
    # 道具檢查（不修改狀態）
    # ------------------------------------------------------------------
    def _available_energy(self, player, item_id):
        """可用於支付的能量。
        反悔：原擲骰點數不計入，只能用「擲骰前已有」的能量（與 M.py 相同）。
        其他：先結算本次骰點的能量再支付（與 M.py 相同）。"""
        if item_id == "regret":
            return player["energy"]
        return self.energy_after(player, self.pending["raw"])[0]

    def _check_item(self, player, item_id, direction=None, target_id=None, need_params=True):
        if item_id not in ITEMS:
            raise GameError("bad_item", "未知的道具。")
        info = ITEMS[item_id]
        if player["items"].get(item_id, 0) <= 0:
            raise GameError("no_stock", f"道具庫存不足：你沒有「{info['name']}」。")
        have = self._available_energy(player, item_id)
        if have < info["cost"]:
            extra = "（反悔只能使用擲骰前已有的能量）" if item_id == "regret" else ""
            raise GameError("no_energy",
                            f"能量不足：「{info['name']}」需要 {info['cost']} 點，"
                            f"目前只有 {have} 點。{extra}")
        needs = info["needs"]
        if needs == "direction" and need_params:
            if direction not in ("forward", "back"):
                raise GameError("missing_param", "請選擇前進或後退。")
        if needs == "target":
            if not self._other_players(player):
                raise GameError("no_target", "沒有可指定的對象。")
            if need_params:
                self._get_target(player, target_id)
        if item_id == "sigh_wall":
            problem = self._sigh_wall_problem(player)
            if problem:
                raise GameError("bad_condition", "無法放置屏障：" + problem)
        return info

    # ------------------------------------------------------------------
    # 玩家操作
    # ------------------------------------------------------------------
    def roll(self):
        self._require_phase(PHASE_ROLL)
        self._begin()
        p = self.player
        self._clear_barriers_of(p)                       # 屏障持續到擲骰者下次擲骰
        raw = self.rng.randint(1, 6)
        self._emit("roll", f"🎲 {p['name']} 擲出 {raw} 點！", player=p["id"], value=raw)
        movement, modified = raw, False
        if p["next_roll_modifier"]:                       # 原 apply_rich_risk：在第一次擲骰就消耗
            p["next_roll_modifier"] = False
            movement, modified = RICH_RISK_MOVEMENT[raw], True
            self._emit("modifier", f"🎲 富貴險中求生效！原始骰子 {raw} → 實際移動 {movement:+d} 格",
                       player=p["id"])
        self.pending = {"raw": raw, "movement": movement, "modified": modified}
        self.phase = PHASE_ITEM
        return self._result()

    def skip_item(self):
        self._require_phase(PHASE_ITEM)
        self._begin()
        p = self.player
        self._emit("skip", f"{p['name']} 不使用道具。", player=p["id"])
        self._gain_energy(p, self.pending["raw"])
        self._finish_move(p, self.pending["movement"])
        return self._result()

    def use_item(self, item_id, direction=None, target_id=None):
        self._require_phase(PHASE_ITEM)
        p = self.player
        info = self._check_item(p, item_id, direction, target_id)   # 失敗會丟 GameError，狀態不變
        self._begin()
        raw, movement = self.pending["raw"], self.pending["movement"]
        name = info["name"]

        if item_id == "regret":
            p["energy"] -= info["cost"]
            p["items"][item_id] -= 1
            self._emit("item", f"↩️ {p['name']} 發動「反悔」！原始骰子（{raw} 點）已取消，重新擲骰。",
                       player=p["id"], item=item_id)
            raw2 = self.rng.randint(1, 6)
            self._emit("roll", f"🎲 {p['name']} 重新擲出 {raw2} 點！", player=p["id"],
                       value=raw2, reroll=True)
            self._gain_energy(p, raw2)                    # 只有重擲的點數計入能量
            self.pending = {"raw": raw2, "movement": raw2, "modified": False, "rerolled": True}
            self._finish_move(p, raw2)                    # M.py：重擲後不再套用富貴險中求
            return self._result()

        # 其他道具：先結算本次骰點能量，再支付
        self._gain_energy(p, raw)
        p["energy"] -= info["cost"]
        p["items"][item_id] -= 1
        self._emit("item", f"✨ {p['name']} 使用了「{name}」（消耗 {info['cost']} 點能量）。",
                   player=p["id"], item=item_id)

        if item_id == "slow_walk":
            movement = 1 if direction == "forward" else -1
            self._emit("item", f"🚶 慢走：取消本次擲骰移動，改為{'前進' if movement == 1 else '後退'} 1 格。",
                       player=p["id"])
        elif item_id == "knockback":
            target = self._get_target(p, target_id)
            self._emit("item", f"💥 {target['name']} 被擊退 2 格！", player=p["id"], target=target["id"])
            self._move_player(target, -2, kind="knockback")
            self._check_transport(target)
        elif item_id == "rich_risk":
            p["next_roll_modifier"] = True
            self._emit("item", "🎲 富貴險中求已發動！下一次擲骰將改變移動距離。", player=p["id"])
        elif item_id == "sigh_wall":
            cell = p["position"] - 1
            self.barriers[cell] = p["id"]
            self._emit("barrier", f"🚫 屏障已放置於第 {cell} 格！屏障將持續到 {p['name']} 下一次擲骰。",
                       player=p["id"], cell=cell)
            self._anim.append({"type": "barrier", "cell": cell})
        elif item_id == "swap":
            target = self._get_target(p, target_id)
            a_from, b_from = p["position"], target["position"]
            p["position"], target["position"] = b_from, a_from
            self._emit("item", f"🔄 {p['name']} 與 {target['name']} 交換了位置！"
                       f"（第 {a_from} 格 ↔ 第 {b_from} 格）", player=p["id"], target=target["id"])
            if a_from != b_from:
                self._anim.append({"type": "swap", "moves": [
                    {"player": p["id"], "from": a_from, "to": b_from},
                    {"player": target["id"], "from": b_from, "to": a_from}]})
            movement = None                               # 規格：奪捨會撤回擲骰，不再依骰點移動
        self._finish_move(p, movement)
        return self._result()

    def _finish_move(self, player, movement):
        """移動 → 傳送 → 拾取 → 勝利判定（與 M.py take_turn 後半段相同）。"""
        if movement is not None:
            self._move_player(player, movement)
        self._check_transport(player)
        self._pickup(player)
        self._emit("status", f"{player['name']} 目前位於第 {player['position']} 格。"
                   f"剩餘能量：{player['energy']}（進度 {player['energy_progress']}/{ENERGY_STEP}）",
                   player=player["id"])
        self.pending = None
        if player["position"] >= BOARD_SIZE:
            self.winner = player["id"]
            self.phase = PHASE_OVER
            self._emit("win", f"🏆 {player['name']} 抵達終點城堡，獲得勝利！遊戲結束。",
                       player=player["id"])
        else:
            self.phase = PHASE_END

    def end_turn(self):
        self._require_phase(PHASE_END)
        self._begin()
        self.current += 1
        if self.current >= len(self.players):             # 全員行動完才算一回合
            self.current = 0
            self._emit("round", f"第 {self.round} 回合結束！")
            if self.round % ITEM_REFRESH_INTERVAL == 0:
                self._spawn_items()
            self.round += 1
            self._emit("round", f"—— 第 {self.round} 回合開始 ——")
        self._emit("turn", f"輪到 {self.player['name']}。", player=self.current)
        self.phase = PHASE_ROLL
        return self._result()

    # ------------------------------------------------------------------
    # 開發者工具（原 developer_tool / developer_move；僅在 ESCAPE_DEBUG=1 時由 API 開放）
    # ------------------------------------------------------------------
    def debug_boost(self):
        self._require_phase(PHASE_ROLL)
        self._begin()
        for p in self.players:
            p["energy"] += 10
            for k in ITEM_IDS:
                p["items"][k] = p["items"].get(k, 0) + 1
        self._emit("debug", "🛠️ 開發者模式：所有玩家獲得 10 點能量與全套道具各 1 個（本回合跳過）。")
        self.phase = PHASE_END
        return self._result()

    def debug_move(self, position):
        self._require_phase(PHASE_ROLL)
        if not isinstance(position, int) or isinstance(position, bool) or not 1 <= position <= BOARD_SIZE:
            raise GameError("bad_position", "位置必須是 1～40 的整數。")
        self._begin()
        p = self.player
        old = p["position"]
        p["position"] = position
        self._emit("debug", f"🛠️ {p['name']} 位置修改：第 {old} 格 → 第 {position} 格（本回合跳過）。",
                   player=p["id"])
        self.phase = PHASE_END
        return self._result()

    # ------------------------------------------------------------------
    # 序列化
    # ------------------------------------------------------------------
    def item_status(self):
        """目前玩家在 await_item 階段每個道具是否可用（不含參數檢查）。"""
        if self.phase != PHASE_ITEM:
            return None
        p = self.player
        status = {}
        for item_id, info in ITEMS.items():
            try:
                self._check_item(p, item_id, need_params=False)
                status[item_id] = {"usable": True, "reason": ""}
            except GameError as e:
                status[item_id] = {"usable": False, "reason": e.message}
        return status

    def to_dict(self):
        pending = None
        if self.pending:
            e, pr, g = self.energy_after(self.player, self.pending["raw"])
            pending = dict(self.pending)
            pending["energy_preview"] = {"energy": e, "progress": pr, "gained": g}
        # 道具在「第 N 回合結束時」刷新，N 為 ITEM_REFRESH_INTERVAL 的倍數
        next_refresh_round = -(-self.round // ITEM_REFRESH_INTERVAL) * ITEM_REFRESH_INTERVAL
        return {
            "game_id": self.game_id,
            "version": self.version,
            "round": self.round,
            "phase": self.phase,
            "current_player": self.current,
            "winner": self.winner,
            "players": [dict(p, layer=get_layer(p["position"]), items=dict(p["items"]))
                        for p in self.players],
            "item_cells": sorted(self.item_cells),
            "barriers": [{"cell": c, "owner": o} for c, o in sorted(self.barriers.items())],
            "pending": pending,
            "item_status": self.item_status(),
            "next_refresh_round": next_refresh_round,
            "log": self.log[-300:],
        }
