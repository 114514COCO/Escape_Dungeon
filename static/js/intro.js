/* 開場動畫（V1.6）。純前端、不依賴遊戲狀態：
 *   0.0–0.5s  從黑幕淡入：夜空、月亮、山丘上的終點城堡
 *   0.3–5.6s  鏡頭下潛，穿過地面進入地宮（三層視差：遠景／中景／近景速度不同）
 *   5.4–8.5s  四位冒險家依序從左邊跑進大廳（側身走路動畫），列隊停下
 *   8.6–10s   各自跳一下並說一句話
 *   10s       標題「逃離地宮」落下；約 12.5s 自動淡出進入主選單
 * 任何時候點擊畫面、按 Enter／空白鍵／Esc 或按「跳過」都會立刻結束。 */
const Intro = (() => {
  const W = 1280, H = 720;
  const CAM_END = 1500;                      // 鏡頭最後的世界 y
  const K = { far: 0.5, mid: 0.8, near: 1 };
  const SLOTS = [880, 720, 560, 400];        // 四個角色停下的 x（紅最右，黃最左）
  const FEET_Y = 2150;                       // 近景層的地面（腳底）y
  const LINES = { red: "出發！", green: "別擋路～", pink: "讓我先走！", yellow: "挖到寶了！" };
  const ORDER = ["red", "green", "pink", "yellow"];
  const SPEED = 330;

  let raf = null, running = false, onDone = null, t0 = 0, finish = null;
  let els = null;

  const ease = {
    out: (k) => 1 - Math.pow(1 - k, 3),
    inout: (k) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2),
    bounce: (k) => { const n = 7.5625, d = 2.75; if (k < 1 / d) return n * k * k; if (k < 2 / d) return n * (k -= 1.5 / d) * k + 0.75; if (k < 2.5 / d) return n * (k -= 2.25 / d) * k + 0.9375; return n * (k -= 2.625 / d) * k + 0.984375; },
  };
  const clamp01 = (v) => Math.max(0, Math.min(1, v));

  function div(cls, parent, style) {
    const d = document.createElement("div");
    if (cls) d.className = cls;
    if (style) Object.assign(d.style, style);
    if (parent) parent.appendChild(d);
    return d;
  }

  function fit() {
    const stage = document.getElementById("intro-stage");
    const s = Math.min(window.innerWidth / W, window.innerHeight / H);
    stage.style.transform = `scale(${s}) translate(${-W / 2}px, ${-H / 2}px)`;
  }

  function build() {
    const stage = document.getElementById("intro-stage");
    stage.innerHTML = "";
    const far = div("ilayer", stage), mid = div("ilayer", stage), near = div("ilayer", stage);

    // 遠景：夜空、星星、月亮、山丘上的城堡，以及地底的石牆、拱窗、旗幟
    div("sky", far);
    let seed = 7;
    const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    for (let i = 0; i < 70; i++) {
      const st = div("star", far, { left: (-300 + rnd() * 1900) + "px", top: (-200 + rnd() * 700) + "px", animationDelay: (rnd() * 1.6) + "s" });
      if (i % 5 === 0) { st.style.width = st.style.height = "6px"; }
    }
    div("moon", far, { left: "960px", top: "70px" });
    const castle = Sprites.img("tiles", "castle", "intro-castle");
    castle.style.left = "420px"; castle.style.top = "560px";
    far.appendChild(castle);
    div("hill-top", far);
    div("earth", far);
    [[190, 1000], [930, 1000]].forEach(([x, y]) => {
      div("bg-window-beam", far, { left: (x - 35) + "px", top: (y + 150) + "px" });
      const w = Sprites.img("bg", "window", "bg-window"); w.style.left = x + "px"; w.style.top = y + "px"; far.appendChild(w);
    });
    [[80, 880], [1090, 880], [610, 800]].forEach(([x, y]) => {
      const b = Sprites.img("bg", "banner", "bg-banner"); b.style.left = x + "px"; b.style.top = y + "px"; far.appendChild(b);
    });
    [330, 790, 1180].forEach((x, i) => div("bg-chain", far, { left: x + "px", top: "620px", height: (500 + i * 80) + "px" }));

    // 中景：石柱與火把（從畫面下方依序冒出）
    [-60, 330, 720, 1110, 1500].forEach((x) => {
      const top = 1180, h = 1300;
      const pil = div("bg-pillar", mid, { left: x + "px", top: top + "px", height: h + "px" });
      const cap = Sprites.img("bg", "pillar_cap", "cap"); cap.style.top = "0px"; pil.appendChild(cap);
      const shaft = div("shaft", pil, { top: "32px", height: (h - 32) + "px" });
      div("bg-torch", mid, { left: (x - 44) + "px", top: "1520px" });
    });

    // 近景：地板與四位冒險家
    div("floor", near, { top: (FEET_Y - 40) + "px" });
    const chars = ORDER.map((c, i) => {
      const box = div("ichar", near, { left: "-200px", top: FEET_Y + "px" });
      const img = Sprites.img("characters", c);
      box.appendChild(img);
      return { id: c, box, img, slot: SLOTS[i], start: 5.4 + i * 0.5, arrive: 5.4 + i * 0.5 + (SLOTS[i] + 120) / SPEED, bubble: null, pose: "" };
    });
    const logo = div("intro-logo", stage);
    logo.innerHTML = '<h1 class="logo">逃離地宮</h1><p class="logo-sub">ESCAPE THE DUNGEON</p>';
    logo.style.opacity = "0";
    const black = div("black", stage);
    els = { far, mid, near, chars, logo, black, stage };
  }

  function frame(t) {
    const { far, mid, near, chars, logo, black } = els;
    const cam = CAM_END * ease.inout(clamp01((t - 0.3) / 5.3));
    far.style.transform = `translateY(${-(cam * K.far).toFixed(1)}px)`;
    mid.style.transform = `translateY(${-(cam * K.mid).toFixed(1)}px)`;
    near.style.transform = `translateY(${-(cam * K.near).toFixed(1)}px)`;
    black.style.opacity = String(1 - clamp01(t / 0.6));
    chars.forEach((c, i) => {
      let x = -200, pose = "stand", hop = 0;
      if (t >= c.start) {
        const run = Math.min(t, c.arrive) - c.start;
        x = -120 + run * SPEED;
        if (t < c.arrive) pose = "w" + (Math.floor(t * 8) % 2);
        else {
          const since = t - c.arrive;
          const hopAt = 0.15 + i * 0.3;
          if (since > hopAt && since < hopAt + 0.36) hop = Math.sin(((since - hopAt) / 0.36) * Math.PI) * 38;
        }
      }
      c.box.style.left = x.toFixed(1) + "px";
      c.box.style.top = (FEET_Y - hop).toFixed(1) + "px";
      if (c.pose !== pose) {
        c.pose = pose;
        c.img.src = pose === "stand" ? Sprites.url("characters", c.id) : Sprites.url("walk", `${c.id}_${pose[1]}`);
      }
      const bubbleAt = 8.7 + i * 0.35;
      if (t >= bubbleAt && !c.bubble) {
        c.bubble = div("ibubble", near, { left: c.slot + "px", top: (FEET_Y - 150) + "px" });
        c.bubble.textContent = LINES[c.id];
      }
    });
    if (t >= 10) {
      const k = clamp01((t - 10) / 0.9);
      logo.style.opacity = String(Math.min(1, k * 4));
      logo.style.transform = `translate(-50%, -50%) translateY(${((1 - ease.bounce(k)) * -420).toFixed(1)}px)`;
    }
  }

  function play(done) {
    stop(true);
    onDone = done || null;
    running = true;
    build();
    fit();
    window.addEventListener("resize", fit);
    t0 = performance.now();
    frame(0);
    const loop = (now) => {
      if (!running) return;
      const t = (now - t0) / 1000;
      frame(t);
      if (t >= 12.5) { end(); return; }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
  }

  function end() {
    if (!running) return;
    running = false;
    cancelAnimationFrame(raf);
    window.removeEventListener("resize", fit);
    const cb = onDone; onDone = null;
    if (cb) cb();
  }

  function stop(silent) {
    if (!running) return;
    running = false;
    cancelAnimationFrame(raf);
    window.removeEventListener("resize", fit);
    if (!silent && onDone) onDone();
    onDone = null;
  }

  return { play, skip: end, isPlaying: () => running, DURATION: 12.5 };
})();
