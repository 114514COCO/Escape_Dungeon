/* UI 輔助：提示訊息、回饋橫幅、對話框、規則說明。 */
const UI = (() => {
  const $ = (id) => document.getElementById(id);

  function toast(msg, kind = "error", ms = 3800) {
    const t = document.createElement("div");
    t.className = "toast " + (kind === "info" ? "info" : "");
    t.textContent = msg;
    t.setAttribute("role", "alert");
    $("toasts").appendChild(t);
    while ($("toasts").children.length > 3) $("toasts").firstChild.remove();
    setTimeout(() => t.remove(), ms);
  }

  function banner(text, kind = "gold") {
    const b = document.createElement("div");
    b.className = "banner " + kind;
    b.textContent = text;
    $("banners").appendChild(b);
    while ($("banners").children.length > 4) $("banners").firstChild.remove();
    setTimeout(() => b.remove(), 2500);
  }

  let modalResolve = null;
  function closeModal(value) {
    $("modal").hidden = true;
    const r = modalResolve;
    modalResolve = null;
    if (r) r(value);
  }

  /** 顯示選項對話框；回傳選到的 value，取消則回傳 null。 */
  function choose({ title, body, options, cancelText = "取消" }) {
    if (modalResolve) closeModal(null);
    return new Promise((resolve) => {
      modalResolve = resolve;
      $("modal-title").textContent = title;
      $("modal-body").textContent = body || "";
      $("modal-body").hidden = !body;
      $("modal-cancel").textContent = cancelText;
      const box = $("modal-options");
      box.innerHTML = "";
      options.forEach((o) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "modal-opt" + (o.primary ? " primary" : "");
        if (o.icon) b.appendChild(o.icon);
        const t = document.createElement("div");
        t.textContent = o.label;
        if (o.sub) { const s = document.createElement("small"); s.textContent = o.sub; t.appendChild(s); }
        b.appendChild(t);
        b.addEventListener("click", () => closeModal(o.value));
        box.appendChild(b);
      });
      $("modal").hidden = false;
    });
  }

  function initModal() {
    $("modal-cancel").addEventListener("click", () => closeModal(null));
    $("modal").addEventListener("click", (e) => { if (e.target === $("modal")) closeModal(null); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (!$("modal").hidden) closeModal(null);
        if (!$("rules").hidden) $("rules").hidden = true;
      }
    });
    $("rules-close").addEventListener("click", () => { $("rules").hidden = true; });
    $("rules").addEventListener("click", (e) => { if (e.target === $("rules")) $("rules").hidden = true; });
  }

  function showRules(cfg) {
    const items = cfg.items.map((i) =>
      `<li><b>${i.name}</b>（${i.cost} 能量${i.pickup ? "・撿取道具" : "・初始道具"}）：${i.desc}</li>`).join("");
    $("rules-body").innerHTML = `
      <h4>目標</h4><ul><li>棋盤共 40 格、4 層蛇形排列。比其他玩家更早抵達第 40 格的終點城堡即獲勝。</li></ul>
      <h4>回合</h4><ul>
        <li>玩家依序行動，全員都行動完才算一回合。每位玩家每回合：擲骰 → 選擇使用一個道具或跳過 → 移動。</li>
        <li>擲骰後才會出現道具欄；每回合最多使用一個道具。能量不足或庫存不足時無法發動。</li></ul>
      <h4>管道與藤蔓</h4><ul>
        <li>綠色管道（向下）：18→3、34→14、38→23。</li>
        <li>藤蔓（向上）：5→25、8→13、29→32。踩到入口立即傳送。</li></ul>
      <h4>能量</h4><ul><li>每累積 9 點骰點獲得 1 點能量，多餘點數保留到下一次。能量與道具數量沒有上限。</li></ul>
      <h4>道具方塊 ❔</h4><ul><li>開局刷新一次；之後每 ${cfg.item_refresh_interval} 回合結束時，每層各刷新一個（避開傳送點、起點、終點與玩家）。
        走到方塊上即可隨機獲得一個撿取道具。</li></ul>
      <h4>六種道具</h4><ul>${items}</ul>
      <h4>其他</h4><ul><li>屏障無法越過（前進或後退皆然），但傳送點與道具仍照常運作。</li></ul>`;
    $("rules").hidden = false;
  }

  return { $, toast, banner, choose, initModal, showRules };
})();
