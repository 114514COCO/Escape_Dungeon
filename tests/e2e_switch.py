"""V1.6：2→3→4 人切換不報錯、3／4 人鏡頭正常（每位玩家的回合鏡頭都鎖定該角色）。
執行：python tests/e2e_switch.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.e2e_common import *  # noqa: F401,F403,E402
import tests.e2e_common as C  # noqa: E402

check = C.check


def centered(page):
    """目前行動玩家的角色是否在螢幕中心附近（鏡頭有鎖定）。"""
    return page.evaluate("""() => { const S = window.__escape.S; const pid = S.state.current_player;
      const r = S.renderer.screenRect(pid); const st = document.getElementById('stage').getBoundingClientRect();
      const dx = (r.left + r.right) / 2 - (st.left + st.right) / 2, dy = (r.top + r.bottom) / 2 - (st.top + st.bottom) / 2;
      return [Math.abs(dx), Math.abs(dy), st.width, st.height]; }""")


def to_menu_and_begin(page, n):
    page.click("#btn-menu"); page.click("#modal-options .modal-opt")
    page.wait_for_selector("#screen-world.active")                      # V1.10：主選單在連貫世界裡
    C.open_select(page, n); C.pick_default(page, n); page.click("#btn-begin")
    page.wait_for_selector("#screen-game.active"); page.wait_for_function("document.querySelectorAll('.piece').length > 0")
    C.wait_idle(page)


def suite(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    g = C.new_game_via_ui(page, 2)
    for n in (4, 3, 4, 2, 4):
        to_menu_and_begin(page, n)
        check(f"主選單 → 換成 {n} 人：棋子數量正確、沒有頁面錯誤", page.locator(".piece").count() == n and not errors, (page.locator(".piece").count(), errors))
        check(f"{n} 人：開局為全圖鏡頭（1）", C.cam(page) == "wide")
        C.click_blank(page); C.wait_idle(page)
        check(f"{n} 人：點擊後鏡頭鎖定第一位玩家（2）且角色在螢幕中央", C.cam(page) == "follow" and all(v < 40 for v in centered(page)[:2]), centered(page))
    # 4 人完整一輪：每位玩家的回合鏡頭都鎖定該角色
    g = C.server_game()
    g.rng = FakeRng([2, 3, 4, 5])
    ok = []
    for i in range(4):
        cur = page.evaluate("window.__escape.S.state.current_player")
        c = centered(page)
        ok.append((cur, c[0] < 40 and c[1] < 40 and C.cam(page) == "follow"))
        C.roll(page)
        page.click("#btn-move", force=True); C.wait_idle(page)
        C.click_blank(page); C.wait_idle(page)
    check("4 人一整輪：每位玩家回合開始時鏡頭都鎖定該玩家", [o[0] for o in ok] == [0, 1, 2, 3] and all(o[1] for o in ok), ok)
    # 重新開始後鏡頭仍正常
    page.click("#btn-restart"); page.click("#modal-options .modal-opt"); C.wait_idle(page)
    C.click_blank(page); C.wait_idle(page)
    check("4 人：重新開始後鏡頭仍可鎖定角色", C.cam(page) == "follow" and centered(page)[0] < 40, centered(page))
    check("全程沒有頁面錯誤", not errors, errors)


if __name__ == "__main__":
    sys.exit(C.run_suite("V1.6 人數切換與多人鏡頭 E2E", suite))
