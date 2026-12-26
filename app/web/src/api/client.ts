import { t, translateError } from "../i18n";

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
  } catch {
    throw new Error(t("error.network"));
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined" && window.location.pathname !== "/login") {
      window.location.assign("/login");
    }
    const detail = data && (data.detail || data.message);
    const text = Array.isArray(detail) ? t("error.incomplete") : translateError(String(detail || ""));
    throw new Error(text || t("error.requestFailed"));
  }
  return data as T;
}
