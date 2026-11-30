/* JSON API 包裝：所有遊戲狀態都由後端決定，前端只送出操作。 */
const API = (() => {
  class ApiError extends Error {
    constructor(message, code, status) {
      super(message);
      this.code = code;
      this.status = status;
    }
  }

  async function request(method, url, body) {
    let res;
    try {
      res = await fetch(url, {
        method,
        headers: body !== undefined ? { "Content-Type": "application/json" } : {},
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new ApiError("無法連線到遊戲伺服器，請確認伺服器仍在執行。", "network", 0);
    }
    let data = null;
    try { data = await res.json(); } catch (e) { /* ignore */ }
    if (!res.ok || !data || data.ok === false) {
      throw new ApiError((data && data.error) || `伺服器錯誤（${res.status}）`,
        (data && data.code) || `http_${res.status}`, res.status);
    }
    return data;
  }

  return {
    ApiError,
    get: (url) => request("GET", url),
    post: (url, body) => request("POST", url, body || {}),
  };
})();
