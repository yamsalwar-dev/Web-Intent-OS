function readCookie(name: string): string {
  if (typeof document === "undefined") return "";
  const prefix = `${name}=`;
  for (const part of (document.cookie || "").split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return "";
}

export function getAuthHeaders(): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (typeof window !== "undefined") {
    const token = window.localStorage.getItem("workflow_auth_token") || "";
    if (token) headers.Authorization = `Bearer ${token}`;
  }
  const csrf = readCookie("bf_csrf");
  if (csrf) headers["X-CSRF-Token"] = csrf;
  return headers;
}

export async function apiFetch<T>(url: string, options: RequestInit = {}): Promise<T> {
  const resp = await fetch(url, {
    credentials: "include",
    ...options,
    headers: {
      ...getAuthHeaders(),
      ...(options.headers as Record<string, string> | undefined),
    },
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : `Request failed (${resp.status})`;
    throw new Error(detail);
  }
  return data as T;
}
