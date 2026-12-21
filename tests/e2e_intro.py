"""開場動畫與選角的端到端測試（V1.10 起改為「連貫世界」：開場、主畫面、人數、選角都在同一個場景）。
執行：python tests/e2e_intro.py

V1.6 時這支測試檢查的是「鏡頭下潛＋列隊」的開場與四個展示台，V1.7～V1.9 是空中選角；
這些畫面在 V1.10 已被連貫世界取代，對應的細節改由 tests/e2e_flow.py 檢查。
這裡保留原本測試的「規則面」：第一次進入才播、可以重看、能跳過、輪流選角、重選、選滿才能開始、依選擇開局。
"""
import os
import sys

os.environ["E2E_SHOW_INTRO"] = "1"          # 這個測試需要真的看到開場動畫
os.environ["E2E_SHOW_CUTSCENES"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS


def skip_intro_for_rest(page):
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")     # 之後的步驟直接進主畫面（測試專用開關）


def active(page):
    return page.evaluate("document.querySelector('.screen.active').id")


def wait_menu(page, timeout=5000):
    page.wait_for_function("window.World && !World.isIntro() && World.station() === 'menu'", timeout=timeout)


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ---------- 1. 開啟網頁：播放開場動畫 ----------
    page.goto(C.URL)
    page.evaluate("localStorage.removeItem('escape_skip_intro'); localStorage.setItem('escape_intro_seen', '1')")   # 舊版留下的「已看過」不能讓開場被略過
    page.goto(C.URL)
    page.wait_for_function("window.World && World.isIntro()", timeout=8000)
    check("開啟網頁：先播放開場動畫（在連貫世界裡），不是直接顯示主選單（即使有舊版的「已看過」紀錄）",
          active(page) == "screen-world" and page.locator("#world-stage .wactor").count() == 4 and not page.evaluate("document.querySelector('#world-menu').classList.contains('on')"))
    check("有「跳過」按鈕", page.locator("#intro-skip").is_visible())
    page.wait_for_timeout(3000)
    page.screenshot(path=f"{SHOTS}/v110_intro_run.png")
    wait_menu(page, 12000)
    check("播完自動停在主畫面", page.evaluate("document.querySelector('#world-menu').classList.contains('on')"))

    # ---------- 2. V1.12.1：每次開啟都播放；可以重看 ----------
    page.reload()
    page.wait_for_function("window.World && World.isIntro()", timeout=5000)
    check("看過之後再開啟：仍然一開始就播放開場動畫", page.evaluate("World.isIntro()") and not page.evaluate("document.querySelector('#world-menu').classList.contains('on')"))
    page.click("#intro-skip")
    wait_menu(page)
    page.click("#btn-intro")
    page.wait_for_timeout(200)
    check("主畫面的「開場動畫」按鈕可以重看", page.evaluate("World.isIntro()") and active(page) == "screen-world")

    # ---------- 3. 跳過方式 ----------
    page.wait_for_timeout(600)
    page.click("#intro-skip")
    wait_menu(page)
    check("按「跳過」：立刻到主畫面", True)
    for how in ("click", "Enter", "Escape"):
        page.click("#btn-intro"); page.wait_for_timeout(500)
        if how == "click":
            page.mouse.click(900, 500)
        else:
            page.keyboard.press(how)
        wait_menu(page)
        check(f"重看時按 {how}：跳過", True)
    page.reload(); page.wait_for_timeout(500)
    page.click("#intro-skip")
    wait_menu(page)
    page.reload()
    page.wait_for_function("window.World && World.isIntro()", timeout=5000)
    check("跳過之後再開啟：仍然播放開場（跳過只影響這一次）", page.evaluate("World.isIntro()"))
    page.click("#intro-skip")
    wait_menu(page)
    skip_intro_for_rest(page)

    # ---------- 4. 選角（連貫世界的選角站） ----------
    page.click("#btn-start")
    page.wait_for_function("World.station() === 'count' && !window.__escape.S.worldBusy", timeout=5000)
    page.click(".wcount[data-count='3']")
    page.wait_for_function("World.station() === 'select' && !window.__escape.S.worldBusy", timeout=5000)
    taken = lambda c: page.evaluate(f"document.querySelector(\".sel-char[data-char='{c}']\").classList.contains('taken')")

    def pick(c):
        page.click(f".sel-char[data-char='{c}']", force=True)
        page.wait_for_function(f"document.querySelector(\".sel-char[data-char='{c}']\").classList.contains('taken')", timeout=4000)
    js_pick = lambda c: page.evaluate(f"document.querySelector(\".sel-char[data-char='{c}']\").click()")
    check("選人數 3 → 選角站：四位角色都在、還在同一個世界", page.locator(".sel-char").count() == 4 and active(page) == "screen-world")
    check("輪流選擇：標題提示『玩家 1』，開始鈕停用、重選鈕停用", "玩家 1" in page.inner_text("#select-title") and page.is_disabled("#btn-begin") and page.is_disabled("#btn-chars-undo"))
    check("人數欄位顯示 玩家1／2／3，目前輪到 玩家1", page.locator(".select-slot").count() == 3 and page.locator(".select-slot.now").inner_text() == "玩家1")
    pick("yellow")
    check("玩家 1 點小小礦工：掛上 P1 牌子，欄位顯示角色名稱，輪到玩家 2",
          taken("yellow") and page.inner_text(".sel-char[data-char='yellow'] .wbadge").strip() == "P1" and "小小礦工" in page.inner_text("#select-slots") and "玩家 2" in page.inner_text("#select-title"))
    js_pick("yellow")
    page.wait_for_timeout(300)
    check("已被選走的角色再被點到：沒有效果", "玩家 2" in page.inner_text("#select-title") and page.locator(".select-slot.done").count() == 1)
    pick("red")
    check("玩家 2 選赤帽冒險家 → 輪到玩家 3，開始鈕仍停用", "玩家 3" in page.inner_text("#select-title") and page.is_disabled("#btn-begin") and taken("red"))
    page.click("#btn-chars-undo")
    page.wait_for_timeout(300)
    check("「重選上一位」：玩家 2 的選擇被取消、牌子拿掉", "玩家 2" in page.inner_text("#select-title") and not taken("red") and page.locator(".sel-char[data-char='red'] .wbadge").count() == 0)
    pick("pink")
    pick("red")
    page.wait_for_function("!document.getElementById('btn-begin').disabled", timeout=6000)   # 沒被選的人走進水管後才能開始
    check("三人選完：標題『全員就緒』，開始鈕啟用", "全員就緒" in page.inner_text("#select-title") and not page.is_disabled("#btn-begin"))
    js_pick("green")
    page.wait_for_timeout(300)
    check("人數已滿時再點剩下的角色：沒有效果", not taken("green") and page.locator(".select-slot.done").count() == 3)
    page.screenshot(path=f"{SHOTS}/v110_select_3.png")
    page.evaluate("localStorage.setItem('escape_skip_cutscenes', '1')")       # 過場由 e2e_flow 測，這裡直接開局
    page.click("#btn-begin")
    page.wait_for_selector("#screen-game.active"); page.wait_for_selector(".piece"); C.wait_idle(page)
    chars = page.evaluate("window.__escape.S.state.players.map(p => p.character)")
    check("遊戲依選擇開始：玩家1＝黃、玩家2＝粉、玩家3＝紅", chars == ["yellow", "pink", "red"], chars)
    C.reload_state(page)
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("開場動畫與選角 E2E（V1.10 連貫世界）", suite))
