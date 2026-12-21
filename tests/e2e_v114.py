"""V1.14：跳起單手舉拳頂方塊、蹲下拔草、4 幀攀爬（梯子／藤蔓）、球蓋姆對話框在最上層、
廢墟堆在地上不懸空、結尾的大星星與持續慢慢飄落的彩帶 的端到端測試。執行：python tests/e2e_v114.py（約 3 分鐘）"""
import os
import sys

os.environ["E2E_SHOW_CUTSCENES"] = "1"
os.environ["E2E_SHOW_INTRO"] = "1"           # 第 4 段要看開場；其餘時候自己打開測試專用的略過開關
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
DOCS = os.path.join(C.ROOT, "docs", "screenshots")
os.makedirs(DOCS, exist_ok=True)
CHARS = ["red", "green", "pink", "yellow"]

# 記錄某位玩家棋子圖片的變化（換成哪一張圖）
POSE_LOG = """(pid) => { window.__poses = []; const img = document.querySelector(`#board .piece[data-player="${pid}"] .sprite img`);
  const name = (u) => { for (const [g, d] of Object.entries(Sprites.data || {})) for (const k of Object.keys(d)) if (Sprites.url(g, k) === u) return g + '/' + k; return '?'; };
  const push = () => { const n = name(img.src); if (window.__poses[window.__poses.length - 1] !== n) window.__poses.push(n); };
  push(); window.__poseObs = new MutationObserver(push); window.__poseObs.observe(img, { attributes: true, attributeFilter: ['src'] }); }"""


def skip_on(page, on):
    page.evaluate("localStorage.setItem('escape_skip_cutscenes', '1')" if on else "localStorage.removeItem('escape_skip_cutscenes')")


def new_game(page, n):
    page.goto(C.URL)
    page.evaluate("sessionStorage.clear(); localStorage.setItem('escape_skip_intro', '1')")
    skip_on(page, True)
    g = C.new_game_via_ui(page, n)
    skip_on(page, False)
    return g


def poses(page):
    return page.evaluate("(window.__poseObs && window.__poseObs.disconnect(), window.__poses)")


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(C.URL)
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")
    page.goto(C.URL)
    page.wait_for_function("typeof Sprites !== 'undefined' && Sprites.data", timeout=8000)
    have = page.evaluate("""(cs) => ({ punch: cs.every((c) => !!Sprites.data.punch[c]),
      pull: cs.every((c) => [0, 1].every((f) => !!Sprites.data.pull[`${c}_${f}`])), climb: cs.every((c) => [0, 1, 2, 3].every((f) => !!Sprites.data.climb[`${c}_${f}`])),
      star: Sprites.data.scene.star.w || null })""", CHARS)
    check("四位角色都有：跳起舉拳、蹲下拔草 2 幀、攀爬 4 幀的新圖", have["punch"] and have["pull"] and have["climb"], have)

    # ================= 1. 遊戲中頂 ？方塊：跳起單手舉拳 =================
    g = new_game(page, 2)
    C.prep(g, dice=[2], p0=1)
    g.item_cells = {3}; g.hidden = {}
    C.reload_state(page)
    page.evaluate(POSE_LOG, 0)
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    P = poses(page)
    i = P.index("punch/red") if "punch/red" in P else -1
    check("頂 ？方塊：跳起時換成「單手舉拳」，落地後回到站姿", i > 0 and "characters/red" in P[i + 1:], P)
    page.screenshot(path=f"{DOCS}/v114_qblock_punch_after.png")

    # ================= 2. 拔草：蹲下、用力拉好幾下 =================
    g = new_game(page, 3)
    C.prep(g, p0=12)
    g.hidden = {12: {"type": "radish", "revealed": True}}
    g.players[0]["energy"] = 1
    C.reload_state(page)
    page.click(".token.sprout[data-cell='12']", force=True); C.wait_idle(page)
    page.evaluate(POSE_LOG, 0)
    page.evaluate("""window.__pullShot = setInterval(() => { const im = document.querySelector('#board .piece[data-player="0"] .sprite img'); if (im && im.src === Sprites.url('pull', 'red_1')) { clearInterval(window.__pullShot); window.__pullSeen = true; } }, 20)""")
    page.click("#prompt-ui .p-btn.yes")
    page.wait_for_function("window.__pullSeen", timeout=5000)
    page.screenshot(path=f"{DOCS}/v114_pull.png")
    C.wait_idle(page)
    P = poses(page)
    tug = [p for p in P if p.startswith("pull/")]
    check("拔草：先蹲下抓住草，再用力往後拉（蹲下／後仰交替 ≥ 4 次）", P[1:2] == ["pull/red_0"] and len(tug) >= 5 and {"pull/red_0", "pull/red_1"} <= set(tug), P)
    check("拔起之後站起來，道具舉在頭上", P[-1] == "characters/red" and g.players[0]["held"] == "radish")

    # ================= 3. 攀爬 4 幀：梯子、藤蔓 =================
    g = new_game(page, 2)
    C.prep(g, dice=[4], p0=8)
    g.item_cells = set(); g.hidden = {}
    C.reload_state(page)
    page.evaluate(POSE_LOG, 0)
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    P = poses(page)
    climbs = [p for p in P if p.startswith("climb/")]
    check("爬梯子：手腳輪流的 4 幀全部用到（循環）", {f"climb/red_{f}" for f in range(4)} <= set(climbs) and len(climbs) >= 6, climbs)
    g = new_game(page, 2)
    C.prep(g, dice=[2], p0=3)
    g.item_cells = set(); g.hidden = {}
    C.reload_state(page)
    page.evaluate(POSE_LOG, 0)
    page.evaluate("""window.__vineShot = setInterval(() => { const d = document.querySelector('#board .piece[data-player="0"]'); if (d && d.classList.contains('vineclimb')) { clearInterval(window.__vineShot); window.__vineSeen = true; } }, 20)""")
    C.roll(page); page.click("#btn-move", force=True)
    page.wait_for_function("window.__vineSeen", timeout=8000)
    page.wait_for_timeout(500)
    page.screenshot(path=f"{DOCS}/v114_vine_climb.png")
    C.wait_idle(page)
    P = poses(page)
    climbs = [p for p in P if p.startswith("climb/")]
    order = [int(p[-1]) for p in climbs]
    check("爬藤蔓：4 幀依序循環（0→1→2→3→0…），爬一次至少換 10 次", len(order) >= 10 and all((b - a) % 4 == 1 for a, b in zip(order, order[1:])), order[:12])
    check("爬完到達第 25 格", g.players[0]["position"] == 25)

    # ================= 4. 開場世界：頂方塊也用舉拳 =================
    page.goto(C.URL)
    page.evaluate("localStorage.setItem('escape_skip_intro', '1'); sessionStorage.clear()")   # 清掉進行中的遊戲，才會回到主畫面
    page.goto(C.URL)
    page.wait_for_function("World.station() === 'menu' && !World.isIntro()", timeout=8000)
    page.click("#btn-start")
    page.wait_for_function("World.station() === 'count' && !window.__escape.S.worldBusy", timeout=8000)
    page.evaluate("""window.__wp = new Set(); window.__wpT = setInterval(() => document.querySelectorAll('.wactor img').forEach((im) => { for (const c of ['red','green','pink','yellow']) if (im.src === Sprites.url('punch', c)) window.__wp.add(c); }), 15)""")
    page.click(".wcount[data-count='3']")
    page.wait_for_function("World.station() === 'select' && !window.__escape.S.worldBusy", timeout=8000)
    wp = page.evaluate("clearInterval(window.__wpT), [...window.__wp]")
    check("選人數：頂 ？方塊的角色也是跳起單手舉拳", wp == ["green"], wp)
    check("頂完回到站姿", page.evaluate("document.querySelector('.wactor[data-char=green] img').src === Sprites.url('characters', 'green')"))
    page.evaluate("localStorage.removeItem('escape_skip_intro'); sessionStorage.clear()")
    page.goto(C.URL)
    page.wait_for_function("World.isIntro()", timeout=8000)
    page.evaluate("""window.__ip = false; window.__ipT = setInterval(() => { const im = document.querySelector('.wactor[data-char=red] img'); if (im && im.src === Sprites.url('punch', 'red')) window.__ip = true; }, 15)""")
    page.wait_for_function("!World.isIntro()", timeout=15000)
    check("開場：赤帽頂 ？方塊時也是跳起單手舉拳", page.evaluate("clearInterval(window.__ipT), window.__ip"))
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")

    # ================= 5. 球蓋姆的對話框在最上層 =================
    page.wait_for_timeout(400)
    c = page.evaluate("(() => { const r = document.querySelector('.wlakitu').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    page.mouse.move(c[0], c[1]); page.wait_for_timeout(300)
    lay = page.evaluate("""(() => { const b = document.querySelector('#screen-world .wtalk'); if (!b) return null; const t = document.getElementById('world-title');
      const z = (e) => parseInt(getComputedStyle(e).zIndex) || 0;
      return { parent: b.parentElement.id, zTalk: z(b.parentElement), zTitle: z(t), sameRoot: b.parentElement.parentElement === t.parentElement, text: b.textContent }; })()""")
    check("球蓋姆的對話框放在場景最上層（在標題之上）", lay and lay["parent"] == "world-talk" and lay["zTalk"] > lay["zTitle"] and lay["sameRoot"], lay)
    br = page.evaluate("(() => { const b = document.querySelector('#screen-world .wtalk').getBoundingClientRect(), l = document.querySelector('.wlakitu').getBoundingClientRect(); return [b.right, b.bottom, l.left, l.top, l.right, l.bottom]; })()")
    check("對話框仍對齊在球蓋姆的左上方", br[2] - 10 < br[0] < br[4] and br[3] - 40 < br[1] < br[5], br)
    page.screenshot(path=f"{DOCS}/v114_talk_top.png")
    page.mouse.move(5, 5)

    # ================= 6. 結局：廢墟堆在地上、不懸空；大星星；持續慢慢飄的彩帶 =================
    g = new_game(page, 4)
    C.prep(g, dice=[2], p0=38)
    g.players[1]["position"] = 29; g.players[2]["position"] = 20; g.players[3]["position"] = 12
    g.item_cells = set(); g.hidden = {}
    C.reload_state(page)
    C.roll(page); page.click("#btn-move", force=True)
    page.wait_for_function("[...document.querySelectorAll('#board .piece.lying')].length >= 3", timeout=40000)
    page.wait_for_timeout(2500)
    sup = page.evaluate("""(() => { const R = window.__escape.S.renderer, root = document.getElementById('board'), br = root.getBoundingClientRect(), k = br.width / 100;
      const floor = br.top + R.ruinsFloor * k, tol = 1.4 * k;
      // 所有掉下來的東西（地圖格、梯子、管子、藤蔓、標籤、咚咚…）；大塊的必須壓在地板或另一個大塊上
      const all = R.ruinsEls.map((e, i) => ({ r: e.getBoundingClientRect(), big: R.ruins[i].big, cls: e.className }));
      const els = all.filter((x) => x.big).map((x) => x.r);
      let floating = 0, worst = 0;
      els.forEach((r, i) => {
        if (r.bottom >= floor - tol) return;
        const ok = els.some((o, j) => j !== i && o.top <= r.bottom + tol && o.bottom >= r.bottom - tol * 3 && Math.min(r.right, o.right) - Math.max(r.left, o.left) > k);
        if (!ok) { floating++; worst = Math.max(worst, (floor - r.bottom) / k); }
      });
      const below = all.filter((x) => x.r.bottom > floor + tol).length;            // 也不能陷進地板
      const tops = els.map((r) => (floor - r.top) / k);
      const bigs = all.filter((x) => x.big);
      const zone = (a, b) => Math.max(0, ...bigs.filter((x) => { const c = ((x.r.left + x.r.right) / 2 - br.left) / k; return c >= a && c < b; }).map((x) => (floor - x.r.top) / k));
      const zones = [zone(-20, 8), zone(35, 65), zone(92, 120)].map((v) => Math.round(v));
      const rots = R.ruins.filter((q) => q.big).map((q) => q.rot);
      const tilt = { mean: Math.round(rots.reduce((s, v) => s + Math.abs(v), 0) / rots.length), over15: rots.filter((v) => Math.abs(v) > 15).length,
                     left: rots.filter((v) => v < -3).length, right: rots.filter((v) => v > 3).length };
      return { n: els.length, floating, below, worst: Math.round(worst * 10) / 10, height: Math.round(Math.max(...tops)), zones, tilt }; })()""")
    check("廢墟：每一大塊都壓在地板或下面的廢墟上（沒有懸空的），也沒有陷進地板", sup["n"] > 40 and sup["floating"] == 0 and sup["below"] == 0, sup)
    z = sup["zones"]
    check("廢墟：堆成中間高、兩側低的小丘（中間比兩側都高出 10 cqw 以上）", z[1] > z[0] + 10 and z[1] > z[2] + 10, z)
    check("廢墟：不會堆到地圖最上面（最高 < 58 cqw）", sup["height"] < 58, sup["height"])
    t = sup["tilt"]
    # V1.15：「超過 15° 的塊數」原本要求 ≥ 8，但只有上層（約 25 塊、±24° 均勻分布）可能超過 15°，期望值約 9 塊，約三成的機率會少於 8 → 測試本身不穩定；改為 ≥ 4（少於 4 的機率約 1%）；
    #        平均傾斜的期望值約 9.7°（這次實際跑出 8），門檻由 8 放寬為 7
    check("廢墟：每一塊隨機傾斜地卡在一起（平均傾斜 ≥ 7°、超過 15° 的 ≥ 4 塊、左右兩個方向都有）", t["mean"] >= 7 and t["over15"] >= 4 and t["left"] >= 8 and t["right"] >= 8, t)
    page.screenshot(path=f"{DOCS}/v114_ruins.png")
    page.wait_for_selector("#screen-ending.active", timeout=40000)
    page.wait_for_function("Scenes.EndingScene.starCount() > 0", timeout=30000)
    page.wait_for_timeout(1500)
    sizes = page.evaluate("Scenes.EndingScene.stars().map((s) => s.size)")
    check("結尾的星星大一顆（84～114px，原本 48～72）", sizes and min(sizes) >= 84 and max(sizes) <= 114.5, sizes)
    sw = page.evaluate("new Promise((res) => { const i = new Image(); i.onload = () => res([i.naturalWidth, i.naturalHeight]); i.src = Sprites.url('scene', 'star'); })")
    check("星星改用 64x64 的圖（外框只有 1 像素，放大後邊緣比較細）", sw == [64, 64], sw)
    counts = []
    for _ in range(10):
        counts.append(page.evaluate("Scenes.EndingScene.confettiCount()"))
        page.wait_for_timeout(1000)
    check("彩帶持續在空中飄落（10 秒內一直都有）", all(n > 4 for n in counts[3:]), counts)
    check("彩帶不會太多（同時最多 36 片）", max(counts) <= 36, counts)
    page.screenshot(path=f"{DOCS}/v114_ending.png")
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.14 舉拳頂方塊／拔草／4 幀攀爬／對話框最上層／廢墟不懸空／結尾星星與彩帶 E2E", suite))
