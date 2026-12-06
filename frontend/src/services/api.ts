import axios, { AxiosError } from "axios";
import type {
  AnalyticsOverview,
  AskResponse,
  AssistantInfo,
  DocumentItem,
  DocumentList,
  Organization,
  PublicAssistant,
  TokenResponse,
  User,
} from "./types";

export const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";
const TOKEN_KEY = "kd_access_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

/** Authenticated client for the dashboard (bearer JWT). */
export const adminApi = axios.create({ baseURL: `${API_URL}/api`, timeout: 120_000 });
adminApi.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let onUnauthorized: (() => void) | null = null;
export const setUnauthorizedHandler = (fn: () => void) => {
  onUnauthorized = fn;
};
adminApi.interceptors.response.use(
  (r) => r,
  (error: AxiosError) => {
    if (error.response?.status === 401 && onUnauthorized) onUnauthorized();
    return Promise.reject(error);
  },
);

/** Unauthenticated client for the public assistant (never sends the dashboard token). */
const publicApi = axios.create({ baseURL: `${API_URL}/api`, timeout: 120_000 });

/** Turns any API/network error into a user-facing message. */
export function errorMessage(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as { error?: { message?: string } } | undefined;
    if (data?.error?.message) return data.error.message;
    if (error.code === "ECONNABORTED") return "The request timed out. Please try again.";
    if (!error.response) return "Cannot reach the server. Is the backend running?";
  }
  return fallback;
}

export const authApi = {
  register: (body: { organization_name: string; full_name: string; email: string; password: string }) =>
    adminApi.post<TokenResponse>("/auth/register", body).then((r) => r.data),
  login: (body: { email: string; password: string }) =>
    adminApi.post<TokenResponse>("/auth/login", body).then((r) => r.data),
  logout: () => adminApi.post("/auth/logout"),
  me: () => adminApi.get<{ user: User; organization: Organization }>("/auth/me").then((r) => r.data),
  updateOrganization: (name: string) => adminApi.patch<Organization>("/organization", { name }).then((r) => r.data),
};

export const documentsApi = {
  list: () => adminApi.get<DocumentList>("/documents").then((r) => r.data),
  upload: (file: File, onProgress?: (pct: number) => void, replaceId?: string) => {
    const form = new FormData();
    form.append("file", file);
    const config = {
      onUploadProgress: (e: { loaded: number; total?: number }) =>
        onProgress?.(e.total ? Math.round((e.loaded / e.total) * 100) : 0),
    };
    const request = replaceId
      ? adminApi.put<DocumentItem>(`/documents/${replaceId}`, form, config)
      : adminApi.post<DocumentItem>("/documents/upload", form, config);
    return request.then((r) => r.data);
  },
  remove: (id: string) => adminApi.delete(`/documents/${id}`),
  reindex: () => adminApi.post<{ reindexed_documents: number }>("/documents/reindex").then((r) => r.data),
};

export const assistantApi = {
  get: () => adminApi.get<AssistantInfo>("/assistant").then((r) => r.data),
  update: (body: Partial<Pick<AssistantInfo, "name" | "welcome_message" | "is_active">>) =>
    adminApi.patch<AssistantInfo>("/assistant", body).then((r) => r.data),
  regenerate: () => adminApi.post<AssistantInfo>("/assistant/regenerate-token").then((r) => r.data),
};

export const analyticsApi = {
  overview: () => adminApi.get<AnalyticsOverview>("/analytics/overview").then((r) => r.data),
};

export const publicAssistantApi = {
  info: (token: string) =>
    publicApi.get<PublicAssistant>(`/public/assistant/${encodeURIComponent(token)}`).then((r) => r.data),
  ask: (token: string, question: string) =>
    publicApi.post<AskResponse>("/ask", { token, question }).then((r) => r.data),
};
