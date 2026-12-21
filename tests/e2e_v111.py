"""V1.11：開場世界（平台移遠、前景草不蓋洞、骷髏告示牌、水管外觀）、暈眩爬藤鏡頭連續、管道口圖層、
窗戶與火炬重繪、進場／結局的晃動與碎屑、咚咚拖影、崩塌鏡頭晃動曲線、回主畫面黑方塊轉場 的端到端測試。
執行：python tests/e2e_v111.py（約 3 分鐘）"""
import os
import sys
import time

os.environ["E2E_SHOW_CUTSCENES"] = "1"
os.environ["E2E_SHOW_INTRO"] = "1"          # 第一段要看開場；看完後打開測試專用開關，之後直接進主畫面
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


# 平台／金幣（洞右邊的）是否出現在畫面裡
VISIBLE_LOOT = """(() => { const W = innerWidth, H = innerHeight;
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.right > 0 && r.left < W && r.bottom > 0 && r.top < H; };
  return [...document.querySelectorAll('#world-stage .wbrick, #world-stage .wcoin.loot')].filter(vis).length; })()"""

# 沒有淡出、而且和大洞水平重疊的前景草叢數量
TUFT_OVER_PIT = """(() => { const p = document.querySelector('#world-stage .wpit').getBoundingClientRect();
  if (!World.info().holeOpen) return 0;
  return [...document.querySelectorAll('#world-stage .wfg')].filter((t) => { const r = t.getBoundingClientRect(); return parseFloat(getComputedStyle(t).opacity) > 0.5 && r.right > p.left + 4 && r.left < p.right - 4; }).length; })()"""


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 開場世界 =================
    skip_on(page, False)
    page.evaluate("sessionStorage.clear(); localStorage.removeItem('escape_skip_intro')")
    page.goto(C.URL)
    page.wait_for_function("window.World && World.isIntro()", timeout=8000)
    C.start_sampling(page, TUFT_OVER_PIT, step=60)
    page.wait_for_function("!World.isIntro() && World.station() === 'menu'", timeout=15000)
    page.wait_for_timeout(2500)                                   # 主畫面閒置一下
    S = C.stop_sampling(page)
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")
    check("開場＋主畫面：洞打開後，前景草叢從不與大洞重疊（重疊的會淡出）", S and max(S) == 0, max(S) if S else None)
    for w, h in ((1280, 720), (1920, 1080), (3440, 1440)):
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(400)
        check(f"{w}×{h} 主畫面：看不到金幣平台與旋轉金幣", page.evaluate(VISIBLE_LOOT) == 0, page.evaluate(VISIBLE_LOOT))
        check(f"{w}×{h} 主畫面：前景草叢沒有蓋在洞上", page.evaluate(TUFT_OVER_PIT) == 0)
    page.set_viewport_size({"width": 1280, "height": 720})
    page.wait_for_timeout(300)
    sign = page.evaluate("""(() => { const s = document.querySelector('#world-stage .wsign'); if (!s) return null; const r = s.getBoundingClientRect(), p = document.querySelector('#world-stage .wpit').getBoundingClientRect();
      return { src: s.src === Sprites.url('scene', 'skull_sign'), left: r.left, pitRight: p.right, gap: r.left - p.right, rot: getComputedStyle(s).transform, vis: r.left < innerWidth && r.right > 0 }; })()""")
    # V1.12：告示牌改插在洞的對面（右岸），斜斜地插著；主畫面看得到
    rot = sign and sign["rot"] not in ("none", "matrix(1, 0, 0, 1, 0, 0)")
    check("骷髏頭木牌插在洞的對面（右岸緊貼洞口），斜著插，主畫面看得到", sign and sign["src"] and -12 <= sign["gap"] <= 60 and rot and sign["vis"], sign)
    page.screenshot(path=f"{DOCS}/v111_menu_sign.png")
    pipe = page.evaluate("""(() => { const p = document.querySelector('#world-stage .wpipe.exit'); const caps = [...p.querySelectorAll('.wpipe-cap')].map((c) => c.src);
      const body = p.querySelector('.wpipe-body'); const pr = p.getBoundingClientRect(), br = body.getBoundingClientRect(), cr = p.querySelector('.wpipe-cap').getBoundingClientRect();
      const bs = getComputedStyle(body).backgroundSize.split(' ').map(parseFloat);
      return { caps: caps.map((u) => u === Sprites.url('tiles', 'pipe_in_back') ? 'back' : (u === Sprites.url('tiles', 'pipe_in_front') ? 'front' : 'other')),
               bodyImg: getComputedStyle(body).backgroundImage.includes(Sprites.url('tiles', 'pipe_body').slice(0, 60)), ratio: br.width / pr.width, tile: bs[0] / bs[1], cap: cr.width / cr.height }; })()""")
    check("開場的水管：管口與遊戲中的管道入口相同（內壁＋外壁兩張貼圖）", pipe["caps"] == ["back", "front"], pipe)
    check("開場的水管：管身貼圖、粗細比例（75%）、圖塊比例（3:2）、管口比例（2:1）與遊戲中相同",
          pipe["bodyImg"] and abs(pipe["ratio"] - 0.75) < 0.01 and abs(pipe["tile"] - 1.5) < 0.02 and abs(pipe["cap"] - 2) < 0.05, pipe)
    # 選人數、選角站也看不到；開始冒險後鏡頭右拉才看到
    C.open_select(page, 2)
    check("選人數／選角站：看不到金幣平台與旋轉金幣", page.evaluate(VISIBLE_LOOT) == 0)
    check("選角站：前景草叢沒有蓋在洞上", page.evaluate(TUFT_OVER_PIT) == 0)
    C.pick(page, ["red", "pink"])
    C.start_sampling(page, "[" + VISIBLE_LOOT + ", " + TUFT_OVER_PIT + ", World.station()]", step=60)
    page.click("#btn-begin")
    page.wait_for_function("World.station() === 'start' && World.info().cam.x > 4000", timeout=15000)
    page.screenshot(path=f"{DOCS}/v111_start_pan.png")
    clip = page.evaluate("""(() => { const b = document.querySelector('#world-stage .wbonk').getBoundingClientRect();
      return [...document.querySelectorAll('#world-stage .wbrick, #world-stage .wcoin')].filter((e) => { const r = e.getBoundingClientRect(); return r.right > b.left && r.left < b.right && r.bottom > b.top && r.top < b.bottom; }).length; })()""")
    check("隱形金幣磚塊不再與平台、金幣重疊（不穿模）", clip == 0, clip)
    page.wait_for_selector("#screen-game.active", timeout=40000)
    S = [x for x in C.stop_sampling(page) if x[2] == "start"]
    check("開始冒險：鏡頭往右拉時才看得到金幣平台", any(x[0] > 0 for x in S))
    check("開始過場：前景草叢都沒有蓋在洞上", all(x[1] == 0 for x in S), max((x[1] for x in S), default=None))

    # ================= 2. 進場：落地後地圖＋鏡頭晃動、碎屑 =================
    page.evaluate("""window.__deb = 0; window.__debSky = 0; new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => { if (n.classList && n.classList.contains('fx-debris')) { window.__deb++; if (parseFloat(n.style.top) < 0) window.__debSky++; } })))
      .observe(document.getElementById('board'), { subtree: true, childList: true });""")
    C.start_sampling(page, """(() => ({ t: performance.now(), quake: document.getElementById('board').classList.contains('quake'), amp: window.__escape.S.cam ? (window.__escape.S.cam.shakeAmp || 0) : 0,
      lying: document.querySelectorAll('#board .piece.lying').length, pipe: !!document.querySelector('.entry-pipe') }))()""", step=40)
    page.wait_for_function("document.querySelector('#screen-game.active') && !window.__escape.S.busy && !window.__escape.S.cutscene && document.getElementById('transition').hidden", timeout=40000)
    S = C.stop_sampling(page)
    landed = next((x["t"] for x in S if x["lying"] == 2), None)
    qk = [x for x in S if x["quake"]]
    check("進場：角色落地後地圖晃動", landed and qk and qk[0]["t"] >= landed - 50 and qk[-1]["t"] - qk[0]["t"] > 600, (landed, len(qk)))
    check("進場：同時鏡頭也晃動", any(x["amp"] > 0.5 for x in qk))
    deb = page.evaluate("[window.__deb, window.__debSky]")
    check("進場：天上與地圖方塊掉下碎屑", deb[0] >= 25 and deb[1] >= 10, deb)

    # ================= 3. 遊戲內：窗戶與火炬重繪、管道口圖層 =================
    spr = page.evaluate("""(() => { const sz = (g, n) => new Promise((r) => { const i = new Image(); i.onload = () => r([i.naturalWidth, i.naturalHeight]); i.src = Sprites.url(g, n); });
      return Promise.all([sz('bg', 'torch')]); })()""")
    torch = page.evaluate("(() => { const t = document.querySelector('#castle-bg .bg-torch'); const cs = getComputedStyle(t); return [cs.backgroundSize, cs.animationName, cs.animationTimingFunction, t.offsetWidth, t.offsetHeight]; })()")
    check("背景火炬重繪（火盆＋三層火焰，4 幀）", spr[0] == [80, 40] and torch[0] == "240px 120px" and torch[1] == "torchflick" and "steps(4" in torch[2], (spr, torch))
    page.screenshot(path=f"{DOCS}/v111_castle_bg.png")
    z = page.evaluate("[getComputedStyle(document.querySelector('#board .pipes-front')).zIndex, getComputedStyle(document.querySelector('#board .tokens')).zIndex, getComputedStyle(document.querySelector('#board .pipes-active')).zIndex]")
    check("管道口外壁平時在角色／？方塊／道具（tokens 層）後面", int(z[0]) < int(z[1]) < int(z[2]), z)
    skip_on(page, True)
    g = C.new_game_via_ui(page, 2)
    skip_on(page, False)
    C.prep(g, dice=[2], p0=16)
    g.players[0]["energy"] = 3
    C.reload_state(page)
    C.roll(page)
    C.start_sampling(page, """(() => ({ act: [...document.querySelectorAll('#board .pipes-active [data-pipe="18"]')].length, front: [...document.querySelectorAll('#board .pipes-front [data-pipe="18"]')].length,
      other: document.querySelectorAll('#board .pipes-active [data-pipe]:not([data-pipe="18"])').length, inpipe: !!document.querySelector('#board .piece[data-player="0"].inpipe') }))()""", step=30)
    page.click("#btn-move", force=True)
    C.wait_idle(page)
    S = C.stop_sampling(page)
    check("有角色掉進管道時：那根管道的出入口（與中段）才移到角色前面的圖層", any(x["act"] == 3 and x["inpipe"] for x in S) and all(x["other"] == 0 for x in S), [x["act"] for x in S][:10])
    check("掉完之後：管道口放回角色後面", S[-1]["act"] == 0 and S[-1]["front"] == 3)

    # ================= 4. 暈眩站起來後爬藤蔓：鏡頭連續特寫，不先拉遠 =================
    g = C.new_game_via_ui(page, 3)
    C.prep(g, dice=[1, 1, 1], p0=30, p1=16, p2=24)
    g.players[0]["held"] = "pow"
    C.reload_state(page)
    page.evaluate("window.__escape.act('api/use_held', {})")
    C.wait_idle(page)
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    C.start_sampling(page, """(() => ({ mode: window.__escape.camMode(), info: window.__escape.camInfo() && window.__escape.camInfo().pid, z: window.__escape.S.cam.zoom,
      lying: document.querySelector('#board .piece[data-player="1"]').classList.contains('lying'), top: parseFloat(document.querySelector('#board .piece[data-player="1"]').style.top) }))()""", step=30)
    C.click_blank(page)
    C.wait_idle(page)
    S = C.stop_sampling(page)
    up = next((i for i, x in enumerate(S) if not x["lying"]), None)
    climb_end = max((i for i, x in enumerate(S) if i > (up or 0) and abs(x["top"] - S[-1]["top"]) > 0.5), default=None)
    win = S[up:climb_end + 1] if up is not None and climb_end else []
    zf = max(x["z"] for x in win) if win else 0
    check("站起來→爬藤蔓：中間鏡頭沒有切回全圖（一直鎖定同一個角色）", win and all(x["mode"] == "follow" and x["info"] == 1 for x in win), [(x["mode"], x["info"]) for x in win][:5])
    check("站起來→爬藤蔓：鏡頭的拉近倍率保持（沒有先拉遠再拉近）", win and min(x["z"] for x in win) > zf * 0.93, (min(x["z"] for x in win) if win else None, zf))
    check("最後爬到藤蔓頂端（第 25 格）", g.players[1]["position"] == 25)

    # ================= 5. 結局：爬出後晃動＋碎屑、咚咚拖影與更快、崩塌鏡頭晃動由小而大再變小 =================
    skip_on(page, True)
    g = C.new_game_via_ui(page, 4)
    C.prep(g, dice=[2], p0=38)
    g.players[1]["position"] = 29; g.players[2]["position"] = 20; g.players[3]["position"] = 12
    g.item_cells = set(); g.hidden = {}
    C.reload_state(page)
    skip_on(page, False)
    C.roll(page)
    page.evaluate("""window.__deb = 0; window.__trail = 0; window.__hard = 0; new MutationObserver((ms) => ms.forEach((m) => { m.addedNodes.forEach((n) => { if (!n.classList) return;
        if (n.classList.contains('fx-debris')) window.__deb++; if (n.classList.contains('thwomp-trail')) window.__trail++; });
        if (m.type === 'attributes' && m.target.id === 'board' && m.target.classList.contains('shake-hard')) window.__hard++; }))
      .observe(document.getElementById('board'), { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });""")
    C.start_sampling(page, """(() => ({ t: performance.now(), off: document.querySelector('.piece[data-player="0"]').classList.contains('offstage'), quake: document.getElementById('board').classList.contains('quake'),
      amp: window.__escape.S.cam.shakeAmp || 0, thw: document.querySelectorAll('#board .token.thwomp').length, deb: window.__deb,
      fall: [...document.querySelectorAll('#board .tile.cell')].filter((t) => t.getAnimations().length).length,
      dur: [...document.querySelectorAll('#board .token.thwomp.fast')].map((t) => getComputedStyle(t).animationDuration) }))()""", step=30)
    page.click("#btn-move", force=True)
    page.wait_for_function("[...document.querySelectorAll('#board .piece.lying')].length >= 3", timeout=40000)
    page.wait_for_timeout(1200)
    S = C.stop_sampling(page)
    off = next((x["t"] for x in S if x["off"]), None)
    qk = [x for x in S if x["quake"]]
    first = next((x["t"] for x in S if x["thw"]), None)
    check("結局：勝利者爬出後地圖晃動＋鏡頭晃動", off and qk and qk[0]["t"] >= off and any(x["amp"] > 0.5 for x in qk), (off, len(qk)))
    deb_before = max((x["deb"] for x in S if first and x["t"] < first), default=0)
    check("結局：爬出後天上與方塊掉下碎屑（咚咚之前）", deb_before >= 25, deb_before)
    firsts = {}
    for x in S:
        if x["thw"] and x["thw"] not in firsts:
            firsts[x["thw"]] = x["t"]
    gaps = [firsts[i + 1] - firsts[i] for i in (1, 2, 3)] if sorted(firsts) == [1, 2, 3, 4] else None
    check("結局：四個咚咚的間隔縮短（每個 < 0.3 秒；V1.10 約 0.32 秒，V1.13.1 約 0.23 秒）", gaps and all(gp < 300 for gp in gaps), gaps)
    durs = {d for x in S for d in x["dur"]}
    check("結局：咚咚下墜高速（V1.13.1 稍微放緩為 0.12 秒落地）", durs == {"0.12s"}, durs)
    tr = page.evaluate("[window.__trail, window.__hard]")
    check("結局：咚咚下墜有拖影（每個 4 個殘影）", tr[0] >= 16, tr)
    check("結局：每一下地圖都劇烈快速震動（shake-hard），同時鏡頭震動", tr[1] >= 4 and any(x["amp"] > 1.5 for x in S if first and x["t"] >= first and x["t"] < first + 1000), tr)
    fall = [x for x in S if x["fall"] > 0]
    if fall:
        t0, t1 = fall[0]["t"], fall[-1]["t"]
        seg = [x for x in S if t0 <= x["t"] <= t1]
        n = len(seg)
        a, b, c = seg[: max(1, n // 8)], seg[n // 3: 2 * n // 3], seg[-max(1, n // 8):]
        avg = lambda L: sum(x["amp"] for x in L) / len(L)
        check("崩塌：鏡頭晃動由小而大再變小（開頭、中段、結尾的幅度）", avg(b) > avg(a) * 1.6 and avg(b) > avg(c) * 1.6 and max(x["amp"] for x in seg) > 2.5, (round(avg(a), 2), round(avg(b), 2), round(avg(c), 2)))
    else:
        check("崩塌：鏡頭晃動由小而大再變小（開頭、中段、結尾的幅度）", False, "沒有取樣到崩塌")
    page.screenshot(path=f"{DOCS}/v111_ruins.png")

    # ================= 6. 回到主畫面：黑方塊轉場 =================
    page.wait_for_selector("#victory:not([hidden])", timeout=60000)
    C.start_sampling(page, "[!document.getElementById('transition').hidden, document.querySelector('.screen.active').id]", step=40)
    page.click("#btn-victory-menu")
    page.wait_for_function("document.querySelector('#screen-world.active') && document.getElementById('transition').hidden", timeout=15000)
    S = C.stop_sampling(page)
    cov = [i for i, x in enumerate(S) if x[0]]
    switch = next((i for i, x in enumerate(S) if x[1] == "screen-world"), None)
    check("勝利畫面「回到主畫面」：先黑方塊蓋住、在黑幕後換成主畫面、再消失", cov and switch is not None and cov[0] < switch <= cov[-1] and page.evaluate("document.getElementById('transition').hidden"), (cov[:1], switch, cov[-1:] if cov else None))
    skip_on(page, True)
    g = C.new_game_via_ui(page, 2)
    skip_on(page, False)
    C.start_sampling(page, "[!document.getElementById('transition').hidden, document.querySelector('.screen.active').id]", step=40)
    page.click("#btn-menu"); page.click("#modal-options .modal-opt")
    page.wait_for_function("document.querySelector('#screen-world.active') && document.getElementById('transition').hidden", timeout=15000)
    S = C.stop_sampling(page)
    cov = [i for i, x in enumerate(S) if x[0]]
    switch = next((i for i, x in enumerate(S) if x[1] == "screen-world"), None)
    check("遊戲中「主選單」：同樣有黑方塊轉場", cov and switch is not None and cov[0] < switch <= cov[-1])
    check("回到主畫面後是正常的主畫面（標題與選單在）", page.evaluate("World.station() === 'menu' && !!document.querySelector('#world-menu.on')"))
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.11 開場世界／鏡頭／管道口／背景／晃動與碎屑／回主畫面轉場 E2E", suite))
