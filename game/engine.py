"""逃離地宮 遊戲引擎。

規則移植自原始 M.py（蛇梯棋終端機版），並依後續需求擴充（精確抵達終點、隱藏道具等），
差異處皆記錄於 README。引擎只處理狀態與規則，不處理任何畫面；所有狀態結算都在一次 API
呼叫內同步完成，前端動畫只是播放結果，不會影響結算。
"""
import random
import uuid

from .board import cell_below, get_layer, get_position, layer_cells
from .constants import (
    BOARD_SIZE, CHARACTERS, ENERGY_STEP, ENTRANCE_CELLS, EXIT_CELLS, HIDDEN_COUNT, HIDDEN_IDS,
    CHEAT_ENERGY, CHEAT_ITEM_COUNT, DOOR_COLOR_NAME, HIDDEN_ITEMS, ITEM_BLOCK_COUNT, ITEM_IDS, ITEM_REFRESH_INTERVAL,
    ITEMS, MAX_PLAYERS, MIN_PLAYERS, PIPE_ENTRANCES, PIPE_EXITS,
    PICKUP_ITEM_IDS, PIPES, PORTAL_EXIT_MAX_CELL, POW_STUN_TURNS, PULL_COST, RADISH_STUN_TURNS,
    RICH_RISK_MOVEMENT, VINE_ENTRANCES, VINES,
)

PHASE_ROLL = "await_roll"      # 等待目前玩家行動（擲骰／拔起／使用或丟棄頭上的道具）
PHASE_ITEM = "await_item"      # 已擲骰，詢問是否使用道具
PHASE_PORTAL = "await_portal"  # 玩家抵達紅門，等待選擇出口
PHASE_END = "turn_end"         # 玩家行動完畢，等待換下一位
PHASE_OVER = "game_over"       # 有人剛好抵達終點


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
                "held": None,          # 舉在頭上的隱藏道具 id
                "stun": 0,             # 還要跳過幾次自己的回合（倒地／暈厥）
            })
        self.round = 1
        self.current = 0
        self.phase = PHASE_ROLL
        self.pending = None
        self.pending_portal = None
        self.item_cells = set()
        self.hidden = {}            # 格子 -> {"type": id, "revealed": bool}
        self.portals = {}           # 傳送門：格子 -> 擁有者（顏色＝擁有者的角色顏色；每人同時一扇、每格一扇）
        self.barriers = {}          # 格子編號 -> 放置者 id
        self.climb_on_wake = set()  # 倒在藤蔓起點上的玩家：站起來的回合才往上爬
        self.winner = None
        self.log = []
        self._seq = 0
        self._events = []
        self._anim = []
        self._emit("system", "遊戲開始！目標：比其他玩家更早、剛好抵達第 40 格（終點藤蔓）。")
        self._spawn_items(initial=True)
        self._spawn_hidden(initial=True)
        self._emit("turn", f"第 {self.round} 回合開始，輪到 {self.players[0]['name']}。", player=0)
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
            PHASE_ROLL: "現在是行動階段：請擲骰，或處理頭上的道具／拔起地下的東西。",
            PHASE_ITEM: "已經擲過骰了，請選擇使用道具或跳過。",
            PHASE_PORTAL: "請先選擇紅門的出口。",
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

    def _occupied(self):
        return {p["position"] for p in self.players}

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
    # 移動（含「必須剛好抵達終點」）/ 傳送 / 拾取 / 隱藏道具
    # ------------------------------------------------------------------
    def _resolve_move(self, old, steps):
        """計算移動結果（不修改狀態）。回傳 (目標格, 擋住的屏障格或 None, 超出終點的剩餘格數或 None)。

        規則：前進必須剛好抵達第 40 格；超過時走到終點後被傳送回起點（第 1 格），再走完剩餘格數。
        後退到第 1 格就停住，不會繞回終點。屏障在兩段路徑上都會擋人。"""
        barriers = sorted(self.barriers)
        if steps >= 0:
            raw = old + steps
            if raw <= BOARD_SIZE:
                target, blocked = raw, None
                for b in barriers:
                    if old < b <= raw:
                        target, blocked = b - 1, b
                        break
                return target, blocked, None
            for b in barriers:                              # 第一段：old → 40
                if old < b <= BOARD_SIZE:
                    return b - 1, b, None
            remain = raw - BOARD_SIZE                       # 第二段：1 → 1 + remain
            target, blocked = 1 + remain, None
            for b in barriers:
                if 1 < b <= 1 + remain:
                    target, blocked = b - 1, b
                    break
            return target, blocked, remain
        target = max(1, old + steps)
        blocked = None
        for b in reversed(barriers):                        # 後退：不能越過屏障
            if target <= b < old:
                target, blocked = b + 1, b
                break
        return target, blocked, None

    def _move_player(self, player, steps, kind="walk"):
        old = player["position"]
        pid, name = player["id"], player["name"]
        target, blocked, remain = self._resolve_move(old, steps)

        if remain is not None:
            self._emit("move", f"{name}：第 {old} 格 → 第 {BOARD_SIZE} 格（超過終點了！）",
                       player=pid, frm=old, to=BOARD_SIZE)
            self._emit("bounce", f"🔙 必須剛好抵達第 {BOARD_SIZE} 格才能獲勝！{name} 被傳送回起點，"
                       f"繼續走剩下的 {remain} 格。", player=pid, remain=remain)
            if old != BOARD_SIZE:
                self._anim.append({"type": "move", "kind": kind, "player": pid, "from": old, "to": BOARD_SIZE})
            self._anim.append({"type": "move", "kind": "return", "player": pid, "from": BOARD_SIZE, "to": 1})
            start = 1
        else:
            start = old
        if blocked is not None:
            ahead = target < blocked
            self._emit("blocked", f"🚫 {'前' if ahead else '後'}方第 {blocked} 格有咚咚擋路！只能停在第 {target} 格。",
                       player=pid, cell=blocked)
        player["position"] = target
        self._emit("move", f"{name}：第 {start} 格 → 第 {target} 格", player=pid, frm=start, to=target)
        if start != target:
            self._anim.append({"type": "move", "kind": kind, "player": pid, "from": start, "to": target})

    def _check_transport(self, player):
        """踩到管道／藤蔓起點時傳送。倒地／暈厥中（stun > 0）的人（V1.10）：
        掉進管道照常（出來後繼續躺著）；藤蔓則不會爬，要等到站起來的那個回合才被動往上爬。"""
        pos = player["position"]
        stunned = player["stun"] > 0
        if stunned and pos in VINES:
            if player["held"]:
                return
            self.climb_on_wake.add(player["id"])
            self._emit("vine_wait", f"🌿 {player['name']} 倒在藤蔓下，要等站起來才會往上爬。",
                       player=player["id"], cell=pos)
            return
        dest0 = PIPES.get(pos) or VINES.get(pos)
        if dest0 is not None and dest0 in self.barriers and not (pos in VINES and player["held"]):
            self._emit("transport_blocked", f"🚫 第 {dest0} 格的出口被咚咚堵住了，{player['name']} 過不去！",
                       player=player["id"], cell=dest0)
            return
        if pos in PIPES:
            dest = PIPES[pos]
            self._emit("pipe", f"🟢 踩到綠色管道！第 {pos} 格 → 第 {dest} 格（向下墜落）",
                       player=player["id"], frm=pos, to=dest)
            player["position"] = dest
            self._anim.append({"type": "move", "kind": "pipe", "player": player["id"],
                               "from": pos, "to": dest, "stunned": stunned})
        elif pos in VINES:
            if player["held"]:
                self._emit("vine_blocked", f"🌿 {player['name']} 頭上舉著東西，沒辦法攀爬藤蔓！",
                           player=player["id"], cell=pos)
                return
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
        item_id = self.rng.choice(PICKUP_ITEM_IDS)        # ？方塊可抽到全部六種道具
        player["items"][item_id] = player["items"].get(item_id, 0) + 1
        self._emit("pickup", f"❔ {player['name']} 撿到了道具：「{ITEMS[item_id]['name']}」！",
                   player=player["id"], item=item_id, cell=pos)
        self._anim.append({"type": "pickup", "player": player["id"], "cell": pos, "item": item_id})

    def _arrive(self, player):
        """抵達某格：若踩到隱藏道具的「觸發點」，立刻提示並長出一株草（持續到被拔起），
        另一個觸發點立刻失效。"""
        cell = player["position"]
        h = self.hidden.get(cell)
        if h and not h["revealed"]:
            h["revealed"] = True
            self.hidden = {cell: h}                         # 另一個觸發點失效
            self._emit("hidden_reveal", "🌱 此處好像有甚麼埋在地下！", player=player["id"], cell=cell)
            self._anim.append({"type": "reveal", "cell": cell, "player": player["id"]})

    # ------------------------------------------------------------------
    # ？方塊（每層至少 1 個，共 6 個）與隱藏道具（2 個）刷新
    # ------------------------------------------------------------------
    def _spawn_candidates(self, exclude=()):
        """可生成？方塊／觸發點的格子：第 2～39 格；不含傳送點「入口」（終點可以）、玩家、咚咚與指定排除格。"""
        occupied = self._occupied()
        return [c for c in range(2, BOARD_SIZE)
                if c not in ENTRANCE_CELLS and c not in occupied and c not in self.barriers and c not in exclude]

    def _spawn_items(self, initial=False):
        eligible = self._spawn_candidates(exclude=self.hidden)
        chosen = set()
        for layer in range(1, 5):                           # 每層至少一個
            in_layer = [c for c in eligible if get_layer(c) == layer]
            if in_layer:
                chosen.add(self.rng.choice(in_layer))
        while len(chosen) < ITEM_BLOCK_COUNT:               # 其餘隨機分布
            rest = [c for c in eligible if c not in chosen]
            if not rest:
                break
            chosen.add(self.rng.choice(rest))
        self.item_cells = chosen
        cells = "、".join(str(c) for c in sorted(chosen))
        self._emit("spawn", ("❔ 初始道具已刷新" if initial else "❔ 道具刷新完成")
                   + f"：第 {cells} 格出現道具方塊。", cells=sorted(chosen))

    def _spawn_hidden(self, initial=False):
        """在地圖上重新生成 2 個看不見的觸發點（位置不公開）。只在開局，以及草被拔起／砸爛之後呼叫。"""
        eligible = self._spawn_candidates(exclude=self.item_cells)
        new = {}
        while len(new) < HIDDEN_COUNT and eligible:
            c = self.rng.choice(eligible)
            eligible.remove(c)
            new[c] = {"type": self.rng.choice(HIDDEN_IDS), "revealed": False}
        self.hidden = new
        self._emit("hidden_spawn", "🌱 地底下好像埋了什麼東西……", count=len(new))

    # ------------------------------------------------------------------
    # 咚咚（原咚咚）的放置條件
    # ------------------------------------------------------------------
    def _sigh_wall_problem(self, player):
        """咚咚的放置條件（V1.4）。可放在：一般格、藤蔓起點與藤蔓終點（藤蔓就無法使用，玩家只會停在起點）、
        ？方塊／草／閒置的門（都會被砸爛）。
        不可放在：起點／終點、**管道的入口與終點（即使上面有？方塊或草）**、已有咚咚或玩家的格子。
        地下尚未現身的觸發點不影響放置。"""
        pos = player["position"] - 1
        if pos < 1:
            return "身後沒有可放置咚咚的格子。"
        if pos == 1 or pos == BOARD_SIZE:
            return "起點或終點不能放置咚咚。"
        if pos in PIPE_ENTRANCES or pos in PIPE_EXITS:
            return f"第 {pos} 格是管道的入口或終點，不能放置咚咚（藤蔓的起點與終點可以）。"
        if pos in self.barriers:
            return f"第 {pos} 格已有咚咚。"
        for other in self.players:
            if other["position"] == pos:
                return f"第 {pos} 格有玩家，不能放置咚咚。"
        return None

    def _clear_barriers_of(self, player):
        owned = [c for c, owner in self.barriers.items() if owner == player["id"]]
        if owned:
            self._emit("barrier_clear", f"🚫 {player['name']} 再次輪到自己！", player=player["id"])
            for c in sorted(owned):
                del self.barriers[c]
                self._anim.append({"type": "barrier_remove", "cell": c})
                self._emit("barrier_clear", f"第 {c} 格的咚咚升回天上了。", player=player["id"], cell=c)

    # ------------------------------------------------------------------
    # 道具檢查（不修改狀態）
    # ------------------------------------------------------------------
    def _available_energy(self, player, item_id):
        """可用於支付的能量：只算「已經入帳」的能量。
        本次擲出的點數要等移動完成後才會計入能量條，因此不能拿來支付本回合的道具。"""
        return player["energy"]

    def _check_item(self, player, item_id, direction=None, target_id=None, need_params=True):
        if item_id not in ITEMS:
            raise GameError("bad_item", "未知的道具。")
        info = ITEMS[item_id]
        if player["held"]:
            raise GameError("holding", f"頭上舉著「{HIDDEN_ITEMS[player['held']]['name']}」時無法使用道具，"
                            "請先使用或丟棄它。")
        if player["items"].get(item_id, 0) <= 0:
            raise GameError("no_stock", f"道具庫存不足：你沒有「{info['name']}」。")
        have = self._available_energy(player, item_id)
        if have < info["cost"]:
            raise GameError("no_energy",
                            f"能量不足：「{info['name']}」需要 {info['cost']} 點，"
                            f"目前只有 {have} 點。（本次擲出的點數要等移動完成後才會計入能量）")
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
                raise GameError("bad_condition", "無法放置咚咚：" + problem)
        return info

    # ------------------------------------------------------------------
    # 玩家操作：擲骰 / 道具
    # ------------------------------------------------------------------
    def roll(self):
        self._require_phase(PHASE_ROLL)
        self._begin()
        p = self.player
        self._clear_barriers_of(p)                       # 咚咚持續到擲骰者下次擲骰
        raw = self.rng.randint(1, 6)
        movement, modified = raw, False
        if p["next_roll_modifier"]:                       # 原 apply_rich_risk：在第一次擲骰就消耗
            p["next_roll_modifier"] = False
            movement, modified = RICH_RISK_MOVEMENT[raw], True
        self._emit("roll", f"🎲 {p['name']} 擲出 {raw} 點！", player=p["id"], value=raw,
                   movement=movement, modified=modified)
        if modified:
            self._emit("modifier", f"🎲 幸運骰子生效！原始骰子 {raw} → 實際移動 {movement:+d} 格",
                       player=p["id"])
        self.pending = {"raw": raw, "movement": movement, "modified": modified}
        self.phase = PHASE_ITEM
        return self._result()

    def skip_item(self):
        self._require_phase(PHASE_ITEM)
        self._begin()
        p = self.player
        self._emit("skip", f"{p['name']} 不使用道具。", player=p["id"])
        self._finish_move(p, self.pending["movement"], credit=self.pending["raw"])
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
                       value=raw2, reroll=True, movement=raw2, modified=False)
            self.pending = {"raw": raw2, "movement": raw2, "modified": False, "rerolled": True}
            self._finish_move(p, raw2, credit=raw2)       # 只有重擲的點數計入；重擲後不再套用幸運骰子
            return self._result()

        p["energy"] -= info["cost"]                       # 從「已持有」的能量支付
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
            self._arrive(target)
        elif item_id == "rich_risk":
            p["next_roll_modifier"] = True
            self._emit("item", "🎲 幸運骰子已發動！下一次擲骰將改變移動距離。", player=p["id"])
        elif item_id == "sigh_wall":
            cell = p["position"] - 1
            self.barriers[cell] = p["id"]
            self._emit("barrier", f"🚫 咚咚砸在第 {cell} 格！它會待到 {p['name']} 下一次擲骰。",
                       player=p["id"], cell=cell)
            smash = []
            if cell in self.item_cells:                      # 砸爛？方塊
                self.item_cells.discard(cell)
                smash.append("qblock")
                self._emit("smash", f"💥 咚咚把第 {cell} 格的？方塊砸爛了！", player=p["id"], cell=cell, what="qblock")
            h = self.hidden.get(cell)
            if h and h["revealed"]:                          # 砸爛已長出的草，觸發點重新生成
                del self.hidden[cell]
                smash.append("sprout")
                self._emit("smash", f"💥 咚咚把第 {cell} 格的草連同地下的東西一起砸爛了！", player=p["id"], cell=cell, what="sprout")
                self._spawn_hidden()
            if cell in self.portals:                         # 砸爛閒置的門（不影響其他門與隱藏道具）
                owner = self.portals.pop(cell)
                smash.append("door")
                self._emit("smash", f"💥 咚咚把第 {cell} 格{DOOR_COLOR_NAME[self.players[owner]['character']]}色的門砸爛了！",
                           player=p["id"], cell=cell, what="door", owner=owner)
            self._anim.append({"type": "barrier", "cell": cell, "owner": p["id"], "smash": smash})
        elif item_id == "swap":
            target = self._get_target(p, target_id)
            a_from, b_from = p["position"], target["position"]
            p["position"], target["position"] = b_from, a_from
            self._emit("item", f"🔄 大風吹！{p['name']} 與 {target['name']} 交換了位置！"
                       f"（第 {a_from} 格 ↔ 第 {b_from} 格）", player=p["id"], target=target["id"])
            if a_from != b_from:
                self._anim.append({"type": "swap", "moves": [
                    {"player": p["id"], "from": a_from, "to": b_from},
                    {"player": target["id"], "from": b_from, "to": a_from}]})
            self._arrive(target)
            movement = None                               # 大風吹會撤回擲骰，不再依骰點移動
        self._finish_move(p, movement, credit=raw)
        return self._result()

    def _finish_move(self, player, movement, credit):
        """移動 → 傳送 → 拾取 → 隱藏道具提示 → （紅門？）→ 計入能量 → 勝利判定。
        能量一律在移動完成後才入帳（即使是使用道具移動也一樣）。"""
        if movement is not None:
            self._move_player(player, movement)
        self._check_transport(player)
        self._pickup(player)
        self._arrive(player)
        if self.portals.get(player["position"]) == player["id"]:        # 只有門的主人抵達才會觸發
            self.pending = None
            self.pending_portal = {"player": player["id"], "credit": credit, "cell": player["position"]}
            self.phase = PHASE_PORTAL
            self._emit("portal_arrive", f"🚪 {player['name']} 抵達了紅色的門！請選擇要前往的出口。",
                       player=player["id"], cell=player["position"])
            return
        self._conclude_turn(player, credit)

    def _conclude_turn(self, player, credit):
        self._gain_energy(player, credit)
        self._emit("status", f"{player['name']} 目前位於第 {player['position']} 格。"
                   f"剩餘能量：{player['energy']}（進度 {player['energy_progress']}/{ENERGY_STEP}）",
                   player=player["id"])
        self.pending = None
        self.pending_portal = None
        if player["position"] == BOARD_SIZE:
            self.winner = player["id"]
            self.phase = PHASE_OVER
            self._emit("win", f"🏆 {player['name']} 剛好抵達終點，爬上藤蔓逃出地宮！遊戲結束。",
                       player=player["id"])
        else:
            self.phase = PHASE_END

    # ------------------------------------------------------------------
    # 隱藏道具：拔起 / 使用 / 丟棄 / 紅門出口
    # ------------------------------------------------------------------
    def _pull_problem(self, p):
        h = self.hidden.get(p["position"])
        if p["held"]:
            return "already_holding", "頭上已經舉著東西了。"
        if not h or not h["revealed"]:
            return "nothing_to_pull", "這一格沒有可以拔起的東西。"
        if p["energy"] < PULL_COST:
            return "no_energy", f"能量不足：拔起需要 {PULL_COST} 點能量，目前只有 {p['energy']} 點。"
        return None, ""

    def pull(self):
        """花 1 點能量與一回合，把腳下的隱藏道具拔起來舉在頭上（本回合不能再擲骰）。"""
        self._require_phase(PHASE_ROLL)
        p = self.player
        code, msg = self._pull_problem(p)
        if code:
            raise GameError(code, msg)
        self._begin()
        h = self.hidden.pop(p["position"])
        p["energy"] -= PULL_COST
        p["held"] = h["type"]
        self._emit("pull", f"💪 {p['name']} 花費 {PULL_COST} 點能量，把地下的東西拔了出來——是「"
                   f"{HIDDEN_ITEMS[h['type']]['name']}」！現在舉在頭上，本回合結束。",
                   player=p["id"], item=h["type"], cell=p["position"])
        self._anim.append({"type": "pull", "player": p["id"], "cell": p["position"], "item": h["type"]})
        self._spawn_hidden()                                 # 草被拔起：2 個觸發點重新隨機生成
        self.phase = PHASE_END
        return self._result()

    def discard_held(self):
        """丟棄頭上的道具（往下拋棄）。不消耗回合。"""
        self._require_phase(PHASE_ROLL)
        p = self.player
        if not p["held"]:
            raise GameError("no_held", "頭上沒有舉著東西。")
        self._begin()
        item = p["held"]
        p["held"] = None
        self._emit("discard", f"🗑️ {p['name']} 把頭上的「{HIDDEN_ITEMS[item]['name']}」往下丟掉了。",
                   player=p["id"], item=item)
        self._anim.append({"type": "discard", "player": p["id"], "item": item})
        return self._result()

    def _portal_place_cells(self, p):
        """傳送門藥水可丟的格子：自己所在樓層；不含起終點、傳送點入口、？方塊、玩家、咚咚，以及已經有門的格子（每格只能一扇）。
        管道／藤蔓終點可以（但門只會出現在 1～30 格內，所以第 32 格的藤蔓終點不行）。草與觸發點不影響放門。"""
        occupied = self._occupied()
        return [c for c in layer_cells(get_layer(p["position"]))
                if c not in ENTRANCE_CELLS and c not in (1, BOARD_SIZE) and c not in self.item_cells
                and c not in occupied and c not in self.barriers and c not in self.portals
                and not (c in EXIT_CELLS and c > PORTAL_EXIT_MAX_CELL)]

    def _portal_exit_cells(self, player):
        """出口可選格：2～30 格；不含傳送點入口、？方塊、咚咚與自己的門；**可以選別人的門**（從那扇門走出來）。"""
        return [c for c in range(2, PORTAL_EXIT_MAX_CELL + 1)
                if c not in ENTRANCE_CELLS and c not in self.item_cells and c not in self.barriers
                and self.portals.get(c) != player["id"]]

    def _radish_targets(self, p):
        layer = get_layer(p["position"])
        return [o["id"] for o in self._other_players(p) if get_layer(o["position"]) == layer]

    def _held_problem(self, p, cell=None, target_id=None, need_params=True):
        h = p["held"]
        if not h:
            raise GameError("no_held", "頭上沒有舉著東西。")
        if h == "portal":
            cells = self._portal_place_cells(p)
            if not cells:
                raise GameError("bad_condition", "這一層沒有可以放置紅門的格子。")
            if need_params:
                if cell is None:
                    raise GameError("missing_cell", "請選擇要丟藥水的格子。")
                if not isinstance(cell, int) or isinstance(cell, bool) or cell not in cells:
                    raise GameError("bad_cell", "那一格不能放置紅門（必須是自己這層的空格，且不是傳送點、起終點、？方塊或玩家所在格）。")
        elif h == "radish":
            targets = self._radish_targets(p)
            if not targets:
                raise GameError("no_target", "同一層沒有其他玩家可以砸。")
            if need_params:
                if target_id is None:
                    raise GameError("missing_target", "請選擇要砸的玩家。")
                try:
                    tid = int(target_id)
                except (TypeError, ValueError):
                    raise GameError("bad_target", "無效的目標玩家。")
                if tid not in targets:
                    raise GameError("bad_target", "只能砸「同一層」的其他玩家。")

    def use_held(self, cell=None, target_id=None):
        """使用頭上的隱藏道具。使用後**仍可擲骰移動**（V1.4）。"""
        self._require_phase(PHASE_ROLL)
        p = self.player
        self._held_problem(p, cell, target_id)
        self._begin()
        item = p["held"]
        pid = p["id"]
        p["held"] = None
        name = HIDDEN_ITEMS[item]["name"]
        self._emit("item", f"✨ {p['name']} 使用了「{name}」！", player=pid, item=item)

        if item == "pow":
            ucell = p["position"]                         # 使用者砸下前所在的格子（動畫用）
            drops = []
            for pl in self.players:
                below = cell_below(pl["position"])
                if below in self.barriers:                    # 正下方有咚咚：掉不下去
                    continue
                if below != pl["position"]:
                    drops.append({"player": pl["id"], "from": pl["position"], "to": below})
                    pl["position"] = below
            for pl in self._other_players(p):
                pl["stun"] = POW_STUN_TURNS
            self._emit("pow", "💥 POW！所有人都掉到正下方的格子，除了" + p["name"] + "以外全部倒地，暫停行動一回合！",
                       player=pid)
            self._anim.append({"type": "pow", "player": pid, "cell": ucell, "drops": drops})
            for pl in self.players:
                self._check_transport(pl)
                self._arrive(pl)
            self._pickup(p)
        elif item == "portal":
            for old_cell in [c for c, o in self.portals.items() if o == pid]:     # 每人同時只能有一扇門：舊的消失
                del self.portals[old_cell]
                self._emit("door_remove", f"🚪 {p['name']} 原本的門消失了。", player=pid, cell=old_cell)
                self._anim.append({"type": "door_remove", "cell": old_cell, "owner": pid})
            self.portals[cell] = pid
            color = DOOR_COLOR_NAME[p["character"]]
            self._emit("portal_place", f"🧪 {p['name']} 把藥水丟向第 {cell} 格，{color}色的門出現了！", player=pid, cell=cell, owner=pid)
            self._anim.append({"type": "potion", "player": pid, "cell": cell})
        elif item == "radish":
            target = self._get_target(p, target_id)
            self._emit("radish", f"🥬 大蘿蔔砸中了 {target['name']}！後退 2 格並暈厥，暫停行動 {RADISH_STUN_TURNS} 回合。",
                       player=pid, target=target["id"])
            self._anim.append({"type": "radish", "player": pid, "target": target["id"],
                               "from": p["position"], "to": target["position"]})
            target["stun"] = RADISH_STUN_TURNS              # 先暈厥再判斷傳送：暈著的人不會爬藤蔓
            self._move_player(target, -2, kind="knockback")
            self._check_transport(target)
            self._arrive(target)
        self._emit("status", f"{p['name']} 使用完隱藏道具，可以繼續擲骰。", player=pid)
        return self._result()                                # 仍在行動階段（PHASE_ROLL）

    def portal_exit(self, cell):
        """抵達自己的門後選擇出口（可選別人的門）：從出口走出來，自己的門與被當成出口的那扇門消失，其餘的門不受影響。"""
        self._require_phase(PHASE_PORTAL)
        p = self.player
        cells = self._portal_exit_cells(p)
        if cell is None:
            raise GameError("missing_cell", "請選擇出口格子。")
        if not isinstance(cell, int) or isinstance(cell, bool) or cell not in cells:
            raise GameError("bad_cell", "那一格不能當出口（只能選 2～30 格，且不是傳送點入口、？方塊或自己的門）。")
        self._begin()
        frm = p["position"]
        credit = self.pending_portal["credit"]
        p["position"] = cell
        for c in [c for c, o in self.portals.items() if o == p["id"]]:       # 自己的門消失
            del self.portals[c]
        exit_owner = self.portals.pop(cell, None)                            # 從別人的門走出來：那扇門也消失
        if exit_owner is not None:
            other = self.players[exit_owner]
            self._emit("portal_use", f"🚪 {p['name']} 進入自己的門，從 {other['name']} 的"
                       f"{DOOR_COLOR_NAME[other['character']]}色的門走了出來！兩扇門都消失了。",
                       player=p["id"], frm=frm, to=cell, exit_owner=exit_owner)
        else:
            self._emit("portal_use", f"🚪 {p['name']} 進入自己的門，從第 {cell} 格走了出來！門消失了。",
                       player=p["id"], frm=frm, to=cell)
        self._anim.append({"type": "portal", "player": p["id"], "from": frm, "to": cell, "exit_owner": exit_owner})
        self._arrive(p)
        self._conclude_turn(p, credit)
        return self._result()

    def cheat(self, mode="all", item=None, cell=None):
        """隱藏的開發者指令（↑↓↑↓←→←→abab）的選單，僅限輪到自己時（擲骰前）：
          all      所有道具各 +5、能量 +20（行動階段亦可）；
          hidden   自選一種隱藏道具，直接舉在頭上（取代原本舉著的）；
          teleport 傳送到指定的格子（1～39，不可是咚咚所在格），由球蓋姆吊過去；算作這回合的行動（之後不能再擲骰）。"""
        mode = "all" if mode is None else mode
        if mode not in ("all", "hidden", "teleport"):
            raise GameError("bad_cheat", "未知的作弊選項。")
        self._require_phase(PHASE_ROLL, PHASE_ITEM) if mode == "all" else self._require_phase(PHASE_ROLL)
        p = self.player
        if mode == "hidden":
            if item not in HIDDEN_ITEMS:
                raise GameError("bad_item", "請選擇一種隱藏道具。")
        elif mode == "teleport":
            if not isinstance(cell, int) or isinstance(cell, bool) or not 1 <= cell <= BOARD_SIZE - 1:
                raise GameError("bad_cell", f"請輸入 1～{BOARD_SIZE - 1} 之間的格數（終點要靠走的）。")
            if cell in self.barriers:
                raise GameError("bad_cell", "那一格有咚咚擋著，不能傳送過去。")
        self._begin()
        if mode == "all":
            for k in ITEM_IDS:
                p["items"][k] = p["items"].get(k, 0) + CHEAT_ITEM_COUNT
            p["energy"] += CHEAT_ENERGY
            self._emit("cheat", f"🛠️ {p['name']} 獲得所有道具各 {CHEAT_ITEM_COUNT} 個與 {CHEAT_ENERGY} 點能量。", player=p["id"])
        elif mode == "hidden":
            p["held"] = item
            self._emit("cheat", f"🛠️ {p['name']} 憑空取得「{HIDDEN_ITEMS[item]['name']}」，舉在頭上。", player=p["id"], item=item)
        else:
            frm = p["position"]
            p["position"] = cell
            self._emit("cheat", f"🛠️ {p['name']} 被球蓋姆從第 {frm} 格吊到第 {cell} 格。", player=p["id"], frm=frm, to=cell)
            if frm != cell:
                self._anim.append({"type": "lakitu_carry", "player": p["id"], "from": frm, "to": cell})
            self._pickup(p)
            self._arrive(p)
            self._conclude_turn(p, 0)                        # V1.10：被球蓋姆吊過去就算這回合的行動
        return self._result()

    # ------------------------------------------------------------------
    # 換人 / 回合
    # ------------------------------------------------------------------
    def _advance(self):
        self.current += 1
        if self.current >= len(self.players):             # 全員行動完才算一回合
            self.current = 0
            self._emit("round", f"第 {self.round} 回合結束！")
            if self.round % ITEM_REFRESH_INTERVAL == 0:
                self._spawn_items()                           # 只有？方塊每 4 回合刷新；隱藏道具靠「觸發點」機制
            self.round += 1
            self._emit("round", f"—— 第 {self.round} 回合開始 ——")

    def end_turn(self):
        self._require_phase(PHASE_END)
        self._begin()
        guard = 0
        while True:
            self._advance()
            pl = self.player
            if pl["stun"] > 0 and guard < 4 * len(self.players):
                pl["stun"] -= 1
                guard += 1
                left = pl["stun"]
                self._emit("stun_skip", f"💫 {pl['name']} 倒地／暈厥中，這回合無法行動"
                           + ("，還要再休息一回合。" if left else "，已重新站起來。"), player=pl["id"])
                self._anim.append({"type": "wake" if not left else "stay_down", "player": pl["id"]})
                if not left and pl["id"] in self.climb_on_wake:     # 站起來的這個回合被動往上爬（這回合仍無法行動）
                    self.climb_on_wake.discard(pl["id"])
                    if pl["position"] in VINES:
                        self._check_transport(pl)
                        self._pickup(pl)
                        self._arrive(pl)
                continue
            break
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
        for item_id in ITEMS:
            try:
                self._check_item(p, item_id, need_params=False)
                status[item_id] = {"usable": True, "reason": ""}
            except GameError as e:
                status[item_id] = {"usable": False, "reason": e.message}
        return status

    def _held_info(self, p):
        if not p["held"]:
            return None
        item = p["held"]
        info = dict(HIDDEN_ITEMS[item], item=item)
        is_turn = (self.phase == PHASE_ROLL and p["id"] == self.current)
        info["is_turn"] = is_turn
        info["cells"], info["targets"] = [], []
        if item == "portal":
            info["cells"] = self._portal_place_cells(p)
        elif item == "radish":
            info["targets"] = self._radish_targets(p)
        reason = ""
        if not is_turn:
            reason = "輪到這位玩家的行動階段（擲骰前）才能使用或丟棄。"
        else:
            try:
                self._held_problem(p, need_params=False)
            except GameError as e:
                reason = e.message
        info["can_use"] = (reason == "")
        info["can_discard"] = is_turn
        info["reason"] = reason
        return info

    def to_dict(self):
        pending = None
        if self.pending:
            e, pr, g = self.energy_after(self.player, self.pending["raw"])
            pending = dict(self.pending)
            pending["energy_preview"] = {"energy": e, "progress": pr, "gained": g}
            # 普通移動的落點預覽（含屏障阻擋與超過終點的折返；落在傳送入口時，預覽就在入口那一格）
            pending["preview_cell"] = self._resolve_move(self.player["position"], self.pending["movement"])[0]
        # 道具在「第 N 回合結束時」刷新，N 為 ITEM_REFRESH_INTERVAL 的倍數
        next_refresh_round = -(-self.round // ITEM_REFRESH_INTERVAL) * ITEM_REFRESH_INTERVAL
        pull_info = None
        if self.phase == PHASE_ROLL:
            h = self.hidden.get(self.player["position"])
            if h and h["revealed"] and not self.player["held"]:
                code, msg = self._pull_problem(self.player)
                pull_info = {"can": code is None, "reason": msg}
        players = []
        for p in self.players:
            d = dict(p, layer=get_layer(p["position"]), items=dict(p["items"]))
            d["held_info"] = self._held_info(p)
            players.append(d)
        return {
            "game_id": self.game_id,
            "version": self.version,
            "round": self.round,
            "phase": self.phase,
            "current_player": self.current,
            "winner": self.winner,
            "players": players,
            "item_cells": sorted(self.item_cells),
            "hidden_revealed": sorted(c for c, h in self.hidden.items() if h["revealed"]),   # 地下未現身者不外洩
            "portals": [{"cell": c, "owner": o} for c, o in sorted(self.portals.items())],
            "portal_options": self._portal_exit_cells(self.player) if self.phase == PHASE_PORTAL else None,
            "pull_info": pull_info,
            "barriers": [{"cell": c, "owner": o} for c, o in sorted(self.barriers.items())],
            "pending": pending,
            "item_status": self.item_status(),
            "next_refresh_round": next_refresh_round,
            "log": self.log[-300:],
        }
