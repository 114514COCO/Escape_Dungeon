"""V1.10：倒地／暈厥與藤蔓、管道的互動，以及暈眩星星的端到端測試。執行：python tests/e2e_stun.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS

P1 = """(() => { const d = document.querySelector('#board .piece[data-player="1"]'); const img = d.querySelector('.sprite img');
  return { lying: d.classList.contains('lying'), inpipe: d.classList.contains('inpipe'), climb: img.src === Sprites.url('climb', d.dataset.char + '_0') || img.src === Sprites.url('climb', d.dataset.char + '_1'),
           top: parseFloat(d.style.top), left: parseFloat(d.style.left) }; })()"""


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ---------- 1. POW 擊落到藤蔓起點：不會躺著爬；站起來那回合才被動往上爬 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[1, 1, 1], p0=30, p1=16, p2=24)
    g.players[0]["held"] = "pow"
    C.reload_state(page)
    page.evaluate("document.querySelectorAll('#board .piece').forEach((d, i) => d.dataset.char = window.__escape.S.state.players[i].character)")
    C.start_sampling(page, P1, step=30)
    page.evaluate("window.__escape.act('api/use_held', {})")
    C.wait_idle(page)
    S = C.stop_sampling(page)
    check("POW 擊落到藤蔓起點（第 5 格）：停在起點，沒有往上爬", g.players[1]["position"] == 5 and C.piece_cell(page, 1) == 5)
    check("POW 擊落後：沒有任何「躺著攀爬」的畫面", not any(x["lying"] and x["climb"] for x in S) and not any(x["climb"] for x in S))
    check("POW 擊落後：在藤蔓起點繼續暈眩（躺著、頭上轉星星）", page.evaluate("document.querySelector('#board .piece[data-player=\"1\"]').classList.contains('lying')"))
    page.screenshot(path=f"{SHOTS}/v110_pow_vine_wait.png")
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    C.start_sampling(page, P1, step=30)
    C.click_blank(page)                         # 結束回合：玩家 2 站起來並被動爬藤蔓，玩家 3 也站起來
    C.wait_idle(page)
    S = C.stop_sampling(page)
    climbs = [i for i, x in enumerate(S) if x["climb"]]
    stand = [i for i, x in enumerate(S) if not x["lying"]]
    check("站起來的回合：先站起來，再往上爬（攀爬時不是躺著）", climbs and stand and stand[0] <= climbs[0] and not any(S[i]["lying"] for i in climbs))
    check("站起來的回合：爬到藤蔓頂端（第 25 格）", g.players[1]["position"] == 25 and C.piece_cell(page, 1) == 25)
    check("站起來的回合不能行動：直接輪回玩家 1", g.current == 0)

    # ---------- 2. 大蘿蔔擊退到藤蔓起點：暈兩回合，站起來那回合才爬 ----------
    g = C.new_game_via_ui(page, 2)
    C.prep(g, dice=[1, 1, 1, 1], p0=3, p1=7)
    g.players[0]["held"] = "radish"
    C.reload_state(page)
    page.evaluate("document.querySelectorAll('#board .piece').forEach((d, i) => d.dataset.char = window.__escape.S.state.players[i].character)")
    C.start_sampling(page, P1, step=30)
    page.evaluate("window.__escape.act('api/use_held', { target: 1 })")
    C.wait_idle(page)
    S = C.stop_sampling(page)
    check("大蘿蔔擊退到藤蔓起點：不會自動爬", g.players[1]["position"] == 5 and not any(x["climb"] for x in S))
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    C.click_blank(page); C.wait_idle(page)      # 第一次跳過：仍躺著
    check("大蘿蔔：第一次跳過時仍躺在藤蔓起點", g.players[1]["position"] == 5 and page.evaluate("document.querySelector('#board .piece[data-player=\"1\"]').classList.contains('lying')"))
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    C.start_sampling(page, P1, step=30)
    C.click_blank(page); C.wait_idle(page)      # 第二次：站起來並爬
    S = C.stop_sampling(page)
    check("大蘿蔔：暈眩結束那回合才站起來往上爬，且不是躺著爬", g.players[1]["position"] == 25 and any(x["climb"] for x in S) and not any(x["climb"] and x["lying"] for x in S))

    # ---------- 3. POW 擊落到管道入口：掉進管道，出來後一直躺著 ----------
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[1, 1, 1], p0=30, p1=23, p2=24)
    g.players[0]["held"] = "pow"
    C.reload_state(page)
    page.evaluate("document.querySelectorAll('#board .piece').forEach((d, i) => d.dataset.char = window.__escape.S.state.players[i].character)")
    C.start_sampling(page, P1, step=20)
    page.evaluate("window.__escape.act('api/use_held', {})")
    C.wait_idle(page)
    page.wait_for_timeout(400)
    S = C.stop_sampling(page)
    inp = [i for i, x in enumerate(S) if x["inpipe"]]
    after = S[inp[-1] + 1:] if inp else []
    check("POW 擊落到管道入口（第 18 格）：掉進管道", inp and g.players[1]["position"] == 3)
    first_lying = next((i for i, x in enumerate(after) if x["lying"]), None)
    check("掉出管道後一直躺著暈眩（沒有「站起來半秒又躺下」）", first_lying is not None and all(x["lying"] for x in after[first_lying:]),
          [int(x["lying"]) for x in after][:60])
    check("動畫結束後仍在暈（引擎 stun=1、畫面躺著）", g.players[1]["stun"] == 1 and page.evaluate("document.querySelector('#board .piece[data-player=\"1\"]').classList.contains('lying')"))

    # ---------- 4. 暈眩星星：橢圓軌道、沒有陰影 ----------
    st = page.evaluate("""(async () => { const d = document.querySelector('#board .piece[data-player="1"] .dizzy'); const stars = [...d.querySelectorAll('i')];
      const pts = []; const c = d.getBoundingClientRect();
      for (let k = 0; k < 30; k++) { stars.forEach((s) => { const r = s.getBoundingClientRect(); pts.push([r.left + r.width / 2 - c.left, r.top + r.height / 2 - c.top]); }); await new Promise((r) => setTimeout(r, 30)); }
      const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
      return { n: stars.length, shadow: getComputedStyle(stars[0]).textShadow, before: getComputedStyle(d.parentElement, '::before').content,
               w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys), vis: getComputedStyle(d).display }; })()""")
    check("暈眩星星：三顆星星繞圈", st["n"] == 3 and st["vis"] == "block", st)
    check("暈眩星星：軌道是橢圓（寬明顯大於高）", st["w"] > st["h"] * 2.2 and st["h"] > 2, st)
    check("暈眩星星：沒有陰影，舊的左右晃動星星已移除", st["shadow"] == "none" and st["before"] in ("none", "normal"), st)
    page.screenshot(path=f"{SHOTS}/v110_dizzy.png")
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.10 暈眩與藤蔓／管道 E2E", suite))
