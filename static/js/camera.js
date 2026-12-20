/* 鏡頭系統（V1.4）。三種模式：
 *   wide   (1) 鏡頭拉遠至全圖可見並固定
 *   follow (2) 鏡頭略為拉近並鎖定（角色移動／切換對象）
 *   focus  (3) 鏡頭略為拉近並鎖定即將使用的物件（咚咚落點、拋在空中的道具、地上的草、轉動的骰子）
 * 世界座標單位是像素（#world 的 CSS 像素）；鏡頭用「彈簧阻尼」逼近目標，轉場平滑且略帶回彈。
 * 第二階段的 3D 版本可實作同樣的 wide()/follow()/focus() 介面。 */
(function () {
  const GEO = { worldW: 1190, worldH: 880 };
  const MUL = { wide: 1, follow: 1.9, focus: 2.5 };

  class Camera {
    constructor(stage, world, geo) {
      this.stage = stage;
      this.world = world;
      this.geo = Object.assign({}, GEO, geo || {});
      this.mode = "wide";
      this.fn = null;
      this.x = this.geo.worldW / 2;
      this.y = this.geo.worldH / 2;
      this.lz = 0;                    // ln(zoom)
      this.vx = this.vy = this.vz = 0;
      this.stiffness = 64;
      this.damping = 15;              // 略小於臨界阻尼 → 轉場有一點回彈
      this._last = 0;
      this._raf = null;
      this.resize();
      this._onResize = () => this.resize();
      window.addEventListener("resize", this._onResize);
      this.snap();
      this.start();
    }

    resize() {
      const r = this.stage.getBoundingClientRect();
      this.vw = r.width || window.innerWidth;
      this.vh = r.height || window.innerHeight;
      this.zFit = Math.min(this.vw / this.geo.worldW, this.vh / this.geo.worldH) * 0.97;
      if (this.lz === 0 && !this._init) { this.lz = Math.log(this.zFit); this._init = true; }
    }

    wide() { this.mode = "wide"; this.fn = null; }
    follow(fn) { this.mode = "follow"; this.fn = fn; }
    focus(fn) { this.mode = "focus"; this.fn = fn; }

    target() {
      const g = this.geo;
      if (this.mode === "wide" || !this.fn) return { x: g.worldW / 2, y: g.worldH / 2, z: this.zFit };
      const p = this.fn() || { x: g.worldW / 2, y: g.worldH / 2 };
      const z = this.zFit * MUL[this.mode];
      const hw = this.vw / (2 * z), hh = this.vh / (2 * z);
      const clamp = (v, lo, hi, half) => (hi - lo <= 2 * half ? (lo + hi) / 2 : Math.min(hi - half, Math.max(lo + half, v)));
      return { x: clamp(p.x, -240, g.worldW + 240, hw), y: clamp(p.y, -180, g.worldH + 140, hh), z };
    }

    snap() {
      const t = this.target();
      this.x = t.x; this.y = t.y; this.lz = Math.log(t.z);
      this.vx = this.vy = this.vz = 0;
      this.apply();
    }

    tick(dt) {
      dt = Math.min(dt, 0.05);
      const t = this.target();
      const steps = Math.ceil(dt / 0.016) || 1, h = dt / steps;
      for (let i = 0; i < steps; i++) {
        this.vx += (this.stiffness * (t.x - this.x) - this.damping * this.vx) * h;
        this.vy += (this.stiffness * (t.y - this.y) - this.damping * this.vy) * h;
        this.vz += (this.stiffness * (Math.log(t.z) - this.lz) - this.damping * this.vz) * h;
        this.x += this.vx * h; this.y += this.vy * h; this.lz += this.vz * h;
      }
      this.apply();
    }

    /** V1.11：鏡頭晃動（與地圖本身的晃動分開）。amp＝畫面高度的百分比；
     *  env：decay（由大而小）、swell（由小而大再變小）、hold（持續，最後 25% 收掉）；hz：晃動的頻率。 */
    shake(ms, amp, opts) {
      opts = opts || {};
      this.shakes = this.shakes || [];
      this.shakes.push({ t0: performance.now(), ms: Math.max(1, ms), amp, env: opts.env || "decay", hz: opts.hz || 30 });
    }
    shakeOffset() {
      const now = performance.now();
      this.shakes = (this.shakes || []).filter((s) => now - s.t0 < s.ms);
      let a = 0, hz = 30;
      this.shakes.forEach((s) => {
        const k = (now - s.t0) / s.ms;
        const e = s.env === "swell" ? Math.sin(Math.PI * k) : (s.env === "hold" ? Math.min(1, (1 - k) / 0.25) : 1 - k);
        const v = s.amp * e;
        if (v > a) { a = v; hz = s.hz; }
      });
      this.shakeAmp = a;                                         // 目前的晃動幅度（給測試讀取）
      if (a <= 0) return { x: 0, y: 0 };
      if (!this._jit || now >= this._jit.next) this._jit = { x: Math.random() * 2 - 1, y: Math.random() * 2 - 1, next: now + 1000 / hz };
      const px = a * this.vh / 100;
      return { x: this._jit.x * px, y: this._jit.y * px * 0.8 };
    }

    apply() {
      const z = Math.exp(this.lz);
      const sh = this.shakeOffset();
      const tx = this.vw / 2 - this.x * z + sh.x, ty = this.vh / 2 - this.y * z + sh.y;
      this.world.style.transform = `translate(${tx.toFixed(2)}px, ${ty.toFixed(2)}px) scale(${z.toFixed(4)})`;
      this.zoom = z;
      this.applyParallax(z);
    }

    /** 視差：layers = [{el, k}]，k=1 與世界同步、k<1 位移與縮放都比較小（看起來較遠）。
     *  全圖（wide）時所有層完全對齊，鏡頭一移動／拉近才會錯位。 */
    setParallax(layers) { this.layers = layers || []; this.applyParallax(Math.exp(this.lz)); }
    applyParallax(z) {
      if (!this.layers) return;
      const cx0 = this.geo.worldW / 2, cy0 = this.geo.worldH / 2;
      this.layers.forEach((L) => {
        const k = L.k;
        const x2 = cx0 + k * (this.x - cx0), y2 = cy0 + k * (this.y - cy0);
        const z2 = this.zFit * Math.pow(z / this.zFit, k);
        const s = z2 / z;
        L.el.style.transform = `translate(${(this.x - x2 * s).toFixed(2)}px, ${(this.y - y2 * s).toFixed(2)}px) scale(${s.toFixed(4)})`;
      });
    }

    settled() {
      const t = this.target();
      return Math.abs(t.x - this.x) < 1.5 && Math.abs(t.y - this.y) < 1.5 && Math.abs(Math.log(t.z) - this.lz) < 0.01
        && Math.abs(this.vx) < 2 && Math.abs(this.vy) < 2 && Math.abs(this.vz) < 0.02;
    }

    start() {
      const loop = (now) => {
        const dt = this._last ? (now - this._last) / 1000 : 0.016;
        this._last = now;
        this.tick(dt);
        if (this.onFrame) this.onFrame(dt);
        this._raf = requestAnimationFrame(loop);
      };
      this._raf = requestAnimationFrame(loop);
    }

    destroy() {
      cancelAnimationFrame(this._raf);
      window.removeEventListener("resize", this._onResize);
    }
  }

  window.Camera = Camera;
})();
