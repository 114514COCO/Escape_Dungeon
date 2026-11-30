"""瀏覽器端到端測試（Playwright + Chromium）。
伺服器在同一個程序的執行緒中啟動，因此可以控制骰點與狀態，並以真實點擊操作介面。
執行：python tests/e2e_browser.py
"""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("ESCAPE_DEBUG", None)

from playwright.sync_api import sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402
import logging  # noqa: E402
logging.getLogger('werkzeug').setLevel(logging.ERROR)

import app as app_module  # noqa: E402
from tests.helpers import FakeRng  # noqa: E402

PORT = 5077
URL = f"http://127.0.0.1:{PORT}/"
SHOTS = os.environ.get("SHOTS", "/tmp/shots")
os.makedirs(SHOTS, exist_ok=True)

results = []
console_problems = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (f"   [{detail}]" if detail and not cond else ""))


class Server(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.srv = make_server("127.0.0.1", PORT, app_module.app, threaded=True)

    def run(self):
        self.srv.serve_forever()


def server_game():
    games = list(app_module.store._games.values())
    return games[-1]


def new_game_via_ui(page, n, swap=False):
    page.goto(URL)
    page.evaluate("sessionStorage.clear()")
    page.goto(URL)
    page.click("#btn-start")
    page.click(f"[data-count='{n}']")
    if swap:
        page.click("#char-rows .char-row:nth-child(1) [data-char='yellow']")
    page.click("#btn-begin")
    page.wait_for_selector("#screen-game.active")
    page.wait_for_selector(".piece")
    g = server_game()
    g.rng = FakeRng([])
    return g


def setup(g, dice=(), items=False, **pos):
    g.rng.dice = list(dice)
    if not items:
        g.item_cells = set()
    for k, v in pos.items():
        g.players[int(k[1:])]["position"] = v


def wait_idle(page):
    page.wait_for_function("() => !window.__escape.S.busy", timeout=15000)
    page.wait_for_timeout(120)


def click_roll(page):
    page.click("#btn-roll")
    page.wait_for_selector("#item-panel:not([hidden])", timeout=15000)
    wait_idle(page)


def piece_cell(page, pid):
    """由畫面上棋子的位置回推它所在的格子編號。"""
    return page.evaluate("""(pid) => {
      const r = window.__escape.S.renderer; const p = r.pos[pid];
      for (const [n, c] of Object.entries(r.cellCoord)) if (c.row === p.row && c.col === p.col) return +n;
      return null; }""", pid)


def toast_text(page):
    return page.evaluate("[...document.querySelectorAll('#toasts .toast')].map(t=>t.textContent).join('|')")


def main():
    srv = Server()
    srv.start()
    time.sleep(0.5)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = ctx.new_page()
        page.on("console", lambda m: console_problems.append(m.text) if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: console_problems.append("pageerror: " + str(e)))

        # ---------- 1. 開始 / 人數 / 角色 ----------
        page.goto(URL)
        page.evaluate("sessionStorage.clear()")
        page.goto(URL)
        check("開始畫面顯示標題", "逃離地宮" in page.inner_text("h1.logo"))
        page.click("#btn-start")
        check("人數選擇畫面有 2/3/4 三個選項", page.locator(".count-btn").count() == 3)
        page.click("[data-count='3']")
        check("角色選擇畫面顯示 3 位玩家", page.locator(".char-row").count() == 3)
        page.click("#char-rows .char-row:nth-child(1) [data-char='pink']")     # 玩家1 選粉紅 → 與玩家3 交換
        sel = page.evaluate("window.__escape.S.selection")
        check("角色選擇：點選被選走的角色會交換且不重複", sel == ["pink", "green", "red"], sel)
        page.screenshot(path=f"{SHOTS}/e2e_chars.png")
        page.click("#btn-begin")
        page.wait_for_selector("#screen-game.active")
        g = server_game()
        g.rng = FakeRng([])
        check("後端建立 3 人遊戲且角色對應", g.characters == ["pink", "green", "red"] and len(g.players) == 3)

        # ---------- 2. 棋盤 ----------
        cells = page.evaluate("""() => [...document.querySelectorAll('.tile.cell')].map(t => ({n:+t.dataset.cell,row:+t.dataset.row,col:+t.dataset.col}))""")
        ok = len(cells) == 40
        for c in cells:
            layer = (c["n"] - 1) // 10
            n = (c["n"] - 1) % 10
            exp_row = 6 - layer * 2
            exp_col = n if layer % 2 == 0 else 9 - n
            ok = ok and c["row"] == exp_row and c["col"] == exp_col
        check("棋盤為 40 格、4 層、蛇形排列（逐格核對座標）", ok)
        labels = page.evaluate("[...document.querySelectorAll('.lbl-num')].map(e=>+e.textContent).sort((a,b)=>a-b)")
        check("40 個格子編號都顯示", labels == list(range(1, 41)))
        chips = page.evaluate("[...document.querySelectorAll('.lbl-chip')].map(e=>e.textContent)")
        for expect in ["管道→3", "管道→14", "管道→23", "藤蔓→25", "藤蔓→13", "藤蔓→32"]:
            check(f"傳送點標示：{expect}", expect in chips)
        check("管道 3 條、藤蔓 3 條已繪製", page.evaluate("document.querySelectorAll('svg.links rect[fill=\"#2fc04a\"]').length") >= 9)
        check("開局棋盤顯示 4 個道具方塊", page.locator(".token.qblock").count() == 4)
        check("棋子數量 = 玩家數", page.locator(".piece").count() == 3)
        page.screenshot(path=f"{SHOTS}/e2e_game_start.png")

        # ---------- 3. 擲骰 / 移動 / 輪替 ----------
        setup(g, dice=[3, 2, 6])
        check("擲骰前不顯示道具欄", page.locator("#item-panel").is_hidden())
        check("目前玩家為玩家1", "玩家1" in page.inner_text("#turn-chip"))
        click_roll(page)
        check("擲骰後顯示道具欄", page.locator("#item-panel").is_visible())
        check("擲骰結果顯示", "擲出 3 點" in page.inner_text("#dice-text"))
        check("道具欄顯示能量與進度", page.inner_text("#energy-now") == "0" and page.inner_text("#energy-prog") == "0")
        check("擲骰後移動前尚未移動", g.players[0]["position"] == 1 and piece_cell(page, 0) == 1)
        page.screenshot(path=f"{SHOTS}/e2e_item_panel.png")
        page.click("#btn-skip")
        wait_idle(page)
        check("跳過道具後依骰點移動（1→4）", g.players[0]["position"] == 4 and piece_cell(page, 0) == 4)
        check("移動後顯示『下一位玩家』且擲骰鈕隱藏", page.locator("#btn-next").is_visible() and page.locator("#btn-roll").is_hidden())
        check("能量進度累積（3/9）", "3/9" in page.inner_text("#players-panel"))
        page.click("#btn-next"); wait_idle(page)
        check("輪到玩家2", "玩家2" in page.inner_text("#turn-chip") and g.current == 1)
        # 連點擲骰不得重複行動
        page.evaluate("document.getElementById('btn-roll').click(); document.getElementById('btn-roll').click(); document.getElementById('btn-roll').click();")
        page.wait_for_selector("#item-panel:not([hidden])"); wait_idle(page)
        rolls = [e for e in g.log if e["type"] == "roll"]
        check("快速連點擲骰只擲一次", len(rolls) == 2, len(rolls))
        page.evaluate("document.getElementById('btn-skip').click(); document.getElementById('btn-skip').click();")
        wait_idle(page)
        check("快速連點『不使用道具』只結算一次", g.players[1]["position"] == 3 and g.phase == "turn_end", (g.players[1]["position"], g.phase))
        page.click("#btn-next"); wait_idle(page)
        click_roll(page); page.click("#btn-skip"); wait_idle(page)
        page.click("#btn-next"); wait_idle(page)
        check("全員行動完才進入第 2 回合", g.round == 2 and g.current == 0 and "第 2 回合" in page.inner_text("#round-badge"))

        # ---------- 4. 傳送 ----------
        def fresh(n=3, dice=(), **pos):
            gg = new_game_via_ui(page, n)
            setup(gg, dice=dice, **pos)
            return gg

        for (start, d, exp, label, key) in [(1, 4, 25, "藤蔓 5→25", "攀上藤蔓"), (2, 6, 13, "藤蔓 8→13", "攀上藤蔓"),
                                            (26, 3, 32, "藤蔓 29→32", "攀上藤蔓"), (13, 5, 3, "管道 18→3", "綠色管道"),
                                            (30, 4, 14, "管道 34→14", "綠色管道"), (32, 6, 23, "管道 38→23", "綠色管道")]:
            g = fresh(2, [d], p0=start)
            click_roll(page)
            page.click("#btn-skip"); wait_idle(page)
            check(f"{label}：畫面與狀態一致（{exp}）", g.players[0]["position"] == exp and piece_cell(page, 0) == exp,
                  (g.players[0]["position"], piece_cell(page, 0)))
            check(f"{label}：有文字回饋", key in page.inner_text("#log"))
            if label == "藤蔓 5→25":
                page.screenshot(path=f"{SHOTS}/e2e_vine.png")

        # ---------- 5. 道具 ----------
        # 5.1 慢走（含方向選擇）
        g = fresh(2, [5], p0=10)
        g.players[0]["energy"] = 1
        click_roll(page)
        page.click(".item-btn[data-item='slow_walk']")
        check("慢走：出現方向選擇", page.locator("#modal").is_visible() and "選擇移動方向" in page.inner_text("#modal-title"))
        page.screenshot(path=f"{SHOTS}/e2e_slowwalk_modal.png")
        page.click("#modal-options .modal-opt:nth-child(2)"); wait_idle(page)
        check("慢走：後退 1 格（10→9），不依骰點", g.players[0]["position"] == 9 and piece_cell(page, 0) == 9)
        check("慢走：消耗 1 能量與 1 個道具", g.players[0]["energy"] == 0 and g.players[0]["items"]["slow_walk"] == 0)
        # 取消不消耗
        g = fresh(2, [5], p0=10)
        g.players[0]["energy"] = 1
        click_roll(page)
        page.click(".item-btn[data-item='slow_walk']"); page.click("#modal-cancel")
        check("取消對話框不消耗道具", g.players[0]["items"]["slow_walk"] == 1 and g.phase == "await_item")

        # 5.2 能量不足 / 庫存不足提示
        g = fresh(2, [2])
        click_roll(page)
        page.click(".item-btn[data-item='knockback']")
        check("能量不足有明確提示", "能量不足" in toast_text(page), toast_text(page))
        page.click(".item-btn[data-item='swap']")
        check("道具庫存不足有明確提示", "庫存不足" in toast_text(page), toast_text(page))
        check("提示後狀態未變", g.phase == "await_item" and g.players[0]["energy"] == 0 and g.players[0]["items"]["knockback"] == 1)
        page.screenshot(path=f"{SHOTS}/e2e_toast.png")

        # 5.3 反悔
        g = fresh(2, [6, 2])
        g.players[0]["energy"] = 1
        click_roll(page)
        page.click(".item-btn[data-item='regret']")
        page.click("#modal-options .modal-opt"); wait_idle(page)
        p0 = g.players[0]
        check("反悔：重新擲骰並用新點數移動（1→3）", p0["position"] == 3 and piece_cell(page, 0) == 3)
        check("反悔：原點數不計入能量，進度=2、能量=0", p0["energy"] == 0 and p0["energy_progress"] == 2)

        # 5.4 擊退（目標選擇）
        g = fresh(3, [3], p1=12, p2=30)
        g.players[0]["energy"] = 2
        click_roll(page)
        page.click(".item-btn[data-item='knockback']")
        opts = page.locator("#modal-options .modal-opt")
        check("擊退：只列出其他玩家作為目標", opts.count() == 2 and "玩家1" not in page.inner_text("#modal-options"))
        page.screenshot(path=f"{SHOTS}/e2e_target_modal.png")
        opts.nth(0).click(); wait_idle(page)
        check("擊退：玩家2 後退 2 格（12→10）", g.players[1]["position"] == 10 and piece_cell(page, 1) == 10)
        check("擊退：消耗 2 能量", g.players[0]["energy"] == 0)

        # 5.5 富貴險中求
        g = fresh(2, [2, 1, 1], p0=20)
        g.players[0]["energy"] = 1
        g.players[0]["items"]["rich_risk"] = 1
        click_roll(page)
        page.click(".item-btn[data-item='rich_risk']"); page.click("#modal-options .modal-opt"); wait_idle(page)
        check("富貴險中求：發動當回合照原點數（20→22）", g.players[0]["position"] == 22)
        page.click("#btn-next"); wait_idle(page)
        click_roll(page); page.click("#btn-skip"); wait_idle(page); page.click("#btn-next"); wait_idle(page)
        check("富貴險中求：玩家卡顯示生效中", "富貴險中求" in page.inner_text("#players-panel"))
        page.click("#btn-roll"); page.wait_for_selector("#item-panel:not([hidden])"); wait_idle(page)
        check("富貴險中求：下次擲骰 1 點 → 移動 -9 並顯示", "-9" in page.inner_text("#dice-sub"), page.inner_text("#dice-sub"))
        page.screenshot(path=f"{SHOTS}/e2e_richrisk.png")
        page.click("#btn-skip"); wait_idle(page)
        check("富貴險中求：22 → 13，能量依擲出點數累積", g.players[0]["position"] == 13 and g.players[0]["energy_progress"] == 2 + 1, (g.players[0]["position"], g.players[0]["energy_progress"]))

        # 5.6 嘆息之壁
        g = fresh(3, [1, 6], p0=12)
        g.players[0]["energy"] = 2
        g.players[0]["items"]["sigh_wall"] = 1
        click_roll(page)
        page.click(".item-btn[data-item='sigh_wall']"); page.click("#modal-options .modal-opt"); wait_idle(page)
        check("嘆息之壁：身後第 11 格出現屏障", g.barriers == {11: 0} and page.locator(".token.barrier[data-cell='11']").count() == 1)
        page.screenshot(path=f"{SHOTS}/e2e_barrier.png")
        page.click("#btn-next"); wait_idle(page)
        g.players[1]["position"] = 6
        click_roll(page); page.click("#btn-skip"); wait_idle(page)
        check("屏障阻擋其他玩家（6+6 只能停在 10）", g.players[1]["position"] == 10 and piece_cell(page, 1) == 10)
        check("屏障阻擋有文字回饋", "屏障" in page.inner_text("#log"))
        # 條件不符
        g = fresh(2, [1], p0=2)
        g.players[0]["energy"] = 2
        g.players[0]["items"]["sigh_wall"] = 1
        click_roll(page)
        page.click(".item-btn[data-item='sigh_wall']")
        check("嘆息之壁：身後是起點時提示條件不符", "起點" in toast_text(page) or "屏障" in toast_text(page), toast_text(page))
        check("條件不符不消耗", g.players[0]["energy"] == 2 and g.players[0]["items"]["sigh_wall"] == 1)

        # 5.7 奪捨
        g = fresh(3, [4], p0=10, p1=30, p2=20)
        g.players[0]["energy"] = 3
        g.players[0]["items"]["swap"] = 1
        click_roll(page)
        page.click(".item-btn[data-item='swap']")
        page.locator("#modal-options .modal-opt").nth(0).click(); wait_idle(page)
        check("奪捨：與玩家2 交換位置（10↔30），不依骰點移動",
              g.players[0]["position"] == 30 and g.players[1]["position"] == 10 and piece_cell(page, 0) == 30 and piece_cell(page, 1) == 10)
        check("奪捨：消耗 3 能量", g.players[0]["energy"] == 0 and g.players[0]["items"]["swap"] == 0)

        # ---------- 6. 道具方塊撿取 ----------
        g = fresh(2, [3], items=True)
        g.item_cells = {4, 15, 28, 35}
        g.rng.choices = ["swap"]
        page.reload(); page.wait_for_selector(".piece"); wait_idle(page)
        check("撿取前畫面有 4 個道具方塊", page.locator(".token.qblock").count() == 4)
        click_roll(page); page.click("#btn-skip"); wait_idle(page)
        check("踩到道具方塊：方塊消失、背包 +1", page.locator(".token.qblock[data-cell='4']").count() == 0 and g.players[0]["items"]["swap"] == 1)
        check("拾取有文字回饋", "撿到了道具" in page.inner_text("#log"))

        # ---------- 7. 勝利與重新開始 ----------
        g = fresh(2, [6], p0=37)
        g.players[0]["energy"] = 3
        g.players[1]["position"] = 15
        g.players[1]["items"]["swap"] = 2
        click_roll(page); page.click("#btn-skip"); wait_idle(page)
        page.wait_for_selector("#victory:not([hidden])")
        check("抵達終點顯示勝利畫面", "玩家1" in page.inner_text("#victory-winner"))
        check("勝利後遊戲結束，無法再擲骰", g.phase == "game_over")
        page.screenshot(path=f"{SHOTS}/e2e_victory.png")
        page.click("#btn-again"); wait_idle(page)
        check("重新開始：位置/能量/道具恢復初始",
              all(p["position"] == 1 and p["energy"] == 0 and p["energy_progress"] == 0 and p["items"] == {"slow_walk": 1, "regret": 1, "knockback": 1, "rich_risk": 0, "sigh_wall": 0, "swap": 0} for p in g.players)
              and g.phase == "await_roll" and g.round == 1 and g.winner is None)
        check("重新開始：畫面棋子回到第 1 格且勝利畫面關閉", piece_cell(page, 0) == 1 and piece_cell(page, 1) == 1 and page.locator("#victory").is_hidden())
        check("重新開始：道具欄與能量顯示歸零", "⚡能量 0" in page.inner_text("#players-panel"))

        # 中途重新開始（確認對話框）
        setup(g, dice=[6])
        click_roll(page); page.click("#btn-skip"); wait_idle(page)
        page.click("#btn-restart"); page.click("#modal-options .modal-opt"); wait_idle(page)
        page.wait_for_timeout(300)
        check("中途重新開始同樣完整重置", g.players[0]["position"] == 1 and g.round == 1 and g.current == 0 and g.phase == "await_roll")

        # ---------- 8. 4 人遊戲與視窗大小 ----------
        g = new_game_via_ui(page, 4)
        check("4 人遊戲可開始，4 張玩家卡", page.locator(".pcard").count() == 4 and page.locator(".piece").count() == 4)
        for (w, h) in [(1920, 1080), (1366, 768), (1280, 720), (1024, 768)]:
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(200)
            box = page.evaluate("""() => { const r = document.getElementById('board').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, innerWidth, innerHeight]; }""")
            fits = box[0] >= 0 and box[1] >= 0 and box[2] <= box[4] and box[3] <= box[5]
            check(f"棋盤完整顯示於 {w}x{h} 視窗內", fits, box)
            # 所有格子編號都在棋盤內且可見
            inside = page.evaluate("""() => { const b = document.getElementById('board').getBoundingClientRect();
              return [...document.querySelectorAll('.lbl-num')].every(e => { const r = e.getBoundingClientRect();
                return r.left >= b.left - 1 && r.right <= b.right + 1 && r.top >= b.top - 1 && r.bottom <= b.bottom + 1; }); }""")
            check(f"{w}x{h}：40 個格子編號皆位於棋盤內", inside)
            page.screenshot(path=f"{SHOTS}/e2e_{w}x{h}.png")
        page.set_viewport_size({"width": 1920, "height": 1080})

        # ---------- 9. 重新整理可接續 ----------
        setup(g, dice=[5])
        click_roll(page); page.click("#btn-skip"); wait_idle(page)
        page.reload(); page.wait_for_selector(".piece"); wait_idle(page)
        check("重新整理後可接續遊戲（位置保留）", piece_cell(page, 0) == 6 and g.players[0]["position"] == 6)

        # ---------- 10. 伺服器不在時的錯誤處理 ----------
        app_module.store.clear()
        page.click("#btn-next"); wait_idle(page)
        check("遊戲遺失時有明確提示並回主選單", "找不到這場遊戲" in toast_text(page) and page.locator("#screen-start").is_visible(), toast_text(page))

        browser.close()
    srv.srv.shutdown()

    failed = [r for r in results if not r[1]]
    print(f"\n=== E2E：{len(results) - len(failed)}/{len(results)} 通過 ===")
    real_problems = [c for c in console_problems if "404" not in c]  # 最後一項測試刻意讓遊戲消失，會產生預期的 404
    print("瀏覽器 console 錯誤/警告：", real_problems or "無")
    if failed:
        for n, _, d in failed:
            print("失敗：", n, d)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
