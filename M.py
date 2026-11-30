import random


# ============================================================
# 1. 遊戲基本設定
# ============================================================

PLAYER_SYMBOLS = ["🔴", "🔵", "🟢", "🟣"]

ITEM_COSTS = {
    "慢走": 1,
    "反悔": 1,
    "擊退": 2,
    "富貴險中求": 1,
    "嘆息之壁": 2,
    "奪捨": 3
}

ITEM_NAMES = list(ITEM_COSTS.keys())

SPECIAL_ITEMS = [
    "富貴險中求",
    "嘆息之壁",
    "奪捨"
]


# ============================================================
# 2. 建立地圖與蛇梯
# ============================================================

def create_map():
    board = [
        ["🟨", "🟫", "3️⃣", "🟫", "🟫", "🟫", "2️⃣", "🟫", "6️⃣", "🟫"],
        ["🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🔺"],
        ["🟫", "🟫", "3️⃣", "🟫", "4️⃣", "🟫", "🟫", "🟫", "6️⃣", "🟫"],
        ["🔺", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩"],
        ["🟫", "🟫", "1️⃣", "🟫", "🟫", "🟫", "2️⃣", "5️⃣", "🟫", "🟫"],
        ["🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🟩", "🔺"],
        ["🟨", "🟫", "1️⃣", "🟫", "4️⃣", "🟫", "🟫", "5️⃣", "🟫", "🟫"]
    ]

    return board


def create_transports():
    snakes = {
        18: 3,
        34: 14,
        38: 23
    }

    ladders = {
        5: 25,
        8: 13,
        29: 32
    }

    return snakes, ladders


# ============================================================
# 3. 建立玩家
# ============================================================

def create_players():
    players = []

    while True:
        try:
            count = int(input("請輸入玩家人數（2～4人）："))

            if 2 <= count <= 4:
                break

            print("請輸入 2～4 之間的數字。")

        except ValueError:
            print("請輸入有效的數字。")

    for i in range(count):
        player = {
            "name": f"玩家{i + 1}",
            "symbol": PLAYER_SYMBOLS[i],
            "position": 1,

            # 能量
            "energy": 0,
            "energy_progress": 0,

            # 初始道具
            "items": {
                "慢走": 1,
                "反悔": 1,
                "擊退": 1
            },

            # 下一次骰子的效果
            "next_roll_modifier": False,
            "placed_barriers": set()
        }

        players.append(player)

    return players


# ============================================================
# 4. 格子與座標轉換
# ============================================================

def get_position(cell_number):
    """
    將格子編號轉換成地圖座標。
    """

    if not 1 <= cell_number <= 40:
        return None

    layer = (cell_number - 1) // 10
    number_in_layer = (cell_number - 1) % 10

    row = 6 - layer * 2

    if layer % 2 == 0:
        col = number_in_layer
    else:
        col = 9 - number_in_layer

    return row, col


def get_cell_number(row, col):
    """
    將地圖座標轉換成格子編號。
    """

    if row not in [0, 2, 4, 6]:
        return None

    if not 0 <= col <= 9:
        return None

    layer = (6 - row) // 2

    if layer % 2 == 0:
        number_in_layer = col
    else:
        number_in_layer = 9 - col

    return layer * 10 + number_in_layer + 1


def get_layer(position):
    return (position - 1) // 10 + 1


# ============================================================
# 5. 顯示玩家與地圖
# ============================================================

def get_players_at_position(players, position):
    return [
        player for player in players
        if player["position"] == position
    ]


def display_players(players):
    print("\n========== 玩家狀態 ==========")

    for player in players:
        print(
            f'{player["symbol"]} {player["name"]}：'
            f'第 {player["position"]} 格'
        )

        print(
            f'   能量：{player["energy"]} '
            f'（進度 {player["energy_progress"]}/9）'
        )

        print("   道具：")

        for item, amount in player["items"].items():
            if amount > 0:
                print(f"   - {item}：{amount} 個")

    print("==============================\n")


def display_map(board, players, item_cells, barrier_cells):

    print("\n========== 遊戲地圖 ==========\n")

    for row in range(7):

        line = []

        for col in range(10):

            cell_number = get_cell_number(row, col)

            # 空氣與樓梯不屬於格子
            if cell_number is None:
                line.append(board[row][col])
                continue

            # 玩家位置
            players_here = get_players_at_position(
                players,
                cell_number
            )

            if len(players_here) == 1:
                line.append(players_here[0]["symbol"])
                continue

            elif len(players_here) > 1:
                line.append("👥")
                continue

            # 屏障
            if cell_number in barrier_cells:
                line.append("🚫")
                continue

            # 道具
            if cell_number in item_cells:
                line.append("❔")
                continue

            line.append(board[row][col])

        print("  ".join(line))

    print("\n==============================\n")


# ============================================================
# 6. 骰子與能量
# ============================================================
def roll_dice():
    result = random.randint(1, 6)

    print(f"\n🎲 擲出 {result} 點！")

    return result


def gain_energy(player, dice_value):
    """
    每累積 9 點骰子點數，獲得 1 點能量。
    超過 9 點的部分保留。
    """

    player["energy_progress"] += dice_value

    while player["energy_progress"] >= 9:
        player["energy_progress"] -= 9
        player["energy"] += 1

        print(f'⚡ {player["name"]} 獲得 1 點能量！')


# ============================================================
# 7. 道具庫存與選單
# ============================================================

def get_item_cost(item_name):
    return ITEM_COSTS.get(item_name, 0)


def get_item_list(player):
    return [
        item
        for item, amount in player["items"].items()
        if amount > 0
    ]


def display_item_menu(player):

    print("\n========== 道具選單 ==========")

    print(
        f'目前能量：{player["energy"]} '
        f'（進度 {player["energy_progress"]}/9）'
    )

    available_items = get_item_list(player)

    if not available_items:
        print("目前沒有可使用的道具。")
        print("直接按 Enter 跳過。")
        return

    for i, item in enumerate(available_items, 1):

        cost = get_item_cost(item)
        amount = player["items"][item]

        print(
            f"{i}. {item} "
            f"（持有 {amount} 個，消耗 {cost} 能量）"
        )

    print("\n直接按 Enter 即可跳過。")


def choose_item(player):

    while True:

        display_item_menu(player)

        available_items = get_item_list(player)

        if not available_items:
            input("\n按 Enter 繼續...")
            return None

        choice = input("\n請輸入道具編號：").strip()

        if choice == "":
            return None

        try:
            number = int(choice)

            if 1 <= number <= len(available_items):
                return available_items[number - 1]

            print("無效的道具編號。")

        except ValueError:
            print("請輸入數字，或直接按 Enter 跳過。")


def consume_item(player, item_name):

    if player["items"].get(item_name, 0) <= 0:
        return False

    player["items"][item_name] -= 1

    return True


# ============================================================
# 8. 玩家移動
# ============================================================

def move_player(player, steps, barrier_cells):

    old_position = player["position"]
    target_position = max(1, min(40, old_position + steps))

    # 正向移動：不能越過屏障
    if target_position > old_position:

        for barrier in sorted(barrier_cells):

            if old_position < barrier <= target_position:
                target_position = barrier - 1

                print(
                    f"🚫 前方第 {barrier} 格有屏障！"
                    f"只能停在第 {target_position} 格。"
                )

                break

    # 反向移動：不能越過屏障
    elif target_position < old_position:

        for barrier in sorted(barrier_cells, reverse=True):

            if target_position <= barrier < old_position:
                target_position = barrier + 1

                print(
                    f"🚫 後方第 {barrier} 格有屏障！"
                    f"只能停在第 {target_position} 格。"
                )

                break

    player["position"] = target_position

    print(
        f'{player["name"]}：'
        f'第 {old_position} 格 → 第 {target_position} 格'
    )


# ============================================================
# 9. 蛇與梯子的傳送
# ============================================================

def check_transport(player, snakes, ladders):

    position = player["position"]

    if position in snakes:

        destination = snakes[position]

        print(
            f"🐍 遭遇蛇！"
            f"第 {position} 格 → 第 {destination} 格"
        )

        player["position"] = destination

    elif position in ladders:

        destination = ladders[position]

        print(
            f"🪜 爬上梯子！"
            f"第 {position} 格 → 第 {destination} 格"
        )

        player["position"] = destination


def check_winner(player):
    return player["position"] >= 40


# ============================================================
# 10. 慢走
# ============================================================

def use_slow_walk(player):

    print("\n🚶 慢走：選擇移動方向")

    print("1. 前進 1 格")
    print("2. 後退 1 格")

    while True:

        choice = input("請輸入選項：").strip()

        if choice == "1":
            return 1

        elif choice == "2":
            return -1

        print("請輸入 1 或 2。")


# ============================================================
# 11. 反悔
# ============================================================

def use_regret():
    """
    反悔會在 take_turn() 中處理。
    """

    print("\n↩️ 發動反悔！重新擲骰。")


# ============================================================
# 12. 擊退
# ============================================================

def use_knockback(player, players, snakes, ladders, barrier_cells):

    targets = [
        other
        for other in players
        if other != player
    ]

    if not targets:
        return False

    print("\n💥 請選擇要擊退的玩家：")

    for i, target in enumerate(targets, 1):

        print(
            f"{i}. {target['symbol']} {target['name']} "
            f"（第 {target['position']} 格）"
        )

    while True:

        choice = input("請輸入玩家編號：").strip()

        try:
            number = int(choice)

            if 1 <= number <= len(targets):
                target = targets[number - 1]

                print(
                    f'💥 {target["name"]} 被擊退 2 格！'
                )

                move_player(target, -2, barrier_cells)

                check_transport(target, snakes, ladders)

                return True

            print("無效的編號。")

        except ValueError:
            print("請輸入數字。")


# ============================================================
# 13. 富貴險中求
# ============================================================

def use_rich_risk(player):

    player["next_roll_modifier"] = True

    print(
        "\n🎲 富貴險中求已發動！"
        "\n下一次擲骰將改變移動距離。"
    )

    return True


def apply_rich_risk(player, roll):

    if not player["next_roll_modifier"]:
        return roll

    player["next_roll_modifier"] = False

    movement = {
        1: -9,
        2: -6,
        3: -3,
        4: 3,
        5: 6,
        6: 9
    }

    result = movement[roll]

    print(
        f"\n🎲 富貴險中求生效！"
        f"\n原始骰子：{roll}"
        f"\n實際移動：{result:+d} 格"
    )

    return result


# ============================================================
# 14. 嘆息之壁
# ============================================================

def use_sigh_wall(
    player,
    players,
    snakes,
    ladders,
    item_cells,
    barrier_cells
):

    current_position = player["position"]
    barrier_position = current_position - 1

    # 身後沒有格子
    if barrier_position < 1:
        print("❌ 身後沒有可放置屏障的格子。")
        return False

    # 起點與終點不可放置
    if barrier_position == 1 or barrier_position == 40:
        print("❌ 起點或終點不能放置屏障。")
        return False

    # 收集所有蛇梯傳送點
    transport_cells = set()

    for start, end in snakes.items():
        transport_cells.add(start)
        transport_cells.add(end)

    for start, end in ladders.items():
        transport_cells.add(start)
        transport_cells.add(end)

    # 傳送點不可放置
    if barrier_position in transport_cells:
        print(
            f"❌ 第 {barrier_position} 格是傳送點，不能放置屏障。"
        )
        return False

    # 道具格不可放置
    if barrier_position in item_cells:
        print(
            f"❌ 第 {barrier_position} 格有道具，不能放置屏障。"
        )
        return False

    # 已有屏障
    if barrier_position in barrier_cells:
        print(
            f"❌ 第 {barrier_position} 格已有屏障。"
        )
        return False

    # 玩家所在位置不可放置
    for other_player in players:
        if other_player["position"] == barrier_position:
            print(
                f"❌ 第 {barrier_position} 格有玩家，不能放置屏障。"
            )
            return False

    # 正式放置屏障
    barrier_cells.add(barrier_position)

    # 記錄屏障的擁有者
    player["placed_barriers"].add(barrier_position)

    print(
        f"🚫 屏障已放置於第 {barrier_position} 格！"
    )

    print(
        f"屏障將持續存在，直到 {player['name']} "
        "下一次輪到自己擲骰。"
    )

    return True


# ============================================================
# 15. 奪捨
# ============================================================

def use_swap(player, players):

    targets = [
        other
        for other in players
        if other != player
    ]

    if not targets:
        return False

    print("\n🔄 請選擇交換位置的玩家：")

    for i, target in enumerate(targets, 1):

        print(
            f"{i}. {target['symbol']} {target['name']} "
            f"（第 {target['position']} 格）"
        )

    while True:

        choice = input("請輸入玩家編號：").strip()

        try:
            number = int(choice)

            if 1 <= number <= len(targets):

                target = targets[number - 1]

                player["position"], target["position"] = (
                    target["position"],
                    player["position"]
                )

                print(
                    f"🔄 {player['name']} 與 "
                    f"{target['name']} 交換了位置！"
                )

                return True

            print("無效的編號。")

        except ValueError:
            print("請輸入數字。")


# ============================================================
# 16. 道具使用總控制
# ============================================================

def use_item(
    player,
    item_name,
    players,
    snakes,
    ladders,
    item_cells,
    barrier_cells
):
    """
    回傳：
    (是否成功, 是否取消原本骰子移動, 替代移動距離)
    """

    if item_name == "慢走":

        steps = use_slow_walk(player)

        return True, True, steps

    elif item_name == "擊退":

        success = use_knockback(
            player,
            players,
            snakes,
            ladders,
            barrier_cells
        )

        return success, False, None

    elif item_name == "富貴險中求":

        success = use_rich_risk(player)

        return success, False, None

    elif item_name == "嘆息之壁":

        success = use_sigh_wall(
            player,
            players,
            snakes,
            ladders,
            item_cells,
            barrier_cells
        )

        return success, False, None

    elif item_name == "奪捨":

        success = use_swap(player, players)

        return success, True, None

    return False, False, None


# ============================================================
# 17. 道具刷新
# ============================================================

def spawn_items(players, snakes, ladders):

    item_cells = set()

    # 收集所有蛇與梯子的起點、終點
    transport_cells = set()

    for start, end in snakes.items():
        transport_cells.add(start)
        transport_cells.add(end)

    for start, end in ladders.items():
        transport_cells.add(start)
        transport_cells.add(end)

    # 收集玩家所在位置
    occupied_cells = {
        player["position"]
        for player in players
    }

    # 每一層各刷新一個道具
    for layer in range(4):

        start = layer * 10 + 1
        end = layer * 10 + 10

        eligible_cells = []

        for cell in range(start, end + 1):

            # 排除玩家位置
            if cell in occupied_cells:
                continue

            # 排除所有傳送點
            if cell in transport_cells:
                continue

            # 排除起點與終點
            if cell == 1 or cell == 40:
                continue

            # 排除已有道具的位置
            if cell in item_cells:
                continue

            eligible_cells.append(cell)

        if eligible_cells:

            chosen_cell = random.choice(eligible_cells)

            item_cells.add(chosen_cell)

    print("\n❔ 道具刷新完成！")

    for cell in sorted(item_cells):
        print(f"第 {cell} 格出現道具。")

    return item_cells


# ============================================================
# 18. 撿取道具
# ============================================================

def pickup_item(player, item_cells):

    position = player["position"]

    if position not in item_cells:
        return

    item_cells.remove(position)

    item_name = random.choice(SPECIAL_ITEMS)

    player["items"][item_name] = (
        player["items"].get(item_name, 0) + 1
    )

    print(
        f"\n❔ {player['name']} 撿到了道具："
        f"「{item_name}」！"
    )


# ============================================================
# 19. 開發者工具
# ============================================================

def developer_tool(players):

    """
    輸入 + 時：
    - 跳過目前玩家的回合
    - 所有玩家獲得 10 點能量
    - 所有玩家各獲得六種道具 1 個
    """

    for player in players:

        player["energy"] += 10

        # 使用正常庫存格式，確保道具可以正常使用
        for item in ITEM_NAMES:

            player["items"][item] = (
                player["items"].get(item, 0) + 1
            )

    print("\n🛠️ 開發者模式啟動！")

    print("所有玩家獲得 10 點能量。")
    print("所有玩家獲得全套道具各 1 個。")

    display_players(players)

def developer_move(player):

    print("\n🛠️ 開發者位置修改模式")

    while True:

        command = input(
            "請輸入指定位置（1～40），輸入 q 取消："
        ).strip()

        if command.lower() == "q":
            print("已取消位置修改。")
            return False

        try:
            position = int(command)

            if 1 <= position <= 40:
                break

            print("❌ 請輸入 1～40 之間的數字。")

        except ValueError:
            print("❌ 請輸入有效的數字。")

    old_position = player["position"]

    player["position"] = position

    print(f"\n🛠️ {player['name']} 的位置已修改！")
    print(f"第 {old_position} 格 → 第 {position} 格")

    return True

# ============================================================
# 20. 擲骰前的輸入
# ============================================================

def wait_for_roll(player, players):

    while True:

        print(
            f'\n輪到 {player["symbol"]} {player["name"]}！'
        )

        print("按 Enter 擲骰")
        print("+：所有玩家獲得 10 點能量與全套道具")
        print("-：修改目前玩家的位置")

        command = input(">>> ").strip()

        if command == "+":
            developer_tool(players)

            print("目前玩家的回合已跳過。")
            return False

        elif command == "-":

            success = developer_move(player)

            if success:
                print("位置修改完成，目前玩家的回合已跳過。")

            # 無論修改成功或取消，都不進行正常擲骰
            return False

        elif command == "":
            return True

        print("無效輸入。")


# ============================================================
# 21. 玩家回合
# ============================================================

def take_turn(
    player,
    players,
    snakes,
    ladders,
    item_cells,
    barrier_cells
):

    # 開發者模式
    if not wait_for_roll(player, players):
        return False

    # 清除該玩家上一次放置的屏障
    clear_player_barriers(player, barrier_cells)

    # 第一次擲骰
    roll = roll_dice()

    # 選擇道具
    selected_item = choose_item(player)

    # 預設移動距離
    movement = apply_rich_risk(player, roll)

    cancel_movement = False

    # ==================================================
    # 反悔
    # ==================================================

    if selected_item == "反悔":

        cost = get_item_cost("反悔")

        if player["energy"] < cost:

            print("❌ 能量不足，無法使用反悔。")

        else:

            print("\n↩️ 發動反悔！")

            # 消耗道具與能量
            consume_item(player, "反悔")
            player["energy"] -= cost

            print("原始骰子已取消，重新擲骰！")

            # 重新擲骰
            roll = roll_dice()

            # 重新擲出的骰子才計算能量
            gain_energy(player, roll)

            # 重新計算移動距離
            movement = apply_rich_risk(player, roll)

    # ==================================================
    # 其他道具
    # ==================================================

    else:

        # 原始骰子計算能量
        gain_energy(player, roll)

        if selected_item is not None:

            cost = get_item_cost(selected_item)

            if player["energy"] < cost:

                print("❌ 能量不足，無法使用此道具。")

            else:

                success, cancel_movement, replacement_steps = use_item(
                    player,
                    selected_item,
                    players,
                    snakes,
                    ladders,
                    item_cells,
                    barrier_cells
                )

                if success:

                    # 成功使用才消耗
                    player["energy"] -= cost
                    consume_item(player, selected_item)

                    # 慢走或其他替代移動
                    if replacement_steps is not None:
                        movement = replacement_steps

                else:

                    print(
                        "道具使用失敗，沒有消耗道具或能量。"
                    )

    # ==================================================
    # 執行移動
    # ==================================================

    if not cancel_movement:

        # 正常骰子移動，或其他道具效果
        move_player(
            player,
            movement,
            barrier_cells
        )

    elif movement is not None:

        # 慢走：取消原本骰子移動，改用玩家選擇的距離
        move_player(
            player,
            movement,
            barrier_cells
        )

    # 蛇梯判定
    check_transport(
        player,
        snakes,
        ladders
    )

    # 撿取道具
    pickup_item(
        player,
        item_cells
    )

    # 顯示結果
    print(
        f'\n{player["name"]} 目前位於第 '
        f'{player["position"]} 格。'
    )

    print(
        f'剩餘能量：{player["energy"]} '
        f'（進度 {player["energy_progress"]}/9）'
    )

    # 勝利判定
    if check_winner(player):

        print(
            f"\n🏆 {player['name']} 抵達終點！"
        )

        return True

    return False


# ============================================================
# 22. 屏障清除
# ============================================================

def clear_player_barriers(player, barrier_cells):

    # 取得該玩家之前放置的所有屏障
    owned_barriers = player["placed_barriers"]

    if owned_barriers:

        print(
            f"\n🚫 {player['name']} 再次輪到自己！"
        )

        for position in owned_barriers:

            barrier_cells.discard(position)

            print(
                f"第 {position} 格的屏障已消失。"
            )

        # 清空該玩家的屏障紀錄
        owned_barriers.clear()


# ============================================================
# 23. 主遊戲流程
# ============================================================

def play_game(board, players, snakes, ladders):

    round_number = 1

    # 初始道具
    item_cells = spawn_items(
        players,
        snakes,
        ladders
    )

    # 屏障
    barrier_cells = set()

    while True:

        print("\n")
        print("=" * 40)
        print(f"             第 {round_number} 回合")
        print("=" * 40)

        for player in players:

            display_map(
                board,
                players,
                item_cells,
                barrier_cells
            )

            winner = take_turn(
                player,
                players,
                snakes,
                ladders,
                item_cells,
                barrier_cells
            )

            display_map(
                board,
                players,
                item_cells,
                barrier_cells
            )

            display_players(players)

            if winner:

                print("\n🎉 遊戲結束！")

                return

            input("按 Enter 讓下一位玩家行動...")

        # 所有玩家完成行動後，才算一回合結束
        print(f"\n第 {round_number} 回合結束！")

        # 每四回合刷新道具
        if round_number % 4 == 0:

            print("\n🔄 道具刷新！")

            item_cells = spawn_items(
                players,
                snakes,
                ladders
            )

        round_number += 1


# ============================================================
# 24. 主程式
# ============================================================

def main():

    print("================================")
    print("       🐍 蛇梯棋遊戲 🪜")
    print("================================")

    board = create_map()

    snakes, ladders = create_transports()

    players = create_players()

    play_game(
        board,
        players,
        snakes,
        ladders
    )


# ============================================================
# 25. 執行遊戲
# ============================================================

if __name__ == "__main__":
    main()