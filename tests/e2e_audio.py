"""V1.15：音效與音樂的端到端測試。執行：python tests/e2e_audio.py（約 3～4 分鐘）

檢查項目：
  1. 引擎：瀏覽器規定要先互動才能出聲 → 第一次點擊後 AudioContext 才開始；之前要求的配樂與環境音會記住、解鎖後自動開始。
  2. 每一個音效、每一首曲子在離線的 AudioContext 裡實際算出來：有聲音、不會爆音（峰值 ≤ 1）、沒有 NaN；
     每首曲子的每個聲部長度一樣（迴圈對得上），而且是整小節。
  3. 音量設定：左下角的喇叭、三個滑桿與靜音；存在 localStorage，重新整理後還在；M 鍵切換靜音。
  4. 每個畫面的配樂與環境音：開場世界／主畫面＝晴天曲＋草原；遊戲中＝地宮曲＋地宮環境音；結局＝緊張曲 → 雲上曲＋高空風聲＋勝利短曲。
  5. 互動都有對應的音效：按鈕、骰子、走路、跳、頂 ？方塊、拿到道具、管道、藤蔓、梯子、作弊選單、結局的咚咚與崩塌、
     開場動畫（裂開、標題）、選人數、選角手勢、開始過場、球蓋姆彩蛋（說話、紙條飛、接住、燒掉）。
"""
import os
import sys

os.environ["E2E_SHOW_CUTSCENES"] = "1"
os.environ["E2E_SHOW_INTRO"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check


def skip_on(page, on):
    page.evaluate("localStorage.setItem('escape_skip_cutscenes', '1')" if on else "localStorage.removeItem('escape_skip_cutscenes')")


def new_game(page, n):
    page.goto(C.URL)
    page.evaluate("sessionStorage.clear(); localStorage.setItem('escape_skip_intro', '1')")
    skip_on(page, True)
    g = C.new_game_via_ui(page, n)
    skip_on(page, False)
    return g


def mark(page):
    """從現在開始記錄：回傳目前 log 的長度。"""
    return page.evaluate("Sound.seq")


def heard(page, since=0, kind="sfx"):
    return page.evaluate("([s, k]) => Sound.log.filter((e) => e.i >= s && e.kind === k).map((e) => e.name)", [since, kind])


def has_all(names, want):
    miss = [w for w in want if w not in names]
    return not miss, miss


def center(page, sel):
    return page.evaluate(f"(() => {{ const e = document.querySelector('{sel}'); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 解鎖 =================
    page.goto(C.URL)
    page.evaluate("sessionStorage.clear(); localStorage.setItem('escape_skip_intro', '1'); localStorage.removeItem('escape_audio')")
    page.goto(C.URL)
    page.wait_for_function("window.World && World.station() === 'menu' && !World.isIntro()", timeout=8000)
    st = page.evaluate("Sound.state")
    check("互動之前不出聲（AudioContext 尚未建立），但已經記住要播的配樂與環境音", st["ctx"] == "none" and st["wantMusic"] == "overworld" and st["wantAmb"] == "meadow", st)
    page.mouse.click(300, 300)
    page.wait_for_function("Sound.state.ctx === 'running'", timeout=4000)
    st = page.evaluate("Sound.state")
    check("第一次點擊後：AudioContext 開始運作，主畫面播放晴天的曲子與草原環境音", st["music"] == "overworld" and st["amb"] == "meadow", st)
    check("全部聲音都是程式合成的（沒有載入任何音檔）", page.evaluate("performance.getEntriesByType('resource').filter((r) => /\\.(mp3|ogg|wav|m4a|aac|flac)(\\?|$)/i.test(r.name)).length") == 0)

    # ================= 2. 離線算出每一個音效與曲子 =================
    names = page.evaluate("Sound.names()")
    check("音效數量足夠涵蓋所有互動（≥ 70 個）", len(names) >= 70, len(names))
    res = page.evaluate("""async () => { const out = {}; for (const n of Sound.names()) out[n] = await Sound.renderOffline('sfx', n, 2.5); return out; }""")
    silent = [k for k, v in res.items() if v["peak"] < 0.004]
    clip = [k for k, v in res.items() if v["peak"] > 1 or v["nan"]]
    check("每一個音效實際算出來都有聲音", not silent, silent)
    check("每一個音效都不會爆音（峰值 ≤ 1）、沒有 NaN", not clip, clip)
    info = page.evaluate("Sound.trackInfo()")
    bad = {}
    for t, parts in info.items():
        lens = {k: v for k, v in parts.items() if k != "_bars"}
        if len(set(lens.values())) != 1:
            bad[t] = lens
    check("每首曲子每個聲部的長度一樣（主旋律、貝斯、鐘琴、鋪底、鼓，迴圈對得上）", not bad, bad)
    loops = {t: p["_bars"] for t, p in info.items() if not t.startswith("j_")}
    check("迴圈的曲子都是整數小節（晴天、地宮、緊張、雲上）", all(b == int(b) and b >= 4 for b in loops.values()) and set(loops) == {"overworld", "dungeon", "tension", "clouds"}, loops)
    tr = {t: page.evaluate("(t) => Sound.renderOffline('music', t, 6)", t) for t in info}
    check("每首曲子算出來都有聲音、不爆音", all(0.05 < v["peak"] <= 1 and not v["nan"] and v["rms"] > 0.02 for v in tr.values()), tr)

    # ================= 3. 音量設定 =================
    check("左下角有聲音設定的喇叭按鈕", C.shown(page, "#audio-btn"))
    page.click("#audio-btn")
    check("點喇叭：打開音量面板（音樂／音效／環境三個滑桿＋靜音）", C.shown(page, "#audio-panel") and page.evaluate("document.querySelectorAll('#audio-panel input[type=range]').length") == 3)
    page.evaluate("(() => { const r = document.querySelector('#audio-panel input[data-k=music]'); r.value = 25; r.dispatchEvent(new Event('input')); })()")
    page.evaluate("(() => { const r = document.querySelector('#audio-panel input[data-k=amb]'); r.value = 40; r.dispatchEvent(new Event('input')); })()")
    saved = page.evaluate("JSON.parse(localStorage.getItem('escape_audio'))")
    check("調整滑桿：音量立刻存起來（localStorage）", abs(saved["music"] - 0.25) < 1e-6 and abs(saved["amb"] - 0.4) < 1e-6, saved)
    page.mouse.click(900, 200)
    page.wait_for_timeout(200)
    check("點面板外面：面板關起來", not C.shown(page, "#audio-panel"))
    page.keyboard.press("m")
    page.wait_for_timeout(150)
    check("按 M：靜音（喇叭顯示靜音、設定存起來）", page.evaluate("Sound.settings.muted") and page.evaluate("document.getElementById('audio-btn').classList.contains('muted')"))
    page.reload()
    page.wait_for_function("window.World && World.station() === 'menu'", timeout=8000)
    s2 = page.evaluate("Sound.settings")
    check("重新整理後：音量與靜音設定還在", s2["muted"] and abs(s2["music"] - 0.25) < 1e-6, s2)
    page.keyboard.press("m")
    page.wait_for_timeout(150)
    check("再按一次 M：恢復聲音", not page.evaluate("Sound.settings.muted"))
    page.click("#audio-btn")
    page.wait_for_timeout(100)
    check("面板的滑桿顯示目前的音量", page.evaluate("document.querySelector('#audio-panel input[data-k=music]').value") == "25")
    page.click("#audio-btn")
    page.evaluate("localStorage.removeItem('escape_audio')")

    # ================= 4. 世界：選人數、選角、開始過場 =================
    page.goto(C.URL)
    page.evaluate("sessionStorage.clear()")
    page.goto(C.URL)
    page.wait_for_function("window.World && World.station() === 'menu' && !World.isIntro()", timeout=8000)
    page.mouse.click(300, 300)
    m0 = mark(page)
    page.click("#btn-start")
    page.wait_for_function("World.station() === 'count' && !window.__escape.S.worldBusy", timeout=8000)
    page.click(".wcount[data-count='2']")
    page.wait_for_function("World.station() === 'select' && !window.__escape.S.worldBusy", timeout=8000)
    page.wait_for_timeout(300)
    h = heard(page, m0)
    ok, miss = has_all(h, ["ui_click", "crumble", "talk", "jump", "bump", "coin", "land"])
    check("主畫面 → 選人數：按鈕聲、洞邊崩落、角色驚呼、跳起頂方塊、金幣", ok, miss)
    m1 = mark(page)
    page.click(".wactor[data-char='red']", force=True)
    page.wait_for_function("document.querySelector('.wactor[data-char=red]').classList.contains('taken')", timeout=5000)
    page.click(".wactor[data-char='pink']", force=True)
    page.wait_for_function("document.querySelectorAll('.wactor.gone').length === 2", timeout=8000)
    page.wait_for_timeout(1500)
    h = heard(page, m1)
    ok, miss = has_all(h, ["gesture_red", "gesture_pink", "badge", "pipe_in"])
    check("選角：每位角色有自己的手勢音效、掛上 P 牌、沒選到的人跳進水管", ok, miss)
    m2 = mark(page)
    page.click("#btn-begin")
    page.wait_for_selector("#screen-game.active", timeout=40000)
    page.wait_for_function("Sound.log.filter((e) => e.i >= %d && e.name === 'land').length >= 2" % m2, timeout=30000)   # 水管進場：兩人走到起點跳上去
    C.wait_idle(page)
    h = heard(page, m2)
    ok, miss = has_all(h, ["ui_confirm", "fall_whistle", "bump", "transition_close", "card", "transition_open", "pipe_out", "rumble", "wake"])
    check("開始：衝刺、掉進洞、頂到隱形磚塊、黑方塊轉場、水管進場（掉出來、地震、爬起來）", ok, miss)
    check("開始時播放開始短曲", "j_start" in heard(page, m2, "music_req"), heard(page, m2, "music_req"))
    st = page.evaluate("Sound.state")
    check("遊戲中：播放地宮的曲子與地宮環境音", st["music"] == "dungeon" and st["amb"] == "dungeon", st)

    # ================= 5. 遊戲中：骰子、走路、頂 ？方塊、管道、藤蔓、梯子 =================
    g = new_game(page, 2)
    C.prep(g, dice=[2], p0=1)
    g.item_cells = {3}; g.hidden = {}
    C.reload_state(page)
    m3 = mark(page)
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    h = heard(page, m3)
    ok, miss = has_all(h, ["dice_spin", "dice_tick", "dice_stop", "hop", "step", "item_pop", "jump", "bump", "pickup", "block_vanish"])
    check("擲骰（轉動、喀喀、停下）→ 一格一格走 → 跳起頂 ？方塊 → 拿到道具", ok, miss)
    check("骰子轉動時「喀」很多下（每換一面一聲）", h.count("dice_tick") >= 5, h.count("dice_tick"))

    g = new_game(page, 2)
    C.prep(g, dice=[1], p0=17)
    C.reload_state(page)
    m4 = mark(page)
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    h = heard(page, m4)
    ok, miss = has_all(h, ["talk", "pipe_in", "pipe_bonk", "pipe_out", "stun_land", "dizzy", "wake"])
    check("掉進管道：喊叫、掉進去、在管子裡乒乒乓乓、掉出來摔暈", ok, miss)
    check("管子裡撞了好幾下", h.count("pipe_bonk") >= 3, h.count("pipe_bonk"))

    g = new_game(page, 2)
    C.prep(g, dice=[2], p0=3)
    C.reload_state(page)
    m5 = mark(page)
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    h = heard(page, m5)
    check("爬藤蔓：藤蔓長出來、一路沙沙往上爬", "sprout" in h and h.count("vine") >= 5, [x for x in h if x in ("sprout", "vine")])

    g = new_game(page, 2)
    C.prep(g, dice=[4], p0=8)
    C.reload_state(page)
    m6 = mark(page)
    C.roll(page); page.click("#btn-move", force=True); C.wait_idle(page)
    h = heard(page, m6)
    check("爬梯子：一階一階的金屬聲", h.count("ladder") >= 3, h.count("ladder"))

    # 作弊選單
    C.prep(g, dice=[2], p0=1)
    C.reload_state(page)
    m7 = mark(page)
    for k in C.CHEAT_KEYS:
        page.keyboard.press(k)
    page.wait_for_selector("#modal:not([hidden])", timeout=4000)
    h = heard(page, m7)
    check("輸入密技：作弊選單打開時有專屬音效＋對話框開啟音", "cheat" in h and "ui_open" in h, h)
    page.click("#modal-cancel")
    page.wait_for_timeout(200)

    # ================= 6. 結局 =================
    g = new_game(page, 3)
    C.prep(g, dice=[2], p0=38)
    g.players[1]["position"] = 29; g.players[2]["position"] = 12
    g.item_cells = set(); g.hidden = {}
    C.reload_state(page)
    m8 = mark(page)
    C.roll(page); page.click("#btn-move", force=True)
    page.wait_for_function("Sound.log.some((e) => e.i >= %d && e.name === 'thwomp_hit')" % m8, timeout=30000)
    check("結局：天搖地動時改播緊張的曲子", "tension" in heard(page, m8, "music_req"), heard(page, m8, "music_req"))
    page.wait_for_selector("#screen-ending.active", timeout=50000)
    h = heard(page, m8)
    ok, miss = has_all(h, ["climb_out", "vine", "rumble", "debris", "thwomp_fall", "thwomp_hit", "crack", "crumble", "land", "stun_land"])
    check("結局：爬出去、地震、咚咚砸下、裂開、整張地圖崩塌、石塊一塊塊落地", ok, miss)
    check("四個咚咚各「咚」一聲", h.count("thwomp_hit") >= 4, h.count("thwomp_hit"))
    page.wait_for_function("Scenes.EndingScene.starCount() > 0", timeout=30000)
    page.wait_for_function("Sound.log.some((e) => e.i >= %d && e.name === 'star_bounce')" % m8, timeout=8000)
    page.wait_for_timeout(500)
    h = heard(page, m8)
    mr = heard(page, m8, "music_req")
    ok, miss = has_all(h, ["transition_close", "transition_open", "jump", "confetti", "star_bounce"])
    check("雲上：轉場、跳上金幣山、彩帶、星星彈跳的叮叮聲", ok, miss)
    check("雲上：先播雲上的曲子，彩帶灑下時插入勝利短曲", "clouds" in mr and "j_victory" in mr and mr.index("clouds") < mr.index("j_victory"), mr)
    check("雲上：高空的風聲", page.evaluate("Sound.state.amb") == "sky")

    # ================= 7. 開場動畫 =================
    page.evaluate("localStorage.removeItem('escape_skip_intro'); sessionStorage.clear()")
    page.goto(C.URL)
    page.wait_for_function("World.isIntro()", timeout=8000)
    page.mouse.move(5, 5)
    page.keyboard.press("Shift")                                 # 一個不會影響畫面的按鍵：解鎖聲音
    m9 = mark(page)
    page.wait_for_function("!World.isIntro()", timeout=15000)
    h = heard(page, m9)
    ok, miss = has_all(h, ["step_grass", "jump", "bump", "coin", "lakitu", "spiky_throw", "spiky_bounce", "bonk_head", "crack", "slowmo", "crumble", "rumble", "title_drop", "menu_in"])
    check("開場：腳步、跳、頂方塊、金幣、球蓋姆、丟刺球、刺球彈跳、砸到頭、裂開、慢動作、崩塌、標題落下", ok, miss)
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")

    # ================= 8. 球蓋姆彩蛋 =================
    page.wait_for_timeout(500)
    m10 = mark(page)
    x, y = center(page, ".wlakitu")
    page.mouse.move(x, y); page.wait_for_timeout(300)
    page.mouse.click(x, y); page.wait_for_timeout(800)
    for _ in range(6):
        page.wait_for_timeout(260)
        page.mouse.click(150, 650)
    page.wait_for_function("World.info().noteFlying", timeout=4000)
    page.wait_for_timeout(600)
    for _ in range(40):
        c = center(page, ".wnote")
        if not c or not page.evaluate("World.info().noteFlying"):
            break
        page.mouse.click(c[0], c[1])
        page.wait_for_timeout(60)
    caught = page.evaluate("World.info().note") == "caught"
    if caught:
        page.wait_for_selector("#note-overlay .note-paper.shown", timeout=4000)
        page.mouse.click(200, 200)
    page.wait_for_function("World.station() === 'menu' && !World.info().egg && !document.getElementById('note-overlay')", timeout=12000)
    h = heard(page, m10)
    want = ["talk", "whoosh", "spiky_throw", "note_flutter"] + (["note_catch", "paper_burn"] if caught else ["note_miss"])
    ok, miss = has_all(h, want)
    check("球蓋姆彩蛋：懸停說話、拉近、說故事、拋出紙條、紙條沙沙飛、" + ("接住、燒掉" if caught else "漂走"), ok, miss)
    check("故事每一句都有說話聲（≥ 7 次：懸停 1 ＋ 故事 6）", h.count("talk") >= 7, h.count("talk"))

    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.15 音效與音樂 E2E", suite))
