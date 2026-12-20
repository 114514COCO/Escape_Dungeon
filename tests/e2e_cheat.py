"""V1.6：作弊選單（a 全套／b 自選隱藏道具／c 傳送＋球蓋姆）的端到端測試。
執行：python tests/e2e_cheat.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
KEYS = ["ArrowUp", "ArrowDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "a", "b", "a", "b"]


def open_menu(page):
    for k in KEYS:
        page.keyboard.press(k)
    page.wait_for_selector("#modal:not([hidden]) .modal-opt")


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[2], p0=1)
    C.reload_state(page)

    # ---- 選單本身 ----
    open_menu(page)
    check("選單標題與三個選項", "開發者選單" in page.inner_text("#modal-title") and page.locator("#modal-options .modal-opt").count() == 3)
    check("選單 a/b/c 文字正確", all(t in page.inner_text("#modal-options") for t in ("a.", "b.", "c.", "全套道具", "隱藏道具", "指定格數")))
    page.click("#modal-cancel")
    check("取消：關閉選單、遊戲狀態不變", not C.shown(page, "#modal") and g.players[0]["energy"] == 0 and g.players[0]["held"] is None)
    open_menu(page)
    for k in KEYS:       # 選單開著時再輸入序列：不會重複開啟
        page.keyboard.press(k)
    check("選單開啟中再輸入序列不會疊開第二個", page.locator("#modal:not([hidden])").count() == 1)
    page.screenshot(path=f"{C.SHOTS}/v16_cheat_menu.png")

    # ---- a ----
    page.click("#modal-options .modal-opt:nth-child(1)")
    page.wait_for_function("window.__escape.S.state.players[0].energy >= 20", timeout=10000); C.wait_idle(page)
    check("a：全套道具各 +5、+20 能量", g.players[0]["energy"] == 20 and g.players[0]["items"]["swap"] == 5)

    # ---- b ----
    for hid in ("pow", "portal", "radish"):
        g.players[0]["held"] = None
        C.reload_state(page)
        open_menu(page)
        page.click("#modal-options .modal-opt:nth-child(2)")
        page.wait_for_selector("#modal-options .modal-opt img")
        if hid == "pow":
            check("b：子選單列出三種隱藏道具（含圖示）", page.locator("#modal-options .modal-opt").count() == 3 and page.locator("#modal-options .modal-opt img").count() == 3)
            page.screenshot(path=f"{C.SHOTS}/v16_cheat_hidden_menu.png")
        idx = {"pow": 1, "portal": 2, "radish": 3}[hid]
        page.click(f"#modal-options .modal-opt:nth-child({idx})")
        page.wait_for_function(f"window.__escape.S.state.players[0].held === '{hid}'", timeout=10000); C.wait_idle(page)
        check(f"b：選「{hid}」→ 舉在頭上（引擎與畫面一致），仍是擲骰階段", g.players[0]["held"] == hid and page.locator(".piece[data-player='0'] .held").count() == 1 and g.phase == "await_roll")
    page.screenshot(path=f"{C.SHOTS}/v16_cheat_held.png")
    check("b：舉在頭上的隱藏道具可點擊並出現使用／丟棄詢問", (page.click(".piece[data-player='0'] .held", force=True), page.wait_for_selector("#prompt-ui:not([hidden])"))[1] is not None)
    g.players[0]["held"] = None
    C.reload_state(page)

    # ---- c ----
    g.players[0]["position"] = 1
    C.reload_state(page)
    open_menu(page)
    page.click("#modal-options .modal-opt:nth-child(3)")
    page.wait_for_selector("#modal-number")
    page.fill("#modal-number", "99")
    page.click("#modal-number-ok")
    check("c：輸入超出範圍（99）→ 顯示錯誤、不送出", "1～39" in page.inner_text(".modal-err") and g.players[0]["position"] == 1 and C.shown(page, "#modal"))
    page.fill("#modal-number", "")
    page.click("#modal-number-ok")
    check("c：空白也不送出", g.players[0]["position"] == 1)
    page.fill("#modal-number", "27")
    page.screenshot(path=f"{C.SHOTS}/v16_cheat_teleport_input.png")
    C.start_sampling(page, "[document.querySelectorAll('.lakitu').length, document.querySelector('.piece[data-player=\"0\"]').classList.contains('hung'), window.__escape.camMode()]", step=40)
    page.click("#modal-number-ok")
    page.wait_for_function("window.__escape.S.state.players[0].position === 27", timeout=10000)
    C.wait_idle(page, 30000)                      # V1.9：球蓋姆先降下來才吊起，取樣整段動畫
    sam = C.stop_sampling(page)
    check("c：玩家被傳送到第 27 格（引擎與畫面一致）", g.players[0]["position"] == 27 and C.piece_cell(page, 0) == 27)
    check("c：球蓋姆出現、並把角色吊起（hung）", any(x[0] >= 1 for x in sam) and any(x[1] for x in sam), sam[:3])
    check("c：傳送算作這回合的行動（V1.10：回合結束、不能再擲骰）", g.phase == "turn_end" and not C.shown(page, "#dice-ui"))
    check("c：動畫結束後球蓋姆已消失", page.locator(".lakitu").count() == 0)
    C.click_blank(page); C.wait_idle(page)
    check("c：點畫面結束回合 → 輪到下一位", g.current == 1 and g.players[0]["position"] == 27)

    # 傳送到咚咚所在格 → 錯誤提示
    g2 = C.new_game_via_ui(page, 3)
    C.prep(g2, dice=[2], p0=1)
    g2.barriers[15] = 1
    C.reload_state(page)
    open_menu(page)
    page.click("#modal-options .modal-opt:nth-child(3)")
    page.wait_for_selector("#modal-number")
    page.fill("#modal-number", "15"); page.click("#modal-number-ok")
    page.wait_for_selector("#toasts .toast")
    check("c：咚咚所在格 → 顯示錯誤、位置不變", "咚咚" in C.toast_text(page) and g2.players[0]["position"] == 1)

    # 擲骰後：b、c 禁用，a 可用
    g3 = C.new_game_via_ui(page, 2)
    C.prep(g3, dice=[3], p0=1)
    C.reload_state(page)
    C.roll(page)
    open_menu(page)
    dis = page.evaluate("[...document.querySelectorAll('#modal-options .modal-opt')].map(b => b.disabled)")
    check("擲骰後（道具階段）：b、c 停用，a 可用", dis == [False, True, True], dis)
    page.click("#modal-cancel")
    check("全程沒有頁面錯誤", not errors, errors)
    C.console_problems[:] = [c for c in C.console_problems if "400 (BAD REQUEST)" not in c]    # 上面刻意測試的錯誤回應（咚咚格）會在 console 留下一則 400


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.6 作弊選單 E2E", suite))
