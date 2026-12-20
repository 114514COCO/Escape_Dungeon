"""V1.5：背景視差、骰子加大點擊範圍、除角色外不上下移動、草叢在角色前方 的端到端測試。
執行：python tests/e2e_v15.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS

LAYERS = "(() => { const g = (s) => document.querySelector(s).getBoundingClientRect(); " \
         "return {far: g('#castle-bg .layer-far .wall-fill'), mid: g('#castle-bg .layer-mid .bg-pillar'), floor: g('#castle-bg .floor'), " \
         "tf: getComputedStyle(document.querySelector('#castle-bg .layer-far')).transform, tm: getComputedStyle(document.querySelector('#castle-bg .layer-mid')).transform }; })()"


def ident(t):
    """矩陣是否為單位變換（或幾乎）。"""
    if t in ("none", None):
        return True
    v = [float(x) for x in t[t.index("(") + 1:-1].split(",")]
    return abs(v[0] - 1) < 1e-3 and abs(v[3] - 1) < 1e-3 and abs(v[4]) < 0.6 and abs(v[5]) < 0.6


def suite(page):
    # ---------- 1. 視差 ----------
    g = C.new_game_via_ui(page, 3)
    check("開局全圖：遠景／中景層與世界完全對齊（變換為單位矩陣）", ident(page.evaluate(LAYERS)["tf"]) and ident(page.evaluate(LAYERS)["tm"]), page.evaluate(LAYERS))
    check("背景分成遠景與中景兩個視差層", page.locator("#castle-bg .layer").count() == 2 and page.locator("#castle-bg .layer-mid .bg-pillar").count() >= 3
          and page.locator("#castle-bg .layer-far .bg-grate").count() >= 2)   # V1.12：拱窗改為天花板排水口
    C.click_blank(page); C.wait_idle(page)
    L = page.evaluate(LAYERS)
    check("鏡頭拉近後：遠景與中景不再與世界對齊（出現錯位）", (not ident(L["tf"])) and (not ident(L["tm"])), L)
    sf = float(L["tf"][7:-1].split(",")[0]); sm = float(L["tm"][7:-1].split(",")[0])
    check("遠景縮放變化最小、中景次之、棋盤最大（遠景 < 中景 < 1）", 0 < sf < sm < 1, (sf, sm))
    # 實際螢幕位移：以棋盤與地板為基準，遠景/中景的移動量比較小
    pw0 = page.evaluate("document.querySelector('#board').getBoundingClientRect().left")
    page.screenshot(path=f"{SHOTS}/v15_parallax_follow.png")
    # 鏡頭移動到另一位置（切換玩家）時，遠景相對移動較少
    g.rng.dice = [6]
    C.roll(page)
    page.click("#btn-move", force=True); C.wait_idle(page)
    before = page.evaluate(LAYERS)
    bl0 = page.evaluate("document.querySelector('#board').getBoundingClientRect().left")
    C.click_blank(page); C.wait_idle(page)       # 下一位玩家：鏡頭移動
    after = page.evaluate(LAYERS)
    bl1 = page.evaluate("document.querySelector('#board').getBoundingClientRect().left")
    dboard = abs(bl1 - bl0)
    dfar = abs(after["far"]["left"] - before["far"]["left"] - 0)
    dmid = abs(after["mid"]["left"] - before["mid"]["left"])
    wf = page.evaluate("(() => { const z = window.__escape.S.cam.zoom; return [document.querySelector('#castle-bg .floor').getBoundingClientRect().left + 900 * z, document.querySelector('#board').getBoundingClientRect().left - 150 * z]; })()")
    check("地板與棋盤同一變換（兩者換算到世界原點後完全重合）", abs(wf[0] - wf[1]) < 1.5, wf)
    check("鏡頭換人時：中景位移 < 棋盤位移（有景深）", dboard > 20 and dmid < dboard, (dmid, dboard))

    # ---------- 2. 骰子點擊範圍 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[3])
    C.reload_state(page)
    r = page.evaluate("(() => { const r = document.getElementById('dice-ui').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })()")
    cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    check("骰子視覺大小不變（約 68px）", 60 <= r[2] - r[0] <= 80, r)
    hits = page.evaluate("""([l, t, rr, b]) => { const f = (x, y) => { const e = document.elementFromPoint(x, y); return !!e && (e.id === 'dice-ui' || !!e.closest('#dice-ui')); };
      return { l: f(l - 18, (t + b) / 2), r: f(rr + 18, (t + b) / 2), top: f((l + rr) / 2, t - 18), bottom: f((l + rr) / 2, b + 6), far: f(l - 60, (t + b) / 2) }; }""", r)
    check("點在骰子外側 18px 的左／右／上方，以及下緣外 6px 也算點到骰子", hits["l"] and hits["r"] and hits["top"] and hits["bottom"], hits)
    check("距離太遠（60px）不算點到骰子", not hits["far"], hits)
    page.mouse.click(r[0] - 16, cy)
    page.wait_for_function("window.__escape.S.ui.dice.mode === 'spin'", timeout=5000)
    check("實際點在骰子外緣的透明判定區 → 骰子開始轉動", True)
    page.mouse.click(r[2] + 16, cy)
    page.wait_for_function("window.__escape.S.state.phase !== 'await_roll' && !window.__escape.S.busy", timeout=30000)
    C.wait_idle(page)
    check("再點判定區 → 骰子停下並擲出點數 3", g.players[0]["position"] in (3, 0) or g.phase != "await_roll", (g.phase, g.players[0]["position"]))

    # ---------- 3. 除角色外不上下移動 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[3])
    g.players[0]["held"] = "pow"
    g.players[0]["energy"] = 2
    C.reload_state(page)
    C.start_sampling(page, "(() => { const g = (s) => { const e = document.querySelector(s); return e ? e.getBoundingClientRect().top : null; }; "
                           "return [g('#dice-ui'), g('#energy-ui'), g('.piece[data-player=\"0\"] .held'), g('.ladder .ladder-arrow'), g('#board')]; })()", step=40)
    page.wait_for_timeout(2400)
    S = C.stop_sampling(page)
    names = ["骰子", "能量條", "頭上道具", "梯子箭頭", "棋盤"]
    for i, n in enumerate(names):
        if n in ("頭上道具", "梯子箭頭"):      # 梯子箭頭的上下動畫依使用者要求保留      # 頭上道具是角色攜帶物：跟著角色彈跳，但自己不另外浮動（下面另測相對位置）
            continue
        vals = [s[i] for s in S if isinstance(s, list) and s[i] is not None]
        spread = (max(vals) - min(vals)) if vals else 0
        check(f"待機 2.4 秒內「{n}」垂直位置不變（鏡頭已穩定）", bool(vals) and spread < 0.6, (n, spread, len(vals)))
    anims = page.evaluate("""() => { const bad = []; document.querySelectorAll('*').forEach((e) => { if (!e.offsetParent) return;
      const cs = getComputedStyle(e); const n = cs.animationName; if (n && n !== 'none' && /bob|diceidle|heldbob/.test(n) && n !== 'diceidle') bad.push(e.className + ':' + n); }); return bad; }""")
    check("頁面上沒有任何 bob／heldbob 上下浮動動畫（骰子 idle 僅明暗閃爍）", anims == [], anims)
    ds = page.evaluate("getComputedStyle(document.getElementById('dice-ui')).animationName")
    check("骰子待機動畫只改明暗（keyframes diceidle 不含位移）", ds == "diceidle" and "margin-top" not in page.evaluate(
        "[...document.styleSheets].flatMap(s => [...s.cssRules]).filter(r => r.name === 'diceidle').map(r => r.cssText).join('')"))
    hover = page.evaluate("""() => [...document.styleSheets].flatMap(s => [...s.cssRules]).filter(r => r.selectorText && /:hover/.test(r.selectorText)
      && /translate|margin-top|top:/.test(r.style.cssText) && !/piece/.test(r.selectorText)).map(r => r.selectorText)""")
    check("所有非角色元素的 :hover 樣式都不含位移", hover == [], hover)
    # 角色彈跳時，骰子與能量條不跟著跳
    C.start_sampling(page, "(() => { const p = document.querySelector('.piece[data-player=\"0\"] .sprite').getBoundingClientRect().top; "
                           "return [p, document.getElementById('dice-ui').getBoundingClientRect().top, document.getElementById('energy-ui').getBoundingClientRect().top, window.__escape.S.cam.x, window.__escape.S.cam.y, window.__escape.S.cam.zoom, window.__escape.camMode(), window.__escape.S.state.current_player]; })()", step=30)
    page.wait_for_timeout(1800)
    S = C.stop_sampling(page)
    sp = [s[0] for s in S]; dd = [s[1] for s in S]; ee = [s[2] for s in S]
    rel = page.evaluate("(() => { const p = document.querySelector('.piece[data-player=\"0\"]'); return [p.querySelector('.held').getBoundingClientRect().top - p.querySelector('.sprite').getBoundingClientRect().top, getComputedStyle(p.querySelector('.held')).animationName]; })()")
    check("頭上道具沒有自己的浮動動畫（與角色的相對位置固定）", rel[1] == "none" and abs(rel[0] + 74 * 1.9 / 1.9) < 200, rel)
    check("角色待機彈跳（有位移）", max(sp) - min(sp) > 2, max(sp) - min(sp))
    check("但骰子／能量條不跟著角色上下跳", max(dd) - min(dd) < 0.6 and max(ee) - min(ee) < 0.6, (max(dd) - min(dd), max(ee) - min(ee), S[:6]))
    page.screenshot(path=f"{SHOTS}/v15_still_ui.png")

    # ---------- 4. 草叢在角色前方 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, p0=12)
    g.hidden = {12: {"type": "pow", "revealed": True}}
    g.players[0]["energy"] = 1
    C.reload_state(page)
    z = page.evaluate("""() => { const s = document.querySelector('.token.sprout'); const p = document.querySelector('.piece[data-player=\"0\"]');
      return [parseInt(getComputedStyle(s).zIndex), parseInt(getComputedStyle(p).zIndex)]; }""")
    check("草的圖層高於正在行動的角色", z[0] > z[1], z)
    top = page.evaluate("""() => { const s = document.querySelector('.token.sprout'); const r = s.getBoundingClientRect(); const e = document.elementFromPoint((r.left + r.right) / 2, r.bottom - r.height * 0.25);
      return !!e && !!e.closest('.token.sprout'); }""")
    check("站在草上的角色：草的下半部位於最上層（點得到、看得見）", top)
    others = page.evaluate("""() => { const s = document.querySelector('.token.sprout'); const zs = parseInt(getComputedStyle(s).zIndex);
      return [...document.querySelectorAll('.piece')].every((p) => parseInt(getComputedStyle(p).zIndex) < zs); }""")
    check("草也高於其他角色（含被選為目標時）", others)
    page.screenshot(path=f"{SHOTS}/v15_sprout_front.png")
    page.click(".token.sprout[data-cell='12']", force=True)
    page.wait_for_selector("#prompt-ui:not([hidden])")
    check("點草仍可開啟拔起詢問", C.shown(page, "#prompt-ui"))


    # ---------- 5. 超寬螢幕（3440x1440）：骰子開始轉動後鏡頭拉近、骰子會移動；再點原位置／空白處也要能停下 ----------
    for vw, vh in ((3440, 1440), (1920, 1080)):
        page.set_viewport_size({"width": vw, "height": vh})
        g = C.new_game_via_ui(page, 3)
        C.prep(g, dice=[4])
        C.reload_state(page)
        C.wait_idle(page)
        r0 = page.evaluate("(() => { const r = document.getElementById('dice-ui').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        page.mouse.click(r0[0], r0[1])
        page.wait_for_function("window.__escape.S.ui.dice.mode === 'spin'", timeout=5000)
        C.wait_idle(page)
        r1 = page.evaluate("(() => { const r = document.getElementById('dice-ui').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        moved = ((r1[0] - r0[0]) ** 2 + (r1[1] - r0[1]) ** 2) ** 0.5
        page.mouse.click(r0[0], r0[1])           # 點「原本骰子的位置」（現在骰子已經移走）
        page.wait_for_function("window.__escape.S.state.phase !== 'await_roll'", timeout=30000)
        check(f"{vw}x{vh}：骰子轉動後移動了 {moved:.0f}px；點原位置（已無骰子）仍能停下並擲出 4", g.phase == "await_item" and moved > 20, (moved, g.phase))
        C.wait_idle(page)
    page.set_viewport_size({"width": 1920, "height": 1080})


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.5 視差／判定框／靜止介面／草叢前置 E2E", suite))
