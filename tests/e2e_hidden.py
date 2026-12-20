"""V1.4：隱藏道具、傳送門、咚咚新規則、走過頭、彩蛋指令、暈厥與背景的端到端測試。
執行：python tests/e2e_hidden.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS


def cam_seq(page, fn):
    C.start_sampling(page, "JSON.stringify(window.__escape.camInfo())", step=35)
    fn()
    infos = [x for x in C.stop_sampling(page) if x]
    seq = []
    for x in infos:
        if not seq or seq[-1] != x:
            seq.append(x)
    return seq


def held_scene(page, held, n=3, cur=0, dice=(), energy=0, **pos):
    g = C.new_game_via_ui(page, n)
    C.prep(g, dice=list(dice), cur=cur, **pos)
    g.players[cur]["held"] = held
    g.players[cur]["energy"] = energy
    C.reload_state(page)
    return g


def click_held(page, pid):
    page.click(f".piece[data-player='{pid}'] .held", force=True)
    page.wait_for_selector("#prompt-ui:not([hidden])")
    C.wait_idle(page)


def prompt_btn(page, act):
    page.click(f"#prompt-ui .p-btn[data-act='{act}']", force=True)


def suite(page):
    # ---------- A. 地上的草：點擊 → ○✕ 詢問（鏡頭 3 鎖定草）→ 取消回 2 / 拔起 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, p0=12)
    g.hidden = {12: {"type": "radish", "revealed": True}}
    g.players[0]["energy"] = 1
    C.reload_state(page)
    page.click(".token.sprout[data-cell='12']", force=True); C.wait_idle(page)
    info = page.evaluate("window.__escape.camInfo()")
    txt = page.inner_text("#prompt-ui")
    check("點擊地上的草：跳出詢問是否拔起，並以圈圈（○）與叉叉（✕）按鈕詢問", C.shown(page, "#prompt-ui") and "拔起來" in txt
          and page.locator("#prompt-ui .p-btn.yes").inner_text() == "○" and page.locator("#prompt-ui .p-btn.no").inner_text() == "✕", txt)
    check("詢問時鏡頭 3 鎖定在草上", C.cam(page) == "focus" and info.get("cell") == 12 and info.get("cell") == 12)
    check("詢問時隱藏骰子與能量條", not C.shown(page, "#dice-ui") and not C.shown(page, "#energy-ui"))
    page.screenshot(path=f"{SHOTS}/h1_pull_prompt.png")
    prompt_btn(page, "no"); C.wait_idle(page)
    check("取消拔草：鏡頭回到 2，骰子回來，草還在", C.cam(page) == "follow" and C.shown(page, "#dice-ui") and not C.shown(page, "#prompt-ui") and page.locator(".token.sprout").count() == 1 and g.players[0]["energy"] == 1)
    page.click(".token.sprout[data-cell='12']", force=True); C.wait_idle(page)
    prompt_btn(page, "yes"); C.wait_idle(page)
    check("按○：花 1 能量拔起、道具舉在頭上、用掉本回合（進入回合結果全圖）",
          g.players[0]["energy"] == 0 and g.players[0]["held"] == "radish" and g.phase == "turn_end" and page.locator(".piece[data-player='0'] .held").count() == 1 and C.cam(page) == "wide")
    # 站不到草上 / 能量不足
    g = C.new_game_via_ui(page, 3)
    C.prep(g, p0=10)
    g.hidden = {12: {"type": "pow", "revealed": True}}
    g.players[0]["energy"] = 1
    C.reload_state(page)
    page.click(".token.sprout[data-cell='12']", force=True)
    check("沒有站在草上不能拔，並提示", "站在草上" in C.toast_text(page) and not C.shown(page, "#prompt-ui"), C.toast_text(page))
    g = C.new_game_via_ui(page, 3)
    C.prep(g, p0=12)
    g.hidden = {12: {"type": "pow", "revealed": True}}
    C.reload_state(page)
    page.click(".token.sprout[data-cell='12']", force=True)
    check("能量不足不能拔，並提示", "能量不足" in C.toast_text(page) and not C.shown(page, "#prompt-ui"), C.toast_text(page))

    # ---------- A2. 抵達目的地：鏡頭 2 停留，再切全圖預覽 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[3], p0=1)
    C.reload_state(page)
    C.roll(page)
    seq = cam_seq(page, lambda: (page.click("#btn-move", force=True), C.wait_idle(page)))
    kinds = ["wide" if '"wide"' in x else "follow" for x in seq]
    check("移動結束：抵達目的地時鏡頭 2，之後切換為全圖預覽 1（不是一停就切）", kinds[0] == "follow" and kinds[-1] == "wide" and kinds.count("follow") >= 1, kinds)

    # ---------- A3. 大蘿蔔：選目標（鏡頭 1）→ 空中（3）→ 砸中（2，切到被砸中的對象）→ 切回當前玩家（2） ----------
    g = held_scene(page, "radish", p0=20, p1=15, p2=25, dice=[1, 1, 1, 1])
    click_held(page, 0)
    prompt_btn(page, "yes"); C.wait_idle(page)
    tg = sorted(page.evaluate("[...document.querySelectorAll('.piece.targetable')].map(e => +e.dataset.player)"))
    check("大蘿蔔：指定目標時鏡頭 1（全圖），高亮同一層的玩家", C.cam(page) == "wide" and tg == [1], tg)
    C.click_blank(page); C.wait_idle(page)
    check("大蘿蔔：點有效位置以外 → 取消，回到擲骰前（鏡頭 2）", C.cam(page) == "follow" and g.players[0]["held"] == "radish" and page.locator(".piece.targetable").count() == 0)
    click_held(page, 0)
    prompt_btn(page, "yes"); C.wait_idle(page)
    seq = cam_seq(page, lambda: (page.click(".piece.targetable[data-player='1']", force=True), C.wait_idle(page)))
    kinds = []
    for x in seq:
        k = "air" if '"el":true' in x else ("p" + x.split('"pid":')[1].split("}")[0].split(",")[0] if '"pid"' in x and "follow" in x else "other")
        if not kinds or kinds[-1] != k:
            kinds.append(k)
    check("蘿蔔飛行時鏡頭 3 鎖定；砸中時切到被砸中的對象（2）；然後切回當前玩家（2）", "air" in kinds and "p1" in kinds and kinds.index("air") < kinds.index("p1") and "p0" in kinds[kinds.index("p1"):], kinds)
    check("大蘿蔔：目標後退 2 格（15→13）並暈厥兩回合", g.players[1]["position"] == 13 and g.players[1]["stun"] == 2 and page.locator(".piece[data-player='1'].lying").count() == 1)
    check("大蘿蔔使用完畢：回到擲骰階段（鏡頭 2），依然可以擲骰", g.phase == "await_roll" and C.cam(page) == "follow" and C.shown(page, "#dice-ui"))
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    check("用完大蘿蔔之後可以正常擲骰移動（20→21）", g.players[0]["position"] == 21)

    # ---------- B. 頭上的隱藏道具：緊貼頭頂、骰子在上方留間隔、點擊詢問 ----------
    g = held_scene(page, "radish", p0=20, p1=15, p2=25)
    pr = C.center(page, ".piece[data-player='0'] .sprite")
    hr = C.center(page, ".piece[data-player='0'] .held")
    dr = C.center(page, "#dice-ui")
    check("隱藏道具直接舉在頭頂、緊貼角色頭頂", abs(hr[0] - pr[0]) < 6 and hr[5] <= pr[3] + 8 and hr[5] >= pr[3] - 22, (hr, pr))
    check("骰子在隱藏道具更上方，兩者之間留有間隔", dr[5] < hr[3] - 6, (dr, hr))
    page.screenshot(path=f"{SHOTS}/h2_held.png")
    click_held(page, 0)
    txt = page.inner_text("#prompt-ui")
    check("點擊頭上的隱藏道具：詢問是否使用（○ 使用 / 🗑 丟棄 / ✕ 取消）", "大蘿蔔" in txt and page.locator("#prompt-ui .p-btn").count() == 3)
    prompt_btn(page, "no"); C.wait_idle(page)
    check("取消後回到擲骰前（鏡頭 2、骰子在）", C.cam(page) == "follow" and C.shown(page, "#dice-ui") and g.players[0]["held"] == "radish")
    # 丟棄
    click_held(page, 0)
    prompt_btn(page, "drop"); C.wait_idle(page)
    check("丟棄：道具往下拋棄，不消耗回合，仍可擲骰", g.players[0]["held"] is None and g.phase == "await_roll" and page.locator(".piece[data-player='0'] .held").count() == 0 and C.shown(page, "#dice-ui"))

    # POW：直接使用（不用選目標）、鏡頭 1、使用後仍可擲骰
    g = held_scene(page, "pow", p0=27, p1=4, p2=37, dice=[2])
    click_held(page, 0)
    seq = cam_seq(page, lambda: (prompt_btn(page, "yes"), C.wait_idle(page)))
    check("POW：同意後立即使用（沒有選目標環節），鏡頭 1（全圖）", any('"wide"' in x for x in seq) and not page.locator(".cell-target, .piece.targetable").count(), seq[:3])
    check("POW：全體掉到正下方（27→14、37→24，最下層不變）並讓其他人倒地", [g.players[i]["position"] for i in range(3)] == [14, 4, 24] and page.locator(".piece.lying").count() == 2)
    check("POW 使用完畢：回到擲骰階段（鏡頭 2），此時依然可以擲骰移動", g.phase == "await_roll" and C.cam(page) == "follow" and C.shown(page, "#dice-ui"))
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    check("POW 之後可以正常擲骰並移動（14→16）", g.players[0]["position"] == 16 and g.phase == "turn_end")

    # 傳送門：選位置（鏡頭 1）→ 藥水飛行／生成門（鏡頭 3）→ 回到擲骰（鏡頭 2）
    g = held_scene(page, "portal", p0=10, p1=7, p2=30, dice=[1])
    g.item_cells = {9}
    C.reload_state(page)
    click_held(page, 0)
    prompt_btn(page, "yes"); C.wait_idle(page)
    cells = sorted(page.evaluate("[...document.querySelectorAll('.cell-target')].map(e => +e.dataset.cell)"))
    check("傳送門：指定紅門位置時鏡頭 1（全圖），高亮自己這層可放置的格子（含管道終點 3）", C.cam(page) == "wide" and cells == [2, 3, 4, 6], cells)
    C.click_blank(page); C.wait_idle(page)
    check("傳送門：點有效位置以外 → 取消，回到擲骰前（鏡頭 2），道具還在", C.cam(page) == "follow" and g.players[0]["held"] == "portal" and page.locator(".cell-target").count() == 0)
    click_held(page, 0)
    prompt_btn(page, "yes"); C.wait_idle(page)
    seq = cam_seq(page, lambda: (page.click(".cell-target[data-cell='6']", force=True), C.wait_idle(page)))
    check("傳送門：藥水在空中時鏡頭 3 鎖定；藥水生成門時鏡頭 3 鎖定在門上；最後回到 2",
          any('"el":true' in x for x in seq) and any('"cell":6' in x and "focus" in x for x in seq) and '"pid":0' in seq[-1] and "follow" in seq[-1], seq)
    d = page.evaluate("(() => { const e = document.querySelector('.token.door[data-cell=\"6\"]'); return e ? [e.dataset.color, e.dataset.owner] : null; })()")
    check("傳送門：生成的門顏色對應該玩家的角色（玩家1＝赤帽＝紅門）", d == ["red", "0"], d)
    check("傳送門使用完畢：回到擲骰階段（可以繼續擲骰）", g.phase == "await_roll" and g.portals == {6: 0} and C.shown(page, "#dice-ui"))
    page.screenshot(path=f"{SHOTS}/h3_door_red.png")

    # 四種顏色的門：紅綠粉黃，每人一扇
    g = C.new_game_via_ui(page, 4)
    C.prep(g, p0=2, p1=3, p2=4, p3=6)
    g.portals = {7: 0, 9: 1, 12: 2, 14: 3}
    C.reload_state(page)
    colors = page.evaluate("[...document.querySelectorAll('.token.door')].map(e => [+e.dataset.cell, e.dataset.color, +e.dataset.owner])")
    colors.sort()
    check("四名玩家的門分別為紅、綠、粉、黃", colors == [[7, "red", 0], [9, "green", 1], [12, "pink", 2], [14, "yellow", 3]], colors)
    srcs = page.evaluate("[...document.querySelectorAll('.token.door img')].map(e => e.src.length)")
    check("四扇門使用不同的貼圖", len(set(srcs)) == 4, srcs)
    page.screenshot(path=f"{SHOTS}/h4_four_doors.png")

    # 只有本人觸發；選別人的門當出口，自己的門與被使用的門消失、其餘不受影響
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[2], p0=4, p1=15, p2=30)
    g.portals = {6: 0, 22: 1, 12: 2}
    g.hidden = {18 + 6: {"type": "pow", "revealed": True}}
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-move", force=True)
    page.wait_for_function("window.__escape.S.state.phase === 'await_portal'", timeout=20000)
    C.wait_idle(page)
    got = sorted(page.evaluate("[...document.querySelectorAll('.cell-target')].map(e => +e.dataset.cell)"))
    check("抵達自己的門：進入選擇出口（鏡頭 1），可選別人的門（22、12），不含自己的門（6）", C.cam(page) == "wide" and 22 in got and 12 in got and 6 not in got and got == sorted(g.to_dict()["portal_options"]), got)
    check("選擇出口時：全地圖可選 2～30 格、不含 31～40", max(got) <= 30 and min(got) >= 2)
    page.screenshot(path=f"{SHOTS}/h5_portal_exit.png")
    seq = cam_seq(page, lambda: (page.click(".cell-target[data-cell='22']", force=True), C.wait_idle(page)))
    check("進入與離開傳送門時鏡頭 1（全圖）；之後抵達目的地鏡頭 2，再切回全圖預覽", '"wide"' in seq[0] and "follow" in seq[1] and '"wide"' in seq[-1], seq[:4])
    page.wait_for_timeout(1000)                      # 門有 0.7 秒的淡出動畫
    left = sorted(page.evaluate("[...document.querySelectorAll('.token.door')].map(e => +e.dataset.cell)"))
    check("從別人的門走出來：自己的門與被使用的那扇門都消失，其餘的門不受影響", g.players[0]["position"] == 22 and left == [12] and g.portals == {12: 2}, left)
    # 他人走到門上不會觸發
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[2], cur=1, p0=1, p1=4, p2=30)
    g.portals = {6: 0}
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    check("別人的門：其他玩家走到門上什麼都不會發生，門繼續閒置", g.phase == "turn_end" and g.portals == {6: 0} and page.locator(".token.door[data-cell='6']").count() == 1)

    # 咚咚砸爛閒置的門
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[1], p0=10, p1=30, p2=30)
    g.portals = {9: 1, 22: 2}
    g.players[0]["energy"] = 2
    g.players[0]["items"]["sigh_wall"] = 1
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='sigh_wall']", force=True); C.wait_idle(page)
    check("咚咚預覽在閒置的門上時，提示會把門砸爛", "門砸爛" in page.inner_text("#hint-text"), page.inner_text("#hint-text"))
    page.click(".pl-btn.ok", force=True); C.wait_idle(page)
    check("咚咚砸爛閒置的門（只有那扇消失）", g.portals == {22: 2} and page.locator(".token.door[data-cell='9']").count() == 0 and page.locator(".token.door[data-cell='22']").count() == 1)

    # ---------- C. 咚咚的放置規則（V1.4）----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[1], p0=26)
    g.players[0]["energy"] = 2
    g.players[0]["items"]["sigh_wall"] = 1
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='sigh_wall']", force=True); C.wait_idle(page)
    check("咚咚可預覽放置於藤蔓終點（第 25 格），並提示藤蔓將無法使用", C.cam(page) == "focus" and page.locator(".placement[data-cell='25'] .ghost").count() == 1 and "藤蔓會因此無法使用" in page.inner_text("#hint-text"), page.inner_text("#hint-text"))
    page.click(".pl-btn.ok", force=True); C.wait_idle(page)
    check("咚咚放在藤蔓終點", g.barriers == {25: 0})
    C.click_blank(page); C.wait_idle(page)
    g.rng.dice = [4]
    g.players[1]["position"] = 1
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    check("藤蔓終點有咚咚：玩家抵達藤蔓起點只會停在該格，無法往上爬", g.players[1]["position"] == 5 and piece_cell(page, 1) == 5 and "堵住" in page.inner_text("#log"))
    page.screenshot(path=f"{SHOTS}/h6_vine_sealed.png")
    # 管道終點即使有？方塊也不能放
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[1], p0=4)
    g.item_cells = {3}
    g.players[0]["energy"] = 2
    g.players[0]["items"]["sigh_wall"] = 1
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    slot_cls = page.evaluate("document.querySelector('.wheel-slot[data-item=\"sigh_wall\"]').className + '|' + document.querySelector('.wheel-slot[data-item=\"sigh_wall\"]').title")
    page.click(".wheel-slot[data-item='sigh_wall']", force=True)
    check("管道終點（第 3 格）上即使有？方塊，也不能放置咚咚", "unusable" in slot_cls and "管道" in C.toast_text(page) and page.locator(".placement").count() == 0 and g.barriers == {}, (slot_cls, C.toast_text(page)))

    # ---------- D. 走過頭：從地圖最左側掉下去摔在地上 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[6], p0=38)
    C.reload_state(page)
    C.roll(page)
    check("超過終點的落點預覽：回起點再走剩下的格數（38+6 → 第 5 格）", page.evaluate("document.querySelector('.cell-preview').dataset.cell") == "5")
    C.start_sampling(page, """(() => { const p = document.querySelector('.piece[data-player="0"]'); const cs = getComputedStyle(p); const img = p.querySelector('.sprite img');
      return [parseFloat(cs.left), parseFloat(cs.top), p.classList.contains('falling'), p.classList.contains('lying'), img.classList.contains('flip'), window.__escape.S.animating ? window.__escape.camMode() : null]; })()""", step=30)
    page.click("#btn-move", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    check("走過頭：角色從終點方塊朝左走出地圖最左側（x < 0），並朝左（鏡像）", any(x[0] < 0 for x in sam) and any(x[4] and x[0] < 0 for x in sam))
    check("走過頭：從地圖左側墜落（旋轉）到地面", any(x[2] for x in sam) and max(x[1] for x in sam) >= 740, max(x[1] for x in sam))
    check("走過頭：摔在地上（倒地、暈眩）後爬起，跳回起點", any(x[3] and x[1] >= 740 for x in sam))
    check("走過頭：鏡頭全程鎖定角色（2）", all(x[5] == "follow" for x in sam if x[5]))
    check("走過頭結算：回起點後走完剩餘格數，落在藤蔓入口 5 → 25", g.players[0]["position"] == 25 and g.winner is None and piece_cell(page, 0) == 25)

    # ---------- E. 彩蛋指令 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[2], p0=1)
    C.reload_state(page)
    for k in ["ArrowUp", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight", "a", "b"]:     # 錯誤的序列
        page.keyboard.press(k)
    page.wait_for_timeout(300)
    check("輸入錯誤的序列：沒有任何效果", g.players[0]["energy"] == 0 and sum(g.players[0]["items"].values()) == 3)
    body = page.inner_text("body")
    check("彩蛋預設完全隱藏（畫面上沒有任何提示文字）", "上上下下" not in body and "↑↓" not in body and "開發者" not in body)
    for k in ["ArrowUp", "ArrowDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "a", "b", "a", "b"]:
        page.keyboard.press(k)
    page.wait_for_selector("#modal:not([hidden]) .modal-opt")
    check("輸入正確序列：跳出作弊選單（a／b／c 三個選項）", page.locator("#modal-options .modal-opt").count() == 3 and "a." in page.inner_text("#modal-options"))
    page.click("#modal-options .modal-opt:nth-child(1)")
    page.wait_for_function("window.__escape.S.state.players[0].energy >= 20", timeout=10000)
    C.wait_idle(page)
    check("輪到自己時輸入 ↑↓↑↓←→←→abab：所有道具各 +5、能量 +20",
          g.players[0]["energy"] == 20 and g.players[0]["items"] == {"slow_walk": 6, "regret": 6, "knockback": 6, "rich_risk": 5, "sigh_wall": 5, "swap": 5}, g.players[0]["items"])
    check("其他玩家不受影響", g.players[1]["energy"] == 0 and g.players[1]["items"]["swap"] == 0)
    C.roll(page)
    for k in ["ArrowUp", "ArrowDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "a", "b", "a", "b"]:
        page.keyboard.press(k)
    page.wait_for_selector("#modal:not([hidden]) .modal-opt")
    page.click("#modal-options .modal-opt:nth-child(1)")
    page.wait_for_function("window.__escape.S.state.players[0].energy >= 40", timeout=10000)
    check("擲骰後（道具階段）也可使用，可疊加", g.players[0]["energy"] == 40)
    page.click("#btn-move", force=True); C.wait_idle(page)
    for k in ["ArrowUp", "ArrowDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "a", "b", "a", "b"]:
        page.keyboard.press(k)
    page.wait_for_timeout(500)
    check("不是行動階段（回合結果全圖）時輸入無效（不跳選單）", g.players[0]["energy"] == 40 and g.phase == "turn_end" and not C.shown(page, "#modal"))

    # ---------- F. 暈厥：鏡頭 2 鎖定暈厥者 → 全圖 → 下一位 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[2], p0=5, p1=6, p2=7)
    g.players[1]["stun"] = 1
    g.players[1]["position"] = 6
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    page.evaluate("document.querySelector('.piece[data-player=\"1\"]').classList.add('lying')")
    seq = cam_seq(page, lambda: (C.click_blank(page), C.wait_idle(page)))
    kinds = []
    for x in seq:
        k = ("wide" if '"wide"' in x else ("p%s" % x.split('"pid":')[1].split("}")[0].split(",")[0]) if '"pid"' in x else "other")
        if not kinds or kinds[-1] != k:
            kinds.append(k)
    check("暈厥的玩家輪到時：鏡頭 2 鎖定該玩家，之後全圖預覽，最後輪到下一位（鏡頭 2）", "p1" in kinds and kinds.index("p1") < len(kinds) - 1 and "wide" in kinds[kinds.index("p1"):] and kinds[-1] == "p2", kinds)
    check("暈厥者被跳過一回合後站起來，輪到玩家3", g.current == 2 and g.players[1]["stun"] == 0 and g.phase == "await_roll")

    # ---------- G. 背景：黑暗城堡內部、懸空方塊 ----------
    g = C.new_game_via_ui(page, 2)
    cnt = page.evaluate("({pillar: document.querySelectorAll('#castle-bg .bg-pillar').length, torch: document.querySelectorAll('#castle-bg .bg-torch').length, win: document.querySelectorAll('#castle-bg .bg-grate, #castle-bg .bg-cell, #castle-bg .bg-niche, #castle-bg .bg-relief').length, chain: document.querySelectorAll('#castle-bg .bg-chain').length, banner: document.querySelectorAll('#castle-bg .bg-banner').length, floor: document.querySelectorAll('#castle-bg .floor').length, wall: document.querySelectorAll('#castle-bg .wall-fill').length})")
    check("背景為完整的黑暗城堡內部（石牆、石柱、排水口／牢房／壁龕／浮雕〔V1.12 取代拱窗〕、火把、鎖鏈、旗幟、地板）", cnt["pillar"] >= 4 and cnt["torch"] >= 4 and cnt["win"] >= 3 and cnt["chain"] >= 2 and cnt["banner"] >= 2 and cnt["floor"] == 1 and cnt["wall"] == 1, cnt)
    fl = page.evaluate("(() => { const c = document.querySelector('.tile.cell'); return [getComputedStyle(c).filter, getComputedStyle(c, '::after').content]; })()")
    check("40 格是懸空的方塊（有陰影與垂下的岩石底部）", "drop-shadow" in fl[0] and fl[1] not in ("none", "normal"), fl)
    check("40 格方塊仍完整（40 個格子、編號 1～40）", page.locator(".tile.cell").count() == 40 and sorted(page.evaluate("[...document.querySelectorAll('.lbl-num')].map(e => +e.textContent)")) == list(range(1, 41)))
    page.screenshot(path=f"{SHOTS}/h7_castle_wide.png")

    # ---------- G2. 勝利與重新開始 ----------
    g = C.new_game_via_ui(page, 2)
    C.prep(g, dice=[4], p0=36)
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-move", force=True)
    page.wait_for_selector("#victory:not([hidden])", timeout=20000)
    check("剛好抵達終點：顯示勝利畫面", g.winner == 0 and "玩家1" in page.inner_text("#victory-winner"))
    page.click("#btn-again", force=True)
    page.wait_for_function("window.__escape.S.state.round === 1 && window.__escape.S.state.phase === 'await_roll' && !document.getElementById('victory').hidden === false", timeout=10000)
    C.wait_idle(page)
    check("再玩一次：位置／道具／能量恢復初始，回到開局全圖（鏡頭 1）並等待點擊開始",
          all(p["position"] == 1 and p["energy"] == 0 and sum(p["items"].values()) == 3 for p in g.players) and C.cam(page) == "wide" and "點擊畫面任何地方開始" in page.inner_text("#hint-text"))

    # ---------- H. 玩家資訊面板（簡化後的資訊入口） ----------
    page.click("#btn-info", force=True)
    check("可開啟玩家資訊（能量、道具、舉著的道具）與事件訊息", C.shown(page, "#info-panel") and page.locator("#info-panel .pcard").count() == 2 and page.locator("#log div").count() > 0)
    page.click("#info-close", force=True)
    check("資訊面板可關閉", not C.shown(page, "#info-panel"))


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.4 隱藏道具／傳送門／規則 E2E", suite))
