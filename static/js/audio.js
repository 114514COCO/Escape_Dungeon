/* 逃離地宮 — 音效與音樂（V1.15）
 *
 * 全部用 Web Audio API 即時合成，沒有任何外部音檔：
 *   ・BGM：16-bit 風格、柔和略古怪的街機配樂（原創）。脈衝波主旋律＋FM 木琴／鐘＋三角波貝斯＋柔和鋪底＋輕打擊，走殘響。
 *   ・SFX：16-bit 與 8-bit 混合的電子音效（脈衝波滑音、FM、雜訊），偶爾加一點寫實的層（腳步、撞擊、碎石）。
 *   ・環境音：較寫實——草原（風、樹葉、鳥鳴）、地宮（低沉的空間聲、火把劈啪、水滴、遠方低鳴）、高空（風）。
 *
 * 用法：Sound.music("dungeon")、Sound.ambience("dungeon")、Sound.sfx("jump", { pitch: 1.1 })。
 * 瀏覽器規定要使用者先點一下／按一個鍵才能出聲；在那之前要求的音樂與環境音會記住，解鎖後自動開始。
 * 音量（音樂／音效／環境）與靜音存在 localStorage 的 escape_audio。按 M 可以切換靜音。
 */
const Sound = (() => {
  "use strict";
  const KEY = "escape_audio";
  const settings = Object.assign({ music: 0.55, sfx: 0.8, amb: 0.6, muted: false }, (() => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { return {}; } })());
  const log = [];                                   // 給測試：播過哪些聲音
  let seq = 0;                                      // 每一筆的流水號（刪掉舊紀錄後仍可用來比對「從某一刻以後」）
  const note = (kind, name) => { log.push({ i: seq++, t: performance.now(), kind, name }); if (log.length > 3000) log.splice(0, 1000); };

  let ac = null, master = null, buses = null, unlocked = false;
  let wantMusic = null, wantAmb = null;
  let curMusic = null, curAmb = null;
  const lastPlay = {};                              // 同一個音效的最短間隔（避免同時疊太多）

  // ------------------------------------------------------------------ 基本建置
  function build(ctx, out) {
    const b = {};
    b.comp = ctx.createDynamicsCompressor();
    b.comp.threshold.value = -14; b.comp.knee.value = 10; b.comp.ratio.value = 3.5; b.comp.attack.value = 0.004; b.comp.release.value = 0.2;
    b.comp.connect(out);
    b.reverb = ctx.createConvolver();
    b.reverb.buffer = impulse(ctx, 2.4, 2.6);
    b.revGain = ctx.createGain(); b.revGain.gain.value = 0.32;
    b.reverb.connect(b.revGain); b.revGain.connect(b.comp);
    b.music = ctx.createGain(); b.sfx = ctx.createGain(); b.amb = ctx.createGain();
    [b.music, b.sfx, b.amb].forEach((g) => g.connect(b.comp));
    b.musicRev = ctx.createGain(); b.musicRev.gain.value = 0.55; b.music.connect(b.musicRev); b.musicRev.connect(b.reverb);
    b.sfxRev = ctx.createGain(); b.sfxRev.gain.value = 0.25; b.sfx.connect(b.sfxRev); b.sfxRev.connect(b.reverb);
    b.ambRev = ctx.createGain(); b.ambRev.gain.value = 0.5; b.amb.connect(b.ambRev); b.ambRev.connect(b.reverb);
    b.noise = { white: noiseBuf(ctx, "white"), pink: noiseBuf(ctx, "pink"), brown: noiseBuf(ctx, "brown") };
    b.waves = {
      p12: pulseWave(ctx, 0.125, 0), p25: pulseWave(ctx, 0.25, 0), p50: pulseWave(ctx, 0.5, 0),
      soft25: pulseWave(ctx, 0.25, 7), soft50: pulseWave(ctx, 0.5, 6), organ: organWave(ctx),
    };
    return b;
  }
  function ensure() {
    if (ac) return ac;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ac = new AC({ latencyHint: "interactive" });
    master = ac.createGain();
    master.connect(ac.destination);
    buses = build(ac, master);
    applyVolumes();
    return ac;
  }
  function applyVolumes() {
    if (!ac) return;
    const t = ac.currentTime;
    master.gain.setTargetAtTime(settings.muted ? 0 : 1, t, 0.03);
    buses.music.gain.setTargetAtTime(settings.music * 0.55, t, 0.05);
    buses.sfx.gain.setTargetAtTime(settings.sfx * 0.9, t, 0.03);
    buses.amb.gain.setTargetAtTime(settings.amb * 0.8, t, 0.05);
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(settings)); } catch (e) { /* */ } }
  function unlock() {
    if (!ensure()) return;
    if (ac.state !== "running") ac.resume();
    if (!unlocked) {
      unlocked = true;
      if (wantMusic) startMusic(wantMusic.name, wantMusic.opts);
      if (wantAmb) startAmb(wantAmb);
    }
  }
  // 分頁切到背景時計時器會變慢（配樂會斷斷續續），乾脆暫停整個聲音；回來時再繼續
  document.addEventListener("visibilitychange", () => {
    if (!ac || !unlocked) return;
    if (document.hidden) ac.suspend(); else ac.resume();
  });
  ["pointerdown", "keydown", "touchstart"].forEach((ev) => window.addEventListener(ev, unlock, { capture: true, passive: true }));

  function impulse(ctx, secs, decay) {
    const n = Math.floor(ctx.sampleRate * secs), buf = ctx.createBuffer(2, n, ctx.sampleRate);
    for (let c = 0; c < 2; c++) {
      const d = buf.getChannelData(c);
      for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, decay) * (i < 400 ? i / 400 : 1);
    }
    return buf;
  }
  function noiseBuf(ctx, kind) {
    const n = ctx.sampleRate * 2, buf = ctx.createBuffer(1, n, ctx.sampleRate), d = buf.getChannelData(0);
    let b0 = 0, b1 = 0, b2 = 0, last = 0;
    for (let i = 0; i < n; i++) {
      const w = Math.random() * 2 - 1;
      if (kind === "pink") { b0 = 0.99765 * b0 + w * 0.099; b1 = 0.963 * b1 + w * 0.2965; b2 = 0.57 * b2 + w * 1.0527; d[i] = (b0 + b1 + b2 + w * 0.1848) * 0.2; }
      else if (kind === "brown") { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.2; }
      else d[i] = w;
    }
    return buf;
  }
  /** 脈衝波（8-bit 的方波家族）。soft>0 時把高次諧波壓低（16-bit 的柔和音色）。 */
  function pulseWave(ctx, duty, soft) {
    const N = 48, re = new Float32Array(N), im = new Float32Array(N);
    for (let n = 1; n < N; n++) {
      const roll = soft ? 1 / (1 + Math.pow(n / soft, 2)) : 1;
      re[n] = (Math.sin(2 * Math.PI * n * duty) / (n * Math.PI)) * roll;
      im[n] = ((1 - Math.cos(2 * Math.PI * n * duty)) / (n * Math.PI)) * roll;
    }
    return ctx.createPeriodicWave(re, im);
  }
  function organWave(ctx) {
    const re = new Float32Array(8), im = new Float32Array(8);
    [0, 1, 0.55, 0.32, 0.18, 0.1, 0.06, 0.03].forEach((v, i) => { im[i] = v; });
    return ctx.createPeriodicWave(re, im);
  }

  // ------------------------------------------------------------------ 合成積木
  const N2F = (() => {
    const map = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
    return (n) => {
      if (typeof n === "number") return n;
      if (/^[\d.]+$/.test(n)) return parseFloat(n);
      const m = /^([A-G])([#b]?)(-?\d)$/.exec(n);
      if (!m) return 440;
      const semi = map[m[1]] + (m[2] === "#" ? 1 : m[2] === "b" ? -1 : 0) + (parseInt(m[3]) + 1) * 12;
      return 440 * Math.pow(2, (semi - 69) / 12);
    };
  })();

  /** 一個音：wave＝sine/triangle/square/sawtooth 或 buses.waves 裡的名稱。 */
  function tone(ctx, B, out, t, o) {
    const osc = ctx.createOscillator();
    if (o.wave && B.waves[o.wave]) osc.setPeriodicWave(B.waves[o.wave]); else osc.type = o.wave || "sine";
    const f = N2F(o.f);
    osc.frequency.setValueAtTime(f, t);
    if (o.to) {
      if (o.slide === "lin") osc.frequency.linearRampToValueAtTime(N2F(o.to), t + (o.slideT || o.dur));
      else osc.frequency.exponentialRampToValueAtTime(Math.max(20, N2F(o.to)), t + (o.slideT || o.dur));
    }
    if (o.detune) osc.detune.value = o.detune;
    let node = osc;
    if (o.vib) {
      const l = ctx.createOscillator(), lg = ctx.createGain();
      l.frequency.value = o.vibRate || 5.5; lg.gain.value = f * o.vib;
      l.connect(lg); lg.connect(osc.frequency); l.start(t + (o.vibDelay || 0)); l.stop(t + o.dur + (o.rel || 0.05) + 0.1);
    }
    if (o.lp || o.hp || o.bp) {
      const fl = ctx.createBiquadFilter();
      fl.type = o.lp ? "lowpass" : (o.hp ? "highpass" : "bandpass");
      fl.frequency.value = o.lp || o.hp || o.bp; fl.Q.value = o.q || 0.8;
      if (o.lpTo) fl.frequency.exponentialRampToValueAtTime(o.lpTo, t + o.dur);
      node.connect(fl); node = fl;
    }
    const g = ctx.createGain();
    const v = o.vol == null ? 0.3 : o.vol, a = o.att == null ? 0.005 : o.att, rel = o.rel == null ? 0.05 : o.rel;
    const sus = o.sus == null ? 1 : o.sus;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(v, t + a);
    if (o.dec) g.gain.setTargetAtTime(v * sus, t + a, o.dec);
    g.gain.setValueAtTime(o.dec ? v * sus : v, t + Math.max(a, o.dur - 0.001));
    g.gain.setTargetAtTime(0.0001, t + o.dur, rel / 4);
    node.connect(g);
    if (o.pan) { const p = ctx.createStereoPanner(); p.pan.value = o.pan; g.connect(p); p.connect(out); } else g.connect(out);
    osc.start(t); osc.stop(t + o.dur + rel + 0.05);
    return osc;
  }
  /** 雜訊：kind＝white/pink/brown，可加濾波與包絡。 */
  function noise(ctx, B, out, t, o) {
    const src = ctx.createBufferSource();
    src.buffer = B.noise[o.kind || "white"];
    src.loop = true;
    src.playbackRate.value = o.rate || 1;
    let node = src;
    const fl = ctx.createBiquadFilter();
    fl.type = o.type || "bandpass"; fl.frequency.value = o.freq || 1200; fl.Q.value = o.q || 0.9;
    if (o.freqTo) fl.frequency.exponentialRampToValueAtTime(Math.max(30, o.freqTo), t + o.dur);
    node.connect(fl); node = fl;
    const g = ctx.createGain(), v = o.vol == null ? 0.25 : o.vol, a = o.att == null ? 0.003 : o.att;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(v, t + a);
    if (o.shape === "flat") g.gain.setValueAtTime(v, t + o.dur * 0.8);
    g.gain.exponentialRampToValueAtTime(0.0001, t + o.dur);
    node.connect(g);
    if (o.pan) { const p = ctx.createStereoPanner(); p.pan.value = o.pan; g.connect(p); p.connect(out); } else g.connect(out);
    src.start(t, Math.random() * 1.5); src.stop(t + o.dur + 0.05);
    return src;
  }
  /** 兩個運算子的 FM（木琴、鐘、卡林巴琴的音色）。 */
  function fm(ctx, B, out, t, o) {
    const f = N2F(o.f);
    const car = ctx.createOscillator(), mod = ctx.createOscillator(), mg = ctx.createGain(), g = ctx.createGain();
    car.frequency.value = f; mod.frequency.value = f * (o.ratio || 3.5);
    mg.gain.setValueAtTime(f * (o.index || 2.5), t);
    mg.gain.exponentialRampToValueAtTime(Math.max(1, f * 0.05), t + (o.modDec || o.dur * 0.6));
    mod.connect(mg); mg.connect(car.frequency);
    const v = o.vol == null ? 0.25 : o.vol;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(v, t + (o.att || 0.003));
    g.gain.exponentialRampToValueAtTime(0.0001, t + o.dur);
    car.connect(g);
    if (o.pan) { const p = ctx.createStereoPanner(); p.pan.value = o.pan; g.connect(p); p.connect(out); } else g.connect(out);
    car.start(t); mod.start(t); car.stop(t + o.dur + 0.05); mod.stop(t + o.dur + 0.05);
  }
  const R = (a, b) => a + Math.random() * (b - a);

  // ------------------------------------------------------------------ 音效（每一個都是 (ctx, buses, out, t, opts) → 播放）
  // 命名：ui_* 介面；dice_* 骰子；其餘依動作。p＝音高倍率。
  const SFX = {
    // ---- 介面
    ui_click: (c, B, o, t, x) => tone(c, B, o, t, { wave: "p25", f: 1320 * x.p, dur: 0.035, vol: 0.12, rel: 0.02 }),
    ui_confirm: (c, B, o, t, x) => { tone(c, B, o, t, { wave: "soft25", f: 880 * x.p, dur: 0.06, vol: 0.16 }); tone(c, B, o, t + 0.065, { wave: "soft25", f: 1320 * x.p, dur: 0.1, vol: 0.16, rel: 0.08 }); },
    ui_cancel: (c, B, o, t, x) => { tone(c, B, o, t, { wave: "soft25", f: 660 * x.p, dur: 0.06, vol: 0.14 }); tone(c, B, o, t + 0.065, { wave: "soft25", f: 440 * x.p, dur: 0.1, vol: 0.14, rel: 0.08 }); },
    ui_open: (c, B, o, t, x) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 900, freqTo: 3200, q: 1.2, dur: 0.16, vol: 0.12 }); tone(c, B, o, t + 0.04, { wave: "soft50", f: 660, to: 990, dur: 0.1, vol: 0.08 }); },
    ui_toast: (c, B, o, t, x) => fm(c, B, o, t, { f: 1568 * x.p, ratio: 2, index: 1.2, dur: 0.35, vol: 0.12 }),
    ui_error: (c, B, o, t, x) => { tone(c, B, o, t, { wave: "p50", f: 140, dur: 0.09, vol: 0.12, lp: 1200 }); tone(c, B, o, t + 0.11, { wave: "p50", f: 120, dur: 0.12, vol: 0.12, lp: 1200 }); },
    cheat: (c, B, o, t) => { ["C6", "E6", "G6", "C7", "E7", "G7"].forEach((n, i) => fm(c, B, o, t + i * 0.05, { f: n, ratio: 3.01, index: 1.4, dur: 0.5, vol: 0.13 })); noise(c, B, o, t, { kind: "white", type: "highpass", freq: 5000, dur: 0.45, vol: 0.05 }); },
    // ---- 轉場（黑色方塊）
    transition_close: (c, B, o, t) => { for (let i = 0; i < 8; i++) tone(c, B, o, t + i * 0.045, { wave: "p12", f: 1600 - i * 140, dur: 0.03, vol: 0.07 }); noise(c, B, o, t, { kind: "pink", type: "lowpass", freq: 2400, freqTo: 300, dur: 0.45, vol: 0.12 }); },
    transition_open: (c, B, o, t) => { for (let i = 0; i < 8; i++) tone(c, B, o, t + i * 0.045, { wave: "p12", f: 500 + i * 140, dur: 0.03, vol: 0.07 }); noise(c, B, o, t, { kind: "pink", type: "lowpass", freq: 300, freqTo: 2600, dur: 0.45, vol: 0.1 }); },
    card: (c, B, o, t) => { ["E5", "A5", "C#6", "E6"].forEach((n, i) => fm(c, B, o, t + i * 0.07, { f: n, ratio: 2, index: 1.6, dur: 0.6, vol: 0.12 })); },
    // ---- 骰子
    dice_tick: (c, B, o, t, x) => { tone(c, B, o, t, { wave: "triangle", f: R(950, 1150) * x.p, dur: 0.018, vol: 0.12, rel: 0.01 }); noise(c, B, o, t, { kind: "white", type: "highpass", freq: 3500, dur: 0.02, vol: 0.05 }); },
    dice_stop: (c, B, o, t) => { noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 500, dur: 0.12, vol: 0.4 }); tone(c, B, o, t, { wave: "sine", f: 180, to: 90, dur: 0.1, vol: 0.25 }); fm(c, B, o, t + 0.05, { f: "A5", ratio: 3.5, index: 2, dur: 0.5, vol: 0.14 }); fm(c, B, o, t + 0.12, { f: "E6", ratio: 3.5, index: 2, dur: 0.6, vol: 0.12 }); },
    dice_spin: (c, B, o, t) => { tone(c, B, o, t, { wave: "p25", f: 300, to: 900, dur: 0.18, vol: 0.09, lp: 2500 }); noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 2000, dur: 0.2, vol: 0.06 }); },
    // ---- 走路、跳躍
    step: (c, B, o, t, x) => { noise(c, B, o, t, { kind: "white", type: "bandpass", freq: R(1300, 1900) * x.p, q: 2.2, dur: 0.05, vol: 0.13, pan: x.pan }); tone(c, B, o, t, { wave: "sine", f: R(95, 120), to: 60, dur: 0.05, vol: 0.14, pan: x.pan }); },
    step_grass: (c, B, o, t, x) => noise(c, B, o, t, { kind: "white", type: "bandpass", freq: R(2600, 4200), q: 0.8, dur: R(0.05, 0.08), vol: 0.2 * (x.v || 1), pan: x.pan }),
    jump: (c, B, o, t, x) => { tone(c, B, o, t, { wave: "p25", f: 330 * x.p, to: 880 * x.p, dur: 0.14, vol: 0.13, lp: 3200 }); tone(c, B, o, t, { wave: "soft50", f: 165 * x.p, to: 440 * x.p, dur: 0.14, vol: 0.07 }); },
    hop: (c, B, o, t, x) => tone(c, B, o, t, { wave: "soft25", f: 440 * x.p, to: 760 * x.p, dur: 0.08, vol: 0.1 }),
    land: (c, B, o, t, x) => { noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 380, dur: 0.1, vol: 0.35 * (x.v || 1) }); tone(c, B, o, t, { wave: "sine", f: 120, to: 55, dur: 0.08, vol: 0.18 * (x.v || 1) }); },
    // ---- ？方塊、金幣、道具
    bump: (c, B, o, t) => { tone(c, B, o, t, { wave: "triangle", f: 210, to: 80, dur: 0.1, vol: 0.32 }); tone(c, B, o, t, { wave: "p50", f: 160, to: 70, dur: 0.06, vol: 0.08, lp: 900 }); noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 600, dur: 0.09, vol: 0.25 }); },
    coin: (c, B, o, t) => { fm(c, B, o, t, { f: "A6", ratio: 2, index: 0.8, dur: 0.12, vol: 0.12 }); fm(c, B, o, t + 0.07, { f: "E7", ratio: 2, index: 0.8, dur: 0.12, vol: 0.12 }); fm(c, B, o, t + 0.12, { f: "A7", ratio: 2, index: 0.6, dur: 0.45, vol: 0.1 }); },
    item_pop: (c, B, o, t) => { ["C5", "G5", "C6", "E6", "G6"].forEach((n, i) => tone(c, B, o, t + i * 0.035, { wave: "soft25", f: n, dur: 0.05, vol: 0.1 })); },
    pickup: (c, B, o, t) => { ["E5", "G#5", "B5", "E6"].forEach((n, i) => fm(c, B, o, t + i * 0.06, { f: n, ratio: 3.01, index: 1.2, dur: 0.35, vol: 0.14 })); tone(c, B, o, t, { wave: "p25", f: "E5", to: "E6", dur: 0.22, vol: 0.06 }); },
    block_vanish: (c, B, o, t) => { noise(c, B, o, t, { kind: "white", type: "highpass", freq: 2500, freqTo: 7000, dur: 0.2, vol: 0.07 }); tone(c, B, o, t, { wave: "p12", f: 2000, to: 4000, dur: 0.12, vol: 0.05 }); },
    // ---- 管道
    pipe_in: (c, B, o, t) => { tone(c, B, o, t, { wave: "soft50", f: 520, to: 110, dur: 0.42, vol: 0.13, vib: 0.03, vibRate: 18 }); noise(c, B, o, t + 0.05, { kind: "pink", type: "lowpass", freq: 900, freqTo: 140, dur: 0.45, vol: 0.18 }); },
    pipe_bonk: (c, B, o, t, x) => { tone(c, B, o, t, { wave: "sine", f: R(105, 135) * x.p, to: 55, dur: 0.14, vol: 0.38 }); noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 700, dur: 0.12, vol: 0.3 }); tone(c, B, o, t, { wave: "p50", f: 85, dur: 0.05, vol: 0.06, lp: 600 }); },
    pipe_out: (c, B, o, t) => { tone(c, B, o, t, { wave: "soft50", f: 110, to: 520, dur: 0.32, vol: 0.12, vib: 0.03, vibRate: 18 }); noise(c, B, o, t, { kind: "pink", type: "lowpass", freq: 200, freqTo: 1200, dur: 0.3, vol: 0.14 }); },
    // ---- 攀爬
    vine: (c, B, o, t, x) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: R(1800, 2600), q: 1.4, dur: 0.07, vol: 0.08 }); tone(c, B, o, t, { wave: "soft25", f: 520 * x.p, to: 700 * x.p, dur: 0.05, vol: 0.06 }); },
    ladder: (c, B, o, t, x) => { fm(c, B, o, t, { f: R(1800, 2100) * x.p, ratio: 2.76, index: 3, dur: 0.12, vol: 0.06 }); noise(c, B, o, t, { kind: "white", type: "bandpass", freq: 1500, q: 2, dur: 0.04, vol: 0.06 }); },
    // ---- 道具與狀態
    pow: (c, B, o, t) => { noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 900, freqTo: 80, dur: 0.9, vol: 0.9 }); tone(c, B, o, t, { wave: "sine", f: 90, to: 32, dur: 0.6, vol: 0.5 }); tone(c, B, o, t, { wave: "p50", f: 220, to: 55, dur: 0.25, vol: 0.12, lp: 1500 }); noise(c, B, o, t, { kind: "white", type: "highpass", freq: 2000, dur: 0.12, vol: 0.15 }); },
    radish_throw: (c, B, o, t) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 600, freqTo: 2400, q: 2, dur: 0.35, vol: 0.12 }); tone(c, B, o, t, { wave: "soft25", f: 300, to: 900, dur: 0.3, vol: 0.06 }); },
    radish_hit: (c, B, o, t) => { tone(c, B, o, t, { wave: "triangle", f: 420, to: 120, dur: 0.16, vol: 0.35 }); noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 900, dur: 0.12, vol: 0.3 }); fm(c, B, o, t + 0.05, { f: 1200, ratio: 1.41, index: 4, dur: 0.25, vol: 0.08 }); },
    potion: (c, B, o, t) => { for (let i = 0; i < 9; i++) tone(c, B, o, t + i * 0.05 + R(0, 0.02), { wave: "sine", f: R(500, 900) + i * 90, to: R(1200, 1800) + i * 80, dur: 0.05, vol: 0.09 }); ["C6", "E6", "G6"].forEach((n, i) => fm(c, B, o, t + 0.45 + i * 0.06, { f: n, ratio: 2, index: 1, dur: 0.4, vol: 0.1 })); },
    portal: (c, B, o, t) => { tone(c, B, o, t, { wave: "sawtooth", f: 120, to: 1600, dur: 0.6, vol: 0.06, lp: 1800, vib: 0.06, vibRate: 9 }); fm(c, B, o, t + 0.1, { f: 660, ratio: 1.5, index: 6, dur: 0.7, vol: 0.1 }); noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 400, freqTo: 4000, q: 3, dur: 0.6, vol: 0.12 }); },
    barrier: (c, B, o, t) => { noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 500, dur: 0.25, vol: 0.55 }); tone(c, B, o, t, { wave: "sine", f: 75, to: 40, dur: 0.25, vol: 0.4 }); tone(c, B, o, t + 0.05, { wave: "p25", f: "G4", dur: 0.06, vol: 0.06 }); tone(c, B, o, t + 0.11, { wave: "p25", f: "C5", dur: 0.12, vol: 0.06 }); },
    swap: (c, B, o, t) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 500, freqTo: 3000, q: 2, dur: 0.25, vol: 0.12, pan: -0.5 }); noise(c, B, o, t + 0.12, { kind: "pink", type: "bandpass", freq: 3000, freqTo: 500, q: 2, dur: 0.25, vol: 0.12, pan: 0.5 }); tone(c, B, o, t, { wave: "soft25", f: 400, to: 800, dur: 0.12, vol: 0.06 }); tone(c, B, o, t + 0.13, { wave: "soft25", f: 800, to: 400, dur: 0.12, vol: 0.06 }); },
    lakitu: (c, B, o, t) => { const n = noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 700, q: 1.5, dur: 1.2, vol: 0.12, shape: "flat" }); tone(c, B, o, t, { wave: "soft50", f: 180, dur: 1.1, vol: 0.05, vib: 0.08, vibRate: 22 }); return n; },
    teleport: (c, B, o, t) => { ["C7", "G6", "E6", "C6", "G5"].forEach((n, i) => tone(c, B, o, t + i * 0.04, { wave: "p12", f: n, dur: 0.04, vol: 0.07 })); fm(c, B, o, t + 0.2, { f: "C5", ratio: 3.5, index: 3, dur: 0.5, vol: 0.12 }); },
    discard: (c, B, o, t) => { noise(c, B, o, t, { kind: "white", type: "bandpass", freq: 1800, freqTo: 400, q: 0.8, dur: 0.3, vol: 0.16 }); tone(c, B, o, t, { wave: "soft25", f: 600, to: 200, dur: 0.2, vol: 0.06 }); },
    sprout: (c, B, o, t) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 1500, q: 1.2, dur: 0.18, vol: 0.12 }); tone(c, B, o, t + 0.05, { wave: "soft25", f: "G5", to: "D6", dur: 0.12, vol: 0.08 }); },
    pull_tug: (c, B, o, t, x) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: R(500, 800), q: 1.5, dur: 0.12, vol: 0.12 }); tone(c, B, o, t, { wave: "soft50", f: 180 * x.p, to: 150 * x.p, dur: 0.1, vol: 0.06 }); },
    pull_pop: (c, B, o, t) => { tone(c, B, o, t, { wave: "sine", f: 300, to: 1400, dur: 0.07, vol: 0.3 }); noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 1200, dur: 0.15, vol: 0.3 }); ["G5", "C6", "E6"].forEach((n, i) => tone(c, B, o, t + 0.08 + i * 0.05, { wave: "soft25", f: n, dur: 0.06, vol: 0.08 })); },
    door_remove: (c, B, o, t) => { noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 300, dur: 0.6, vol: 0.5 }); noise(c, B, o, t, { kind: "white", type: "bandpass", freq: 800, q: 3, dur: 0.5, vol: 0.06 }); },
    dizzy: (c, B, o, t) => { for (let i = 0; i < 3; i++) tone(c, B, o, t + i * 0.16, { wave: "sine", f: 1200 + i * 200, to: 900, dur: 0.14, vol: 0.06, vib: 0.05, vibRate: 12 }); },
    wake: (c, B, o, t) => { tone(c, B, o, t, { wave: "soft25", f: 220, to: 660, dur: 0.18, vol: 0.1 }); tone(c, B, o, t + 0.2, { wave: "soft25", f: 660, dur: 0.06, vol: 0.08 }); },
    stun_land: (c, B, o, t) => { tone(c, B, o, t, { wave: "triangle", f: 300, to: 70, dur: 0.25, vol: 0.3 }); noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 500, dur: 0.2, vol: 0.35 }); },
    // ---- 世界（開場、主畫面、選角、開始過場）
    skid: (c, B, o, t, x) => noise(c, B, o, t, { kind: "white", type: "bandpass", freq: 2200, freqTo: 900, q: 1.6, dur: x.dur || 0.4, vol: 0.12, shape: "flat" }),
    whoosh: (c, B, o, t) => noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 300, freqTo: 1800, q: 1.4, dur: 0.35, vol: 0.5, att: 0.12 }),
    slowmo: (c, B, o, t) => { noise(c, B, o, t, { kind: "pink", type: "lowpass", freq: 1800, freqTo: 200, dur: 0.6, vol: 0.12 }); tone(c, B, o, t, { wave: "soft50", f: 440, to: 220, dur: 0.5, vol: 0.06 }); },
    crack: (c, B, o, t) => { for (let i = 0; i < 9; i++) noise(c, B, o, t + i * R(0.02, 0.05), { kind: "white", type: "highpass", freq: R(1500, 4000), dur: 0.03, vol: R(0.1, 0.2) }); noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 220, dur: 0.4, vol: 0.3 }); },
    crumble: (c, B, o, t, x) => { const d = x.dur || 1; noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 260, dur: d, vol: 0.6 * (x.v || 1), shape: "flat" }); for (let i = 0; i < 14 * d; i++) noise(c, B, o, t + R(0, d), { kind: "white", type: "bandpass", freq: R(700, 2200), q: 2, dur: R(0.03, 0.07), vol: R(0.05, 0.14) * (x.v || 1), pan: R(-0.6, 0.6) }); },
    rumble: (c, B, o, t, x) => { const d = x.dur || 1.2; noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 140, dur: d, vol: 0.75 * (x.v || 1), att: 0.15, shape: "flat" }); tone(c, B, o, t, { wave: "sine", f: 42, dur: d, vol: 0.2 * (x.v || 1), att: 0.15, vib: 0.2, vibRate: 7 }); },
    debris: (c, B, o, t, x) => { const n = x.n || 10, d = x.dur || 1.2; for (let i = 0; i < n; i++) { const tt = t + R(0, d); noise(c, B, o, tt, { kind: "white", type: "bandpass", freq: R(1200, 3500), q: 3, dur: R(0.02, 0.05), vol: R(0.04, 0.1), pan: R(-0.8, 0.8) }); } },
    bonk_head: (c, B, o, t) => { tone(c, B, o, t, { wave: "triangle", f: 900, to: 220, dur: 0.12, vol: 0.3 }); fm(c, B, o, t, { f: 1400, ratio: 1.41, index: 5, dur: 0.3, vol: 0.08 }); },
    spiky_bounce: (c, B, o, t) => { tone(c, B, o, t, { wave: "sine", f: 160, to: 420, dur: 0.12, vol: 0.18 }); noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 400, dur: 0.06, vol: 0.2 }); },
    spiky_throw: (c, B, o, t) => { tone(c, B, o, t, { wave: "soft25", f: 900, to: 300, dur: 0.22, vol: 0.07 }); noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 1500, freqTo: 600, dur: 0.2, vol: 0.08 }); },
    title_drop: (c, B, o, t) => { noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 300, dur: 0.3, vol: 0.5 }); tone(c, B, o, t, { wave: "sine", f: 90, to: 45, dur: 0.25, vol: 0.4 }); ["C5", "G5", "C6", "E6", "G6", "C7"].forEach((n, i) => fm(c, B, o, t + 0.12 + i * 0.05, { f: n, ratio: 3.01, index: 1.5, dur: 0.8, vol: 0.09 })); },
    menu_in: (c, B, o, t) => { ["G5", "B5", "D6"].forEach((n, i) => fm(c, B, o, t + i * 0.06, { f: n, ratio: 2, index: 1, dur: 0.4, vol: 0.07 })); },
    badge: (c, B, o, t, x) => { tone(c, B, o, t, { wave: "p25", f: 660 * x.p, dur: 0.05, vol: 0.1 }); tone(c, B, o, t + 0.05, { wave: "p25", f: 990 * x.p, dur: 0.09, vol: 0.1 }); },
    gesture_red: (c, B, o, t) => { fm(c, B, o, t, { f: "E6", ratio: 3.01, index: 1.6, dur: 0.5, vol: 0.13 }); fm(c, B, o, t + 0.1, { f: "B6", ratio: 3.01, index: 1.6, dur: 0.6, vol: 0.12 }); },
    gesture_green: (c, B, o, t) => { tone(c, B, o, t, { wave: "p25", f: 500, to: 1400, dur: 0.09, vol: 0.12 }); tone(c, B, o, t + 0.11, { wave: "p25", f: 1300, to: 1500, dur: 0.06, vol: 0.1 }); },
    gesture_pink: (c, B, o, t) => { ["C6", "E6", "G6", "C7"].forEach((n, i) => fm(c, B, o, t + i * 0.07, { f: n, ratio: 2, index: 1, dur: 0.5, vol: 0.1 })); },
    gesture_yellow: (c, B, o, t) => { for (let i = 0; i < 3; i++) tone(c, B, o, t + i * 0.2, { wave: "sine", f: 220, to: 520, dur: 0.1, vol: 0.18 }); },
    bye: (c, B, o, t) => { tone(c, B, o, t, { wave: "soft25", f: "G5", dur: 0.08, vol: 0.08 }); tone(c, B, o, t + 0.1, { wave: "soft25", f: "D5", dur: 0.14, vol: 0.08 }); },
    fall_whistle: (c, B, o, t) => tone(c, B, o, t, { wave: "sine", f: 1500, to: 300, dur: 0.9, vol: 0.09, vib: 0.01, vibRate: 7 }),
    talk: (c, B, o, t, x) => { const base = x.f || 520; for (let i = 0; i < (x.n || 4); i++) tone(c, B, o, t + i * 0.065, { wave: "soft25", f: base * R(0.85, 1.25), dur: 0.045, vol: 0.06, rel: 0.02 }); },
    note_flutter: (c, B, o, t) => { for (let i = 0; i < 3; i++) noise(c, B, o, t + i * 0.06, { kind: "white", type: "bandpass", freq: R(2500, 4500), q: 1.5, dur: 0.04, vol: 0.05 }); },
    note_catch: (c, B, o, t) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 800, freqTo: 3000, dur: 0.3, vol: 0.12 }); ["A5", "C#6", "E6", "A6"].forEach((n, i) => fm(c, B, o, t + 0.25 + i * 0.07, { f: n, ratio: 3.01, index: 1.4, dur: 0.6, vol: 0.11 })); },
    note_miss: (c, B, o, t) => { tone(c, B, o, t, { wave: "soft25", f: "E5", dur: 0.12, vol: 0.08 }); tone(c, B, o, t + 0.14, { wave: "soft25", f: "Eb5", dur: 0.12, vol: 0.08 }); tone(c, B, o, t + 0.28, { wave: "soft25", f: "D5", dur: 0.35, vol: 0.08, vib: 0.02 }); },
    paper_burn: (c, B, o, t) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 700, freqTo: 1600, q: 0.7, dur: 1.8, vol: 0.2, shape: "flat", att: 0.2 }); for (let i = 0; i < 26; i++) noise(c, B, o, t + R(0, 1.7), { kind: "white", type: "highpass", freq: R(2000, 5000), dur: 0.015, vol: R(0.05, 0.14) }); },
    // ---- 結局
    thwomp_fall: (c, B, o, t) => { noise(c, B, o, t, { kind: "pink", type: "bandpass", freq: 2400, freqTo: 400, q: 1.5, dur: 0.12, vol: 0.14 }); tone(c, B, o, t, { wave: "p25", f: 1200, to: 200, dur: 0.11, vol: 0.06 }); },
    thwomp_hit: (c, B, o, t) => { noise(c, B, o, t, { kind: "brown", type: "lowpass", freq: 700, dur: 0.5, vol: 0.9 }); tone(c, B, o, t, { wave: "sine", f: 70, to: 30, dur: 0.4, vol: 0.55 }); tone(c, B, o, t, { wave: "p50", f: 110, to: 40, dur: 0.12, vol: 0.12, lp: 900 }); noise(c, B, o, t, { kind: "white", type: "highpass", freq: 2500, dur: 0.08, vol: 0.12 }); },
    climb_out: (c, B, o, t) => { ["C5", "D5", "E5", "G5", "C6"].forEach((n, i) => tone(c, B, o, t + i * 0.06, { wave: "soft25", f: n, dur: 0.06, vol: 0.08 })); },
    confetti: (c, B, o, t) => { for (let i = 0; i < 6; i++) noise(c, B, o, t + R(0, 0.3), { kind: "white", type: "highpass", freq: R(3000, 6000), dur: 0.03, vol: 0.05, pan: R(-0.8, 0.8) }); tone(c, B, o, t, { wave: "sine", f: 300, to: 900, dur: 0.06, vol: 0.15 }); },
    star_bounce: (c, B, o, t, x) => fm(c, B, o, t, { f: (x.f || 1760) * R(0.9, 1.15), ratio: 2, index: 0.8, dur: 0.25, vol: 0.05, pan: x.pan }),
  };

  // ------------------------------------------------------------------ 配樂（原創；音符記法：音名八度/長度（16 分音符），r＝休止，+ 連接和弦）
  // 依和弦自動產生的伴奏：木琴琶音、貝斯
  const CH = { C: ["C", "E", "G"], Dm: ["D", "F", "A"], D: ["D", "F#", "A"], Em: ["E", "G", "B"], F: ["F", "A", "C"], G: ["G", "B", "D"], Am: ["A", "C", "E"],
    Bb: ["Bb", "D", "F"], Gm: ["G", "Bb", "D"], A7: ["A", "C#", "E"], CE: ["E", "G", "C"], Fm: ["F", "Ab", "C"], Eb: ["Eb", "G", "Bb"] };
  const SEMI = { C: 0, "C#": 1, Db: 1, D: 2, "D#": 3, Eb: 3, E: 4, F: 5, "F#": 6, Gb: 6, G: 7, "G#": 8, Ab: 8, A: 9, "A#": 10, Bb: 10, B: 11 };
  /** 和弦組成音（由根音往上排，超過就升八度），回傳頻率字串。 */
  const chordHz = (c, oct) => {
    let prev = -1;
    return CH[c].map((n) => { let m = SEMI[n] + (oct + 1) * 12; while (m <= prev) m += 12; prev = m; return (440 * Math.pow(2, (m - 69) / 12)).toFixed(2); });
  };
  const arp = (chords, oct, pat) => chords.map((c) => pat.map((p) => (p === "r" ? "r/2" : `${chordHz(c, oct)[p]}/2`)).join(" ")).join(" ");
  const pad = (chords, oct) => chords.map((c) => chordHz(c, oct).join("+") + "/16").join(" ");
  const TRACKS = {
    overworld: {              // 開場世界：晴天、彈跳、略古怪（C 大調＋利底亞的升 Fa）
      bpm: 118, swing: 0.12,
      lead: "C5/2 r/1 E5/1 G5/2 r/2 A5/1 G5/1 E5/2 C5/2 r/2 " + "D5/2 r/1 F#5/1 A5/2 r/2 B5/1 A5/1 F#5/2 D5/2 r/2 " +
            "E5/2 G5/2 C6/3 B5/1 A5/2 G5/2 E5/2 D5/2 " + "C5/2 D5/1 E5/1 G5/4 r/4 G4/2 r/2 " +
            "A5/2 r/1 G5/1 F5/2 E5/2 D5/2 E5/1 F5/1 G5/4 " + "F5/2 r/1 E5/1 D5/2 C5/2 B4/2 C5/1 D5/1 E5/4 " +
            "D5/2 F#5/2 A5/2 C6/2 B5/2 A5/2 G5/2 F#5/2 " + "G5/3 E5/1 C5/2 D5/2 C5/4 r/4",
      bass: "C3/2 r/2 G3/2 r/2 C3/2 r/2 G3/2 E3/2 " + "D3/2 r/2 A3/2 r/2 D3/2 r/2 A3/2 F#3/2 " + "C3/2 r/2 G3/2 r/2 A2/2 r/2 E3/2 r/2 " + "G2/2 r/2 D3/2 r/2 G2/2 r/2 B2/2 D3/2 " +
            "F2/2 r/2 C3/2 r/2 F2/2 r/2 C3/2 A2/2 " + "E3/2 r/2 B2/2 r/2 C3/2 r/2 G2/2 r/2 " + "D3/2 r/2 A2/2 r/2 D3/2 r/2 F#3/2 A3/2 " + "G2/2 r/2 D3/2 r/2 C3/4 r/4",
      chords: ["C", "D", "C", "G", "F", "Em", "D", "G"],
      bellPat: ["r", 0, "r", 1, "r", 2, "r", 1], bellOct: 5,
      drums: ("k/2 h/2 s/2 h/2 k/2 h/1 w/1 s/2 h/2 ").repeat(7) + "k/2 h/2 s/2 h/2 k/1 k/1 s/1 s/1 s/1 w/1 w/2",
      inst: { lead: "lead", bass: "pluck", bell: "kalimba", pad: "pad" },
    },
    dungeon: {                // 地宮：柔和、神祕又有點滑稽（D 多利亞）
      bpm: 92, swing: 0.16,
      lead: "D5/3 F5/1 A5/2 r/2 G5/1 F5/1 E5/2 D5/2 r/2 " + "B4/2 r/2 D5/2 F5/2 E5/4 r/4 " + "C5/3 E5/1 G5/2 r/2 F5/1 E5/1 D5/2 C5/2 r/2 " + "A4/2 r/2 C5/2 E5/2 D5/4 r/4 " +
            "D5/2 F5/2 Bb5/3 A5/1 G5/2 F5/2 D5/4 " + "C5/2 F5/2 A5/4 G5/2 F5/2 r/4 " + "G4/2 Bb4/2 D5/2 G5/2 F5/2 D5/2 Bb4/2 G4/2 " + "A4/2 C#5/2 E5/2 G5/2 F5/1 E5/1 C#5/2 A4/4",
      bass: "D3/4 A2/4 D3/4 F3/4 " + "D3/4 C3/4 B2/4 A2/4 " + "C3/4 G2/4 C3/4 E3/4 " + "C3/4 D3/4 E3/4 G2/4 " + "Bb2/4 F3/4 Bb2/4 D3/4 " + "F2/4 C3/4 F3/4 A2/4 " + "G2/4 D3/4 Bb2/4 G2/4 " + "A2/4 E3/4 C#3/4 E3/4",
      chords: ["Dm", "Dm", "C", "C", "Bb", "F", "Gm", "A7"],
      bellPat: [0, "r", 2, "r", 1, "r", 2, "r"], bellOct: 5,
      drums: ("k/4 h/4 s/4 h/2 w/2 ").repeat(8),
      inst: { lead: "flute", bass: "pizz", bell: "marimba", pad: "pad" },
    },
    tension: {                // 結局：咚咚砸下、地圖崩塌（緊張的固定音型）
      bpm: 150, swing: 0,
      lead: "A4/1 r/7 A4/1 r/3 G#4/2 r/2 ".repeat(2) + "G4/1 r/7 G4/1 r/3 F#4/2 r/2 ".repeat(2),
      bass: "D2/2 D2/2 F2/2 D2/2 G#2/2 A2/2 D3/2 D2/2 ".repeat(2) + "C2/2 C2/2 Eb2/2 C2/2 F#2/2 G2/2 C3/2 C2/2 ".repeat(2),
      chords: ["Dm", "Dm", "C", "C"],
      bellPat: [0, 1, 2, 1, 0, 1, 2, 1], bellOct: 4,
      drums: "k/2 h/2 s/2 h/2 k/2 k/2 s/2 h/2 ".repeat(4),
      inst: { lead: "stab", bass: "pluck", bell: "marimba", pad: null },
    },
    clouds: {                 // 雲上城堡：明亮、溫柔的慶祝（F 大調）
      bpm: 108, swing: 0.1,
      lead: "C5/2 F5/2 A5/4 G5/2 F5/2 A5/4 " + "G5/2 E5/2 C5/4 D5/2 E5/2 G5/4 " + "A5/2 F5/2 D5/4 E5/2 F5/2 A5/4 " + "Bb5/3 A5/1 G5/2 F5/2 D5/4 r/4 " +
            "C6/2 A5/2 F5/4 G5/2 A5/2 C6/4 " + "D6/2 C6/2 G5/4 A5/2 Bb5/2 C6/4 " + "Bb5/2 D6/2 F6/2 D6/2 C6/2 E6/2 G6/2 E6/2 " + "F6/4 C6/2 A5/2 F5/4 r/4",
      bass: null,
      chords: ["F", "C", "Dm", "Bb", "F", "C", "Bb", "F"],
      bassFrom: "chords",
      bellPat: [0, 1, 2, 1, 0, 1, 2, 1], bellOct: 5,
      drums: ("k/4 h/2 h/2 s/4 h/2 w/2 ").repeat(7) + "k/2 k/2 s/2 s/2 s/1 s/1 s/1 s/1 w/2 w/2",
      inst: { lead: "lead", bass: "pluck", bell: "celesta", pad: "pad" },
    },
    // 短曲（只播一次）
    j_start: { bpm: 160, once: true, lead: "C5/1 E5/1 G5/1 C6/3 G5/1 C6/5", bass: "C3/6 G2/1 C3/5", drums: "k/2 s/1 s/1 s/2 k/1 s/5", inst: { lead: "lead", bass: "pluck" } },
    j_victory: { bpm: 140, once: true, lead: "G5/2 G5/1 G5/1 C6/4 B5/2 C6/2 E6/4 D6/2 E6/2 G6/8", bass: "C3/4 G2/4 C3/4 G2/4 C3/8 r/4", drums: "k/4 s/4 k/4 s/4 k/2 s/2 s/2 s/2 r/4", inst: { lead: "lead", bass: "pluck" } },
  };
  function parsePart(str) {
    if (!str) return [];
    let pos = 0;
    return str.trim().split(/\s+/).map((tok) => {
      const [n, l] = tok.split("/");
      const ev = { at: pos, len: parseInt(l, 10), notes: n === "r" ? [] : n.split("+") };
      pos += ev.len;
      return ev;
    });
  }
  const partLen = (evs) => evs.reduce((s, e) => s + e.len, 0);
  function compile(name) {
    const T = TRACKS[name];
    if (T._c) return T._c;
    const parts = {};
    parts.lead = parsePart(T.lead);
    if (T.bass) parts.bass = parsePart(T.bass);
    else if (T.bassFrom === "chords") parts.bass = parsePart(T.chords.map((c) => { const r = CH[c][0], f = CH[c][2]; return `${r}2/2 r/2 ${f}2/2 r/2 ${r}3/2 r/2 ${f}2/2 ${r}2/2`; }).join(" "));
    if (T.chords && T.bellPat) parts.bell = parsePart(arp(T.chords, T.bellOct, T.bellPat));
    if (T.chords && T.inst.pad) parts.pad = parsePart(pad(T.chords, 4));
    parts.drums = parsePart(T.drums);
    const len = partLen(parts.lead);
    T._c = { parts, len };
    return T._c;
  }
  /** 樂器 */
  function playInst(ctx, B, out, inst, f, t, d, vel) {
    const v = vel || 1;
    switch (inst) {
      case "lead":    tone(ctx, B, out, t, { wave: "soft25", f, dur: d * 0.82, vol: 0.13 * v, att: 0.01, dec: 0.12, sus: 0.7, rel: 0.12, vib: 0.006, vibRate: 5.2, vibDelay: 0.12, lp: 3400 }); break;
      case "flute":   tone(ctx, B, out, t, { wave: "soft50", f, dur: d * 0.6, vol: 0.1 * v, att: 0.03, dec: 0.1, sus: 0.6, rel: 0.15, vib: 0.008, vibRate: 5, vibDelay: 0.08, lp: 2200 }); break;
      case "stab":    tone(ctx, B, out, t, { wave: "p25", f, dur: d * 0.5, vol: 0.09 * v, rel: 0.06, lp: 2600 }); tone(ctx, B, out, t, { wave: "p25", f: N2F(f) * 1.5, dur: d * 0.5, vol: 0.05 * v, rel: 0.06, lp: 2600 }); break;
      case "pluck":   tone(ctx, B, out, t, { wave: "triangle", f, dur: d * 0.55, vol: 0.3 * v, att: 0.004, dec: 0.08, sus: 0.45, rel: 0.05 }); break;
      case "pizz":    tone(ctx, B, out, t, { wave: "triangle", f, dur: 0.16, vol: 0.32 * v, att: 0.003, dec: 0.05, sus: 0.3, rel: 0.08 }); fm(ctx, B, out, t, { f, ratio: 1, index: 1.2, dur: 0.25, vol: 0.06 * v }); break;
      case "kalimba": fm(ctx, B, out, t, { f, ratio: 4.0, index: 2.2, modDec: 0.05, dur: 0.6, vol: 0.075 * v }); break;
      case "marimba": fm(ctx, B, out, t, { f, ratio: 3.93, index: 1.8, modDec: 0.04, dur: 0.45, vol: 0.07 * v }); break;
      case "celesta": fm(ctx, B, out, t, { f, ratio: 3.01, index: 1.4, modDec: 0.2, dur: 1.0, vol: 0.06 * v }); break;
      case "pad":     [-7, 7].forEach((dt) => tone(ctx, B, out, t, { wave: "sawtooth", f, detune: dt, dur: d, vol: 0.018 * v, att: d * 0.3, rel: d * 0.4, lp: 900 })); break;
      default: break;
    }
  }
  function playDrum(ctx, B, out, k, t) {
    if (k === "k") { tone(ctx, B, out, t, { wave: "sine", f: 140, to: 48, dur: 0.12, vol: 0.4, rel: 0.05 }); noise(ctx, B, out, t, { kind: "brown", type: "lowpass", freq: 300, dur: 0.05, vol: 0.2 }); }
    else if (k === "s") { noise(ctx, B, out, t, { kind: "white", type: "bandpass", freq: 1800, q: 0.7, dur: 0.12, vol: 0.12 }); tone(ctx, B, out, t, { wave: "triangle", f: 220, to: 160, dur: 0.06, vol: 0.08 }); }
    else if (k === "h") noise(ctx, B, out, t, { kind: "white", type: "highpass", freq: 7000, dur: 0.03, vol: 0.05 });
    else if (k === "o") noise(ctx, B, out, t, { kind: "white", type: "highpass", freq: 6000, dur: 0.15, vol: 0.05 });
    else if (k === "w") fm(ctx, B, out, t, { f: R(780, 900), ratio: 2.4, index: 2.5, modDec: 0.01, dur: 0.07, vol: 0.09 });
  }
  /** 播放一首曲子（迴圈或只播一次）：每 25ms 往前排程 0.15 秒內的音符。 */
  function startMusic(name, opts) {
    stopMusic(opts && opts.fade != null ? opts.fade : 0.6);
    if (!TRACKS[name]) return;
    const T = TRACKS[name], C = compile(name);
    const g = ac.createGain(); g.gain.value = 0.0001; g.connect(buses.music);
    g.gain.setTargetAtTime(1, ac.currentTime, 0.25);
    const sixteenth = 60 / T.bpm / 4;
    const st = { name, g, t0: ac.currentTime + 0.08, pos: 0, timer: null, done: false };
    const inst = T.inst;
    const idx = {};
    const step = () => {
      const horizon = ac.currentTime + 0.15;
      while (!st.done) {
        const loopStart = st.t0 + Math.floor(st.pos / C.len) * C.len * sixteenth;
        const p = st.pos % C.len;
        const tAt = (q) => { const sw = (q % 2 === 1) ? (T.swing || 0) * sixteenth : 0; return loopStart + q * sixteenth + sw; };
        if (tAt(p) > horizon) break;
        for (const [part, evs] of Object.entries(C.parts)) {
          for (const ev of evs) {
            if (ev.at !== p || !ev.notes.length) continue;
            const t = tAt(p), d = ev.len * sixteenth;
            if (part === "drums") ev.notes.forEach((k) => playDrum(ac, buses, g, k, t));
            else ev.notes.forEach((n) => playInst(ac, buses, g, inst[part], n, t, d, part === "lead" ? 1 : 0.9));
          }
        }
        st.pos++;
        if (T.once && st.pos >= C.len) { st.done = true; setTimeout(() => { if (curMusic === st) { curMusic = null; if (st.after) startMusic(st.after); } }, (C.len * sixteenth + 1) * 1000); }
      }
    };
    st.timer = setInterval(step, 25);
    step();
    st.after = opts && opts.then;
    curMusic = st;
    note("music", name);
  }
  function stopMusic(fade) {
    if (!curMusic) return;
    const st = curMusic; curMusic = null;
    clearInterval(st.timer);
    const f = fade == null ? 0.6 : fade;
    st.g.gain.setTargetAtTime(0.0001, ac.currentTime, Math.max(0.01, f / 4));
    setTimeout(() => st.g.disconnect(), (f + 0.5) * 1000);
  }

  // ------------------------------------------------------------------ 環境音（較寫實）
  function startAmb(name) {
    stopAmb();
    const g = ac.createGain(); g.gain.value = 0.0001; g.connect(buses.amb);
    g.gain.setTargetAtTime(1, ac.currentTime, 0.6);
    const st = { name, g, nodes: [], timers: [] };
    const loopNoise = (kind, type, freq, q, vol, lfoRate, lfoDepth) => {
      const src = ac.createBufferSource(); src.buffer = buses.noise[kind]; src.loop = true;
      const fl = ac.createBiquadFilter(); fl.type = type; fl.frequency.value = freq; fl.Q.value = q;
      const gg = ac.createGain(); gg.gain.value = vol;
      src.connect(fl); fl.connect(gg); gg.connect(g);
      if (lfoRate) {                                           // 風一陣一陣
        const l = ac.createOscillator(), lg = ac.createGain(); l.frequency.value = lfoRate; lg.gain.value = vol * lfoDepth;
        l.connect(lg); lg.connect(gg.gain); l.start(); st.nodes.push(l);
        const l2 = ac.createOscillator(), lg2 = ac.createGain(); l2.frequency.value = lfoRate * 0.37; lg2.gain.value = freq * 0.35;
        l2.connect(lg2); lg2.connect(fl.frequency); l2.start(); st.nodes.push(l2);
      }
      src.start(); st.nodes.push(src);
    };
    const every = (minS, maxS, fn) => {
      const go = () => { if (curAmb !== st) return; fn(ac.currentTime + 0.02); st.timers.push(setTimeout(go, R(minS, maxS) * 1000)); };
      st.timers.push(setTimeout(go, R(minS, maxS) * 500));
    };
    if (name === "meadow") {
      loopNoise("pink", "lowpass", 420, 0.5, 0.16, 0.08, 0.6);             // 遠方的風
      loopNoise("white", "bandpass", 3200, 0.6, 0.012, 0.13, 0.9);          // 草葉沙沙
      every(1.6, 4.8, (t) => {                                                // 鳥鳴（快速的頻率掃動）
        const base = R(2600, 4200), n = Math.floor(R(2, 6)), pan = R(-0.8, 0.8);
        for (let i = 0; i < n; i++) {
          const tt = t + i * R(0.07, 0.13);
          tone(ac, buses, g, tt, { wave: "sine", f: base * R(0.9, 1.1), to: base * R(1.15, 1.45), dur: R(0.04, 0.08), vol: R(0.02, 0.045), pan, vib: 0.04, vibRate: 40 });
        }
      });
      every(5, 11, (t) => noise(ac, buses, g, t, { kind: "pink", type: "bandpass", freq: R(1500, 2600), q: 0.6, dur: R(1.2, 2.2), vol: 0.035, att: 0.6, pan: R(-0.5, 0.5) }));   // 一陣風吹過樹葉
    } else if (name === "dungeon") {
      loopNoise("brown", "lowpass", 160, 0.7, 0.35, 0.05, 0.3);             // 低沉的空間聲
      loopNoise("pink", "bandpass", 520, 0.4, 0.02, 0.09, 0.8);             // 遠處的氣流
      every(0.05, 0.35, (t) => noise(ac, buses, g, t, { kind: "white", type: "highpass", freq: R(1800, 4200), dur: R(0.006, 0.02), vol: R(0.008, 0.03), pan: R(-0.7, 0.7) }));   // 火把劈啪
      every(1.4, 4.2, (t) => {                                                // 水滴
        const f = R(900, 1500), pan = R(-0.6, 0.6);
        tone(ac, buses, g, t, { wave: "sine", f, to: f * 1.9, dur: 0.045, vol: 0.06, pan, rel: 0.12 });
        tone(ac, buses, g, t + 0.05, { wave: "sine", f: f * 1.5, to: f * 0.8, dur: 0.06, vol: 0.02, pan, rel: 0.2 });
      });
      every(14, 30, (t) => noise(ac, buses, g, t, { kind: "brown", type: "lowpass", freq: 90, dur: R(2, 3.5), vol: 0.25, att: 1, pan: R(-0.4, 0.4) }));   // 遠方的低鳴
    } else if (name === "sky") {
      loopNoise("pink", "bandpass", 900, 0.5, 0.06, 0.1, 0.8);              // 高空的風
      loopNoise("brown", "lowpass", 220, 0.6, 0.08, 0.06, 0.5);
      every(3, 7, (t) => noise(ac, buses, g, t, { kind: "pink", type: "bandpass", freq: R(600, 1400), q: 1, dur: R(1.5, 2.5), vol: 0.05, att: 0.8, pan: R(-0.7, 0.7) }));
    }
    curAmb = st;
    note("amb", name);
  }
  function stopAmb() {
    if (!curAmb) return;
    const st = curAmb; curAmb = null;
    st.timers.forEach(clearTimeout);
    st.g.gain.setTargetAtTime(0.0001, ac.currentTime, 0.3);
    setTimeout(() => { st.nodes.forEach((n) => { try { n.stop(); } catch (e) { /* */ } }); st.g.disconnect(); }, 1800);
  }

  // ------------------------------------------------------------------ 對外介面
  const MIN_GAP = { lakitu: 0.9, dice_tick: 0.03, step: 0.06, step_grass: 0.05, vine: 0.06, ladder: 0.06, talk: 0.05, debris: 0.2, star_bounce: 0.12, note_flutter: 0.12, confetti: 0.4 };
  function sfx(name, o) {
    note("sfx", name);
    if (!SFX[name]) return;
    if (!unlocked || !ac || ac.state !== "running") return;
    const now = ac.currentTime;
    const gap = MIN_GAP[name] || 0.025;
    if (lastPlay[name] && now - lastPlay[name] < gap) return;
    lastPlay[name] = now;
    const x = Object.assign({ p: 1 }, o || {});
    if (x.pitch) x.p = x.pitch;
    try { SFX[name](ac, buses, buses.sfx, now + (x.delay || 0) + 0.005, x); } catch (e) { console.warn("sfx", name, e); }
  }
  function music(name, opts) {
    if (wantMusic && wantMusic.name === name && curMusic && curMusic.name === name) return;
    wantMusic = name ? { name, opts } : null;
    note("music_req", name || "none");
    if (!unlocked || !ac) return;
    if (!name) stopMusic(opts && opts.fade);
    else startMusic(name, opts);
  }
  /** 只播一次的短曲，播完接著播 then（例如勝利短曲 → 雲上的曲子）。 */
  function jingle(name, then) {
    wantMusic = then ? { name: then } : null;
    note("music_req", name);
    if (!unlocked || !ac) return;
    startMusic(name, { fade: 0.15, then });
  }
  function ambience(name) {
    if (wantAmb === name && curAmb && curAmb.name === name) return;
    wantAmb = name || null;
    note("amb_req", name || "none");
    if (!unlocked || !ac) return;
    if (!name) stopAmb(); else startAmb(name);
  }
  function set(k, v) {
    if (k === "muted") settings.muted = !!v; else settings[k] = Math.max(0, Math.min(1, +v));
    save(); applyVolumes();
  }
  function toggleMute() { set("muted", !settings.muted); return settings.muted; }

  /** 給測試：在離線的 AudioContext 裡把某個音效／一段配樂算出來，回傳峰值與 RMS（檢查有聲音、不會爆音、沒有 NaN）。 */
  async function renderOffline(kind, name, secs) {
    const sr = 22050, len = Math.floor(sr * (secs || 1.5));
    const oc = new OfflineAudioContext(2, len, sr);
    const out = oc.createGain(); out.connect(oc.destination);
    const B = build(oc, out);
    B.music.gain.value = 0.55; B.sfx.gain.value = 0.9; B.amb.gain.value = 0.8;
    if (kind === "sfx") SFX[name](oc, B, B.sfx, 0.01, { p: 1 });
    else {
      const T = TRACKS[name], C = compile(name), six = 60 / T.bpm / 4;
      for (const [part, evs] of Object.entries(C.parts)) for (const ev of evs) {
        const t = 0.01 + ev.at * six;
        if (t > secs || !ev.notes.length) continue;
        if (part === "drums") ev.notes.forEach((k) => playDrum(oc, B, B.music, k, t));
        else ev.notes.forEach((n) => playInst(oc, B, B.music, T.inst[part], n, t, ev.len * six, 1));
      }
    }
    const buf = await oc.startRendering();
    let peak = 0, sum = 0, nan = false;
    for (let c = 0; c < buf.numberOfChannels; c++) {
      const d = buf.getChannelData(c);
      for (let i = 0; i < d.length; i++) { const v = d[i]; if (Number.isNaN(v)) nan = true; const a = Math.abs(v); if (a > peak) peak = a; sum += v * v; }
    }
    return { peak, rms: Math.sqrt(sum / (buf.length * buf.numberOfChannels)), nan };
  }
  function trackInfo() {
    const out = {};
    for (const name of Object.keys(TRACKS)) {
      const C = compile(name);
      out[name] = Object.fromEntries(Object.entries(C.parts).map(([k, v]) => [k, partLen(v)]));
      out[name]._bars = C.len / 16;
    }
    return out;
  }

  window.addEventListener("keydown", (e) => {
    if ((e.key === "m" || e.key === "M") && !e.ctrlKey && !e.metaKey && !e.altKey && !/input|textarea/i.test((e.target && e.target.tagName) || "")) {
      toggleMute();
      if (window.UI && UI.toast) UI.toast(settings.muted ? "🔇 已靜音（按 M 恢復）" : "🔊 已恢復聲音", "info");
      document.dispatchEvent(new CustomEvent("sound-settings"));
    }
  });

  return {
    sfx, music, jingle, ambience, set, toggleMute, unlock,
    get settings() { return Object.assign({}, settings); },
    get unlocked() { return unlocked; },
    get state() { return { ctx: ac ? ac.state : "none", music: curMusic && curMusic.name, wantMusic: wantMusic && wantMusic.name, amb: curAmb && curAmb.name, wantAmb }; },
    log, get seq() { return seq; }, names: () => Object.keys(SFX), tracks: () => Object.keys(TRACKS), trackInfo, renderOffline,
  };
})();
window.Sound = Sound;
