/* 逃離地宮 V1.4 前端主控制器。
 * 所有規則都在後端；這裡負責：三段式鏡頭、螢幕層小介面（頭上骰子、能量條、行動按鈕、道具輪盤、詢問泡泡）、
 * 目標選擇模式，以及把玩家的點擊轉成 API 呼叫。 */
(function () {
  const $ = UI.$;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const DEFAULT_CHARS = ["red", "green", "pink", "yellow"];
  const PIPS = { 1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8] };
  const WHEEL_ANGLES = { slow_walk: 228, regret: 312, knockback: 0, rich_risk: 48, sigh_wall: 132, swap: 180 };   // 下方正中央留給能量條
  const WHEEL_RADIUS = 156;
  const CHEAT_SEQ = ["arrowup", "arrowup", "arrowdown", "arrowdown", "arrowleft", "arrowright", "arrowleft", "arrowright", "b", "a"];   // V1.13：↑↑↓↓←→←→BA

  const S = {
    cfg: null, state: null, renderer: null, cam: null, busy: false, animating: false,
    count: 2, selection: [], charById: {}, itemById: {}, hiddenById: {},
    ui: { turnReady: false, overview: false, wheel: false, mode: null, prompt: null,
      dice: { mode: "idle", value: 1, label: null } },
    keys: [], justPicked: null,
  };
  let diceTimer = null;

  // ------------------------------------------------------------ 畫面切換
  function show(name) {
    if (name !== "world" && window.World) World.close();
    if (name !== "ending" && window.Scenes) Scenes.EndingScene.stop();
    document.querySelectorAll(".screen").forEach((s) => s.classList.toggle("active", s.dataset.screen === name));
    // V1.15：每個畫面的配樂與環境音（結局的曲子由結局流程自己切換）
    if (name === "world") { Sound.music("overworld"); Sound.ambience("meadow"); }
    else if (name === "game") { Sound.music("dungeon"); Sound.ambience("dungeon"); }
    $("debug-panel").hidden = !(name === "game" && S.cfg && S.cfg.debug);
    if (name === "game" && S.cam) { S.cam.resize(); S.cam.snap(); }
  }
  const charName = (id) => S.charById[id].name;
  const charColor = (id) => S.charById[id].color;
  const playerLabel = (p) => `${p.name}（${charName(p.character)}）`;

  // ------------------------------------------------------------ 開始 / 人數 / 角色
  /** 選角：晴天地面的場景，四位角色排在空中；玩家 1..N 依序點選，選走的角色會消失。 */
  const skipCutscenes = () => { try { return localStorage.getItem("escape_skip_cutscenes") === "1"; } catch (e) { return false; } };
  // 連貫場景的各站（V1.10）
  function openWorld() {
    show("world");
    World.open(S.cfg, { onCount, onPick });
  }
  function goMenu() { openWorld(); World.showMenu(); }
  async function goCount() {
    if (S.worldBusy) return;
    S.worldBusy = true;
    try { await World.toCount(); } finally { S.worldBusy = false; }
  }
  async function onCount(n) {
    if (S.worldBusy || World.station() !== "count") return;
    S.worldBusy = true;
    try {
      S.count = n; S.selection = [];
      await World.chooseCount(n);
      World.resetForNewGame();
      World.toSelect();
      $("sel-skip").hidden = true;
      renderCharScreen();
    } finally { S.worldBusy = false; }
  }
  function onPick(id) {
    if (S.cutscene || S.selection.length >= S.count || S.selection.includes(id)) return;
    S.selection.push(id);
    renderCharScreen();
  }
  function openSelect() { openWorld(); World.toSelect(); renderCharScreen(); }   // 相容：直接到選角站
  function renderCharScreen() {
    const sel = S.selection, n = S.count, done = sel.length >= n;
    const turn = sel.length;
    $("select-title").textContent = done ? "全員就緒！" : `玩家 ${turn + 1}，請選擇你的角色`;
    $("select-sub").textContent = done ? "確認無誤就按「開始冒險！」；想改可以按「重選上一位」。"
      : "點選站在地上的角色。選好的角色會掛上 P 牌往前一步；角色只是棋子，不影響規則。";
    const slots = $("select-slots");
    slots.innerHTML = "";
    for (let i = 0; i < n; i++) {
      const d = document.createElement("div");
      d.className = "select-slot" + (i === turn ? " now" : "") + (i < turn ? " done" : "");
      d.textContent = i < turn ? `玩家${i + 1}：${charName(sel[i])}` : `玩家${i + 1}`;
      if (i < turn) d.style.borderColor = charColor(sel[i]);
      slots.appendChild(d);
    }
    $("btn-chars-undo").disabled = sel.length === 0;
    $("btn-begin").disabled = true;
    const snap = sel.length;
    // 動作→P 牌→往前一步；選滿後沒被選的人走進水管。全部演完、而且選擇沒有再變，才能按「開始冒險」
    World.setSelection(sel.slice(), n).then(() => { if (S.selection.length === snap && snap >= S.count) $("btn-begin").disabled = false; });
  }

  async function beginGame() {
    if (S.cutscene) return;
    let res;
    try {
      res = await API.post("api/new", { characters: S.selection });
      sessionStorage.setItem("escape_game_id", res.state.game_id);
    } catch (e) { UI.toast(e.message); return; }
    if (skipCutscenes()) { enterGame(res.state, false); return; }
    // 開始後的過場 → 黑方塊轉場（ESCAPE DUNGEON 標題卡）→ 地圖左上角的水管進場
    S.cutscene = true;
    const order = S.selection.slice();
    $("sel-skip").hidden = false;
    try {
      await Promise.race([World.playStart(order), new Promise((r) => { S.skipCutscene = r; })]);
      World.stopAll();
      $("sel-skip").hidden = true;
      await Scenes.Transition.cover({ players: order });
      enterGame(res.state, false, { entry: true });
      await Scenes.Transition.reveal();
      S.busy = true;
      $("hint-bar").hidden = true;                    // 進場中先不顯示「點擊畫面開始」
      await S.renderer.playPipeEntry();
    } catch (e) { console.error(e); Scenes.Transition.clear(); }
    finally {
      S.cutscene = false; S.skipCutscene = null;
      S.busy = false;
      if (S.state && S.renderer) { S.renderer.render(S.state, { snap: true }); renderAll(S.state); }
    }
  }

  // ------------------------------------------------------------ 進入遊戲
  function enterGame(state, resumed, opts) {
    S.state = state;
    S.busy = false; S.animating = false;
    if (!S.cam) S.cam = new Camera($("stage"), $("world"));
    S.cam.wide(); S.cam.onFrame = null;          // 先放掉舊遊戲的鏡頭目標（舊棋子已不存在），避免換人數時報錯
    resetUi(state, resumed);
    if (S.renderer) S.renderer.destroy();
    const Renderer = window.BoardRenderers["2d"];     // 第二階段可改為 "3d"
    S.renderer = new Renderer($("board"), S.cfg.layout, {
      sprites: Sprites, characters: state.players.map((p) => p.character), castle: $("castle-bg"),
      colors: Object.fromEntries(S.cfg.characters.map((c) => [c.id, c.color])),
    });
    S.renderer.camera = S.cam;
    if (S.renderer.parallaxLayers) S.cam.setParallax(S.renderer.parallaxLayers);
    S.renderer.onHeldClick = onHeldClick;
    S.renderer.onSproutClick = onSproutClick;
    S.cam.onFrame = layoutOverlays;
    $("victory").hidden = true;
    show("game");
    S.renderer.render(state, { snap: true });
    if (opts && opts.entry) document.querySelectorAll("#board .piece").forEach((d) => d.classList.add("offstage"));   // 等水管把大家送進來
    renderAll(state);
    S.cam.snap();
  }

  function resetUi(state, resumed) {
    clearRendererUi();
    stopDiceTimer();
    S.ui = { turnReady: !!resumed && state.phase !== "turn_end", overview: false, wheel: false, mode: null, prompt: null,
      dice: { mode: "idle", value: 1, label: null } };
  }

  // ------------------------------------------------------------ 狀態判斷
  const curPlayer = (st) => st.players[st.current_player];
  function isGate(st) { return st.phase === "turn_end" || (st.phase === "await_roll" && !S.ui.turnReady); }

  // ------------------------------------------------------------ 鏡頭（三段式）
  /** 依目前的狀態選擇鏡頭：1 全圖／2 鎖定角色／3 鎖定目標。動畫播放期間由渲染器依步驟控制。 */
  function applyCamera() {
    if (!S.state || S.animating || !S.renderer) return;
    const st = S.state, ui = S.ui, r = S.renderer, cur = st.current_player;
    if (st.phase === "game_over" || isGate(st) || ui.overview) return r.camWide();                 // 1：全圖（回合結果／查看全圖）
    if (st.phase === "await_portal") return r.camWide();                                           // 1：選擇紅門出口
    const m = ui.mode;
    if (m) {
      if (m.cam === "wide") return r.camWide();                                                    // 1：指定目標
      if (m.cam === "cell") return r.camFocusCell(m.cell);                                         // 3：咚咚落點
      return r.camFollow(cur);                                                                     // 2：慢走選方向
    }
    if (ui.prompt && ui.prompt.cam === "cell") return r.camFocusCell(ui.prompt.cell);              // 3：地上的草
    if (ui.dice.mode === "spin" || ui.dice.mode === "stopping") {                                  // 3：轉動的骰子
      return r.camFocusPlayer(cur, -46);
    }
    return r.camFollow(cur);                                                                       // 2：輪到玩家、道具輪盤、移動中…
  }

  // ------------------------------------------------------------ 骰子（頭上，螢幕層）
  function setDiceFace(v, label) {
    const d = $("dice-ui");
    const numeric = label !== undefined && label !== null;
    d.classList.toggle("numeric", numeric);
    if (numeric) {
      let n = d.querySelector(".num");
      if (!n || d.querySelector(".pip")) { d.innerHTML = ""; n = document.createElement("span"); d.appendChild(n); }
      n.className = "num " + (label === "?" ? "unk" : (label < 0 ? "neg" : "pos"));
      n.textContent = String(label);
      d.dataset.value = String(label);
      return;
    }
    // 原地更新點點，不重建 DOM（V1.6.1 前每 65ms 重建一次，按下滑鼠的那顆點點被移除時，瀏覽器會吞掉 click）
    let pips = d.querySelectorAll(".pip");
    if (pips.length !== 9) {
      d.innerHTML = "";
      for (let i = 0; i < 9; i++) { const p = document.createElement("i"); p.className = "pip"; d.appendChild(p); }
      pips = d.querySelectorAll(".pip");
    }
    const on = v ? PIPS[v] : [];
    pips.forEach((p, i) => p.classList.toggle("on", on.includes(i)));
    if (d.dataset.value !== String(v || "") && S.ui && S.ui.dice && S.ui.dice.mode !== "idle") Sound.sfx("dice_tick");   // 轉動時每換一面「喀」一聲
    d.dataset.value = v || "";
  }
  const luckyNow = () => { const st = S.state; return st && st.phase === "await_roll" && curPlayer(st).next_roll_modifier; };
  const randFace = () => {
    if (luckyNow()) { const labels = Object.values(S.cfg.rich_risk); return [0, labels[Math.floor(Math.random() * 6)]]; }
    return [1 + Math.floor(Math.random() * 6), null];
  };
  function stopDiceTimer() { clearInterval(diceTimer); diceTimer = null; }
  function startDiceTimer(ms) {
    stopDiceTimer();
    diceTimer = setInterval(() => { const [v, l] = randFace(); setDiceFace(v, l); }, ms);
  }
  function setDiceClass(mode) {
    const d = $("dice-ui");
    ["idle", "spin", "stopping", "done"].forEach((c) => d.classList.toggle(c, c === mode));
  }
  function setDiceMode(mode) {
    S.ui.dice.mode = mode;
    setDiceClass(mode);
    if (mode === "idle") startDiceTimer(700);
    else if (mode === "spin") { startDiceTimer(65); Sound.sfx("dice_spin"); }
    else stopDiceTimer();
  }
  /** 緩慢停下來，最後停在後端決定的點數。 */
  async function decelerateDice(value, label) {
    setDiceMode("stopping");
    const gaps = [70, 90, 120, 160, 220, 300, 420, 560];
    for (const g of gaps) { const [v, l] = randFace(); setDiceFace(v, l); await sleep(g); }
    setDiceFace(value, label);
    setDiceMode("done");
    Sound.sfx("dice_stop");
    await sleep(450);
  }

  // ------------------------------------------------------------ 渲染
  function renderAll(state) {
    S.state = state;
    const cur = curPlayer(state);
    $("round-num").textContent = state.round;
    $("round-who").textContent = state.phase === "game_over" ? "遊戲結束" : `輪到 ${playerLabel(cur)}`;
    $("round-who").style.color = charColor(cur.character);
    // 骰子狀態與當前階段對齊
    if (state.phase === "await_roll" && S.ui.turnReady) {
      if (!["spin", "stopping"].includes(S.ui.dice.mode)) { if (S.ui.dice.mode !== "idle" || !diceTimer) { const [v, l] = randFace(); setDiceFace(v, l); setDiceMode("idle"); } }
    } else if (state.phase === "await_item" && state.pending) {
      const pd = state.pending;
      setDiceFace(pd.raw, pd.modified ? pd.movement : null);
      setDiceMode("done");
    }
    renderEnergy(state);
    renderInfoPanel(state);
    S.renderer.render(state);
    syncPreview();
    if (state.phase === "await_portal" && !S.ui.mode && !S.busy) startPortalExit(state);
    renderOverlays();
    applyCamera();
    updateHint();
    if (state.phase === "game_over") showVictory(state);
  }

  function renderEnergy(state) {
    const p = curPlayer(state);
    const box = $("energy-ui");
    box.innerHTML = `<div class="e-row"><span>⚡</span><b>${p.energy}</b><span class="muted">${p.energy_progress}/${S.cfg.energy_step}</span></div><div class="meter"></div>`;
    const m = box.querySelector(".meter");
    for (let i = 0; i < S.cfg.energy_step; i++) { const s = document.createElement("i"); s.className = "seg" + (i < p.energy_progress ? " on" : ""); m.appendChild(s); }
  }

  function renderInfoPanel(state) {
    const box = $("players-panel");
    box.innerHTML = "";
    state.players.forEach((p) => {
      const c = document.createElement("div");
      c.className = "pcard" + (p.id === state.current_player && state.phase !== "game_over" ? " active" : "");
      c.style.borderLeftColor = charColor(p.character);
      c.dataset.player = p.id;
      c.appendChild(Sprites.img("characters", p.character, "av"));
      const r1 = document.createElement("div");
      r1.className = "row1";
      r1.innerHTML = `<span>${p.name}・${charName(p.character)}</span><span class="pos">第 ${p.position} 格 / 第 ${p.layer} 層</span>`;
      const r2 = document.createElement("div");
      r2.className = "row2";
      r2.innerHTML = `<span>⚡能量 <b>${p.energy}</b></span><span class="muted">${p.energy_progress}/${S.cfg.energy_step}</span>`;
      if (p.next_roll_modifier) r2.insertAdjacentHTML("beforeend", `<span class="flag-mod">下次擲骰：幸運骰子</span>`);
      if (p.held) r2.insertAdjacentHTML("beforeend", `<span class="flag-held">舉著：${S.hiddenById[p.held].name}</span>`);
      if (p.stun) r2.insertAdjacentHTML("beforeend", `<span class="flag-stun">💫 倒地，還要跳過 ${p.stun} 回合</span>`);
      const col = document.createElement("div");
      col.appendChild(r1); col.appendChild(r2);
      c.appendChild(col);
      const inv = document.createElement("div");
      inv.className = "inv";
      S.cfg.items.forEach((it) => {
        const sp = document.createElement("span");
        sp.className = p.items[it.id] ? "" : "zero";
        sp.title = it.name;
        sp.appendChild(Sprites.img("items", it.id));
        sp.append("×" + p.items[it.id]);
        inv.appendChild(sp);
      });
      c.appendChild(inv);
      box.appendChild(c);
    });
    const log = $("log");
    log.innerHTML = "";
    state.log.slice(-120).forEach((e) => {
      const d = document.createElement("div");
      d.className = "t-" + e.type;
      d.textContent = e.text;
      log.appendChild(d);
    });
    log.scrollTop = log.scrollHeight;
  }

  /** 結局：剛剛贏的那一下播完整動畫；重新整理回來或略過動畫時直接顯示雲上的慶祝畫面。 */
  function showVictory(state) {
    if (S.endingFor === state.game_id) return;
    S.endingFor = state.game_id;
    const full = S.freshWin && !skipCutscenes();
    S.freshWin = false;
    playEnding(state, full);
  }
  function fillVictoryCard(state) {
    const w = state.players[state.winner];
    const box = $("victory-winner");
    box.innerHTML = "";
    box.appendChild(Sprites.img("characters", w.character));
    box.append(`${playerLabel(w)} 逃出地宮！`);
    $("victory-title").textContent = "🏆 勝利！";
    $("victory-sub").textContent = `在第 ${state.round} 回合爬上終點藤蔓。`;
  }
  async function playEnding(state, full) {
    const w = state.players[state.winner];
    fillVictoryCard(state);
    $("victory").hidden = true;
    S.inEnding = true;
    try {
      if (full) {
        S.busy = true;
        renderOverlays();
        await S.renderer.playEnding(state);
        await Scenes.Transition.cover({});
      }
      if (!S.inEnding) return;
      show("ending");
      Sound.ambience("sky");                                 // V1.15：雲上的風聲與雲上的曲子（彩帶灑下時插入勝利短曲）
      Sound.music("clouds");
      Scenes.EndingScene.open(w.character, charColor(w.character));
      if (full) {
        await Scenes.Transition.reveal();
        await Scenes.EndingScene.play();
      } else Scenes.EndingScene.finale();
      if (!S.inEnding) return;
      $("victory").hidden = false;
    } catch (e) { console.error(e); Scenes.Transition.clear(); show("ending"); $("victory").hidden = false; }
    finally { S.busy = false; }
  }

  function syncPreview() {
    const st = S.state;
    const m = S.ui.mode;
    const hide = S.busy || S.animating || !st || st.phase !== "await_item" || !st.pending || S.ui.overview
      || (m && ["slow", "swap"].includes(m.kind)) || S.ui.wheel;
    S.renderer.setPreview(hide ? null : st.pending.preview_cell);
  }

  // ------------------------------------------------------------ 螢幕層小介面：顯示條件與位置
  function visibility() {
    const st = S.state, ui = S.ui;
    const v = { dice: false, energy: false, actions: false, wheel: false };
    if (!st || S.animating || st.phase === "game_over" || isGate(st) || ui.overview || ui.prompt) return v;
    if (st.phase === "await_portal") return v;
    if (ui.mode) return v;                                           // 指定目標／咚咚／慢走：隱藏輪盤與能量條
    if (st.phase === "await_roll") { v.dice = true; v.energy = true; }
    else if (st.phase === "await_item") {
      if (ui.wheel) { v.wheel = true; v.energy = true; }
      else { v.dice = true; v.energy = true; v.actions = true; }
    }
    return v;
  }

  /** 移動鈕的箭頭方向：第 1、3 層往右（→），第 2、4 層往左（←）；後退（負步數）則相反。
   *  以「第一步要走進的那一格」所在層為準（站在 10、20、30 往上爬時看上一層的方向）。 */
  function moveDirection(st) {
    const p = curPlayer(st), mv = st.pending ? st.pending.movement : 0;
    if (!mv) return "right";
    if (mv > 0 && p.position % 10 === 0 && p.position < 40) return "up";   // 站在梯子格（10、20、30）：第一步是往上爬
    const sign = mv > 0 ? 1 : -1;
    const next = Math.max(1, Math.min(40, p.position + sign));
    const layer = Math.floor((next - 1) / 10) + 1;
    const right = (layer % 2 === 1) === (sign > 0);
    return right ? "right" : "left";
  }
  function syncMoveArrow(st) {
    const dir = moveDirection(st);
    const b = $("btn-move");
    b.dataset.dir = dir;
    b.classList.toggle("dir-left", dir === "left");
    b.classList.toggle("dir-up", dir === "up");
    b.title = dir === "left" ? "往左移動" : (dir === "up" ? "往上爬梯子" : "往右移動");
  }

  function renderOverlays() {
    const v = visibility();
    S.vis = v;
    $("dice-ui").hidden = !v.dice;
    $("energy-ui").hidden = !v.energy;
    $("actions-ui").hidden = !v.actions;
    if (v.actions) syncMoveArrow(S.state);
    $("wheel-ui").hidden = !v.wheel;
    if (v.wheel) renderWheel();
    renderPrompt();
    layoutOverlays();
  }

  function renderWheel() {
    const st = S.state, cur = curPlayer(st), box = $("wheel-ui");
    box.innerHTML = "";
    S.cfg.items.forEach((it) => {
      const stt = st.item_status[it.id];
      const b = document.createElement("button");
      b.type = "button";
      b.className = "wheel-slot" + (stt.usable ? "" : " unusable");
      b.dataset.item = it.id;
      b.title = `${it.name}：${it.desc}` + (stt.usable ? "" : `\n無法使用：${stt.reason}`);
      const a = WHEEL_ANGLES[it.id] * Math.PI / 180;
      b.style.left = (Math.cos(a) * WHEEL_RADIUS) + "px";
      b.style.top = (Math.sin(a) * WHEEL_RADIUS) + "px";
      b.appendChild(Sprites.img("items", it.id));
      b.insertAdjacentHTML("beforeend", `<div class="w-name">${it.name}</div><div class="w-meta">⚡${it.cost}　×${cur.items[it.id]}</div>`);
      b.addEventListener("click", (e) => { e.stopPropagation(); chooseItem(it.id); });
      box.appendChild(b);
    });
  }

  function layoutOverlays() {
    const st = S.state;
    if (!st || !S.renderer || !S.vis) return;
    const v = S.vis;
    const r = S.renderer.screenRect(st.current_player);
    if (!r || !(r.width > 0)) return;
    const stage = $("stage").getBoundingClientRect();
    const cx = r.left + r.width / 2 - stage.left, cy = r.top + r.height / 2 - stage.top;
    const held = S.renderer.heldRect(st.current_player);
    const headTop = (held ? held.top : r.top) - stage.top;
    if (v.dice) { const d = $("dice-ui"); d.style.left = cx + "px"; d.style.top = (headTop - 34) + "px"; }
    if (v.energy) { const e = $("energy-ui"); e.style.left = cx + "px"; e.style.top = (r.bottom - stage.top + 12) + "px"; }
    if (v.actions) { const a = $("actions-ui"); a.style.left = cx + "px"; a.style.top = cy + "px"; }
    if (v.wheel) { const w = $("wheel-ui"); w.style.left = cx + "px"; w.style.top = cy + "px"; }
    const p = S.ui.prompt;
    if (p && !$("prompt-ui").hidden) {
      const rect = p.anchor && p.anchor();
      if (rect) { const el = $("prompt-ui"); el.style.left = (rect.left + rect.width / 2 - stage.left) + "px"; el.style.top = (rect.top - stage.top - 16) + "px"; }
    }
  }

  // ------------------------------------------------------------ 提示列
  function updateHint() {
    const st = S.state, ui = S.ui;
    let text = "", cancel = false;
    if (!st) { $("hint-bar").hidden = true; return; }
    if (st.phase === "game_over") text = "";
    else if (st.phase === "turn_end") text = "本回合結果——點擊畫面任何地方，輪到下一位玩家";
    else if (!ui.turnReady) text = `點擊畫面任何地方開始（先手：${curPlayer(st).name}）`;
    else if (ui.overview) text = "全圖預覽——點擊任意位置回到角色";
    else if (st.phase === "await_portal") text = "紅色的門：請點選要前往的出口格子（亮起的格子，可以選別人的門）";
    else if (ui.mode) { text = ui.mode.hint || ""; cancel = !!ui.mode.cancelable; }
    else if (ui.prompt) text = "";
    else if (st.phase === "await_roll") {
      const me = curPlayer(st);
      text = ui.dice.mode === "spin" ? "再點一次（骰子或畫面任何地方），讓它慢慢停下來" : (ui.dice.mode === "stopping" ? "" : "點擊頭上的骰子開始擲骰（點空白處可查看全圖）");
      if (me.held && ui.dice.mode === "idle") text += "；點頭上的道具可使用或丟棄";
      if (st.pull_info && ui.dice.mode === "idle") text += "；腳下的草可以點擊拔起";
    } else if (st.phase === "await_item") text = ui.wheel ? "選擇要使用的道具（點空白處收起輪盤）" : "左邊：使用道具　右邊：直接移動";
    $("hint-text").textContent = text;
    $("mode-cancel").hidden = !cancel;
    $("hint-bar").hidden = !text;
  }

  // ------------------------------------------------------------ 詢問泡泡（○ ✕）
  function renderPrompt() {
    const box = $("prompt-ui");
    const p = S.ui.prompt;
    if (!p) { box.hidden = true; box.innerHTML = ""; return; }
    box.innerHTML = "";
    const t = document.createElement("p");
    t.textContent = p.text;
    box.appendChild(t);
    if (p.sub) { const sm = document.createElement("small"); sm.textContent = p.sub; box.appendChild(sm); }
    const row = document.createElement("div");
    row.className = "p-row";
    p.buttons.forEach((b) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "p-btn " + b.cls;
      btn.dataset.act = b.act;
      btn.textContent = b.label;
      btn.title = b.title || "";
      btn.addEventListener("click", (e) => { e.stopPropagation(); b.fn(); });
      row.appendChild(btn);
    });
    box.appendChild(row);
    box.hidden = false;
  }

  function openPrompt(p) { S.ui.prompt = p; renderOverlays(); applyCamera(); updateHint(); }
  function closePrompt() { S.ui.prompt = null; renderOverlays(); applyCamera(); updateHint(); }

  // ------------------------------------------------------------ 地上的草 / 頭上的隱藏道具
  function onSproutClick(cell) {
    const st = S.state;
    if (!st || S.busy || S.animating || st.phase !== "await_roll" || !S.ui.turnReady || S.ui.mode) return;
    const me = curPlayer(st);
    if (S.ui.overview) S.ui.overview = false;
    if (me.position !== cell) { UI.toast("要站在草上，才能把地下的東西拔起來。"); return; }
    const pi = st.pull_info;
    if (!pi) { UI.toast("這一格沒有可以拔起的東西。"); return; }
    if (!pi.can) { UI.toast(pi.reason); return; }
    openPrompt({
      cam: "cell", cell, text: "要把地下的東西拔起來嗎？",
      sub: `花費 ${S.cfg.pull_cost} 點能量，並用掉本回合。`,
      anchor: () => { const e = S.renderer.sproutEls[cell]; return e ? e.getBoundingClientRect() : null; },
      buttons: [{ act: "yes", cls: "yes", label: "○", title: "拔起來", fn: () => act("api/pull") },
        { act: "no", cls: "no", label: "✕", title: "不要", fn: closePrompt }],
    });
  }

  function onHeldClick(pid) {
    const st = S.state;
    if (!st || S.busy || S.animating) return;
    if (st.phase !== "await_roll" || pid !== st.current_player || !S.ui.turnReady) { UI.toast("只有輪到自己、準備擲骰前，才能處理頭上的道具。"); return; }
    if (S.ui.mode) return;
    S.ui.overview = false;
    const info = curPlayer(st).held_info;
    if (!info) return;
    openPrompt({
      cam: "follow", text: `要使用「${info.name}」嗎？`, sub: info.desc,
      anchor: () => S.renderer.heldRect(pid),
      buttons: [{ act: "yes", cls: "yes", label: "○", title: "使用", fn: useHeld },
        { act: "drop", cls: "drop", label: "🗑", title: "丟棄", fn: () => act("api/discard_held") },
        { act: "no", cls: "no", label: "✕", title: "取消", fn: closePrompt }],
    });
  }

  async function useHeld() {
    const st = S.state, cur = curPlayer(st), info = cur.held_info;
    S.ui.prompt = null;
    if (!info || !info.can_use) { UI.toast(`現在無法使用「${info ? info.name : ""}」：${info ? info.reason : ""}`); renderOverlays(); applyCamera(); updateHint(); return; }
    if (info.item === "pow") { await act("api/use_held", {}); return; }                         // POW：直接使用
    if (info.item === "portal") {
      enterMode({ kind: "held_portal", cam: "wide", phase: "await_roll", cancelable: true, back: "none",
        hint: "傳送門：請點選自己這一層、亮起的格子，藥水會丟到那裡變出你的門（點其他地方取消）" });
      S.renderer.setCellTargets(info.cells, (cell) => act("api/use_held", { cell }));
    } else if (info.item === "radish") {
      enterMode({ kind: "held_radish", cam: "wide", phase: "await_roll", cancelable: true, back: "none",
        hint: "大蘿蔔：請直接點選同一層的玩家棋子（點其他地方取消）" });
      S.renderer.setTargets(info.targets, (pid) => act("api/use_held", { target: pid }));
    }
  }

  // ------------------------------------------------------------ 目標選擇模式
  function clearRendererUi() {
    if (!S.renderer) return;
    S.renderer.clearTargets(); S.renderer.clearCellTargets(); S.renderer.hidePlacement();
  }
  function enterMode(m) {
    clearRendererUi();
    S.ui.wheel = false;
    S.ui.mode = m;
    renderOverlays(); syncPreview(); applyCamera(); updateHint();
  }
  function cancelMode() {
    const m = S.ui.mode;
    if (!m) return;
    clearRendererUi();
    S.ui.mode = null;
    if (m.back === "wheel") S.ui.wheel = true;                       // 道具指定對象 → 回到道具輪盤
    renderOverlays(); syncPreview(); applyCamera(); updateHint();
  }

  function chooseItem(id) {
    const st = S.state;
    if (!st || S.busy || S.animating || st.phase !== "await_item") return;
    const it = S.itemById[id], stt = st.item_status[id], cur = curPlayer(st);
    if (!stt.usable) { UI.toast(`無法使用「${it.name}」：${stt.reason}`); return; }
    if (id === "regret") { act("api/use_item", { item: id }, { dice: true, preSpin: 700 }); return; }      // 重骰
    if (id === "rich_risk") { act("api/use_item", { item: id }); return; }                                // 幸運骰子：直接進入移動
    if (id === "slow_walk") {
      enterMode({ kind: "slow", cam: "follow", phase: "await_item", back: "wheel", cancelable: true,
        hint: "慢走：點選亮起的格子決定前進或後退 1 格（點其他地方取消）" });
      const cells = {}, labels = {};
      if (cur.position < 40) { cells.forward = cur.position + 1; labels[cur.position + 1] = "前進"; }
      if (cur.position > 1) { cells.back = cur.position - 1; labels[cur.position - 1] = "後退"; }
      S.renderer.setCellTargets(Object.values(cells), (cell) => act("api/use_item", { item: id, direction: cell === cells.forward ? "forward" : "back" }), labels);
      return;
    }
    if (id === "knockback" || id === "swap") {
      enterMode({ kind: id === "swap" ? "swap" : "target", item: id, cam: "wide", phase: "await_item", back: "wheel", cancelable: true,
        hint: id === "knockback" ? "擊退：請直接點選要擊退的玩家棋子（點其他地方取消）" : "大風吹：請直接點選要交換位置的玩家棋子（點其他地方取消）" });
      const others = st.players.filter((p) => p.id !== cur.id).map((p) => p.id);
      S.renderer.setTargets(others, (pid) => act("api/use_item", { item: id, target: pid }));
      return;
    }
    if (id === "sigh_wall") {
      const cell = cur.position - 1;
      const notes = [];
      if (S.cfg.vines[String(cell)] !== undefined || Object.values(S.cfg.vines).includes(cell)) notes.push("藤蔓會因此無法使用");
      if (st.item_cells.includes(cell)) notes.push("會把這格的？方塊砸爛");
      if ((st.hidden_revealed || []).includes(cell)) notes.push("會把這格的草砸爛");
      if ((st.portals || []).some((d) => d.cell === cell)) notes.push("會把這格的門砸爛");
      enterMode({ kind: "place", item: id, cam: "cell", cell, phase: "await_item", back: "wheel", cancelable: true,
        hint: `咚咚：預計放置於第 ${cell} 格${notes.length ? "（" + notes.join("、") + "）" : ""}。點格子上方的 ✔ 確定、✘ 取消` });
      S.renderer.showPlacement(cell, () => act("api/use_item", { item: id }), () => cancelMode());
    }
  }

  function startPortalExit(state) {
    S.ui.mode = { kind: "portal_exit", cam: "wide", phase: "await_portal", cancelable: false, back: "none", hint: "" };
    S.renderer.setCellTargets(state.portal_options, (cell) => act("api/portal_exit", { cell }));
  }

  // ------------------------------------------------------------ 點擊空白處
  function onBlank() {
    const st = S.state, ui = S.ui;
    if (!st || S.busy || S.animating || st.phase === "game_over") return;
    if (isGate(st)) { passGate(); return; }                          // 回合結果／開局全圖 → 輪到下一位
    if (ui.overview) { ui.overview = false; renderOverlays(); syncPreview(); applyCamera(); updateHint(); return; }
    if (st.phase === "await_portal") return;
    if (ui.prompt) { closePrompt(); return; }
    if (ui.mode) { cancelMode(); return; }
    if (ui.wheel) { ui.wheel = false; renderOverlays(); syncPreview(); updateHint(); return; }
    if (["spin", "stopping"].includes(ui.dice.mode)) return;          // 轉動中的停止交給 onSpinPointer（按下滑鼠就停）
    ui.overview = true;                                               // 查看全圖
    renderOverlays(); syncPreview(); applyCamera(); updateHint();
  }

  async function passGate() {
    const st = S.state;
    if (st.phase === "turn_end") { await act("api/end_turn"); return; }
    S.ui.turnReady = true;
    renderAll(S.state);
  }

  // ------------------------------------------------------------ 骰子轉動中：按下畫面任何位置（含骰子本身）就停
  function spinStoppable() {
    const st = S.state;
    return st && $("screen-game").classList.contains("active") && st.phase === "await_roll" && S.ui.turnReady
      && S.ui.dice.mode === "spin" && !S.busy && !S.animating && $("modal").hidden;
  }
  function onSpinPointer(e) {
    if (!spinStoppable()) return;
    if (e.button !== undefined && e.button !== 0) return;
    if (e.target.closest && e.target.closest("#menu-bar, #info-panel, #modal, #victory")) return;   // 選單按鈕照常運作
    e.preventDefault(); e.stopPropagation();
    S.swallowClick = true;                                            // 這次按下產生的 click 不再觸發其他功能
    act("api/roll", {}, { dice: true });
  }
  function onSwallowClick(e) {
    if (!S.swallowClick) return;
    S.swallowClick = false;
    e.preventDefault(); e.stopPropagation();
  }

  // ------------------------------------------------------------ 骰子點擊
  async function onDiceClick(e) {
    e.stopPropagation();
    const st = S.state;
    if (!st || S.busy || S.animating || st.phase !== "await_roll" || !S.ui.turnReady) return;
    if (S.ui.dice.mode === "idle") {                                  // 第一次點：骰子開始轉動（鏡頭鎖定骰子）
      setDiceMode("spin");
      applyCamera(); updateHint();
    } else if (S.ui.dice.mode === "spin") {                           // 再點一次：緩慢停下，點數由後端決定
      await act("api/roll", {}, { dice: true });
    }
  }

  // ------------------------------------------------------------ 動作
  const BANNER_TYPES = { energy: "good", pickup: "gold", vine: "good", pipe: "good", barrier: "warn", blocked: "warn",
    item: "gold", modifier: "warn", barrier_clear: "warn", win: "gold", hidden_reveal: "gold", pull: "gold", discard: "warn",
    pow: "warn", portal_place: "good", portal_arrive: "good", portal_use: "good", radish: "warn", stun_skip: "warn",
    vine_blocked: "warn", bounce: "warn", smash: "warn", transport_blocked: "warn", door_remove: "warn", cheat: "gold" };

  function showBanners(events) {
    (events || []).filter((e) => BANNER_TYPES[e.type] && !(e.type === "item" && e.text.startsWith("✨"))).slice(0, 4)
      .forEach((e, i) => setTimeout(() => UI.banner(e.text, BANNER_TYPES[e.type]), i * 250));
  }

  async function act(path, extra, opts) {
    opts = opts || {};
    if (S.busy || !S.state) return false;
    clearRendererUi();
    S.ui.mode = null; S.ui.prompt = null; S.ui.wheel = false; S.ui.overview = false;
    S.busy = true;
    S.renderer.setPreview(null);
    renderOverlays();
    const before = S.state;
    const actor = before.current_player;
    let ok = false;
    try {
      let res;
      if (opts.dice) {
        S.ui.dice.mode === "spin" || setDiceMode("spin");
        applyCamera();                                                  // 3：鎖定轉動的骰子
        const [r] = await Promise.all([API.post(path, Object.assign({ game_id: before.game_id, version: before.version }, extra || {})), sleep(opts.preSpin || 0)]);
        res = r;
        const rolls = res.events.filter((e) => e.type === "roll");
        const last = rolls.length ? rolls[rolls.length - 1] : null;
        if (last) await decelerateDice(last.modified ? 0 : last.value, last.modified ? last.movement : null);
      } else {
        res = await API.post(path, Object.assign({ game_id: before.game_id, version: before.version }, extra || {}));
      }
      S.state = res.state;
      if (res.state.phase === "game_over" && before.phase !== "game_over") S.freshWin = true;
      if (path === "api/end_turn" || path === "api/restart") S.ui.turnReady = true;
      S.animating = true;
      renderOverlays();
      await Promise.race([S.renderer.play(res.animation, { actor }), sleep(20000)]);
      if (res.state.phase === "turn_end") { S.renderer.camFollow(actor); await sleep(900); }   // 抵達目的地：鏡頭 2 停留一下，再切到回合結果的全圖預覽（1）
      S.animating = false;
      stopDiceTimer();
      showBanners(res.events);
      ok = true;
    } catch (e) {
      S.animating = false;
      UI.toast(e.message);
      if (e.code === "no_game") { sessionStorage.removeItem("escape_game_id"); goMenu(); }
      else if (["stale", "bad_phase"].includes(e.code)) await refresh();
    } finally {
      S.busy = false; S.animating = false;
      if (S.state) { if (S.state.phase === "await_roll" && S.ui.dice.mode !== "idle") S.ui.dice.mode = "idle"; renderAll(S.state); }
    }
    return ok;
  }

  async function refresh() {
    try {
      const res = await API.get("api/state?game_id=" + encodeURIComponent(S.state.game_id));
      S.state = res.state;
    } catch (e) { /* act 的 catch 會處理 */ }
  }

  async function confirmThen(title, body, fn) {
    const ok = await UI.choose({ title, body, options: [{ value: true, label: "確定", primary: true }] });
    if (ok) await fn();
  }

  async function restart() {
    if (S.busy || !S.state) return;
    try {
      const res = await API.post("api/restart", { game_id: S.state.game_id });
      $("victory").hidden = true;
      if (S.inEnding || S.endingFor) {                       // 從結局回來：棋盤已經崩塌，重建
        S.inEnding = false; S.endingFor = null;
        if (skipCutscenes() || !window.Scenes) {
          if (window.Scenes) Scenes.Transition.clear();
          enterGame(res.state, false);
          UI.toast("遊戲已重新開始，位置、道具與能量均已恢復初始狀態。", "info");
          return;
        }
        // V1.12：同樣角色再玩一次 → 黑色方塊轉場（ESCAPE DUNGEON 標題卡）→ 水管進場，和開始冒險時一樣
        S.cutscene = true;
        try {
          Scenes.Transition.clear();
          await Scenes.Transition.cover({ players: res.state.players.map((p) => p.character) });
          enterGame(res.state, false, { entry: true });
          await Scenes.Transition.reveal();
          S.busy = true;
          $("hint-bar").hidden = true;
          await S.renderer.playPipeEntry();
        } catch (e) { console.error(e); Scenes.Transition.clear(); }
        finally {
          S.cutscene = false; S.busy = false;
          if (S.state && S.renderer) { S.renderer.render(S.state, { snap: true }); renderAll(S.state); }
        }
        return;
      }
      resetUi(res.state, false);
      S.state = res.state;
      S.renderer.render(res.state, { snap: true });
      renderAll(res.state);
      S.cam.snap();
      UI.toast("遊戲已重新開始，位置、道具與能量均已恢復初始狀態。", "info");
    } catch (e) {
      UI.toast(e.message);
      if (e.code === "no_game") { sessionStorage.removeItem("escape_game_id"); goMenu(); }
    }
  }

  /** 回到主畫面。V1.11：先用黑色方塊轉場蓋住畫面，在黑幕後面換成主畫面，再讓方塊消失。 */
  async function toMenu() {
    if (S.toMenuBusy) return;
    S.toMenuBusy = true;
    try {
      sessionStorage.removeItem("escape_game_id");
      const anim = window.Scenes && !skipCutscenes();
      if (anim) { Scenes.Transition.clear(); await Scenes.Transition.cover(); }
      $("victory").hidden = true;
      S.inEnding = false; S.endingFor = null; S.freshWin = false;
      if (S.cam) { S.cam.wide(); S.cam.onFrame = null; }
      if (S.renderer) { S.renderer.destroy(); S.renderer = null; }
      S.state = null;
      if (anim) {
        goMenu();
        await new Promise((r) => setTimeout(r, 120));
        await Scenes.Transition.reveal();
      } else {
        if (window.Scenes) Scenes.Transition.clear();
        goMenu();
      }
    } finally { S.toMenuBusy = false; }
  }

  // ------------------------------------------------------------ 隱藏的開發者指令：↑↑↓↓←→←→ B A
  function onKey(e) {
    if (!S.state || !$("screen-game").classList.contains("active") || !$("modal").hidden) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key.toLowerCase();
    S.keys.push(k);
    if (S.keys.length > CHEAT_SEQ.length) S.keys.shift();
    if (S.keys.length === CHEAT_SEQ.length && S.keys.every((x, i) => x === CHEAT_SEQ[i])) {
      S.keys = [];
      const st = S.state;
      if (S.cfg.cheat_enabled && !S.busy && !S.animating && ["await_roll", "await_item"].includes(st.phase) && S.ui.turnReady) openCheatMenu();
    }
  }

  /** 作弊選單：a 全套道具與能量、b 自選隱藏道具舉頭上、c 指定格數傳送（球蓋姆吊起）。 */
  async function openCheatMenu() {
    if (S.cheatOpen || !$("modal").hidden) return;
    S.cheatOpen = true;
    Sound.sfx("cheat");
    try {
      const canRoll = S.state.phase === "await_roll";
      const need = canRoll ? "" : "（擲骰前才能使用）";
      const mode = await UI.choose({
        title: "🛠️ 開發者選單", body: `${curPlayer(S.state).name} 的回合`,
        options: [
          { value: "all", label: "a. 獲得全套道具各 5 個 + 20 點能量" },
          { value: "hidden", label: "b. 自選一個隱藏道具，舉在頭上", sub: need, disabled: !canRoll },
          { value: "teleport", label: "c. 傳送到指定格數（球蓋姆吊過去）", sub: need || "輸入 1～39", disabled: !canRoll },
        ],
      });
      if (!mode) return;
      if (mode === "all") { await act("api/cheat", { mode: "all" }); return; }
      if (mode === "hidden") {
        const options = S.cfg.hidden_items.map((h) => ({ value: h.id, label: h.name, icon: Sprites.img("hidden", h.id) }));
        const item = await UI.choose({ title: "選擇隱藏道具", body: "選好後會直接舉在頭上（取代原本舉著的）", options, cancelText: "返回" });
        if (item) await act("api/cheat", { mode: "hidden", item });
        return;
      }
      const cell = await UI.askNumber({ title: "傳送到第幾格？", body: "輸入 1～39 的格數（終點要靠走的，咚咚所在格不能傳送）", min: 1, max: 39, value: S.state.players[S.state.current_player].position });
      if (cell != null) await act("api/cheat", { mode: "teleport", cell });
    } finally { S.cheatOpen = false; }
  }

  // ------------------------------------------------------------ 初始化
  // ------------------------------------------------------------ V1.15：聲音設定面板、所有按鈕的點擊聲
  function initAudioUi() {
    const btn = $("audio-btn"), panel = $("audio-panel");
    const sync = () => {
      const st = Sound.settings;
      panel.querySelectorAll("input[type=range]").forEach((r) => { r.value = Math.round(st[r.dataset.k] * 100); });
      panel.querySelector("input[data-k=muted]").checked = st.muted;
      btn.classList.toggle("muted", st.muted);
    };
    btn.addEventListener("click", (e) => { e.stopPropagation(); panel.hidden = !panel.hidden; sync(); });
    panel.addEventListener("click", (e) => e.stopPropagation());
    panel.addEventListener("pointerdown", (e) => e.stopPropagation());
    panel.querySelectorAll("input[type=range]").forEach((r) => r.addEventListener("input", () => { Sound.set(r.dataset.k, r.value / 100); if (r.dataset.k === "sfx") Sound.sfx("ui_click"); }));
    panel.querySelector("input[data-k=muted]").addEventListener("change", (e) => { Sound.set("muted", e.target.checked); sync(); });
    document.addEventListener("sound-settings", sync);
    document.addEventListener("click", (e) => { if (!panel.hidden && !panel.contains(e.target) && e.target !== btn) panel.hidden = true; });
    // 所有按鈕：一般按鈕「嗶」、確認／取消有各自的聲音
    document.addEventListener("click", (e) => {
      const b = e.target.closest && e.target.closest("button, .modal-opt, .p-btn");
      if (!b || b.disabled || b === btn) return;
      if (b.classList.contains("yes") || b.id === "btn-begin") Sound.sfx("ui_confirm");
      else if (b.classList.contains("no") || /back|close|cancel|undo/.test(b.id || "")) Sound.sfx("ui_cancel");
      else Sound.sfx("ui_click");
    }, true);
    sync();
  }

  async function init() {
    initAudioUi();
    UI.initModal();
    try {
      const [cfg] = await Promise.all([API.get("api/config"), Sprites.load()]);
      S.cfg = cfg;
    } catch (e) { UI.toast("載入失敗：" + e.message); return; }
    S.cfg.characters.forEach((c) => { S.charById[c.id] = c; });
    S.cfg.items.forEach((i) => { S.itemById[i.id] = i; });
    S.cfg.hidden_items.forEach((i) => { S.hiddenById[i.id] = i; });
    $("btn-use-item").appendChild(Sprites.img("ui", "item"));
    $("btn-move").appendChild(Sprites.img("ui", "move"));

    $("btn-start").addEventListener("click", goCount);
    $("btn-rules").addEventListener("click", () => UI.showRules(S.cfg));
    $("btn-rules-game").addEventListener("click", (e) => { e.stopPropagation(); UI.showRules(S.cfg); });
    $("btn-count-back").addEventListener("click", async () => { if (S.worldBusy) return; S.worldBusy = true; try { await World.backToMenu(); } finally { S.worldBusy = false; } });
    $("btn-chars-back").addEventListener("click", async () => { if (S.worldBusy || S.cutscene) return; S.worldBusy = true; S.selection = []; try { await World.backToCount(); } finally { S.worldBusy = false; } });
    $("btn-chars-undo").addEventListener("click", () => { if (S.cutscene) return; S.selection.pop(); renderCharScreen(); });
    $("sel-skip").addEventListener("click", (e) => { e.stopPropagation(); World.stopAll(); if (S.skipCutscene) S.skipCutscene(); });
    $("btn-intro").addEventListener("click", (e) => { e.stopPropagation(); playIntro(); });   // 不要讓同一下點擊冒泡到場景而立刻跳過
    $("intro-skip").addEventListener("click", (e) => { e.stopPropagation(); World.skipIntro(); });
    $("screen-world").addEventListener("click", () => { if (World.isIntro()) World.skipIntro(); });
    $("btn-begin").addEventListener("click", beginGame);
    $("btn-info").addEventListener("click", () => { $("info-panel").hidden = !$("info-panel").hidden; });
    $("info-close").addEventListener("click", () => { $("info-panel").hidden = true; });
    $("dice-ui").addEventListener("click", onDiceClick);
    $("btn-use-item").addEventListener("click", (e) => { e.stopPropagation(); if (S.busy || S.animating) return; S.ui.wheel = true; renderOverlays(); syncPreview(); updateHint(); });
    $("btn-move").addEventListener("click", (e) => { e.stopPropagation(); if (S.state && S.state.phase === "await_item") act("api/skip_item"); });
    $("mode-cancel").addEventListener("click", (e) => { e.stopPropagation(); cancelMode(); });
    $("stage").addEventListener("click", onBlank);
    $("btn-restart").addEventListener("click", () => confirmThen("重新開始？", "目前的進度會消失，所有玩家的位置、道具與能量都會恢復初始狀態。", restart));
    $("btn-menu").addEventListener("click", () => confirmThen("回到主選單？", "目前的遊戲會結束。", toMenu));
    $("btn-again").addEventListener("click", restart);
    $("btn-victory-menu").addEventListener("click", toMenu);
    $("dbg-boost").addEventListener("click", () => act("api/debug/boost"));
    $("dbg-move").addEventListener("click", () => act("api/debug/move", { position: parseInt($("dbg-pos").value, 10) }));
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onSpinPointer, true);
    document.addEventListener("click", onSwallowClick, true);
    document.addEventListener("keydown", (e) => { if (window.World && World.isIntro() && ["Enter", " ", "Escape"].includes(e.key)) { e.preventDefault(); World.skipIntro(); } });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $("modal").hidden) { if (S.ui.prompt) closePrompt(); else if (S.ui.mode && S.ui.mode.cancelable) cancelMode(); } });

    const gid = sessionStorage.getItem("escape_game_id");
    if (gid) {
      try {
        const res = await API.get("api/state?game_id=" + encodeURIComponent(gid));
        enterGame(res.state, true);
        return;
      } catch (e) { sessionStorage.removeItem("escape_game_id"); }
    }
    if (introSkippedForTests()) goMenu(); else playIntro();          // V1.12.1：每次開啟都先播開場動畫（遊戲進行中重新整理仍直接回到遊戲）
  }

  // ------------------------------------------------------------ 開場動畫
  /** 只給自動化測試用的開關（escape_skip_intro=1 時直接進主畫面）；一般玩家每次開啟都會播放開場。
   *  舊版留下的 escape_intro_seen 不再有作用。 */
  const introSkippedForTests = () => { try { return localStorage.getItem("escape_skip_intro") === "1"; } catch (e) { return false; } };
  function playIntro() {
    openWorld();
    World.playIntro();
  }

  window.__escape = { S, act, chooseItem, camMode: () => (S.cam ? S.cam.mode : null), camInfo: () => (S.renderer ? S.renderer.camInfo : null), camSettled: () => (S.cam ? S.cam.settled() : true) };
  document.addEventListener("DOMContentLoaded", init);
})();
