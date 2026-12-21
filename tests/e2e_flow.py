"""V1.10：連貫世界（開場 → 主畫面 → 人數 → 選角 → 開場過場）的端到端測試。執行：python tests/e2e_flow.py

這支測試會真的播放開場與過場動畫（不使用 escape_skip_cutscenes），所以比較久（約 2～3 分鐘）。
"""
import os
import sys
import time

os.environ["E2E_SHOW_INTRO"] = "1"
os.environ["E2E_SHOW_CUTSCENES"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
SHOTS = C.SHOTS
DOCS = os.path.join(C.ROOT, "docs", "screenshots")
os.makedirs(DOCS, exist_ok=True)

INFO = "World.info()"
WATCH = """(() => {
  window.__flow = { screens: [], bubbles: [], spiky: 0, bonked: false, t0: performance.now(), beats: {} };
  const F = window.__flow, now = () => (performance.now() - F.t0) / 1000;
  const act = () => [...document.querySelectorAll('.screen.active')].map((e) => e.id).join(',');
  let last = act(); F.screens.push(last);
  new MutationObserver(() => { const a = act(); if (a !== last) { last = a; F.screens.push(a); } })
    .observe(document.body, { subtree: true, attributes: true, attributeFilter: ['class'] });
  new MutationObserver((ms) => ms.forEach((m) => m.addedNodes.forEach((n) => {
    if (!n.classList) return;
    if (n.classList.contains('wbubble')) F.bubbles.push(n.textContent);
    if (n.classList.contains('wspiky') && !n.classList.contains('big')) F.spiky++;
  }))).observe(document.getElementById('world-stage'), { subtree: true, childList: true });
  const tick = () => {
    const i = World.info();
    if (i.holeOpen && F.beats.hole === undefined) F.beats.hole = now();
    if (document.querySelector('#world-title.in') && F.beats.title === undefined) F.beats.title = now();
    if (document.querySelector('#world-menu.on') && F.beats.menu === undefined) F.beats.menu = now();
    if (document.querySelector('.wactor[data-char="yellow"].bonked')) F.bonked = true;
    if (!i.introRunning && F.beats.end === undefined && now() > 1) F.beats.end = now();
    if (F.beats.end === undefined || F.keep) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})()"""


def fresh_intro(page, size=None):
    if size:
        page.set_viewport_size(size)
    page.goto(C.URL)
    page.evaluate("localStorage.removeItem('escape_skip_intro'); sessionStorage.clear()")
    page.goto(C.URL)
    page.wait_for_function("window.World && World.isIntro()", timeout=10000)


def wait_station(page, st, timeout=15000):
    try:
        page.wait_for_function(f"World.station() === '{st}' && !window.__escape.S.worldBusy", timeout=timeout)
    except Exception:
        print("  （等待站點逾時）", page.evaluate("[World.station(), window.__escape.S.worldBusy, World.isIntro(), [...document.querySelectorAll('.screen.active')].map((e) => e.id)]"), ERRORS)
        raise


def same_world(a, b, tol=2.0):
    if a["station"] != b["station"] or a["holeOpen"] != b["holeOpen"]:
        return False
    for x, y in zip(a["actors"], b["actors"]):
        if abs(x["x"] - y["x"]) > tol or abs(x["y"] - y["y"]) > tol or x["hidden"] != y["hidden"]:
            return False
    return abs(a["camT"]["x"] - b["camT"]["x"]) < tol and abs(a["camT"]["z"] - b["camT"]["z"]) < 1e-3


def rects(page, sels):
    return page.evaluate("(ss) => ss.map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)]; })", sels)


ERRORS = []


def suite(page):
    errors = ERRORS
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 開場：一鏡到底，結尾就是主畫面 =================
    fresh_intro(page)
    page.evaluate(WATCH)
    layer_x = []
    t0 = time.time()
    for t in (1.0, 2.5, 4.4, 6.3, 8.4):
        page.wait_for_timeout(max(0, int((t - (time.time() - t0)) * 1000)))
        layer_x.append(page.evaluate("[...document.querySelectorAll('#world-stage .wlayer')].map((l) => [l.dataset.f, new DOMMatrix(getComputedStyle(l).transform).m41])"))
        page.screenshot(path=f"{DOCS}/v110_intro_{t:04.1f}s.png")
    page.wait_for_function("window.__flow.beats.end !== undefined", timeout=15000)
    F = page.evaluate("window.__flow")
    b = F["beats"]
    check("開場：全程只有 #screen-world（沒有切換 .screen）", set(F["screens"]) == {"screen-world"}, str(F["screens"]))
    check("開場長度 9.5～11 秒", 9.5 <= b["end"] <= 11, f"{b['end']:.2f}")
    check("開場節拍：先塌陷（5.5～6.6s），再掉標題（7.3～8.4s），再出選單（8.4～9.6s）",
          5.5 <= b["hole"] <= 6.6 and 7.3 <= b["title"] <= 8.4 and 8.4 <= b["menu"] <= 9.6, str(b))
    check("開場：球蓋姆丟了至少 3 顆刺球", F["spiky"] >= 3, str(F["spiky"]))
    check("開場：其中一顆刺球砸到黃色（頭上冒星）", F["bonked"])
    facs = sorted({float(f) for f, _ in layer_x[0]})
    check("視差：至少 5 個以不同速度移動的圖層", len([f for f in facs if f > 0]) >= 5, str(facs))
    moved = {}
    for (f, x0), (_, x1) in zip(layer_x[0], layer_x[2]):
        moved[float(f)] = abs(x1 - x0)
    mv = [moved[f] for f in sorted(moved) if f > 0]
    check("視差：越近的圖層移動越多（前景草最快）", all(mv[i] < mv[i + 1] for i in range(len(mv) - 1)) and max(moved, key=moved.get) == max(facs), str(moved))
    ref = page.evaluate(INFO)
    check("開場最後一格：主畫面（洞已打開、標題與選單都在）",
          ref["station"] == "menu" and ref["holeOpen"] and page.evaluate("!!document.querySelector('#world-title.in') && !!document.querySelector('#world-menu.on')"))
    edge = page.evaluate("World.ORDER.map((c, i) => World.EDGE(i))")
    check("主畫面：四個角色站在洞邊", all(abs(a["x"] - e) < 1 for a, e in zip(ref["actors"], edge)) and all(a["x"] < page.evaluate("World.HOLE0") for a in ref["actors"]))
    # V1.12.1：開場每次開啟都播放，不再記錄「已看過」
    page.screenshot(path=f"{DOCS}/v110_menu.png")

    # ================= 2. 主畫面閒置：標題與按鈕不晃，角色有小動作 =================
    r0 = rects(page, ["#world-title", "#btn-start", "#btn-rules", "#btn-intro"])
    acts = []
    for _ in range(24):
        page.wait_for_timeout(250)
        acts.append(page.evaluate(INFO))
    r1 = rects(page, ["#world-title", "#btn-start", "#btn-rules", "#btn-intro"])
    check("主畫面閒置：標題與按鈕完全不動", r0 == r1, f"{r0} vs {r1}")
    check("主畫面閒置：球蓋姆在空中輕飄（有漂浮動畫）", page.evaluate("getComputedStyle(document.querySelector('.wlakitu img')).animationName") == "lakfloat")
    check("主畫面閒置：角色有小動作（探頭／推擠）", len({tuple(round(a["x"]) for a in s0["actors"]) + tuple(round(a["rot"]) for a in s0["actors"]) for s0 in acts}) > 1)
    check("主畫面 DOM 元素 ≤ 300", page.evaluate("document.querySelectorAll('#screen-world *').length") <= 300,
          str(page.evaluate("document.querySelectorAll('#screen-world *').length")))

    title_rect = rects(page, ["#world-title"])

    # ================= 3. 四種跳過方式都會停在與播完一模一樣的最後一格 =================
    for how in ("click", "Enter", "Space", "Escape", "button"):
        fresh_intro(page)
        page.wait_for_timeout(1800)
        if how == "click":
            page.mouse.click(400, 300)
        elif how == "button":
            page.click("#intro-skip")
        else:
            page.keyboard.press(how)
        page.wait_for_function("!World.isIntro() && World.station() === 'menu'", timeout=4000)
        page.wait_for_timeout(200)
        got = page.evaluate(INFO)
        ok = same_world(got, ref) and page.evaluate("!!document.querySelector('#world-title.in') && !!document.querySelector('#world-menu.on')") \
            and rects(page, ["#world-title"]) == title_rect                    # 標題直接定格在最後位置（不重播掉落）
        check(f"跳過開場（{how}）：直接到主畫面，畫面與播完相同", ok, f"{got['camT']} vs {ref['camT']}")
    page.reload()
    page.wait_for_function("window.World && World.isIntro()", timeout=8000)
    check("重新整理：一開始就再播一次開場動畫（V1.12.1）", page.evaluate("World.isIntro()"))
    page.keyboard.press("Escape")
    page.wait_for_function("!World.isIntro() && World.station() === 'menu'", timeout=4000)
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")       # 之後的步驟直接進主畫面（測試專用開關）

    # ================= 4. 開始遊戲：洞邊崩落、角色退到站位 =================
    page.evaluate(WATCH.replace("if (F.beats.end === undefined || F.keep)", "if (true)"))
    t = time.time()
    page.click("#btn-start")
    page.wait_for_timeout(450)
    page.screenshot(path=f"{DOCS}/v110_retreat.png")
    mid = page.evaluate(INFO)
    wait_station(page, "count")
    dt = time.time() - t
    cnt = page.evaluate(INFO)
    hole0 = page.evaluate("World.HOLE0")
    st = page.evaluate("World.ORDER.map((c, i) => World.STATION(i))")
    check("開始遊戲：退後約 1.2 秒內完成（≤ 1.8 秒）", dt <= 1.8, f"{dt:.2f}s")
    check("退後途中：角色正在離開洞邊（介於洞邊與站位之間）", any(st[i] + 2 < a["x"] < edge[i] - 2 for i, a in enumerate(mid["actors"])))
    front = max(a["x"] for a in cnt["actors"])
    check("退後距離：最前面的角色離洞口 400～450px", 400 <= hole0 - front <= 450, f"{hole0 - front}")
    check("人數站：角色站在站位上", all(abs(a["x"] - s) < 1 for a, s in zip(cnt["actors"], st)))
    check("人數站：標題與主選單淡出", not page.evaluate("!!document.querySelector('#world-menu.on')") and not page.evaluate("!!document.querySelector('#world-title.in')"))
    check("人數站：鏡頭拉近（zoom 比主畫面大）", cnt["camT"]["z"] > ref["camT"]["z"])
    blocks = page.evaluate("[...document.querySelectorAll('.wcount[data-count]')].map((b) => [b.dataset.count, b.textContent.trim()])")
    check("人數站：三個 ？ 方塊（2／3／4 人）", sorted(x[0] for x in blocks) == ["2", "3", "4"], str(blocks))
    page.screenshot(path=f"{DOCS}/v110_count.png")
    # 回主畫面 → 角色踮腳回到洞邊
    page.click("#btn-count-back")
    wait_station(page, "menu")
    back = page.evaluate(INFO)
    check("人數站 ← 返回：角色回到洞邊、標題選單回來", all(abs(a["x"] - e) < 1 for a, e in zip(back["actors"], edge)) and page.evaluate("!!document.querySelector('#world-menu.on')"))
    page.click("#btn-start")
    wait_station(page, "count")

    # 頂方塊
    page.evaluate("window.__bumps = []; document.querySelectorAll('.wcount').forEach((b) => { const o = b.animate; b.animate = function (...a) { window.__bumps.push(b.dataset.count); return o.apply(this, a); }; })")
    page.click(".wcount[data-count='3']")
    page.wait_for_timeout(160)
    jumper = page.evaluate(INFO)["actors"][2]
    check("點 3 人方塊：方塊正上方的角色跳起來頂它", jumper["y"] < page.evaluate("World.GROUND") - 20, str(jumper))
    page.screenshot(path=f"{DOCS}/v110_count_bump.png")
    wait_station(page, "select")
    check("頂方塊：方塊被頂動（晃動動畫）", "3" in page.evaluate("window.__bumps"))
    sel = page.evaluate(INFO)
    check("選角站：角色位置與人數站相同（沒有瞬移）", all(abs(a["x"] - b2["x"]) < 1 for a, b2 in zip(sel["actors"], cnt["actors"])))
    check("選角站：鏡頭再拉近", sel["camT"]["z"] > cnt["camT"]["z"])
    check("選角站：提示「玩家 1，請選擇你的角色」", "玩家 1，請選擇你的角色" in page.inner_text("#select-title"), page.inner_text("#select-title"))
    check("選角站：未選滿時「開始冒險」不能按", page.evaluate("document.getElementById('btn-begin').disabled"))
    page.screenshot(path=f"{DOCS}/v110_select.png")

    # ================= 5. 選角細節 =================
    page.click(".wactor[data-char='red']", force=True)
    page.wait_for_timeout(300)
    check("點紅色：先做招牌手勢（比 YA）", page.evaluate("document.querySelector('.wactor[data-char=red] img').src === Sprites.url('gesture', 'red')"))
    page.wait_for_function("document.querySelector('.wactor[data-char=red] .wbadge')", timeout=4000)
    check("紅色：頭上掛上 P1 牌子並往前一步", page.inner_text(".wactor[data-char=red] .wbadge").strip() == "P1" and page.evaluate("document.querySelector('.wactor[data-char=red]').classList.contains('front')"))
    check("提示換成玩家 2", "玩家 2" in page.inner_text("#select-title"))
    page.click(".wactor[data-char='red']", force=True)
    page.wait_for_timeout(500)
    check("已選的角色不能再被選", page.evaluate("document.querySelectorAll('.wbadge').length") == 1 and "玩家 2" in page.inner_text("#select-title"))
    page.click("#btn-chars-undo")
    page.wait_for_timeout(400)
    check("重選上一位：P1 牌子拿掉", page.evaluate("document.querySelectorAll('.wbadge').length") == 0 and "玩家 1" in page.inner_text("#select-title"))
    for c in ("red", "pink", "yellow"):
        page.click(f".wactor[data-char='{c}']", force=True)
        page.wait_for_function(f"document.querySelector('.wactor[data-char={c}] .wbadge')", timeout=4000)
    page.wait_for_timeout(300)
    page.screenshot(path=f"{DOCS}/v110_select_leaving.png")
    page.wait_for_function("World.info().actors.find((a) => a.c === 'green').hidden", timeout=8000)
    full = page.evaluate(INFO)
    g = next(a for a in full["actors"] if a["c"] == "green")
    check("選滿：沒被選的綠色揮手走進旁邊的水管", g["gone"] and g["hidden"] and abs(g["x"] - page.evaluate("World.PIPE_X")) < 80, str(g))
    check("選滿：牌子 P1 紅、P2 粉、P3 黃", {a["c"]: a["badge"] for a in full["actors"] if a["badge"]} == {"red": "P1", "pink": "P2", "yellow": "P3"})
    page.wait_for_function("!document.getElementById('btn-begin').disabled", timeout=4000)
    check("選滿：沒被選的人進水管之後，「開始冒險」可以按", not page.evaluate("document.getElementById('btn-begin').disabled"))
    page.screenshot(path=f"{DOCS}/v110_select_full.png")

    # ================= 6. 返回導覽：牌子拿掉、離開的角色從水管回來 =================
    page.click("#btn-chars-back")
    wait_station(page, "count")
    bk = page.evaluate(INFO)
    check("選角 ← 返回人數：牌子全拿掉、綠色從水管回來站回站位",
          not any(a["badge"] for a in bk["actors"]) and not any(a["gone"] or a["hidden"] for a in bk["actors"])
          and all(abs(a["x"] - s) < 1 for a, s in zip(bk["actors"], st)), str(bk["actors"]))
    check("返回人數：人數方塊再次出現", page.evaluate("document.querySelector('#world-count').classList.contains('on')"))

    # ================= 7. 開場過場：2／3／4 人的規則 =================
    def run_start(n, chars, expect, first_line):
        page.goto(C.URL)
        page.evaluate("sessionStorage.clear()")
        page.goto(C.URL)
        wait_station(page, "menu")
        page.click("#btn-start")
        wait_station(page, "count")
        page.click(f".wcount[data-count='{n}']")
        wait_station(page, "select")
        for c in chars:
            page.click(f".wactor[data-char='{c}']", force=True)
            page.wait_for_function(f"document.querySelector('.wactor[data-char={c}] .wbadge')", timeout=4000)
        page.evaluate(WATCH.replace("if (F.beats.end === undefined || F.keep)", "if (true)"))
        page.evaluate("""window.__run = []; (function s() { const i = World.info(); if (i.station === 'start') window.__run.push(i.actors.map((a) => [a.c, a.x, a.y])); if (window.__run.length < 4000) setTimeout(s, 40); })()""")
        page.click("#btn-begin")
        if n == 3:
            page.wait_for_timeout(2200)
            page.screenshot(path=f"{DOCS}/v110_start_pan.png")
        page.wait_for_selector("#screen-game.active", timeout=40000)
        Fx = page.evaluate("window.__flow")
        run = page.evaluate("window.__run")
        bub = Fx["bubbles"]
        check(f"{n} 人過場：第一位玩家說對台詞（{first_line}）", first_line in bub, str(bub))
        for e in expect:
            check(f"{n} 人過場：出現「{e}」", e in bub, str(bub))
        p1 = chars[0]
        xs = [next(x for c, x, y in fr if c == p1) for fr in run]
        start_x = min(xs[len(xs) // 4:]) if xs else 0
        check(f"{n} 人過場：P1 助跑距離 400～450px", 400 <= page.evaluate("World.HOLE0") - start_x <= 450, f"{page.evaluate('World.HOLE0') - start_x}")
        ys = {c: max(y for fr in run for cc, x, y in fr if cc == c) for c in chars}
        check(f"{n} 人過場：所有玩家都掉進洞裡", all(v > page.evaluate("World.GROUND") + 200 for v in ys.values()), str(ys))
        check(f"{n} 人過場：之後才進入遊戲畫面（world → game）", Fx["screens"][-1] == "screen-game" and "screen-world" in Fx["screens"][0], str(Fx["screens"]))
        C.wait_idle(page)
        check(f"{n} 人過場後：棋盤上有 {n} 顆棋子", page.evaluate("document.querySelectorAll('#board .piece').length") == n)

    run_start(2, ["red", "green"], ["（氣笑了）", "哇啊！"], "快看！我們要發財啦！")
    run_start(3, ["red", "pink", "yellow"], ["（氣笑了）", "好險……", "煞不住啦！"], "就當是獻給妳的彩禮了！")
    run_start(4, ["yellow", "red", "green", "pink"], ["（氣笑了）", "好險……", "呼～", "煞不住啦！"], "誰都別跟我搶呀！")
    page.reload()
    page.wait_for_selector("#screen-game.active", timeout=10000)
    check("遊戲中重新整理：回到遊戲（不是主畫面）", page.evaluate("document.querySelectorAll('#board .piece').length") == 4)

    # ================= 8. 解析度：1920×1080、3440×1440 沒有空隙、縮放不變形 =================
    for w, h in ((1920, 1080), (3440, 1440)):
        page.set_viewport_size({"width": w, "height": h})
        page.goto(C.URL)
        page.evaluate("sessionStorage.clear()")
        page.goto(C.URL)
        wait_station(page, "menu")
        page.wait_for_timeout(500)
        cov = page.evaluate("""([w, h]) => [[3, 3], [w - 3, 3], [3, h - 3], [w - 3, h - 3], [w / 2, h - 3]].map(([x, y]) => { const e = document.elementFromPoint(x, y); return !!(e && e.closest('#world-stage')); })""", [w, h])
        check(f"{w}×{h}：四個角落都是場景（沒有黑邊空隙）", all(cov), str(cov))
        ar = page.evaluate("(() => { const r = document.querySelector('.wactor[data-char=red] img').getBoundingClientRect(); return r.width / r.height; })()")
        page.set_viewport_size({"width": w // 2 + 37, "height": h})
        page.wait_for_timeout(300)
        ar2 = page.evaluate("(() => { const r = document.querySelector('.wactor[data-char=red] img').getBoundingClientRect(); return r.width / r.height; })()")
        check(f"{w}×{h}：改變視窗大小角色不變形", abs(ar - ar2) < 0.02, f"{ar:.3f} vs {ar2:.3f}")
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(200)
        page.screenshot(path=f"{DOCS}/v110_menu_{w}x{h}.png")
        C.open_select(page, 3)
        C.pick(page, ["red"])                                  # Playwright 點擊前會 scrollIntoView；場景不能因此被捲動偏掉
        page.wait_for_function("(() => { const i = World.info(); return Math.abs(i.cam.x - i.camT.x) < 1 && Math.abs(i.cam.z - i.camT.z) < 0.002; })()", timeout=8000)
        cen = page.evaluate("""(() => { const rs = [...document.querySelectorAll('.sel-char img')].map((e) => e.getBoundingClientRect());
          return [(Math.min(...rs.map((r) => r.left)) + Math.max(...rs.map((r) => r.right))) / 2, innerWidth, document.getElementById('world-stage').scrollLeft]; })()""")
        check(f"{w}×{h}：選角站的四位角色在畫面中央、場景沒有被捲動", abs(cen[0] - cen[1] / 2) < cen[1] * 0.02 and cen[2] == 0, str(cen))
        page.screenshot(path=f"{DOCS}/v110_select_{w}x{h}.png")
    page.set_viewport_size({"width": 1280, "height": 720})

    check("全程沒有頁面錯誤", not errors, "; ".join(errors[:3]))


if __name__ == "__main__":
    C.run_suite("V1.10 連貫世界流程", suite)
