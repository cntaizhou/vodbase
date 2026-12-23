export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data && (data.detail || data.message);
    const text = Array.isArray(detail) ? "提交的内容不完整，请检查后再试。" : String(detail || "");
    throw new Error(text || "请求失败");
  }
  return data as T;
}
