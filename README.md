# 逃離地宮（Escape the Dungeon）— V1.0

以原始蛇梯棋（`M.py`）為規則基底、像素復古風的**單機多人輪流**回合制網頁桌遊。
本版本為第一階段：**完整可玩的 2D 像素棋盤**；Three.js 3D 場景留待第二階段（架構已預留）。

## 快速開始（Windows + Chrome）

```bat
:: 方法一：雙擊 start.bat（會自動建立 .venv、安裝套件並開啟瀏覽器）
:: 方法二：手動
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
然後用 Chrome 開啟 <http://127.0.0.1:5000>。需要 Python 3.9 以上；Chrome 105 以上（使用 CSS container query 單位）。

> `gunicorn` 在 Windows 無法執行，只用於 Render／Linux；本機請用 `python app.py`。

## 部署到 Render
1. 將專案推到 GitHub，Render 選 **New → Blueprint**（讀取 `render.yaml`），或手動建立 Web Service：
   - Build：`pip install -r requirements.txt`
   - Start：`gunicorn app:app --workers 1 --threads 4 --bind 0.0.0.0:$PORT`
2. **務必只用 1 個 worker**：遊戲狀態保存在行程記憶體；多 worker 會讓請求打到沒有該局資料的行程。
3. Render 免費方案閒置會休眠、重啟後進行中的遊戲會消失（畫面會提示並回到主選單）。
4. 健康檢查路徑：`/healthz`。

## 玩法
1. 開始 → 選 2～4 人 → 每人選不同角色 → 開始冒險。
2. 輪到你：按「擲骰」→ 出現道具欄（可使用一個道具，或「不使用道具，直接移動」）→ 移動 → 按「下一位玩家」。
3. 全員都行動完算一回合。先抵達第 40 格者獲勝；可「再玩一次」或回主選單。

規則重點（與遊戲內「規則」視窗相同）：
- 40 格、4 層蛇形（第 1 層在最下方向右，第 2 層向左…第 4 層在最上方，終點在左上）。
- 綠色管道（向下）18→3、34→14、38→23；藤蔓（向上）5→25、8→13、29→32。
- 每累積 9 點骰點 = 1 能量，餘數保留；能量與道具數量無上限；道具皆為一次性。
- 初始道具：慢走(1)、反悔(1)、擊退(2)，各 1 個。撿取道具：富貴險中求(1)、嘆息之壁(2)、奪捨(3)。
- 道具方塊：開局刷新一次，之後每 3 回合結束時每層刷新 1 個（避開傳送點、起終點、玩家）。

## 與原始 `M.py` 的對照與差異（重要）
規則邏輯移植自 `M.py`，並用 `tests/test_original_parity.py` 直接 import 原始檔逐項比對（座標、傳送、移動與屏障、能量、屏障放置條件、道具刷新——同亂數種子下結果完全一致）。以下是刻意的差異／需注意處：

| 項目 | 原始 M.py | 本專案 | 說明 |
|---|---|---|---|
| 道具刷新間隔 | 每 4 回合 | **每 3 回合** | 依需求文件「每三回合」。改 `game/constants.py` 的 `ITEM_REFRESH_INTERVAL` 即可調整 |
| 每次刷新數量 | 每層 1 個（共 4 個） | 同原始 | 需求文件「隨機挑選一格」語意模糊，採原始程式行為；若要改成全盤只 1 個，修改 `Game._spawn_items` |
| 奪捨 | 交換後仍會依骰點再移動（程式缺陷） | **撤回擲骰，交換後不再移動** | 依需求文件「撤回擲骰」 |
| 反悔 + 富貴險中求 | 富貴險中求在第一次擲骰即消耗，重擲不再套用 | 同原始 | 保留原行為 |
| 能量檢查 | 反悔只能用擲骰「前」已有的能量；其他道具可使用本次骰點剛湊出的能量 | 同原始 | 道具欄會顯示計入後的預覽 |
| 擊退 | 被擊退者會觸發傳送，但不撿道具 | 同原始 | |
| 能量不足時 | 終端機版會直接略過道具 | 提示原因，**留在道具欄**可改選別的 | 屬介面層改善，不改變規則 |
| 開發者工具 (`+`/`-`) | 隨時可輸入 | 預設**關閉**；僅在環境變數 `ESCAPE_DEBUG=1` 時開放 | 避免玩家繞過規則 |

角色為**原創**像素角色（赤帽/翠帽冒險家、粉紅公主、黃色小礦工），以紅／綠／粉／黃為識別色，僅作棋子，不影響規則；並未使用任何任天堂素材。

## 專案結構
```
app.py                 Flask 主程式（app 物件）與 JSON API
M.py                   原始程式（未修改，保留供對照與測試）
game/constants.py      常數：傳送點、道具、能量、角色
game/board.py          棋盤座標與前端版面資料（/api/config 的 layout）
game/engine.py         遊戲規則與狀態（純 Python，無 Flask 依賴）
game/store.py          記憶體內遊戲存放區
templates/index.html   單頁介面
static/css/style.css   像素風格樣式
static/js/api.js       JSON API 包裝
static/js/sprites.js   像素圖繪製（canvas）
static/js/board_renderer_2d.js   2D 棋盤渲染器（渲染器介面見檔頭）
static/js/ui.js        對話框／提示
static/js/main.js      前端主控制器
static/data/sprites.json         像素圖資料（由 tools/make_sprites.py 產生）
tools/make_sprites.py  產生像素圖（程序化／手繪字串，不使用付費 AI）
tests/                 單元、對照、隨機模擬、API 與瀏覽器端到端測試
```

## API（皆為 JSON；狀態變更的請求需帶 `game_id` 與 `version`）
| 方法/路徑 | 說明 |
|---|---|
| GET `/api/config` | 版面（40 格座標、台階、管道、藤蔓）、角色、道具、常數 |
| POST `/api/new` | `{characters:[...]}` 建立遊戲 |
| GET `/api/state?game_id=` | 取得狀態 |
| POST `/api/roll` / `/api/skip_item` / `/api/end_turn` | 擲骰／不使用道具並移動／換下一位 |
| POST `/api/use_item` | `{item, direction?, target?}` |
| POST `/api/restart` | 以相同角色重新開始 |
| POST `/api/debug/boost` `/api/debug/move` | 僅 `ESCAPE_DEBUG=1` 時存在 |

`version` 會在每次成功操作後遞增，過期的請求（例如重複點擊）回傳 409 且不會改變狀態；所有規則驗證都在後端，前端無法繞過。

## 測試
```bat
python -m unittest discover -s tests -t .        :: 單元 / 對照 / 隨機模擬 / API（不需瀏覽器）
pip install -r requirements-dev.txt && playwright install chromium
python tests\e2e_browser.py                      :: 真實 Chromium 端到端
```

## 為第二階段（Three.js）預留的架構
- 棋盤版面全部來自後端 `/api/config` 的 `layout`（每格 `number/row/col/layer/kind`、`stairs/pipes/vines`），3D 版以 row/col/layer 換算座標即可，**格子編號、路線、傳送點不會因視覺改變**。
- 前端透過 `window.BoardRenderers["2d"]` 取得渲染器，介面（`render(state)`、`play(animation)`、`destroy()`）定義於 `board_renderer_2d.js` 檔頭；第二階段新增 `BoardRenderers["3d"]` 即可，不需改動 API 與規則。
- 後端每次操作回傳 `animation` 清單（move/pipe/vine/swap/pickup/barrier），狀態已先結算，動畫只是播放，不會延遲或改變結算。
