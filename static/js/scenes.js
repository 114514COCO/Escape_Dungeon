/* V1.7 場景：
 *   PixelFont   —— 5x7 點陣字（8-bit 風格標題，程式繪製，不用外部字型）
 *   Transition  —— 黑色小方塊由左至右冒出、變大填滿畫面 →（可選）標題卡 → 依出現順序縮小消失
 *   SelectScene —— 晴天地面的選角畫面＋開始後的過場（水管冒出、金幣山、隱形磚塊、掉進空隙）
 *   EndingScene —— 雲上的結局：爬上藤蔓、白色城堡、金幣山上跳舞、升旗、彩帶與彈跳的無敵星星
 * 所有場景都是純前端表演，不影響遊戲狀態。 */
(function () {
  const W = 1280, H = 720;
  const ABORT = { abort: true };
  const EASE = {
    lin: (t) => t, out: (t) => 1 - Math.pow(1 - t, 3), in: (t) => t * t,
    inout: (t) => (t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
  };
  const $ = (id) => document.getElementById(id);
  function div(cls, parent, style) {
    const d = document.createElement("div");
    if (cls) d.className = cls;
    if (style) Object.assign(d.style, style);
    if (parent) parent.appendChild(d);
    return d;
  }

  // =====================================================================
  // 點陣字
  // =====================================================================
  const GLYPHS = {
    A: ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    B: ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    C: ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    D: ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    E: ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    F: ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    G: ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
    H: ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    I: ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    J: ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    K: ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    L: ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    M: ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    N: ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    O: ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    P: ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    Q: ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    R: ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    S: ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    T: ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    U: ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    V: ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    W: ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    X: ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    Y: ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    Z: ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    0: ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    1: ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    2: ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    3: ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    4: ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "x": ["00000", "00000", "10001", "01010", "00100", "01010", "10001"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
  };
  const PixelFont = {
    /** 回傳一個以點陣字畫好的 canvas；scale＝每個點的像素大小。 */
    canvas(text, scale, color) {
      const s = scale || 4, gap = 1;
      const chars = [...text];
      const w = chars.length * (5 + gap) - gap, h = 7;
      const c = document.createElement("canvas");
      c.width = w * s; c.height = h * s;
      c.className = "pixel-text";
      c.dataset.text = text;
      const ctx = c.getContext("2d");
      ctx.fillStyle = color || "#fff";
      chars.forEach((ch, i) => {
        const g = GLYPHS[ch] || GLYPHS[ch.toUpperCase()] || GLYPHS[" "];
        g.forEach((row, y) => { for (let x = 0; x < 5; x++) if (row[x] === "1") ctx.fillRect((i * (5 + gap) + x) * s, y * s, s, s); });
      });
      return c;
    },
  };

  // =====================================================================
  // 共用：可中止的計時、補間與角色
  // =====================================================================
  class Runner {
    constructor() { this.dead = false; }
    check() { if (this.dead) throw ABORT; }
    sleep(ms) {
      return new Promise((res, rej) => setTimeout(() => (this.dead ? rej(ABORT) : res()), ms));
    }
    tween(ms, fn, ease) {
      ease = ease || EASE.inout;
      return new Promise((res, rej) => {
        const t0 = performance.now();
        const f = (now) => {
          if (this.dead) { rej(ABORT); return; }
          const k = Math.min(1, (now - t0) / ms);
          fn(ease(k), k);
          if (k < 1) requestAnimationFrame(f); else res();
        };
        requestAnimationFrame(f);
      });
    }
  }

  class Actor {
    constructor(parent, char, scale) {
      this.char = char;
      this.sc = scale || 3;
      this.el = div("actor", parent);
      this.el.dataset.char = char;
      this.img = Sprites.img("characters", char);
      this.el.appendChild(this.img);
      this.el.style.width = (32 * this.sc) + "px";
      this.x = 0; this.y = 0; this.face = 1; this._pose = "stand"; this.rot = 0;
    }
    pose(p) {
      if (p === this._pose) return;
      this._pose = p;
      let src;
      if (p === "stand") src = Sprites.url("characters", this.char);
      else if (p[0] === "w") src = Sprites.url("walk", `${this.char}_${p[1]}`);
      else if (p[0] === "c") src = Sprites.url("climb", `${this.char}_${p[1]}`);
      if (src) this.img.src = src;
    }
    at(x, y) { this.x = x; this.y = y; this.draw(); return this; }
    draw() {
      this.el.style.left = this.x.toFixed(1) + "px";
      this.el.style.top = this.y.toFixed(1) + "px";
      this.img.style.transform = `scaleX(${this.face}) rotate(${this.rot}deg)`;
    }
    get head() { return this.y - 32 * this.sc; }
  }

  function bubble(parent, text, x, y, cls) {
    const b = div("sbubble" + (cls ? " " + cls : ""), parent, { left: x + "px", top: y + "px" });
    b.textContent = text;
    return b;
  }
  function attachBubble(parent, actor, text, cls) {
    const b = bubble(parent, text, actor.x, actor.head - 14, cls);
    let alive = true;
    const f = () => { if (!alive) return; b.style.left = actor.x + "px"; b.style.top = (actor.head - 14) + "px"; requestAnimationFrame(f); };
    f();
    return { remove() { alive = false; b.remove(); }, el: b };
  }
  function puff(parent, x, y, n, color) {
    for (let i = 0; i < (n || 8); i++) {
      const p = div("spuff", parent, { left: x + "px", top: y + "px", background: color || "#fff" });
      const a = Math.random() * Math.PI * 2, r = 30 + Math.random() * 50, sz = 14 + Math.random() * 18;
      p.style.width = p.style.height = sz + "px";
      p.animate([{ transform: "translate(-50%, -50%) scale(.4)", opacity: 1 },
        { transform: `translate(calc(-50% + ${Math.cos(a) * r}px), calc(-50% + ${Math.sin(a) * r - 10}px)) scale(1.2)`, opacity: 0 }],
      { duration: 520 + Math.random() * 300, easing: "ease-out", fill: "forwards" }).onfinish = () => p.remove();
    }
  }

  /** 固定 1280x720 的邏輯畫面，依視窗高度等比縮放；寬螢幕會看到更寬的範圍。 */
  function fitStage(stage) {
    const sc = Math.min(window.innerHeight / H, window.innerWidth / 960);
    const vw = window.innerWidth / sc;
    stage.style.width = vw + "px";
    stage.style.height = H + "px";
    stage.style.transform = `translate(0, -50%) scale(${sc})`;
    return { sc, vw };
  }

  function coinEl(parent, x, y, size) {
    const c = div("scoin", parent, { left: x + "px", top: y + "px", width: (size || 36) + "px" });
    c.appendChild(Sprites.img("scene", "coin_0"));
    return c;
  }
  let coinFrame = 0, coinTimer = null;
  function startCoinSpin() {
    if (coinTimer) return;
    const urls = [0, 1, 2, 1].map((f) => Sprites.url("scene", "coin_" + f));
    coinTimer = setInterval(() => {
      coinFrame = (coinFrame + 1) % 4;
      document.querySelectorAll(".scoin img").forEach((im) => { im.src = urls[coinFrame]; });
    }, 130);
  }

  // =====================================================================
  // 轉場：黑色小方塊
  // =====================================================================
  const Transition = (() => {
    let cv = null, ctx = null, grid = null, raf = null;
    const GROW = 260;
    function setup() {
      const box = $("transition");
      box.hidden = false;
      cv = box.querySelector("canvas");
      const dpr = window.devicePixelRatio || 1;
      cv.width = Math.ceil(window.innerWidth * dpr); cv.height = Math.ceil(window.innerHeight * dpr);
      ctx = cv.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const S = Math.ceil(Math.max(window.innerWidth, window.innerHeight) / 18);
      const cols = Math.ceil(window.innerWidth / S), rows = Math.ceil(window.innerHeight / S);
      const per = 950 / cols;
      grid = { S, cols, rows, delay: (c, r) => c * per + ((r * 7 + c * 3) % 5) * 22, total: cols * per + 5 * 22 + GROW };
    }
    function draw(t, growing) {
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      ctx.fillStyle = "#000";
      const { S, cols, rows, delay } = grid;
      for (let c = 0; c < cols; c++) for (let r = 0; r < rows; r++) {
        let k = Math.max(0, Math.min(1, (t - delay(c, r)) / GROW));
        k = growing ? EASE.out(k) : 1 - EASE.in(k);
        if (k <= 0) continue;
        const sz = (S + 1) * k;
        ctx.fillRect(c * S + (S - sz) / 2, r * S + (S - sz) / 2, sz, sz);
      }
    }
    function run(growing) {
      return new Promise((res) => {
        const t0 = performance.now();
        const f = (now) => {
          const t = now - t0;
          draw(t, growing);
          if (t < grid.total) raf = requestAnimationFrame(f); else { draw(grid.total + 1, growing); res(); }
        };
        raf = requestAnimationFrame(f);
      });
    }
    /** 方塊冒出填滿畫面；opts.players（角色 id 陣列）有給時，接著顯示「ESCAPE DUNGEON」標題卡。 */
    async function cover(opts) {
      opts = opts || {};
      cancelAnimationFrame(raf);
      setup();
      $("transition").classList.add("busy");
      await run(true);
      const card = $("transition-card");
      card.innerHTML = "";
      if (opts.players) {
        card.appendChild(PixelFont.canvas("ESCAPE DUNGEON", 9, "#fff"));
        const lives = div("tr-lives", card);
        opts.players.forEach((ch) => {
          const row = div("tr-life", lives);
          row.dataset.char = ch;
          row.appendChild(Sprites.img("characters", ch));
          row.appendChild(PixelFont.canvas("x 1", 6, "#fff"));
        });
        card.hidden = false;
        await new Promise((r) => setTimeout(r, opts.hold || 2200));
      }
    }
    async function reveal() {
      $("transition-card").hidden = true;
      setup();
      await run(false);
      $("transition").hidden = true;
      $("transition").classList.remove("busy");
    }
    function clear() { cancelAnimationFrame(raf); $("transition").hidden = true; $("transition-card").hidden = true; $("transition").classList.remove("busy"); }
    return { cover, reveal, clear };
  })();

  // =====================================================================
  // 選角場景（晴天地面）
  // =====================================================================
  const GROUND = 600;            // 地面（腳底）y
  const PIPE_X = 150, PIPE_TOP = 470;
  const GAP0 = 1500, GAP1 = 1760; // 空隙
  const BLOCK = { x: 1560, y: 416 }; // 隱形磚塊中心
  const AIR_X = [400, 560, 720, 880], AIR_Y = 360;    // 四位角色置中排列（畫面中心 x=640）
  const LAND_X = [800, 710, 620, 530];
  const T = 64;                                        // 地面圖塊顯示大小（32px 圖 x2）

  const SelectScene = (() => {
    let stage, world, mid, layers = [], actors = {}, cam = 640, camTarget = 640, vw = W, raf = null, runner = null, onPick = null;
    let shakeUntil = 0;

    function groundSeg(x0, x1) {
      // 草皮一排＋泥土分成兩個元素：泥土不會再從草皮上方（透明的草尖之間）露出來
      const g = div("sg-ground", mid, { left: x0 + "px", top: (GROUND - 12) + "px", width: (x1 - x0) + "px", height: (H - GROUND + 300) + "px" });
      const top = div("sg-top", g); top.style.backgroundImage = `url(${Sprites.url("scene", "ground_top")})`;
      const fill = div("sg-fill", g); fill.style.backgroundImage = `url(${Sprites.url("scene", "ground_fill")})`;
      return g;
    }
    function band(layer, name, y, h, cls) {
      const b = div("sband " + (cls || ""), layer, { top: y + "px", height: h + "px" });
      b.style.backgroundImage = `url(${Sprites.url("scene", name)})`;
      b.style.backgroundSize = `${h * 128 / (name === "forest_mid" ? 80 : 72)}px ${h}px`;
      return b;
    }

    function build(chars) {
      stage = $("sel-stage");
      stage.innerHTML = "";
      world = div("sworld", stage);
      const sky = div("slayer sky", world); div("ssky", sky);
      // 遠景：雲（最慢）、遠方樹林、近一點的樹林、零星的樹（視差由遠到近）
      layers = [];
      const Lc = div("slayer", world), Lf = div("slayer", world), Lm = div("slayer", world), Lt = div("slayer", world);
      layers.push([Lc, 0.12], [Lf, 0.22], [Lm, 0.42], [Lt, 0.62]);
      [[40, 70, 2], [420, 140, 1.5], [820, 60, 2.5], [1250, 120, 2], [1700, 80, 1.5], [2150, 150, 2.5], [2650, 70, 2]].forEach(([x, y, sc]) => {
        const c = Sprites.img("scene", "cloud", "scloud"); c.style.left = x + "px"; c.style.top = y + "px"; c.style.width = (64 * sc) + "px"; Lc.appendChild(c);
      });
      band(Lf, "forest_far", GROUND - 250, 216, "far");
      band(Lm, "forest_mid", GROUND - 190, 200, "mid");
      [[-200, 1.6], [380, 1.8], [980, 1.5], [1500, 1.9], [2100, 1.6], [2700, 1.8]].forEach(([x, sc]) => {
        const t = Sprites.img("scene", "tree_mid", "stree"); t.style.left = x + "px"; t.style.width = (64 * sc) + "px"; t.style.top = (GROUND - 112 * sc + 10) + "px"; Lt.appendChild(t);
      });
      mid = div("slayer mid", world);
      // 空隙（洞）：比地面更深的泥土，越往下越暗；上方沒有任何草叢
      const pit = div("spit", mid, { left: GAP0 + "px", width: (GAP1 - GAP0) + "px", top: GROUND + "px", height: (H - GROUND + 300) + "px" });
      pit.style.backgroundImage = `linear-gradient(#0000, #0008 35%, #000 75%), url(${Sprites.url("scene", "pit_fill")})`;
      // 浮空方塊平台與旋轉的金幣（取代原本的金幣山）
      [[1880, 430, 3], [2120, 330, 4], [2420, 250, 3], [2640, 380, 4], [2950, 300, 3]].forEach(([x, y, n]) => {
        for (let i = 0; i < n; i++) {
          const b = Sprites.img("tiles", "brick", "sbrick"); b.style.left = (x + i * 48) + "px"; b.style.top = y + "px"; mid.appendChild(b);
          coinEl(mid, x + i * 48 + 6, y - 50, 36);
        }
      });
      [[2010, 220], [2060, 190], [2110, 175], [2160, 190], [2210, 220]].forEach(([x, y]) => coinEl(mid, x, y, 32));
      // 水管：下半段被地面擋住，看起來是從地底伸出來
      const pipe = div("spipe", mid, { left: (PIPE_X - 64) + "px", top: PIPE_TOP + "px" });
      const cap = Sprites.img("tiles", "pipe_cap", "spipe-cap"); pipe.appendChild(cap);
      const body = div("spipe-body", pipe); body.style.backgroundImage = `url(${Sprites.url("tiles", "pipe_body")})`;
      // 地面（在水管與角色前面）
      groundSeg(-1600, GAP0);
      groundSeg(GAP1, 4600);
      div("spit-edge left", mid, { left: (GAP0 - 18) + "px", top: (GROUND + 14) + "px" });
      div("spit-edge right", mid, { left: GAP1 + "px", top: (GROUND + 14) + "px" });
      [[-240, 1], [300, 1.2], [1040, 1], [1250, 1.3], [1900, 1.1], [2500, 1], [3000, 1.2]].forEach(([x, sc]) => {
        if (x + 64 * sc > GAP0 - 60 && x < GAP1 + 60) return;          // 空隙上方不放草叢
        const b = Sprites.img("scene", "bush", "sbush"); b.style.left = x + "px"; b.style.width = (64 * 2 * sc) + "px"; b.style.top = (GROUND - 28 * 2 * sc + 8) + "px"; mid.appendChild(b);
      });
      // 空中的四位角色（站在小雲上，置中）
      actors = {};
      chars.forEach((ch, i) => {
        const c = Sprites.img("scene", "cloud", "sair-cloud"); c.style.left = AIR_X[i] + "px"; c.style.top = (AIR_Y - 14) + "px"; c.dataset.char = ch.id; mid.appendChild(c);
        const a = new Actor(mid, ch.id, 3);
        a.el.classList.add("sel-char");
        a.el.setAttribute("role", "button");
        a.el.title = `選擇 ${ch.name}`;
        a.el.style.animationDelay = (i * 0.2) + "s";
        a.at(AIR_X[i], AIR_Y);
        const lbl = div("sair-label", mid, { left: AIR_X[i] + "px", top: (AIR_Y + 54) + "px" });
        lbl.dataset.char = ch.id;
        lbl.innerHTML = `<b>${ch.name}</b><small>${ch.tag}</small>`;
        a.cloud = c; a.label = lbl;
        a.el.addEventListener("click", (e) => { e.stopPropagation(); if (onPick) onPick(ch.id); });
        actors[ch.id] = a;
      });
      cam = camTarget = 640;
      startCoinSpin();
    }

    let lastT = 0;
    function frame(now) {
      const dt = lastT ? Math.min(0.05, (now - lastT) / 1000) : 0.016;
      lastT = now;
      cam += (camTarget - cam) * (1 - Math.exp(-dt * CAM_K));            // 鏡頭平滑跟隨（速度與更新率無關）
      let sx = 0, sy = 0;
      if (performance.now() < shakeUntil) { sx = (Math.random() - 0.5) * 10; sy = (Math.random() - 0.5) * 8; }
      const left = cam - vw / 2;
      world.style.transform = `translate(${(-left + sx).toFixed(1)}px, ${sy.toFixed(1)}px)`;
      world.firstChild.style.transform = `translateX(${left.toFixed(1)}px)`;                    // 天空不動
      layers.forEach(([L, f]) => { L.style.transform = `translateX(${(left * (1 - f)).toFixed(1)}px)`; });
      raf = requestAnimationFrame(frame);
    }
    const CAM_K = 2.4;
    const camNear = (x, tol) => Math.abs(cam - x) < (tol || 24);
    function resize() { if (stage) vw = fitStage(stage).vw; }

    function open(chars, pickCb) {
      stop();
      onPick = pickCb;
      build(chars);
      resize();
      window.addEventListener("resize", resize);
      lastT = 0;
      raf = requestAnimationFrame(frame);
    }
    function stop() {
      if (runner) runner.dead = true;
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
    }
    /** 選角時：被選到的角色先做出各自的動作（赤帽：和平手勢、翠帽：嚇一跳、公主：敬禮、小小礦工：小跳步），再「噗」一聲消失。 */
    const GESTURE_MS = 950;
    function gesture(a) {
      const token = (a.gestureToken = (a.gestureToken || 0) + 1);
      a.el.classList.add("gesturing");
      const id = a.char;
      if (id === "red" || id === "green" || id === "pink") a.img.src = Sprites.url("gesture", id);
      const anim = (kf, ms) => a.img.animate(kf, { duration: ms || GESTURE_MS, easing: "ease-out" });
      if (id === "red") {                                  // 和平手勢：彈一下、停住
        anim([{ transform: "translateY(0) scale(1)" }, { transform: "translateY(-10px) scale(1.08)", offset: .2 }, { transform: "translateY(0) scale(1)", offset: .4 }, { transform: "translateY(0) scale(1)" }]);
        const sp = bubble(mid, "✌", a.x + 40, a.head + 6, "mini");
        setTimeout(() => sp.remove(), GESTURE_MS);
      } else if (id === "green") {                         // 嚇一跳：猛然跳起、抖動，頭上冒「！」
        anim([{ transform: "translateY(0)" }, { transform: "translateY(-46px)", offset: .22 }, { transform: "translate(-3px, -30px)", offset: .34 }, { transform: "translate(3px, -16px)", offset: .46 },
          { transform: "translate(-2px, 0)", offset: .62 }, { transform: "translate(0, 0)" }]);
        const ex = bubble(mid, "！", a.x, a.head - 30, "exclaim");
        setTimeout(() => ex.remove(), GESTURE_MS);
      } else if (id === "pink") {                          // 敬禮：手舉到額頭，稍微挺直
        anim([{ transform: "scaleY(1)" }, { transform: "scaleY(1.06) translateY(-4px)", offset: .25 }, { transform: "scaleY(1.04) translateY(-3px)", offset: .8 }, { transform: "scaleY(1)" }]);
      } else {                                             // 小幅度跳一跳
        anim([{ transform: "translateY(0)" }, { transform: "translateY(-16px)", offset: .16 }, { transform: "translateY(0)", offset: .32 },
          { transform: "translateY(-16px)", offset: .5 }, { transform: "translateY(0)", offset: .66 }, { transform: "translateY(-12px)", offset: .82 }, { transform: "translateY(0)" }]);
      }
      return new Promise((res) => setTimeout(() => {
        if (a.gestureToken === token) { a.img.src = Sprites.url("characters", id); a.el.classList.remove("gesturing"); }
        res(a.gestureToken === token);
      }, GESTURE_MS));
    }
    function setTaken(id, taken) {
      const a = actors[id];
      if (!a) return;
      const was = a.el.classList.contains("taken") || a.el.classList.contains("picking");
      if (taken && !was) {
        a.el.classList.add("picking");
        gesture(a).then((ok) => {
          if (!ok || !a.el.classList.contains("picking")) return;
          a.el.classList.remove("picking");
          a.el.classList.add("taken"); a.cloud.classList.add("taken"); a.label.classList.add("taken");
          puff(mid, a.x, a.y - 48, 10);
        });
      } else if (!taken && was) {
        a.gestureToken = (a.gestureToken || 0) + 1;
        a.img.src = Sprites.url("characters", id);
        a.el.classList.remove("picking", "taken", "gesturing"); a.cloud.classList.remove("taken"); a.label.classList.remove("taken");
        a.el.animate([{ transform: "translate(-50%, -100%) scale(.2)" }, { transform: "translate(-50%, -100%) scale(1)" }], { duration: 260, easing: "ease-out" });
      }
    }

    /** 第一位角色看到金幣時說的話（依角色與隊伍組成而定）。 */
    function firstLine(order) {
      const has = (c) => order.includes(c);
      switch (order[0]) {
        case "red": return { text: has("pink") ? "就當是獻給妳的彩禮了！" : "快看！我們要發財啦！" };
        case "green": return { text: has("red") ? "亮晶晶！哥你快看！" : "看那邊，好多金幣！" };
        case "pink": return { text: has("yellow") ? "搬！蘑菇頭快搬！搬金幣！" : "我們王國也是富裕起來了！" };
        default: return { text: order.length > 2 ? "誰都別跟我搶呀！" : "呀～～～～！", cls: "shriek" };   // 小小礦工：高音
      }
    }

    /** 全員選好後，沒被選到的角色連同腳下的雲一起消失；重選時再出現。 */
    function setGone(id, gone) {
      const a = actors[id];
      if (!a) return;
      const was = a.el.classList.contains("gone");
      if (gone === was) return;
      [a.el, a.cloud, a.label].forEach((e) => e.classList.toggle("gone", gone));
      if (gone) { puff(mid, a.x, a.y - 48, 8); puff(mid, a.x, a.y + 10, 8); }
      else a.el.animate([{ transform: "translate(-50%, -100%) scale(.2)" }, { transform: "translate(-50%, -100%) scale(1)" }], { duration: 260, easing: "ease-out" });
    }

    /** 開始後的過場。order＝依選擇順序的角色 id。 */
    async function playCutscene(order) {
      runner = new Runner();
      const R = runner;
      const n = order.length;
      const team = order.map((id) => new Actor(mid, id, 3));
      team.forEach((a) => { a.el.classList.add("team"); a.at(PIPE_X, GROUND + 10); a.el.style.zIndex = 3; });
      try {
        await R.sleep(400);
        // 1. 從水管冒出來、往右跳出：不論幾人，總時長固定（人多時間隔較短）
        const ONE = 380 + 100 + 650, TOTAL = 3000;
        const gap = n > 1 ? (TOTAL - ONE) / (n - 1) : 0;
        await Promise.all(team.map((a, i) => (async () => {
          await R.sleep(i * gap);
          await R.tween(380, (k) => a.at(PIPE_X, GROUND + 10 + (PIPE_TOP - GROUND - 10) * k), EASE.out);
          await R.sleep(100);
          const x0 = PIPE_X, y0 = PIPE_TOP, x1 = LAND_X[i];
          a.el.style.zIndex = 6;
          await R.tween(650, (k) => a.at(x0 + (x1 - x0) * k, y0 + (GROUND - y0) * k - Math.sin(k * Math.PI) * 170), EASE.lin);
          puff(mid, x1, GROUND - 6, 5, "#f0e0c0");
        })()));
        // 2. 很快接著鏡頭右移（速度略慢），看浮空平台上的金幣
        await R.sleep(150);
        camTarget = 2300;
        while (!camNear(2300, 40)) { R.check(); await R.sleep(50); }
        await R.sleep(900);
        // 3. 拉回來，鏡頭一到位就由第一位說話
        camTarget = 760;
        while (!camNear(760, 60)) { R.check(); await R.sleep(50); }
        const line = firstLine(order);
        const b1 = attachBubble(mid, team[0], line.text, line.cls);
        await R.sleep(1900);
        b1.remove();
        // 4. 一起跑過去
        const SPEED = 380;
        const state = team.map((a, i) => ({ a, mode: "run", v: SPEED, x: a.x, i }));
        const brakers = n >= 3 ? state.slice(1, n - 1) : [];
        const last = state[n - 1];
        if (n >= 3) last.v = 300;                     // 最後一位落後一點，等前面的人煞住才撞上去
        let p1Jumped = false, lastBubble = null, prev = performance.now();
        const falls = [];
        const fallOff = (st, dx, ms) => {
          st.mode = "fall";
          const x0 = st.x, y0 = GROUND;
          falls.push(R.tween(ms || 1100, (k) => { st.x = x0 + dx * Math.min(1, k * 1.6); st.a.rot = k * 200 * (st.i % 2 ? -1 : 1); st.a.at(st.x, y0 + (k * k) * 520 - Math.sin(Math.min(1, k * 2) * Math.PI) * 30); }, EASE.lin));
        };
        while (true) {
          R.check();
          const now = performance.now(), dt = Math.min(0.05, (now - prev) / 1000); prev = now;
          state.forEach((st) => {
            if (st.mode === "run" || st.mode === "brake") {
              if (st.mode === "brake") st.v = Math.max(0, st.v - 900 * dt);
              st.x += st.v * dt;
              st.a.pose(st.v > 0 ? "w" + (Math.floor(now / 90) % 2) : "stand");
              st.a.at(st.x, GROUND);
            }
          });
          const p1 = state[0];
          if (!p1Jumped && p1.x >= 1460) { p1Jumped = true; p1.mode = "script"; bonk(R, p1, mid).catch(() => {}); }
          brakers.forEach((st, j) => {
            const stopAt = 1488 - j * 70;
            if (st.mode === "run" && st.x >= stopAt - 80) { st.mode = "brake"; st.v = SPEED; puff(mid, st.x - 20, GROUND - 4, 3, "#f0e0c0"); }
            if (st.mode === "brake" && st.v === 0 && !st.relief) { st.relief = attachBubble(mid, st.a, j === 0 ? "好險……" : "呼～"); st.a.pose("stand"); }
          });
          if (n === 2 && last.mode === "run" && last.x >= GAP0) { lastBubble = attachBubble(mid, last.a, "哇啊！"); fallOff(last, 140, 1100); }
          if (n >= 3 && last.mode === "run") {
            if (!lastBubble && last.x >= 1180) lastBubble = attachBubble(mid, last.a, "煞不住啦！");
            const front0 = brakers[brakers.length - 1];
            if (front0.x - last.x <= 58 && front0.mode === "brake") {
              shakeUntil = performance.now() + 250;
              puff(mid, (front0.x + last.x) / 2, GROUND - 48, 8);
              brakers.forEach((st) => { if (st.relief) st.relief.remove(); });
              brakers.slice().reverse().forEach((st, j) => fallOff(st, 120 + j * 20, 1100));
              fallOff(last, 200, 1200);
            }
          }
          camTarget = Math.min(1460, Math.max(780, p1.mode === "script" ? 1460 : p1.x + 160));
          if (p1.done && state.slice(1).every((st) => st.mode === "fall")) break;
          await new Promise((r) => requestAnimationFrame(r));
        }
        await Promise.all(falls);
        if (lastBubble) lastBubble.remove();
        await R.sleep(600);
      } catch (e) {
        if (e !== ABORT) throw e;
      } finally {
        team.forEach((a) => a.el.remove());
      }
    }

    /** 第一位：跳起來想越過空隙，卻頂到隱形的金幣磚塊，「（氣笑了）」後掉下去。 */
    async function bonk(R, st, layer) {
      const a = st.a;
      a.pose("stand");
      const x0 = st.x, y0 = GROUND, x1 = BLOCK.x, y1 = BLOCK.y + 24 + 32 * a.sc;   // 頭頂碰到磚塊下緣
      await R.tween(240, (k) => a.at(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k), EASE.out);
      const blk = Sprites.img("scene", "used_block", "sblock");
      blk.style.left = BLOCK.x + "px"; blk.style.top = BLOCK.y + "px";
      layer.appendChild(blk);
      blk.animate([{ transform: "translate(-50%, -50%) translateY(0)" }, { transform: "translate(-50%, -50%) translateY(-14px)" }, { transform: "translate(-50%, -50%) translateY(0)" }], { duration: 220 });
      const coin = coinEl(layer, BLOCK.x - 18, BLOCK.y - 40, 36);
      coin.animate([{ transform: "translateY(0)", opacity: 1 }, { transform: "translateY(-110px)", opacity: 1, offset: 0.5 }, { transform: "translateY(-50px)", opacity: 0 }],
        { duration: 700, easing: "ease-out", fill: "forwards" }).onfinish = () => coin.remove();
      shakeUntil = performance.now() + 300;
      const b = bubble(layer, "（氣笑了）", BLOCK.x, a.head - 24, "laugh");
      await R.sleep(520);
      st.x = a.x;
      await R.tween(1000, (k) => { a.rot = k * 30; a.at(x1 + 30 * k, y1 + k * k * 520); }, EASE.lin);
      b.remove();
      st.done = true;
      st.mode = "gone";
    }

    return { open, stop, setTaken, setGone, playCutscene, firstLine, actors: () => actors, cam: () => cam, LAND_X, PIPE_X, AIR_X };
  })();

  // =====================================================================
  // 結局（雲上）
  // =====================================================================
  const EndingScene = (() => {
    let stage, world, fxLayer, cam = 640, camTarget = 640, vw = W, raf = null, runner = null, stars = [], confetti = null, cctx = null, confettiOn = false;
    const CLOUD_Y = 600, VINE_X = 240, CASTLE_X = 1700, PILE_X = 1500;
    let winnerActor = null, dancing = false, flagImg = null, flagChar = null, flagTimer = null, eLayers = [];

    function build(char, color) {
      stage = $("end-stage");
      stage.innerHTML = "";
      world = div("sworld", stage);
      div("esky", world);
      const sun = div("esun", world, { left: "980px", top: "70px" });
      // 與地圖背景一樣的遠景／中景，但都是雲（視差）
      eLayers = [];
      const Lf = div("slayer", world), Lm = div("slayer", world), Lc = div("slayer", world);
      eLayers.push([Lf, 0.2], [Lm, 0.45], [Lc, 0.3]);
      const bandAt = (layer, name, y, h, hh) => { const b = div("sband ecloud-band", layer, { top: y + "px", height: h + "px" }); b.style.backgroundImage = `url(${Sprites.url("scene", name)})`; b.style.backgroundSize = `${h * 128 / hh}px ${h}px`; };
      bandAt(Lf, "cloud_far", CLOUD_Y - 330, 230, 72);
      bandAt(Lm, "cloud_mid", CLOUD_Y - 210, 220, 80);
      [[60, 120, 2], [520, 60, 1.5], [1100, 160, 2.4], [1950, 90, 1.6], [2400, 140, 2.2]].forEach(([x, y, sc]) => {
        const c = Sprites.img("scene", "cloud", "scloud"); c.style.left = x + "px"; c.style.top = y + "px"; c.style.width = (64 * sc) + "px"; Lc.appendChild(c);
      });
      // 白色大城堡（背景）：96x96 圖以 4 倍顯示；旗桿立在中央主塔尖頂（圖上 x=48, y=6）
      const CS = 4, cLeft = CASTLE_X - 48 * CS, cTop = CLOUD_Y - 96 * CS + 26;
      const castle = Sprites.img("scene", "castle_big", "ecastle"); castle.style.left = cLeft + "px"; castle.style.top = cTop + "px"; castle.style.width = (96 * CS) + "px"; world.appendChild(castle);
      const POLE_H = 150, tipY = cTop + 6 * CS;
      const pole = div("epole", world, { left: (CASTLE_X - 4.5) + "px", top: (tipY - POLE_H + 6) + "px", height: POLE_H + "px" });
      pole.appendChild(Sprites.img("scene", "flagpole"));
      const flag = div("eflag", pole);
      flag.dataset.color = color;
      flag.dataset.char = char;
      const fimg = Sprites.img("scene", `flag_${char}_0`);
      flag.appendChild(fimg);
      flagImg = fimg; flagChar = char;
      // 金幣山（在城堡前面，閃閃發光）
      const pile = Sprites.img("scene", "coin_pile", "epile"); pile.style.left = (PILE_X - 192) + "px"; pile.style.top = (CLOUD_Y - 186) + "px"; world.appendChild(pile);
      const shine = div("epile-shine", world, { left: (PILE_X - 192) + "px", top: (CLOUD_Y - 186) + "px" });   // 掃過金幣山的反光（只在金幣山的形狀內）
      const mk = `url(${Sprites.url("scene", "coin_pile")})`;
      shine.style.webkitMaskImage = mk; shine.style.maskImage = mk;
      shine.style.webkitMaskSize = shine.style.maskSize = "100% 100%";
      for (let i = 0; i < 22; i++) {
        const big = i % 4 === 0;
        div("ssparkle epile-spark" + (big ? " big" : ""), world, { left: (PILE_X - 150 + Math.random() * 300) + "px", top: (CLOUD_Y - 20 - Math.random() * 150) + "px", animationDelay: (Math.random() * 1.4) + "s", animationDuration: (0.8 + Math.random() * 0.9) + "s" });
      }
      // 雲海地面
      for (let x = -600; x < 3200; x += 130) {
        const c = Sprites.img("scene", "cloud", "efloor"); c.style.left = x + "px"; c.style.top = (CLOUD_Y - 40 + (x % 260 ? 10 : 0)) + "px"; world.appendChild(c);
      }
      div("efloor-fill", world, { top: (CLOUD_Y + 30) + "px" });
      // 終點藤蔓穿過雲層
      const vine = div("evine", world, { left: (VINE_X - 24) + "px", top: (CLOUD_Y - 170) + "px", height: "500px" });
      vine.style.backgroundImage = `url(${Sprites.url("tiles", "vine_body")})`;
      const bud = Sprites.img("tiles", "vine_top", "evine-top"); bud.style.left = (VINE_X - 24) + "px"; bud.style.top = (CLOUD_Y - 218) + "px"; world.appendChild(bud);
      winnerActor = new Actor(world, char, 3);
      winnerActor.el.classList.add("winner");
      winnerActor.at(VINE_X, H + 120);
      fxLayer = $("end-fx");
      fxLayer.innerHTML = "";
      confetti = document.createElement("canvas");
      confetti.className = "end-confetti";
      fxLayer.appendChild(confetti);
      cctx = confetti.getContext("2d");
      stars = []; confettiOn = false; dancing = false;
      cam = camTarget = 640;
      startCoinSpin();
    }
    function resize() {
      if (!stage) return;
      vw = fitStage(stage).vw;
      if (confetti) { confetti.width = window.innerWidth; confetti.height = window.innerHeight; }
    }
    const parts = [];
    function frame(now) {
      cam += (camTarget - cam) * 0.07;
      const eleft = cam - vw / 2;
      world.style.transform = `translateX(${(-eleft).toFixed(1)}px)`;
      eLayers.forEach(([L, f]) => { L.style.transform = `translateX(${(eleft * (1 - f)).toFixed(1)}px)`; });
      // 彩帶
      const w = window.innerWidth, h = window.innerHeight;
      if (confettiOn && parts.length < 260) for (let i = 0; i < 4; i++) parts.push({ x: Math.random() * w, y: -20, vx: (Math.random() - 0.5) * 60, vy: 80 + Math.random() * 120, r: Math.random() * 6, vr: (Math.random() - 0.5) * 8, c: ["#ff4a4a", "#ffd23f", "#4ad06a", "#4a8cff", "#ff7ad0", "#ffffff"][Math.floor(Math.random() * 6)], s: 6 + Math.random() * 6, ph: Math.random() * 6 });
      cctx.clearRect(0, 0, w, h);
      for (let i = parts.length - 1; i >= 0; i--) {
        const p = parts[i];
        p.ph += 0.05; p.x += (p.vx + Math.sin(p.ph) * 40) / 60; p.y += p.vy / 60; p.r += p.vr / 60;
        if (p.y > h + 20) { parts.splice(i, 1); continue; }
        cctx.save(); cctx.translate(p.x, p.y); cctx.rotate(p.r); cctx.fillStyle = p.c; cctx.fillRect(-p.s / 2, -p.s / 4, p.s, p.s / 2); cctx.restore();
      }
      // 無敵星星：在畫面四邊反彈
      const dt = 1 / 60;
      stars.forEach((s) => {
        s.vy += 900 * dt; s.x += s.vx * dt; s.y += s.vy * dt; s.rot += s.vr * dt;
        const r = s.size * 0.72;                     // 旋轉時外框會變大：以對角線的一半判定碰到邊緣
        if (s.x < r) { s.x = r; s.vx = Math.abs(s.vx); }
        if (s.x > w - r) { s.x = w - r; s.vx = -Math.abs(s.vx); }
        if (s.y < r && s.vy < 0) { s.y = r; s.vy = Math.abs(s.vy); }
        if (s.y > h - r) { s.y = h - r; s.vy = -(560 + Math.random() * 260); s.bounces = (s.bounces || 0) + 1; }
        s.el.style.transform = `translate(${(s.x - s.size / 2).toFixed(1)}px, ${(s.y - s.size / 2).toFixed(1)}px) rotate(${s.rot.toFixed(0)}deg)`;
      });
      // 跳舞
      if (dancing && winnerActor) {
        const t = now / 1000, beat = Math.floor(t * 4);
        winnerActor.face = beat % 4 < 2 ? 1 : -1;
        winnerActor.pose(beat % 2 ? "w0" : "w1");
        winnerActor.at(winnerActor.baseX, winnerActor.baseY - Math.abs(Math.sin(t * Math.PI * 2)) * 26);
      }
      raf = requestAnimationFrame(frame);
    }
    function spawnStars(n) {
      const w = window.innerWidth;
      for (let i = 0; i < n; i++) {
        const el = div("estar", fxLayer);
        el.appendChild(Sprites.img("scene", "star"));
        el.style.animationDelay = (-Math.random() * 1.2) + "s";
        const size = 48 + Math.random() * 24;
        el.style.width = size + "px";
        stars.push({ el, size, x: 40 + Math.random() * (w - 80), y: -40 - Math.random() * 200, vx: (Math.random() < 0.5 ? -1 : 1) * (160 + Math.random() * 220), vy: 0, rot: 0, vr: (Math.random() - 0.5) * 400 });
      }
    }

    function open(char, color) {
      stop();
      build(char, color);
      const urls = [0, 1, 2, 3].map((f) => Sprites.url("scene", `flag_${char}_${f}`));
      let ff = 0;
      flagTimer = setInterval(() => { ff = (ff + 1) % 4; if (flagImg) flagImg.src = urls[ff]; }, 140);   // 旗幟 4 幀飄動
      resize();
      window.addEventListener("resize", resize);
      raf = requestAnimationFrame(frame);
    }
    function stop() {
      if (runner) runner.dead = true;
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      parts.length = 0;
      dancing = false;
      clearInterval(flagTimer); flagTimer = null;
    }

    /** 直接跳到最後的慶祝畫面（重新整理或測試略過動畫時使用）。 */
    function finale() {
      const a = winnerActor;
      a.baseX = PILE_X; a.baseY = CLOUD_Y - 170;
      a.at(a.baseX, a.baseY);
      cam = camTarget = (PILE_X + CASTLE_X) / 2;
      $("end-stage").querySelector(".eflag").classList.add("up");
      dancing = true; confettiOn = true;
      if (!stars.length) spawnStars(10);
    }

    async function play() {
      runner = new Runner();
      const R = runner, a = winnerActor;
      try {
        await R.sleep(500);
        // 1. 從藤蔓爬上來
        let f = 0;
        const climb = setInterval(() => a.pose("c" + (f++ % 2)), 150);
        a.at(VINE_X, H + 120);
        await R.tween(2000, (k) => a.at(VINE_X, H + 120 + (CLOUD_Y - 150 - H - 120) * k), EASE.out).finally(() => clearInterval(climb));
        a.pose("stand");
        await R.tween(420, (k) => a.at(VINE_X + 80 * k, CLOUD_Y - 150 + (150) * k - Math.sin(k * Math.PI) * 60), EASE.lin);
        await R.sleep(300);
        // 2. 往右走，鏡頭跟著，看到白色城堡與金幣山
        const x0 = VINE_X + 80, x1 = PILE_X - 200;
        await R.tween((x1 - x0) / 0.3, (k, raw) => {
          a.x = x0 + (x1 - x0) * k; a.pose("w" + (Math.floor(performance.now() / 110) % 2)); a.face = 1; a.at(a.x, CLOUD_Y);
          camTarget = Math.min((PILE_X + CASTLE_X) / 2, a.x + 260);
        }, EASE.lin);
        a.pose("stand");
        const b = attachBubble(world, a, "哇……！");
        await R.sleep(1100);
        b.remove();
        // 3. 跳上金幣山
        const hops = [[PILE_X - 120, CLOUD_Y - 70], [PILE_X, CLOUD_Y - 170]];
        let px = a.x, py = a.y;
        for (const [hx, hy] of hops) {
          await R.tween(460, (k) => a.at(px + (hx - px) * k, py + (hy - py) * k - Math.sin(k * Math.PI) * 70), EASE.lin);
          px = hx; py = hy;
          await R.sleep(120);
        }
        // 4. 跳舞、升旗、彩帶、無敵星星
        a.baseX = px; a.baseY = py;
        dancing = true;
        await R.sleep(400);
        $("end-stage").querySelector(".eflag").classList.add("up");
        await R.sleep(900);
        confettiOn = true;
        spawnStars(10);
        await R.sleep(1800);
      } catch (e) {
        if (e !== ABORT) throw e;
      }
    }
    return { open, stop, play, finale, starCount: () => stars.length, stars: () => stars, CASTLE_X };
  })();

  window.Scenes = { PixelFont, Transition, SelectScene, EndingScene, W, H, GROUND, GAP0, GAP1 };
})();
