import type {
  Claim,
  Conflict,
  Entity,
  GraphResponse,
  MemoryAddResponse,
  MemoryEvent,
  MemoryQueryResponse,
  PaginatedResponse,
  SystemMetrics,
  TokenResponse,
  User,
} from "../types/memory";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";

class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed with status ${res.status}`;
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        detail = errBody.detail.map((d: { msg?: string }) => d.msg || "Validation error").join("; ");
      }
    } catch {
      // Ignore JSON parse failure
    }
    throw new ApiError(detail, res.status);
  }

  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; database: string }>("/api/health"),

  register: (payload: { email: string; username: string; password: string }) =>
    request<TokenResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  login: (payload: { identifier: string; password: string }) =>
    request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  me: (token: string) => request<User>("/api/auth/me", {}, token),

  addMemory: (
    token: string,
    payload: {
      content: string;
      source_type?: string;
      source_reference?: string | null;
      context?: Record<string, string>;
      valid_from?: string | null;
      valid_to?: string | null;
    },
  ) =>
    request<MemoryAddResponse>(
      "/api/memory/add",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  queryMemory: (
    token: string,
    payload: {
      question: string;
      as_of_valid?: string | null;
      as_of_transaction?: string | null;
      context_filter?: Record<string, string> | null;
      max_depth?: number;
      include_historical?: boolean;
    },
  ) =>
    request<MemoryQueryResponse>(
      "/api/memory/query",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  listClaims: (
    token: string,
    params: {
      status?: string;
      as_of_valid?: string;
      as_of_transaction?: string;
      include_historical?: boolean;
      limit?: number;
    } = {},
  ) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.as_of_valid) qs.set("as_of_valid", params.as_of_valid);
    if (params.as_of_transaction) qs.set("as_of_transaction", params.as_of_transaction);
    if (params.include_historical !== undefined) {
      qs.set("include_historical", String(params.include_historical));
    }
    if (params.limit) qs.set("limit", String(params.limit));
    return request<PaginatedResponse<Claim>>(`/api/memory/claims?${qs.toString()}`, {}, token);
  },

  listEntities: (token: string) =>
    request<PaginatedResponse<Entity>>("/api/memory/entities?limit=100", {}, token),

  listConflicts: (token: string, resolutionStatus?: string) => {
    const qs = resolutionStatus ? `?resolution_status=${encodeURIComponent(resolutionStatus)}` : "";
    return request<PaginatedResponse<Conflict>>(`/api/memory/conflicts${qs}`, {}, token);
  },

  resolveConflict: (
    token: string,
    conflictId: string,
    payload: { resolution: "keep_a" | "keep_b" | "coexist" | "supersede_with_b" | "dismiss"; reason: string },
  ) =>
    request<Conflict>(
      `/api/memory/resolve/${encodeURIComponent(conflictId)}`,
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  getClaimHistory: (token: string, claimId: string) =>
    request<MemoryEvent[]>(`/api/memory/history/${encodeURIComponent(claimId)}`, {}, token),

  getGraph: (token: string, entityId: string, depth = 2, includeHistorical = false) =>
    request<GraphResponse>(
      `/api/memory/graph/${encodeURIComponent(entityId)}?depth=${depth}&include_historical=${includeHistorical}`,
      {},
      token,
    ),

  getMetrics: (token: string) => request<SystemMetrics>("/api/memory/metrics", {}, token),
};

export { ApiError };
