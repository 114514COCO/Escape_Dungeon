/* 2D 像素棋盤渲染器（V1.2，16-bit 風格）。
 *
 * ── 渲染器介面（第二階段的 3D 版本需實作相同方法，遊戲邏輯與 API 完全不用改）──
 *   new Renderer(container, layout, {sprites, characters, colors})
 *   render(state, {snap})             依後端狀態畫出棋盤、棋子、道具、咚咚、草芽、紅門
 *   play(animationSteps)              播放後端回傳的 animation 清單（純視覺，狀態已結算）→ Promise
 *   setPreview(cell|null)             普通移動的落點預覽（脈衝閃爍方框）
 *   showPlacement(cell, onOk, onNo)   咚咚的放置預覽，並在該格旁顯示 ✔ ✘；hidePlacement()
 *   setTargets(playerIds, onPick)     「直接點選棋子」選目標模式；clearTargets()
 *   setCellTargets(cells, onPick, labels)  「直接點選格子」選格模式；clearCellTargets()
 *   camera / pieceWorld / cellWorld / elWorld / screenRect  鏡頭與座標換算（V1.4）
 *   onHeldClick(playerId, element)    點擊頭上的隱藏道具；onSproutClick(cell, element) 點擊地上的草
 *   destroy()
 *
 * layout 來自 /api/config：每格的 number / row / col / layer / kind，
 * 以及 ladders、pipes、vines。3D 版請由 row / col / layer 推算 x / y / z，
 * 格子編號、移動路線與傳送點位置不得改變。
 */
(function () {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const EASE = {
    out: (t) => 1 - Math.pow(1 - t, 3),
    inout: (t) => (t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    in: (t) => t * t,
    lin: (t) => t,
  };
  /** 以 requestAnimationFrame 補間 ms 毫秒；fn(eased, raw) */
  function tween(ms, fn, ease) {
    ease = ease || EASE.inout;
    return new Promise((res) => {
      const t0 = performance.now();
      function f(now) {
        const k = Math.min(1, (now - t0) / ms);
        fn(ease(k), k);
        if (k < 1) requestAnimationFrame(f); else res();
      }
      requestAnimationFrame(f);
    });
  }
  const BUBBLE = { red: "媽媽咪呀！", green: "哇啊啊啊！", pink: "救命！", yellow: "嗷！" };   // 掉進管道時的台詞（yellow 為高音）

  function el(tag, cls, parent) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (parent) parent.appendChild(e);
    return e;
  }
  const cq = (n) => n + "cqw";

  class BoardRenderer2D {
    constructor(container, layout, opts) {
      this.root = container;
      this.layout = layout;
      this.sprites = opts.sprites;
      this.characters = opts.characters;
      this.colors = opts.colors || {};
      this.cellCoord = {};
      layout.cells.forEach((c) => { this.cellCoord[c.number] = { row: c.row, col: c.col }; });
      this.ladderAt = {};
      (layout.ladders || []).forEach((l) => { this.ladderAt[l.from] = { row: l.row, col: l.col }; });
      this.pos = {};
      this.pieces = {};
      this.qEls = {};
      this.thwompEls = {};
      this.sproutEls = {};
      this.doorEls = {};
      this.activeId = null;
      this.onHeldClick = null;
      this.onSproutClick = null;
      this.camera = null;
      this.geo = { bx: 150, by: 60, unit: 10, groundFeet: 75.6 };   // #board 在世界中的位置（像素）；1cqw = 10px
      this.castleEl = opts.castle || null;
      this.build();
    }

    // ---------------- 靜態棋盤 ----------------
    build() {
      const root = this.root;
      root.innerHTML = "";
      this.buildCastle();
      const L = this.layout;
      const byRC = {};
      L.cells.forEach((c) => { byRC[c.row + "," + c.col] = c; });

      const grid = el("div", "grid", root);
      for (let r = 0; r < L.rows; r++) {
        for (let c = 0; c < L.cols; c++) {
          const cell = byRC[r + "," + c];
          if (!cell) { el("div", "tile gap", grid); continue; }
          const t = el("div", "tile cell", grid);
          t.dataset.row = r; t.dataset.col = c; t.dataset.cell = cell.number;
          t.classList.add(cell.kind === "start" ? "v-start" : cell.kind === "goal" ? "v-goal" : (cell.number % 2 ? "v-b" : "v-a"));
          t.classList.add("kind-" + cell.kind);
        }
      }
      this.buildLinks();

      const labels = el("div", "labels", root);
      L.cells.forEach((cell) => {
        const x = cell.col * 10, y = cell.row * 10;
        const n = el("div", "lbl-num", labels);
        n.textContent = cell.number;
        n.style.left = cq(x); n.style.top = cq(y);
        const chipText = {
          pipe_in: `管道→${cell.link}`, pipe_out: `管道出口`,
          vine_in: `藤蔓→${cell.link}`, vine_out: `藤蔓出口`,
        }[cell.kind];
        if (chipText) {
          const chip = el("div", "lbl-chip " + (cell.kind.startsWith("vine") ? "vine " : "") + (cell.kind.endsWith("out") ? "out" : "in"), labels);
          chip.style.left = cq(x); chip.style.top = cq(y + 7.5);
          el("span", "", chip).textContent = chipText;
        }
        if (cell.kind === "start") {
          const f = this.sprites.img("tiles", "flag", "lbl-sprite");
          f.style.left = cq(x + 1.4); f.style.top = cq(y + 1.4);
          labels.appendChild(f);
          const t = el("div", "lbl-start", labels);
          t.textContent = "起點"; t.style.left = cq(x); t.style.top = cq(y + 7.5);
        }
        if (cell.kind === "goal") {
          const c = this.sprites.img("tiles", "castle", "lbl-sprite");
          c.style.width = cq(7.4); c.style.height = cq(7.4);
          c.style.left = cq(x + 1.3); c.style.top = cq(y + 0.9);
          labels.appendChild(c);
          const t = el("div", "lbl-goal", labels);
          t.textContent = "終點城堡"; t.style.left = cq(x); t.style.top = cq(y + 8.1);
        }
      });

      this.tokens = el("div", "tokens", root);
      this.fx = el("div", "fx", root);
    }

    /** 黑暗城堡內部：石牆、石柱、拱窗與月光、火把、鎖鏈、旗幟、地板（座標為世界像素，隨鏡頭移動）。 */
    buildCastle() {
      const c = this.castleEl;
      if (!c) return;
      c.innerHTML = "";
      const add = (cls, style, parent) => { const d = el("div", cls, parent || c); Object.assign(d.style, style); return d; };
      const far = add("layer layer-far", {}), mid = add("layer layer-mid", {});    // 視差層：遠景、中景
      add("wall-fill", {}, far);
      add("floor", {});                                                            // 地板與棋盤同速
      const sp = this.sprites;
      const FLOOR_Y = 810;
      [-330, 70, 560, 1050, 1440].forEach((x) => {                       // 石柱（中景；柱腳延伸到地板下方，錯位時不會懸空）
        const top = -260, h = FLOOR_Y + 160 - top;
        const pil = add("bg-pillar", { left: x + "px", top: top + "px", height: h + "px" }, mid);
        const cap = sp.img("bg", "pillar_cap", "cap"); cap.style.top = "0px"; pil.appendChild(cap);
        const shaft = el("div", "shaft", pil); shaft.style.top = "32px"; shaft.style.height = (h - 32) + "px";
        [[-60, 300], [-60, 620]].forEach(([dx, y]) => {                  // 柱旁火把
          add("bg-torch", { left: (x + 16 + dx + 60) + "px", top: y + "px" }, mid);
        });
      });
      [[300, 40], [760, 40], [-140, 100], [1280, 100]].forEach(([x, y]) => {   // 拱窗與月光（遠景）
        add("bg-window-beam", { left: (x - 35) + "px", top: (y + 150) + "px" }, far);
        const w = sp.img("bg", "window", "bg-window"); w.style.left = x + "px"; w.style.top = y + "px"; far.appendChild(w);
      });
      [180, 620, 1010].forEach((x, i) => add("bg-chain", { left: x + "px", top: "-500px", height: (480 + i * 70) + "px" }, far));
      [[10, -130], [1120, -140], [520, -150]].forEach(([x, y]) => {       // 旗幟（遠景）
        const b = sp.img("bg", "banner", "bg-banner"); b.style.left = x + "px"; b.style.top = y + "px"; far.appendChild(b);
      });
      this.parallaxLayers = [{ el: far, k: 0.55 }, { el: mid, k: 0.8 }];
      if (this.camera) this.camera.setParallax(this.parallaxLayers);
    }

    buildLinks() {
      const L = this.layout;
      const links = el("div", "links", this.root);
      const cx = (n) => this.cellCoord[n].col * 10 + 5;
      const ry = (n) => this.cellCoord[n].row * 10;

      (L.ladders || []).forEach((l) => {
        const d = el("div", "ladder", links);
        d.dataset.from = l.from; d.dataset.to = l.to;
        d.style.left = cq(l.col * 10 + 1); d.style.top = cq(l.row * 10 - 1);
        d.appendChild(this.sprites.img("tiles", "ladder"));
        d.appendChild(this.sprites.img("tiles", "arrow_up", "ladder-arrow"));
        d.title = `梯子：第 ${l.from} 格 → 第 ${l.to} 格（往上，不算格數）`;
      });
      L.vines.forEach((v) => {
        const x = cx(v.from) - 2, top = ry(v.to) + 3.6, bottom = ry(v.from) + 8.4;
        const body = el("div", "vine-body", links);
        body.style.left = cq(x); body.style.top = cq(top + 3); body.style.height = cq(bottom - top - 3);
        const bud = this.sprites.img("tiles", "vine_top", "vine-top");
        bud.style.left = cq(x); bud.style.top = cq(top - 0.4);
        links.appendChild(bud);
      });
      L.pipes.forEach((p) => {
        const x = cx(p.from) - 3, y1 = ry(p.from) + 4.5, y2 = ry(p.to) + 4.5;
        const body = el("div", "pipe-body", links);
        body.style.left = cq(x); body.style.top = cq(y1 + 3); body.style.height = cq(y2 - y1 - 2.5);
        [y1, y2].forEach((y) => {
          const cap = this.sprites.img("tiles", "pipe_cap", "pipe-cap");
          cap.style.left = cq(x - 1); cap.style.top = cq(y);
          links.appendChild(cap);
        });
      });
    }

    // ---------------- 座標工具 ----------------
    feet(coord) { return { x: coord.col * 10 + 5, y: coord.row * 10 + 8.6 }; }       // 腳底（cqw）
    px() { return this.root.clientWidth / 100; }                                        // 1cqw 對應的像素

    // ---------------- 渲染狀態 ----------------
    render(state, opts) {
      opts = opts || {};
      this.activeId = state.phase === "game_over" ? null : state.current_player;
      state.players.forEach((p) => {
        if (!this.pieces[p.id]) this.createPiece(p);
        this.pos[p.id] = Object.assign({}, this.cellCoord[p.position]);
        const d = this.pieces[p.id];
        d.classList.toggle("lying", p.stun > 0);
        this.syncHeld(p, d);
        this.setPose(p.id, "stand");
      });
      Object.keys(this.pieces).forEach((id) => {
        if (!state.players.some((p) => String(p.id) === String(id))) {
          this.pieces[id].remove(); delete this.pieces[id]; delete this.pos[id];
        }
      });
      this.renderTokens(state, opts);
      this.layoutPieces(opts.snap);
    }

    createPiece(p) {
      const d = el("div", "piece", this.tokens);
      d.dataset.player = p.id;
      const sp = el("div", "sprite", d);
      sp.appendChild(this.sprites.img("characters", p.character));
      const tag = el("div", "tag", d);
      tag.textContent = "P" + (p.id + 1);
      tag.style.background = this.colors[p.character] || "#555";
      tag.style.color = p.character === "yellow" ? "#231815" : "#fff";
      tag.style.textShadow = p.character === "yellow" ? "none" : "";
      this.pieces[p.id] = d;
    }

    /** pose：'stand' 站姿；'0'／'1' 攀爬（背面）；'w0'／'w1' 側面走路（朝右；flip 時鏡像＝朝左）。 */
    setPose(pid, pose, flip) {
      const d = this.pieces[pid];
      if (!d) return;
      const img = d.querySelector(".sprite img");
      const ch = this.characters[pid];
      let want;
      if (pose === "stand") want = this.sprites.url("characters", ch);
      else if (pose[0] === "w") want = this.sprites.url("walk", `${ch}_${pose[1]}`);
      else want = this.sprites.url("climb", `${ch}_${pose}`);
      if (img.src !== want) img.src = want;
      img.classList.toggle("flip", !!flip);
    }

    /** 頭上舉著的隱藏道具（滑鼠停上去會顯示用途與使用／丟棄）。 */
    syncHeld(p, d) {
      let h = d.querySelector(".held");
      if (!p.held) { if (h && !h._leaving) h.remove(); return; }
      if (h && h.dataset.item === p.held) return;
      if (h) h.remove();
      h = el("div", "held", d);
      h.dataset.item = p.held;
      h.appendChild(this.sprites.img("hidden", p.held));
      h.addEventListener("click", (e) => { e.stopPropagation(); if (this.onHeldClick) this.onHeldClick(p.id, h); });
    }

    renderTokens(state, opts) {
      // ？方塊：位於格子正中央
      const want = new Set(state.item_cells);
      Object.keys(this.qEls).forEach((n) => { if (!want.has(+n)) { this.qEls[n].remove(); delete this.qEls[n]; } });
      state.item_cells.forEach((n) => {
        if (this.qEls[n]) return;
        const c = this.cellCoord[n];
        const t = el("div", "token qblock", this.tokens);
        t.dataset.cell = n;
        t.title = `第 ${n} 格：道具方塊`;
        t.appendChild(this.sprites.img("tiles", "qblock"));
        t.style.left = cq(c.col * 10 + 5); t.style.top = cq(c.row * 10 + 5);
        this.qEls[n] = t;
      });
      // 咚咚
      const wantB = new Set(state.barriers.map((b) => b.cell));
      Object.keys(this.thwompEls).forEach((n) => { if (!wantB.has(+n)) this.riseThwomp(+n, opts && opts.snap); });
      state.barriers.forEach((b) => { if (!this.thwompEls[b.cell]) this.makeThwomp(b.cell, b.owner, false); });
      // 草芽（已現身的隱藏道具）
      const wantS = new Set(state.hidden_revealed || []);
      Object.keys(this.sproutEls).forEach((n) => { if (!wantS.has(+n)) { this.sproutEls[n].remove(); delete this.sproutEls[n]; } });
      wantS.forEach((n) => { if (!this.sproutEls[n]) this.makeSprout(n, false); });
      // 傳送門（每位玩家一扇，顏色＝擁有者的角色顏色）
      const doors = new Map((state.portals || []).map((d) => [d.cell, d.owner]));
      Object.keys(this.doorEls).forEach((n) => {
        const el0 = this.doorEls[n];
        if (!doors.has(+n) || String(doors.get(+n)) !== el0.dataset.owner) {
          delete this.doorEls[n];
          if (opts && opts.snap) el0.remove(); else { el0.classList.add("fade"); setTimeout(() => el0.remove(), 700); }
        }
      });
      doors.forEach((owner, n) => { if (!this.doorEls[n]) this.makeDoor(n, owner, false); });
    }

    makeSprout(cell, pop) {
      const c = this.cellCoord[cell];
      const t = el("div", "token sprout" + (pop ? " pop" : ""), this.tokens);
      t.dataset.cell = cell;
      t.title = "地下好像埋著什麼（輪到停在這裡的玩家時，可花 1 能量拔起）";
      t.appendChild(this.sprites.img("fx", "sprout"));
      t.style.left = cq(c.col * 10 + 5); t.style.top = cq(c.row * 10 + 9.2);
      t.addEventListener("click", (e) => { e.stopPropagation(); if (this.onSproutClick) this.onSproutClick(+cell, t); });
      this.sproutEls[cell] = t;
      return t;
    }

    makeDoor(cell, owner, pop) {
      const c = this.cellCoord[cell];
      const t = el("div", "token door" + (pop ? " pop" : ""), this.tokens);
      t.dataset.cell = cell;
      t.dataset.owner = owner;
      const ch = this.characters[owner];
      t.dataset.color = ch;
      t.title = `玩家${owner + 1} 的門：只有本人抵達才能使用（可以選別人的門當出口）`;
      t.appendChild(this.sprites.img("fx", "door_" + ch));
      t.style.left = cq(c.col * 10 + 5); t.style.top = cq(c.row * 10 + 9.6);
      this.doorEls[cell] = t;
      return t;
    }

    makeThwomp(cell, owner, drop) {
      const c = this.cellCoord[cell];
      const t = el("div", "token thwomp" + (drop ? " drop" : ""), this.tokens);
      t.dataset.cell = cell;
      t.title = `第 ${cell} 格：咚咚（大笨石，玩家${owner + 1} 放置）`;
      t.appendChild(this.sprites.img("tiles", "thwomp"));
      t.style.left = cq(c.col * 10 + 5); t.style.top = cq(c.row * 10 + 5);
      t.style.setProperty("--fall", cq(c.row * 10 + 10));
      this.thwompEls[cell] = t;
      return t;
    }

    riseThwomp(cell, instant) {
      const t = this.thwompEls[cell];
      if (!t) return;
      delete this.thwompEls[cell];
      if (instant) { t.remove(); return; }
      t.classList.remove("drop");
      t.classList.add("rise");               // 緩慢上升到地圖外
      setTimeout(() => t.remove(), 2400);
    }

    layoutPieces(snap) {
      const groups = {};
      Object.keys(this.pos).forEach((id) => {
        const p = this.pos[id];
        (groups[p.row + "," + p.col] = groups[p.row + "," + p.col] || []).push(id);
      });
      const OFFS = {
        1: [[0, 0]],
        2: [[-2.4, 0], [2.4, 0]],
        3: [[-2.8, -1.2], [2.8, -1.2], [0, 1.1]],
        4: [[-2.8, -1.6], [2.8, -1.6], [-2.8, 1.2], [2.8, 1.2]],
      };
      Object.values(groups).forEach((ids) => {
        ids.sort((a, b) => a - b);
        const offs = OFFS[Math.min(ids.length, 4)];
        ids.forEach((id, i) => {
          const d = this.pieces[id];
          const p = this.pos[id];
          if (snap) d.style.transition = "none";
          d.style.left = cq(p.col * 10 + 5 + offs[i][0]);
          d.style.top = cq(p.row * 10 + 8.6 + offs[i][1]);
          d.classList.toggle("active", String(id) === String(this.activeId));
          d.classList.toggle("crowd", ids.length > 2);
          if (snap) { void d.offsetWidth; d.style.transition = ""; }
        });
      });
    }

    // ---------------- 預覽 / 放置 / 選目標 ----------------
    setPreview(cell) {
      if (this.previewEl) { this.previewEl.remove(); this.previewEl = null; }
      if (!cell) return;
      const c = this.cellCoord[cell];
      const p = el("div", "cell-preview", this.tokens);
      p.dataset.cell = cell;
      p.title = `預計移動到第 ${cell} 格`;
      p.style.left = cq(c.col * 10); p.style.top = cq(c.row * 10);
      this.previewEl = p;
    }

    showPlacement(cell, onOk, onNo) {
      this.hidePlacement();
      const c = this.cellCoord[cell];
      const wrap = el("div", "placement", this.tokens);
      wrap.dataset.cell = cell;
      const ghost = el("div", "token thwomp ghost", wrap);
      ghost.appendChild(this.sprites.img("tiles", "thwomp"));
      ghost.style.left = cq(c.col * 10 + 5); ghost.style.top = cq(c.row * 10 + 5);
      const x0 = c.col * 10 + 0.9;                           // ✔ ✘ 顯示在預覽格的正上方（不會遮到旁邊的角色）
      const mk = (name, act, handler, title) => {
        const b = el("button", "pl-btn " + act, wrap);
        b.type = "button"; b.title = title; b.dataset.act = act;
        b.appendChild(this.sprites.img("tiles", name));
        b.style.top = cq(c.row * 10 - 4.6);
        b.addEventListener("click", (e) => { e.stopPropagation(); handler(); });
        return b;
      };
      mk("btn_ok", "ok", onOk, "確定放置").style.left = cq(x0);
      mk("btn_no", "no", onNo, "取消").style.left = cq(x0 + 4.3);
      this.placementEl = wrap;
    }

    hidePlacement() {
      if (this.placementEl) { this.placementEl.remove(); this.placementEl = null; }
    }

    setTargets(ids, onPick) {
      this.clearTargets();
      this.root.classList.add("targeting");
      ids.forEach((id) => {
        const d = this.pieces[id];
        if (!d) return;
        d.classList.add("targetable");
        d._pick = (e) => { e.stopPropagation(); onPick(id); };
        d.addEventListener("click", d._pick);
      });
    }

    clearTargets() {
      Object.values(this.pieces).forEach((d) => {
        d.classList.remove("targetable");
        if (d._pick) { d.removeEventListener("click", d._pick); d._pick = null; }
      });
      if (!this.cellTargetEls || !this.cellTargetEls.length) this.root.classList.remove("targeting");
    }

    setCellTargets(cells, onPick, labels) {
      this.clearCellTargets();
      this.root.classList.add("targeting");
      this.cellTargetEls = cells.map((n) => {
        const c = this.cellCoord[n];
        const t = el("div", "cell-target", this.tokens);
        t.dataset.cell = n;
        t.style.left = cq(c.col * 10); t.style.top = cq(c.row * 10);
        t.title = `第 ${n} 格`;
        if (labels && labels[n]) { const lb = el("span", "tgt-label", t); lb.textContent = labels[n]; }
        t.addEventListener("click", (e) => { e.stopPropagation(); onPick(n); });
        return t;
      });
    }

    clearCellTargets() {
      (this.cellTargetEls || []).forEach((t) => t.remove());
      this.cellTargetEls = [];
      if (!Object.values(this.pieces).some((d) => d.classList.contains("targetable"))) this.root.classList.remove("targeting");
    }

    // ---------------- 座標換算（鏡頭用） ----------------
    pieceWorld(pid) {
      const d = this.pieces[pid];
      if (!d) return { x: 595, y: 440 };
      const cs = getComputedStyle(d);
      return { x: this.geo.bx + parseFloat(cs.left), y: this.geo.by + parseFloat(cs.top) - 34 };
    }
    cellWorld(cell) {
      const c = this.cellCoord[cell];
      return { x: this.geo.bx + (c.col * 10 + 5) * this.geo.unit, y: this.geo.by + (c.row * 10 + 5) * this.geo.unit };
    }
    elWorld(e) {
      const cs = getComputedStyle(e);
      return { x: this.geo.bx + parseFloat(cs.left), y: this.geo.by + parseFloat(cs.top) };
    }
    /** 角色在螢幕上的矩形（螢幕層介面用）。 */
    screenRect(pid) {
      const d = this.pieces[pid];
      if (!d) return null;
      return this._noHop(d, d.querySelector(".sprite").getBoundingClientRect());
    }
    /** 扣掉角色待機彈跳（hop）造成的垂直位移：骰子、能量條等螢幕介面不跟著上下跳。 */
    _noHop(d, r) {
      const off = (parseFloat(getComputedStyle(d).marginTop) || 0) * ((this.camera && this.camera.zoom) || 1);
      return { left: r.left, right: r.right, width: r.width, height: r.height, top: r.top - off, bottom: r.bottom - off };
    }
    heldRect(pid) {
      const d = this.pieces[pid];
      const h = d && d.querySelector(".held");
      return h ? this._noHop(d, h.getBoundingClientRect()) : null;
    }
    camFollow(pid) { this.camInfo = { mode: "follow", pid }; if (this.camera) this.camera.follow(() => this.pieceWorld(pid)); }
    camFocusCell(cell) { this.camInfo = { mode: "focus", cell }; if (this.camera) this.camera.focus(() => this.cellWorld(cell)); }
    camFocusEl(e) { this.camInfo = { mode: "focus", el: true }; if (this.camera) this.camera.focus(() => this.elWorld(e)); }
    camFocusPlayer(pid, dy) { this.camInfo = { mode: "focus", pid, dice: true }; if (this.camera) this.camera.focus(() => { const p = this.pieceWorld(pid); return { x: p.x, y: p.y + (dy || 0) }; }); }
    camWide() { this.camInfo = { mode: "wide" }; if (this.camera) this.camera.wide(); }

    // ---------------- 特效 ----------------
    fxDust(x, y, opts) {
      opts = opts || {};
      const n = opts.n || 9, spread = (opts.spread || 4.5) * this.px();
      const colors = opts.colors || ["#e8d8b8", "#cdb890", "#b8a078", "#f4ead0"];
      for (let i = 0; i < n; i++) {
        const p = el("div", "fx-p", this.fx);
        const s = (0.7 + Math.random() * 1.2) * this.px();
        p.style.width = p.style.height = s + "px";
        p.style.left = cq(x); p.style.top = cq(y);
        p.style.background = colors[i % colors.length];
        const dx = (Math.random() * 2 - 1) * spread, dy = -(Math.random() * 0.9 + 0.2) * spread * 0.9;
        p.animate([{ transform: "translate(0,0) scale(1)", opacity: 1 },
          { transform: `translate(${dx}px,${dy}px) scale(.3)`, opacity: 0 }],
        { duration: 420 + Math.random() * 380, easing: "cubic-bezier(.2,.7,.4,1)" }).onfinish = () => p.remove();
      }
    }

    /** 咚咚落地：地面噴濺（碎石＋沖擊波＋沙塵）。 */
    fxSplash(x, y) {
      const px = this.px();
      const colors = ["#8a91a0", "#b4bac6", "#6a7080", "#d0b890", "#8a6a40"];
      for (let i = 0; i < 16; i++) {
        const p = el("div", "fx-p", this.fx);
        const s = (0.6 + Math.random() * 1.2) * px;
        p.style.width = p.style.height = s + "px";
        p.style.left = cq(x); p.style.top = cq(y);
        p.style.background = colors[i % colors.length];
        const dir = i % 2 ? 1 : -1;
        const dx = dir * (1.2 + Math.random() * 5.5) * px, up = (3 + Math.random() * 5) * px;
        p.animate([{ transform: "translate(0,0)", opacity: 1 },
          { transform: `translate(${dx * 0.55}px,${-up}px)`, opacity: 1, offset: 0.45 },
          { transform: `translate(${dx}px,${1.2 * px}px)`, opacity: 0 }],
        { duration: 650 + Math.random() * 300, easing: "ease-out" }).onfinish = () => p.remove();
      }
      for (let k = 0; k < 2; k++) {
        const r = el("div", "fx-ring", this.fx);
        r.style.left = cq(x); r.style.top = cq(y);
        r.animate([{ transform: "translate(-50%,-50%) scale(.3)", opacity: .9 }, { transform: `translate(-50%,-50%) scale(${3 + k})`, opacity: 0 }],
          { duration: 520 + k * 160, delay: k * 90, easing: "ease-out", fill: "backwards" }).onfinish = () => r.remove();
      }
      this.fxDust(x, y, { n: 10, spread: 7 });
    }

    fxStar(x, y, text) {
      const s = el("div", "fx-star", this.fx);
      s.textContent = text || "✦";
      s.style.left = cq(x); s.style.top = cq(y);
      s.animate([{ transform: "translate(-50%,-50%) scale(.3) rotate(-20deg)", opacity: 1 },
        { transform: "translate(-50%,-50%) scale(1.3) rotate(8deg)", opacity: 1, offset: 0.4 },
        { transform: "translate(-50%,-50%) scale(1.6)", opacity: 0 }], { duration: 650 }).onfinish = () => s.remove();
    }

    shake(kind) {
      const target = kind === "big" ? document.getElementById("app") : this.root;
      const cls = kind === "big" ? "bigshake" : (kind === "small" ? "shake-small" : "shake");
      target.classList.remove(cls);
      void target.offsetWidth;
      target.classList.add(cls);
      setTimeout(() => target.classList.remove(cls), kind === "big" ? 750 : 400);
    }

    flash() {
      const f = document.createElement("div");
      f.className = "screen-flash";
      document.body.appendChild(f);
      setTimeout(() => f.remove(), 800);
    }

    /** 對話泡泡：放在特效層並每幀跟隨棋子。回傳 {remove()}。 */
    bubble(d, text, shriek) {
      const b = el("div", "bubble" + (shriek ? " shriek" : ""), this.fx);
      b.textContent = text;
      let alive = true;
      const follow = () => {
        if (!alive) return;
        const r = d.getBoundingClientRect(), root = this.root.getBoundingClientRect();
        const sc = this.root.clientWidth / root.width;
        b.style.left = ((r.left + r.width / 2 - root.left) * sc) + "px";
        b.style.top = ((r.top - root.top) * sc - 3 * this.px()) + "px";
        requestAnimationFrame(follow);
      };
      follow();
      return { remove: () => { alive = false; b.remove(); }, el: b };
    }

    hop(d, ms, h) {
      const s = d.querySelector(".sprite");
      if (!s || d.classList.contains("lying")) return;
      const up = (h || 2.2) * this.px();
      s.animate([{ transform: "translateY(0) scaleY(1)" }, { transform: `translateY(${-up}px) scaleY(1.06)`, offset: 0.5 },
        { transform: "translateY(0) scaleY(.92)", offset: 0.92 }, { transform: "translateY(0) scaleY(1)" }],
      { duration: ms, easing: "ease-out" });
    }

    // ---------------- 動畫（純視覺；狀態已由後端結算） ----------------
    cellPath(from, to) {
      const path = [];
      const dir = to > from ? 1 : -1;
      for (let n = from; n !== to; n += dir) {
        const lo = Math.min(n, n + dir);
        if (lo % 10 === 0 && this.ladderAt[lo]) {           // 經過梯子：爬梯子（上下都用攀爬動作）
          path.push(Object.assign({ climb: true }, this.ladderAt[lo]));
          path.push(Object.assign({ climb: true }, this.cellCoord[n + dir]));
        } else path.push(Object.assign({ climb: false }, this.cellCoord[n + dir]));
      }
      return path;
    }

    /** 播放後端回傳的動畫步驟（純視覺）。ctx.actor＝本回合行動的玩家（鏡頭切走後要切回來）。 */
    async play(steps, ctx) {
      ctx = ctx || {};
      this.actor = ctx.actor;
      for (const s of steps || []) {
        try {
          if (s.type === "move") await this.playMove(s);
          else if (s.type === "swap") await this.playSwap(s);
          else if (s.type === "lakitu_carry") await this.playCarry(s);
          else if (s.type === "barrier") await this.playBarrier(s);
          else if (s.type === "pickup") { this.camFollow(this.actor); await sleep(180); }
          else if (s.type === "reveal") await this.playReveal(s);
          else if (s.type === "pull") await this.playPull(s);
          else if (s.type === "discard") await this.playDiscard(s);
          else if (s.type === "pow") await this.playPow(s);
          else if (s.type === "potion") await this.playPotion(s);
          else if (s.type === "radish") await this.playRadish(s);
          else if (s.type === "portal") await this.playPortal(s);
          else if (s.type === "wake") await this.playWake(s);
          else if (s.type === "stay_down") await this.playStayDown(s);
          else if (s.type === "door_remove") await this.playDoorRemove(s);
        } catch (e) { /* 動畫失敗不得影響遊戲 */ }
      }
    }

    async walkPath(pid, path, dt) {
      const d = this.pieces[pid];
      d.classList.add("moving");
      let prev = Object.assign({}, this.pos[pid]);
      let f = 0, g = 0;
      for (const node of path) {
        const dx = node.col - prev.col;
        this.pos[pid] = { row: node.row, col: node.col };
        if (node.climb) {                                    // 爬梯子：垂直移動 + 攀爬動作（手腳輪流）
          this.setPose(pid, String(f++ % 2));
          this.layoutPieces();
          await sleep(dt * 1.7);
        } else {
          this.setPose(pid, "w" + (g++ % 2), dx < 0);        // 左右走路：朝移動方向，向左＝鏡像
          this.layoutPieces();
          this.hop(d, dt);                                   // 一格一格跳
          await sleep(dt);
        }
        prev = node;
      }
      this.setPose(pid, "stand");
      d.classList.remove("moving");
    }

    async playMove(s) {
      const d = this.pieces[s.player];
      if (!d) return;
      const ch = this.characters[s.player];
      this.camFollow(s.player);
      if (s.kind === "vine") return this.playVine(s, d);
      if (s.kind === "pipe") return this.playPipe(s, d, ch);
      if (s.kind === "return") return this.playReturn(s, d, ch);
      const path = this.cellPath(s.from, s.to);
      if (s.kind === "knockback") {                          // 被擊退：鏡頭切到被擊退者，沙塵揚起 + 輕微晃動，之後切回行動者
        const a = this.feet(this.cellCoord[s.from]);
        this.fxDust(a.x, a.y - 0.4, { n: 12, spread: 5 });
        this.shake("small");
        await this.walkPath(s.player, path, 130);
        const b = this.feet(this.cellCoord[s.to]);
        this.fxDust(b.x, b.y - 0.4, { n: 6, spread: 3 });
        await sleep(250);
        if (this.actor != null && this.actor !== s.player) { this.camFollow(this.actor); await sleep(250); }
      } else {
        await this.walkPath(s.player, path, path.length > 6 ? 170 : 230);
      }
    }

    async playVine(s, d) {
      const pid = s.player;
      d.classList.add("moving", "vineclimb");
      this.pos[pid] = Object.assign({}, this.cellCoord[s.to]);
      this.layoutPieces();
      let f = 0;
      const timer = setInterval(() => this.setPose(pid, String(f++ % 2)), 140);   // 攀爬動作
      await sleep(1580);
      clearInterval(timer);
      d.classList.remove("vineclimb");
      this.setPose(pid, "stand");
      d.classList.remove("moving");
      this.hop(d, 260, 1.6);
      await sleep(220);
    }

    async playPipe(s, d, ch) {
      const pid = s.player;
      d.classList.add("moving");
      const b = this.bubble(d, BUBBLE[ch] || "哇！", ch === "yellow");
      this.hop(d, 260, 2.6);
      await sleep(260);
      d.classList.add("shrunk", "falling");                  // 掉進管道，旋轉墜落
      d.style.transition = "top 1s cubic-bezier(.5,0,1,.55), left .1s";
      this.pos[pid] = Object.assign({}, this.cellCoord[s.to]);
      this.layoutPieces();
      await sleep(1050);
      d.classList.remove("falling", "shrunk");
      d.style.transition = "";
      const a = this.feet(this.cellCoord[s.to]);
      this.fxDust(a.x, a.y - 0.4, { n: 10, spread: 4.5 });
      d.querySelector(".sprite").animate([{ transform: "scaleY(.6)" }, { transform: "scaleY(1)" }], { duration: 260, easing: "ease-out" });
      d.classList.remove("moving");
      await sleep(420);
      b.remove();
    }

    /** 走過頭：從終點方塊的最左側走出去，掉下去摔在地上，再跳回起點（之後繼續走剩下的格數）。 */
    async playReturn(s, d, ch) {
      const pid = s.player;
      d.classList.add("moving");
      const sprite = d.querySelector(".sprite");
      const b = this.bubble(d, "走過頭啦！", false);
      const from = this.feet(this.cellCoord[s.from]);
      // 1. 朝左走出方塊邊緣
      let w = 0;
      const walker = setInterval(() => this.setPose(pid, "w" + (w++ % 2), true), 110);
      d.style.transition = "left .62s linear, top .1s";
      d.style.left = cq(-4.2);
      await sleep(660);
      clearInterval(walker);
      // 2. 墜落（從地圖最左側掉下去）
      this.setPose(pid, "stand");
      d.classList.add("falling");
      d.style.transition = "left .5s ease-out, top 1.05s cubic-bezier(.5,0,1,.6)";
      d.style.left = cq(-6.6);
      d.style.top = cq(this.geo.groundFeet);
      await sleep(1080);
      // 3. 摔在地上
      d.classList.remove("falling");
      d.style.transition = "none";
      sprite.animate([{ transform: "scaleY(.5) scaleX(1.3)" }, { transform: "scaleY(1)" }], { duration: 320, easing: "ease-out" });
      this.fxDust(-6.6, this.geo.groundFeet - 0.4, { n: 16, spread: 7 });
      this.shake("small");
      d.classList.add("lying");
      await sleep(950);
      d.classList.remove("lying");
      b.remove();
      // 4. 爬起來，跳回起點方塊
      const to = this.feet(this.cellCoord[s.to]);
      const x0 = -6.6, y0 = this.geo.groundFeet;
      this.fxStar(x0, y0 - 5, "!");
      await tween(720, (k) => {
        d.style.left = cq(x0 + (to.x - x0) * k);
        d.style.top = cq(y0 + (to.y - y0) * k - Math.sin(k * Math.PI) * 9);
      }, EASE.inout);
      this.pos[pid] = Object.assign({}, this.cellCoord[s.to]);
      d.style.transition = "";
      this.layoutPieces();
      this.fxDust(to.x, to.y - 0.4, { n: 7, spread: 3 });
      d.classList.remove("moving");
      await sleep(200);
    }

    async playBarrier(s) {
      const owner = s.owner != null ? s.owner : 0;
      if (this.thwompEls[s.cell]) return;
      this.camFocusCell(s.cell);                             // 鏡頭鎖定咚咚的目標格
      await sleep(350);
      this.makeThwomp(s.cell, owner, true);                  // 從地圖外正上方高速砸下
      await sleep(290);
      const c = this.cellCoord[s.cell];
      this.fxSplash(c.col * 10 + 5, c.row * 10 + 8.4);       // 地面噴濺
      this.shake("shake");
      (s.smash || []).forEach((w) => this.smashThing(s.cell, w));
      await sleep(620);
      this.camFollow(this.actor);
    }

    /** 咚咚砸爛底下的？方塊、草或門：壓扁、碎片四散後消失。 */
    smashThing(cell, what) {
      const map = what === "qblock" ? this.qEls : (what === "sprout" ? this.sproutEls : this.doorEls);
      const t = map[cell];
      const c = this.cellCoord[cell];
      const cx = c.col * 10 + 5, cy = c.row * 10 + 6;
      const colors = what === "qblock" ? ["#f6b81c", "#ffd24a", "#a8680a", "#fff0a0"]
        : what === "sprout" ? ["#38c85a", "#1a7a34", "#9cf28a", "#7d4c24"] : ["#e02a1c", "#a8601c", "#6a3410", "#ffd24a"];
      this.fxDust(cx, cy, { n: 16, spread: 6, colors });
      if (!t) return;
      delete map[cell];
      const base = what === "qblock" ? "translate(-50%, -50%)" : "translate(-50%, -100%)";
      t.style.animation = "none";
      t.animate([{ transform: `${base} scale(1, 1)`, opacity: 1 },
        { transform: `${base} scale(1.5, .12)`, opacity: 1, offset: 0.35 },
        { transform: `${base} scale(1.9, .05)`, opacity: 0 }], { duration: 520, easing: "ease-out", fill: "forwards" })
        .onfinish = () => t.remove();
    }

    async playReveal(s) {
      this.camFollow(s.player);
      const c = this.cellCoord[s.cell];
      if (!this.sproutEls[s.cell]) this.makeSprout(s.cell, true);
      this.fxDust(c.col * 10 + 5, c.row * 10 + 9, { n: 8, spread: 3.5 });
      await sleep(620);
    }

    async playPull(s) {
      this.camFocusCell(s.cell);                             // 鎖定在草上
      const c = this.cellCoord[s.cell];
      const sp = this.sproutEls[s.cell];
      if (sp) sp.classList.add("pull");
      this.fxDust(c.col * 10 + 5, c.row * 10 + 9, { n: 10, spread: 4 });
      await sleep(520);
      const d = this.pieces[s.player];
      const f = el("div", "flying", this.fx);
      f.style.width = cq(4.2);
      f.appendChild(this.sprites.img("hidden", s.item));
      const x = c.col * 10 + 5, y0 = c.row * 10 + 8;
      const pos = this.pos[s.player];
      const hx = pos.col * 10 + 5, hy = pos.row * 10 + 8.6 - 4.7 + 1;
      if (sp) { sp.remove(); delete this.sproutEls[s.cell]; }
      await tween(620, (k) => { f.style.left = cq(x + (hx - x) * k); f.style.top = cq(y0 + (hy - y0) * k - Math.sin(k * Math.PI) * 4); }, EASE.out);
      f.remove();
      this.fxStar(hx, hy, "✦");
      this.hop(d, 260, 1.6);
      this.camFollow(s.player);
    }

    async playDiscard(s) {
      const d = this.pieces[s.player];
      const h = d && d.querySelector(".held");
      this.camFollow(s.player);
      if (!h) return;
      h._leaving = true;
      h.style.animation = "none";
      const px = this.px();
      const a = h.animate([{ transform: "translateX(-50%) translateY(0) rotate(0)", opacity: 1 },
        { transform: `translateX(-50%) translateY(${8 * px}px) rotate(200deg)`, opacity: 0 }], { duration: 650, easing: "cubic-bezier(.5,0,1,.6)" });
      await a.finished.catch(() => {});
      h.remove();
    }

    async playWake(s) {
      const d = this.pieces[s.player];
      if (!d) return;
      this.camFollow(s.player);                              // 暈厥玩家的回合：鏡頭鎖定該玩家
      await sleep(700);
      d.classList.remove("lying");
      this.hop(d, 320, 2.4);
      await sleep(600);
      this.camWide();                                        // 接著回到全圖預覽
      await sleep(500);
    }

    async playStayDown(s) {                                  // 暈厥還沒結束：這回合被跳過，繼續躺著
      const d = this.pieces[s.player];
      if (!d) return;
      this.camFollow(s.player);
      await sleep(700);
      d.animate([{ transform: "translate(-50%, -100%) translateX(0)" }, { transform: "translate(-50%, -100%) translateX(-.6cqw)" },
        { transform: "translate(-50%, -100%) translateX(.6cqw)" }, { transform: "translate(-50%, -100%) translateX(0)" }], { duration: 380 });
      await sleep(700);
      this.camWide();
      await sleep(500);
    }

    async playDoorRemove(s) {
      const t = this.doorEls[s.cell];
      if (t) { delete this.doorEls[s.cell]; t.classList.add("fade"); setTimeout(() => t.remove(), 700); }
      await sleep(250);
    }

    async playPow(s) {
      this.camWide();                                        // POW：全圖
      const pid = s.player;
      const pos = this.pos[pid];
      const ux = pos.col * 10 + 5, uy = pos.row * 10 + 8.6;
      const bx = Math.min(92, ux + 6.5);
      const b = el("div", "flying", this.fx);
      b.style.width = cq(6);
      b.appendChild(this.sprites.img("hidden", "pow"));
      b.style.left = cq(bx); b.style.top = cq(uy - 20);
      await sleep(450);
      await tween(260, (k) => { b.style.top = cq(uy - 20 + (uy - 3.2 - (uy - 20)) * k); }, EASE.in);   // 往前方砸下
      this.flash();
      this.shake("big");
      this.fxStar(bx, uy - 3, "POW!");
      this.fxSplash(bx, uy);
      Object.keys(this.pieces).forEach((id) => {            // 除自己以外的玩家倒地
        if (String(id) !== String(pid)) this.pieces[id].classList.add("lying");
      });
      await sleep(620);
      b.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 300 }).onfinish = () => b.remove();
      const moving = [];
      (s.drops || []).forEach((dr) => {                      // 全體掉到正下方的格子
        const d = this.pieces[dr.player];
        if (!d) return;
        d.classList.add("moving");
        d.style.transition = "top .55s cubic-bezier(.5,0,1,.6), left .1s";
        this.pos[dr.player] = Object.assign({}, this.cellCoord[dr.to]);
        moving.push(dr);
      });
      this.layoutPieces();
      await sleep(620);
      moving.forEach((dr) => {
        const d = this.pieces[dr.player];
        d.style.transition = "";
        d.classList.remove("moving");
        const a = this.feet(this.cellCoord[dr.to]);
        this.fxDust(a.x, a.y - 0.4, { n: 8, spread: 4 });
      });
      this.shake("small");
      await sleep(300);
    }

    async playPotion(s) {
      const pos = this.pos[s.player];
      const x0 = pos.col * 10 + 5, y0 = pos.row * 10 + 8.6 - 7;
      const c = this.cellCoord[s.cell];
      const x1 = c.col * 10 + 5, y1 = c.row * 10 + 7.8;
      const f = el("div", "flying", this.fx);
      f.style.width = cq(3.8);
      f.appendChild(this.sprites.img("hidden", "portal"));
      f.style.left = cq(x0); f.style.top = cq(y0);
      this.camFocusEl(f);                                    // 空中的藥水：鎖定
      await tween(760, (k) => {                              // 拋物線投擲
        f.style.left = cq(x0 + (x1 - x0) * k);
        f.style.top = cq(y0 + (y1 - y0) * k - Math.sin(k * Math.PI) * 13);
        f.style.transform = `translate(-50%,-50%) rotate(${k * 540}deg)`;
      }, EASE.lin);
      f.remove();
      this.camFocusCell(s.cell);                             // 藥水生成傳送門：鎖定在門上
      this.fxDust(x1, y1, { n: 14, spread: 5, colors: ["#ff9ae8", "#d44ce0", "#ffd0f8", "#a028c0"] });
      this.fxStar(x1, y1 - 3, "✦");
      // 門的顏色＝丟藥水的玩家的角色顏色
      if (!this.doorEls[s.cell]) this.makeDoor(s.cell, s.player, true);
      await sleep(700);
      this.camFollow(this.actor != null ? this.actor : s.player);
    }

    async playRadish(s) {
      const from = this.pos[s.player], to = this.pos[s.target];
      const x0 = from.col * 10 + 5, y0 = from.row * 10 + 8.6 - 7;
      const x1 = to.col * 10 + 5, y1 = to.row * 10 + 8.6 - 3;
      const f = el("div", "flying", this.fx);
      f.style.width = cq(4.6);
      f.appendChild(this.sprites.img("hidden", "radish"));
      f.style.left = cq(x0); f.style.top = cq(y0);
      this.camFocusEl(f);                                    // 空中的大蘿蔔：鎖定
      const arc = Math.max(8, Math.abs(x1 - x0) * 0.35);
      await tween(760, (k) => {                              // 拋物線砸向對方
        f.style.left = cq(x0 + (x1 - x0) * k);
        f.style.top = cq(y0 + (y1 - y0) * k - Math.sin(k * Math.PI) * arc);
        f.style.transform = `translate(-50%,-50%) rotate(${k * 720}deg)`;
      }, EASE.lin);
      f.remove();
      this.camFollow(s.target);                              // 砸中：切到被砸中的對象（之後在位移結束時切回行動者）
      this.shake("small");
      this.fxStar(x1, y1 - 1, "✦");
      this.fxDust(x1, y1 + 2.6, { n: 10, spread: 4 });
      const t = this.pieces[s.target];
      if (t) t.classList.add("lying");                       // 暈厥
      await sleep(520);
    }

    async playPortal(s) {
      this.camWide();                                        // 進入與離開傳送門：全圖
      const pid = s.player;
      const d = this.pieces[pid];
      d.classList.add("moving", "warp");                     // 進入自己的門
      await sleep(360);
      const c = this.cellCoord[s.to];
      let tmp = null;
      let exitEl = this.doorEls[s.to];
      if (!exitEl) {                                         // 出口沒有別人的門：在出口變出自己顏色的門
        tmp = this.makeDoor(s.to, pid, true);
        delete this.doorEls[s.to];
        exitEl = tmp;
      }                                                      // 出口是別人的門：從那扇（它自己的顏色）門走出來
      this.pos[pid] = Object.assign({}, c);
      d.style.transition = "none";
      this.layoutPieces();
      void d.offsetWidth;
      d.style.transition = "";
      await sleep(480);
      d.classList.remove("warp");                            // 從門裡走出來
      this.hop(d, 300, 2.4);
      await sleep(520);
      if (tmp) { tmp.classList.add("fade"); setTimeout(() => tmp.remove(), 700); }
      d.classList.remove("moving");
    }

    /** 大風吹：球蓋姆用釣竿分別把兩人吊起，在空中交換位置後放下。（鏡頭全圖） */
    async playSwap(s) {
      this.camWide();
      const [mA, mB] = s.moves;
      const dA = this.pieces[mA.player], dB = this.pieces[mB.player];
      if (!dA || !dB) return;
      const px = this.px();
      const A0 = this.feet(this.cellCoord[mA.from]), B0 = this.feet(this.cellCoord[mB.from]);
      const A1 = this.feet(this.cellCoord[mA.to]), B1 = this.feet(this.cellCoord[mB.to]);
      const mid = (A0.x + B0.x) / 2;
      const Ly = Math.max(6, Math.min(A0.y, B0.y) - 20);
      const hang = Ly + 11;
      const lak = el("div", "lakitu", this.fx);
      lak.appendChild(this.sprites.img("fx", "lakitu"));
      const lineA = el("div", "rod-line", this.fx), lineB = el("div", "rod-line", this.fx);
      const hookA = el("div", "rod-hook", this.fx), hookB = el("div", "rod-hook", this.fx);
      const setLine = (line, hook, x1, y1, x2, y2) => {
        const dx = (x2 - x1) * px, dy = (y2 - y1) * px;
        line.style.left = (x1 * px) + "px"; line.style.top = (y1 * px) + "px";
        line.style.width = Math.hypot(dx, dy) + "px";
        line.style.transform = `rotate(${Math.atan2(dy, dx)}rad)`;
        hook.style.left = (x2 * px) + "px"; hook.style.top = (y2 * px) + "px";
      };
      let lx = -10;
      const place = () => { lak.style.left = cq(lx); lak.style.top = cq(Ly); };
      const state = { a: { x: A0.x, y: A0.y }, b: { x: B0.x, y: B0.y }, ext: 0, spread: 0 };
      const headOf = (p) => ({ x: p.x, y: p.y - 5.6 });
      const rodA = () => ({ x: lx - 3.2, y: Ly + 1.5 }), rodB = () => ({ x: lx + 3.2, y: Ly + 1.5 });
      const redraw = () => {
        place();
        const ha = headOf({ x: state.a.x - 3.2 * state.spread, y: state.a.y }), hb = headOf({ x: state.b.x + 3.2 * state.spread, y: state.b.y }), ra = rodA(), rb = rodB();
        const tipA = { x: ra.x + (ha.x - ra.x) * state.ext, y: ra.y + (ha.y - ra.y) * state.ext };
        const tipB = { x: rb.x + (hb.x - rb.x) * state.ext, y: rb.y + (hb.y - rb.y) * state.ext };
        setLine(lineA, hookA, ra.x, ra.y, tipA.x, tipA.y);
        setLine(lineB, hookB, rb.x, rb.y, tipB.x, tipB.y);
        [[dA, state.a, -1], [dB, state.b, 1]].forEach(([d, p, sgn]) => { d.style.left = cq(p.x + sgn * 3.2 * state.spread); d.style.top = cq(p.y); });
      };
      dA.classList.add("moving"); dB.classList.add("moving");
      redraw();
      try {
        await tween(520, (k) => { lx = -10 + (mid + 10) * k; redraw(); }, EASE.out);
        await tween(520, (k) => { state.ext = k; redraw(); }, EASE.inout);
        dA.classList.add("hung"); dB.classList.add("hung");
        await tween(620, (k) => {
          state.a.y = A0.y + (hang - A0.y) * k; state.b.y = B0.y + (hang - B0.y) * k; state.spread = k; redraw();
        }, EASE.inout);
        await tween(900, (k) => {
          const arc = Math.sin(k * Math.PI) * 2.4;
          state.a.x = A0.x + (A1.x - A0.x) * k; state.b.x = B0.x + (B1.x - B0.x) * k;
          state.a.y = hang + arc; state.b.y = hang - arc; redraw();
        }, EASE.inout);
        await tween(620, (k) => {
          state.a.y = hang + (A1.y - hang) * k; state.b.y = hang + (B1.y - hang) * k; state.spread = 1 - k; redraw();
        }, EASE.inout);
        dA.classList.remove("hung"); dB.classList.remove("hung");
        await tween(380, (k) => { state.ext = 1 - k; redraw(); }, EASE.inout);
        this.hop(dA, 240, 1.6); this.hop(dB, 240, 1.6);
        await tween(560, (k) => { lx = mid + (112 - mid) * k; redraw(); }, EASE.in);
      } finally {
        [lak, lineA, lineB, hookA, hookB].forEach((e) => e.remove());
        dA.classList.remove("hung", "moving"); dB.classList.remove("hung", "moving");
        this.pos[mA.player] = Object.assign({}, this.cellCoord[mA.to]);
        this.pos[mB.player] = Object.assign({}, this.cellCoord[mB.to]);
        this.layoutPieces();
      }
    }

    /** 球蓋姆把單一角色吊到指定格子（作弊選單的傳送）。 */
    async playCarry(s) {
      this.camWide();
      const d = this.pieces[s.player];
      if (!d) return;
      const px = this.px();
      const A0 = this.feet(this.cellCoord[s.from]), A1 = this.feet(this.cellCoord[s.to]);
      const Ly = Math.max(6, Math.min(A0.y, A1.y) - 20);
      const hang = Ly + 11;
      const lak = el("div", "lakitu", this.fx);
      lak.appendChild(this.sprites.img("fx", "lakitu"));
      const line = el("div", "rod-line", this.fx), hook = el("div", "rod-hook", this.fx);
      let lx = -10;
      const st = { x: A0.x, y: A0.y, ext: 0 };
      const redraw = () => {
        lak.style.left = cq(lx); lak.style.top = cq(Ly);
        const r = { x: lx - 3.2, y: Ly + 1.5 }, h = { x: st.x, y: st.y - 5.6 };
        const tx = r.x + (h.x - r.x) * st.ext, ty = r.y + (h.y - r.y) * st.ext;
        const dx = (tx - r.x) * px, dy = (ty - r.y) * px;
        line.style.left = (r.x * px) + "px"; line.style.top = (r.y * px) + "px";
        line.style.width = Math.hypot(dx, dy) + "px"; line.style.transform = `rotate(${Math.atan2(dy, dx)}rad)`;
        hook.style.left = (tx * px) + "px"; hook.style.top = (ty * px) + "px";
        d.style.left = cq(st.x); d.style.top = cq(st.y);
      };
      d.classList.add("moving");
      redraw();
      try {
        await tween(520, (k) => { lx = -10 + (A0.x + 3.2 + 10) * k; redraw(); }, EASE.out);
        await tween(480, (k) => { st.ext = k; redraw(); }, EASE.inout);
        d.classList.add("hung");
        await tween(600, (k) => { st.y = A0.y + (hang - A0.y) * k; lx = A0.x + 3.2; redraw(); }, EASE.inout);
        await tween(1000, (k) => {
          const arc = Math.sin(k * Math.PI) * 2.4;
          st.x = A0.x + (A1.x - A0.x) * k; st.y = hang + arc; lx = st.x + 3.2; redraw();
        }, EASE.inout);
        await tween(600, (k) => { st.y = hang + (A1.y - hang) * k; redraw(); }, EASE.inout);
        d.classList.remove("hung");
        await tween(360, (k) => { st.ext = 1 - k; redraw(); }, EASE.inout);
        this.hop(d, 240, 1.6);
        await tween(520, (k) => { lx = (A1.x + 3.2) + (112 - (A1.x + 3.2)) * k; redraw(); }, EASE.in);
      } finally {
        [lak, line, hook].forEach((e) => e.remove());
        d.classList.remove("hung", "moving");
        this.pos[s.player] = Object.assign({}, this.cellCoord[s.to]);
        this.layoutPieces();
      }
    }

    destroy() {
      this.root.innerHTML = "";
      this.pieces = {}; this.pos = {}; this.qEls = {}; this.thwompEls = {}; this.sproutEls = {}; this.doorEls = {};
      this.previewEl = null; this.placementEl = null; this.cellTargetEls = [];
    }
  }

  window.BoardRenderers = window.BoardRenderers || {};
  window.BoardRenderers["2d"] = BoardRenderer2D;
})();
