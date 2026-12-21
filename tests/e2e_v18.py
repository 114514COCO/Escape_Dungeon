"""V1.8：場景美術重繪、選角手勢、過場節奏與台詞、草 4 幀、球蓋姆釣線、終點牌子、逐個咚咚與崩塌、雲上旗幟 的端到端測試。
執行：python tests/e2e_v18.py（約 3 分鐘）"""
import os
import sys
import time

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


def open_select(page, n):
    skip_on(page, False)
    page.evaluate("sessionStorage.clear()")
    page.goto(C.URL)
    C.open_select(page, n)


# V1.10：過場改在連貫世界中播放，鏡頭位置用 World.info() 取得（世界座標）
TEAM = """(() => ({ t: performance.now(), st: World.station(), a: World.info().actors.filter((a) => a.badge).map((a) => [a.x, a.y]),
  cam: World.info().cam.x, bub: [...document.querySelectorAll('#world-stage .sbubble')].map(b => [b.textContent, b.className]) }))()"""


def run_until_bubble(page, order):
    """播放開場過場到第一句台詞出現為止，回傳取樣資料；之後按「跳過」。"""
    open_select(page, len(order))
    C.pick(page, order)
    C.start_sampling(page, TEAM, step=40)
    t0 = page.evaluate("performance.now()")
    page.click("#btn-begin")
    page.wait_for_function("World.station() === 'start' && [...document.querySelectorAll('#world-stage .sbubble')].length > 0", timeout=30000)
    page.wait_for_timeout(300)
    S = C.stop_sampling(page)
    page.click("#sel-skip")
    page.wait_for_function("document.querySelector('#screen-game.active') && !window.__escape.S.busy && !window.__escape.S.cutscene", timeout=30000)
    return t0, S


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 選角站的美術與版面（V1.10：連貫世界） =================
    open_select(page, 4)
    page.wait_for_function("(() => { const i = World.info(); return Math.abs(i.cam.x - i.camT.x) < 1 && Math.abs(i.cam.z - i.camT.z) < 0.002; })()", timeout=8000)   # 等鏡頭停好
    info = page.evaluate("""(() => {
      const rs = [...document.querySelectorAll('.sel-char')].map(e => e.querySelector('img').getBoundingClientRect());
      const l = Math.min(...rs.map(r => r.left)), r = Math.max(...rs.map(r => r.right));
      const pipe = document.querySelector('.wpipe.exit').getBoundingClientRect();
      const g = [...document.querySelectorAll('.wground:not(.chunk)')].map(e => e.getBoundingClientRect());
      const z = (s) => parseInt(getComputedStyle(document.querySelector(s)).zIndex);
      return { center: (l + r) / 2, vw: innerWidth, pipeRight: pipe.right, pipeBottom: pipe.bottom, groupLeft: l, groundTop: Math.min(...g.map(x => x.top)),
               zPipe: z('.wpipe.exit'), zGround: z('.wground'), forest: document.querySelectorAll('#world-stage .wband').length, trees: document.querySelectorAll('#world-stage .wtree').length,
               pile: document.querySelectorAll('.spile, .wpile').length, platforms: document.querySelectorAll('#world-stage .wbrick').length, coins: document.querySelectorAll('#world-stage .wcoin').length };
    })()""")
    check("選角：四位角色位於畫面中央（誤差 < 2%）", abs(info["center"] - info["vw"] / 2) < info["vw"] * 0.02, info)
    check("選角：離場用的水管在角色的左邊", info["pipeRight"] < info["groupLeft"], info)
    check("選角：水管從地底伸出（下半段延伸到地面以下，且被地面擋住）", info["pipeBottom"] > info["groundTop"] + 40 and info["zGround"] > info["zPipe"], info)
    check("背景：樹林遠景（兩層樹林帶＋中景的樹）", info["forest"] == 2 and info["trees"] >= 4, info)
    check("沒有大堆金幣，只有浮空平台與旋轉的金幣", info["pile"] == 0 and info["platforms"] >= 12 and info["coins"] >= 12, info)
    gap = page.evaluate("""(() => { const G0 = World.HOLE0, G1 = World.HOLE1;
      const bushes = [...document.querySelectorAll('#world-stage .wbush')].map(b => [parseFloat(b.style.left), parseFloat(b.style.left) + parseFloat(b.style.width)]);
      const pit = document.querySelector('.wpit'); const bg = getComputedStyle(pit).backgroundImage;
      return { over: bushes.filter(([a, b]) => b > G0 - 20 && a < G1 + 20), grad: bg.includes('linear-gradient'), img: bg.includes('url(') }; })()""")
    check("大洞：上方沒有草叢", gap["over"] == [], gap)
    check("大洞：用比地面更深的泥土圖，並由上往下漸暗", gap["grad"] and gap["img"], gap)
    page.screenshot(path=f"{SHOTS}/v18_select.png")

    # ================= 2. 選角手勢 =================
    gest = {}
    for c in ("red", "green", "pink", "yellow"):
        page.click(f".sel-char[data-char='{c}']", force=True)
        page.wait_for_timeout(250)
        gest[c] = page.evaluate(f"""(() => {{ const e = document.querySelector(".sel-char[data-char='{c}']"); const img = e.querySelector('img');
          return {{ gesture: '{c}' !== 'yellow' && img.src === Sprites.url('gesture', '{c}'), normal: img.src === Sprites.url('characters', '{c}'), anims: img.getAnimations().length, taken: e.classList.contains('taken'),
                   bub: [...document.querySelectorAll('.sbubble')].map(b => b.textContent) }}; }})()""")
        if c == "green":
            page.screenshot(path=f"{SHOTS}/v18_gesture_green.png")
        page.wait_for_function(f"document.querySelector(\".sel-char[data-char='{c}']\").classList.contains('taken')", timeout=4000)
    check("赤帽冒險家：被選到時比出和平手勢（換成手勢圖、冒出 ✌）", gest["red"]["gesture"] and "✌" in gest["red"]["bub"] and not gest["red"]["taken"], gest["red"])
    check("翠帽冒險家：嚇一跳（換成嚇到的圖、跳起來、頭上「！」）", gest["green"]["gesture"] and gest["green"]["anims"] > 0 and "！" in gest["green"]["bub"], gest["green"])
    check("粉紅公主：敬禮（換成敬禮的圖）", gest["pink"]["gesture"] and gest["pink"]["anims"] > 0, gest["pink"])
    check("小小礦工：小幅度跳一跳（跳躍動畫）", gest["yellow"]["anims"] > 0 and gest["yellow"]["normal"], gest["yellow"])
    check("做完動作後才掛上牌子（V1.10：不再消失，而是掛 P 牌往前一步）",
          all(page.evaluate(f"document.querySelector(\".sel-char[data-char='{c}']\").classList.contains('taken') && !!document.querySelector(\".sel-char[data-char='{c}'] .wbadge\")") for c in gest))

    # ================= 3. 台詞（依角色與隊伍組成） =================
    lines = page.evaluate("""(() => { const f = World.firstLine;
      return [f(['red','green']), f(['red','pink']), f(['green','yellow']), f(['green','red']), f(['pink','red']), f(['pink','yellow']), f(['yellow','red']), f(['yellow','red','green'])]; })()""")
    want = ["快看！我們要發財啦！", "就當是獻給妳的彩禮了！", "看那邊，好多金幣！", "亮晶晶！哥你快看！", "我們王國也是富裕起來了！", "搬！蘑菇頭快搬！搬金幣！", "呀～～～～！", "誰都別跟我搶呀！"]
    check("四個角色各自的台詞與條件句（8 種組合全部正確）", [x["text"] for x in lines] == want, [x["text"] for x in lines])
    check("小小礦工的台詞以高音（尖叫）樣式顯示", lines[6].get("cls") == "shriek" and lines[7].get("cls") == "shriek")

    # ================= 4. 過場節奏：排好隊後很快右移、右移放慢、拉回後很快說話（V1.10：不再從水管冒出） =================
    pans = []
    for order in (["yellow", "red"], ["red", "green", "pink", "yellow"]):
        t0, S = run_until_bubble(page, order)
        S = [x for x in S if x["st"] == "start"]
        cam0 = S[0]["cam"] if S else 0
        lined = next((smp["t"] for smp in S if len(smp["a"]) == len(order) and all(abs(y - 600) < 1 for _, y in smp["a"])), None)
        pan = next((smp["t"] for smp in S if lined and smp["t"] >= lined and smp["cam"] > cam0 + 40), None)
        far = max(smp["cam"] for smp in S) if S else 0
        arrive = next((smp["t"] for smp in S if pan and smp["cam"] > far - 60), None)
        back = next((smp["t"] for smp in S if arrive and smp["t"] > arrive and smp["cam"] < 2360), None)
        bub = next((smp for smp in S if smp["bub"]), None)
        if len(order) == 2:
            check("2 人：第一句台詞是小小礦工的「呀～～～～！」（高音樣式）", bub and bub["bub"][0][0] == "呀～～～～！" and "shriek" in bub["bub"][0][1], bub and bub["bub"])
        else:
            check("4 人：第一句台詞是赤帽冒險家（隊伍有公主）的「就當是獻給妳的彩禮了！」", bub and bub["bub"][0][0] == "就當是獻給妳的彩禮了！", bub and bub["bub"])
        check(f"{len(order)} 人：排好隊後很快（< 0.6 秒）鏡頭開始右移", lined and pan and pan - lined < 600, (lined, pan))
        check(f"{len(order)} 人：鏡頭拉回到位後很快（< 0.5 秒）出現第一句台詞", back and bub and bub["t"] - back < 500, (back, bub and bub["t"]))
        pans.append((arrive - pan) if pan and arrive else None)
    check("鏡頭右移速度從容（從開始移動到抵達金幣平台 > 1.1 秒）", pans and all(p and p > 1100 for p in pans), pans)

    # ================= 5. 遊戲內：草 4 幀、終點牌子、球蓋姆 =================
    skip_on(page, True)
    g = C.new_game_via_ui(page, 2)
    C.prep(g, dice=[2], p0=12)
    g.hidden = {12: {"type": "pow", "revealed": True}}
    C.reload_state(page)
    page.wait_for_timeout(300)
    srcs = page.evaluate("""(async () => { const out = new Set(); for (let i = 0; i < 20; i++) { out.add(document.querySelector('.token.sprout img').src); await new Promise(r => setTimeout(r, 60)); } return out.size; })()""")
    anim = page.evaluate("getComputedStyle(document.querySelector('.token.sprout')).animationName")
    check("草：4 幀圖片動畫（1.2 秒內換了 4 張圖），不再只是左右搖擺", srcs == 4 and anim == "none", (srcs, anim))
    sign = page.evaluate("""(() => { const s = document.querySelector('.goal-sign').getBoundingClientRect(); const c = document.querySelector('.tile.cell[data-cell="40"]').getBoundingClientRect();
      return { below: s.top >= c.bottom - 2, centered: Math.abs((s.left + s.right) / 2 - (c.left + c.right) / 2) < c.width * 0.15, label: document.querySelectorAll('.lbl-goal').length }; })()""")
    check("終點牌子在第 40 格正下方，「爬上藤蔓……」字樣已移除", sign["below"] and sign["centered"] and sign["label"] == 0, sign)
    # 球蓋姆：作弊傳送到最上層
    C.prep(g, dice=[2], p0=3)
    C.reload_state(page)
    C.start_sampling(page, """(() => { const l = document.querySelector('.lakitu'); const line = document.querySelector('.rod-line'); if (!l || !line) return null;
      const board = document.getElementById('board'); const k = board.clientWidth / 100;
      const lx = parseFloat(l.style.left) * k, ly = parseFloat(l.style.top) * k;
      const tip = [lx - 5.46 * k, ly - 4.61 * k];
      const rot = parseFloat((line.style.transform.match(/rotate\\(([-0-9.e]+)rad/) || [0, 0])[1]);
      return { tip, start: [parseFloat(line.style.left), parseFloat(line.style.top)], rot, len: parseFloat(line.style.width), top: l.getBoundingClientRect().top,
               stageTop: document.getElementById('stage').getBoundingClientRect().top }; })()""", step=40)
    page.evaluate("window.__escape.act('api/cheat', { mode: 'teleport', cell: 35 })")
    page.wait_for_function("window.__escape.S.state.players[0].position === 35 && !window.__escape.S.busy", timeout=20000)
    S = [x for x in C.stop_sampling(page) if x]
    check("球蓋姆：釣線起點就是釣竿頂端（誤差 < 1.5px）", S and all(abs(x["tip"][0] - x["start"][0]) < 1.5 and abs(x["tip"][1] - x["start"][1]) < 1.5 for x in S), S[:1])
    hang = [x for x in S if x["len"] > 5]
    check("球蓋姆：吊著角色時釣線從竿頂往下垂（接近垂直）", hang and all(abs(x["rot"] - 1.5708) < 0.15 for x in hang), [round(x["rot"], 2) for x in hang][:8])
    check("球蓋姆：傳送到最上層時可以超出鏡頭上緣", any(x["top"] < x["stageTop"] for x in S), min((x["top"] - x["stageTop"]) for x in S) if S else None)
    page.screenshot(path=f"{SHOTS}/v18_lakitu.png")

    # ================= 6. 結局：逐個咚咚、崩塌、角色在最上層、旗幟 =================
    g = C.new_game_via_ui(page, 4)
    C.prep(g, dice=[2], p0=38)
    g.players[1]["position"] = 29; g.players[2]["position"] = 20; g.players[3]["position"] = 12
    C.reload_state(page)
    skip_on(page, False)
    C.roll(page)
    C.start_sampling(page, """(() => ({ t: performance.now(), thw: document.querySelectorAll('#board .token.thwomp').length,
      shake: ['shake', 'shake-hard'].some((c) => document.getElementById('board').classList.contains(c)) || document.getElementById('app').classList.contains('bigshake'),   // V1.11：改為更劇烈的 shake-hard
      dust: document.querySelectorAll('#board .fx > *').length, falling: [...document.querySelectorAll('#board .tile.cell')].filter(t => t.getAnimations().some(a => a.playState === 'running')).length }))()""", step=40)
    page.click("#btn-move", force=True)
    page.wait_for_function("[...document.querySelectorAll('#board .piece.lying')].length >= 3", timeout=40000)
    page.wait_for_timeout(1200)
    S = C.stop_sampling(page)
    firsts = {}
    for smp in S:
        if smp["thw"] and smp["thw"] not in firsts:
            firsts[smp["thw"]] = smp["t"]
    shake_after = all(any(x["shake"] and t <= x["t"] <= t + 700 for x in S) for t in firsts.values())
    check("結局：四個咚咚一個接一個砸下（不是同時；V1.9 起間隔縮短）", sorted(firsts) == [1, 2, 3, 4] and all(firsts[i + 1] - firsts[i] > 100 for i in (1, 2, 3)), firsts)   # V1.11 間隔約 0.2 秒
    check("結局：每個咚咚砸下後都有震動", shake_after)
    peak = max(x["dust"] for x in S)
    check("結局：每次撞擊噴出大量粒子", peak >= 40, peak)
    start = next((x["t"] for x in S if x["falling"]), None)
    check("結局：崩塌在最後一個咚咚之後才開始", start and start > firsts.get(4, 0), (start, firsts.get(4)))
    end = max((x["t"] for x in S if x["falling"]), default=None)
    check("結局：崩塌放慢（持續 > 2.5 秒）", start and end and end - start > 2500, (end - start) if start and end else None)
    heap = page.evaluate("""(() => { const b = document.getElementById('board').getBoundingClientRect(); const k = b.width / 100;
      const tops = [...document.querySelectorAll('#board .tile.cell')].map(t => (t.getBoundingClientRect().top - b.top) / k);
      const tk = document.querySelector('#board .tokens'); tk.style.pointerEvents = 'auto';
      document.querySelectorAll('#board .piece, #board .piece *').forEach((e) => { e.style.pointerEvents = 'auto'; });   // 只為了讓 elementFromPoint 看得到角色
      const vis = [...document.querySelectorAll('#board .piece')].filter(p => !p.classList.contains('offstage')).map(p => { const r = p.querySelector('.sprite').getBoundingClientRect();
        const e = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2); return !!e && (e.closest('.piece') ? true : (e.id || String(e.className))); });
      return { minTop: Math.min(...tops), vis }; })()""")
    # V1.14.1：依你的要求改成「中間高、兩側低」的小丘，中間會堆到地圖中段，所以改成只檢查不會堆到地圖最上面
    check("結局：廢墟堆在地上成小丘（不會堆到地圖最上面）", heap["minTop"] > 18, heap["minTop"])
    check("結局：崩塌下來的東西不會擋住角色（角色在最上層、看得到）", heap["vis"] and all(v is True for v in heap["vis"]), heap["vis"])
    page.screenshot(path=f"{SHOTS}/v18_ruins.png")
    page.wait_for_selector("#victory:not([hidden])", timeout=60000)
    fl = page.evaluate("""(async () => { const pole = document.querySelector('.epole').getBoundingClientRect(); const c = document.querySelector('.ecastle').getBoundingClientRect();
      const set = new Set(); for (let i = 0; i < 16; i++) { set.add(document.querySelector('.eflag img').src); await new Promise(r => setTimeout(r, 50)); }
      return { poleX: (pole.left + pole.right) / 2, castleX: (c.left + c.right) / 2, poleBottom: pole.bottom, castleTop: c.top, castleH: c.height, frames: set.size,
               flagTop: document.querySelector('.eflag').getBoundingClientRect().top, poleTop: pole.top }; })()""")
    check("雲上：旗桿立在城堡中央主塔的尖頂上", abs(fl["poleX"] - fl["castleX"]) < 8 and fl["castleTop"] <= fl["poleBottom"] <= fl["castleTop"] + fl["castleH"] * 0.12, fl)
    check("雲上：旗幟升到旗桿頂端", fl["flagTop"] - fl["poleTop"] < 20, fl)
    check("雲上：旗幟是 4 幀飄動動畫", fl["frames"] == 4, fl["frames"])
    page.screenshot(path=f"{SHOTS}/v18_ending.png")
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.8 美術重繪／手勢／過場節奏／球蓋姆／崩塌 E2E", suite))
