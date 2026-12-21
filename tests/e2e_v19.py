"""V1.9：選完角色後其他角色消失、草皮、管道進場、球蓋姆（三根頭髮、上下移動、分別吊起）、管道出入口與管內碰撞、
梯子格 ↑、結局的天搖地動與快速咚咚、跌到地板、雲的遠景、金幣山、16 張旗幟 的端到端測試。
執行：python tests/e2e_v19.py（約 2～3 分鐘）"""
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


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 選角：選滿後其他角色走進水管消失；草皮（V1.10：連貫世界，不再有空中的雲） =================
    skip_on(page, False)
    page.evaluate("sessionStorage.clear()"); page.goto(C.URL)
    C.open_select(page, 2)
    C.pick(page, ["pink", "yellow"])
    page.wait_for_function("['red', 'green'].every((c) => World.info().actors.find((a) => a.c === c).hidden)", timeout=8000)
    st = page.evaluate("""['red', 'green'].map((c) => getComputedStyle(document.querySelector(`.sel-char[data-char='${c}']`)).visibility)""")
    check("選完角色後，沒被選的角色走進水管消失", st == ["hidden", "hidden"], st)
    page.click("#btn-chars-undo")
    page.wait_for_function("['red', 'green'].every((c) => !World.info().actors.find((a) => a.c === c).hidden)", timeout=8000)
    page.wait_for_timeout(200)
    st2 = page.evaluate("""['red', 'green'].map((c) => getComputedStyle(document.querySelector(`.sel-char[data-char='${c}']`)).visibility)""")
    check("按「重選上一位」後，那些角色從水管回來", st2 == ["visible", "visible"], st2)
    g = page.evaluate("""(() => { const seg = document.querySelector('.wground'); const top = seg.querySelector('.sg-top'), fill = seg.querySelector('.sg-fill');
      return { segBg: getComputedStyle(seg).backgroundImage, topH: top.offsetHeight, fillTop: fill.offsetTop, topRepeat: getComputedStyle(top).backgroundRepeat }; })()""")
    check("草皮：草皮與泥土是分開的兩層，泥土從草皮下方才開始（頂端不會露出泥土）", g["segBg"] == "none" and g["fillTop"] >= 60 and g["topRepeat"] in ("repeat-x", "repeat-x repeat-x"), g)
    page.screenshot(path=f"{SHOTS}/v19_select_done.png")

    # ================= 2. 遊戲開始：角色從左上角水管「裡面」掉出來 =================
    C.pick(page, ["yellow"])
    page.click("#btn-begin")
    page.wait_for_timeout(500); page.click("#sel-skip")
    page.wait_for_selector(".entry-pipe", timeout=20000)
    C.start_sampling(page, """(() => { const p = document.querySelector('.entry-pipe'); if (!p) return null; const pr = p.querySelector('.pipe-cap:last-child').getBoundingClientRect();
      return [...document.querySelectorAll('#board .piece')].filter((d) => !d.classList.contains('offstage')).map((d) => { const r = d.querySelector('.sprite').getBoundingClientRect(); return [r.bottom, pr.bottom, r.top]; }); })()""", step=30)
    page.wait_for_function("document.querySelector('#screen-game.active') && !window.__escape.S.busy && !window.__escape.S.cutscene", timeout=30000)
    S = [x for x in C.stop_sampling(page) if x]
    firsts = [x[0] for x in S if x]
    check("進場：角色一出現時腳底還在水管口裡面（被水管擋住），之後才掉出來", firsts and firsts[0][0] <= firsts[0][1] + 2, firsts[:1])
    z = page.evaluate("[getComputedStyle(document.querySelector('#board .fx')).zIndex, getComputedStyle(document.querySelector('#board .tokens')).zIndex]")
    check("進場用的水管畫在角色前面", int(z[0]) > int(z[1]), z)

    # ================= 3. 球蓋姆：外觀、上下移動、吊起／放下位置 =================
    lak = page.evaluate("""(async () => { const r = await fetch('/static/data/sprites.json'); const j = await r.json(); const l = j.fx.lakitu;
      const key = Object.entries(l.palette).find(([k, v]) => v === '#3a2a10'); if (!key) return 0;
      let n = 0; l.rows.slice(0, 9).forEach((row) => { for (const ch of row) if (ch === key[0]) n++; }); return n; })()""")
    check("球蓋姆外觀：頭上有三根頭髮（頭頂上方的頭髮像素 ≥ 12）", lak >= 12, lak)
    skip_on(page, True)
    gm = C.new_game_via_ui(page, 3)
    C.prep(gm, dice=[2], p0=3); gm.players[1]["position"] = 25
    C.reload_state(page)
    C.start_sampling(page, """(() => { const l = document.querySelector('.lakitu'); const line = document.querySelector('.rod-line'); if (!l) return null;
      const k = document.getElementById('board').clientWidth / 100;
      return { y: parseFloat(l.style.top), tipY: parseFloat(line.style.top) / k, len: parseFloat(line.style.width) / k, vis: line.style.visibility,
               hung: document.querySelectorAll('#board .piece.hung').length }; })()""", step=30)
    page.evaluate("setTimeout(() => window.__escape.act('api/cheat', { mode: 'teleport', cell: 35 }), 0)")
    page.wait_for_function("window.__escape.S.state.players[0].position === 35 && !window.__escape.S.busy", timeout=20000)
    S = [x for x in C.stop_sampling(page) if x]
    ys = [x["y"] for x in S]
    check("密技傳送：球蓋姆會上下移動（高度變化 > 15cqw）", ys and max(ys) - min(ys) > 15, (min(ys), max(ys)) if ys else None)
    feetA, feetB = 6 * 10 + 8.6, 0 * 10 + 8.6       # 第 3 格（最下層）與第 35 格（最上層）的腳底
    hooks = [x for x in S if x["vis"] == "visible" and abs(x["len"] - 6) < 0.3]
    nearA = any(abs(x["tipY"] - (feetA - 11.6)) < 0.8 for x in hooks)
    nearB = any(abs(x["tipY"] - (feetB - 11.6)) < 0.8 for x in hooks)
    check("密技傳送：在起點格與目的格「上方一段距離處」（竿頂在腳底上方 11.6cqw）吊起與放下", nearA and nearB, (nearA, nearB, [round(x["tipY"], 1) for x in hooks][:6]))
    check("密技傳送：最上層時球蓋姆的巡航高度超出地圖上緣", min(ys) < -6, min(ys) if ys else None)
    # 大風吹：分別吊起
    C.prep(gm, dice=[2], p0=4); gm.players[1]["position"] = 17; gm.players[0]["items"]["swap"] = 2; gm.players[0]["energy"] = 9
    C.reload_state(page)
    page.evaluate("window.__escape.act('api/roll', {})"); C.wait_idle(page)
    C.start_sampling(page, "[...document.querySelectorAll('#board .piece.hung')].map((d) => d.dataset.player)", step=30)
    page.evaluate("setTimeout(() => window.__escape.act('api/use_item', { item: 'swap', target: 1 }), 0)")
    page.wait_for_function("window.__escape.S.state.players[0].position === 17 && !window.__escape.S.busy", timeout=30000)
    S = C.stop_sampling(page)
    order = []
    for x in S:
        for pid in x:
            if not order or order[-1] != pid:
                order.append(pid)
    check("大風吹：球蓋姆「分別」吊起兩人（同一時間最多吊一人，兩人都被吊過）", max(len(x) for x in S) == 1 and set(order) == {"0", "1"} and len(order) == 2, order)
    check("大風吹：兩人位置互換", gm.players[0]["position"] == 17 and gm.players[1]["position"] == 4)

    # ================= 4. 管道：出入口外觀、圖層、管內碰撞、出口暈眩 =================
    geo = page.evaluate("""(() => { const b = document.getElementById('board').getBoundingClientRect(); const k = b.width / 100;
      const q = (s) => { const e = document.querySelector(s); const r = e.getBoundingClientRect(); return { top: (r.top - b.top) / k, bottom: (r.bottom - b.top) / k, src: e.src, parent: e.parentElement.className }; };
      return { inF: q('.pipe-cap.in.front[data-pipe="18"]'), inB: q('.pipe-cap.in.back[data-pipe="18"]'), outF: q('.pipe-cap.out.front[data-pipe="18"]'), outB: q('.pipe-cap.out.back[data-pipe="18"]'),
               zFront: getComputedStyle(document.querySelector('#board .pipes-front')).zIndex, zTok: getComputedStyle(document.querySelector('#board .tokens')).zIndex,
               copy: getComputedStyle(document.querySelector('.pipe-body.front-copy[data-pipe="18"]')).display }; })()""")
    feet18, row3 = 4 * 10 + 8.6, 6 * 10
    check("管道入口壓低：開口在角色腳底的高度（第 18 格）", abs((geo["inB"]["top"] + 0.6) - feet18) < 0.8, geo["inB"])
    check("管道出口在出口格的上方（第 3 格），開口在下緣", geo["outF"]["bottom"] <= row3 + 3 and geo["outB"]["bottom"] <= row3 + 3, geo["outF"])
    check("出入口使用不同的貼圖，且內壁與外壁分開", len({geo["inF"]["src"], geo["inB"]["src"], geo["outF"]["src"], geo["outB"]["src"]}) == 4)
    # V1.11：外壁平時改在角色後面（不擋住頭上的道具、？方塊、跳起來的角色），有人掉進去時才移到角色前面（見 e2e_v111）
    check("外壁與內壁分開；外壁平時在角色後面（V1.11）、內壁在最後面；管子中段的前景複本平時隱藏", int(geo["zFront"]) < int(geo["zTok"]) and "pipes-front" in geo["inF"]["parent"] and "links" in geo["inB"]["parent"] and geo["copy"] == "none", geo)
    C.prep(gm, dice=[2], p0=16); gm.players[0]["energy"] = 3
    C.reload_state(page)
    C.roll(page)
    C.start_sampling(page, """(() => ({ hid: !!document.querySelector('#board .piece[data-player="0"].inpipe'), copy: getComputedStyle(document.querySelector('.pipe-body.front-copy[data-pipe="18"]')).display,
      don: document.querySelectorAll('#board .fx-don').length, shake: document.getElementById('board').classList.contains('shake-small'), lying: document.querySelector('#board .piece[data-player="0"]').classList.contains('lying'),
      spark: document.querySelectorAll('#board .fx > *').length, t: performance.now() }))()""", step=30)
    page.evaluate("""window.__donN = 0; window.__donObs = new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => { if (n.classList && n.classList.contains('fx-don')) window.__donN++; })));
      window.__donObs.observe(document.getElementById('board'), { subtree: true, childList: true });""")
    page.click("#btn-move", force=True); C.wait_idle(page)
    S = C.stop_sampling(page)
    don_n = page.evaluate("window.__donObs.disconnect(), window.__donN")
    check("掉進管道：角色在管子裡時看不見", any(x["hid"] for x in S))
    check("掉進管道：管子中段的前景複本在旅途中出現（蓋住角色）", any(x["copy"] == "block" and x["hid"] for x in S) and S[-1]["copy"] == "none")
    # V1.10：改用 MutationObserver 計算實際冒出的「咚」數（原本以 30ms 取樣數增加次數，偶爾漏算而不穩定）
    check("管內碰撞：隨機冒出許多「咚」", don_n >= 4 and max(x["don"] for x in S) >= 1, (don_n, max(x["don"] for x in S)))
    check("管內碰撞：伴隨輕微震動與火星", any(x["shake"] and x["hid"] for x in S) and max(x["spark"] for x in S) >= 8)
    ly = [x["t"] for x in S if x["lying"]]
    check("出口：掉在地上暈眩（倒地），且很快就站起來（< 1 秒）", ly and ly[-1] - ly[0] < 1000 and not S[-1]["lying"], (ly[-1] - ly[0]) if ly else None)
    check("管道傳送後的位置正確（18 → 3）", gm.players[0]["position"] == 3)

    # ================= 5. 梯子格 ↑ =================
    for pos in (10, 20, 30):
        C.prep(gm, dice=[2], p0=pos); gm.players[0]["energy"] = 3
        C.reload_state(page)
        C.roll(page)
        page.wait_for_selector("#actions-ui:not([hidden])", state="attached")
        d = page.evaluate("[document.getElementById('btn-move').dataset.dir, getComputedStyle(document.querySelector('#btn-move img')).transform]")
        check(f"站在第 {pos} 格（梯子格）：直接移動鈕改為 ↑", d[0] == "up" and d[1] not in ("none", "matrix(1, 0, 0, 1, 0, 0)"), d)
        if pos == 10:
            page.screenshot(path=f"{SHOTS}/v19_up_arrow.png")

    # ================= 6. 結局：天搖地動＋驚嘆號、快速咚咚、跌到地板 =================
    gm = C.new_game_via_ui(page, 4)
    C.prep(gm, dice=[2], p0=38)
    gm.players[1]["position"] = 29; gm.players[2]["position"] = 20; gm.players[3]["position"] = 12
    C.reload_state(page)
    skip_on(page, False)
    C.roll(page)
    C.start_sampling(page, """(() => ({ t: performance.now(), quake: document.getElementById('board').classList.contains('quake'), alarm: document.querySelectorAll('#board .bubble.alarm').length,
      thw: document.querySelectorAll('#board .token.thwomp').length, fast: [...document.querySelectorAll('#board .token.thwomp.fast')].map((t) => getComputedStyle(t).animationDuration) }))()""", step=30)
    page.click("#btn-move", force=True)
    page.wait_for_function("[...document.querySelectorAll('#board .piece.lying')].length >= 3", timeout=40000)
    page.wait_for_timeout(1500)
    S = C.stop_sampling(page)
    q = [x["t"] for x in S if x["quake"]]
    first = next((x["t"] for x in S if x["thw"]), None)
    check("結局：咚咚砸下前先一陣天搖地動（持續 > 1 秒）", q and first and q[0] < first and q[-1] - q[0] > 1000, (q[-1] - q[0]) if q else None)
    check("結局：天搖地動時每名角色頭上出現驚嘆號（3 人）", max(x["alarm"] for x in S) == 3)
    firsts = {}
    for x in S:
        if x["thw"] and x["thw"] not in firsts:
            firsts[x["thw"]] = x["t"]
    gaps = [firsts[i + 1] - firsts[i] for i in (1, 2, 3)] if sorted(firsts) == [1, 2, 3, 4] else None
    check("結局：咚咚下墜間隔大幅縮短（每個 < 0.45 秒）", gaps and all(gp < 450 for gp in gaps), gaps)
    durs = {d for x in S for d in x["fast"]}
    check("結局：咚咚下墜速度加快（V1.13.1：0.12 秒落地）", durs == {"0.12s"}, durs)
    feet = page.evaluate("""[...document.querySelectorAll('#board .piece')].filter((d) => !d.classList.contains('offstage')).map((d) => parseFloat(d.style.top))""")
    check("結局：崩塌後其餘角色都跌到地板上", feet and all(abs(f - 75.6) < 0.3 for f in feet), feet)
    page.screenshot(path=f"{SHOTS}/v19_ruins.png")
    page.wait_for_selector("#victory:not([hidden])", timeout=60000)
    e = page.evaluate("""(() => { const z = (s) => parseInt(getComputedStyle(document.querySelector(s)).zIndex);
      const bands = [...document.querySelectorAll('.ecloud-band')].map((b) => getComputedStyle(b.parentElement).transform);
      return { bands: bands.length, distinct: new Set(bands).size, pileZ: z('.epile'), castleZ: z('.ecastle'),
               shine: !!document.querySelector('.epile-shine') && getComputedStyle(document.querySelector('.epile-shine')).maskImage.includes('url'),
               sparks: document.querySelectorAll('.epile-spark').length, flag: document.querySelector('.eflag img').src }; })()""")
    check("雲上：有雲朵組成的遠景與中景（兩層、視差位移不同）", e["bands"] == 2 and e["distinct"] == 2, e)
    check("雲上：金幣山在城堡前面", e["pileZ"] > e["castleZ"], e)
    check("雲上：金幣山有掃過的反光與 ≥ 20 個閃光", e["shine"] and e["sparks"] >= 20, e)
    page.screenshot(path=f"{SHOTS}/v19_ending.png")

    # ================= 7. 16 張旗幟：依勝利者角色顏色 =================
    flags = page.evaluate("""(() => { const out = {}; ['red', 'green', 'pink', 'yellow'].forEach((c) => { out[c] = [0, 1, 2, 3].map((f) => { try { return Sprites.url('scene', `flag_${c}_${f}`).length > 100; } catch (e) { return false; } }); }); return out; })()""")
    check("旗幟共 16 張（四種角色顏色 × 4 幀）", all(all(v) for v in flags.values()), flags)
    for winner in ("green", "yellow"):
        skip_on(page, True)
        page.evaluate("sessionStorage.clear()"); page.goto(C.URL)
        C.open_select(page, 2)
        others = [c for c in ("red", "pink") if c != winner]
        C.pick(page, [winner] + others[:1])
        page.click("#btn-begin")
        page.wait_for_selector("#screen-game.active"); C.wait_idle(page)
        gw = C.server_game()
        gw.rng = C.FakeRng([2])                   # 這局是從畫面建立的，要換成可控的骰子
        C.prep(gw, dice=[2], p0=38); C.reload_state(page)
        C.roll(page); page.click("#btn-move", force=True)
        page.wait_for_selector("#victory:not([hidden])", timeout=30000)
        page.wait_for_timeout(300)
        ok = page.evaluate(f"""(async () => {{ const urls = [0, 1, 2, 3].map((f) => Sprites.url('scene', 'flag_{winner}_' + f)); const seen = new Set();
          for (let i = 0; i < 12; i++) {{ seen.add(urls.indexOf(document.querySelector('.eflag img').src)); await new Promise((r) => setTimeout(r, 60)); }} return [...seen].sort(); }})()""")
        check(f"勝利者是 {winner} 時，升起 {winner} 顏色的旗子並播放 4 幀", ok == [0, 1, 2, 3], ok)
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.9 選角消失／草皮／進場／球蓋姆／管道／梯子／結局 E2E", suite))
