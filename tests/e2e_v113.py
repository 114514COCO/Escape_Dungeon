"""V1.13：秘技改為 ↑↑↓↓←→←→BA、球蓋姆的小趣聞彩蛋（懸停提示、拉近說故事、拋出紙條、接住／沒接住、紙條自燃）、
慢走道具的圖示改為龜殼 的端到端測試。執行：python tests/e2e_v113.py（約 2 分鐘）"""
import os
import sys

os.environ["E2E_SHOW_INTRO"] = "1"
os.environ["E2E_SHOW_CUTSCENES"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check
DOCS = os.path.join(C.ROOT, "docs", "screenshots")
os.makedirs(DOCS, exist_ok=True)

LINES = [
    "傳說中，蘑菇王國曾有過一位狡詐的傢伙",
    "他無所不騙，遊說公主下令出兵庫巴一族，自己當起了軍火商...",
    "他還騙了任天堂工作人員，要讓他獲得一條秘技，想當上帝",
    "他被科樂美隔空制裁了，卻留下了一堆史山代碼",
    "或許成仙的秘訣還沒失傳呢！",
    "機會是自己爭取的，試著接住這張紙條吧！",
]


def center(page, sel):
    return page.evaluate(f"(() => {{ const e = document.querySelector('{sel}'); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")


def talks(page):
    return page.evaluate("[...document.querySelectorAll('#screen-world .wtalk')].map((b) => b.textContent)")


def info(page):
    return page.evaluate("World.info()")


def to_menu(page):
    page.goto(C.URL)
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")
    page.goto(C.URL)
    page.wait_for_function("window.World && World.station() === 'menu' && !World.isIntro()", timeout=8000)
    page.wait_for_timeout(500)


def click_lakitu(page):
    x, y = center(page, ".wlakitu")
    page.mouse.click(x, y)


def advance(page):
    page.wait_for_timeout(260)
    page.mouse.click(150, 650)


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # ================= 1. 懸停提示：只在標題出現後的主畫面有效 =================
    page.goto(C.URL)
    page.evaluate("localStorage.removeItem('escape_skip_intro')")
    page.goto(C.URL)
    page.wait_for_function("World.isIntro() && World.info().lakitu && World.info().cam.x > 1500", timeout=10000)
    page.wait_for_timeout(300)
    x, y = center(page, ".wlakitu")
    page.mouse.move(x, y)
    page.wait_for_timeout(300)
    check("開場中（標題還沒出現）：游標停在球蓋姆身上沒有反應", talks(page) == [] and not page.evaluate("!!document.querySelector('#world-title.in')"))
    page.mouse.move(5, 5)
    page.wait_for_function("!World.isIntro() && World.station() === 'menu'", timeout=15000)
    page.wait_for_timeout(500)
    x, y = center(page, ".wlakitu")
    page.mouse.move(x, y)
    page.wait_for_timeout(300)
    check("主畫面：游標停在球蓋姆身上，冒出「想聽我說個小趣聞嗎？」", talks(page) == ["想聽我說個小趣聞嗎？"], talks(page))
    page.screenshot(path=f"{DOCS}/v113_hover.png")
    page.mouse.move(x - 400, y + 300)
    page.wait_for_timeout(200)
    check("游標移開：對話框消失", talks(page) == [])
    page.evaluate("localStorage.setItem('escape_skip_intro', '1')")
    C.open_select(page, 2)
    x, y = center(page, ".wlakitu") or (0, 0)
    page.mouse.move(x, y); page.wait_for_timeout(250)
    check("選角階段：懸停沒有反應", talks(page) == [])
    page.mouse.click(x, y); page.wait_for_timeout(400)
    check("選角階段：點球蓋姆也沒有反應", talks(page) == [] and info(page)["station"] == "select")

    # ================= 2. 點球蓋姆：拉近、六句故事、拋出紙條，7 秒沒接住就漂走 =================
    to_menu(page)
    m0 = info(page)
    click_lakitu(page)
    page.wait_for_timeout(800)
    i1 = info(page)
    lak = i1["lakitu"]
    check("點球蓋姆：鏡頭拉近到球蓋姆身上", i1["camT"]["z"] > m0["camT"]["z"] * 1.5 and abs(i1["camT"]["x"] - lak["x"]) < 260, (i1["camT"], lak))
    check("故事中：主畫面的標題與按鈕先藏起來", not page.evaluate("document.querySelector('#world-menu').classList.contains('on')"))
    seen = []
    for k in range(6):
        seen.append(talks(page))
        if k == 0:
            page.screenshot(path=f"{DOCS}/v113_story.png")
        advance(page)
    check("點一下推進一句：六句話依序出現", [t[0] if t else None for t in seen] == LINES, seen)
    page.wait_for_function("World.info().noteFlying", timeout=4000)
    i2 = info(page)
    check("說完：鏡頭拉回主畫面，球蓋姆拋出紙條", abs(i2["camT"]["z"] - m0["camT"]["z"]) < 1e-3 and i2["noteFlying"])
    pos = []
    for _ in range(20):
        pos.append(center(page, ".wnote"))
        page.wait_for_timeout(120)
    pos = [p for p in pos if p]
    vw, vh = page.evaluate("[innerWidth, innerHeight]")
    moved = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(pos, pos[1:]))
    turns = sum(1 for a, b, c in zip(pos, pos[1:], pos[2:]) if (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0.7 * (((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) * ((c[0] - b[0]) ** 2 + (c[1] - b[1]) ** 2)) ** 0.5)
    check("紙條在畫面裡快速亂飛（移動很多、會轉向、不離開畫面）", moved > 800 and turns >= 2 and all(0 <= p[0] <= vw and 0 <= p[1] <= vh for p in pos), (round(moved), turns))
    page.screenshot(path=f"{DOCS}/v113_note_flying.png")
    page.wait_for_function("!World.info().noteFlying", timeout=9000)
    page.wait_for_function("World.station() === 'menu' && !World.info().egg", timeout=5000)
    check("7 秒內沒接住：紙條漂走，回到主畫面（標題、按鈕回來）", info(page)["note"] == "missed" and page.evaluate("document.querySelector('#world-menu').classList.contains('on')"))
    x, y = center(page, ".wlakitu")
    page.mouse.move(x, y); page.wait_for_timeout(300)
    check("沒接住之後：游標停在球蓋姆身上，冒出「可惜了可惜了，我已經盡到告知義務了！」", talks(page) == ["可惜了可惜了，我已經盡到告知義務了！"], talks(page))
    page.screenshot(path=f"{DOCS}/v113_hover_missed.png")
    page.mouse.move(x - 400, y + 300); page.wait_for_timeout(200)
    check("游標移開：對話框消失", talks(page) == [])
    page.mouse.click(x, y); page.wait_for_timeout(800)
    i3 = info(page)
    check("沒接住之後點球蓋姆：沒有反應（不拉近、不再說故事、不再拋紙條）", not i3["egg"] and i3["camT"]["z"] < 1.1 and not i3["noteFlying"] and talks(page) in ([], ["可惜了可惜了，我已經盡到告知義務了！"]), (i3["camT"], talks(page)))
    page.mouse.move(5, 5)
    page.reload()
    page.wait_for_function("World.station() === 'menu'", timeout=8000)
    page.wait_for_timeout(400)
    check("不存檔：重新整理後重來（狀態清空）", info(page)["note"] == "")
    x, y = center(page, ".wlakitu")
    page.mouse.move(x, y); page.wait_for_timeout(300)
    check("重新整理後：懸停又是「想聽我說個小趣聞嗎？」", talks(page) == ["想聽我說個小趣聞嗎？"], talks(page))
    page.mouse.click(x, y); page.wait_for_timeout(800)
    check("重新整理後：點球蓋姆可以重新聽故事、再挑戰一次", talks(page) == [LINES[0]] and info(page)["camT"]["z"] > 1.5, talks(page))
    for _ in range(6):
        advance(page)
    page.wait_for_function("World.info().noteFlying", timeout=4000)
    page.wait_for_function("World.station() === 'menu' && !World.info().egg", timeout=12000)

    # ================= 3. 接住紙條：飛向鏡頭貼在中央，再點一下自燃成焦炭 =================
    to_menu(page)
    click_lakitu(page)
    page.wait_for_timeout(800)
    for _ in range(6):
        advance(page)
    page.wait_for_function("World.info().noteFlying", timeout=4000)
    page.wait_for_timeout(600)
    for _ in range(30):
        c = center(page, ".wnote")
        if not c or not info(page)["noteFlying"]:
            break
        page.mouse.click(c[0], c[1])
        page.wait_for_timeout(80)
    page.wait_for_selector("#note-overlay .note-paper.shown", timeout=4000)
    pr = page.evaluate("(() => { const r = document.querySelector('#note-overlay .note-paper').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.width, innerWidth, innerHeight, document.querySelector('.note-text').textContent]; })()")
    check("點到紙條：紙條飛向鏡頭、貼在螢幕中央（夠大）", abs(pr[0] - pr[3] / 2) < 20 and abs(pr[1] - pr[4] / 2) < 20 and pr[2] > 0.5 * min(pr[3], pr[4]), pr)
    check("紙條上寫著「↑↑↓↓←→←→BA」", pr[5] == "↑↑↓↓←→←→BA", pr[5])
    check("接到後記錄狀態", info(page)["note"] == "caught")
    page.screenshot(path=f"{DOCS}/v113_note_paper.png")
    page.mouse.click(200, 200)
    page.wait_for_timeout(700)
    burn = page.evaluate("(() => { const p = document.querySelector('#note-overlay .note-paper'); return p && [p.classList.contains('burning'), getComputedStyle(p).filter, document.querySelectorAll('.note-ash').length]; })()")
    check("再點一下：紙條自燃（變黑、冒火、掉下焦炭）", burn and burn[0] and "brightness" in burn[1] and burn[2] >= 8, burn)
    page.screenshot(path=f"{DOCS}/v113_note_burn.png")
    page.wait_for_function("!document.getElementById('note-overlay') && World.station() === 'menu' && !World.info().egg", timeout=5000)
    check("燒完：紙條消失、回到主畫面", page.evaluate("document.querySelector('#world-menu').classList.contains('on')"))
    x, y = center(page, ".wlakitu")
    page.mouse.move(x, y); page.wait_for_timeout(300)
    check("接到之後：游標停在球蓋姆身上，冒出「好好發揮這個能力吧」", talks(page) == ["好好發揮這個能力吧"], talks(page))
    page.screenshot(path=f"{DOCS}/v113_hover_caught.png")
    page.mouse.click(x, y); page.wait_for_timeout(800)
    i4 = info(page)
    check("接到之後點球蓋姆：沒有反應（不拉近、不再拋紙條）", not i4["egg"] and i4["camT"]["z"] < 1.1 and not i4["noteFlying"] and not page.evaluate("!!document.getElementById('note-overlay')"))
    page.mouse.move(5, 5)

    # ================= 4. 秘技改為 ↑↑↓↓←→←→BA；慢走的圖示是龜殼 =================
    page.evaluate("localStorage.setItem('escape_skip_cutscenes', '1')")
    g = C.new_game_via_ui(page, 2)
    C.prep(g, dice=[2], p0=1)
    C.reload_state(page)
    for k in C.OLD_CHEAT_KEYS:
        page.keyboard.press(k)
    page.wait_for_timeout(400)
    check("舊的 ↑↓↑↓←→←→abab 不再有作用", not C.shown(page, "#modal"))
    for k in C.CHEAT_KEYS:
        page.keyboard.press(k)
    page.wait_for_selector("#modal:not([hidden]) .modal-opt", timeout=3000)
    check("輸入 ↑↑↓↓←→←→BA：跳出作弊選單（a／b／c）", page.locator("#modal-options .modal-opt").count() == 3)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    shell = page.evaluate("""(() => new Promise((res) => { const i = new Image(); i.onload = () => { const c = document.createElement('canvas'); c.width = i.width; c.height = i.height;
      const x = c.getContext('2d'); x.drawImage(i, 0, 0); const d = x.getImageData(0, 0, c.width, c.height).data; let green = 0, brown = 0, all = 0;
      for (let k = 0; k < d.length; k += 4) { if (!d[k + 3]) continue; all++; if (d[k + 1] > d[k] + 30 && d[k + 1] > d[k + 2] + 20) green++; if (d[k] > d[k + 2] + 40 && d[k + 1] < d[k] && d[k] < 200) brown++; }
      res([green / all, brown / all]); }; i.src = Sprites.url('items', 'slow_walk'); }))()""")
    check("慢走的圖示改為龜殼（以綠色殼為主，不再是咖啡色的靴子）", shell[0] > 0.4 and shell[1] < 0.1, shell)
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.13 秘技 ↑↑↓↓←→←→BA／球蓋姆的小趣聞彩蛋／龜殼圖示 E2E", suite))
