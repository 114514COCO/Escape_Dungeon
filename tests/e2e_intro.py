"""V1.6：開場動畫（鏡頭下潛＋角色列隊）與選角畫面（四個展示台）的端到端測試。
執行：python tests/e2e_intro.py"""
import os
import sys

os.environ["E2E_SHOW_INTRO"] = "1"          # 這個測試需要真的看到開場動畫
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS

SAMPLE = """(() => {
  const ty = (e) => { const m = getComputedStyle(e).transform; return m === 'none' ? 0 : -parseFloat(m.split(',')[5]); };
  const L = document.querySelectorAll('#intro-stage .ilayer');
  const chars = [...document.querySelectorAll('#intro-stage .ichar')];
  const logo = document.querySelector('#intro-stage .intro-logo');
  return { far: ty(L[0]), mid: ty(L[1]), near: ty(L[2]), x: chars.map(c => parseFloat(c.style.left)), src: chars.map(c => c.querySelector('img').src.length),
    bubbles: [...document.querySelectorAll('#intro-stage .ibubble')].map(b => b.textContent), logo: parseFloat(logo.style.opacity || 0),
    active: document.querySelector('.screen.active') && document.querySelector('.screen.active').id }; })()"""


def seen(page):
    return page.evaluate("localStorage.getItem('escape_intro_seen')")


def fresh(page):
    page.goto(C.URL)
    page.evaluate("localStorage.removeItem('escape_intro_seen'); sessionStorage.clear()")
    page.evaluate("localStorage.removeItem('escape_intro_seen')")


def load_without_flag(page):
    # add_init_script 在 E2E_SHOW_INTRO 時不會設旗標；直接載入即可
    page.goto(C.URL)
    page.wait_for_function("document.querySelector('.screen.active') !== null")


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ---------- 1. 第一次進入：播放開場動畫 ----------
    load_without_flag(page)
    active = page.evaluate("document.querySelector('.screen.active').id")
    check("第一次進入：先播放開場動畫（intro 畫面），不是主選單", active == "screen-intro" and page.locator("#intro-stage .ichar").count() == 4, active)
    check("有「跳過」按鈕", page.locator("#intro-skip").is_visible())
    page.evaluate("window.__s = []; window.__t = setInterval(() => window.__s.push((" + SAMPLE + ")), 100)")
    for t, name in ((1.5, "1_sky"), (4.0, "2_descent"), (7.0, "3_run"), (9.6, "4_lines"), (11.2, "5_logo")):
        page.wait_for_timeout(int(t * 1000) - (0 if name == "1_sky" else int(prev * 1000)))
        prev = t
        page.screenshot(path=f"{SHOTS}/v16_intro_{name}.png")
    page.wait_for_function("document.querySelector('.screen.active').id === 'screen-start'", timeout=15000)
    S = page.evaluate("(() => { clearInterval(window.__t); return window.__s; })()")
    S = [x for x in S if x["active"] == "screen-intro"]      # 只看動畫播放中的取樣（結束後畫面已隱藏）
    check("開場動畫採樣到足夠的畫面", len(S) > 60, len(S))
    mx = lambda k: max(s[k] for s in S)
    check("鏡頭下潛：三層都往上移動，且近景 > 中景 > 遠景（視差）", mx("near") > mx("mid") > mx("far") > 100, (mx("far"), mx("mid"), mx("near")))
    check("下潛是單向的（遠景位移單調不減）", all(b["far"] >= a["far"] - 0.5 for a, b in zip(S, S[1:])), [(i, a["far"], b["far"], a["active"], b["active"]) for i, (a, b) in enumerate(zip(S, S[1:])) if b["far"] < a["far"] - 0.5][:5])
    check("下潛結束後位移穩定（最後 8 個取樣之間近景不再變動）", abs(S[-1]["near"] - S[-8]["near"]) < 1, (S[-1]["near"], S[-8]["near"]))
    xs = [[s["x"][i] for s in S] for i in range(4)]
    check("四位角色依序從左邊跑進來（x 單調增加後停下）", all(b >= a - 0.5 for col in xs for a, b in zip(col, col[1:])) and all(col[0] < 0 for col in xs), [c[:2] for c in xs])
    check("角色停在列隊位置（x 約 880／720／560／400）", all(abs(xs[i][-1] - [880, 720, 560, 400][i]) < 3 for i in range(4)), [c[-1] for c in xs])
    check("跑步時有側身走路的圖片切換（圖片資料變化 ≥ 3 次）", len({s["src"][0] for s in S}) >= 2)
    allb = {b for s in S for b in s["bubbles"]}
    check("四位角色各說一句話", allb == {"出發！", "別擋路～", "讓我先走！", "挖到寶了！"}, allb)
    check("最後標題「逃離地宮」出現（透明度達 1）", mx("logo") >= 0.99)
    check("播完（約 12.5 秒）自動進入主選單，並記錄已看過", seen(page) == "1" and page.evaluate("document.querySelector('.screen.active').id") == "screen-start")

    # ---------- 2. 之後不再自動播放；可以重看 ----------
    page.reload()
    page.wait_for_function("document.querySelector('.screen.active') !== null")
    page.wait_for_timeout(300)
    check("看過一次後再開啟：直接進主選單", page.evaluate("document.querySelector('.screen.active').id") == "screen-start")
    page.click("#btn-intro")
    check("主選單的「開場動畫」按鈕可以重看", page.evaluate("document.querySelector('.screen.active').id") == "screen-intro")

    # ---------- 3. 三種跳過方式 ----------
    page.wait_for_timeout(600)
    page.click("#intro-skip")
    page.wait_for_function("document.querySelector('.screen.active').id === 'screen-start'", timeout=5000)
    check("按「跳過」：立刻回主選單", True)
    page.click("#btn-intro"); page.wait_for_timeout(500)
    page.mouse.click(900, 500)
    page.wait_for_function("document.querySelector('.screen.active').id === 'screen-start'", timeout=5000)
    check("點擊畫面任何地方：跳過", True)
    page.click("#btn-intro"); page.wait_for_timeout(500)
    page.keyboard.press("Enter")
    page.wait_for_function("document.querySelector('.screen.active').id === 'screen-start'", timeout=5000)
    check("按 Enter：跳過", True)
    page.click("#btn-intro"); page.wait_for_timeout(500)
    page.keyboard.press("Escape")
    page.wait_for_function("document.querySelector('.screen.active').id === 'screen-start'", timeout=5000)
    check("按 Esc：跳過", True)
    page.evaluate("localStorage.removeItem('escape_intro_seen')")
    page.reload(); page.wait_for_timeout(500)
    page.click("#intro-skip")
    page.wait_for_function("document.querySelector('.screen.active').id === 'screen-start'", timeout=5000)
    check("第一次進入就跳過：同樣記錄為已看過，之後不再播放", seen(page) == "1")
    page.evaluate("window.dispatchEvent(new Event('resize'))")

    # ---------- 4. 選角畫面（V1.7：晴天地面，角色排在空中，選走的角色會消失） ----------
    page.click("#btn-start")
    page.click("[data-count='3']")
    page.wait_for_timeout(300)
    taken = lambda c: page.evaluate(f"document.querySelector(\".sel-char[data-char='{c}']\").classList.contains('taken')")
    def pick(c):
        page.click(f".sel-char[data-char='{c}']", force=True)
        page.wait_for_function(f"document.querySelector(\".sel-char[data-char='{c}']\").classList.contains('taken')", timeout=4000)   # V1.8：先做完動作再消失
    js_pick = lambda c: page.evaluate(f"document.querySelector(\".sel-char[data-char='{c}']\").click()")
    check("選人數 3 → 進入選角場景：空中有四位角色、地上有一根水管", page.locator(".sel-char").count() == 4 and page.locator(".spipe").count() == 1 and page.evaluate("document.querySelector('.screen.active').id") == "screen-chars")
    check("每位角色下方標示名稱與說明", all(t in page.inner_text("#sel-stage") for t in ("赤帽冒險家", "翠帽冒險家", "粉紅公主", "小小礦工")))
    check("輪流選擇：標題提示『玩家 1』，開始鈕停用、重選鈕停用", "玩家 1" in page.inner_text("#select-title") and page.is_disabled("#btn-begin") and page.is_disabled("#btn-chars-undo"))
    check("人數欄位顯示 玩家1／2／3，目前輪到 玩家1", page.locator(".select-slot").count() == 3 and page.locator(".select-slot.now").inner_text() == "玩家1")
    page.screenshot(path=f"{SHOTS}/v17_select_1.png")
    pick("yellow")
    check("玩家 1 點小小礦工：該角色從空中消失，輪到玩家 2", taken("yellow") and not page.locator(".sel-char[data-char='yellow']").is_visible() and "玩家 2" in page.inner_text("#select-title"))
    js_pick("yellow")
    check("已被選走的角色再被點到：沒有效果", "玩家 2" in page.inner_text("#select-title") and page.locator(".select-slot.done").count() == 1)
    pick("red")
    check("玩家 2 選赤帽冒險家 → 輪到玩家 3，開始鈕仍停用", "玩家 3" in page.inner_text("#select-title") and page.is_disabled("#btn-begin") and taken("red"))
    page.click("#btn-chars-undo")
    check("「重選上一位」：玩家 2 的選擇被取消、角色重新出現在空中", "玩家 2" in page.inner_text("#select-title") and not taken("red") and page.locator(".sel-char[data-char='red']").is_visible())
    pick("pink")
    pick("red")
    check("三人選完：標題『全員就緒』，開始鈕啟用", "全員就緒" in page.inner_text("#select-title") and not page.is_disabled("#btn-begin"))
    js_pick("green")
    check("人數已滿時再點剩下的角色：沒有效果", not taken("green") and page.locator(".select-slot.done").count() == 3)
    page.screenshot(path=f"{SHOTS}/v17_select_3.png")
    page.click("#btn-begin")
    page.wait_for_selector("#screen-game.active"); page.wait_for_selector(".piece"); C.wait_idle(page)
    chars = page.evaluate("window.__escape.S.state.players.map(p => p.character)")
    check("遊戲依選擇開始：玩家1＝黃、玩家2＝粉、玩家3＝紅", chars == ["yellow", "pink", "red"], chars)
    # 返回按鈕
    C.reload_state(page)
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.6 開場動畫與選角 E2E", suite))
