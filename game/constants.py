"""遊戲常數。數值均取自原始 M.py（蛇梯棋），並將蛇→管道、梯子→藤蔓。"""

BOARD_SIZE = 40          # 共 40 格
LAYERS = 4               # 4 層
CELLS_PER_LAYER = 10     # 每層 10 格
ENERGY_STEP = 9          # 每累積 9 點骰子點數 = 1 點能量

# ？方塊與隱藏道具的刷新間隔：每 4 回合結束時（與原始 M.py 相同）
ITEM_REFRESH_INTERVAL = 4
ITEM_BLOCK_COUNT = 6      # 場上同時有 6 個？方塊（每層至少 1 個）
HIDDEN_COUNT = 2          # 地圖上同時有 2 個隱藏道具的觸發點
PULL_COST = 1             # 拔起隱藏道具需要 1 點能量（並消耗一回合）
PORTAL_EXIT_MAX_CELL = 30 # 傳送門出口只能選 2～30（不含起點、31～40 與傳送點／？方塊）

MIN_PLAYERS = 2
MAX_PLAYERS = 4

# 向下傳送的綠色管道（原始 M.py 的 snakes）：入口 -> 出口
PIPES = {18: 3, 34: 14, 38: 23}
# 向上傳送的藤蔓（原始 M.py 的 ladders）：入口 -> 出口
VINES = {5: 25, 8: 13, 29: 32}

# 「幸運骰子」生效時，骰點 -> 實際移動
RICH_RISK_MOVEMENT = {1: -9, 2: -6, 3: -3, 4: 3, 5: 6, 6: 9}

# 六種道具（id 為 API 使用的穩定識別字）
ITEMS = {
    "slow_walk": {
        "name": "慢走", "cost": 1, "initial": 1, "pickup": False,
        "needs": "direction",
        "desc": "撤回本次移動，改為自選前進或後退 1 步。",
    },
    "regret": {
        "name": "反悔", "cost": 1, "initial": 1, "pickup": False,
        "needs": None,
        "desc": "重新擲骰一次（原本擲出的點數不計入能量條）。",
    },
    "knockback": {
        "name": "擊退", "cost": 2, "initial": 1, "pickup": False,
        "needs": "target",
        "desc": "指定一名對手立即後退 2 格。",
    },
    "rich_risk": {
        "name": "幸運骰子", "cost": 1, "initial": 0, "pickup": True,
        "needs": None,
        "desc": "下一次擲骰的 1~6 點改為移動 -9、-6、-3、+3、+6、+9 格。",
    },
    "sigh_wall": {
        "name": "咚咚", "cost": 2, "initial": 0, "pickup": True,
        "needs": None,
        "desc": "在身後一格砸下「咚咚」（大笨石）當屏障，阻擋任何玩家越過，直到你下次擲骰。可放在藤蔓的起點或終點讓藤蔓無法使用，"
                "也可放在？方塊、已長出的草或閒置的門上把它們砸爛；管道的入口與終點不能放。",
    },
    "swap": {
        "name": "大風吹", "cost": 3, "initial": 0, "pickup": True,
        "needs": "target",
        "desc": "撤回本次移動，與指定玩家交換位置。",
    },
}
ITEM_IDS = list(ITEMS.keys())
# 場上的？方塊可以抽到全部六種道具（含三種初始道具）
PICKUP_ITEM_IDS = list(ITEM_IDS)

# 隱藏道具（夢工廠式）：地圖上有 2 個看不見的「觸發點」，踩到任一個就長出草（持續到被拔起），另一個立刻失效；
# 草被拔起後，2 個觸發點重新隨機生成。拔起需 1 能量與一回合，拔起後舉在頭上。
HIDDEN_ITEMS = {
    "pow": {"name": "POW", "desc": "往前砸下 POW 方塊：包括自己在內的所有玩家掉到正下方的格子（最下層不變），"
            "除自己以外的玩家倒地，暫停行動一回合。使用後仍可擲骰。"},
    "portal": {"name": "傳送門", "desc": "把藥水丟到自己所在樓層的一格，變出你的顏色（紅／綠／粉／黃）的門；每人同時只能有一扇，"
               "會一直閒置到你自己抵達才使用。抵達自己的門時，可自選 2～30 格內的任一格（含管道／藤蔓終點與別人的門；"
               "不含入口與？方塊）當出口；用過後你的門與被當成出口的那扇門消失，其他門不受影響。使用後仍可擲骰。"},
    "radish": {"name": "大蘿蔔", "desc": "把大蘿蔔拋向同一層的任一玩家：對方後退 2 格並暈厥，暫停行動兩回合。"
               "使用後仍可擲骰。"},
}
HIDDEN_IDS = list(HIDDEN_ITEMS.keys())

# 四種角色原型（外觀為原創像素角色，僅作為棋子，不影響規則）
CHARACTERS = {
    "red":    {"name": "赤帽冒險家", "color": "#e8392d", "tag": "紅色・均衡型"},
    "green":  {"name": "翠帽冒險家", "color": "#2fb84a", "tag": "綠色・敏捷型"},
    "pink":   {"name": "粉紅公主",   "color": "#f46fae", "tag": "粉色・公主型"},
    "yellow": {"name": "小小礦工",   "color": "#f5c518", "tag": "黃色・小型冒險家"},
}

# ---- V1.3：傳送點的「入口」與「終點」要分開看 ----
PIPE_ENTRANCES = set(PIPES)                     # 18, 34, 38
VINE_ENTRANCES = set(VINES)                     # 5, 8, 29（藤蔓起點）
ENTRANCE_CELLS = PIPE_ENTRANCES | VINE_ENTRANCES
EXIT_CELLS = set(PIPES.values()) | set(VINES.values())     # 3, 14, 23, 25, 13, 32
RADISH_STUN_TURNS = 2                           # 大蘿蔔：暈厥兩回合
POW_STUN_TURNS = 1                              # POW：倒地一回合

PIPE_EXITS = set(PIPES.values())                # 3, 14, 23（管道終點）
VINE_EXITS = set(VINES.values())                # 25, 13, 32（藤蔓終點）
DOOR_COLOR_NAME = {"red": "紅", "green": "綠", "pink": "粉紅", "yellow": "黃"}   # 傳送門顏色＝玩家角色顏色
CHEAT_ITEM_COUNT = 5                            # 開發者指令：每種道具各 +5
CHEAT_ENERGY = 20                               # 開發者指令：+20 能量
