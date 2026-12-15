"""V1.4 介面與鏡頭的端到端測試：開局全圖、三段式鏡頭、頭上骰子、能量條、左右按鈕、道具輪盤與各道具流程。
執行：python tests/e2e_ui.py"""
import os
import sys
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS
ITEMS = ["slow_walk", "regret", "knockback", "rich_risk", "sigh_wall", "swap"]


def rect(page, sel):
    return C.center(page, sel)


def zoom(page):
    return page.evaluate("window.__escape.S.cam.zoom")


def zfit(page):
    return page.evaluate("window.__escape.S.cam.zFit")


def to_item_phase(page, n=3, dice=(3,), energy=0, items=None, **pos):
    g = C.new_game_via_ui(page, n)
    C.prep(g, dice=list(dice), **pos)
    g.players[0]["energy"] = energy
    for k, v in (items or {}).items():
        g.players[0]["items"][k] = v
    C.reload_state(page)
    C.roll(page)
    return g


def suite(page):
    # ---------- 1. 開局全圖 → 點擊 → 輪到玩家（鏡頭 1 → 2） ----------
    g = C.new_game_via_ui(page, 3)
    check("開局：鏡頭為 1（全圖）並提示點擊開始", C.cam(page) == "wide" and "點擊畫面任何地方開始" in page.inner_text("#hint-text"))
    check("開局全圖時，頭上骰子／能量條／行動按鈕／道具輪盤都隱藏", all(not C.shown(page, s) for s in ("#dice-ui", "#energy-ui", "#actions-ui", "#wheel-ui")))
    r = rect(page, "#round-num")
    rd = page.evaluate("[parseFloat(getComputedStyle(document.getElementById('round-num')).fontSize), innerWidth]")
    check("回合數以大字顯示在右上角", rd[0] >= 48 and r[4] > rd[1] - 140 and r[3] < 120 and page.inner_text("#round-num") == "1", (rd, r))
    check("沒有右側 HUD（回合面板／道具欄／玩家卡側欄／事件側欄皆已取消）",
          page.locator(".side").count() == 0 and page.locator("#turn-panel").count() == 0 and page.locator("#item-panel").count() == 0)
    page.screenshot(path=f"{SHOTS}/u1_wide_gate.png")
    zw = zoom(page)
    C.click_blank(page); C.wait_idle(page)
    check("點擊任意位置，輪到玩家行動就緒：鏡頭 2（鎖定角色，略為拉近）", C.cam(page) == "follow" and zoom(page) > zw * 1.5 and page.evaluate("window.__escape.camInfo().pid") == 0, (C.cam(page), zoom(page), zw))
    check("輪到玩家時：頭上冒出骰子、角色正下方有能量條",
          C.shown(page, "#dice-ui") and C.shown(page, "#energy-ui") and (not C.shown(page, "#actions-ui")))
    pr = rect(page, ".piece[data-player='0'] .sprite")
    dr, er = rect(page, "#dice-ui"), rect(page, "#energy-ui")
    check("骰子位於角色頭上一段距離處（水平對齊、與頭頂有間隔）", abs(dr[0] - pr[0]) < 4 and dr[5] < pr[3] - 6, (dr, pr))
    check("能量條位於角色正下方（水平對齊、在腳下）", abs(er[0] - pr[0]) < 4 and er[3] >= pr[5] - 2, (er, pr))
    check("能量條顯示當前能量點與進度", "0" in page.inner_text("#energy-ui") and "0/9" in page.inner_text("#energy-ui"))
    page.screenshot(path=f"{SHOTS}/u2_follow.png")

    # ---------- 2. 點空白處查看全圖 ----------
    C.click_blank(page); C.wait_idle(page)
    check("擲骰前點空白處：查看全圖（鏡頭 1），小介面收起", C.cam(page) == "wide" and (not C.shown(page, "#dice-ui")) and "全圖預覽" in page.inner_text("#hint-text"))
    C.click_blank(page); C.wait_idle(page)
    check("再點任意位置取消查看全圖：回到鏡頭 2", C.cam(page) == "follow" and C.shown(page, "#dice-ui"))

    # ---------- 3. 骰子：持續變換 → 點擊轉動（鏡頭 3）→ 再點緩慢停下 ----------
    C.start_sampling(page, "document.getElementById('dice-ui').dataset.value", step=60)
    page.wait_for_timeout(2200)
    vals = {v for v in C.stop_sampling(page) if v}
    check("輪到玩家時，頭上的骰子持續變換點數", len(vals) >= 2, vals)
    g.rng.dice = [5]
    page.click("#dice-ui", force=True)
    page.wait_for_function("window.__escape.S.ui.dice.mode === 'spin'")
    C.wait_idle(page)
    check("點擊骰子：骰子開始轉動，鏡頭 3（鎖定骰子，再拉近）", C.cam(page) == "focus" and zoom(page) > zw * 2.1 and "spin" in page.evaluate("document.getElementById('dice-ui').className"), (C.cam(page), zoom(page)))
    C.start_sampling(page, "document.getElementById('dice-ui').dataset.value", step=40)
    page.wait_for_timeout(700)
    spin_vals = {v for v in C.stop_sampling(page) if v}
    check("轉動中點數快速變換", len(spin_vals) >= 3, spin_vals)
    C.click_blank(page)
    check("轉動中點空白處不會取消（鏡頭仍鎖定骰子）", C.cam(page) == "focus" and ui(page, "S.ui.dice.mode") == "spin")
    page.screenshot(path=f"{SHOTS}/u3_dice_spin.png")
    import time as _t
    t0 = _t.time()
    page.click("#dice-ui", force=True)
    page.wait_for_function("window.__escape.S.ui.dice.mode === 'stopping'")
    check("再點一次骰子：骰子開始減速（鏡頭仍為 3）", C.cam(page) == "focus")
    page.wait_for_function("window.__escape.S.state.phase === 'await_item' && !window.__escape.S.busy", timeout=20000)
    dt = _t.time() - t0
    check("骰子緩慢停下（耗時 > 1 秒），最終點數為後端決定的 5", dt > 1.0 and g.pending["raw"] == 5 and page.evaluate("document.getElementById('dice-ui').dataset.value") == "5", (round(dt, 2), g.pending["raw"]))
    C.wait_idle(page)

    # ---------- 4. 擲骰完畢：角色左右出現兩個按鈕 ----------
    check("擲骰完畢：進入使用道具／直接移動階段（鏡頭 2）", C.cam(page) == "follow" and C.shown(page, "#actions-ui"))
    pr = rect(page, ".piece[data-player='0'] .sprite")
    L, R = rect(page, "#btn-use-item"), rect(page, "#btn-move")
    check("角色本體左側是「使用道具」圖示、右側是「直接移動」圖示", L[0] < pr[0] - 30 and R[0] > pr[0] + 30 and page.locator("#btn-use-item img").count() == 1 and page.locator("#btn-move img").count() == 1, (L[:2], pr[:2], R[:2]))
    check("擲骰後顯示落點預覽（閃爍方框）", page.locator(".cell-preview").count() == 1 and int(page.evaluate("document.querySelector('.cell-preview').dataset.cell")) == 6)
    C.click_blank(page); C.wait_idle(page)
    check("尚未使用道具時點空白處：查看全圖，再點取消", C.cam(page) == "wide")
    C.click_blank(page); C.wait_idle(page)
    check("取消全圖後回到鏡頭 2 與兩個按鈕", C.cam(page) == "follow" and C.shown(page, "#actions-ui"))
    page.screenshot(path=f"{SHOTS}/u4_actions.png")

    # ---------- 5. 道具輪盤 ----------
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    slots = page.evaluate("[...document.querySelectorAll('.wheel-slot')].map(s => ({item: s.dataset.item, text: s.innerText.replace(/\\s+/g, ' '), img: s.querySelectorAll('img').length}))")
    check("呼出六格的圓形道具輪盤（含圖示、所需能量、持有數量）", len(slots) == 6 and [s["item"] for s in slots] == ITEMS and all(s["img"] == 1 and "⚡" in s["text"] and "×" in s["text"] for s in slots), slots[:2])
    check("點開輪盤時：隱藏兩個按鈕與骰子，保留能量條，鏡頭 2",
          (not C.shown(page, "#actions-ui")) and (not C.shown(page, "#dice-ui")) and C.shown(page, "#energy-ui") and C.cam(page) == "follow")
    pc = rect(page, ".piece[data-player='0'] .sprite")
    ds = page.evaluate("[...document.querySelectorAll('.wheel-slot')].map(s => { const r = s.getBoundingClientRect(); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2, r.left, r.top, r.right, r.bottom]; })")
    check("六格道具圍繞玩家排成圓形", all(abs(math.hypot(d[0] - pc[0], d[1] - pc[1]) - 156) < 16 for d in ds), [round(math.hypot(d[0] - pc[0], d[1] - pc[1])) for d in ds])
    er = rect(page, "#energy-ui")
    overlap = any(not (d[4] < er[2] or d[2] > er[4] or d[5] < er[3] or d[3] > er[5]) for d in ds)
    check("道具輪盤不與能量條重疊", not overlap)
    page.screenshot(path=f"{SHOTS}/u5_wheel.png")
    page.click(".wheel-slot[data-item='knockback']", force=True)
    check("能量不足的道具：點擊後有明確提示且不進入下一步", "能量不足" in C.toast_text(page) and C.shown(page, "#wheel-ui"))
    C.click_blank(page)
    check("點無效區域：收回道具輪盤（回到兩個按鈕）", (not C.shown(page, "#wheel-ui")) and C.shown(page, "#actions-ui") and C.cam(page) == "follow")
    C.click_blank(page); C.wait_idle(page)
    check("輪盤收起後再點無效區域：查看全圖", C.cam(page) == "wide")
    C.click_blank(page); C.wait_idle(page)

    # ---------- 6. 直接移動：鏡頭鎖定角色、左右走路動畫（朝向右側／鏡像向左）、回合結果全圖 ----------
    # 第 1 層向右走；第 2 層（11→20）向左走
    stand_len = page.evaluate("document.querySelector('.piece[data-player=\"0\"] .sprite img').src.length")
    C.start_sampling(page, "[window.__escape.S.animating ? window.__escape.camMode() : null, document.querySelector('.piece[data-player=\"0\"] .sprite img').src.length, document.querySelector('.piece[data-player=\"0\"] .sprite img').classList.contains('flip')]", step=30)
    page.click("#btn-move", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    anim = [x for x in sam if x[0]]
    srcs = {b for a, b, c in anim}
    check("直接移動：玩家橫向移動時鏡頭為 2（鎖定角色）", len(anim) > 5 and all(a == "follow" for a, b, c in anim) and g.players[0]["position"] == 6, [a for a, b, c in anim][:5])
    walk = srcs - {stand_len}                      # 抵達後停留期間已回站姿，扣掉站姿
    check("向右移動：播放側面走路動畫（兩個步伐輪流），且不鏡像", len(walk) == 2 and not any(c for a, b, c in anim), (srcs, stand_len))
    check("移動完畢：退回「當前回合結果」全圖預覽（鏡頭 1）並提示點擊換人", C.cam(page) == "wide" and "本回合結果" in page.inner_text("#hint-text"))
    page.screenshot(path=f"{SHOTS}/u6_turn_result.png")
    C.click_blank(page); C.wait_idle(page)
    check("點擊任意位置：輪到下一位玩家（鏡頭 2、頭上冒出骰子）", g.current == 1 and C.cam(page) == "follow" and page.evaluate("window.__escape.camInfo().pid") == 1 and C.shown(page, "#dice-ui"))

    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[3], p0=12)
    reload_state(page)
    C.roll(page)
    C.start_sampling(page, "[document.querySelector('.piece[data-player=\"0\"] .sprite img').src.length, document.querySelector('.piece[data-player=\"0\"] .sprite img').classList.contains('flip')]", step=30)
    page.click("#btn-move", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    check("向左移動（第 2 層 12→15）：播放走路動畫且角色鏡像朝左", any(b for a, b in sam) and len({a for a, b in sam}) >= 3 and g.players[0]["position"] == 15)
    check("移動結束後角色恢復站姿（不再鏡像）", not page.evaluate("document.querySelector('.piece[data-player=\"0\"] .sprite img').classList.contains('flip')"))
    # 縱向移動（爬梯子 10→11）：鏡頭 2，攀爬動作
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[3], p0=9)
    reload_state(page)
    C.roll(page)
    C.start_sampling(page, "[window.__escape.S.animating ? window.__escape.camMode() : null, document.querySelector('.piece[data-player=\"0\"] .sprite img').src.length]", step=30)
    page.click("#btn-move", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    anim = [x for x in sam if x[0]]
    check("縱向移動（爬梯子）：鏡頭 2，且有攀爬動作（站姿＋走路＋2 幀攀爬）", len(anim) > 5 and all(a == "follow" for a, b in anim) and len({b for a, b in anim}) >= 4, (len(anim), len({b for a, b in anim})))

    # ---------- 7. 各道具（經由輪盤） ----------
    # 7.1 擊退：拉遠鏡頭、高亮可用對象、點無效處回到輪盤
    g = to_item_phase(page, 3, dice=[3], energy=2, p0=10, p1=12, p2=30)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='knockback']", force=True); C.wait_idle(page)
    check("擊退：指定對象時拉遠鏡頭（1），隱藏輪盤與能量條", C.cam(page) == "wide" and (not C.shown(page, "#wheel-ui")) and (not C.shown(page, "#energy-ui")))
    check("擊退：高亮可使用對象（只有其他玩家）", page.locator(".piece.targetable").count() == 2 and page.locator(".piece[data-player='0'].targetable").count() == 0)
    check("擊退：有操作提示", "擊退" in page.inner_text("#hint-text"))
    page.screenshot(path=f"{SHOTS}/u7_knockback_select.png")
    C.click_blank(page); C.wait_idle(page)
    check("擊退：點有效位置以外任意處 → 取消並回到道具輪盤（鏡頭 2）", C.shown(page, "#wheel-ui") and C.cam(page) == "follow" and page.locator(".piece.targetable").count() == 0 and g.players[0]["energy"] == 2)
    page.click(".wheel-slot[data-item='knockback']", force=True); C.wait_idle(page)
    C.start_sampling(page, "JSON.stringify(window.__escape.camInfo())", step=40)
    page.click(".piece.targetable[data-player='1']", force=True); C.wait_idle(page)
    infos = [x for x in C.stop_sampling(page) if x]
    seq = []
    for x in infos:
        if not seq or seq[-1] != x:
            seq.append(x)
    followed_victim = any('"pid":1' in x and "follow" in x for x in infos)
    back_to_actor = [i for i, x in enumerate(seq) if '"pid":1' in x and "follow" in x]
    ok_back = bool(back_to_actor) and any('"pid":0' in x and "follow" in x for x in seq[back_to_actor[0] + 1:])
    check("被擊退：鏡頭切到被擊退的玩家並鎖定（2），然後切回當前玩家", followed_victim and ok_back, seq[:6])
    check("被擊退者後退 2 格（12→10），消耗 2 能量", g.players[1]["position"] == 10 and g.players[0]["energy"] == 0)

    # 7.2 大風吹：鏡頭 1
    g = to_item_phase(page, 3, dice=[4], energy=3, items={"swap": 1}, p0=10, p1=30, p2=20)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='swap']", force=True); C.wait_idle(page)
    check("大風吹：指定對象時拉遠鏡頭（1）並高亮可用對象", C.cam(page) == "wide" and page.locator(".piece.targetable").count() == 2)
    C.start_sampling(page, "window.__escape.camMode()", step=60)
    page.click(".piece.targetable[data-player='1']", force=True); C.wait_idle(page)
    modes = C.stop_sampling(page)
    check("大風吹：球蓋姆交換期間鏡頭維持 1（全圖）", modes.count("wide") >= len(modes) * 0.7 and g.players[0]["position"] == 30 and g.players[1]["position"] == 10, {m: modes.count(m) for m in set(modes)})

    # 7.3 慢走：高亮前後格、鏡頭 2、取消回輪盤
    g = to_item_phase(page, 3, dice=[5], energy=1, p0=10)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='slow_walk']", force=True); C.wait_idle(page)
    tg = sorted(page.evaluate("[...document.querySelectorAll('.cell-target')].map(e => +e.dataset.cell)"))
    labels = page.evaluate("[...document.querySelectorAll('.cell-target .tgt-label')].map(e => e.textContent)")
    check("慢走：隱藏輪盤與能量條，高亮前進（11）與後退（9）兩格，鏡頭 2",
          tg == [9, 11] and sorted(labels) == ["前進", "後退"] and C.cam(page) == "follow" and (not C.shown(page, "#wheel-ui")) and (not C.shown(page, "#energy-ui")), (tg, labels))
    check("慢走：不顯示普通移動的落點預覽", page.locator(".cell-preview").count() == 0)
    C.click_blank(page); C.wait_idle(page)
    check("慢走：點無效處取消 → 退回道具輪盤", C.shown(page, "#wheel-ui") and page.locator(".cell-target").count() == 0)
    page.click(".wheel-slot[data-item='slow_walk']", force=True); C.wait_idle(page)
    page.click(".cell-target[data-cell='11']", force=True); C.wait_idle(page)
    check("慢走：選擇前進 → 只移動 1 格（10→11），扣 1 能量", g.players[0]["position"] == 11 and g.players[0]["energy"] == 0)

    # 7.4 咚咚：預覽時鏡頭 3，✘ 回輪盤，✔ 砸下時鏡頭 3
    g = to_item_phase(page, 3, dice=[1], energy=2, items={"sigh_wall": 1}, p0=12)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='sigh_wall']", force=True); C.wait_idle(page)
    info = page.evaluate("window.__escape.camInfo()")
    check("咚咚：預覽出現在目標格時，鏡頭 3 鎖定該格（第 11 格），隱藏輪盤與能量條",
          C.cam(page) == "focus" and info.get("cell") == 11 and page.locator(".placement[data-cell='11'] .ghost").count() == 1
          and (not C.shown(page, "#wheel-ui")) and (not C.shown(page, "#energy-ui")) and zoom(page) > zfit(page) * 2.1, info)
    page.screenshot(path=f"{SHOTS}/u8_thwomp_preview.png")
    page.click(".pl-btn.no", force=True); C.wait_idle(page)
    check("咚咚：取消 → 回到道具輪盤（鏡頭 2）", C.shown(page, "#wheel-ui") and C.cam(page) == "follow" and g.barriers == {})
    page.click(".wheel-slot[data-item='sigh_wall']", force=True); C.wait_idle(page)
    C.start_sampling(page, "JSON.stringify(window.__escape.camInfo())", step=40)
    page.click(".pl-btn.ok", force=True); C.wait_idle(page)
    infos = C.stop_sampling(page)
    check("咚咚砸下時鏡頭 3 鎖定目標格", any('"cell":11' in x and "focus" in x for x in infos))
    check("咚咚放置於身後第 11 格並消耗 2 能量", g.barriers == {11: 0} and g.players[0]["energy"] == 0)

    # 7.5 反悔：重新擲骰（鏡頭 3，比照擲骰階段）
    g = to_item_phase(page, 3, dice=[6, 2], energy=1, p0=10)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    C.start_sampling(page, "[window.__escape.camMode(), document.getElementById('dice-ui').className]", step=40)
    page.click(".wheel-slot[data-item='regret']", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    check("反悔：直接重骰——骰子再次轉動並以鏡頭 3 鎖定", any(a == "focus" and "spin" in b for a, b in sam) and g.players[0]["position"] == 12, [x for x in sam[:3]])
    check("反悔：用新點數 2 移動（10→12），原點數不計入能量（進度 2）", g.players[0]["energy_progress"] == 2 and g.players[0]["energy"] == 0)

    # 7.6 幸運骰子：直接進入移動；下一回合頭上骰子改為數字
    g = to_item_phase(page, 3, dice=[2, 1], energy=1, items={"rich_risk": 1}, p0=20)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='rich_risk']", force=True); C.wait_idle(page)
    check("幸運骰子：直接進入移動階段（20→22），不再詢問", g.players[0]["position"] == 22 and g.phase == "turn_end")
    C.click_blank(page); C.wait_idle(page)          # → 玩家2
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    C.click_blank(page); C.wait_idle(page)          # → 玩家3
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    C.click_blank(page); C.wait_idle(page)          # → 玩家1：幸運骰子生效
    check("幸運骰子生效的回合：頭上骰子改為金色數字面（-9、-6、-3、3、6、9）", page.locator("#dice-ui.numeric").count() == 1)
    vals = set()
    C.start_sampling(page, "document.querySelector('#dice-ui .num') && document.querySelector('#dice-ui .num').textContent", step=60)
    page.wait_for_timeout(2500)
    vals = {v for v in C.stop_sampling(page) if v}
    check("幸運骰子的骰子循環顯示 -9、-6、-3、3、6、9", vals <= {"-9", "-6", "-3", "3", "6", "9", "?"} and len(vals) >= 3, vals)
    page.screenshot(path=f"{SHOTS}/u9_lucky_dice.png")
    g.rng.dice = [1]
    C.roll(page)
    check("幸運骰子：擲出 1 → 骰子顯示 -9", page.evaluate("document.querySelector('#dice-ui .num').textContent") == "-9")


def ui(page, expr):
    return C.ui(page, expr)


def reload_state(page):
    return C.reload_state(page)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.4 介面與鏡頭 E2E", suite))
