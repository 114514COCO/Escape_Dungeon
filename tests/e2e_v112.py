"""V1.12：地宮背景（排水口漏光＋塵埃、水滴、牢房與眼睛、壁龕與蠟燭、石刻浮雕；沒有窗戶）、
開場結束時球蓋姆不瞬移、主畫面四人隨機順序輕晃、結局後同樣角色重玩的黑方塊轉場 的端到端測試。
執行：python tests/e2e_v112.py（約 2 分鐘）"""
import os
import sys

os.environ["E2E_SHOW_CUTSCENES"] = "1"
os.environ["E2E_SHOW_INTRO"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS
DOCS = os.path.join(C.ROOT, "docs", "screenshots")
os.makedirs(DOCS, exist_ok=True)


def skip_on(page, on):
    if not page.url.startswith("http"):
        page.goto(C.URL)
    page.evaluate("localStorage.setItem('escape_skip_cutscenes', '1')" if on else "localStorage.removeItem('escape_skip_cutscenes')")


# 把某個 CSS 動畫停在指定的進度，讀出那一刻的樣式
AT = """([sel, k, prop]) => [...document.querySelectorAll(sel)].map((e) => { const a = e.getAnimations()[0]; if (!a) return null;
  const d = a.effect.getComputedTiming().duration, delay = a.effect.getTiming().delay || 0;
  let ct = d * k - ((-delay) % d); if (ct < 0) ct += d;
  a.pause(); a.currentTime = ct; const v = getComputedStyle(e)[prop]; a.play(); return v; })"""   # 有負的 animation-delay，要扣回來


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 開場結束：球蓋姆不瞬移 =================
    page.goto(C.URL)
    page.evaluate("sessionStorage.clear(); localStorage.removeItem('escape_skip_intro')")
    page.goto(C.URL)
    page.wait_for_function("window.World && World.isIntro()", timeout=8000)
    page.evaluate("""window.__lak = []; (function f() { const i = World.info(); if (i.lakitu) window.__lak.push([performance.now(), i.lakitu.x, i.lakitu.y, i.introRunning]); if (window.__lak.length < 3000) requestAnimationFrame(f); })()""")
    page.wait_for_function("!World.isIntro() && World.station() === 'menu'", timeout=15000)
    page.wait_for_timeout(800)
    L = page.evaluate("window.__lak")
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")       # 之後直接進主畫面（測試專用開關）
    end = next((i for i, x in enumerate(L) if not x[3]), None)
    win = L[max(0, (end or 0) - 40): (end or 0) + 30]               # 開場最後約 0.7 秒到主畫面之後
    jumps = [((b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5 for a, b in zip(win, win[1:])]
    check("開場結束切到主畫面時，球蓋姆沒有瞬移（相鄰兩格畫面移動 < 12px）", end and jumps and max(jumps) < 12, round(max(jumps), 1) if jumps else None)
    check("開場最後一格的球蓋姆位置＝主畫面的位置", end and abs(L[end - 1][1] - L[end][1]) < 2 and abs(L[end - 1][2] - L[end][2]) < 2, (L[end - 1][1:3], L[end][1:3]) if end else None)

    # ================= 2. 主畫面：四人隨機順序輕晃 =================
    page.wait_for_timeout(300)
    an = page.evaluate("[...document.querySelectorAll('.wactor img')].map((e) => { const cs = getComputedStyle(e); return [cs.animationName, cs.animationDuration, cs.animationDelay]; })")
    check("主畫面：四人都有待機輕晃", all(a[0] == "wbob" for a in an), an)
    check("主畫面：每人的週期不同、起點不同（不會整齊地一起動）", len({a[1] for a in an}) == 4 and len({a[2] for a in an}) >= 3, an)
    tops = []
    for _ in range(40):
        tops.append(page.evaluate("[...document.querySelectorAll('.wactor img')].map((e) => parseFloat(getComputedStyle(e).translate.split(' ')[1] || 0))"))
        page.wait_for_timeout(110)
    spread = max(max(t) - min(t) for t in tops)
    orders = {tuple(sorted(range(4), key=lambda i: t[i])) for t in tops}
    check("主畫面：同一時間四人的高度不同（最多差 > 3px）", spread > 3, round(spread, 1))
    check("主畫面：誰在上誰在下的順序隨時間改變（≥ 4 種順序）", len(orders) >= 4, len(orders))
    # 主畫面的待機小動作（探頭、推擠）會讓角色左右挪一下，所以只檢查：輕晃的動畫在圖片上，角色本身的高度（腳下＝影子）一直在地面
    check("主畫面：輕晃只動圖片，角色與影子留在原位", page.evaluate("World.info().actors.every((a) => Math.abs(a.y - World.GROUND) < 1) && [...document.querySelectorAll('.wactor')].every((e) => getComputedStyle(e).animationName === 'none')"))

    # ================= 3. 地宮背景 =================
    skip_on(page, True)
    g = C.new_game_via_ui(page, 4)
    bg = page.evaluate("""(() => { const q = (s) => document.querySelectorAll('#castle-bg ' + s);
      return { win: q('.bg-window').length + q('.bg-window-beam').length, grate: q('.bg-grate').length, beam: q('.bg-grate-beam').length,
               dust: [...q('.bg-grate-beam')].map((b) => b.querySelectorAll('.bg-dust').length), dustAnim: [...q('.bg-dust')].every((d) => getComputedStyle(d).animationName === 'dustfloat'),
               drip: q('.bg-drip').length, splash: q('.bg-splash').length, cell: q('.bg-cell').length, eyes: q('.bg-cell .bg-eyes').length,
               niche: q('.bg-niche').length, candle: q('.bg-niche .bg-candle').length, relief: q('.bg-relief').length,
               candleCss: getComputedStyle(q('.bg-candle')[0]).animationName + ' ' + getComputedStyle(q('.bg-candle')[0]).animationTimingFunction + ' ' + getComputedStyle(q('.bg-candle')[0]).backgroundSize }; })()""")
    check("地宮沒有窗戶了", bg["win"] == 0, bg)
    check("(1) 天花板排水口：2 個，各漏下一道光", bg["grate"] == 2 and bg["beam"] == 2, bg)
    check("(1) 光裡飄著懸浮的塵埃粒子（每道 ≥10 顆，持續飄動）", all(n >= 10 for n in bg["dust"]) and bg["dustAnim"], bg)
    check("(1) 排水口滴下水滴、在地上濺開", bg["drip"] >= 6 and bg["splash"] == bg["drip"], bg)
    drip_mid = page.evaluate(AT, ["#castle-bg .bg-drip", 0.30, "opacity"])
    drip_late = page.evaluate(AT, ["#castle-bg .bg-drip", 0.70, "opacity"])
    drip_y = page.evaluate(AT, ["#castle-bg .bg-drip", 0.41, "transform"])
    check("(1) 水滴：先掛在排水口、往下掉，落地後消失", all(float(v) > 0.9 for v in drip_mid) and all(float(v) < 0.05 for v in drip_late) and all(v != "none" and float(v.split(",")[5].strip(")")) > 300 for v in drip_y), (drip_mid[:2], drip_late[:2], drip_y[:1]))
    check("(2) 兩側的牢房，各有一雙眼睛", bg["cell"] == 2 and bg["eyes"] == 2, bg)
    e0 = page.evaluate(AT, ["#castle-bg .bg-eyes", 0.30, "opacity"])
    e1 = page.evaluate(AT, ["#castle-bg .bg-eyes", 0.65, "opacity"])
    e2 = page.evaluate(AT, ["#castle-bg .bg-eyes", 0.95, "opacity"])
    check("(2) 眼睛偶爾浮現又消失（平常看不見、浮現一陣子、又消失）", all(float(v) < 0.05 for v in e0 + e2) and all(float(v) > 0.9 for v in e1), (e0, e1, e2))
    blink = page.evaluate(AT, ["#castle-bg .bg-eyes", 0.69, "transform"])
    check("(2) 浮現時會眨眼", all(v != "none" and abs(float(v.split(",")[3])) < 0.3 for v in blink), blink)
    check("(5) 兩個墓穴壁龕（骷髏頭），各點著一根蠟燭", bg["niche"] == 2 and bg["candle"] == 2, bg)
    check("(5) 蠟燭燃燒動畫（4 幀火焰）", bg["candleCss"].startswith("candleburn steps(4") and bg["candleCss"].endswith("120px 78px"), bg["candleCss"])
    check("(6) 石刻浮雕（兩塊）", bg["relief"] == 2, bg)
    page.evaluate("document.querySelectorAll('#castle-bg .bg-eyes').forEach((e) => { const a = e.getAnimations()[0]; const d = a.effect.getComputedTiming().duration; let ct = d * 0.65 - ((-(a.effect.getTiming().delay || 0)) % d); if (ct < 0) ct += d; a.pause(); a.currentTime = ct; })")
    page.wait_for_timeout(300)
    page.screenshot(path=f"{DOCS}/v112_dungeon_bg.png")
    page.evaluate("document.querySelectorAll('#castle-bg .bg-eyes').forEach((e) => e.getAnimations()[0].play())")

    # ================= 4. 結局後同樣角色再玩一次：黑方塊轉場＋水管進場 =================
    C.prep(g, dice=[2], p0=38)
    g.players[1]["position"] = 29; g.players[2]["position"] = 20; g.players[3]["position"] = 12
    g.item_cells = set(); g.hidden = {}
    C.reload_state(page)
    C.roll(page); page.click("#btn-move", force=True)
    page.wait_for_selector("#victory:not([hidden])", timeout=30000)
    skip_on(page, False)
    chars = page.evaluate("window.__escape.S.state.players.map((p) => p.character)")
    C.start_sampling(page, """[!document.getElementById('transition').hidden, document.querySelector('.screen.active').id,
      [...document.querySelectorAll('#transition-card .tr-life')].map((l) => l.dataset.char), !!document.querySelector('.entry-pipe')]""", step=40)
    page.click("#btn-again")
    page.wait_for_function("document.querySelector('#screen-game.active') && !window.__escape.S.cutscene && !window.__escape.S.busy && document.getElementById('transition').hidden", timeout=40000)
    S = C.stop_sampling(page)
    cov = [i for i, x in enumerate(S) if x[0]]
    sw = next((i for i, x in enumerate(S) if x[1] == "screen-game"), None)
    check("結局後「再玩一次」：先黑方塊蓋住、在黑幕後換回遊戲畫面、再消失", cov and sw is not None and cov[0] < sw <= cov[-1], (cov[:1], sw, cov[-1:] if cov else None))
    check("「再玩一次」轉場顯示同樣的角色 x1", any(x[2] == chars for x in S), chars)
    check("「再玩一次」之後：水管進場，大家回到起點", any(x[3] for x in S) and all(p["position"] == 1 for p in C.server_game().players)
          and page.locator("#board .tile.cell").count() == 40)
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.12 地宮背景／球蓋姆不瞬移／隨機輕晃／重玩轉場 E2E", suite))
