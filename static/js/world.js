/* V1.10 連貫場景：開場動畫 → 主畫面 → 選人數 → 選角 → 開始後的過場，全部在同一個晴天側捲場景裡，
 * 只靠鏡頭移動、角色動作與介面淡入淡出切換，中間不切換畫面。
 *
 * 世界座標（邏輯像素，高 720）：地面 y=600。
 *   奔跑路段（矮水管 x=380、小石頭 x=640、？方塊 x=880）→ 選角站位（最前面的人在 x=2190，距洞口 410px）
 *   → 大洞（x=2600～2900，開場崩塌出來）→ 洞上方與對岸的浮空金幣平台。
 *   選角站位左邊的中型水管（x=1800）給沒被選到的角色離開用。
 *
 * 對外介面（main.js 使用）：
 *   World.open(cfg, handlers)          建立場景（只建一次）
 *   World.playIntro() / skipIntro()    開場（約 10.5 秒）；跳過＝直接到最後一格（主畫面）
 *   World.showMenu({ animate })        主畫面（四人在洞口邊）
 *   World.toCount()                    洞邊崩一塊 → 四人退到站位 → 浮出 2／3／4 人的？方塊
 *   World.chooseCount(n)               角色跳起頂開方塊
 *   World.toSelect() / backToCount() / backToMenu()
 *   World.setSelection(sel, count)     依選擇更新 P 牌、歸隊、離場
 *   World.playStart(order)             開始後的過場（掉進同一個洞）
 *   World.firstLine(order)             第一位的台詞（依角色與隊伍組成）
 */
(function () {
  const H = 720, GROUND = 600;
  const HOLE0 = 2600, HOLE1 = 2900;
  const ORDER = ["yellow", "red", "green", "pink"];         // 由洞口往後（小小礦工跑最快，站最前面）
  const STATION = (i) => 2190 - 85 * i;                       // 選角站位
  const EDGE = (i) => 2566 - 50 * i;                          // 主畫面：擠在洞口邊
  const PIPE_X = 1800, PIPE_TOP = 498;                        // 離場用的水管
  const BLOCK = { x: 2700, y: 410 };                          // 隱形金幣磚塊（洞的上方）
  const LAK_MENU = { x: 2860, y: 200 };                // 主畫面時球蓋姆的位置
  const COIN_PLATFORMS = [[3800, 440, 3], [4060, 330, 3], [4320, 420, 4], [4600, 300, 3], [4860, 410, 3]];
  const PAN_X = 4380;                                   // 開始過場時鏡頭右拉看金幣平台的位置
  const SIGN_X = HOLE1 + 52;                            // 骷髏告示牌：V1.12 改插在洞的對面（右岸），斜斜地插著
  const TUFT_W = 48 * 3.2;
  const CAM = { intro: 1.3, menu: 1.0, count: 1.15, select: 1.3, start: 1.1 };
  const CAMY = { intro: 450, menu: 390, count: 420, select: 432, start: 410 };
  const ABORT = { abort: true };
  const EASE = {
    lin: (t) => t, out: (t) => 1 - Math.pow(1 - t, 3), in: (t) => t * t,
    inout: (t) => (t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    bounce: (k) => { const n = 7.5625, d = 2.75; if (k < 1 / d) return n * k * k; if (k < 2 / d) return n * (k -= 1.5 / d) * k + 0.75; if (k < 2.5 / d) return n * (k -= 2.25 / d) * k + 0.9375; return n * (k -= 2.625 / d) * k + 0.984375; },
  };
  const $ = (id) => document.getElementById(id);
  const fast = () => { try { return localStorage.getItem("escape_skip_cutscenes") === "1"; } catch (e) { return false; } };
  function div(cls, parent, style) {
    const d = document.createElement("div");
    if (cls) d.className = cls;
    if (style) Object.assign(d.style, style);
    if (parent) parent.appendChild(d);
    return d;
  }
  const clamp01 = (v) => Math.max(0, Math.min(1, v));

  // -------------------------------------------------------------- 計時（可中止）
  class Runner {
    constructor() { this.dead = false; }
    check() { if (this.dead) throw ABORT; }
    sleep(ms) { if (fast()) ms = 0; return new Promise((res, rej) => setTimeout(() => (this.dead ? rej(ABORT) : res()), ms)); }
    tween(ms, fn, ease) {
      ease = ease || EASE.inout;
      if (fast()) { fn(ease(1), 1); return Promise.resolve(); }
      return new Promise((res, rej) => {
        const t0 = performance.now();
        const f = (now) => {
          if (this.dead) { rej(ABORT); return; }
          const k = Math.max(0, Math.min(1, (now - t0) / ms));
          try { fn(ease(k), k); } catch (err) { rej(err); return; }   // 動畫函式出錯也要讓等待的流程結束，不能卡住
          if (k < 1) requestAnimationFrame(f); else res();
        };
        requestAnimationFrame(f);
      });
    }
  }

  // -------------------------------------------------------------- 角色
  class Actor {
    constructor(parent, char, shadowLayer) {
      this.char = char;
      this.el = div("wactor", parent);
      this.el.dataset.char = char;
      this.img = Sprites.img("characters", char);
      this.el.appendChild(this.img);
      this.shadow = div("wshadow", shadowLayer || parent);
      this.x = 0; this.y = GROUND; this.face = 1; this.rot = 0; this.sx = 1; this.sy = 1; this._pose = "stand";
    }
    pose(p) {
      if (p === this._pose) return;
      if (p[0] === "w" && this._pose[0] === "w" && !this.hidden && this.y >= GROUND - 2 && !fast()) Sound.sfx("step_grass", { v: 0.55, pan: Math.max(-0.8, Math.min(0.8, (this.x - cam.x) / 900)) });   // V1.15：草地上的腳步聲
      this._pose = p;
      let src;
      if (p === "stand") src = Sprites.url("characters", this.char);
      else if (p[0] === "w") src = Sprites.url("walk", `${this.char}_${p[1]}`);
      else if (p[0] === "c") src = Sprites.url("climb", `${this.char}_${p[1]}`);
      else if (p === "gesture") src = Sprites.url("gesture", this.char);
      else if (p === "punch") src = Sprites.url("punch", this.char);          // V1.14：跳起單手舉拳頂方塊
      if (src) this.img.src = src;
    }
    at(x, y) { this.x = x; if (y !== undefined) this.y = y; this.draw(); return this; }
    draw() {
      this.el.style.transform = `translate(${this.x.toFixed(1)}px, ${this.y.toFixed(1)}px) translate(-50%, -100%)`;   // 只用 transform 移動（不觸發版面重排）
      this.img.style.transform = `scaleX(${this.face}) rotate(${this.rot.toFixed(1)}deg) scale(${this.sx}, ${this.sy})`;
      const air = Math.max(0, GROUND - this.y);                  // 腳下的橢圓影子（跳得越高越小越淡）
      const onGround = this.x < HOLE0 || this.x > HOLE1 || this.y <= GROUND;
      this.shadow.style.opacity = onGround && this.y <= GROUND + 2 && !this.hidden ? (0.45 * Math.max(0.2, 1 - air / 220)).toFixed(2) : "0";
      this.shadow.style.transform = `translate(${this.x.toFixed(1)}px, ${GROUND}px) translate(-50%, -50%) scale(${Math.max(0.35, 1 - air / 260).toFixed(2)})`;
    }
    get head() { return this.y - 96; }
    hide(v) { this.hidden = v; this.el.style.visibility = v ? "hidden" : "visible"; this.draw(); }
  }

  // -------------------------------------------------------------- 場景本體
  let stage, world, layers = {}, actors = {}, lak = null, raf = null, handlers = {}, built = false, cfg = null;
  let cam = { x: 640, y: 360, z: 1 }, camT = { x: 640, y: 360, z: 1 }, camK = 3, vw = 1280, sc = 1, shakeUntil = 0, shakeAmp = 0;
  let station = "none", runner = null, introRunning = false, idleTimer = null, coinTimer = null, coinFrame = 0;
  let countBlocks = {}, badges = {}, holeOpen = false, chunk = null, crackEl = null, titleEl = null;
  let picked = [], gone = new Set(), lastT = 0, tufts = [];

  function fit() {
    if (!stage) return;
    sc = Math.min(window.innerHeight / H, window.innerWidth / 960);
    vw = window.innerWidth / sc;
    stage.style.width = vw + "px"; stage.style.height = H + "px";
    stage.style.transform = `translate(0, -50%) scale(${sc})`;
  }

  function band(layer, name, y, h, srcH) {
    const b = div("wband", layer, { top: y + "px", height: h + "px" });
    b.style.backgroundImage = `url(${Sprites.url("scene", name)})`;
    b.style.backgroundSize = `${h * 128 / srcH}px ${h}px`;
    return b;
  }
  function img(layer, group, name, cls, style) {
    const im = Sprites.img(group, name, cls);
    Object.assign(im.style, style || {});
    layer.appendChild(im);
    return im;
  }
  function groundSeg(layer, x0, x1, cls) {
    const g = div("wground " + (cls || ""), layer, { left: x0 + "px", top: (GROUND - 12) + "px", width: (x1 - x0) + "px", height: "400px" });
    const t = div("sg-top", g); t.style.backgroundImage = `url(${Sprites.url("scene", "ground_top")})`;
    const f = div("sg-fill", g); f.style.backgroundImage = `url(${Sprites.url("scene", "ground_fill")})`;
    return g;
  }
  function coin(layer, x, y, size) {
    const c = div("scoin wcoin", layer, { left: x + "px", top: y + "px", width: (size || 36) + "px" });
    c.appendChild(Sprites.img("scene", "coin_0"));
    return c;
  }
  function qblock(layer, x, y, size) {
    const b = div("wqblock", layer, { left: x + "px", top: y + "px", width: (size || 52) + "px", height: (size || 52) + "px" });
    b.appendChild(Sprites.img("tiles", "qblock"));
    return b;
  }
  /** 與遊戲中的管道入口相同的外觀（V1.11）：管身 75% 寬、3:2 的管身圖塊，管口用 pipe_in_back＋pipe_in_front 疊起來。 */
  function pipe(layer, x, top, w, cls) {
    const p = div("wpipe " + (cls || ""), layer, { left: (x - w / 2) + "px", top: top + "px", width: w + "px" });
    const body = div("wpipe-body", p, { top: (w * 0.4375) + "px", backgroundSize: `${w * 0.75}px ${w * 0.5}px` });
    body.style.backgroundImage = `url(${Sprites.url("tiles", "pipe_body")})`;
    ["pipe_in_back", "pipe_in_front"].forEach((n) => { const c = Sprites.img("tiles", n, "wpipe-cap"); c.style.height = (w / 2) + "px"; p.appendChild(c); });
    return p;
  }

  function build() {
    stage = $("world-stage");
    stage.innerHTML = "";
    world = div("wworld", stage);
    const L = (name, f, z) => { const l = div("wlayer " + name, world); l.dataset.f = f; l.style.zIndex = z; layers[name] = { el: l, f }; return l; };
    const sky = L("sky", 0, 0);
    div("wsky", sky);
    const clouds = L("clouds", 0.08, 1), far = L("far", 0.16, 2), mid = L("mid", 0.36, 3), trees = L("trees", 0.6, 4);
    const main = L("main", 1, 5), fg = L("fg", 1.3, 9);
    div("wsun", sky, { left: "160px", top: "70px" });
    for (let i = 0; i < 14; i++) {
      const c = Sprites.img("scene", "cloud", "wcloud");
      c.style.left = (i * 520 - 600 + (i % 3) * 90) + "px"; c.style.top = (50 + (i * 37) % 150) + "px"; c.style.width = (64 * (1.6 + (i % 3) * 0.5)) + "px";
      clouds.appendChild(c);
    }
    band(far, "forest_far", GROUND - 260, 220, 72);
    band(mid, "forest_mid", GROUND - 196, 200, 80);
    for (let i = 0; i < 12; i++) img(trees, "scene", "tree_mid", "wtree", { left: (i * 460 - 500 + (i % 2) * 120) + "px", width: (64 * (1.6 + (i % 3) * 0.2)) + "px", top: (GROUND - 112 * (1.6 + (i % 3) * 0.2) + 14) + "px" });
    // 主圖層
    const pit = div("wpit", main, { left: HOLE0 + "px", width: (HOLE1 - HOLE0) + "px", top: GROUND + "px", height: "500px" });
    pit.style.backgroundImage = `radial-gradient(ellipse at 50% 92%, #ff9a3a66, #ff6a1a22 30%, #0000 55%), linear-gradient(#0000, #0009 30%, #000 70%), url(${Sprites.url("scene", "pit_fill")})`;
    div("wpit-glow", main, { left: (HOLE0 + 40) + "px", width: (HOLE1 - HOLE0 - 80) + "px", top: (GROUND + 180) + "px" });
    // 奔跑路段的機關
    layers.props = {};
    layers.props.lowPipe = pipe(main, 380, GROUND - 70, 96, "low");
    div("wrock", main, { left: "628px", top: (GROUND - 14) + "px" });
    layers.props.qb = qblock(main, 854, 424, 52);
    // 浮空金幣平台：V1.11 移到洞的右邊更遠處（主畫面、選人數、選角都看不到；開始冒險時鏡頭右拉才看得到）
    COIN_PLATFORMS.forEach(([x, y, n]) => {
      for (let i = 0; i < n; i++) { img(main, "tiles", "brick", "wbrick", { left: (x + i * 48) + "px", top: y + "px" }); coin(main, x + i * 48 + 6, y - 50, 36).classList.add("loot"); }
    });
    [[4180, 220], [4230, 190], [4280, 175], [4330, 190], [4380, 220]].forEach(([x, y]) => coin(main, x, y, 32).classList.add("loot"));
    // 洞的對面斜插著畫了骷髏頭的木製告示牌（危險！）
    img(main, "scene", "skull_sign", "wsign", { left: (SIGN_X - 40) + "px", top: (GROUND - 104) + "px", width: "80px", transform: "rotate(13deg)" });
    // 離場用的水管與地面（地面畫在水管與角色前面）
    layers.props.exitPipe = pipe(main, PIPE_X, PIPE_TOP, 112, "exit");
    groundSeg(main, -3000, HOLE0);
    chunk = groundSeg(main, HOLE0, HOLE1, "chunk");
    groundSeg(main, HOLE1, 7000);
    div("wpit-edge left", main, { left: (HOLE0 - 18) + "px", top: (GROUND + 14) + "px" });
    div("wpit-edge right", main, { left: HOLE1 + "px", top: (GROUND + 14) + "px" });
    [[-300, 1], [220, 1.1], [1150, 1], [1500, 1.2], [3150, 1.1], [3600, 1], [5300, 1.1]].forEach(([x, s]) => {
      if (x + 128 * s > HOLE0 - 60 && x < HOLE1 + 60) return;
      img(main, "scene", "bush", "wbush", { left: x + "px", width: (128 * s) + "px", top: (GROUND - 56 * s + 8) + "px" });
    });
    crackEl = div("wcrack", main, { left: (HOLE0 - 30) + "px", top: (GROUND - 6) + "px" });
    crackEl.innerHTML = `<svg viewBox="0 0 360 60" width="360" height="60"><polyline points="10,8 60,18 90,6 140,24 190,10 240,28 290,12 340,22" /><polyline points="90,6 100,40 80,58" /><polyline points="190,10 205,44 190,60" /><polyline points="290,12 300,48" /></svg>`;
    // 隱形金幣磚塊（頂到才現形）
    const bonk = img(main, "scene", "used_block", "wbonk", { left: BLOCK.x + "px", top: BLOCK.y + "px" });
    layers.props.bonk = bonk;
    // 前景草叢（比地面快）
    tufts = [];
    for (let i = 0; i < 20; i++) {
      const left = i * 520 - 400 + (i % 3) * 140;
      tufts.push({ el: img(fg, "scene", "fg_tuft_" + (i % 2), "wfg", { left: left + "px", top: (H - 70) + "px", width: TUFT_W + "px" }), left, hidden: false });
    }
    // 角色、影子
    const shadows = div("wshadows", main);
    actors = {};
    ORDER.forEach((c) => {
      const a = (actors[c] = new Actor(main, c, shadows));
      // V1.12：待機時各自上下輕晃，週期與起點都不同 → 不再四人整齊地一起動，順序隨時間錯開
      a.img.style.setProperty("--bob-dur", [1.55, 1.9, 1.7, 2.15][ORDER.indexOf(c)] + "s");
      a.img.style.setProperty("--bob-delay", (-Math.random() * 2).toFixed(2) + "s");
      a.hide(true);
      a.el.classList.add("sel-char");                         // 選角時可以點
      a.el.setAttribute("role", "button");
      a.el.addEventListener("click", (e) => { if (station !== "select") return; e.stopPropagation(); if (handlers.onPick) handlers.onPick(c); });
    });
    // 球蓋姆（V1.13：主畫面時游標停在他身上會問你要不要聽小趣聞，點他會說故事並拋出秘技紙條）
    lak = div("wlakitu", main);
    lak.appendChild(Sprites.img("fx", "lakitu"));
    lak.style.display = "none";
    lak.addEventListener("mouseenter", () => lakHover(true));
    lak.addEventListener("mouseleave", () => lakHover(false));
    lak.addEventListener("click", (e) => { if (!lakReady()) return; e.stopPropagation(); lakituEgg(); });
    // ？方塊：選人數（在站位上方）
    countBlocks = {};
    [[2, STATION(3)], [3, STATION(2)], [4, STATION(1)]].forEach(([n, x]) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "wcount"; b.dataset.count = n;
      b.style.left = x + "px"; b.style.top = "372px";
      b.appendChild(Sprites.img("tiles", "qblock"));
      const lb = div("wcount-label", b); lb.textContent = `${n} 人`;
      b.addEventListener("click", (e) => { e.stopPropagation(); if (handlers.onCount) handlers.onCount(n); });
      main.appendChild(b);
      countBlocks[n] = b;
    });
    titleEl = $("world-title");
    startCoinSpin();
    built = true;
  }

  function startCoinSpin() {
    if (coinTimer) return;
    const urls = [0, 1, 2, 1].map((f) => Sprites.url("scene", "coin_" + f));
    coinTimer = setInterval(() => { coinFrame = (coinFrame + 1) % 4; stage.querySelectorAll(".wcoin img").forEach((im) => { im.src = urls[coinFrame]; }); }, 130);
  }

  function frame(now) {
    const dt = lastT ? Math.min(0.05, (now - lastT) / 1000) : 0.016;
    lastT = now;
    const k = fast() ? 1 : 1 - Math.exp(-dt * camK);
    cam.x += (camT.x - cam.x) * k; cam.y += (camT.y - cam.y) * k; cam.z += (camT.z - cam.z) * k;
    let sx = 0, sy = 0;
    if (performance.now() < shakeUntil) { sx = (Math.random() - 0.5) * shakeAmp; sy = (Math.random() - 0.5) * shakeAmp * 0.8; }
    Object.values(layers).forEach((L) => {
      if (!L.el) return;
      const f = L.f;
      const tx = vw / 2 - cam.x * f * cam.z + sx, ty = H / 2 - cam.y * cam.z + sy;
      L.el.style.transform = `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px) scale(${cam.z.toFixed(4)})`;
    });
    layers.sky.el.style.transform = "none";
    updateTufts(false);
    raf = requestAnimationFrame(frame);
  }
  const setCam = (x, z, y, kk) => { camT.x = x; if (z !== undefined) camT.z = z; camT.y = y !== undefined ? y : 360; if (kk) camK = kk; };
  const snapCam = () => { cam.x = camT.x; cam.y = camT.y; cam.z = camT.z; updateTufts(true); };
  const shake = (ms, amp) => { shakeUntil = performance.now() + (fast() ? 0 : ms); shakeAmp = amp || 8; };

  function puff(x, y, n, color, spread) {
    if (fast()) return;
    const main = layers.main.el;
    for (let i = 0; i < (n || 8); i++) {
      const p = div("spuff", main, { left: x + "px", top: y + "px", background: color || "#fff" });
      const a = Math.random() * Math.PI * 2, r = (spread || 40) * (0.6 + Math.random() * 0.8), sz = 10 + Math.random() * 16;
      p.style.width = p.style.height = sz + "px";
      p.animate([{ transform: "translate(-50%, -50%) scale(.4)", opacity: 0.9 }, { transform: `translate(calc(-50% + ${Math.cos(a) * r}px), calc(-50% + ${Math.sin(a) * r * 0.6 - 10}px)) scale(1.2)`, opacity: 0 }],
        { duration: 480 + Math.random() * 300, easing: "ease-out", fill: "forwards" }).onfinish = () => p.remove();
    }
  }
  const TALK_F = { red: 470, green: 560, pink: 760, yellow: 980 };   // V1.15：各角色說話「嗶嗶」聲的音高
  function bubble(actor, text, cls, ms) {
    if (!fast()) Sound.sfx("talk", { f: (TALK_F[actor.char] || 520) * (cls === "shriek" ? 1.4 : 1), n: Math.max(2, Math.min(7, [...text].length)) });
    const b = div("sbubble wbubble" + (cls ? " " + cls : ""), layers.main.el);
    b.textContent = text;
    let alive = true;
    const f = () => { if (!alive) return; b.style.left = actor.x + "px"; b.style.top = (actor.head - 12) + "px"; requestAnimationFrame(f); };
    f();
    const rm = () => { alive = false; b.remove(); };
    if (ms) setTimeout(rm, fast() ? 0 : ms);
    return { remove: rm, el: b };
  }
  function fallingRock(x, y, size) {
    if (fast()) return;
    Sound.sfx("debris", { n: 3, dur: 0.3 });
    const r = div("wfallrock", layers.main.el, { left: x + "px", top: y + "px", width: size + "px", height: size + "px" });
    r.style.backgroundImage = `url(${Sprites.url("scene", "ground_fill")})`;
    r.animate([{ transform: "translate(-50%, -50%) rotate(0)" }, { transform: `translate(-50%, calc(-50% + 520px)) rotate(${(Math.random() - .5) * 400}deg)` }],
      { duration: 1100, easing: "cubic-bezier(.5,0,1,.6)", fill: "forwards" }).onfinish = () => r.remove();
  }

  // -------------------------------------------------------------- 狀態：場景元素放到「主畫面」的最後一格
  function setHole(open) {
    holeOpen = open;
    chunk.style.display = open ? "none" : "";
    crackEl.style.opacity = "0";
    stage.classList.toggle("hole-open", open);
    updateTufts(true);                                       // 洞一打開就立刻處理（不等下一格畫面）
  }
  /** 前景草叢移動得比地面快，會滑過大洞；洞打開後，與洞（含前後一段距離）重疊的草叢淡出，不然看起來像洞裡長草。
   *  instant：直接消失／出現（洞剛塌開、跳到最後一格時）。 */
  function updateTufts(instant) {
    if (!tufts.length) return;
    const z = cam.z, txm = vw / 2 - cam.x * z, txf = vw / 2 - cam.x * 1.3 * z;
    const p0 = txm + (HOLE0 - 160) * z, p1 = txm + (HOLE1 + 160) * z;   // 提早淡出（淡出動畫要時間）
    tufts.forEach((t) => {
      const a = txf + t.left * z, b = a + TUFT_W * z;
      const hide = holeOpen && b > p0 && a < p1;
      if (hide !== t.hidden) {
        t.hidden = hide;
        if (instant) { t.el.style.transition = "none"; requestAnimationFrame(() => requestAnimationFrame(() => { t.el.style.transition = ""; })); }
        t.el.classList.toggle("over-pit", hide);
      }
    });
  }
  function setLakitu(x, y, face) {
    lak.style.display = "";
    lak.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`;
    lak.firstChild.style.transform = `scaleX(${face || 1})`;
    lak.dataset.x = x; lak.dataset.y = y;
  }
  function placeAtEdge() {
    ORDER.forEach((c, i) => { const a = actors[c]; a.hide(false); a.rot = 0; a.sx = a.sy = 1; a.face = 1; a.pose("stand"); a.el.classList.remove("front", "leaving"); a.at(EDGE(i), GROUND); });
  }
  function placeAtStation(sel) {
    ORDER.forEach((c, i) => {
      const a = actors[c];
      const isSel = sel && sel.includes(c);
      a.hide(gone.has(c)); a.rot = 0; a.sx = a.sy = 1; a.face = 1; a.pose("stand");
      a.el.classList.toggle("front", !!isSel);
      a.at(STATION(i), GROUND + (isSel ? 14 : 0));
    });
  }
  function showUi(which) {
    $("world-menu").classList.toggle("on", which === "menu");
    $("world-count").classList.toggle("on", which === "count");
    $("sel-ui").classList.toggle("on", which === "select");
    Object.values(countBlocks).forEach((b) => b.classList.toggle("on", which === "count"));
    stage.dataset.station = which;
  }
  /** 開場的最後一格＝主畫面。instant：直接定格（跳過開場、重新整理），標題不再重播掉落動畫。 */
  function finalMenu(instant) {
    setHole(true);
    placeAtEdge();
    setLakitu(LAK_MENU.x, LAK_MENU.y, -1);
    setCam(2380, CAM.menu, CAMY.menu, 3);
    snapCam();
    titleEl.classList.toggle("instant", !!instant && !titleEl.classList.contains("in"));
    titleEl.classList.add("in");
    station = "menu";
    showUi("menu");
    startIdle();
  }

  // -------------------------------------------------------------- 開場動畫（約 10.5 秒）
  async function playIntro() {
    stopAll();
    introRunning = true;
    $("intro-skip").hidden = false;
    titleEl.classList.remove("in", "instant");
    showUi("none");
    stage.dataset.station = "intro";
    setHole(false);
    lak.style.display = "none";
    const R = (runner = new Runner());
    const iris = $("world-iris");
    iris.classList.add("on");
    // 角色的時間表
    const tracks = {
      red: { s0: 0.60, v: 430 }, green: { s0: 0.85, v: 430 }, pink: { s0: 1.10, v: 430 }, yellow: { s0: 1.35, v: 600 },
    };
    const B_SPEED = 554, OFFS = { yellow: 0, red: -70, green: -140, pink: -210 };
    const HOP = {                                                  // 每個人要跳的時候（秒）：[開始, 長度, 高度]
      red: [[1.73, 0.42, 70], [2.83, 0.46, 52]], green: [[1.97, 0.42, 70]], pink: [[2.12, 0.62, 120]], yellow: [[2.07, 0.34, 64]],
    };
    const STUMBLE = { green: [2.55, 0.35] };
    const dodge = [3.95, 4.45, 4.95];
    const xA = (c, s) => {                                          // A 段：個別速度（含絆倒損失）
      const t = tracks[c];
      let x = -140 + t.v * Math.max(0, s - t.s0);
      const st = STUMBLE[c];
      if (st && s > st[0]) x -= Math.min(s - st[0], st[1]) * 300;
      return x;
    };
    const lead3 = xA("yellow", 3.2);
    const xB = (c, s) => lead3 + B_SPEED * (s - 3.2) + OFFS[c];
    const xAt = (c, s) => {
      if (s < 3.2) return xA(c, s);
      const k = clamp01((s - 3.2) / 0.4);
      return xA(c, Math.min(s, 3.2)) + (xB(c, s) - xA(c, 3.2)) * (1 - Math.pow(1 - k, 2)) + (s < 3.6 ? 0 : 0);
    };
    let s = 0, prev = performance.now(), slowmo = false;
    // V1.15：開場的音效時間表（秒）——每一項在播放時間經過時觸發一次
    const CUES = [
      [0.05, () => Sound.sfx("menu_in")],
      ...Object.entries(HOP).flatMap(([c, hs]) => hs.map(([t0]) => [t0, () => Sound.sfx("jump", { pitch: c === "pink" ? 1.25 : (c === "yellow" ? 1.4 : 1) })])),
      [2.55, () => { Sound.sfx("skid", { dur: 0.25 }); Sound.sfx("talk", { f: 560, n: 2 }); }],
      [3.03, () => { Sound.sfx("bump"); Sound.sfx("coin", { delay: 0.04 }); }],
      [3.2, () => Sound.sfx("lakitu")], [3.7, () => Sound.sfx("lakitu")], [4.6, () => Sound.sfx("lakitu")],
      [3.65, () => Sound.sfx("spiky_throw")], [4.15, () => Sound.sfx("spiky_throw")], [4.65, () => Sound.sfx("spiky_throw")],
      ...[3.95, 4.45, 4.95].map((t) => [t, () => Sound.sfx("jump", { pitch: 1.1 + Math.random() * 0.15 })]),
      [5.2, () => { Sound.sfx("spiky_throw"); Sound.sfx("whoosh"); }],
      [5.6, () => { Sound.sfx("crack"); Sound.sfx("skid", { dur: 0.8 }); }],
      [5.72, () => Sound.sfx("slowmo")],
      [6.0, () => { Sound.sfx("crumble", { dur: 1.2 }); Sound.sfx("rumble", { dur: 1.4 }); Sound.sfx("fall_whistle"); }],
      [6.4, () => ORDER.forEach((c, i) => Sound.sfx("talk", { f: TALK_F[c], n: 3, delay: i * 0.07 }))],
      [7.8, () => Sound.sfx("title_drop")],
      [8.9, () => Sound.sfx("menu_in")],
    ].sort((a, b) => a[0] - b[0]);
    let cue = 0;
    const ballBounce = [];
    const ev = { coin: false, lak: false, balls: [], big: false, crack: false, collapse: false, skid: false, flail: false, look: false, title: false, yellowHit: false };
    const skid = {};
    let skipped = false;
    const ballsEl = [];
    const main = layers.main.el;
    setCam(260, CAM.intro, CAMY.intro, 6);
    snapCam();
    try {
      await R.sleep(30);
      while (true) {
        R.check();
        const now = performance.now();
        let dt = Math.min(0.05, (now - prev) / 1000); prev = now;
        slowmo = s > 5.72 && s < 5.98;
        s += dt * (slowmo ? 0.35 : 1);
        if (s > 0.05 && iris.classList.contains("on")) iris.classList.replace("on", "open");
        while (cue < CUES.length && s >= CUES[cue][0]) { try { CUES[cue][1](); } catch (e) { /* */ } cue++; }
        // ---- 角色
        ORDER.forEach((c) => {
          const a = actors[c];
          if (s < tracks[c].s0) { a.hide(true); return; }
          a.hide(false);
          let x, y = GROUND, pose = "w" + (Math.floor(s * 9 + ORDER.indexOf(c)) % 2), rot = 0;
          if (s < 5.6) x = xAt(c, s);
          else {
            if (!skid[c]) skid[c] = { x0: xAt(c, 5.6), v0: B_SPEED };
            const sk = skid[c], target = EDGE(ORDER.indexOf(c)), T = 0.8;
            const q = clamp01((s - 5.6) / T);
            x = sk.x0 + (target - sk.x0) * (1 - Math.pow(1 - q, 2));
            pose = q < 1 ? "stand" : "stand";
            rot = q < 1 ? -10 : 0;
            if (q < 1 && Math.random() < 0.35) puff(x - 30, GROUND - 6, 1, "#f0e0c0", 20);
          }
          (HOP[c] || []).forEach(([t0, d, h]) => { if (s >= t0 && s < t0 + d) { const q = (s - t0) / d; y = GROUND - Math.sin(q * Math.PI) * h; pose = (c === "red" && t0 === 2.83) ? "punch" : "stand"; } });   // 赤帽第二跳＝舉拳頂？方塊
          dodge.forEach((t0, j) => { const tt = t0 + ORDER.indexOf(c) * 0.09; if (s >= tt && s < tt + 0.36) { y = GROUND - Math.sin(((s - tt) / 0.36) * Math.PI) * 74; pose = "stand"; } });
          const st = STUMBLE[c];
          if (st && s >= st[0] && s < st[0] + st[1]) rot = 18 * Math.sin(((s - st[0]) / st[1]) * Math.PI);
          if (c === "pink") (HOP.pink || []).forEach(([t0, d]) => { if (s >= t0 && s < t0 + d) rot = -12 * Math.sin(((s - t0) / d) * Math.PI); });
          if (s > 6.4 && s < 6.95) rot = 14 * Math.sin((s - 6.4) * 26 + ORDER.indexOf(c));   // 手忙腳亂
          if (s >= 6.95) rot = Math.min(10, (s - 6.95) * 40);                                    // 探頭往下看
          a.rot = rot; a.pose(pose);
          a.at(x, y);
          if (y > GROUND - 1 && pose[0] === "w" && Math.random() < 0.08 && !fast()) puff(x - 26, GROUND - 4, 1, "#e8d8b8", 12);
        });
        // ---- 赤帽頂？方塊、接金幣
        if (!ev.coin && s >= 2.83 + 0.2) {
          ev.coin = true;
          const qb = layers.props.qb;
          qb.animate([{ transform: "translateY(0)" }, { transform: "translateY(-12px)" }, { transform: "translateY(0)" }], { duration: 200 });
          const c = coin(main, 862, 380, 36);
          c.animate([{ transform: "translateY(0)", opacity: 1 }, { transform: "translate(40px, -90px)", opacity: 1, offset: 0.45 }, { transform: "translate(120px, 40px) scale(.3)", opacity: 0 }],
            { duration: 700, easing: "ease-out", fill: "forwards" }).onfinish = () => c.remove();
        }
        // ---- 球蓋姆追擊
        if (s >= 3.2) {
          let ly = 250 + Math.sin(s * 3) * 8;
          let lx = s < 3.7 ? cam.x + vw / 2 / cam.z + 120 - (s - 3.2) * 2 * 340 : cam.x + 260;
          if (s >= 6.6) {                                   // V1.12：塌陷之後慢慢飄到主畫面的位置，播完時剛好停在那裡（不會瞬移）
            const k = EASE.inout(Math.min(1, (s - 6.6) / 3.0));
            lx += (LAK_MENU.x - lx) * k; ly += (LAK_MENU.y - ly) * k;
          }
          setLakitu(lx, ly, -1);
          [3.65, 4.15, 4.65].forEach((tb, j) => {
            if (!ev.balls[j] && s >= tb) {
              ev.balls[j] = true;
              const b = div("wspiky", main); b.appendChild(Sprites.img("scene", "spiky"));
              ballsEl.push({ el: b, t0: s, x0: lx - 40, hitY: j === 2 });
            }
          });
        }
        ballsEl.forEach((b) => {
          const t = s - b.t0, x = b.x0 - 260 * t;
          let y;
          const T1 = 0.42;
          if (t < T1) y = 270 + (GROUND - 18 - 270) * (t / T1) * (t / T1);
          else {
            const q = ((t - T1) % 0.5) / 0.5, nb = Math.floor((t - T1) / 0.5);
            y = GROUND - 18 - Math.sin(q * Math.PI) * 90 * Math.pow(0.7, nb);
            if (b.nb !== nb && t < 2.2) { b.nb = nb; Sound.sfx("spiky_bounce"); }   // V1.15：刺球著地
          }
          b.el.style.left = x + "px"; b.el.style.top = y + "px";
          b.el.firstChild.style.transform = `rotate(${(-t * 540).toFixed(0)}deg)`;
          if (b.hitY && !ev.yellowHit && t > 0.75) { ev.yellowHit = true; Sound.sfx("bonk_head"); const a = actors.yellow; a.el.classList.add("bonked"); setTimeout(() => a.el.classList.remove("bonked"), fast() ? 0 : 700); }
          if (t > 2.4) b.el.style.display = "none";
        });
        // ---- 大顆刺球、裂痕、崩塌
        if (!ev.big && s >= 5.2) {
          ev.big = true;
          const b = div("wspiky big", main); b.appendChild(Sprites.img("scene", "spiky"));
          b.animate([{ left: (cam.x + 260) + "px", top: "250px" }, { left: "2750px", top: (GROUND - 30) + "px" }], { duration: fast() ? 0 : 400, easing: "ease-in", fill: "forwards" });
          setTimeout(() => b.remove(), fast() ? 0 : 900);
        }
        if (!ev.crack && s >= 5.6) { ev.crack = true; crackEl.style.opacity = "1"; crackEl.classList.add("grow"); shake(300, 8); puff(2750, GROUND - 10, 10, "#e0c8a0", 60); }
        if (!ev.collapse && s >= 6.0) {
          ev.collapse = true;
          crackEl.style.opacity = "0";
          if (!fast()) {
            const c2 = chunk.cloneNode(true); c2.classList.add("falling"); main.appendChild(c2);
            c2.animate([{ transform: "translateY(0) rotate(0)" }, { transform: "translateY(600px) rotate(6deg)" }], { duration: 900, easing: "cubic-bezier(.5,0,1,.6)", fill: "forwards" }).onfinish = () => c2.remove();
          }
          setHole(true);
          shake(600, 14);
          for (let i = 0; i < 10; i++) fallingRock(HOLE0 + 20 + Math.random() * 260, GROUND + 10, 14 + Math.random() * 20);
          puff(2750, GROUND, 18, "#e8d8b8", 120);
        }
        // ---- 鏡頭
        const lead = Math.max(...ORDER.map((c) => actors[c].hidden ? -1e9 : actors[c].x));
        if (s < 5.6) setCam(Math.max(260 + 140 * s, lead + 170), CAM.intro, CAMY.intro, 6);   // 先慢慢往右飄，角色跑進來後由最前面的人帶著鏡頭
        else if (s < 7.4) setCam(2440, 1.25, 440, 3.2);
        else setCam(2380, CAM.menu, CAMY.menu, 2.4);
        // ---- 標題與主選單
        if (!ev.title && s >= 7.8) { ev.title = true; titleEl.classList.add("in"); }
        if (s >= 8.9 && !$("world-menu").classList.contains("on")) showUi("menu");
        if (s >= 10.0) break;
        await new Promise((r) => requestAnimationFrame(r));
      }
    } catch (e) {
      if (e !== ABORT) throw e;
      skipped = true;
    } finally {
      ballsEl.forEach((b) => b.el.remove());
      iris.classList.remove("on", "open");
      introRunning = false;
      $("intro-skip").hidden = true;
      if (!skipped || runner === R) finalMenu(skipped);
    }
    return !skipped;
  }
  function skipIntro() { if (runner) runner.dead = true; }

  // -------------------------------------------------------------- 主畫面待機
  function startIdle() {
    stopIdle();
    const tick = () => {
      idleTimer = setTimeout(async () => {
        if (station !== "menu" || fast()) { tick(); return; }
        const R = new Runner(); runner = R;
        const pickC = ORDER[Math.floor(Math.random() * 4)], a = actors[pickC], i = ORDER.indexOf(pickC);
        const kind = Math.floor(Math.random() * 4);
        try {
          if (kind === 0) { Sound.sfx("talk", { f: TALK_F[pickC] * 0.8, n: 2 }); await R.tween(400, (k) => { a.rot = 12 * k; a.draw(); }); await R.sleep(700); await R.tween(300, (k) => { a.rot = 12 * (1 - k); a.draw(); }); }
          else if (kind === 1 && i < 3) {                            // 推擠
            const b = actors[ORDER[i + 1]];
            Sound.sfx("hop", { pitch: 0.8 });
            await R.tween(200, (k) => b.at(EDGE(i + 1) + 22 * Math.sin(k * Math.PI)));
            await R.tween(300, (k) => { a.rot = 10 * Math.sin(k * Math.PI * 2); a.at(EDGE(i) + 10 * Math.sin(k * Math.PI)); });
          } else if (kind === 2) {                                   // 最前面的人差點滑下去，被後面的人拉回來
            const f = actors[ORDER[0]], g = actors[ORDER[1]];
            Sound.sfx("skid", { dur: 0.25 });
            await R.tween(260, (k) => { f.at(EDGE(0) + 18 * k); f.rot = 16 * k; f.draw(); });
            const bb = bubble(f, "哇！", null, 700);
            await R.tween(180, (k) => g.at(EDGE(1) + 30 * k));
            await R.tween(320, (k) => { f.at(EDGE(0) + 18 * (1 - k)); f.rot = 16 * (1 - k); f.draw(); g.at(EDGE(1) + 30 * (1 - k)); });
          } else fallingRock(HOLE0 + 4, GROUND + 4, 12);              // 洞口掉下一顆小石子
        } catch (e) { /* 被下一站打斷 */ }
        if (station === "menu") ORDER.forEach((c, j) => { actors[c].rot = 0; actors[c].at(EDGE(j), GROUND); });
        tick();
      }, first ? 900 + Math.random() * 400 : 2000 + Math.random() * 1600);
      first = false;
    };
    let first = true;
    tick();
  }
  function stopIdle() { clearTimeout(idleTimer); idleTimer = null; if (runner && !introRunning) runner.dead = true; }
  function stopAll() { stopIdle(); if (runner) runner.dead = true; if (typeof lakHover === "function") lakHover(false); }

  // -------------------------------------------------------------- 主畫面 → 選人數
  async function toCount() {
    stopAll();
    if (station !== "menu") { placeAtStation([]); station = "count"; showUi("count"); setCam(STATION(1.5), CAM.count, CAMY.count, 3); return; }
    station = "to-count";
    const R = (runner = new Runner());
    showUi("none");
    titleEl.classList.remove("in", "instant");
    try {
      // 洞邊再崩落一小塊
      fallingRock(HOLE0 - 10, GROUND + 4, 34); fallingRock(HOLE0 - 30, GROUND + 6, 18);
      puff(HOLE0 - 10, GROUND - 4, 8, "#e8d8b8", 30);
      shake(260, 6);
      Sound.sfx("crumble", { dur: 0.5, v: 0.7 });
      const ex = ORDER.map((c) => bubble(actors[c], "！", "exclaim", 600));
      await R.sleep(160);
      // 手忙腳亂地往後退，退到站位喘氣
      setCam(STATION(1.5), CAM.count, CAMY.count, 3.4);
      const from = ORDER.map((c) => actors[c].x);
      await R.tween(820, (k, raw) => {
        ORDER.forEach((c, i) => { const a = actors[c]; a.face = -1; a.pose("w" + (Math.floor(raw * 12 + i) % 2)); a.rot = -6; a.at(from[i] + (STATION(i) - from[i]) * k, GROUND); });
      }, EASE.inout);
      ex.forEach((b) => b.remove());
      ORDER.forEach((c) => { const a = actors[c]; a.face = 1; a.pose("stand"); a.rot = 0; a.at(a.x, GROUND); a.el.classList.add("pant"); });
      await R.sleep(200);
    } catch (e) { if (e !== ABORT) throw e; }
    placeAtStation([]);
    station = "count";
    showUi("count");
    setTimeout(() => ORDER.forEach((c) => actors[c].el.classList.remove("pant")), fast() ? 0 : 1400);   // 站定後再喘一下
  }
  async function chooseCount(n) {
    const b = countBlocks[n];
    const idx = { 2: 3, 3: 2, 4: 1 }[n];
    const a = actors[ORDER[idx]];
    const R = new Runner();
    Object.values(countBlocks).forEach((x) => x.classList.remove("chosen"));
    b.classList.add("chosen");
    try {
      a.pose("punch");                                         // V1.14：跳起單手舉拳頂方塊
      Sound.sfx("jump");
      await R.tween(200, (k) => a.at(a.x, GROUND - Math.sin(k * Math.PI / 2) * 76), EASE.out);
      Sound.sfx("bump"); Sound.sfx("coin", { delay: 0.03 });
      b.animate([{ transform: "translate(-50%, 0)" }, { transform: "translate(-50%, -14px)" }, { transform: "translate(-50%, 0)" }], { duration: fast() ? 1 : 220 });
      const c = coin(layers.main.el, a.x - 18, 330, 36);
      c.animate([{ transform: "translateY(0)", opacity: 1 }, { transform: "translateY(-80px)", opacity: 0 }], { duration: fast() ? 1 : 600, fill: "forwards" }).onfinish = () => c.remove();
      await R.tween(220, (k) => a.at(a.x, GROUND - 76 + 76 * k), EASE.in);
      a.pose("stand");
      Sound.sfx("land", { v: 0.5 });
      await R.sleep(250);
    } catch (e) { /* */ }
    a.pose("stand");
    a.at(a.x, GROUND);
  }
  function toSelect() {
    station = "select";
    showUi("select");
    setCam(STATION(1.5), CAM.select, CAMY.select, 3);
  }
  async function backToCount() {
    stopAll();
    selGen++;                                                  // 還在排隊的選擇作廢
    picked = []; Object.keys(badges).forEach((c) => removeBadge(c));
    const back = [...gone];
    gone.clear();
    for (const c of back) await returnFromPipe(c);
    placeAtStation([]);
    station = "count";
    showUi("count");
    setCam(STATION(1.5), CAM.count, CAMY.count, 3);
  }
  async function backToMenu() {
    stopAll();
    station = "to-menu";
    showUi("none");
    const R = (runner = new Runner());
    setCam(2380, CAM.menu, CAMY.menu, 2.6);
    try {
      const from = ORDER.map((c) => actors[c].x);
      await R.tween(1100, (k, raw) => {                               // 躡手躡腳走回洞口邊
        ORDER.forEach((c, i) => { const a = actors[c]; a.face = 1; a.pose("w" + (Math.floor(raw * 8 + i) % 2)); a.rot = -4; a.at(from[i] + (EDGE(i) - from[i]) * k, GROUND); });
      }, EASE.inout);
    } catch (e) { if (e !== ABORT) throw e; }
    finalMenu();
  }

  // -------------------------------------------------------------- 選角
  function addBadge(c, n) {
    if (badges[c]) badges[c].remove();
    const t = div("wbadge", actors[c].el);
    t.textContent = "P" + n;
    const ch = cfg.characters.find((x) => x.id === c);
    t.style.background = ch ? ch.color : "#555";
    if (c === "yellow") { t.style.color = "#231815"; t.style.textShadow = "none"; }
    badges[c] = t;
  }
  function removeBadge(c) { if (badges[c]) { badges[c].remove(); delete badges[c]; } }
  const GESTURE_MS = 950;
  function gesture(a) {
    const R = new Runner();
    const id = a.char;
    Sound.sfx("gesture_" + id);
    if (id !== "yellow") a.pose("gesture");
    if (id === "green") a.img.animate([{ transform: "translateY(0)" }, { transform: "translateY(-46px)", offset: .22 }, { transform: "translate(-3px, -30px)", offset: .34 }, { transform: "translate(0, 0)", offset: .62 }, { transform: "translate(0, 0)" }], { duration: GESTURE_MS });
    else if (id === "yellow") a.img.animate([{ transform: "translateY(0)" }, { transform: "translateY(-16px)", offset: .16 }, { transform: "translateY(0)", offset: .32 }, { transform: "translateY(-16px)", offset: .5 }, { transform: "translateY(0)", offset: .66 }, { transform: "translateY(-12px)", offset: .82 }, { transform: "translateY(0)" }], { duration: GESTURE_MS });
    else a.img.animate([{ transform: "translateY(0) scale(1)" }, { transform: "translateY(-8px) scale(1.06)", offset: .2 }, { transform: "translateY(0)", offset: .4 }, { transform: "translateY(0)" }], { duration: GESTURE_MS });
    const mark = id === "red" ? bubble(a, "✌", "mini", GESTURE_MS) : id === "green" ? bubble(a, "！", "exclaim", GESTURE_MS) : null;
    return R.sleep(GESTURE_MS).then(() => { if (a._pose === "gesture") a.pose("stand"); });
  }
  /** 依目前的選擇同步：新選的角色做動作→掛 P 牌→往前站一步；選滿後，沒被選到的人揮手走進水管；取消時還原。 */
  /** 依序處理每一次選擇（快速連點時排隊，一位做完手勢再換下一位，狀態不會互相覆蓋）。 */
  let selChain = Promise.resolve(), selGen = 0;
  function setSelection(sel, count) {
    const gen = selGen;
    selChain = selChain.then(() => (gen === selGen ? applySelection(sel, count, gen) : null)).catch(() => {});
    return selChain;
  }
  async function applySelection(sel, count, gen) {
    const stale = () => gen !== selGen || station !== "select";   // 已經開始過場或返回：剩下的步驟不做
    if (stale()) return;
    // 取消的
    for (const c of picked.filter((c) => !sel.includes(c))) {
      removeBadge(c);
      Sound.sfx("ui_cancel");
      const a = actors[c], i = ORDER.indexOf(c);
      a.el.classList.remove("front", "picking", "taken");
      a.at(STATION(i), GROUND);
    }
    // 不再選滿：離開的人回來
    if (sel.length < count && gone.size) {
      const back = [...gone]; gone.clear();
      await Promise.all(back.map((c) => returnFromPipe(c)));
    }
    // 新選的
    const added = sel.filter((c) => !picked.includes(c));
    picked = sel.slice();
    for (const c of added) {
      const a = actors[c], i = ORDER.indexOf(c);
      a.el.classList.add("picking");
      await gesture(a);
      if (!picked.includes(c) || gen !== selGen) { a.el.classList.remove("picking"); continue; }
      addBadge(c, picked.indexOf(c) + 1);
      Sound.sfx("badge", { pitch: 1 + picked.indexOf(c) * 0.12 });
      a.el.classList.remove("picking");
      a.el.classList.add("front", "taken");
      const R = new Runner();
      await R.tween(260, (k) => a.at(STATION(i), GROUND + 14 * k - Math.sin(k * Math.PI) * 26), EASE.lin);
    }
    picked.forEach((c, j) => { if (badges[c]) badges[c].textContent = "P" + (j + 1); });
    ORDER.forEach((c) => actors[c].el.classList.toggle("taken", picked.includes(c) && !!badges[c]));   // 做完手勢、掛上牌子才算選好
    if (sel.length >= count && !stale()) {
      const leave = ORDER.filter((c) => !sel.includes(c) && !gone.has(c));
      leave.forEach((c) => gone.add(c));
      await Promise.all(leave.map((c) => leaveIntoPipe(c)));
    }
  }
  async function leaveIntoPipe(c) {
    const a = actors[c], R = new Runner();
    a.el.classList.add("leaving", "gone");
    try {
      const bb = bubble(a, "掰掰～", null, 900);
      a.face = -1;
      const x0 = a.x, xs = PIPE_X + 70;
      await R.tween(Math.max(200, (x0 - xs) * 2.4), (k, raw) => { a.pose("w" + (Math.floor(raw * 10) % 2)); a.at(x0 + (xs - x0) * k, GROUND); }, EASE.lin);
      a.pose("stand");
      Sound.sfx("jump");
      await R.tween(360, (k) => a.at(xs + (PIPE_X - xs) * k, GROUND + (PIPE_TOP + 4 - GROUND) * k - Math.sin(k * Math.PI) * 70), EASE.lin);
      a.el.classList.add("inpipe");
      Sound.sfx("pipe_in");
      await R.tween(380, (k) => a.at(PIPE_X, PIPE_TOP + 4 + 110 * k), EASE.in);
    } catch (e) { /* */ }
    if (gone.has(c)) a.hide(true);
    a.el.classList.remove("leaving", "inpipe");
  }
  async function returnFromPipe(c) {
    const a = actors[c], i = ORDER.indexOf(c), R = new Runner();
    a.el.classList.remove("gone", "taken", "front");
    removeBadge(c);
    a.hide(false);
    a.el.classList.add("inpipe");
    try {
      a.face = 1;
      Sound.sfx("pipe_out");
      await R.tween(300, (k) => a.at(PIPE_X, PIPE_TOP + 110 - 110 * k), EASE.out);
      a.el.classList.remove("inpipe");
      await R.tween(380, (k) => a.at(PIPE_X + (STATION(i) - PIPE_X) * k, PIPE_TOP + 4 + (GROUND - PIPE_TOP - 4) * k - Math.sin(k * Math.PI) * 60), EASE.lin);
      Sound.sfx("land", { v: 0.4 });
    } catch (e) { /* */ }
    a.el.classList.remove("inpipe");
    a.at(STATION(i), GROUND);
  }

  // -------------------------------------------------------------- 開始後的過場
  function firstLine(order) {
    const has = (c) => order.includes(c);
    switch (order[0]) {
      case "red": return { text: has("pink") ? "就當是獻給妳的彩禮了！" : "快看！我們要發財啦！" };
      case "green": return { text: has("red") ? "亮晶晶！哥你快看！" : "看那邊，好多金幣！" };
      case "pink": return { text: has("yellow") ? "搬！蘑菇頭快搬！搬金幣！" : "我們王國也是富裕起來了！" };
      default: return { text: order.length > 2 ? "誰都別跟我搶呀！" : "呀～～～～！", cls: "shriek" };
    }
  }
  async function playStart(order) {
    stopAll();
    selGen++;
    station = "start";
    showUi("none");
    ORDER.filter((c) => !order.includes(c)).forEach((c) => { gone.add(c); actors[c].hide(true); });   // 保險：沒被選的人不出現在過場裡
    layers.main.el.querySelectorAll(".wbubble").forEach((b) => b.remove());
    const R = (runner = new Runner());
    const n = order.length;
    const team = order.map((c) => actors[c]);
    const RUN0 = (j) => STATION(0) - 85 * j;                    // 依順序排隊：P1 在最前面（距洞口 410px）
    try {
      // 依順序快速站好
      const from = team.map((a) => a.x);
      Sound.jingle("j_start", "overworld");                    // V1.15：開始的短曲，接回晴天的曲子
      Sound.sfx("jump");
      await R.tween(380, (k) => team.forEach((a, j) => { a.face = 1; a.at(from[j] + (RUN0(j) - from[j]) * k, GROUND + 14 * (1 - k) - Math.sin(k * Math.PI) * 30); }), EASE.inout);
      team.forEach((a) => { a.el.classList.remove("front"); a.at(a.x, GROUND); });
      // 鏡頭右移看金幣平台，再拉回
      setCam(PAN_X, CAM.start, CAMY.start - 40, 2.4);
      setTimeout(() => { if (station === "start") { Sound.sfx("coin"); Sound.sfx("coin", { delay: 0.35 }); } }, 1100);
      while (Math.abs(cam.x - PAN_X) > 40) { R.check(); await R.sleep(50); if (fast()) break; }
      await R.sleep(900);
      setCam(2300, CAM.start, CAMY.start, 2.4);
      while (Math.abs(cam.x - 2300) > 60) { R.check(); await R.sleep(50); if (fast()) break; }
      const line = firstLine(order);
      const b1 = bubble(team[0], line.text, line.cls);
      await R.sleep(1900);
      b1.remove();
      if (fast()) return;
      // 一起衝過去
      const SPEED = 430;
      const st = team.map((a, i) => ({ a, mode: "run", v: SPEED, x: a.x, i }));
      const brakers = n >= 3 ? st.slice(1, n - 1) : [];
      const last = st[n - 1];
      if (n >= 3) last.v = 330;
      let p1Jumped = false, lastBubble = null, prev = performance.now();
      const falls = [];
      const fallOff = (s2, dx, ms) => {
        s2.mode = "fall";
        s2.a.el.classList.add("falling-in");                   // 掉進洞裡：畫在洞的兩側崖壁後面
        Sound.sfx("fall_whistle");
        const x0 = s2.x;
        falls.push(R.tween(ms || 1100, (k) => { s2.x = x0 + dx * Math.min(1, k * 1.6); s2.a.rot = k * 200 * (s2.i % 2 ? -1 : 1); s2.a.at(s2.x, GROUND + k * k * 560 - Math.sin(Math.min(1, k * 2) * Math.PI) * 30); }, EASE.lin));
      };
      while (true) {
        R.check();
        const now = performance.now(), dt = Math.min(0.05, (now - prev) / 1000); prev = now;
        st.forEach((s2) => {
          if (s2.mode === "run" || s2.mode === "brake") {
            if (s2.mode === "brake") { if (!s2.skidSnd) { s2.skidSnd = true; Sound.sfx("skid", { dur: 0.45 }); } s2.v = Math.max(0, s2.v - 900 * dt); }
            s2.x += s2.v * dt;
            s2.a.pose(s2.v > 0 ? "w" + (Math.floor(now / 90) % 2) : "stand");
            s2.a.at(s2.x, GROUND);
            if (s2.mode === "brake" && s2.v > 0 && Math.random() < 0.3) puff(s2.x - 20, GROUND - 4, 1, "#f0e0c0", 16);
          }
        });
        const p1 = st[0];
        if (!p1Jumped && p1.x >= HOLE0 - 40) { p1Jumped = true; p1.mode = "script"; bonk(R, p1).catch(() => {}); }
        brakers.forEach((s2, j) => {
          const stopAt = HOLE0 - 12 - j * 70;
          if (s2.mode === "run" && s2.x >= stopAt - 80) { s2.mode = "brake"; s2.v = SPEED; }
          if (s2.mode === "brake" && s2.v === 0 && !s2.relief) { s2.relief = bubble(s2.a, j === 0 ? "好險……" : "呼～"); s2.a.pose("stand"); }
        });
        if (n === 2 && last.mode === "run" && last.x >= HOLE0) { lastBubble = bubble(last.a, "哇啊！"); fallOff(last, 140, 1100); }
        if (n >= 3 && last.mode === "run") {
          if (!lastBubble && last.x >= HOLE0 - 380) lastBubble = bubble(last.a, "煞不住啦！");
          const f0 = brakers[brakers.length - 1];
          if (f0.x - last.x <= 58 && f0.mode === "brake") {
            shake(250, 8);
            Sound.sfx("bump"); Sound.sfx("bonk_head");
            puff((f0.x + last.x) / 2, GROUND - 48, 8);
            brakers.forEach((s2) => { if (s2.relief) s2.relief.remove(); });
            brakers.slice().reverse().forEach((s2, j) => fallOff(s2, 120 + j * 20, 1100));
            fallOff(last, 200, 1200);
          }
        }
        setCam(Math.min(HOLE0 - 60, Math.max(2300, p1.mode === "script" ? HOLE0 - 60 : p1.x + 160)), CAM.start, CAMY.start, 3);
        if (p1.done && st.slice(1).every((s2) => s2.mode === "fall")) break;
        await new Promise((r) => requestAnimationFrame(r));
      }
      await Promise.all(falls);
      if (lastBubble) lastBubble.remove();
      await R.sleep(500);
    } catch (e) { if (e !== ABORT) throw e; }
  }
  async function bonk(R, s2) {
    const a = s2.a;
    a.pose("punch");                                          // V1.14：跳起舉拳頂到隱形磚塊
    const x0 = s2.x, y0 = GROUND, x1 = BLOCK.x + 24, y1 = BLOCK.y + 48 + 96;
    Sound.sfx("jump");
    await R.tween(260, (k) => a.at(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k), EASE.out);
    const blk = layers.props.bonk;
    blk.classList.add("shown");
    Sound.sfx("bump"); Sound.sfx("coin", { delay: 0.04 });
    blk.animate([{ transform: "translateY(0)" }, { transform: "translateY(-14px)" }, { transform: "translateY(0)" }], { duration: 220 });
    const c = coin(layers.main.el, BLOCK.x + 6, BLOCK.y - 40, 36);
    c.animate([{ transform: "translateY(0)", opacity: 1 }, { transform: "translateY(-110px)", opacity: 1, offset: 0.5 }, { transform: "translateY(-50px)", opacity: 0 }], { duration: 700, easing: "ease-out", fill: "forwards" }).onfinish = () => c.remove();
    shake(300, 8);
    const b = bubble(a, "（氣笑了）", "laugh");
    await R.sleep(520);
    b.remove();
    a.el.classList.add("falling-in");
    a.pose("stand");
    await R.tween(1000, (k) => { a.rot = k * 30; a.at(x1 + 30 * k, y1 + k * k * 560); }, EASE.lin);
    s2.done = true;
    s2.mode = "gone";
  }

  // -------------------------------------------------------------- 對外
  function open(c, h) {
    cfg = c; handlers = h || {};
    if (!built) build();
    fit();
    window.addEventListener("resize", fit);
    if (!raf) { lastT = 0; raf = requestAnimationFrame(frame); }
  }
  function close() {
    stopAll();
    cancelAnimationFrame(raf); raf = null;
    window.removeEventListener("resize", fit);
  }
  /** 回到主畫面（直接顯示最後一格）。進入遊戲後回主選單、或已看過開場時使用。 */
  function showMenu() {
    stopAll();
    selGen++;
    picked = []; Object.keys(badges).forEach(removeBadge); gone.clear();
    ORDER.forEach((c) => actors[c].el.classList.remove("taken", "front", "gone", "picking", "falling-in"));
    layers.props.bonk.classList.remove("shown");
    finalMenu(true);
  }
  function resetForNewGame() {
    selGen++;
    picked = []; Object.keys(badges).forEach(removeBadge); gone.clear();
    ORDER.forEach((c) => actors[c].el.classList.remove("taken", "front", "gone", "picking", "falling-in"));
    layers.props.bonk.classList.remove("shown");
  }
  // -------------------------------------------------------------- V1.13 彩蛋：球蓋姆的小趣聞與秘技紙條
  // "" 還沒聽過／"missed" 沒接到／"caught" 接到了。V1.13.1：不存檔，重新整理網頁就能再挑戰一次
  let eggResult = "";
  const noteState = () => eggResult;
  const setNoteState = (v) => { eggResult = v; lak.classList.toggle("told", !!v); };
  const realSleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const EGG_LINES = [
    "傳說中，蘑菇王國曾有過一位狡詐的傢伙",
    "他無所不騙，遊說公主下令出兵庫巴一族，自己當起了軍火商...",
    "他還騙了任天堂工作人員，要讓他獲得一條秘技，想當上帝",
    "他被科樂美隔空制裁了，卻留下了一堆史山代碼",
    "或許成仙的秘訣還沒失傳呢！",
    "機會是自己爭取的，試著接住這張紙條吧！",
  ];
  let egg = false, hoverBub = null, eggNote = null;
  /** 標題已經出現、還在主畫面（不是開場中、也還沒進入選人數／選角）時，球蓋姆才理你。 */
  function lakReady() { return station === "menu" && !introRunning && !egg && titleEl.classList.contains("in") && lak.style.display !== "none"; }
  /** 球蓋姆的對話框。V1.14：放在整個場景最上面的一層（不會被標題擋住），每一格畫面依球蓋姆在螢幕上的位置與大小對齊。 */
  let talkLayer = null;
  function talk(text, cls) {
    if (!talkLayer || !talkLayer.isConnected) {
      talkLayer = document.createElement("div");
      talkLayer.id = "world-talk";
      document.getElementById("screen-world").appendChild(talkLayer);
    }
    const b = div("wtalk" + (cls ? " " + cls : ""), talkLayer);
    b.textContent = text;
    const host = document.getElementById("screen-world");
    const place = () => {
      if (!b.isConnected) return;
      const lr = lak.getBoundingClientRect(), hr = host.getBoundingClientRect();
      const k = lr.width / 168;                                      // 球蓋姆在畫面上的縮放（舞台縮放 × 鏡頭拉近）
      const cx = lr.left + lr.width / 2 - hr.left, cy = lr.top + lr.height / 2 - hr.top;
      b.style.left = (cx - 64 * k) + "px"; b.style.top = (cy - 58 * k) + "px";
      b.style.transform = `scale(${k.toFixed(3)}) translate(-100%, -100%)`;
      requestAnimationFrame(place);
    };
    place();
    return b;
  }
  /** 游標停在球蓋姆身上時冒出的話：還沒聽過故事時邀請你；紙條飛走之後，改成針對你有沒有接到紙條的回應。 */
  const HOVER_LINES = { "": "想聽我說個小趣聞嗎？", missed: "可惜了可惜了，我已經盡到告知義務了！", caught: "好好發揮這個能力吧" };
  function lakHover(on) {
    if (on && lakReady()) { if (!hoverBub) { hoverBub = talk(HOVER_LINES[noteState()] || HOVER_LINES[""], "hover"); Sound.sfx("talk", { f: 330, n: 4 }); } }
    else if (hoverBub) { hoverBub.remove(); hoverBub = null; }
  }
  /** 等玩家點一下（畫面任何地方，或 Enter／空白鍵）才繼續。 */
  function waitAdvance() {
    return new Promise((res) => {
      setTimeout(() => {
        const done = (e) => {
          if (e.type === "keydown" && !["Enter", " "].includes(e.key)) return;
          e.preventDefault(); e.stopPropagation();
          document.removeEventListener("pointerdown", done, true); document.removeEventListener("keydown", done, true);
          res();
        };
        document.addEventListener("pointerdown", done, true); document.addEventListener("keydown", done, true);
      }, 180);
    });
  }
  async function lakituEgg() {
    if (!lakReady() || noteState()) return;                        // 紙條飛走之後，點他不再有反應（回應改由游標懸停顯示）
    egg = true; lakHover(false); stopIdle();
    station = "egg"; showUi("none");
    titleEl.classList.add("egg-hide");
    try {
      setCam(LAK_MENU.x - 170, 1.8, LAK_MENU.y - 10, 3);              // 鏡頭先拉近到球蓋姆身上
      Sound.sfx("whoosh");
      await realSleep(650);
      for (const t of EGG_LINES) { const b = talk(t, "story"); Sound.sfx("talk", { f: 330, n: 6 }); await waitAdvance(); Sound.sfx("ui_click"); b.remove(); }
      setCam(2380, CAM.menu, CAMY.menu, 3);                              // 拉回主畫面
      await realSleep(700);
      await throwNote();
    } finally {
      titleEl.classList.remove("egg-hide");
      station = "menu"; showUi("menu");
      egg = false;
      startIdle();
    }
  }
  /** 球蓋姆拋出泛黃的小紙條，在畫面裡朝隨機方向快速亂飛；7 秒內點到就接住，否則漂走。 */
  async function throwNote() {
    lak.firstChild.animate([{ transform: "translateY(0) rotate(0)" }, { transform: "translateY(-16px) rotate(-12deg)" }, { transform: "translateY(0) rotate(0)" }], { duration: 320 });
    Sound.sfx("spiky_throw");
    const flutter = setInterval(() => Sound.sfx("note_flutter"), 260);  // V1.15：紙條飛舞的沙沙聲
    const n = (eggNote = div("wnote", layers.main.el));
    n.appendChild(Sprites.img("scene", "note"));
    let x = LAK_MENU.x - 50, y = LAK_MENU.y + 20, ang = Math.PI * (0.65 + Math.random() * 0.6), sp = 560, turn = 0, rot = 0, last = performance.now();
    const bounds = () => {
      const hw = vw / 2 / camT.z, hh = H / 2 / camT.z;
      return { x0: camT.x - hw + 60, x1: camT.x + hw - 60, y0: camT.y - hh + 60, y1: camT.y + hh - 70 };
    };
    const place = () => { n.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%) rotate(${rot.toFixed(1)}deg)`; };
    place();
    const result = await new Promise((res) => {
      let over = false;
      const t0 = performance.now();
      n.addEventListener("pointerdown", (e) => { if (over) return; e.stopPropagation(); over = true; res("caught"); });
      const step = (now) => {
        if (over) return;
        const dt = Math.min(0.05, (now - last) / 1000); last = now;
        turn -= dt;
        if (turn <= 0) { ang = Math.random() * Math.PI * 2; sp = 460 + Math.random() * 300; turn = 0.25 + Math.random() * 0.35; }   // 隨時換一個隨機方向
        x += Math.cos(ang) * sp * dt; y += Math.sin(ang) * sp * dt;
        const b = bounds();
        if (x < b.x0) { x = b.x0; ang = Math.PI - ang; } if (x > b.x1) { x = b.x1; ang = Math.PI - ang; }
        if (y < b.y0) { y = b.y0; ang = -ang; } if (y > b.y1) { y = b.y1; ang = -ang; }
        rot = Math.sin(now / 90) * 18;
        place();
        if (now - t0 >= 7000) { over = true; res("missed"); return; }
        requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
    clearInterval(flutter);
    n.dataset.x = x; n.dataset.y = y;
    Sound.sfx(result === "caught" ? "note_catch" : "note_miss");
    if (result === "missed") {
      setNoteState("missed");
      const x0 = x, y0 = y;
      await new Promise((r) => n.animate([{ transform: n.style.transform, opacity: 1 },
        { transform: `translate(${x0 + 700}px, ${y0 - 520}px) translate(-50%, -50%) rotate(260deg) scale(.6)`, opacity: 0 }], { duration: 1500, easing: "ease-in", fill: "forwards" }).onfinish = r);
      n.remove(); eggNote = null;
      return "missed";
    }
    setNoteState("caught");
    await showNote(n);
    eggNote = null;
    return "caught";
  }
  /** 接到紙條：紙條飛向鏡頭、緊貼在螢幕中央；再點一下就自燃燒成焦炭消失。 */
  async function showNote(n) {
    const r = n.getBoundingClientRect();
    n.remove();
    const ov = document.createElement("div");
    ov.id = "note-overlay";
    const paper = document.createElement("div");
    paper.className = "note-paper";
    paper.innerHTML = `<div class="note-text"><span class="note-arrows">↑↑↓↓←→←→</span>BA</div><div class="note-fire"></div>`;
    ov.appendChild(paper);
    document.getElementById("screen-world").appendChild(ov);
    const pr = paper.getBoundingClientRect();
    const s0 = r.width / pr.width;
    const dx = (r.left + r.width / 2) - (pr.left + pr.width / 2), dy = (r.top + r.height / 2) - (pr.top + pr.height / 2);
    await new Promise((res) => paper.animate([
      { transform: `translate(${dx}px, ${dy}px) scale(${s0}) rotate(-20deg)` },
      { transform: `translate(${dx * 0.4}px, ${dy * 0.4 - 40}px) scale(${s0 * 3}) rotate(10deg)`, offset: 0.45 },
      { transform: "translate(0, 0) scale(1.08) rotate(-2deg)", offset: 0.85 },
      { transform: "translate(0, 0) scale(1) rotate(-2deg)" }], { duration: 900, easing: "ease-out" }).onfinish = res);
    paper.classList.add("shown");
    await waitAdvance();
    paper.classList.add("burning");                                   // 自燃：由下往上燒掉、變黑、掉下焦炭
    Sound.sfx("paper_burn");
    const pr2 = paper.getBoundingClientRect();
    for (let i = 0; i < 36; i++) {
      setTimeout(() => {
        const a = document.createElement("i");
        a.className = "note-ash";
        const k = i / 36;
        a.style.left = (pr2.left + Math.random() * pr2.width) + "px";
        a.style.top = (pr2.bottom - k * pr2.height) + "px";
        ov.appendChild(a);
        a.animate([{ transform: "translate(0, 0) rotate(0)", opacity: 1 }, { transform: `translate(${(Math.random() - 0.5) * 80}px, ${160 + Math.random() * 160}px) rotate(${Math.random() * 360}deg)`, opacity: 0 }],
          { duration: 900 + Math.random() * 500, easing: "ease-in", fill: "forwards" });
      }, i * 42);
    }
    await realSleep(1900);
    ov.remove();
  }

  function info() {
    return {
      station, cam: { ...cam }, camT: { ...camT }, holeOpen, introRunning,
      actors: ORDER.map((c) => ({ c, x: actors[c].x, y: actors[c].y, hidden: !!actors[c].hidden, rot: actors[c].rot, gone: gone.has(c), badge: badges[c] ? badges[c].textContent : null })),
      lakitu: lak.style.display === "none" ? null : { x: +lak.dataset.x, y: +lak.dataset.y },
      egg, note: noteState(), noteFlying: !!(eggNote && eggNote.isConnected),
    };
  }

  window.World = {
    open, close, playIntro, skipIntro, showMenu, toCount, chooseCount, toSelect, backToCount, backToMenu, setSelection, playStart,
    firstLine, resetForNewGame, info, stopAll, isIntro: () => introRunning, station: () => station,
    HOLE0, HOLE1, STATION, EDGE, ORDER, GROUND, PIPE_X,
  };
})();
