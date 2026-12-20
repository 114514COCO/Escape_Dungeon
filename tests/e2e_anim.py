"""V1.4：角色與道具動畫的端到端測試（新介面：點骰子擲骰、輪盤選道具）。執行：python tests/e2e_anim.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
CHARS = ["red", "green", "pink", "yellow"]
LINES = {"red": "媽媽咪呀！", "green": "哇啊啊啊！", "pink": "救命！", "yellow": "嗷！"}


def turn_setup(page, g, pid, pos, dice):
    C.prep(g, dice=[dice], cur=pid, p0=1, p1=1, p2=1, p3=1)
    g.players[pid]["position"] = pos
    C.reload_state(page)
    C.roll(page)


def img_len(pid):
    return f"document.querySelector('.piece[data-player=\"{pid}\"] .sprite img').src.length"


def suite(page):
    g = C.new_game_via_ui(page, 4)

    # ---------- 逐格跳躍（四角色） ----------
    for pid, ch in enumerate(CHARS):
        turn_setup(page, g, pid, 1, 3)
        expr = f"(() => {{ const s = document.querySelector('.piece[data-player=\"{pid}\"] .sprite'); return s.getAnimations().map(a => a.startTime).join(','); }})()"
        C.start_sampling(page, expr, step=20)
        page.click("#btn-move", force=True); C.wait_idle(page)
        hop = C.stop_sampling(page)
        n = len({t for row in hop if row for t in str(row).split(",") if t})
        check(f"{ch}：移動時一格一格跳（3 步偵測到 {n} 次獨立的跳躍動畫）", n >= 3 and g.players[pid]["position"] == 4, (n, g.players[pid]["position"]))

    # ---------- 爬梯子（四角色） ----------
    for pid, ch in enumerate(CHARS):
        turn_setup(page, g, pid, 9, 3)
        C.start_sampling(page, f"[window.__escape.S.animating, {img_len(pid)}]", step=30)
        page.click("#btn-move", force=True); C.wait_idle(page)
        srcs = {b for a, b in C.stop_sampling(page) if a}
        check(f"{ch}：經過梯子（10→11）時有攀爬動作（走路 2 幀＋攀爬 2 幀，共 4 種以上的圖）", len(srcs) >= 4 and g.players[pid]["position"] == 12, (len(srcs), g.players[pid]["position"]))

    # ---------- 爬藤蔓（四角色） ----------
    for pid, ch in enumerate(CHARS):
        turn_setup(page, g, pid, 1, 4)
        C.start_sampling(page, f"[document.querySelector('.piece[data-player=\"{pid}\"]').classList.contains('vineclimb'), {img_len(pid)}]", step=30)
        page.click("#btn-move", force=True); C.wait_idle(page)
        srcs = {b for a, b in C.stop_sampling(page) if a}
        check(f"{ch}：爬藤蔓（5→25）時有攀爬動作並沿藤蔓上升", len(srcs) >= 2 and g.players[pid]["position"] == 25, (len(srcs), g.players[pid]["position"]))

    # ---------- 掉進管道：墜落 + 台詞 ----------
    for pid, ch in enumerate(CHARS):
        turn_setup(page, g, pid, 13, 5)
        C.start_sampling(page, "[...document.querySelectorAll('.bubble')].map(b => b.textContent + (b.classList.contains('shriek') ? '#高音' : '')).join('|') + '@' + (document.querySelector('.piece.falling') ? 'F' : '')", step=30)
        page.click("#btn-move", force=True); C.wait_idle(page)
        sam = [x for x in C.stop_sampling(page) if x]
        said = any(LINES[ch] in x for x in sam)
        fell = any(x.endswith("@F") for x in sam)
        high = any("#高音" in x for x in sam)
        check(f"{ch}：進入管道時墜落並說「{LINES[ch]}」" + ("（高音）" if ch == "yellow" else ""), said and fell and (high if ch == "yellow" else not high) and g.players[pid]["position"] == 3, sam[:2])

    # ---------- 擊退：沙塵 + 輕微晃動 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[3], p0=10, p1=12, p2=30)
    g.players[0]["energy"] = 2
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='knockback']", force=True); C.wait_idle(page)
    C.start_sampling(page, "[document.querySelectorAll('.fx-p').length, document.getElementById('board').classList.contains('shake-small')]", step=20)
    page.click(".piece.targetable[data-player='1']", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    check("被擊退時產生沙塵揚起", max(a for a, b in sam) >= 6, max(a for a, b in sam))
    check("被擊退時輕微晃動螢幕", any(b for a, b in sam))
    check("被擊退者後退 2 格", g.players[1]["position"] == 10)

    # ---------- 咚咚：地面噴濺 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[1], p0=12)
    g.players[0]["energy"] = 2
    g.players[0]["items"]["sigh_wall"] = 1
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='sigh_wall']", force=True); C.wait_idle(page)
    C.start_sampling(page, "[document.querySelectorAll('.fx-p').length, document.querySelectorAll('.fx-ring').length, document.getElementById('board').classList.contains('shake'), !!document.querySelector('.token.thwomp.drop')]", step=20)
    page.click(".pl-btn.ok", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    check("咚咚從正上方高速砸下（有砸落動畫）", any(d for a, b, c, d in sam))
    check("咚咚砸下時地面噴濺碎石／沙塵", max(a for a, b, c, d in sam) >= 12, max(a for a, b, c, d in sam))
    check("咚咚砸下時有沖擊波與畫面晃動", max(b for a, b, c, d in sam) >= 1 and any(c for a, b, c, d in sam))

    # ---------- 大風吹：球蓋姆用釣竿吊起兩人 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[4], p0=10, p1=30, p2=20)
    g.players[0]["energy"] = 3
    g.players[0]["items"]["swap"] = 1
    C.reload_state(page)
    C.roll(page)
    page.click("#btn-use-item", force=True); C.wait_idle(page)
    page.click(".wheel-slot[data-item='swap']", force=True); C.wait_idle(page)
    C.start_sampling(page, """(() => { const L = document.querySelector('.lakitu'); const h = [...document.querySelectorAll('.piece.hung')]; const lr = L ? L.getBoundingClientRect() : null;
      return {lak: !!L, lines: document.querySelectorAll('.rod-line').length, hung: h.length,
              below: !!(lr && h.length >= 1 && h.every(p => p.getBoundingClientRect().top > lr.top)), ys: h.map(p => Math.round(p.getBoundingClientRect().top)), who: h.map(p => p.dataset.player) }; })()""", step=40)
    page.click(".piece.targetable[data-player='1']", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    check("大風吹：出現球蓋姆", any(s["lak"] for s in sam))
    who = {w for s in sam for w in s["who"]}
    check("大風吹：球蓋姆「分別」吊起兩人（V1.9：一條釣線、一次一人，兩人都被吊過）", max(s["lines"] for s in sam) == 1 and max(s["hung"] for s in sam) == 1 and who == {"0", "1"}, who)
    check("大風吹：被吊的人在球蓋姆下方、離開地面", any(s["below"] for s in sam))
    ys = [s["ys"] for s in sam if s["hung"] >= 1]
    check("大風吹：被吊起再放下（高度明顯變化）", ys and (max(max(y) for y in ys) - min(min(y) for y in ys)) > 60)
    check("大風吹：結束後球蓋姆與釣線消失，位置互換", page.locator(".lakitu").count() == 0 and page.locator(".rod-line").count() == 0 and g.players[0]["position"] == 30 and g.players[1]["position"] == 10)

    # ---------- POW：螢幕閃爍 + 大幅晃動 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, p0=27, p1=4, p2=37)
    g.players[0]["held"] = "pow"
    C.reload_state(page)
    page.click(".piece[data-player='0'] .held", force=True)
    page.wait_for_selector("#prompt-ui:not([hidden])")
    C.start_sampling(page, "[document.querySelectorAll('.screen-flash').length, document.getElementById('app').classList.contains('bigshake'), !!document.querySelector('.flying')]", step=25)
    page.click("#prompt-ui .p-btn[data-act='yes']", force=True); C.wait_idle(page)
    sam = C.stop_sampling(page)
    check("POW：螢幕閃爍", max(a for a, b, c in sam) >= 1)
    check("POW：螢幕大幅晃動", any(b for a, b, c in sam))
    check("POW：砸下的 POW 方塊出現", any(c for a, b, c in sam))

    # ---------- 藥水／大蘿蔔：拋物線飛行 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, p0=10, p1=7, p2=30)
    g.players[0]["held"] = "portal"
    C.reload_state(page)
    page.click(".piece[data-player='0'] .held", force=True)
    page.wait_for_selector("#prompt-ui:not([hidden])")
    page.click("#prompt-ui .p-btn[data-act='yes']", force=True); C.wait_idle(page)
    C.start_sampling(page, "(() => { const f = document.querySelector('.flying'); return f ? parseFloat(getComputedStyle(f).top) : null; })()", step=25)
    page.click(".cell-target[data-cell='6']", force=True); C.wait_idle(page)
    ys = [y for y in C.stop_sampling(page) if y is not None]
    check("藥水以拋物線飛向指定格（飛行中高度先升後降）", len(ys) > 8 and min(ys) < ys[0] - 40 and ys[-1] > min(ys) + 30, (len(ys), ys[:1], min(ys) if ys else None))

    # ---------- 攝影機：三階段的放大倍率順序 ----------
    g = C.new_game_via_ui(page, 2)
    zw = page.evaluate("window.__escape.S.cam.zoom")
    C.click_blank(page); C.wait_idle(page)
    zf = page.evaluate("window.__escape.S.cam.zoom")
    page.click("#dice-ui", force=True); C.wait_idle(page)
    zc = page.evaluate("window.__escape.S.cam.zoom")
    check("鏡頭放大倍率：1 全圖 < 2 鎖定角色 < 3 鎖定目標", zw < zf < zc, (round(zw, 2), round(zf, 2), round(zc, 2)))


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.4 動畫 E2E", suite))
