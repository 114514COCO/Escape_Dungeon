/* UI 輔助：提示訊息、回饋橫幅、對話框、規則說明。 */
const UI = (() => {
  const $ = (id) => document.getElementById(id);

  function toast(msg, kind = "error", ms = 3800) {
    const t = document.createElement("div");
    t.className = "toast " + (kind === "info" ? "info" : "");
    t.textContent = msg;
    t.setAttribute("role", "alert");
    $("toasts").appendChild(t);
    if (window.Sound) Sound.sfx(kind === "info" ? "ui_toast" : "ui_error");
    while ($("toasts").children.length > 3) $("toasts").firstChild.remove();
    setTimeout(() => t.remove(), ms);
  }

  function banner(text, kind = "gold") {
    const b = document.createElement("div");
    b.className = "banner " + kind;
    b.textContent = text;
    $("banners").appendChild(b);
    if (window.Sound) Sound.sfx("ui_toast", { pitch: kind === "gold" ? 1.25 : 1 });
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
    if (window.Sound) Sound.sfx("ui_open");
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
        if (o.disabled) b.disabled = true;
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

  /** 數字輸入對話框；回傳整數，取消回傳 null。 */
  function askNumber({ title, body, min, max, value }) {
    if (modalResolve) closeModal(null);
    return new Promise((resolve) => {
      modalResolve = resolve;
      $("modal-title").textContent = title;
      $("modal-body").textContent = body || "";
      $("modal-body").hidden = !body;
      $("modal-cancel").textContent = "取消";
      const box = $("modal-options");
      box.innerHTML = "";
      const inp = document.createElement("input");
      inp.type = "number"; inp.id = "modal-number"; inp.className = "modal-number";
      inp.min = min; inp.max = max; inp.step = 1; inp.value = value == null ? "" : value;
      const err = document.createElement("div");
      err.className = "modal-err";
      const ok = document.createElement("button");
      ok.type = "button"; ok.className = "modal-opt primary"; ok.id = "modal-number-ok";
      ok.innerHTML = "<div>確定</div>";
      const submit = () => {
        const n = Number(inp.value);
        if (inp.value === "" || !Number.isInteger(n) || n < min || n > max) { err.textContent = `請輸入 ${min}～${max} 的整數`; return; }
        closeModal(n);
      };
      ok.addEventListener("click", submit);
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); e.stopPropagation(); });
      box.append(inp, err, ok);
      $("modal").hidden = false;
      setTimeout(() => inp.focus(), 30);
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
      <h4>目標</h4><ul><li>棋盤共 40 格、4 層蛇形排列。比其他玩家更早、<b>剛好</b>抵達第 40 格的終點（往上長出地圖外的藤蔓）即獲勝。</li>
        <li>點數超過終點時：走到第 40 格後會被傳送回起點，再走完剩下的格數（例如在 38 格擲出 6：2 步到終點、剩 4 步 → 回到起點再走 4 格）。
        從起點往後退不會回到終點。</li></ul>
      <h4>回合</h4><ul>
        <li>玩家依序行動，全員都行動完才算一回合。每位玩家每回合：擲骰 → 選擇使用一個道具或跳過 → 移動。</li>
        <li>擲骰後才會出現道具欄；每回合最多使用一個道具。能量不足或庫存不足時無法發動。</li></ul>
      <h4>管道、藤蔓與梯子</h4><ul>
        <li>綠色管道（向下，掉下去）：18→3、34→14、38→23。藤蔓（向上）：5→25、8→13、29→32。踩到入口立即傳送。</li>
        <li>10↔11、20↔21、30↔31 之間的梯子不算格數，只標示往上走的方向。</li></ul>
      <h4>能量</h4><ul><li>每累積 9 點骰點獲得 1 點能量，多餘點數保留到下一次。能量與道具數量沒有上限。</li>
        <li><b>骰點要等移動完成後才計入能量</b>（使用道具移動也一樣），所以道具只能用「目前已持有」的能量發動。</li></ul>
      <h4>？方塊</h4><ul><li>場上有 ${cfg.item_block_count || 6} 個？方塊，隨機分布、<b>每層至少 1 個</b>；開局刷新一次，之後每 ${cfg.item_refresh_interval} 回合結束時重新分配。
        走到方塊上可隨機獲得<b>全部六種道具</b>其中之一（含初始的慢走、反悔、擊退）。可生成在管道／藤蔓的<b>終點</b>（不含入口），爬上來或掉下來之後會自動拾取。</li></ul>
      <h4>六種道具</h4><ul>${items}</ul>
      <h4>咚咚的特別用法</h4><ul>
        <li>可以放在<b>藤蔓的起點或終點</b>：藤蔓就無法使用，玩家抵達藤蔓起點只會停在該格。</li>
        <li>可以放在<b>？方塊</b>、<b>已長出的草</b>或<b>閒置的門</b>上，把它們<b>砸爛</b>（道具不會給任何人；草被砸爛後觸發點會重新生成；只有被砸的那扇門消失）。</li>
        <li><b>管道的入口與終點不能放</b>（即使上面有？方塊或草）。</li></ul>
      <h4>隱藏道具（夢工廠的小巧思）</h4><ul>
        <li>地圖上有 2 個看不見的<b>觸發點</b>（可在管道／藤蔓終點，不含入口）。<b>任何人踩到其中一個</b>，會提示「此處好像有甚麼埋在地下！」並長出一株草；<b>另一個觸發點立刻失效</b>。</li>
        <li>草會一直留著，直到被拔起；拔起後，2 個觸發點重新隨機生成。輪到停在草上的玩家時，點擊草 → 按 ○，花 ${cfg.pull_cost} 點能量與<b>整個回合</b>拔起，舉在頭上。</li>
        <li>舉著隱藏道具時：不能使用任何道具、<b>不能爬藤蔓</b>，直到使用或丟棄。點擊頭上的道具 → ○ 使用、🗑 丟棄。<b>使用後仍可擲骰移動</b>；丟棄不用掉回合。</li>
        ${(cfg.hidden_items || []).map((h) => `<li><b>${h.name}</b>：${h.desc}</li>`).join("")}</ul>
      <h4>操作方式</h4><ul>
        <li>輪到你時，頭上會冒出<b>持續變換點數的骰子</b>：點一下讓它轉動，再點一下讓它慢慢停下來。腳下的能量條顯示能量與進度。</li>
        <li>擲骰後，角色左側是「使用道具」、右側是「直接移動」。使用道具會呼出<b>六格圓形道具輪盤</b>（圖示、所需能量、持有數量）。</li>
        <li>擲骰後閃爍的方框是「普通移動」的落點預覽（落在管道／藤蔓入口時，預覽在入口那一格）；使用道具移動不顯示預覽。</li>
        <li>擊退、大風吹、大蘿蔔：直接點棋盤上的玩家棋子。咚咚：預覽位置後，點格子上方的 ✔ 確定或 ✘ 取消。慢走：點亮起的前方或後方格子。傳送門：點亮起的格子。
        在選擇目標時點其他地方即可取消（回到道具輪盤）。</li>
        <li>點擊畫面空白處可<b>查看全圖</b>（再點任意位置取消）。移動結束會先看到回合結果的全圖，點任意位置換下一位玩家。</li>
        <li>咚咚（大笨石）無法越過（前進或後退皆然）；擲骰者下次擲骰時，它會緩慢升回天上。</li>
        <li>被 POW 打倒的玩家倒地一回合；被大蘿蔔砸中會暈厥<b>兩回合</b>。</li>
        <li>走過頭（超過終點）：走到終點方塊的最左側掉下去、摔在地上，回到起點後走完剩下的格數。</li></ul>`;
    $("rules").hidden = false;
  }

  return { $, toast, banner, choose, askNumber, initModal, showRules };
})();
