/* 逃離地宮 V1.0 前端主控制器：所有規則都在後端，這裡只負責呈現與送出操作。 */
(function () {
  const $ = UI.$;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const DEFAULT_CHARS = ["red", "green", "pink", "yellow"];
  const PIPS = { 1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8] };

  const S = { cfg: null, state: null, renderer: null, busy: false, count: 2, selection: [], charById: {}, itemById: {} };

  // ------------------------------------------------------------ 畫面切換
  function show(name) {
    document.querySelectorAll(".screen").forEach((s) => s.classList.toggle("active", s.dataset.screen === name));
    $("debug-panel").hidden = !(name === "game" && S.cfg && S.cfg.debug);
  }

  function charName(id) { return S.charById[id].name; }
  function charColor(id) { return S.charById[id].color; }
  function playerLabel(p) { return `${p.name}（${charName(p.character)}）`; }

  // ------------------------------------------------------------ 開始 / 人數 / 角色
  function buildTitle() {
    const cast = $("title-cast");
    cast.innerHTML = "";
    DEFAULT_CHARS.forEach((c) => cast.appendChild(Sprites.img("characters", c)));
    cast.appendChild(Sprites.img("tiles", "castle", "castle"));
  }

  function buildCountScreen() {
    const row = $("count-row");
    row.innerHTML = "";
    for (let n = S.cfg.min_players; n <= S.cfg.max_players; n++) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "btn count-btn"; b.dataset.count = n;
      b.innerHTML = `${n}<small>名玩家</small>`;
      b.addEventListener("click", () => { S.count = n; S.selection = DEFAULT_CHARS.slice(0, n); renderCharScreen(); show("chars"); });
      row.appendChild(b);
    }
  }

  function renderCharScreen() {
    const rows = $("char-rows");
    rows.innerHTML = "";
    for (let i = 0; i < S.count; i++) {
      const r = document.createElement("div");
      r.className = "char-row";
      r.innerHTML = `<div class="who">玩家${i + 1}</div>`;
      const opts = document.createElement("div");
      opts.className = "char-options";
      S.cfg.characters.forEach((ch) => {
        const takenBy = S.selection.indexOf(ch.id);
        const b = document.createElement("button");
        b.type = "button";
        b.className = "char-card" + (takenBy === i ? " selected" : "") + (takenBy >= 0 ? " taken" : "");
        b.dataset.player = i; b.dataset.char = ch.id;
        b.appendChild(Sprites.img("characters", ch.id));
        b.insertAdjacentHTML("beforeend", `<div>${ch.name}</div><div class="tag">${ch.tag}</div>`);
        if (takenBy >= 0 && takenBy !== i) b.insertAdjacentHTML("beforeend", `<span class="mark">玩家${takenBy + 1}</span>`);
        b.addEventListener("click", () => {
          if (takenBy === i) return;
          if (takenBy >= 0) { S.selection[takenBy] = S.selection[i]; }   // 與對方交換，確保角色不重複
          S.selection[i] = ch.id;
          renderCharScreen();
        });
        opts.appendChild(b);
      });
      r.appendChild(opts);
      rows.appendChild(r);
    }
  }

  async function beginGame() {
    try {
      const res = await API.post("api/new", { characters: S.selection });
      sessionStorage.setItem("escape_game_id", res.state.game_id);
      enterGame(res.state);
    } catch (e) { UI.toast(e.message); }
  }

  // ------------------------------------------------------------ 進入遊戲
  function enterGame(state) {
    S.state = state;
    if (S.renderer) S.renderer.destroy();
    const Renderer = window.BoardRenderers["2d"];     // 第二階段可改為 "3d"
    S.renderer = new Renderer($("board"), S.cfg.layout, { sprites: Sprites, characters: state.players.map((p) => p.character), colors: Object.fromEntries(S.cfg.characters.map((c) => [c.id, c.color])) });
    buildLegend();
    $("victory").hidden = true;
    show("game");
    S.renderer.render(state, { snap: true });
    renderAll(state);
  }

  function buildLegend() {
    const lg = $("legend");
    lg.innerHTML = "";
    const add = (img, text) => { const s = document.createElement("span"); if (img) s.appendChild(img); s.append(text); lg.appendChild(s); };
    add(Sprites.img("tiles", "pipe"), "綠色管道（向下傳送）");
    add(Sprites.img("tiles", "vine"), "藤蔓（向上傳送）");
    add(Sprites.img("tiles", "qblock"), "道具方塊");
    add(Sprites.img("tiles", "barrier"), "屏障");
    add(Sprites.img("tiles", "castle"), "終點城堡");
  }

  // ------------------------------------------------------------ 渲染
  function lastRoll(state) {
    if (state.phase === "await_roll") return null;
    for (let i = state.log.length - 1; i >= 0; i--) {
      const e = state.log[i];
      if (e.type === "roll" && e.player === state.current_player) return e;
    }
    return null;
  }

  function setDice(v) {
    const d = $("dice");
    d.innerHTML = "";
    const on = v ? PIPS[v] : [];
    for (let i = 0; i < 9; i++) { const p = document.createElement("i"); p.className = "pip" + (on.includes(i) ? " on" : ""); d.appendChild(p); }
    d.dataset.value = v || "";
  }

  function renderAll(state) {
    S.state = state;
    const cur = state.players[state.current_player];
    $("round-badge").textContent = `第 ${state.round} 回合`;
    const chip = $("turn-chip");
    chip.innerHTML = "";
    chip.appendChild(Sprites.img("characters", cur.character));
    chip.append(state.phase === "game_over" ? "遊戲結束" : `輪到 ${playerLabel(cur)}`);
    chip.style.borderColor = charColor(cur.character);
    $("refresh-info").textContent = state.next_refresh_round === state.round
      ? "本回合結束時刷新道具" : `第 ${state.next_refresh_round} 回合結束時刷新道具`;

    renderTurnPanel(state, cur);
    renderItemPanel(state, cur);
    renderPlayers(state);
    renderLog(state);
    S.renderer.render(state);
    renderBusy();
    if (state.phase === "game_over") showVictory(state);
  }

  function renderTurnPanel(state, cur) {
    const who = $("turn-who");
    who.innerHTML = "";
    who.appendChild(Sprites.img("characters", cur.character));
    const d = document.createElement("div");
    d.innerHTML = `${cur.name}<small>${charName(cur.character)}・第 ${cur.position} 格（第 ${cur.layer} 層）</small>`;
    who.appendChild(d);

    const roll = lastRoll(state);
    setDice(roll ? roll.value : 0);
    const text = $("dice-text"), sub = $("dice-sub");
    sub.className = "dice-sub";
    const phase = state.phase;
    $("btn-roll").hidden = phase !== "await_roll";
    $("btn-next").hidden = phase !== "turn_end";
    let hint = "";
    if (phase === "await_roll") {
      text.textContent = "按下「擲骰」開始你的回合";
      sub.textContent = cur.next_roll_modifier ? "富貴險中求生效中：骰 1~6 → 移動 -9、-6、-3、+3、+6、+9" : "";
      if (cur.next_roll_modifier) sub.classList.add("warn");
      hint = "輪到你了！";
    } else if (phase === "await_item") {
      const pd = state.pending;
      text.textContent = `擲出 ${pd.raw} 點`;
      if (pd.modified) { sub.textContent = `富貴險中求生效：預計移動 ${pd.movement > 0 ? "+" : ""}${pd.movement} 格（尚未移動）`; sub.classList.add("warn"); }
      else sub.textContent = `預計前進 ${pd.movement} 格（尚未移動）`;
      hint = "請在下方選擇使用道具，或直接移動。";
    } else if (phase === "turn_end") {
      text.textContent = roll ? `本回合擲出 ${roll.value} 點` : "本回合結束";
      const st = [...state.log].reverse().find((e) => e.type === "status");
      sub.textContent = st ? st.text : "";
      hint = "移動已完成，按「下一位玩家」交棒。";
    } else if (phase === "game_over") {
      text.textContent = "遊戲結束";
      sub.textContent = "";
    }
    $("turn-hint").textContent = hint;
  }

  function meter(container, progress, preFrom, preTo) {
    container.innerHTML = "";
    for (let i = 0; i < S.cfg.energy_step; i++) {
      const s = document.createElement("i");
      s.className = "seg" + (i < progress ? " on" : (i >= preFrom && i < preTo ? " pre" : ""));
      container.appendChild(s);
    }
  }

  function renderItemPanel(state, cur) {
    const panel = $("item-panel");
    panel.hidden = state.phase !== "await_item";
    if (panel.hidden) return;
    const pd = state.pending;
    $("energy-now").textContent = cur.energy;
    $("energy-prog").textContent = cur.energy_progress;
    meter($("energy-meter"), cur.energy_progress, cur.energy_progress, Math.min(S.cfg.energy_step, cur.energy_progress + pd.raw));
    const pv = pd.energy_preview;
    $("energy-preview").textContent = `本次擲出 ${pd.raw} 點，計入後：進度 ${pv.progress}/${S.cfg.energy_step}`
      + (pv.gained ? `，能量 +${pv.gained}（共 ${pv.energy}）` : "") + "。選「反悔」時本次點數不計入。";
    const grid = $("item-grid");
    grid.innerHTML = "";
    S.cfg.items.forEach((it) => {
      const st = state.item_status[it.id];
      const b = document.createElement("button");
      b.type = "button";
      b.className = "item-btn" + (st.usable ? "" : " unusable");
      b.dataset.item = it.id;
      b.title = it.desc + (st.usable ? "" : `\n無法使用：${st.reason}`);
      b.appendChild(Sprites.img("items", it.id));
      const t = document.createElement("div");
      t.innerHTML = `<div class="nm">${it.name}</div><div class="meta">⚡${it.cost}　持有 ×${cur.items[it.id]}</div>`;
      b.appendChild(t);
      b.addEventListener("click", () => useItem(it.id));
      grid.appendChild(b);
    });
  }

  function renderPlayers(state) {
    const box = $("players-panel");
    box.innerHTML = "";
    state.players.forEach((p) => {
      const c = document.createElement("div");
      c.className = "pcard" + (p.id === state.current_player && state.phase !== "game_over" ? " active" : "");
      c.style.borderLeftColor = charColor(p.character);
      c.dataset.player = p.id;
      const av = Sprites.img("characters", p.character, "av");
      c.appendChild(av);
      const r1 = document.createElement("div");
      r1.className = "row1";
      r1.innerHTML = `<span>${p.name}・${charName(p.character)}</span><span class="pos">第 ${p.position} 格 / 第 ${p.layer} 層</span>`;
      const r2 = document.createElement("div");
      r2.className = "row2";
      const mm = document.createElement("span");
      mm.className = "mini-meter";
      for (let i = 0; i < S.cfg.energy_step; i++) { const s = document.createElement("i"); if (i < p.energy_progress) s.className = "on"; mm.appendChild(s); }
      r2.innerHTML = `<span>⚡能量 <b>${p.energy}</b></span>`;
      r2.appendChild(mm);
      r2.insertAdjacentHTML("beforeend", `<span class="muted">${p.energy_progress}/${S.cfg.energy_step}</span>`);
      if (p.next_roll_modifier) r2.insertAdjacentHTML("beforeend", `<span class="flag-mod">下次擲骰：富貴險中求</span>`);
      const rightCol = document.createElement("div");
      rightCol.appendChild(r1); rightCol.appendChild(r2);
      c.appendChild(rightCol);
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
  }

  function renderLog(state) {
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

  function renderBusy() {
    document.querySelectorAll("#btn-roll, #btn-next, #btn-skip, .item-btn").forEach((b) => b.classList.toggle("busy", S.busy));
    $("btn-roll").disabled = S.busy; $("btn-next").disabled = S.busy; $("btn-skip").disabled = S.busy;
  }

  function showVictory(state) {
    const w = state.players[state.winner];
    $("victory-castle").innerHTML = "";
    $("victory-castle").appendChild(Sprites.img("tiles", "castle"));
    const box = $("victory-winner");
    box.innerHTML = "";
    box.appendChild(Sprites.img("characters", w.character));
    box.append(`${playerLabel(w)} 抵達終點城堡！`);
    $("victory-title").textContent = "🏆 勝利！";
    $("victory-sub").textContent = `在第 ${state.round} 回合完成逃離。`;
    $("victory").hidden = false;
  }

  // ------------------------------------------------------------ 動作
  const BANNER_TYPES = { energy: "good", pickup: "gold", vine: "good", pipe: "good", barrier: "warn", blocked: "warn",
    item: "gold", modifier: "warn", barrier_clear: "warn", win: "gold" };

  function showBanners(events) {
    (events || []).filter((e) => BANNER_TYPES[e.type] && !(e.type === "item" && e.text.startsWith("✨"))).slice(0, 4)
      .forEach((e, i) => setTimeout(() => UI.banner(e.text, BANNER_TYPES[e.type]), i * 250));
  }

  let diceTimer = null;
  function startDice() {
    $("dice").classList.add("rolling");
    $("dice-text").textContent = "擲骰中…";
    $("dice-sub").textContent = "";
    diceTimer = setInterval(() => setDice(1 + Math.floor(Math.random() * 6)), 70);
  }
  function stopDice() { clearInterval(diceTimer); diceTimer = null; $("dice").classList.remove("rolling"); }

  async function act(path, extra, opts) {
    opts = opts || {};
    if (S.busy || !S.state) return false;
    S.busy = true;
    renderBusy();
    const before = S.state;
    let ok = false;
    try {
      if (opts.dice) startDice();
      const req = API.post(path, Object.assign({ game_id: before.game_id, version: before.version }, extra || {}));
      const [res] = await Promise.all([req, opts.dice ? sleep(650) : Promise.resolve()]);
      stopDice();
      if (opts.dice) {
        const rolls = res.events.filter((e) => e.type === "roll");
        if (rolls.length) setDice(rolls[rolls.length - 1].value);
      }
      S.state = res.state;
      await Promise.race([S.renderer.play(res.animation), sleep(7000)]);
      renderAll(res.state);
      showBanners(res.events);
      ok = true;
    } catch (e) {
      stopDice();
      UI.toast(e.message);
      if (e.code === "no_game") { sessionStorage.removeItem("escape_game_id"); show("start"); }
      else if (["stale", "bad_phase"].includes(e.code)) await refresh();
    } finally {
      S.busy = false;
      if (S.state) renderAll(S.state);
    }
    return ok;
  }

  async function refresh() {
    try {
      const res = await API.get("api/state?game_id=" + encodeURIComponent(S.state.game_id));
      S.state = res.state;
    } catch (e) { /* act 的 catch 會處理 */ }
  }

  async function useItem(id) {
    if (S.busy || !S.state || S.state.phase !== "await_item") return;
    const it = S.itemById[id];
    const st = S.state.item_status[id];
    if (!st.usable) { UI.toast(`無法使用「${it.name}」：${st.reason}`); return; }
    const cur = S.state.players[S.state.current_player];
    const extra = { item: id };
    if (it.needs === "direction") {
      const dir = await UI.choose({
        title: "慢走：選擇移動方向", body: "將取消本次擲骰的移動，改為只移動 1 格。",
        options: [
          { value: "forward", label: "前進 1 格", sub: `第 ${cur.position} 格 → 第 ${Math.min(40, cur.position + 1)} 格`, icon: Sprites.img("items", id) },
          { value: "back", label: "後退 1 格", sub: `第 ${cur.position} 格 → 第 ${Math.max(1, cur.position - 1)} 格`, icon: Sprites.img("items", id) },
        ],
      });
      if (!dir) return;
      extra.direction = dir;
    } else if (it.needs === "target") {
      const others = S.state.players.filter((p) => p.id !== cur.id);
      const t = await UI.choose({
        title: `${it.name}：選擇目標玩家`,
        body: id === "knockback" ? "指定的對手將立即後退 2 格。" : "將撤回本次移動，並與指定玩家交換位置。",
        options: others.map((p) => ({ value: p.id, label: playerLabel(p), sub: `目前在第 ${p.position} 格`, icon: Sprites.img("characters", p.character) })),
      });
      if (t === null) return;
      extra.target = t;
    } else {
      const ok = await UI.choose({
        title: `使用「${it.name}」？`, body: `${it.desc}（消耗 ${it.cost} 能量，道具使用後不可復原）`,
        options: [{ value: true, label: "確定使用", primary: true, icon: Sprites.img("items", id) }],
      });
      if (!ok) return;
    }
    await act("api/use_item", extra, { dice: id === "regret" });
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
      S.state = res.state;
      S.renderer.render(res.state, { snap: true });
      renderAll(res.state);
      UI.toast("遊戲已重新開始，位置、道具與能量均已恢復初始狀態。", "info");
    } catch (e) {
      UI.toast(e.message);
      if (e.code === "no_game") { sessionStorage.removeItem("escape_game_id"); show("start"); }
    }
  }

  function toMenu() {
    sessionStorage.removeItem("escape_game_id");
    $("victory").hidden = true;
    show("start");
  }

  // ------------------------------------------------------------ 初始化
  async function init() {
    UI.initModal();
    try {
      const [cfg] = await Promise.all([API.get("api/config"), Sprites.load()]);
      S.cfg = cfg;
    } catch (e) {
      UI.toast("載入失敗：" + e.message);
      return;
    }
    cfg_index();
    buildTitle();
    buildCountScreen();

    $("btn-start").addEventListener("click", () => show("count"));
    $("btn-rules").addEventListener("click", () => UI.showRules(S.cfg));
    $("btn-rules-game").addEventListener("click", () => UI.showRules(S.cfg));
    $("btn-count-back").addEventListener("click", () => show("start"));
    $("btn-chars-back").addEventListener("click", () => show("count"));
    $("btn-begin").addEventListener("click", beginGame);
    $("btn-roll").addEventListener("click", () => act("api/roll", {}, { dice: true }));
    $("btn-skip").addEventListener("click", () => act("api/skip_item"));
    $("btn-next").addEventListener("click", () => act("api/end_turn"));
    $("btn-restart").addEventListener("click", () => confirmThen("重新開始？", "目前的進度會消失，所有玩家的位置、道具與能量都會恢復初始狀態。", restart));
    $("btn-menu").addEventListener("click", () => confirmThen("回到主選單？", "目前的遊戲會結束。", toMenu));
    $("btn-again").addEventListener("click", restart);
    $("btn-victory-menu").addEventListener("click", toMenu);
    $("dbg-boost").addEventListener("click", () => act("api/debug/boost"));
    $("dbg-move").addEventListener("click", () => act("api/debug/move", { position: parseInt($("dbg-pos").value, 10) }));

    const gid = sessionStorage.getItem("escape_game_id");
    if (gid) {
      try {
        const res = await API.get("api/state?game_id=" + encodeURIComponent(gid));
        enterGame(res.state);
        return;
      } catch (e) { sessionStorage.removeItem("escape_game_id"); }
    }
    show("start");
  }

  function cfg_index() {
    S.cfg.characters.forEach((c) => { S.charById[c.id] = c; });
    S.cfg.items.forEach((i) => { S.itemById[i.id] = i; });
  }

  window.__escape = { S, act, useItem };   // 除錯／自動化測試用
  document.addEventListener("DOMContentLoaded", init);
})();
