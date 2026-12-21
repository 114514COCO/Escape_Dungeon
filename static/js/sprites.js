/* 像素圖：由 static/data/sprites.json（程序化 16-bit 繪製）在 canvas 上繪製，不需外部圖檔。 */
const Sprites = (() => {
  let data = null;
  const urlCache = {};

  async function load() {
    const res = await fetch("static/data/sprites.json");
    if (!res.ok) throw new Error("無法載入像素圖資料");
    data = await res.json();
    applyCss();
  }

  function def(group, name) {
    const d = data && data[group] && data[group][name];
    if (!d) throw new Error(`找不到像素圖 ${group}/${name}`);
    return d;
  }

  function url(group, name) {
    const key = group + "/" + name;
    if (urlCache[key]) return urlCache[key];
    const d = def(group, name);
    const c = document.createElement("canvas");
    c.width = d.w; c.height = d.h;
    const ctx = c.getContext("2d");
    d.rows.forEach((row, y) => {
      for (let x = 0; x < row.length; x++) {
        const ch = row[x];
        if (ch === ".") continue;
        ctx.fillStyle = d.palette[ch];
        ctx.fillRect(x, y, 1, 1);
      }
    });
    urlCache[key] = c.toDataURL("image/png");
    return urlCache[key];
  }

  function img(group, name, cls) {
    const i = new Image();
    i.src = url(group, name);
    i.alt = name;
    i.draggable = false;
    if (cls) i.className = cls;
    return i;
  }

  /** 把磚塊／格子／城堡背景貼圖設成 CSS 變數，供樣式表使用。 */
  function applyCss() {
    const root = document.documentElement.style;
    const map = { "--cell-a": ["tiles", "cell_a"], "--cell-b": ["tiles", "cell_b"], "--cell-start": ["tiles", "cell_start"],
      "--cell-goal": ["tiles", "cell_goal"], "--wall": ["tiles", "wall"], "--brick": ["tiles", "brick"],
      "--pipe-body": ["tiles", "pipe_body"], "--vine-body": ["tiles", "vine_body"],
      "--floor": ["bg", "floor"], "--pillar": ["bg", "pillar_shaft"], "--torch": ["bg", "torch"], "--chain": ["bg", "chain"],
      "--candle": ["bg", "candle"] };
    Object.entries(map).forEach(([k, [g, n]]) => root.setProperty(k, `url("${url(g, n)}")`));
  }

  return { load, url, img, get data() { return data; } };   // data：給測試檢查有哪些圖
})();
