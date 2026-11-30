/* 2D 像素棋盤渲染器（V1.0）。
 *
 * ── 渲染器介面（第二階段的 3D 版本需實作相同方法，遊戲邏輯與 API 完全不用改）──
 *   new Renderer(container, layout, {sprites, characters})
 *   render(state, {snap})      依後端狀態畫出棋盤、棋子、道具、屏障
 *   play(animationSteps)       播放後端回傳的 animation 清單（純視覺，狀態已結算）→ Promise
 *   destroy()
 *
 * layout 來自 /api/config：每格的 number / row / col / layer / kind，
 * 以及 stairs、pipes、vines。3D 版請由 row / col / layer 推算 x / y / z，
 * 格子編號、移動路線與傳送點位置不得改變。
 */
(function () {
  const SVGNS = "http://www.w3.org/2000/svg";
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const STAIR_AT = { 10: { row: 5, col: 9 }, 20: { row: 3, col: 0 }, 30: { row: 1, col: 9 } };

  function el(tag, cls, parent) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (parent) parent.appendChild(e);
    return e;
  }
  function svg(tag, attrs, parent) {
    const e = document.createElementNS(SVGNS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, v));
    if (parent) parent.appendChild(e);
    return e;
  }

  class BoardRenderer2D {
    constructor(container, layout, opts) {
      this.root = container;
      this.layout = layout;
      this.sprites = opts.sprites;
      this.characters = opts.characters;      // 依玩家編號排列的角色 id
      this.colors = opts.colors || {};        // 角色 id -> 識別色
      this.cellCoord = {};
      layout.cells.forEach((c) => { this.cellCoord[c.number] = { row: c.row, col: c.col }; });
      this.pos = {};                          // 目前「畫面上」的棋子座標（動畫期間可與狀態不同）
      this.pieces = {};
      this.activeId = null;
      this.build();
    }

    // ---------------- 建立靜態棋盤 ----------------
    build() {
      const root = this.root;
      root.innerHTML = "";
      const L = this.layout;
      const byRC = {};
      L.cells.forEach((c) => { byRC[c.row + "," + c.col] = c; });
      const stairs = {};
      L.stairs.forEach((s) => { stairs[s.row + "," + s.col] = s; });

      const grid = el("div", "grid", root);
      for (let r = 0; r < L.rows; r++) {
        for (let c = 0; c < L.cols; c++) {
          const t = el("div", "tile", grid);
          t.dataset.row = r; t.dataset.col = c;
          const cell = byRC[r + "," + c];
          if (cell) {
            t.classList.add("cell", "kind-" + cell.kind);
            t.dataset.cell = cell.number;
            if (cell.kind === "start") t.classList.add("start");
            if (cell.kind === "goal") t.classList.add("goal");
          } else if (stairs[r + "," + c]) {
            t.classList.add("stair");
            if (c === 0) t.classList.add("flip");
          }
        }
      }

      this.buildLinks();

      const labels = el("div", "labels", root);
      L.cells.forEach((cell) => {
        const x = cell.col * 10, y = cell.row * 10;
        const n = el("div", "lbl-num", labels);
        n.textContent = cell.number;
        n.style.left = x + "cqw"; n.style.top = y + "cqw";
        const chipText = {
          pipe_in: `管道→${cell.link}`, pipe_out: `管道出口`,
          vine_in: `藤蔓→${cell.link}`, vine_out: `藤蔓出口`,
        }[cell.kind];
        if (chipText) {
          const chip = el("div", "lbl-chip " + (cell.kind.startsWith("vine") ? "vine " : "") + (cell.kind.endsWith("out") ? "out" : "in"), labels);
          chip.style.left = x + "cqw"; chip.style.top = (y + 7.4) + "cqw";
          el("span", "", chip).textContent = chipText;
        }
        if (cell.kind === "start") {
          const f = this.sprites.img("tiles", "flag", "lbl-sprite");
          f.style.left = (x + 0.2) + "cqw"; f.style.top = (y + 2.2) + "cqw";
          labels.appendChild(f);
          const t = el("div", "lbl-start", labels);
          t.textContent = "起點"; t.style.left = x + "cqw"; t.style.top = (y + 7.6) + "cqw";
        }
        if (cell.kind === "goal") {
          const c = this.sprites.img("tiles", "castle", "lbl-sprite");
          c.style.width = "8cqw"; c.style.height = "8cqw";
          c.style.left = (x + 1) + "cqw"; c.style.top = (y + 0.6) + "cqw";
          labels.appendChild(c);
          const t = el("div", "lbl-goal", labels);
          t.textContent = "終點城堡"; t.style.left = x + "cqw"; t.style.top = (y + 8.2) + "cqw";
          t.style.color = "#ffd23f"; t.style.textShadow = ".2cqw .2cqw 0 #000";
        }
      });

      this.tokens = el("div", "tokens", root);
    }

    buildLinks() {
      const L = this.layout;
      const s = svg("svg", { class: "links", viewBox: "0 0 1000 700", preserveAspectRatio: "none", "shape-rendering": "crispEdges" }, this.root);
      const cx = (n) => (this.cellCoord[n].col + 0.5) * 100;
      const cy = (n) => (this.cellCoord[n].row + 0.5) * 100;

      // 藤蔓（向上）：入口在下、出口在上，鋸齒莖 + 葉片
      L.vines.forEach((v) => {
        const x = cx(v.from), yb = cy(v.from) + 8, yt = cy(v.to) - 6;
        const pts = [];
        let i = 0;
        for (let y = yb; y >= yt; y -= 20, i++) pts.push([x + [0, 9, 0, -9][i % 4], y]);
        const d = "M" + pts.map((p) => p.join(",")).join(" L");
        svg("path", { d, fill: "none", stroke: "#0f4a1f", "stroke-width": 13, "stroke-linejoin": "round" }, s);
        svg("path", { d, fill: "none", stroke: "#38c85a", "stroke-width": 7, "stroke-linejoin": "round" }, s);
        pts.forEach((p, k) => {
          if (k % 2 === 1) {
            const dir = (k % 4 === 1) ? 1 : -1;
            svg("rect", { x: p[0] + (dir > 0 ? 4 : -18), y: p[1] - 5, width: 14, height: 9, fill: "#38c85a", stroke: "#0f4a1f", "stroke-width": 3 }, s);
          }
        });
        svg("rect", { x: x - 12, y: yt - 8, width: 24, height: 10, fill: "#b8f060", stroke: "#0f4a1f", "stroke-width": 3 }, s);
      });

      // 管道（向下）：入口在上、出口在下
      L.pipes.forEach((p) => {
        const x = cx(p.from), y1 = cy(p.from) - 6, y2 = cy(p.to) + 6;
        svg("rect", { x: x - 17, y: y1, width: 34, height: y2 - y1, fill: "#2fc04a", stroke: "#0d2b12", "stroke-width": 5 }, s);
        svg("rect", { x: x - 11, y: y1, width: 7, height: y2 - y1, fill: "#8cf29a" }, s);
        svg("rect", { x: x + 8, y: y1, width: 6, height: y2 - y1, fill: "#1c8a32" }, s);
        // 入口大管口
        svg("rect", { x: x - 24, y: y1 - 6, width: 48, height: 20, fill: "#2fc04a", stroke: "#0d2b12", "stroke-width": 5 }, s);
        svg("rect", { x: x - 16, y: y1 - 1, width: 32, height: 8, fill: "#0d2b12" }, s);
        svg("rect", { x: x - 19, y: y1 - 3, width: 6, height: 14, fill: "#8cf29a" }, s);
        // 出口小管口
        svg("rect", { x: x - 22, y: y2 - 12, width: 44, height: 16, fill: "#2fc04a", stroke: "#0d2b12", "stroke-width": 5 }, s);
        svg("rect", { x: x - 16, y: y2 - 9, width: 6, height: 10, fill: "#8cf29a" }, s);
      });
    }

    // ---------------- 座標 ----------------
    anchor(coord) {   // 回傳格子中的「腳底」位置（單位 cqw）
      return { x: coord.col * 10 + 5, y: coord.row * 10 + 8.4 };
    }

    // ---------------- 渲染狀態 ----------------
    render(state, opts) {
      opts = opts || {};
      this.activeId = state.phase === "game_over" ? null : state.current_player;
      state.players.forEach((p) => {
        if (!this.pieces[p.id]) this.createPiece(p);
        this.pos[p.id] = Object.assign({}, this.cellCoord[p.position]);
      });
      Object.keys(this.pieces).forEach((id) => {
        if (!state.players.some((p) => String(p.id) === String(id))) {
          this.pieces[id].remove(); delete this.pieces[id]; delete this.pos[id];
        }
      });
      this.renderTokens(state);
      this.layoutPieces(opts.snap);
    }

    createPiece(p) {
      const d = el("div", "piece", this.tokens);
      d.appendChild(this.sprites.img("characters", p.character));
      const tag = el("div", "tag", d);
      tag.textContent = "P" + (p.id + 1);
      tag.style.background = this.colors[p.character] || "#555";
      tag.style.color = p.character === "yellow" ? "#231815" : "#fff";
      tag.style.textShadow = p.character === "yellow" ? "none" : "";
      this.pieces[p.id] = d;
    }

    renderTokens(state) {
      // 道具方塊與屏障每次重畫（數量很少）；棋子保留 DOM 以便平滑移動
      this.tokens.querySelectorAll(".token").forEach((t) => t.remove());
      state.item_cells.forEach((n) => {
        const c = this.cellCoord[n];
        const t = el("div", "token qblock", this.tokens);
        t.dataset.cell = n;
        t.title = `第 ${n} 格：道具方塊`;
        t.appendChild(this.sprites.img("tiles", "qblock"));
        t.style.left = (c.col * 10 + 7.6) + "cqw";
        t.style.top = (c.row * 10 + 4.4) + "cqw";
      });
      state.barriers.forEach((b) => {
        const c = this.cellCoord[b.cell];
        const t = el("div", "token barrier", this.tokens);
        t.dataset.cell = b.cell;
        t.title = `第 ${b.cell} 格：屏障（玩家${b.owner + 1} 放置）`;
        t.appendChild(this.sprites.img("tiles", "barrier"));
        t.style.left = (c.col * 10 + 5) + "cqw";
        t.style.top = (c.row * 10 + 5.6) + "cqw";
      });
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
          const a = this.anchor(this.pos[id]);
          if (snap) d.style.transition = "none";
          d.style.left = (a.x + offs[i][0]) + "cqw";
          d.style.top = (a.y + offs[i][1]) + "cqw";
          d.classList.toggle("active", String(id) === String(this.activeId));
          d.classList.toggle("crowd", ids.length > 2);
          if (snap) { void d.offsetWidth; d.style.transition = ""; }
        });
      });
    }

    // ---------------- 動畫（純視覺；狀態已由後端結算） ----------------
    cellPath(from, to) {
      const path = [];
      const dir = to > from ? 1 : -1;
      for (let n = from; n !== to; n += dir) {
        const lo = Math.min(n, n + dir);
        if (lo % 10 === 0 && STAIR_AT[lo]) path.push(STAIR_AT[lo]);   // 經過連接層與層的台階
        path.push(this.cellCoord[n + dir]);
      }
      return path;
    }

    async play(steps) {
      for (const s of steps || []) {
        try {
          if (s.type === "move") await this.playMove(s);
          else if (s.type === "swap") await this.playSwap(s);
          else if (s.type === "pickup" || s.type === "barrier") await sleep(180);
        } catch (e) { /* 動畫失敗不得影響遊戲 */ }
      }
    }

    async playMove(s) {
      const d = this.pieces[s.player];
      if (!d) return;
      if (s.kind === "vine") {
        d.classList.add("slow");
        this.pos[s.player] = Object.assign({}, this.cellCoord[s.to]);
        this.layoutPieces();
        await sleep(780);
        d.classList.remove("slow");
      } else if (s.kind === "pipe") {
        d.classList.add("warp");
        await sleep(280);
        this.pos[s.player] = Object.assign({}, this.cellCoord[s.to]);
        d.style.transition = "none";
        this.layoutPieces();
        void d.offsetWidth;
        d.style.transition = "";
        await sleep(120);
        d.classList.remove("warp");
        await sleep(300);
      } else {
        const path = this.cellPath(s.from, s.to);
        const dt = path.length > 8 ? 95 : 170;
        for (const c of path) {
          this.pos[s.player] = Object.assign({}, c);
          this.layoutPieces();
          await sleep(dt);
        }
      }
    }

    async playSwap(s) {
      const ds = s.moves.map((m) => this.pieces[m.player]).filter(Boolean);
      ds.forEach((d) => d.classList.add("slow"));
      s.moves.forEach((m) => { this.pos[m.player] = Object.assign({}, this.cellCoord[m.to]); });
      this.layoutPieces();
      await sleep(780);
      ds.forEach((d) => d.classList.remove("slow"));
    }

    destroy() { this.root.innerHTML = ""; this.pieces = {}; this.pos = {}; }
  }

  window.BoardRenderers = window.BoardRenderers || {};
  window.BoardRenderers["2d"] = BoardRenderer2D;
})();
