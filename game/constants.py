"""遊戲常數。數值均取自原始 M.py（蛇梯棋），並將蛇→管道、梯子→藤蔓。"""

BOARD_SIZE = 40          # 共 40 格
LAYERS = 4               # 4 層
CELLS_PER_LAYER = 10     # 每層 10 格
ENERGY_STEP = 9          # 每累積 9 點骰子點數 = 1 點能量

# 道具刷新間隔：依「遊戲規則」文件為每 3 回合（原始 M.py 為每 4 回合，
# 差異已記錄於 README / PROGRESS）。只要改這個常數即可調整。
ITEM_REFRESH_INTERVAL = 3

MIN_PLAYERS = 2
MAX_PLAYERS = 4

# 向下傳送的綠色管道（原始 M.py 的 snakes）：入口 -> 出口
PIPES = {18: 3, 34: 14, 38: 23}
# 向上傳送的藤蔓（原始 M.py 的 ladders）：入口 -> 出口
VINES = {5: 25, 8: 13, 29: 32}

# 「富貴險中求」生效時，骰點 -> 實際移動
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
        "name": "富貴險中求", "cost": 1, "initial": 0, "pickup": True,
        "needs": None,
        "desc": "下一次擲骰的 1~6 點改為移動 -9、-6、-3、+3、+6、+9 格。",
    },
    "sigh_wall": {
        "name": "嘆息之壁", "cost": 2, "initial": 0, "pickup": True,
        "needs": None,
        "desc": "在身後一格放置屏障，阻擋任何玩家越過，直到你下次擲骰。",
    },
    "swap": {
        "name": "奪捨", "cost": 3, "initial": 0, "pickup": True,
        "needs": "target",
        "desc": "撤回本次移動，與指定玩家交換位置。",
    },
}
ITEM_IDS = list(ITEMS.keys())
PICKUP_ITEM_IDS = [i for i, d in ITEMS.items() if d["pickup"]]

# 四種角色原型（外觀為原創像素角色，僅作為棋子，不影響規則）
CHARACTERS = {
    "red":    {"name": "赤帽冒險家", "color": "#e8392d", "tag": "紅色・均衡型"},
    "green":  {"name": "翠帽冒險家", "color": "#2fb84a", "tag": "綠色・敏捷型"},
    "pink":   {"name": "粉紅公主",   "color": "#f46fae", "tag": "粉色・公主型"},
    "yellow": {"name": "小小礦工",   "color": "#f5c518", "tag": "黃色・小型冒險家"},
}
