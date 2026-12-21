/* V1.7 場景：
 *   PixelFont   —— 5x7 點陣字（8-bit 風格標題，程式繪製，不用外部字型）
 *   Transition  —— 黑色小方塊由左至右冒出、變大填滿畫面 →（可選）標題卡 → 依出現順序縮小消失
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
      if (window.Sound) Sound.sfx("transition_close");       // V1.15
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
        if (window.Sound) Sound.sfx("card");
        await new Promise((r) => setTimeout(r, opts.hold || 2200));
      }
    }
    async function reveal() {
      $("transition-card").hidden = true;
      setup();
      if (window.Sound) Sound.sfx("transition_open");
      await run(false);
      $("transition").hidden = true;
      $("transition").classList.remove("busy");
    }
    function clear() { cancelAnimationFrame(raf); $("transition").hidden = true; $("transition-card").hidden = true; $("transition").classList.remove("busy"); }
    return { cover, reveal, clear };
  })();

  // =====================================================================
  // 共用常數（結局場景使用）
  // =====================================================================
  const GROUND = 600;            // 地面（腳底）y
  const GAP0 = 1500, GAP1 = 1760; // 空隙
  const T = 64;                                        // 地面圖塊顯示大小（32px 圖 x2）

  // V1.10：舊的 SelectScene（空中選角＋水管冒出的過場）已由 world.js 的連貫世界取代並移除。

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
    let lastConfetti = 0;
    function frame(now) {
      cam += (camTarget - cam) * 0.07;
      const eleft = cam - vw / 2;
      world.style.transform = `translateX(${(-eleft).toFixed(1)}px)`;
      eLayers.forEach(([L, f]) => { L.style.transform = `translateX(${(eleft * (1 - f)).toFixed(1)}px)`; });
      // 彩帶
      const w = window.innerWidth, h = window.innerHeight;
      // V1.14：彩帶持續、慢慢地從空中飄落，數量不多（約每 0.3 秒一片，同時最多約 36 片）
      if (confettiOn && parts.length < 36 && now - lastConfetti > 300) {
        lastConfetti = now;
        parts.push({ x: Math.random() * w, y: -20, vx: (Math.random() - 0.5) * 30, vy: 38 + Math.random() * 30, r: Math.random() * 6, vr: (Math.random() - 0.5) * 3,
          c: ["#ff4a4a", "#ffd23f", "#4ad06a", "#4a8cff", "#ff7ad0", "#ffffff"][Math.floor(Math.random() * 6)], s: 8 + Math.random() * 6, ph: Math.random() * 6 });
      }
      cctx.clearRect(0, 0, w, h);
      for (let i = parts.length - 1; i >= 0; i--) {
        const p = parts[i];
        p.ph += 0.035; p.x += (p.vx + Math.sin(p.ph) * 34) / 60; p.y += p.vy / 60; p.r += p.vr / 60;
        if (p.y > h + 20) { parts.splice(i, 1); continue; }
        const flip = Math.abs(Math.cos(p.ph * 2.2));                               // 翻面：寬度忽大忽小，看起來在空中翻轉
        cctx.save(); cctx.translate(p.x, p.y); cctx.rotate(p.r); cctx.fillStyle = p.c; cctx.fillRect(-p.s / 2 * flip, -p.s / 4, p.s * flip, p.s / 2); cctx.restore();
      }
      // 無敵星星：在畫面四邊反彈
      const dt = 1 / 60;
      stars.forEach((s) => {
        s.vy += 900 * dt; s.x += s.vx * dt; s.y += s.vy * dt; s.rot += s.vr * dt;
        const r = s.size * 0.72;                     // 旋轉時外框會變大：以對角線的一半判定碰到邊緣
        if (s.x < r) { s.x = r; s.vx = Math.abs(s.vx); }
        if (s.x > w - r) { s.x = w - r; s.vx = -Math.abs(s.vx); }
        if (s.y < r && s.vy < 0) { s.y = r; s.vy = Math.abs(s.vy); }
        if (s.y > h - r) { s.y = h - r; s.vy = -(560 + Math.random() * 260); s.bounces = (s.bounces || 0) + 1; Sound.sfx("star_bounce", { pan: (s.x / w) * 1.6 - 0.8 }); }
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
        const size = 84 + Math.random() * 30;                                       // V1.14：大一點（原本 48～72）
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
        const climb = setInterval(() => { a.pose("c" + (f++ % 4)); if (f % 2) Sound.sfx("vine", { pitch: 1 + (f % 8) * 0.03 }); }, 110);   // V1.14：4 幀攀爬
        a.at(VINE_X, H + 120);
        await R.tween(2000, (k) => a.at(VINE_X, H + 120 + (CLOUD_Y - 150 - H - 120) * k), EASE.out).finally(() => clearInterval(climb));
        a.pose("stand");
        Sound.sfx("jump");
        await R.tween(420, (k) => a.at(VINE_X + 80 * k, CLOUD_Y - 150 + (150) * k - Math.sin(k * Math.PI) * 60), EASE.lin);
        Sound.sfx("land", { v: 0.5 });
        await R.sleep(300);
        // 2. 往右走，鏡頭跟著，看到白色城堡與金幣山
        const x0 = VINE_X + 80, x1 = PILE_X - 200;
        await R.tween((x1 - x0) / 0.3, (k, raw) => {
          a.x = x0 + (x1 - x0) * k; a.pose("w" + (Math.floor(performance.now() / 110) % 2)); a.face = 1; a.at(a.x, CLOUD_Y);
          if (Math.floor(performance.now() / 220) !== a._stepT) { a._stepT = Math.floor(performance.now() / 220); Sound.sfx("step_grass", { v: 0.6 }); }
          camTarget = Math.min((PILE_X + CASTLE_X) / 2, a.x + 260);
        }, EASE.lin);
        a.pose("stand");
        const b = attachBubble(world, a, "哇……！");
        Sound.sfx("talk", { f: 640, n: 3 });
        await R.sleep(1100);
        b.remove();
        // 3. 跳上金幣山
        const hops = [[PILE_X - 120, CLOUD_Y - 70], [PILE_X, CLOUD_Y - 170]];
        let px = a.x, py = a.y;
        for (const [hx, hy] of hops) {
          Sound.sfx("jump");
          await R.tween(460, (k) => a.at(px + (hx - px) * k, py + (hy - py) * k - Math.sin(k * Math.PI) * 70), EASE.lin);
          px = hx; py = hy;
          await R.sleep(120);
        }
        // 4. 跳舞、升旗、彩帶、無敵星星
        a.baseX = px; a.baseY = py;
        dancing = true;
        await R.sleep(400);
        $("end-stage").querySelector(".eflag").classList.add("up");
        Sound.sfx("menu_in");
        await R.sleep(900);
        confettiOn = true;
        Sound.sfx("confetti");
        Sound.jingle("j_victory", "clouds");                   // V1.15：勝利短曲，播完接回雲上的曲子
        spawnStars(10);
        await R.sleep(1800);
      } catch (e) {
        if (e !== ABORT) throw e;
      }
    }
    return { open, stop, play, finale, starCount: () => stars.length, stars: () => stars, confettiCount: () => parts.length, CASTLE_X };
  })();

  window.Scenes = { PixelFont, Transition, EndingScene, W, H, GROUND, GAP0, GAP1 };
})();
