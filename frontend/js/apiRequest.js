export async function apiRequest(path, options = {}) {
  const baseUrl = window.location.port === "8000"
    ? window.location.origin
    : window.location.protocol === "file:"
      ? "http://127.0.0.1:8000"
      : `${window.location.protocol}//${window.location.hostname}:8000`;
  const token = localStorage.getItem("lost_found_token");
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, { ...options, headers });
  } catch (_error) {
    throw new Error("無法連線至伺服器，請確認後端服務已啟動");
  }

  if (response.status === 401) {
    localStorage.removeItem("lost_found_token");
    window.dispatchEvent(new CustomEvent("session-expired"));
  }

  if (!response.ok) {
    let detail;
    try {
      detail = await response.json();
    } catch (_error) {
      detail = null;
    }
    const throwApiError = (message) => {
      const error = new Error(message);
      error.status = response.status;
      throw error;
    };

    if (response.status === 401) throwApiError("登入已過期或尚未登入，請重新登入");
    if (response.status === 403) throwApiError(detail?.detail || "權限不足，僅限管理員執行此操作");
    if (response.status === 413) throwApiError(detail?.detail || "圖片檔案過大，請選擇 5MB 以下的照片");

    if (response.status === 422) {
      const errors = Array.isArray(detail?.detail) ? detail.detail : [];
      if (errors.length) {
        const messages = errors.map((error) => {
          const field = Array.isArray(error.loc) ? error.loc.slice(-1)[0] : "欄位";
          const text = error.msg || "格式錯誤";
          return `${field}：${text}`;
        });
        throwApiError(`欄位驗證錯誤：${messages.join("；")}`);
      }
    }

    if (detail?.detail && typeof detail.detail === "string") throwApiError(detail.detail);
    throwApiError("伺服器無法完成此操作，請稍後再試");
  }

  if (response.status === 204) return null;
  return response.json();
}
