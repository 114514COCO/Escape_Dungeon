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
  const LAKITU_TIP = { dx: -5.46, dy: -4.61 };   // 球蓋姆圖（56x48，寬 12cqw）中心 → 釣竿頂端的位移（cqw）
  const BUBBLE = { red: "媽媽咪呀！", green: "哇啊啊啊！", pink: "救命！", yellow: "嗷！" };   // 掉進管道時的台詞（yellow 為高音）
  const TALK_F = { red: 470, green: 560, pink: 760, yellow: 980 };    // V1.15：各角色說話「嗶嗶」聲的音高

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
          if (cell.kind === "pipe_in") this.pipeChips = (this.pipeChips || []).concat([chip]);   // 稍後移到管道外壁前面，免得被壓低的入口擋住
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
        if (cell.kind === "goal") {                         // 終點：一條往上長出地圖外的藤蔓，牌子在格子正下方
          const v = el("div", "goal-vine", labels);
          v.style.left = cq(x + 3); v.style.top = cq(y - 60); v.style.height = cq(60 + 7);
          const sign = el("div", "goal-sign", labels);
          sign.innerHTML = "<b>終點</b><small>GOAL ▲</small>";
          sign.style.left = cq(x + 5); sign.style.top = cq(y + 10.6);
          this.goalVine = v;
        }
      });

      (this.pipeChips || []).forEach((c) => this.pipesFront.appendChild(c));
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
      // V1.12：地宮在地底，沒有窗戶。改成——
      const rnd = (a, b) => a + Math.random() * (b - a);
      // (1) 天花板的排水口鐵格柵：漏下一道光（光裡飄著塵埃），偶爾滴下水滴、在地上濺開
      [264, 724].forEach((x) => {
        const beam = add("bg-grate-beam", { left: (x - 20) + "px", top: "52px", height: (FLOOR_Y - 52) + "px" }, far);
        for (let i = 0; i < 14; i++) {
          const d = el("i", "bg-dust", beam);
          d.style.left = rnd(18, 82) + "%"; d.style.top = rnd(4, 96) + "%";
          d.style.animationDuration = rnd(5, 9).toFixed(2) + "s"; d.style.animationDelay = (-rnd(0, 9)).toFixed(2) + "s";
          if (i % 3 === 0) d.classList.add("big");
        }
        const g = sp.img("bg", "grate", "bg-grate"); g.style.left = x + "px"; g.style.top = "-14px"; far.appendChild(g);
        for (let i = 0; i < 3; i++) {
          const dx = x + rnd(40, 150), dur = rnd(2.6, 4.2), delay = -rnd(0, 4);
          const drop = add("bg-drip", { left: dx + "px", top: "56px" }, far);
          drop.style.setProperty("--fall", (FLOOR_Y - 60) + "px");
          drop.style.animationDuration = dur.toFixed(2) + "s"; drop.style.animationDelay = delay.toFixed(2) + "s";
          const sp2 = add("bg-splash", { left: dx + "px", top: (FLOOR_Y - 4) + "px" }, far);
          sp2.style.animationDuration = dur.toFixed(2) + "s"; sp2.style.animationDelay = delay.toFixed(2) + "s";
        }
      });
      // (6) 兩側牆上：遠古的石刻浮雕（右邊那塊左右相反）
      [[-185, 95, 1], [1255, 95, -1]].forEach(([x, y, f]) => {
        const rel = sp.img("bg", "relief", "bg-relief"); rel.style.left = x + "px"; rel.style.top = y + "px"; rel.style.transform = `scaleX(${f})`; far.appendChild(rel);
      });
      // (2) 兩側的牢房：鐵柵欄後一片漆黑，偶爾浮現一雙發光的眼睛又消失
      [[-150, 0], [1270, 1]].forEach(([x, i]) => {
        const cell = add("bg-cell", { left: x + "px", top: (FLOOR_Y - 192) + "px" }, far);
        cell.appendChild(sp.img("bg", "cell"));
        const eyes = sp.img("bg", "eyes", "bg-eyes");
        eyes.style.animationDuration = rnd(8, 12).toFixed(2) + "s"; eyes.style.animationDelay = (-rnd(0, 8) - i * 3).toFixed(2) + "s";
        cell.appendChild(eyes);
      });
      // (5) 牢房上方：墓穴壁龕，骷髏頭旁邊點著一根蠟燭
      [-140, 1280].forEach((x) => {
        const n = add("bg-niche", { left: x + "px", top: "250px" }, far);
        n.appendChild(sp.img("bg", "niche"));
        const cd = el("div", "bg-candle", n);
        cd.style.animationDelay = (-rnd(0, 0.5)).toFixed(2) + "s";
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
      // 管道：入口（開口朝上）壓低到角色腳底的高度；出口（開口朝下）在出口格的上方。
      // 內壁／開口畫在角色後面（links 層），外壁畫在角色前面（pipesFront 層）；
      // 管子中段平時在角色後面，只有在有人掉進去時才在前面複製一份蓋住角色。
      this.pipesFront = el("div", "pipes-front", this.root);
      this.pipesActive = el("div", "pipes-active", this.root);           // V1.11：正在被使用的管道口（蓋住掉進去的角色）
      this.pipeBodyFront = {};
      L.pipes.forEach((p) => {
        const x = cx(p.from), yIn = ry(p.from) + 8.0, yOut = ry(p.to) - 1.6;
        const bodyTop = yIn + 3.5, bodyH = (yOut + 0.5) - bodyTop;
        const body = el("div", "pipe-body", links);
        body.style.left = cq(x - 3); body.style.top = cq(bodyTop); body.style.height = cq(bodyH);
        const put = (name, layer, y, cls) => {
          const im = this.sprites.img("tiles", name, "pipe-cap " + cls);
          im.style.left = cq(x - 4); im.style.top = cq(y);
          im.dataset.pipe = p.from;
          layer.appendChild(im);
          return im;
        };
        put("pipe_in_back", links, yIn, "in back");
        put("pipe_out_back", links, yOut, "out back");
        put("pipe_in_front", this.pipesFront, yIn, "in front");
        put("pipe_out_front", this.pipesFront, yOut, "out front");
        const bf = el("div", "pipe-body front-copy", this.pipesFront);
        bf.style.left = cq(x - 3); bf.style.top = cq(bodyTop - 0.5); bf.style.height = cq(bodyH + 1);
        bf.dataset.pipe = p.from;
        this.pipeBodyFront[p.from] = bf;
        this.pipeGeo = this.pipeGeo || {};
        this.pipeGeo[p.from] = { x, yIn, yOut, mouth: ry(p.to) + 2.4 };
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
      const dz = el("div", "dizzy", d);                       // 暈眩：三顆星星沿橢圓軌道繞圈（無陰影）
      for (let i = 0; i < 3; i++) { const st = el("i", "", dz); st.textContent = "★"; st.style.animationDelay = (-i * 0.3) + "s"; }
      const tag = el("div", "tag", d);
      tag.textContent = "P" + (p.id + 1);
      tag.style.background = this.colors[p.character] || "#555";
      tag.style.color = p.character === "yellow" ? "#231815" : "#fff";
      tag.style.textShadow = p.character === "yellow" ? "none" : "";
      this.pieces[p.id] = d;
    }

    /** pose：'stand' 站姿；'0'～'3' 攀爬（背面，V1.14 起 4 幀）；'w0'／'w1' 側面走路（朝右；flip 時鏡像＝朝左）；
     *  'punch' 跳起單手舉拳頂方塊；'pull0'／'pull1' 蹲下拔草（V1.14）。 */
    setPose(pid, pose, flip) {
      const d = this.pieces[pid];
      if (!d) return;
      const img = d.querySelector(".sprite img");
      const ch = this.characters[pid];
      let want;
      if (pose === "stand") want = this.sprites.url("characters", ch);
      else if (pose[0] === "w") want = this.sprites.url("walk", `${ch}_${pose[1]}`);
      else if (pose === "punch") want = this.sprites.url("punch", ch);
      else if (pose.startsWith("pull")) want = this.sprites.url("pull", `${ch}_${pose[4]}`);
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

    /** 草的 4 幀飄動（所有草共用同一個節拍）。 */
    startSproutAnim() {
      if (this.sproutTimer) return;
      const urls = [0, 1, 2, 3].map((f) => this.sprites.url("fx", "sprout_" + f));
      let f = 0;
      this.sproutTimer = setInterval(() => {
        f = (f + 1) % 4;
        this.root.querySelectorAll(".token.sprout > img").forEach((im) => { im.src = urls[f]; });
      }, 180);
    }

    makeSprout(cell, pop) {
      this.startSproutAnim();
      const c = this.cellCoord[cell];
      const t = el("div", "token sprout" + (pop ? " pop" : ""), this.tokens);
      t.dataset.cell = cell;
      t.title = "地下好像埋著什麼（輪到停在這裡的玩家時，可花 1 能量拔起）";
      t.appendChild(this.sprites.img("fx", "sprout_0"));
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

    /** V1.11：鏡頭晃動（amp＝畫面高度 %）。地圖本身的晃動用 shake()／quake。 */
    camShake(ms, amp, opts) { if (this.camera && this.camera.shake) this.camera.shake(ms, amp, opts); }

    /** V1.11：碎屑。sky：從天上掉下來的碎石；tiles：從地圖方塊上剝落的碎塊。都掉到地板上後淡出。 */
    fxDebris(opts) {
      opts = opts || {};
      const FLOOR = (this.geo && this.geo.groundFeet) || 75.6;
      const make = (x, y, colors, sz) => {
        const b = el("div", "fx-debris", this.fx);
        b.style.left = cq(x); b.style.top = cq(y);
        b.style.width = cq(sz); b.style.height = cq(sz * (0.7 + Math.random() * 0.5));
        b.style.background = colors[Math.floor(Math.random() * colors.length)];
        const dist = FLOOR - y - Math.random() * 1.5, dx = (Math.random() - 0.5) * 6, rot = (Math.random() - 0.5) * 720;
        const t = Math.sqrt(2 * Math.max(1, dist) / 90) * 1000;
        b.animate([{ transform: "translate(-50%, -50%) rotate(0deg)", opacity: 1 },
          { transform: `translate(calc(-50% + ${dx}cqw), calc(-50% + ${dist}cqw)) rotate(${rot}deg)`, opacity: 1, offset: 0.82 },
          { transform: `translate(calc(-50% + ${dx}cqw), calc(-50% + ${dist}cqw)) rotate(${rot}deg)`, opacity: 0 }],
          { duration: t / 0.82 + 500, delay: Math.random() * (opts.spread || 700), easing: "cubic-bezier(.5,0,1,1)", fill: "both" }).onfinish = () => b.remove();
      };
      for (let i = 0; i < (opts.sky || 0); i++) make(Math.random() * 100, -6 - Math.random() * 10, ["#8a8aa0", "#6a6a82", "#a8a0b8", "#5a4a3a"], 0.6 + Math.random() * 1.1);
      const cells = Object.keys(this.cellCoord || {});
      for (let i = 0; i < (opts.tiles || 0) && cells.length; i++) {
        const c = this.cellCoord[cells[Math.floor(Math.random() * cells.length)]];
        make(c.col * 10 + 1 + Math.random() * 8, c.row * 10 + 9.4, ["#a8501a", "#d07a2a", "#7a3a14", "#8a8aa0"], 0.5 + Math.random() * 0.8);
      }
    }

    /** V1.11：地圖＋鏡頭一起晃，並掉下碎屑（進場落地、勝利者爬出時）。 */
    async quakeWithDebris(ms, amp, debris) {
      this.root.classList.add("quake");
      this.camShake(ms, amp, { env: "hold", hz: 26 });
      this.fxDebris(Object.assign({ spread: ms * 0.7 }, debris || {}));
      Sound.sfx("rumble", { dur: ms / 1000 + 0.3, v: 0.7 }); Sound.sfx("debris", { n: 10, dur: ms / 1000 });   // V1.15
      await sleep(ms);
      this.root.classList.remove("quake");
    }

    shake(kind) {
      const target = kind === "big" ? document.getElementById("app") : this.root;
      const cls = kind === "big" ? "bigshake" : (kind === "small" ? "shake-small" : (kind === "hard" ? "shake-hard" : "shake"));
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
      const list = steps || [];
      for (let i = 0; i < list.length; i++) {
        const s = list[i], next = list[i + 1];
        try {
          if (s.type === "move") await this.playMove(s);
          else if (s.type === "swap") await this.playSwap(s);
          else if (s.type === "lakitu_carry") await this.playCarry(s);
          else if (s.type === "barrier") await this.playBarrier(s);
          else if (s.type === "pickup") await this.playPickup(s);
          else if (s.type === "reveal") await this.playReveal(s);
          else if (s.type === "pull") await this.playPull(s);
          else if (s.type === "discard") await this.playDiscard(s);
          else if (s.type === "pow") await this.playPow(s);
          else if (s.type === "potion") await this.playPotion(s);
          else if (s.type === "radish") await this.playRadish(s);
          else if (s.type === "portal") await this.playPortal(s);
          else if (s.type === "wake") await this.playWake(s, next);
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
        if (node.climb) {                                    // 爬梯子：垂直移動 + 攀爬動作（V1.14：手腳輪流 4 幀，持續循環）
          this.setPose(pid, String(f++ % 4));
          this.layoutPieces();
          Sound.sfx("ladder", { pitch: 1 + (f % 4) * 0.05 });
          const cyc = setInterval(() => { this.setPose(pid, String(f++ % 4)); if (f % 2) Sound.sfx("ladder", { pitch: 1 + (f % 4) * 0.05 }); }, 105);
          await sleep(dt * 1.7);
          clearInterval(cyc);
        } else {
          this.setPose(pid, "w" + (g++ % 2), dx < 0);        // 左右走路：朝移動方向，向左＝鏡像
          this.layoutPieces();
          this.hop(d, dt);                                   // 一格一格跳
          Sound.sfx("hop", { pitch: 0.95 + (g % 2) * 0.1 });
          setTimeout(() => Sound.sfx("step", { pitch: 0.9 + Math.random() * 0.2 }), dt * 0.85);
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
        Sound.sfx("bump"); Sound.sfx("skid", { dur: 0.35 });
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
      this.setPose(pid, "0");
      Sound.sfx("sprout");
      const timer = setInterval(() => { this.setPose(pid, String(++f % 4)); if (f % 2) Sound.sfx("vine", { pitch: 1 + (f % 12) * 0.03 }); }, 105);  // 攀爬動作（V1.14：4 幀）
      await sleep(1580);
      clearInterval(timer);
      d.classList.remove("vineclimb");
      this.setPose(pid, "stand");
      d.classList.remove("moving");
      this.hop(d, 260, 1.6);
      Sound.sfx("jump", { pitch: 1.2 });
      setTimeout(() => Sound.sfx("land", { v: 0.5 }), 240);
      await sleep(220);
    }

    /** 掉進管道：沉進入口 → 在管子裡看不見，只聽到「咚」、看到火星與輕微震動 → 從出口的下方開口掉出來，摔在地上暈一下，馬上站起來。 */
    /** V1.11：管道出入口的前景貼圖平時在角色、？方塊、道具的後面；只有角色要掉進這根管道時，
     *  才把這根管道的出入口外壁（與中段複本）暫時移到角色上方的圖層，結束後放回去。 */
    liftPipe(from, on) {
      if (!this.pipesActive) return;
      if (on) this.pipesFront.querySelectorAll(`[data-pipe="${from}"]`).forEach((e) => this.pipesActive.appendChild(e));
      else this.pipesActive.querySelectorAll(`[data-pipe="${from}"]`).forEach((e) => this.pipesFront.appendChild(e));
    }

    async playPipe(s, d, ch) {
      this.liftPipe(s.from, true);
      try { await this.playPipeInner(s, d, ch); } finally { this.liftPipe(s.from, false); }
    }

    async playPipeInner(s, d, ch) {
      const pid = s.player;
      const geo = (this.pipeGeo || {})[s.from];
      const A = this.feet(this.cellCoord[s.from]), B = this.feet(this.cellCoord[s.to]);
      const x = geo ? geo.x : A.x, mouth = geo ? geo.mouth : B.y - 6;
      const front = (this.pipeBodyFront || {})[s.from];
      d.classList.add("moving");
      d.style.transition = "none";
      const b = this.bubble(d, BUBBLE[ch] || "哇！", ch === "yellow");
      this.hop(d, 260, 2.6);
      Sound.sfx("talk", { f: TALK_F[ch] || 520, n: 3 });
      await sleep(260);
      Sound.sfx("pipe_in");
      if (front) front.classList.add("active");               // 管子中段蓋住角色
      d.classList.add("falling");
      const y0 = A.y;
      await tween(420, (k) => { d.style.left = cq(x); d.style.top = cq(y0 + 7 * k); }, EASE.in);
      d.classList.add("inpipe");                               // 在管子裡：看不見
      const y1 = y0 + 7, len = Math.max(1, mouth - y1), ms = Math.max(1300, len * 45);   // 在管子裡乒乒乓乓一陣子
      let next = 80;
      const t0 = performance.now();
      await tween(ms, (k) => {
        const y = y1 + len * k;
        d.style.top = cq(y);
        if (performance.now() - t0 > next) { next += 170 + Math.random() * 150; this.pipeBump(x, y - 3); }
      }, EASE.lin);
      // 從出口（開口朝下）掉出來
      d.classList.remove("inpipe");
      d.style.top = cq(mouth);
      Sound.sfx("pipe_out");
      await tween(300, (k) => { d.style.top = cq(mouth + (B.y - mouth) * k * k); }, EASE.lin);
      d.classList.remove("falling");
      if (front) front.classList.remove("active");
      d.querySelector(".sprite").animate([{ transform: "scaleY(.55) scaleX(1.3)" }, { transform: "scaleY(1)" }], { duration: 280, easing: "ease-out" });
      this.fxDust(B.x, B.y - 0.4, { n: 14, spread: 5 });
      this.fxDust(B.x, B.y - 3, { n: 6, spread: 3, colors: ["#ffe066", "#ffffff"] });
      this.shake("small");
      Sound.sfx("stun_land"); Sound.sfx("dizzy");
      d.classList.add("lying");                                 // 暈眩（頭上轉星星）
      await sleep(560);
      if (!s.stunned) {                                         // 一般情況：立刻站起來
        d.classList.remove("lying");
        this.hop(d, 240, 1.4);
        Sound.sfx("wake");
      }                                                         // 被 POW／大蘿蔔擊倒的人：出來後繼續躺著暈
      this.pos[pid] = Object.assign({}, this.cellCoord[s.to]);
      d.style.transition = "";
      this.layoutPieces();
      d.classList.remove("moving");
      await sleep(260);
      b.remove();
    }

    /** 管子裡的碰撞：隨機冒出「咚」、火星子、輕微震動。 */
    pipeBump(x, y) {
      const t = el("div", "fx-don", this.fx);
      t.textContent = "咚";
      t.style.left = cq(x + (Math.random() - 0.5) * 7); t.style.top = cq(y + (Math.random() - 0.5) * 3);
      t.style.fontSize = cq(1.6 + Math.random() * 1.2);
      t.animate([{ transform: "translate(-50%, -50%) scale(.4) rotate(-10deg)", opacity: 1 }, { transform: "translate(-50%, -50%) scale(1.15) rotate(6deg)", opacity: 1, offset: 0.3 },
        { transform: "translate(-50%, -80%) scale(1)", opacity: 0 }], { duration: 620, easing: "ease-out", fill: "forwards" }).onfinish = () => t.remove();
      this.fxDust(x + (Math.random() - 0.5) * 3, y, { n: 6, spread: 2.6, colors: ["#ffe066", "#ff9a2a", "#ffffff", "#ff5a1a"] });
      this.shake("small");
      Sound.sfx("pipe_bonk", { pitch: 0.85 + Math.random() * 0.35 });
    }

    /** 走過頭：從終點方塊的最左側走出去，掉下去摔在地上，再跳回起點（之後繼續走剩下的格數）。 */
    async playReturn(s, d, ch) {
      const pid = s.player;
      d.classList.add("moving");
      const sprite = d.querySelector(".sprite");
      const b = this.bubble(d, "走過頭啦！", false);
      Sound.sfx("talk", { f: TALK_F[ch] || 520, n: 5 });
      const from = this.feet(this.cellCoord[s.from]);
      // 1. 朝左走出方塊邊緣
      let w = 0;
      const walker = setInterval(() => { this.setPose(pid, "w" + (w++ % 2), true); if (w % 2) Sound.sfx("step"); }, 110);
      d.style.transition = "left .62s linear, top .1s";
      d.style.left = cq(-4.2);
      await sleep(660);
      clearInterval(walker);
      // 2. 墜落（從地圖最左側掉下去）
      this.setPose(pid, "stand");
      d.classList.add("falling");
      Sound.sfx("fall_whistle");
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
      Sound.sfx("stun_land"); Sound.sfx("dizzy");
      d.classList.add("lying");
      await sleep(950);
      d.classList.remove("lying");
      b.remove();
      // 4. 爬起來，跳回起點方塊
      const to = this.feet(this.cellCoord[s.to]);
      const x0 = -6.6, y0 = this.geo.groundFeet;
      this.fxStar(x0, y0 - 5, "!");
      Sound.sfx("wake"); Sound.sfx("jump", { pitch: 0.9, delay: 0.1 });
      await tween(720, (k) => {
        d.style.left = cq(x0 + (to.x - x0) * k);
        d.style.top = cq(y0 + (to.y - y0) * k - Math.sin(k * Math.PI) * 9);
      }, EASE.inout);
      this.pos[pid] = Object.assign({}, this.cellCoord[s.to]);
      d.style.transition = "";
      this.layoutPieces();
      this.fxDust(to.x, to.y - 0.4, { n: 7, spread: 3 });
      Sound.sfx("land", { v: 0.7 });
      d.classList.remove("moving");
      await sleep(200);
    }

    async playBarrier(s) {
      const owner = s.owner != null ? s.owner : 0;
      if (this.thwompEls[s.cell]) return;
      this.camFocusCell(s.cell);                             // 鏡頭鎖定咚咚的目標格
      await sleep(350);
      this.makeThwomp(s.cell, owner, true);                  // 從地圖外正上方高速砸下
      Sound.sfx("thwomp_fall");
      await sleep(290);
      Sound.sfx("barrier");
      const c = this.cellCoord[s.cell];
      this.fxSplash(c.col * 10 + 5, c.row * 10 + 8.4);       // 地面噴濺
      this.shake("shake");
      (s.smash || []).forEach((w) => this.smashThing(s.cell, w));
      await sleep(620);
      this.camFollow(this.actor);
    }

    /** ？方塊：升到角色頭頂上方 → 角色跳起頂撞 → 方塊震動、向上噴出道具 → 方塊消失。 */
    async playPickup(s) {
      this.camFollow(s.player);
      const c = this.cellCoord[s.cell];
      const d = this.pieces[s.player];
      let t = this.qEls[s.cell];
      delete this.qEls[s.cell];
      if (!t) {                                              // 保險：畫面上沒有方塊時臨時建立一個
        t = el("div", "token qblock", this.tokens);
        t.appendChild(this.sprites.img("tiles", "qblock"));
        t.style.left = cq(c.col * 10 + 5); t.style.top = cq(c.row * 10 + 5);
      }
      t.classList.add("bumping");
      t.style.animation = "none";
      Sound.sfx("item_pop", { delay: 0 });
      const cx = c.col * 10 + 5, y0 = c.row * 10 + 5;
      // 角色頭頂（以畫面上的實際大小換算成 cqw）
      let head = c.row * 10 + 1;
      if (d) {
        const br = this.root.getBoundingClientRect(), sr = d.querySelector(".sprite").getBoundingClientRect();
        const k = br.width / 100;
        if (k > 0) head = (sr.top - br.top) / k;
      }
      const yUp = head - 4.2;                                // 方塊停在頭頂上方（留出跳躍空間）
      const B = "translate(-50%, -50%)";
      t.style.top = cq(y0);
      await new Promise((r) => {
        t.animate([{ transform: `${B} translateY(0)` }, { transform: `${B} translateY(${(yUp - y0) * this.px()}px)` }],
          { duration: 420, easing: "cubic-bezier(.2,.8,.3,1.2)", fill: "forwards" }).onfinish = r;
      });
      t.style.top = cq(yUp); t.getAnimations().forEach((a) => a.cancel());
      await sleep(120);
      // 角色起跳（跳到剛好頂到方塊）
      const jump = Math.max(1.2, head - (yUp + 2.2));
      if (d) { this.setPose(s.player, "punch"); this.hop(d, 380, jump); Sound.sfx("jump"); }    // V1.14：跳起單手舉拳頂方塊
      await sleep(190);
      Sound.sfx("bump");
      if (s.item) Sound.sfx("pickup", { delay: 0.08 }); else Sound.sfx("coin", { delay: 0.05 });
      // 頂到：方塊往上彈、震動，噴出道具
      t.animate([{ transform: `${B} translateY(0) rotate(0)` }, { transform: `${B} translateY(${-1.4 * this.px()}px) rotate(-4deg)`, offset: 0.3 },
        { transform: `${B} translateY(0) rotate(4deg)`, offset: 0.6 }, { transform: `${B} translateX(${-0.4 * this.px()}px) rotate(-2deg)`, offset: 0.8 },
        { transform: `${B} translateY(0) rotate(0)` }], { duration: 360, easing: "ease-out" });
      this.fxDust(cx, yUp - 2, { n: 8, spread: 3, colors: ["#fff6b0", "#ffd24a", "#ffffff"] });
      if (s.item) {
        const it = el("div", "pickup-pop", this.fx);
        it.appendChild(this.sprites.img("items", s.item));
        it.style.left = cq(cx); it.style.top = cq(yUp - 2.2);
        it.animate([{ transform: "translate(-50%, -50%) translateY(0) scale(.4)", opacity: 1 },
          { transform: `translate(-50%, -50%) translateY(${-7 * this.px()}px) scale(1.15)`, opacity: 1, offset: 0.45 },
          { transform: `translate(-50%, -50%) translateY(${-8.5 * this.px()}px) scale(1)`, opacity: 1, offset: 0.8 },
          { transform: `translate(-50%, -50%) translateY(${-9 * this.px()}px) scale(.9)`, opacity: 0 }],
        { duration: 1100, easing: "ease-out", fill: "forwards" }).onfinish = () => it.remove();
      }
      await sleep(200);
      if (d) this.setPose(s.player, "stand");                // 落地
      Sound.sfx("land", { v: 0.4 });
      await sleep(220);
      Sound.sfx("block_vanish");
      // 方塊消失（縮小＋閃光）
      t.animate([{ transform: `${B} scale(1)`, opacity: 1 }, { transform: `${B} scale(1.25)`, opacity: 1, offset: 0.3 },
        { transform: `${B} scale(0)`, opacity: 0 }], { duration: 320, easing: "ease-in", fill: "forwards" }).onfinish = () => t.remove();
      this.fxDust(cx, yUp, { n: 10, spread: 4, colors: ["#f6b81c", "#ffd24a", "#a8680a", "#fff0a0"] });
      await sleep(560);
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
      Sound.sfx("crumble", { dur: 0.35, v: 0.6 });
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
      Sound.sfx("sprout");
      this.fxDust(c.col * 10 + 5, c.row * 10 + 9, { n: 8, spread: 3.5 });
      await sleep(620);
    }

    async playPull(s) {
      this.camFocusCell(s.cell);                             // 鎖定在草上
      const c = this.cellCoord[s.cell];
      const sp = this.sproutEls[s.cell];
      const d = this.pieces[s.player];
      // V1.14：蹲下、雙手抓住草，用力往後拉好幾下（2 幀交替＋身體抖動），草被拉長，最後「啵」一聲拔起來
      if (d) this.setPose(s.player, "pull0");
      await sleep(260);
      if (sp) sp.classList.add("pull");
      const spr = d && d.querySelector(".sprite");
      for (let i = 0; i < 4; i++) {
        if (d) this.setPose(s.player, i % 2 ? "pull0" : "pull1");
        if (spr) spr.animate([{ transform: "translateX(0)" }, { transform: `translateX(${(i % 2 ? -1 : 1) * 0.25 * this.px()}px)` }, { transform: "translateX(0)" }], { duration: 160 });
        if (i % 2) this.fxDust(c.col * 10 + 5, c.row * 10 + 9.4, { n: 4, spread: 2.5 });
        Sound.sfx("pull_tug", { pitch: 1 + i * 0.08 });
        await sleep(170);
      }
      if (d) this.setPose(s.player, "pull1");
      this.fxDust(c.col * 10 + 5, c.row * 10 + 9, { n: 12, spread: 4.5 });
      await sleep(120);
      const f = el("div", "flying", this.fx);
      f.style.width = cq(4.2);
      f.appendChild(this.sprites.img("hidden", s.item));
      const x = c.col * 10 + 5, y0 = c.row * 10 + 8;
      const pos = this.pos[s.player];
      const hx = pos.col * 10 + 5, hy = pos.row * 10 + 8.6 - 4.7 + 1;
      if (sp) { sp.remove(); delete this.sproutEls[s.cell]; }
      Sound.sfx("pull_pop");
      await tween(620, (k) => { f.style.left = cq(x + (hx - x) * k); f.style.top = cq(y0 + (hy - y0) * k - Math.sin(k * Math.PI) * 4); }, EASE.out);
      f.remove();
      this.fxStar(hx, hy, "✦");
      Sound.sfx("pickup");
      if (d) this.setPose(s.player, "stand");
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
      Sound.sfx("discard");
      const px = this.px();
      const a = h.animate([{ transform: "translateX(-50%) translateY(0) rotate(0)", opacity: 1 },
        { transform: `translateX(-50%) translateY(${8 * px}px) rotate(200deg)`, opacity: 0 }], { duration: 650, easing: "cubic-bezier(.5,0,1,.6)" });
      await a.finished.catch(() => {});
      h.remove();
    }

    async playWake(s, next) {
      const d = this.pieces[s.player];
      if (!d) return;
      this.camFollow(s.player);                              // 暈厥玩家的回合：鏡頭鎖定該玩家
      await sleep(700);
      d.classList.remove("lying");
      this.hop(d, 320, 2.4);
      Sound.sfx("wake");
      await sleep(600);
      // V1.11：站起來後馬上被動爬藤蔓 → 鏡頭保持同一個特寫連續跟著他爬，不先拉遠再拉近
      if (next && next.type === "move" && next.player === s.player) { await sleep(150); return; }
      this.camWide();                                        // 接著回到全圖預覽
      await sleep(500);
    }

    async playStayDown(s) {                                  // 暈厥還沒結束：這回合被跳過，繼續躺著
      const d = this.pieces[s.player];
      if (!d) return;
      this.camFollow(s.player);
      await sleep(700);
      Sound.sfx("dizzy");
      d.animate([{ transform: "translate(-50%, -100%) translateX(0)" }, { transform: "translate(-50%, -100%) translateX(-.6cqw)" },
        { transform: "translate(-50%, -100%) translateX(.6cqw)" }, { transform: "translate(-50%, -100%) translateX(0)" }], { duration: 380 });
      await sleep(700);
      this.camWide();
      await sleep(500);
    }

    async playDoorRemove(s) {
      const t = this.doorEls[s.cell];
      if (t) { delete this.doorEls[s.cell]; t.classList.add("fade"); setTimeout(() => t.remove(), 700); Sound.sfx("door_remove"); }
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
      Sound.sfx("item_pop");
      await sleep(450);
      Sound.sfx("thwomp_fall");
      await tween(260, (k) => { b.style.top = cq(uy - 20 + (uy - 3.2 - (uy - 20)) * k); }, EASE.in);   // 往前方砸下
      this.flash();
      this.shake("big");
      Sound.sfx("pow"); Sound.sfx("dizzy", { delay: 0.4 });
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
      if (moving.length) Sound.sfx("fall_whistle");
      await sleep(620);
      if (moving.length) Sound.sfx("land");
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
      Sound.sfx("radish_throw");
      await tween(760, (k) => {                              // 拋物線投擲
        f.style.left = cq(x0 + (x1 - x0) * k);
        f.style.top = cq(y0 + (y1 - y0) * k - Math.sin(k * Math.PI) * 13);
        f.style.transform = `translate(-50%,-50%) rotate(${k * 540}deg)`;
      }, EASE.lin);
      f.remove();
      this.camFocusCell(s.cell);                             // 藥水生成傳送門：鎖定在門上
      this.fxDust(x1, y1, { n: 14, spread: 5, colors: ["#ff9ae8", "#d44ce0", "#ffd0f8", "#a028c0"] });
      this.fxStar(x1, y1 - 3, "✦");
      Sound.sfx("potion");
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
      Sound.sfx("radish_throw");
      const arc = Math.max(8, Math.abs(x1 - x0) * 0.35);
      await tween(760, (k) => {                              // 拋物線砸向對方
        f.style.left = cq(x0 + (x1 - x0) * k);
        f.style.top = cq(y0 + (y1 - y0) * k - Math.sin(k * Math.PI) * arc);
        f.style.transform = `translate(-50%,-50%) rotate(${k * 720}deg)`;
      }, EASE.lin);
      f.remove();
      this.camFollow(s.target);                              // 砸中：切到被砸中的對象（之後在位移結束時切回行動者）
      this.shake("small");
      Sound.sfx("radish_hit"); Sound.sfx("dizzy", { delay: 0.25 });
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
      Sound.sfx("portal");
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
      Sound.sfx("teleport");
      await sleep(520);
      if (tmp) { tmp.classList.add("fade"); setTimeout(() => tmp.remove(), 700); }
      d.classList.remove("moving");
    }

    // ================= 球蓋姆（V1.9：會上下移動，在格子上方一段距離處吊起與放下） =================
    lakituRig() {
      const px = this.px();
      const lak = el("div", "lakitu", this.fx);
      lak.appendChild(this.sprites.img("fx", "lakitu"));
      const line = el("div", "rod-line", this.fx), hook = el("div", "rod-hook", this.fx);
      const rig = { x: -14, y: 0, ext: 0, hung: null, lak, line, hook };
      Sound.sfx("lakitu");                                     // V1.15：螺旋槳／雲的呼呼聲，吊在空中時持續
      const hum = setInterval(() => Sound.sfx("lakitu"), 1000);
      rig.draw = () => {
        lak.style.left = cq(rig.x - LAKITU_TIP.dx); lak.style.top = cq(rig.y - LAKITU_TIP.dy);
        line.style.left = (rig.x * px) + "px"; line.style.top = (rig.y * px) + "px";       // 釣線從竿頂垂直往下
        line.style.width = Math.max(0.01, rig.ext * px) + "px";
        line.style.transform = `rotate(${Math.PI / 2}rad)`;
        hook.style.left = (rig.x * px) + "px"; hook.style.top = ((rig.y + rig.ext) * px) + "px";
        line.style.visibility = hook.style.visibility = rig.ext > 0.05 ? "visible" : "hidden";
        if (rig.hung) { rig.hung.style.left = cq(rig.x); rig.hung.style.top = cq(rig.y + rig.ext + 5.6); }
      };
      rig.remove = () => { clearInterval(hum); [lak, line, hook].forEach((e) => e.remove()); };
      return rig;
    }
    async rigFly(rig, x, y, ms, ease) {
      const x0 = rig.x, y0 = rig.y;
      await tween(Math.max(60, ms), (k) => { rig.x = x0 + (x - x0) * k; rig.y = y0 + (y - y0) * k; rig.draw(); }, ease || EASE.inout);
    }
    /** 把角色 d 從 from 格吊到 to 格。speed > 1 時整段加快。 */
    async rigTransport(rig, pid, from, to, speed) {
      const d = this.pieces[pid];
      if (!d) return;
      const sp = speed || 1, LINE = 6, HEAD = 5.6;
      const A = this.feet(this.cellCoord[from]), B = this.feet(this.cellCoord[to]);
      const hi = Math.min(A.y, B.y) - 24;                               // 巡航高度（最上層時會超出鏡頭）
      const hover = (p) => p.y - HEAD - LINE;                           // 吊起／放下時，竿頂在格子上方這個高度
      d.classList.add("moving");
      d.style.transition = "none";
      await this.rigFly(rig, A.x, Math.min(rig.y, hi), Math.abs(rig.x - A.x) * 22 / sp, EASE.out);
      await this.rigFly(rig, A.x, hover(A), 420 / sp);                  // 往下降到格子上方
      Sound.sfx("ladder", { pitch: 0.7 });
      await tween(260 / sp, (k) => { rig.ext = LINE * k; rig.draw(); }, EASE.out);   // 放下釣線勾住
      rig.hung = d; d.classList.add("hung");
      Sound.sfx("hop", { pitch: 1.3 });
      await this.rigFly(rig, A.x, hi, 520 / sp);                        // 往上把人吊起
      await this.rigFly(rig, B.x, hi, Math.max(300, Math.hypot(B.x - A.x, 0) * 18) / sp);
      await this.rigFly(rig, B.x, hover(B), 520 / sp);                  // 降到目的格上方，把人放下
      rig.hung = null; d.classList.remove("hung");
      d.style.left = cq(B.x); d.style.top = cq(B.y);
      this.hop(d, 220, 1.4);
      Sound.sfx("land", { v: 0.5 });
      this.fxDust(B.x, B.y - 0.4, { n: 6, spread: 3 });
      await tween(220 / sp, (k) => { rig.ext = LINE * (1 - k); rig.draw(); }, EASE.in);
      rig.ext = 0;
      await this.rigFly(rig, B.x, hi, 360 / sp, EASE.out);
      this.pos[pid] = Object.assign({}, this.cellCoord[to]);
      d.style.transition = "";
      d.classList.remove("moving");
    }

    /** 大風吹：球蓋姆快速地「分別」把兩人吊到對方的位置。（鏡頭全圖） */
    async playSwap(s) {
      this.camWide();
      const [mA, mB] = s.moves;
      if (!this.pieces[mA.player] || !this.pieces[mB.player]) return;
      const rig = this.lakituRig();
      const A0 = this.feet(this.cellCoord[mA.from]), B0 = this.feet(this.cellCoord[mB.from]);
      rig.x = -14; rig.y = Math.min(A0.y, B0.y) - 24; rig.draw();
      Sound.sfx("swap");
      try {
        await this.rigTransport(rig, mA.player, mA.from, mA.to, 1.7);
        await this.rigTransport(rig, mB.player, mB.from, mB.to, 1.7);
        await this.rigFly(rig, 118, rig.y, 600, EASE.in);
      } finally {
        rig.remove();
        [mA, mB].forEach((m) => { const d = this.pieces[m.player]; if (d) { d.classList.remove("hung", "moving"); d.style.transition = ""; } this.pos[m.player] = Object.assign({}, this.cellCoord[m.to]); });
        this.layoutPieces();
      }
    }

    /** 球蓋姆把單一角色吊到指定格子（作弊選單的傳送）。 */
    async playCarry(s) {
      this.camWide();
      if (!this.pieces[s.player]) return;
      const rig = this.lakituRig();
      const A0 = this.feet(this.cellCoord[s.from]), A1 = this.feet(this.cellCoord[s.to]);
      rig.x = -14; rig.y = Math.min(A0.y, A1.y) - 24; rig.draw();
      Sound.sfx("teleport");
      try {
        await this.rigTransport(rig, s.player, s.from, s.to, 1);
        await this.rigFly(rig, 118, rig.y, 700, EASE.in);
      } finally {
        rig.remove();
        const d = this.pieces[s.player];
        if (d) { d.classList.remove("hung", "moving"); d.style.transition = ""; }
        this.pos[s.player] = Object.assign({}, this.cellCoord[s.to]);
        this.layoutPieces();
      }
    }

    // ================= V1.7：開局水管進場 =================
    /** 地圖左上角從鏡頭外降下一根水管，玩家依序掉出來、摔在第一層旁的地上，爬起來走到起點。 */
    async playPipeEntry(pids) {
      this.camWide();
      const ids = pids || Object.keys(this.pieces).map(Number);
      ids.forEach((id) => { const d = this.pieces[id]; if (d) d.classList.add("offstage"); });
      const PX = -6.6, MOUTH = 2;                             // 水管中心 x、管口（下緣）y（cqw）
      const pipe = el("div", "entry-pipe", this.fx);
      pipe.style.left = cq(PX);
      const body = el("div", "pipe-body", pipe);
      pipe.appendChild(this.sprites.img("tiles", "pipe_out_back", "pipe-cap"));
      pipe.appendChild(this.sprites.img("tiles", "pipe_out_front", "pipe-cap"));
      const setPipe = (yMouth) => { pipe.style.top = cq(yMouth - 40); };
      setPipe(-40);
      await sleep(250);
      Sound.sfx("whoosh");
      await tween(700, (k) => setPipe(-40 + (MOUTH + 40) * k), EASE.out);
      this.shake("small");
      Sound.sfx("bump");
      await sleep(250);
      const n = ids.length;
      const landX = (i) => PX - ((n - 1) / 2 - i) * 2.4;
      const fall = ids.map((id, i) => (async () => {
        await sleep(i * 380);
        const d = this.pieces[id];
        if (!d) return;
        const sprite = d.querySelector(".sprite");
        d.style.transition = "none";
        d.classList.add("moving", "falling");
        d.classList.remove("offstage");
        const x0 = PX, y0 = MOUTH - 0.6, x1 = landX(i), y1 = this.geo.groundFeet;   // 從管子「裡面」開始掉（水管在角色前面）
        d.style.left = cq(x0); d.style.top = cq(y0);
        Sound.sfx("pipe_out");
        await tween(820, (k) => { d.style.left = cq(x0 + (x1 - x0) * k); d.style.top = cq(y0 + (y1 - y0) * k * k); }, null);
        Sound.sfx("stun_land");
        d.classList.remove("falling");
        sprite.animate([{ transform: "scaleY(.5) scaleX(1.3)" }, { transform: "scaleY(1)" }], { duration: 320, easing: "ease-out" });
        this.fxDust(x1, y1 - 0.4, { n: 12, spread: 5 });
        this.shake("small");
        d.classList.add("lying");
      })());
      await Promise.all(fall);
      // V1.11：落地後一陣地圖＋鏡頭晃動，天上與地圖方塊掉下一些碎屑
      await this.quakeWithDebris(950, 1.6, { sky: 18, tiles: 14 });
      // 收回水管
      tween(600, (k) => setPipe(MOUTH - (MOUTH + 40) * k), EASE.in).then(() => pipe.remove());
      Sound.sfx("whoosh");
      // 爬起來，走到起點再跳上去
      const to = this.feet(this.cellCoord[1]);
      await Promise.all(ids.map((id, i) => (async () => {
        await sleep(i * 160);
        const d = this.pieces[id];
        if (!d) return;
        d.classList.remove("lying");
        this.hop(d, 260, 1.4);
        Sound.sfx("wake");
        await sleep(300);
        const x0 = landX(i), y0 = this.geo.groundFeet, xw = to.x - 3.2;
        let w = 0;
        const walker = setInterval(() => { this.setPose(id, "w" + (w++ % 2), false); if (w % 2) Sound.sfx("step"); }, 110);
        await tween(Math.max(300, (xw - x0) * 75), (k) => { d.style.left = cq(x0 + (xw - x0) * k); }, null);
        clearInterval(walker);
        this.setPose(id, "stand");
        Sound.sfx("jump");
        await tween(480, (k) => {
          d.style.left = cq(xw + (to.x - xw) * k);
          d.style.top = cq(y0 + (to.y - y0) * k - Math.sin(k * Math.PI) * 4);
        }, EASE.inout);
        this.fxDust(to.x, to.y - 0.4, { n: 6, spread: 3 });
        Sound.sfx("land", { v: 0.5 });
        d.classList.remove("moving");
        d.style.transition = "";
      })()));
      ids.forEach((id) => { this.pos[id] = Object.assign({}, this.cellCoord[1]); });
      this.layoutPieces();
      await sleep(300);
    }

    // ================= V1.7：結局（地宮崩塌） =================
    /** 勝利者爬上終點藤蔓離開 → 四個咚咚砸在 38／29／20／7 → 整張地圖崩塌成廢墟 → 其餘角色摔到最底下、無語。 */
    async playEnding(state) {
      const win = state.winner;
      const wd = this.pieces[win];
      // 1. 爬上藤蔓，離開地圖
      this.camFollow(win);
      await sleep(500);
      if (wd) {
        const from = this.feet(this.cellCoord[40]);
        const b = this.bubble(wd, "我先走啦～", false);
        Sound.sfx("talk", { f: TALK_F[this.characters[win]] || 520, n: 5 });
        Sound.sfx("climb_out");
        wd.classList.add("moving");
        wd.style.transition = "none";
        let f = 0;
        const climber = setInterval(() => { this.setPose(win, String(f++ % 4)); if (f % 2) Sound.sfx("vine", { pitch: 1 + (f % 16) * 0.025 }); }, 110);   // V1.14：4 幀攀爬
        wd.style.left = cq(from.x - 2);
        await tween(2200, (k) => { wd.style.top = cq(from.y - k * 50); }, EASE.in);
        clearInterval(climber);
        b.remove();
        wd.classList.add("offstage");
      }
      // 2. 四個咚咚高速砸下（站在那一格的角色先往左右閃開）
      this.camWide();
      await sleep(700);
      const targets = [38, 29, 20, 7];
      const others = state.players.filter((p) => p.id !== win);
      for (const p of others) {
        if (!targets.includes(p.position)) continue;
        const d = this.pieces[p.id];
        if (!d) continue;
        const c = this.feet(this.cellCoord[p.position]);
        const dir = this.cellCoord[p.position].col >= 9 ? -1 : (this.cellCoord[p.position].col <= 0 ? 1 : (p.id % 2 ? 1 : -1));
        d.classList.add("moving");
        d.style.transition = "none";
        this.fxStar(c.x, c.y - 8, "!");
        Sound.sfx("jump", { pitch: 1.3 });
        const x0 = parseFloat(d.style.left) || c.x;
        await tween(320, (k) => { d.style.left = cq(x0 + dir * 4.4 * k); d.style.top = cq(c.y - Math.sin(k * Math.PI) * 3); }, EASE.out);
        p._dodgeX = x0 + dir * 4.4;
      }
      // 先一陣天搖地動，每個人頭上冒出驚嘆號
      const alarms = others.map((p) => this.pieces[p.id]).filter(Boolean).map((d) => this.bubble(d, "！", false));
      alarms.forEach((b) => b.el.classList.add("alarm"));
      this.root.classList.add("quake");
      Sound.music("tension", { fade: 0.3 });                                    // V1.15：天搖地動 → 緊張的曲子
      Sound.sfx("rumble", { dur: 1.5 }); Sound.sfx("debris", { n: 14, dur: 1.3 });
      this.camShake(1400, 1.8, { env: "hold", hz: 28 });                      // V1.11：地圖晃動之外，鏡頭也一起晃
      this.fxDebris({ sky: 22, tiles: 18, spread: 1000 });                      // 天上與方塊掉下碎屑
      for (let i = 0; i < 6; i++) { this.fxDust(Math.random() * 100, 10 + Math.random() * 60, { n: 4, spread: 3, colors: ["#8a8aa0", "#a8501a"] }); await sleep(230); }
      this.root.classList.remove("quake");
      alarms.forEach((b) => b.remove());
      // 咚咚高速砸下、間隔很短；每一下都震動並噴濺大量粒子
      const T0 = performance.now();                                             // V1.11：照固定的時間表砸下（不因特效累積延遲）
      for (let i = 0; i < targets.length; i++) {
        const wait = T0 + i * 230 - performance.now();                        // V1.13.1：稍微放緩（每 0.19 → 0.23 秒一個）
        if (wait > 0) await sleep(wait);
        const cell = targets[i];
        if (this.thwompEls[cell]) { this.thwompEls[cell].remove(); delete this.thwompEls[cell]; }
        const t = this.makeThwomp(cell, win, true);
        t.classList.add("fast");
        this.thwompTrail(cell);                                                // V1.11：高速下墜的拖影
        Sound.sfx("thwomp_fall");
        await sleep(120);
        Sound.sfx("thwomp_hit"); Sound.sfx("debris", { n: 6, dur: 0.5 });
        const c = this.cellCoord[cell], cx = c.col * 10 + 5, cy = c.row * 10 + 8.4;
        this.fxSplash(cx, cy);
        this.fxDust(cx, cy, { n: 34, spread: 11, colors: ["#d0d0e0", "#8a8aa0", "#f0b060", "#a8501a", "#5a5a70"] });
        this.fxDust(cx, cy - 3, { n: 18, spread: 7, colors: ["#ffe08a", "#ffffff", "#f0b060"] });
        this.fxSmoke(cx - 3, cy - 2); this.fxSmoke(cx + 3, cy - 2);
        this.shake("hard");                                                    // V1.11：地圖震動更快更劇烈
        this.camShake(300, 2.6, { hz: 45 });                                    //        ＋鏡頭震動
      }
      await sleep(120);
      // 最後：閃爍
      this.flash();
      Sound.sfx("crack");
      await sleep(200); this.flash();
      for (let i = 0; i < 18; i++) {
        this.fxDust(Math.random() * 100, Math.random() * 70, { n: 10, spread: 7, colors: ["#d0d0e0", "#8a8aa0", "#5a5a70", "#f0b060", "#a8501a"] });
        if (i % 3 === 0) this.fxSmoke(Math.random() * 100, 10 + Math.random() * 60);
      }
      await sleep(450);
      // 4. 崩塌：每個元素以重力往下掉（下層先垮、上層隨後），落在地上依高度圖堆疊，只輕微傾斜
      const root = this.root, br = root.getBoundingClientRect(), k = br.width / 100;
      // V1.14：量位置用螢幕上的大小（k），但位移要用地圖自己的 CSS 像素（kL）——鏡頭有縮放時兩者不同，
      //        以前混用，導致廢墟落點和計算的不一樣（有的懸空、有的陷進地板）
      const kL = (root.offsetWidth || br.width) / 100;
      Object.values(this.pieces).forEach((d) => { d.style.zIndex = 900; });     // 角色永遠在最上層（廢墟的圖層到 300 左右）
      this.tokens.style.zIndex = 50; this.fx.style.zIndex = 55;                 // 角色所在的圖層也要高於掉落的格子
      const FLOOR = this.geo.groundFeet;
      // V1.14.1：廢墟堆成「中間高、兩側低」的小丘，每一塊都隨機斜斜地卡在一起。
      //  ・先排好小丘的「槽位」：最底層最寬（約 15 格），往上每層變窄，上下層錯開半格（像砌磚，每一塊都被下面兩塊撐住），
      //    左右互相重疊兩成、上下重疊三成多，看起來是互相嵌住的碎石堆；
      //  ・大塊（地圖格、咚咚、？方塊…）依掉落順序由下往上填，每塊挑同一層裡離自己原本位置最近的槽位，加上隨機傾斜與些微偏移；
      //  ・細長的東西（藤蔓、梯子、管身）最先倒下平躺在最底下；薄片與小東西（管口、數字、標籤）最後落在小丘表面，跟著坡度傾斜。
      const isTall = (p) => p.h > p.w * 2.2;
      const parts = [...root.querySelectorAll(".tile.cell, .ladder, .pipe-body, .pipe-cap, .vine-body, .vine-top, .goal-vine, .goal-sign, .lbl-num, .lbl-chip, .lbl-sprite, .lbl-start, .token:not(.piece)")]
        .map((e) => {
          const r = e.getBoundingClientRect();
          if (!r.width) return null;
          const p = { e, x: (r.left - br.left) / k, y: (r.top - br.top) / k, w: r.width / k, h: r.height / k };
          p.tall = isTall(p);
          p.block = !p.tall && Math.min(p.w, p.h) >= 7;                          // 夠厚的方塊才當小丘的骨架
          p.big = p.block;
          return p;
        }).filter(Boolean);
      const rank = (p) => (p.tall ? 0 : (p.block ? 1 : 2));
      parts.sort((a, b) => (rank(a) - rank(b)) || ((b.y + b.h) - (a.y + a.h)));   // 細長的 → 方塊（下面的先掉）→ 小東西
      // 小丘的槽位
      const blocks = parts.filter((p) => p.block);
      const SPAN = 8, LAYER_H = 6.4, MIDX = 50 + (Math.random() - 0.5) * 6;
      const counts = [];
      { let left = blocks.length, c = 15; while (left > 0) { const n = Math.min(left, Math.max(1, c)); counts.push(n); left -= n; c -= 3; } }   // 每層少 3 格：圓圓的丘頂
      const slots = counts.map((n, L) => {
        const row = [];
        for (let q = 0; q < n; q++) row.push({ L, x: MIDX + (q - (n - 1) / 2) * SPAN + (Math.random() - 0.5) * 2.4, yb: L * LAYER_H + Math.random() * 0.8, used: false });
        return row;
      });
      let layer = 0;
      blocks.forEach((p) => {                                                    // 依掉落順序由下往上，挑這一層最近的空槽
        while (layer < slots.length && slots[layer].every((sl) => sl.used)) layer++;
        const row = slots[Math.min(layer, slots.length - 1)];
        const cx0 = p.x + p.w / 2;
        let best = null;
        row.forEach((sl) => { if (!sl.used && (!best || Math.abs(sl.x - cx0) < Math.abs(best.x - cx0))) best = sl; });
        best = best || row[0];
        best.used = true;
        p.slot = best;
      });
      const surfaceAt = (x) => {                                                 // 小丘表面（給小東西落腳）
        let t = 0;
        blocks.forEach((b) => { if (b.slot && Math.abs(x - b.slot.x) < b.w * 0.45) t = Math.max(t, b.slot.yb + b.h * 0.9); });
        return t;
      };
      const G = 60;                                                              // 重力（cqw/s²，故意放慢）
      const DEG = Math.PI / 180;
      const anims = parts.map((p, i) => {
        const cx0 = p.x + p.w / 2;
        let cx, Hc, w = p.w, h = p.h, rotCss;
        if (p.tall) {                                                            // 平躺在地板上（稍微歪一點）
          cx = Math.max(-14, Math.min(114, cx0 + (Math.random() - 0.5) * 16));
          const phi = (Math.random() - 0.5) * 6 * DEG;
          w = p.h; h = p.w;
          Hc = h / 2 + Math.abs(Math.sin(phi)) * w / 2;
          rotCss = (Math.random() < 0.5 ? 90 : -90) - phi / DEG;
        } else if (p.block) {
          const sl = p.slot;
          const lim = sl.L === 0 ? 12 : 24;                                       // 最底層傾斜小一點（不會插進地板）
          const side = (sl.x - MIDX) / 60;                                        // 小丘左半邊往左倒、右半邊往右倒的傾向
          const phiDeg = Math.max(-lim, Math.min(lim, (Math.random() - 0.5) * 2 * lim - side * 10));
          const phi = phiDeg * DEG;
          cx = sl.x;
          Hc = sl.yb + (h / 2) * Math.cos(phi) + (sl.L === 0 ? (w / 2) * Math.abs(Math.sin(phi)) : 0);
          rotCss = -phiDeg;
        } else {                                                                 // 小東西：落在附近的表面上
          cx = Math.max(-14, Math.min(114, cx0 + (Math.random() - 0.5) * 14));
          const top = surfaceAt(cx);
          const phiDeg = (Math.random() - 0.5) * 36;
          Hc = Math.max(h / 2, top - 1.2 + h / 2);
          rotCss = -phiDeg;
        }
        const drift = cx - cx0;
        const restY = FLOOR - Hc - (p.y + p.h / 2);                               // 中心要往下移動的距離
        const fall = Math.max(1, restY);
        const t = Math.sqrt(2 * fall / G) * 1000;
        const delay = p.tall ? Math.random() * 220 : (p.block ? p.slot.L * 260 + Math.random() * 380 : 1700 + Math.random() * 900);
        const base = getComputedStyle(p.e).transform;
        const b0s = base === "none" ? "" : base + " ";
        p.e.style.transformOrigin = "50% 50%";                                    // 以中心旋轉，落點才會和計算的一樣
        p.e.style.zIndex = p.tall ? 19 : (p.block ? 20 + p.slot.L * 20 + Math.floor(Math.random() * 10) : 200 + i);   // 上層的疊在前面
        p.rest = { cx, top: Hc - h / 2, thick: h, fw: w, big: p.big, rot: rotCss, layer: p.block ? p.slot.L : -1 };
        const spin = (Math.random() - 0.5) * 70;                                  // 掉落途中多轉一點，落地時轉回最後的角度
        const kf = [];
        const steps = 10;
        for (let j = 0; j <= steps; j++) {                                        // 自由落體：垂直位移與時間平方成正比；水平是被震飛的拋物線
          const q = j / steps;
          kf.push({ offset: q * 0.86, transform: `${b0s}translate(${drift * q * kL}px, ${restY * q * q * kL}px) rotate(${rotCss * q + spin * Math.sin(q * Math.PI)}deg)` });
        }
        kf.push({ offset: 0.93, transform: `${b0s}translate(${drift * kL}px, ${(restY - Math.min(1.2, fall * 0.04)) * kL}px) rotate(${rotCss * 1.06}deg)` });   // 落地小彈跳
        kf.push({ offset: 1, transform: `${b0s}translate(${drift * kL}px, ${restY * kL}px) rotate(${rotCss}deg)` });
        const an = p.e.animate(kf, { duration: t / 0.86, delay: Math.max(0, delay), easing: "linear", fill: "forwards" });
        p.endMs = Math.max(0, delay) + t / 0.86;
        if (p.block && i % 3 === 0) setTimeout(() => this.fxDust(cx, FLOOR - (Hc - h / 2), { n: 5, spread: 4, colors: ["#d0d0e0", "#8a8aa0", "#a8501a"] }), Math.max(0, delay) + t);
        if (p.block || p.tall) setTimeout(() => Sound.sfx("land", { v: p.big ? 0.8 : 0.45 }), Math.max(0, delay) + t);      // V1.15：石塊一塊塊落地
        else if (i % 2 === 0) setTimeout(() => Sound.sfx("debris", { n: 2, dur: 0.1 }), Math.max(0, delay) + t);
        return an.finished.catch(() => {});
      });
      this.ruins = parts.map((p) => Object.assign({ cls: p.e.className }, p.rest));   // 給測試檢查：每一塊的落點
      this.ruinsEls = parts.map((p) => p.e);
      this.ruinsFloor = FLOOR;
      // V1.11：崩塌期間的鏡頭晃動由小而大再變小（長度＝整個崩塌的時間）
      this.collapseMs = Math.max(1500, ...parts.map((p) => p.endMs || 0));
      this.camShake(this.collapseMs, 3.4, { env: "swell", hz: 24 });
      Sound.sfx("crack"); Sound.sfx("rumble", { dur: this.collapseMs / 1000 + 0.6 }); Sound.sfx("crumble", { dur: this.collapseMs / 1000, v: 0.8 });   // V1.15
      // 其餘角色跟著摔到最底下，落在廢墟堆的上面（不會被埋住）
      const survivors = others.map((p, i) => (async () => {
        const d = this.pieces[p.id];
        if (!d) return;
        const c = this.feet(this.cellCoord[p.position]);
        const x0 = p._dodgeX != null ? p._dodgeX : (parseFloat(d.style.left) || c.x), y0 = parseFloat(d.style.top) || c.y;
        await sleep(Math.max(0, (70 - y0) * 22) + 500 + i * 120);
        d.classList.add("moving", "falling");
        d.style.transition = "none";
        const x1 = Math.max(4, Math.min(96, x0 + (Math.random() - 0.5) * 6));
        const dist = Math.max(1, FLOOR - y0);
        await tween(Math.sqrt(2 * dist / G) * 1000 + 300, (q) => {
          d.style.left = cq(x0 + (x1 - x0) * q); d.style.top = cq(y0 + (FLOOR - y0) * q * q);
        }, EASE.lin);
        d.classList.remove("falling");
        d.style.top = cq(FLOOR);                                                   // 跌到地板上（圖層仍在廢墟之上）
        d.querySelector(".sprite").animate([{ transform: "scaleY(.5) scaleX(1.3)" }, { transform: "scaleY(1)" }], { duration: 320 });
        this.fxDust(x1, FLOOR - 0.4, { n: 10, spread: 5 });
        Sound.sfx("stun_land");
        d.classList.add("lying");
      })());
      await Promise.all(anims.concat(survivors));
      // 廢墟堆最後才穩定：把角色再放到最終的堆頂
      others.forEach((p) => { const d = this.pieces[p.id]; if (d) d.style.top = cq(FLOOR); });
      this.shake("shake");
      Sound.sfx("barrier");
      Sound.music(null, { fade: 1.2 });                                          // 塵埃落定：音樂收掉，只剩環境音
      for (let i = 0; i < 8; i++) this.fxSmoke(20 + Math.random() * 60, 66 + Math.random() * 8);
      await sleep(900);
      // 5. 爬起來、無語
      const bubbles = [];
      for (const p of others) {
        const d = this.pieces[p.id];
        if (!d) continue;
        d.classList.remove("lying");
        this.hop(d, 260, 1.2);
        Sound.sfx("wake");
        await sleep(160);
        bubbles.push(this.bubble(d, "……", false));
        Sound.sfx("talk", { f: 260, n: 3, delay: 0.1 });
      }
      await sleep(1700);
      bubbles.forEach((b) => b.remove());
    }

    /** V1.11：咚咚高速下墜的拖影：上方幾個半透明的殘影，很快淡出。 */
    thwompTrail(cell) {
      const c = this.cellCoord[cell];
      if (!c) return;
      const x = c.col * 10 + 5, y = c.row * 10 + 8.4 - 4.3;
      for (let i = 1; i <= 4; i++) {
        const g = el("div", "thwomp-trail", this.fx);
        g.appendChild(this.sprites.img("tiles", "thwomp"));
        g.style.left = cq(x); g.style.top = cq(y - i * 4.2);
        g.animate([{ opacity: 0.55 - i * 0.1 }, { opacity: 0 }], { duration: 160 + i * 40, easing: "ease-out", fill: "forwards" }).onfinish = () => g.remove();
      }
    }

    fxSmoke(x, y) {
      const s = el("div", "fx-smoke", this.fx);
      s.style.left = cq(x); s.style.top = cq(y);
      const sz = 4 + Math.random() * 6;
      s.style.width = s.style.height = cq(sz);
      s.animate([{ transform: "translate(-50%, -50%) scale(.3)", opacity: 0.9 }, { transform: `translate(-50%, -50%) translateY(${-3 * this.px()}px) scale(1.6)`, opacity: 0 }],
        { duration: 1400 + Math.random() * 600, easing: "ease-out", fill: "forwards" }).onfinish = () => s.remove();
    }

    destroy() {
      clearInterval(this.sproutTimer); this.sproutTimer = null;
      this.root.innerHTML = "";
      this.pieces = {}; this.pos = {}; this.qEls = {}; this.thwompEls = {}; this.sproutEls = {}; this.doorEls = {};
      this.previewEl = null; this.placementEl = null; this.cellTargetEls = [];
    }
  }

  window.BoardRenderers = window.BoardRenderers || {};
  window.BoardRenderers["2d"] = BoardRenderer2D;
})();
