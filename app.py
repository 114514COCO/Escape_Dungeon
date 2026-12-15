"""逃離地宮 - Flask 後端（JSON API）。

本機啟動：  python app.py
Render：    gunicorn app:app --workers 1 --threads 4
"""
import os

from flask import Flask, jsonify, render_template, request

from game import GameError, GameStore
from game.board import build_layout
from game.constants import (
    BOARD_SIZE, CHARACTERS, ENERGY_STEP, HIDDEN_ITEMS, ITEM_BLOCK_COUNT, ITEM_REFRESH_INTERVAL, ITEMS,
    MAX_PLAYERS, MIN_PLAYERS, PIPES, PORTAL_EXIT_MAX_CELL, PULL_COST, RICH_RISK_MOVEMENT, VINES,
)

app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False
app.config["DEBUG_TOOLS"] = os.environ.get("ESCAPE_DEBUG", "") == "1"
app.config["CHEAT_ENABLED"] = os.environ.get("ESCAPE_DISABLE_CHEAT", "") != "1"
app.json.ensure_ascii = False

store = GameStore()


# ----------------------------------------------------------------------
# 共用
# ----------------------------------------------------------------------
@app.errorhandler(GameError)
def handle_game_error(err):
    return jsonify({"ok": False, "code": err.code, "error": err.message}), err.status


@app.errorhandler(404)
def handle_404(_):
    return jsonify({"ok": False, "code": "not_found", "error": "找不到此路徑。"}), 404


@app.errorhandler(405)
def handle_405(_):
    return jsonify({"ok": False, "code": "bad_method", "error": "不支援的請求方法。"}), 405


@app.errorhandler(500)
def handle_500(_):
    return jsonify({"ok": False, "code": "server_error", "error": "伺服器發生錯誤。"}), 500


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise GameError("bad_json", "請求內容必須是 JSON 物件。")
    return data


def act(fn_name, *arg_keys, require_version=True, debug_only=False, **fixed):
    """通用的動作處理：驗證 game_id / version，執行引擎方法，回傳最新狀態。"""
    if debug_only and not app.config["DEBUG_TOOLS"]:
        raise GameError("not_found", "找不到此路徑。", 404)
    data = body()
    game_id = data.get("game_id")
    if not isinstance(game_id, str):
        raise GameError("no_game", "缺少 game_id。", 400)
    version = data.get("version")
    if require_version and version is not None and not isinstance(version, int):
        raise GameError("bad_version", "version 必須是整數。")
    args = [data.get(k) for k in arg_keys]

    def call(game):
        return getattr(game, fn_name)(*args, **fixed)

    game, result = store.run(game_id, call, expected_version=version if require_version else None)
    return jsonify({"ok": True, "state": game.to_dict(),
                    "events": result["events"], "animation": result["animation"]})


# ----------------------------------------------------------------------
# 頁面與設定
# ----------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/healthz")
def healthz():
    return jsonify({"ok": True})


@app.route("/api/config")
def api_config():
    return jsonify({
        "ok": True,
        "board_size": BOARD_SIZE,
        "energy_step": ENERGY_STEP,
        "item_refresh_interval": ITEM_REFRESH_INTERVAL,
        "item_block_count": ITEM_BLOCK_COUNT,
        "min_players": MIN_PLAYERS,
        "max_players": MAX_PLAYERS,
        "layout": build_layout(),
        "characters": [dict(id=k, **v) for k, v in CHARACTERS.items()],
        "items": [dict(id=k, **v) for k, v in ITEMS.items()],
        "hidden_items": [dict(id=k, **v) for k, v in HIDDEN_ITEMS.items()],
        "pull_cost": PULL_COST,
        "portal_exit_max_cell": PORTAL_EXIT_MAX_CELL,
        "pipes": PIPES, "vines": VINES,
        "rich_risk": RICH_RISK_MOVEMENT,
        "debug": app.config["DEBUG_TOOLS"],
        "cheat_enabled": app.config["CHEAT_ENABLED"],
    })


# ----------------------------------------------------------------------
# 遊戲 API
# ----------------------------------------------------------------------
@app.route("/api/new", methods=["POST"])
def api_new():
    data = body()
    chars = data.get("characters")
    if not isinstance(chars, list):
        raise GameError("bad_players", "請提供 characters 清單。")
    game = store.create(chars)
    return jsonify({"ok": True, "state": game.to_dict(), "events": [], "animation": []})


@app.route("/api/state", methods=["GET"])
def api_state():
    game = store.get(request.args.get("game_id", ""))
    return jsonify({"ok": True, "state": game.to_dict(), "events": [], "animation": []})


@app.route("/api/roll", methods=["POST"])
def api_roll():
    return act("roll")


@app.route("/api/use_item", methods=["POST"])
def api_use_item():
    return act("use_item", "item", "direction", "target")


@app.route("/api/skip_item", methods=["POST"])
def api_skip_item():
    return act("skip_item")


@app.route("/api/end_turn", methods=["POST"])
def api_end_turn():
    return act("end_turn")


@app.route("/api/pull", methods=["POST"])
def api_pull():
    return act("pull")


@app.route("/api/use_held", methods=["POST"])
def api_use_held():
    return act("use_held", "cell", "target")


@app.route("/api/discard_held", methods=["POST"])
def api_discard_held():
    return act("discard_held")


@app.route("/api/portal_exit", methods=["POST"])
def api_portal_exit():
    return act("portal_exit", "cell")


@app.route("/api/cheat", methods=["POST"])
def api_cheat():
    # 隱藏的開發者指令（前端以 ↑↓↑↓←→←→abab 觸發）；設定環境變數 ESCAPE_DISABLE_CHEAT=1 可關閉
    if not app.config["CHEAT_ENABLED"]:
        raise GameError("not_found", "找不到此路徑。", 404)
    return act("cheat", "mode", "item", "cell")


@app.route("/api/restart", methods=["POST"])
def api_restart():
    return act("restart", require_version=False)


# 開發者工具：預設關閉，需設定環境變數 ESCAPE_DEBUG=1
@app.route("/api/debug/boost", methods=["POST"])
def api_debug_boost():
    return act("debug_boost", debug_only=True)


@app.route("/api/debug/move", methods=["POST"])
def api_debug_move():
    return act("debug_move", "position", debug_only=True)


def _find_free_port(host, start, tries=20):
    import socket
    for port in range(start, start + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    return start


if __name__ == "__main__":
    # 本機：只綁 127.0.0.1（不會觸發防火牆詢問）；連接埠被占用時自動往後找。
    # Render 用 gunicorn 啟動，不會走到這裡。
    host = os.environ.get("HOST", "127.0.0.1")
    requested = int(os.environ.get("PORT", "5000"))
    port = _find_free_port(host, requested)
    url = f"http://127.0.0.1:{port}"
    if port != requested:
        print(f"[NOTE] Port {requested} is busy, using {port} instead.")
    print("=" * 60)
    print(f"Open in Chrome: {url}")
    print("=" * 60, flush=True)
    if os.environ.get("ESCAPE_OPEN_BROWSER") == "1":
        import threading
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    app.run(host=host, port=port, debug=False, threaded=True)
