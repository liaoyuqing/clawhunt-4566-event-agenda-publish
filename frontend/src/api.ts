export class ApiError extends Error {
  status: number;
  body: unknown;
  constructor(status: number, body: unknown, message: string) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

function authHeaders(kind: "staff" | "exec" | null): Record<string, string> {
  if (!kind) return {};
  const token = localStorage.getItem(kind === "staff" ? "evt04.staff" : "evt04.exec");
  if (!token) return {};
  return kind === "staff" ? { "X-Staff-Token": token } : { "X-Exec-Token": token };
}

async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; auth?: "staff" | "exec" | null } = {},
): Promise<T> {
  const headers: Record<string, string> = { ...authHeaders(options.auth ?? null) };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const resp = await fetch(path, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  const text = await resp.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = text;
  }
  if (!resp.ok) {
    const message =
      parsed && typeof parsed === "object" && "detail" in parsed
        ? String((parsed as { detail: unknown }).detail)
        : "请求失败（HTTP " + resp.status + "）";
    throw new ApiError(resp.status, parsed, message);
  }
  return parsed as T;
}

export const api = {
  get: <T,>(path: string, auth: "staff" | "exec" | null = null) => request<T>(path, { auth }),
  post: <T,>(path: string, body?: unknown, auth: "staff" | "exec" | null = null) =>
    request<T>(path, { method: "POST", body, auth }),
  patch: <T,>(path: string, body: unknown, auth: "staff" | "exec" | null = null) =>
    request<T>(path, { method: "PATCH", body, auth }),
};

export function saveToken(kind: "staff" | "exec", token: string): void {
  localStorage.setItem(kind === "staff" ? "evt04.staff" : "evt04.exec", token);
}

export function hasToken(kind: "staff" | "exec"): boolean {
  return Boolean(localStorage.getItem(kind === "staff" ? "evt04.staff" : "evt04.exec"));
}
