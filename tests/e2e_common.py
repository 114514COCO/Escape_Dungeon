"""端到端測試共用工具（Playwright + Chromium，伺服器在同一個程序的執行緒中啟動）。"""
import logging
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.pop("ESCAPE_DEBUG", None)
os.environ.pop("ESCAPE_DISABLE_CHEAT", None)

from playwright.sync_api import sync_playwright  # noqa: E402,F401
from werkzeug.serving import make_server  # noqa: E402

import app as app_module  # noqa: E402
from tests.helpers import FakeRng  # noqa: E402

logging.getLogger("werkzeug").setLevel(logging.ERROR)
PORT = 5077
URL = f"http://127.0.0.1:{PORT}/"
SHOTS = os.environ.get("SHOTS", "/tmp/shots")
os.makedirs(SHOTS, exist_ok=True)

CHEAT_KEYS = ["ArrowUp", "ArrowUp", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "b", "a"]   # V1.13：↑↑↓↓←→←→BA
OLD_CHEAT_KEYS = ["ArrowUp", "ArrowDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "a", "b", "a", "b"]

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
    return list(app_module.store._games.values())[-1]


def new_game_via_ui(page, n):
    page.goto(URL)
    page.evaluate("sessionStorage.clear()")
    page.goto(URL)
    open_select(page, n)
    pick_default(page, n)
    page.click("#btn-begin")
    page.wait_for_selector("#screen-game.active")
    page.wait_for_selector(".piece")
    g = server_game()
    g.rng = FakeRng([])
    wait_idle(page)
    return g


def open_select(page, n):
    """V1.10 連貫世界：主畫面按「開始遊戲」→ 角色退到站位 → 頂 n 人的 ？方塊 → 選角站。"""
    page.wait_for_function("window.World && World.station() === 'menu' && !World.isIntro() && !window.__escape.S.worldBusy", timeout=15000)
    page.click("#btn-start")
    page.wait_for_function("World.station() === 'count' && !window.__escape.S.worldBusy", timeout=15000)
    page.click(f".wcount[data-count='{n}']")
    page.wait_for_function("World.station() === 'select' && !window.__escape.S.worldBusy", timeout=15000)


def pick(page, chars):
    """依序點選角色；每位都等他做完招牌手勢、掛上牌子再點下一位。"""
    for c in chars:
        page.click(f".sel-char[data-char='{c}']", force=True)
        page.wait_for_function(f"document.querySelector(\".sel-char[data-char='{c}']\").classList.contains('taken')", timeout=5000)


def pick_default(page, n):
    """選角：玩家 1..n 依序點選 紅、綠、粉、黃（V1.10：在連貫場景的選角站）。"""
    page.wait_for_function("window.World && World.station() === 'select'", timeout=15000)
    pick(page, ["red", "green", "pink", "yellow"][:n])


def prep(g, dice=(), cur=0, **pos):
    """直接設定引擎狀態（之後 reload 讓畫面同步）。"""
    g.rng.dice = list(dice)
    g.hidden = {}
    g.item_cells = set()
    g.portals = {}
    g.current = cur
    g.phase = "await_roll"
    g.pending = None
    for k, v in pos.items():
        if k.startswith("p") and k[1:].isdigit():
            g.players[int(k[1:])]["position"] = v


def wait_idle(page, timeout=40000):
    page.wait_for_function("() => { const e = window.__escape; return e && e.S.state && !e.S.busy && !e.S.animating && e.camSettled(); }", timeout=timeout)
    page.wait_for_timeout(80)


def reload_state(page):
    """重新整理頁面以同步引擎狀態（接續遊戲：輪到玩家的行動階段，不經過開局全圖）。"""
    page.reload()
    page.wait_for_selector(".piece")
    wait_idle(page)
    page.wait_for_timeout(300)
    wait_idle(page)


def shown(page, sel):
    """元素是否「顯示中」（看 hidden 屬性；定位用的 0x0 容器不能用 Playwright 的 is_visible）。"""
    return page.evaluate("(s) => { const e = document.querySelector(s); return !!e && !e.hidden; }", sel)


def cam(page):
    return page.evaluate("window.__escape.camMode()")


def ui(page, expr):
    return page.evaluate(f"(() => {{ const S = window.__escape.S; return {expr}; }})()")


def click_blank(page):
    """點擊地圖上的「無效處」（城堡背景）。"""
    page.mouse.click(70, 640)
    page.wait_for_timeout(120)


def roll(page):
    """點頭上的骰子兩次：第一次開始轉動，第二次讓它停下來。"""
    page.wait_for_selector("#dice-ui:not([hidden])")
    page.click("#dice-ui", force=True)
    page.wait_for_function("window.__escape.S.ui.dice.mode === 'spin'")
    page.click("#dice-ui", force=True)
    page.wait_for_function("window.__escape.S.state.phase !== 'await_roll' && !window.__escape.S.busy", timeout=30000)
    wait_idle(page)


def center(page, sel):
    return page.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2, r.left, r.top, r.right, r.bottom]; }", sel)


def toast_text(page):
    return page.evaluate("[...document.querySelectorAll('#toasts .toast')].map(t => t.textContent).join('|')")


def start_sampling(page, expr, step=25):
    page.evaluate("""([expr, step]) => { const f = new Function('return (' + expr + ')'); if (window.__sam) window.__sam.stop = true; const sam = {data: [], stop: false}; window.__sam = sam;
      (async () => { while (!sam.stop) { try { sam.data.push(f()); } catch (e) { sam.data.push('ERR:' + e); }
        await new Promise(r => setTimeout(r, step)); } })(); }""", [expr, step])


def stop_sampling(page):
    return page.evaluate("() => { window.__sam.stop = true; return window.__sam.data; }")


def piece_cell(page, pid):
    return page.evaluate("""(pid) => { const r = window.__escape.S.renderer; const p = r.pos[pid];
      for (const [n, c] of Object.entries(r.cellCoord)) if (c.row === p.row && c.col === p.col) return +n; return null; }""", pid)


def run_suite(name, fn):
    srv = Server()
    srv.start()
    time.sleep(0.5)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
        if not os.environ.get("E2E_SHOW_INTRO"):
            ctx.add_init_script("try { localStorage.setItem('escape_skip_intro', '1'); } catch (e) {}")    # 其他測試略過開場動畫（測試專用開關）
        if not os.environ.get("E2E_SHOW_CUTSCENES"):
            ctx.add_init_script("try { localStorage.setItem('escape_skip_cutscenes', '1'); } catch (e) {}")  # 其他測試略過選角過場／轉場／水管進場／結局動畫
        page = ctx.new_page()
        page.on("console", lambda m: console_problems.append(m.text) if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: console_problems.append("pageerror: " + str(e)))
        try:
            fn(page)
        finally:
            browser.close()
            srv.srv.shutdown()
    failed = [r for r in results if not r[1]]
    print(f"\n=== {name}：{len(results) - len(failed)}/{len(results)} 通過 ===")
    problems = [c for c in console_problems if "404" not in c]
    print("瀏覽器 console 錯誤/警告：", problems or "無")
    for n, _, d in failed:
        print("失敗：", n, d)
    return 1 if failed or problems else 0
