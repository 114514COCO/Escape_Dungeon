"""V1.7：骰子停止、移動箭頭方向、？方塊頂撞、選角過場＋轉場＋水管進場、結局 的端到端測試。
執行：python tests/e2e_v17.py（約 3～4 分鐘，會實際播放所有過場動畫）"""
import os
import sys

os.environ["E2E_SHOW_CUTSCENES"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS


def skip_on(page, on):
    if not page.url.startswith("http"):
        page.goto(C.URL)
    page.evaluate("localStorage.setItem('escape_skip_cutscenes', '1')" if on else "localStorage.removeItem('escape_skip_cutscenes')")


def quick_game(page, n):
    skip_on(page, True)
    g = C.new_game_via_ui(page, n)
    return g


def texts_seen(samples, key="bubbles"):
    return {t for s in samples if isinstance(s, dict) for t in s.get(key, [])}


SCENE_SAMPLE = """(() => ({
  bubbles: [...document.querySelectorAll('.sbubble, #board .bubble')].map(b => b.textContent),
  team: document.querySelectorAll('.actor.team').length,
  world: (() => { const w = document.querySelector('#sel-stage .sworld'); if (!w) return null; const m = getComputedStyle(w).transform; return m === 'none' ? 0 : parseFloat(m.split(',')[4]); })(),
  block: document.querySelectorAll('.sblock').length,
  tr: !document.getElementById('transition').hidden,
  card: [...document.querySelectorAll('#transition-card .pixel-text')].map(c => c.dataset.text),
  lives: [...document.querySelectorAll('#transition-card .tr-life')].map(l => l.dataset.char),
  screen: document.querySelector('.screen.active') && document.querySelector('.screen.active').id,
  pipe: document.querySelectorAll('.entry-pipe').length,
  off: document.querySelectorAll('#board .piece.offstage').length,
  lying: document.querySelectorAll('#board .piece.lying').length,
}))()"""


def run_cutscene(page, order, shot_prefix=None):
    skip_on(page, False)
    page.evaluate("sessionStorage.clear()")            # 不要接續上一局
    page.goto(C.URL)
    page.click("#btn-start"); page.click(f"[data-count='{len(order)}']")
    page.wait_for_timeout(300)
    for c in order:
        page.click(f".sel-char[data-char='{c}']", force=True)
    page.wait_for_function(f"document.querySelectorAll('.sel-char.taken').length >= {len(order)}", timeout=5000)
    C.start_sampling(page, SCENE_SAMPLE, step=80)
    page.click("#btn-begin")
    if shot_prefix:
        for t in (2.5, 8.5, 13.6):
            page.wait_for_timeout(int(t * 1000) - (0 if t == 2.5 else int(prev * 1000)))
            prev = t
            page.screenshot(path=f"{SHOTS}/{shot_prefix}_{t:04.1f}.png")
    page.wait_for_function("document.querySelector('#screen-game.active') && !window.__escape.S.busy && !window.__escape.S.cutscene && document.getElementById('transition').hidden", timeout=60000)
    return C.stop_sampling(page)


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 骰子：轉動中按下任何位置（含骰子本身）就停 =================
    g = quick_game(page, 2)
    C.prep(g, dice=[3]); C.reload_state(page)
    r = page.evaluate("(() => { const r = document.getElementById('dice-ui').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    page.mouse.click(r[0], r[1])
    page.wait_for_function("window.__escape.S.ui.dice.mode === 'spin'")
    pip0 = page.evaluate("(() => { window.__pip = document.querySelector('#dice-ui .pip'); return !!window.__pip; })()")
    page.wait_for_timeout(400)
    check("轉動中點點原地更新，不重建 DOM（按下的那顆點點不會被移除）", pip0 and page.evaluate("window.__pip.isConnected"))
    C.wait_idle(page)
    r = page.evaluate("(() => { const p = document.querySelector('#dice-ui .pip.on') || document.querySelector('#dice-ui .pip'); const r = p.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    page.mouse.move(r[0], r[1]); page.mouse.down()
    page.wait_for_timeout(160)                     # 慢慢放開（模擬真人點擊；骰子這段時間持續轉動、換面）
    page.mouse.up()
    page.wait_for_function("window.__escape.S.state.phase === 'await_item'", timeout=15000)
    check("轉動中直接按在骰子的點點上（慢慢放開）→ 停下並擲出", g.phase == "await_item")
    C.wait_idle(page)
    check("停下時沒有連帶觸發其他功能（沒有切到全圖）", not page.evaluate("window.__escape.S.ui.overview"))
    g = quick_game(page, 2)
    C.prep(g, dice=[2]); C.reload_state(page)
    C.click_blank(page)
    check("待機時點空白處：仍是查看全圖（不會開始轉動）", page.evaluate("window.__escape.S.ui.overview") and page.evaluate("window.__escape.S.ui.dice.mode") == "idle")
    C.click_blank(page); C.wait_idle(page)
    page.click("#dice-ui", force=True)
    page.wait_for_function("window.__escape.S.ui.dice.mode === 'spin'")
    page.mouse.click(30, 300)
    page.wait_for_function("window.__escape.S.state.phase === 'await_item'", timeout=15000)
    check("轉動中按畫面最左邊的空白處 → 停下並擲出", g.phase == "await_item")
    C.wait_idle(page)

    # ================= 2. 移動鈕：依層級方向顯示 → / ← =================
    cases = [(3, 2, "right", "第 1 層（往右）"), (13, 2, "left", "第 2 層（往左）"), (24, 2, "right", "第 3 層（往右）"),
             (33, 2, "left", "第 4 層（往左）"), (11, 2, "left", "第 2 層起點（往左）"), (21, 3, "right", "第 3 層起點（往右）")]   # 10／20／30 改為 ↑（見 e2e_v19）
    for pos, dice, want, name in cases:
        g = quick_game(page, 2)
        C.prep(g, dice=[dice], p0=pos); g.players[0]["energy"] = 3      # 有能量才會停在「使用道具／直接移動」階段
        C.reload_state(page)
        C.roll(page)
        page.wait_for_selector("#actions-ui:not([hidden])", state="attached")
        d = page.evaluate("[document.getElementById('btn-move').dataset.dir, document.getElementById('btn-move').classList.contains('dir-left'), getComputedStyle(document.querySelector('#btn-move img')).transform]")
        mirrored = d[2] not in ("none", "matrix(1, 0, 0, 1, 0, 0)")
        check(f"移動鈕：{name} → {'←' if want == 'left' else '→'}", d[0] == want and d[1] == (want == "left") and mirrored == (want == "left"), d)
        if pos == 13:
            page.screenshot(path=f"{SHOTS}/v17_move_left.png")

    # ================= 3. ？方塊：升起 → 頂撞 → 噴出道具 → 消失 =================
    g = quick_game(page, 2)
    C.prep(g, dice=[3], p0=1); g.item_cells = {4}; g.players[0]["energy"] = 3
    C.reload_state(page)
    before = sum(g.players[0]["items"].values())
    C.roll(page)
    C.start_sampling(page, """(() => { const q = document.querySelector('.token.qblock[data-cell="4"]'); const p = document.querySelector('.piece[data-player="0"] .sprite');
      return { q: q ? q.getBoundingClientRect().top : null, bump: !!document.querySelector('.token.qblock.bumping'), pop: [...document.querySelectorAll('.pickup-pop img')].length,
               head: p.getBoundingClientRect().top, qb: q ? q.getBoundingClientRect().bottom : null }; })()""", step=30)
    page.click("#btn-move", force=True)
    C.wait_idle(page, 30000)
    S = C.stop_sampling(page)
    bump = [x for x in S if x["bump"] and x["q"] is not None]
    check("？方塊：抵達後方塊升起（畫面上的位置往上移動）", len(bump) > 3 and min(x["q"] for x in bump) < bump[0]["q"] - 20, (len(bump), bump[:1]))
    check("？方塊：升到角色頭頂上方", any(x["qb"] is not None and x["qb"] <= x["head"] + 4 for x in bump))
    check("？方塊：角色跳起頂撞（頭頂一度接近方塊下緣）", any(x["qb"] is not None and abs(x["head"] - x["qb"]) < 30 for x in bump), [round(x["head"] - x["qb"]) for x in bump if x["qb"]][:20])
    check("？方塊：向上噴出將獲得的道具圖示", any(x["pop"] for x in S))
    check("？方塊：最後消失，玩家獲得 1 個道具", page.locator(".token.qblock[data-cell='4']").count() == 0 and sum(g.players[0]["items"].values()) == before + 1 and 4 not in g.item_cells)

    # ================= 4. 終點標示 =================
    check("終點（第 40 格）改為往上長出地圖外的藤蔓，並明確標示「終點」", page.locator(".goal-vine").count() == 1 and "終點" in page.inner_text(".goal-sign")
          and page.evaluate("document.querySelector('.goal-vine').getBoundingClientRect().top < document.getElementById('board').getBoundingClientRect().top"))
    check("地圖上不再有終點城堡圖示", "終點城堡" not in page.inner_text("#board"))

    # ================= 5. 選角過場（3 人） =================
    S = run_cutscene(page, ["pink", "red", "yellow"], "v17_cut3")
    seen = texts_seen(S)
    check("過場：選好的三位依序從水管冒出來（場景中出現 3 位隊員）", max(s["team"] for s in S) == 3)
    xs = [s["world"] for s in S if s["world"] is not None]
    check("過場：鏡頭拉到右邊的浮空金幣平台再拉回來", xs and min(xs) < xs[0] - 1200 and xs[-1] > min(xs) + 300, (xs[:1], min(xs) if xs else None))
    check("過場：第一位（公主，隊伍裡有小小礦工）說「搬！蘑菇頭快搬！搬金幣！」", "搬！蘑菇頭快搬！搬金幣！" in seen, seen)
    check("過場：第一位頂到隱形金幣磚塊（磚塊現形）並顯示「（氣笑了）」", any(s["block"] for s in S) and "（氣笑了）" in seen)
    check("過場（3 人）：第二位煞住（好險……），第三位煞不住撞上去", "好險……" in seen and "煞不住啦！" in seen and "呼～" not in seen, seen)
    check("轉場：黑色方塊填滿畫面，顯示 ESCAPE DUNGEON", any(s["tr"] for s in S) and any("ESCAPE DUNGEON" in s["card"] for s in S))
    lives = [s["lives"] for s in S if s["lives"]]
    check("轉場：依選擇順序顯示每位玩家的角色 x1", lives and lives[0] == ["pink", "red", "yellow"] and any("x 1" in s["card"] for s in S), lives[:1])
    check("進場：地圖左上角降下水管，玩家掉出來摔在地上", any(s["pipe"] for s in S) and any(s["lying"] >= 1 for s in S) and any(s["off"] == 3 for s in S))
    g = C.server_game()
    check("進場結束：三位都站在起點、水管收回、可以開始遊戲", page.locator(".entry-pipe").count() == 0 and page.locator("#board .piece.offstage").count() == 0
          and all(p["position"] == 1 for p in g.players) and C.piece_cell(page, 0) == 1 and C.piece_cell(page, 2) == 1)
    check("進場結束：遊戲角色與選擇順序一致", [p["character"] for p in g.players] == ["pink", "red", "yellow"])
    page.screenshot(path=f"{SHOTS}/v17_after_entry.png")

    # 2 人與 4 人的變化
    S = run_cutscene(page, ["green", "yellow"])
    seen = texts_seen(S)
    check("過場（2 人）：第二位來不及煞車直接掉下去（哇啊！），沒有人煞住", "哇啊！" in seen and "好險……" not in seen, seen)
    S = run_cutscene(page, ["red", "green", "pink", "yellow"], "v17_cut4")
    seen = texts_seen(S)
    check("過場（4 人）：第二、三位煞住（好險……／呼～），第四位撞上去", {"好險……", "呼～", "煞不住啦！"} <= seen, seen)
    check("過場（4 人）：轉場顯示四位 x1，最後四位都在起點", any(s["lives"] == ["red", "green", "pink", "yellow"] for s in S) and all(p["position"] == 1 for p in C.server_game().players))

    # 跳過
    skip_on(page, False)
    page.evaluate("sessionStorage.clear()")
    page.goto(C.URL)
    page.click("#btn-start"); page.click("[data-count='2']"); page.wait_for_timeout(200)
    for c in ("red", "pink"):
        page.click(f".sel-char[data-char='{c}']", force=True)
    page.wait_for_function("document.querySelectorAll('.sel-char.taken').length >= 2", timeout=5000)
    page.click("#btn-begin"); page.wait_for_timeout(1500)
    check("過場中有「跳過」按鈕", page.locator("#sel-skip").is_visible())
    import time as _t
    t0 = _t.time()
    page.click("#sel-skip")
    page.wait_for_function("document.querySelector('#screen-game.active') && !window.__escape.S.busy && !window.__escape.S.cutscene", timeout=30000)
    check("按跳過：直接進入轉場與水管進場（不用看完過場）", _t.time() - t0 < 14, round(_t.time() - t0, 1))

    # ================= 6. 結局 =================
    skip_on(page, True)
    g = C.new_game_via_ui(page, 4)
    C.prep(g, dice=[2], p0=38)
    g.players[1]["position"] = 29; g.players[2]["position"] = 20; g.players[3]["position"] = 12
    g.item_cells = set(); g.hidden = {}
    C.reload_state(page)
    skip_on(page, False)
    C.roll(page)
    C.start_sampling(page, """(() => ({ off0: document.querySelector('.piece[data-player="0"]').classList.contains('offstage'),
      thw: [...document.querySelectorAll('#board .token.thwomp')].map(t => +t.dataset.cell),
      p1x: parseFloat(document.querySelector('.piece[data-player="1"]').style.left), lying: document.querySelectorAll('#board .piece.lying').length,
      bubbles: [...document.querySelectorAll('#board .bubble, .sbubble')].map(b => b.textContent),
      moved: [...document.querySelectorAll('#board .tile.cell')].filter(t => t.getAnimations().length).length,
      tr: !document.getElementById('transition').hidden, screen: document.querySelector('.screen.active').id,
      stars: document.querySelectorAll('.estar').length, flag: !!document.querySelector('.eflag.up') }))()""", step=100)
    page.click("#btn-move", force=True)
    page.wait_for_timeout(9000)
    page.screenshot(path=f"{SHOTS}/v17_ruins.png")
    page.wait_for_selector("#victory:not([hidden])", timeout=60000)
    S = C.stop_sampling(page)
    seen = texts_seen(S)
    check("結局：勝利者爬上終點藤蔓、離開地圖", any(s["off0"] for s in S) and "我先走啦～" in seen)
    check("結局：四個咚咚砸在 38、29、20、7", any(set(s["thw"]) >= {38, 29, 20, 7} for s in S), [s["thw"] for s in S if s["thw"]][:1])
    p1 = [s["p1x"] for s in S if s["p1x"] == s["p1x"]]
    check("結局：站在被砸格子（29）上的角色先往旁邊閃開", p1 and max(abs(x - p1[0]) for x in p1) > 3, (p1[:1], max(p1) if p1 else None))
    check("結局：所有格子崩塌（格子有掉落動畫）", any(s["moved"] >= 30 for s in S), max(s["moved"] for s in S))
    check("結局：其餘三人摔到最底下，爬起來無語（……）", any(s["lying"] >= 3 for s in S) and "……" in seen)
    check("結局：黑方塊轉場後切到雲上", any(s["tr"] for s in S) and any(s["screen"] == "screen-ending" for s in S))
    check("結局：雲上有終點藤蔓、白色城堡、金幣山", page.locator(".evine").count() == 1 and page.locator(".ecastle").count() == 1 and page.locator(".epile").count() == 1)
    color = page.evaluate("getComputedStyle(document.querySelector('.eflag')).backgroundColor")
    check("結局：城堡上方升起勝利者顏色的旗子", page.locator(".eflag.up").count() == 1 and color in ("rgb(227, 45, 32)", "rgb(229, 37, 33)") or page.evaluate("document.querySelector('.eflag').dataset.color") == page.evaluate("window.__escape.S.charById[window.__escape.S.state.players[0].character].color"), color)
    check("結局：彩帶畫布與 10 顆無敵星星", page.locator(".end-confetti").count() == 1 and page.locator(".estar").count() == 10)
    st = page.evaluate("""(async () => { const out = []; for (let i = 0; i < 40; i++) { out.push([...document.querySelectorAll('.estar')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })); await new Promise(r => setTimeout(r, 60)); } return [out, innerWidth, innerHeight]; })()""")
    frames, vw, vh = st
    inside = all(r[0] >= -2 and r[1] >= -2 and r[2] <= vw + 2 and r[3] <= vh + 2 for f in frames[5:] for r in f)
    check("結局：無敵星星在畫面內四處彈跳（不會跑出畫面邊緣）", inside)
    moves = [abs(frames[-1][i][1] - frames[0][i][1]) + abs(frames[-1][i][0] - frames[0][i][0]) for i in range(len(frames[0]))]
    check("結局：無敵星星持續移動", sum(1 for m in moves if m > 10) >= 8, moves)
    hue = page.evaluate("getComputedStyle(document.querySelector('.estar')).animationName")
    check("結局：無敵星星不停變色", hue == "starcycle")
    check("結局：空中浮現勝利訊息與「回到主畫面」按鈕", "逃出地宮" in page.inner_text("#victory-winner") and page.locator("#btn-victory-menu").inner_text() == "回到主畫面")
    page.screenshot(path=f"{SHOTS}/v17_ending.png")
    page.reload()
    page.wait_for_selector("#victory:not([hidden])", timeout=15000)
    check("重新整理後：直接顯示雲上的慶祝畫面（不重播崩塌）", page.evaluate("document.querySelector('.screen.active').id") == "screen-ending")
    page.click("#btn-again")
    page.wait_for_function("document.querySelector('#screen-game.active') && window.__escape.S.state.phase === 'await_roll'", timeout=15000)
    check("再玩一次：棋盤重建（格子完整，沒有崩塌殘留）", page.locator("#board .tile.cell").count() == 40 and all(p["position"] == 1 for p in C.server_game().players)
          and page.evaluate("[...document.querySelectorAll('#board .tile.cell')].every(t => !t.getAnimations().length)"))
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.7 骰子／箭頭／？方塊／選角過場／結局 E2E", suite))
