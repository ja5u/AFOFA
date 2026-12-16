import type { GraphChatMessage, ProductRecord, SavedSession, SearchCondition } from "../types/product";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? `http://${location.hostname}:8000/api`;
let csrf = "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...init,
    credentials: "include",
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...(csrf ? { "X-CSRFToken": csrf } : {}), ...init?.headers },
  });
  const payload = await response.json().catch(() => ({}));
  if (!path.startsWith("/auth/") && [401, 403].includes(response.status)) {
    window.dispatchEvent(new Event("afofa-session-invalid"));
  }
  if (!response.ok) throw new Error(payload.detail ?? `API request failed (${response.status})`);
  return payload as T;
}

export type AuthState = {
  account: {
    id: string;
    profile: import("../types/product").UserProfile;
    workspace: SavedSession["workspace"];
    remainingMs: number | null;
    expiresAt: string | null;
  } | null;
  credentials?: { username: string; password: string };
};

export async function authRequest(action: "session" | "login" | "register" | "temporary" | "profile" | "logout",
                                  data: object = {}): Promise<AuthState> {
  const result = await request<AuthState & {csrf: string}>(`/auth/${action}/`,
    action === "session" ? {} : { method: "POST", body: JSON.stringify(data) });
  csrf = result.csrf;
  return result;
}

let saving = Promise.resolve();
export function saveWork(id: string, changes: {notes?: SavedSession["notes"]; compare_ids?: string[]}) {
  saving = saving.catch(() => {}).then(() => request<void>(`/assistant/sessions/${id}/`, {
    method: "PATCH", body: JSON.stringify(changes),
  }));
  return saving;
}

export function lookupContact(id: string) {
  return request<{url: string; token?: string}>(`/contacts/${encodeURIComponent(id)}/`, { method: "POST" });
}

export function confirmContact(id: string, token: string) {
  return request(`/contacts/${encodeURIComponent(id)}/confirm/`, {
    method: "POST", body: JSON.stringify({ token, confirmed: true }),
  });
}

export type InterpretedQuery = {
  original_query: string;
  corrected_query: string;
  categories: string[];
  conditions: SearchCondition[];
};

export type GraphEdge = {
  source: string;
  target: string;
  similarity: number;
  kind: "similar" | "different";
};

export type GraphPage = {
  category: string;
  category_slug: string;
  page: number;
  page_size: number;
  total_products: number;
  total_pages: number;
  products: ProductRecord[];
  edges?: GraphEdge[];
};

export type CreatedSearch = {
  session_id: string;
  session: ApiSession;
  graphs: Record<string, GraphPage>;
};

export async function interpretQuery(query: string, workspace: SavedSession["workspace"]) {
  const result = await request<InterpretedQuery | { session: ApiSession }>("/assistant/interpret/", {
    method: "POST", body: JSON.stringify({ query, workspace }),
  });
  return "session" in result ? { session: mapSession(result.session) } : result;
}

export async function deleteSession(session: SavedSession) {
  await request(`/assistant/sessions/${session.id}/?workspace=${session.workspace}`, { method: "DELETE" });
}

export async function createSearch(input: {
  original_query: string;
  confirmed_query: string;
  categories: string[];
  conditions: SearchCondition[];
}): Promise<CreatedSearch> {
  return request("/assistant/sessions/create/", { method: "POST", body: JSON.stringify(input) });
}

export async function loadGraphPage(
  sessionId: string,
  categorySlug: string,
  page: number,
  combineTwoPages: boolean,
): Promise<GraphPage> {
  return request(`/assistant/sessions/${sessionId}/graphs/`, {
    method: "POST",
    body: JSON.stringify({ category_slug: categorySlug, page, combine_two_pages: combineTwoPages }),
  });
}

export async function askSessionProducts(
  sessionId: string,
  question: string,
  productIds: string[],
): Promise<{ id: string; answer: string; grounded_fields: string[]; matched_product_ids: string[] }> {
  return request(`/assistant/sessions/${sessionId}/ask/`, {
    method: "POST",
    body: JSON.stringify({ question, product_ids: productIds }),
  });
}

type ApiSession = {
  notes?: SavedSession["notes"];
  compare_ids?: string[];
  id: string;
  title: string;
  confirmed_query: string;
  categories: Array<{ name: string; slug: string }>;
  conditions: SearchCondition[];
  graph_state: Record<string, { page?: number; product_ids?: string[]; combine_two_pages?: boolean }>;
  workspace: "personal" | "temporary";
  created_at: string;
  expires_at: string;
  messages: Array<{ id: string; role: "user" | "assistant"; text: string; product_ids: string[]; grounded_fields: string[] }>;
};

function displayAge(iso: string): string {
  const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 60_000));
  if (minutes < 1) return "Just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  return hours < 24 ? `${hours}h ago` : `${Math.floor(hours / 24)}d ago`;
}

export function mapSession(item: ApiSession): SavedSession {
  const categories = item.categories.map((category) => category.name);
  return {
    id: item.id,
    notes: item.notes ?? [],
    compareIds: item.compare_ids ?? [],
    title: item.title,
    confirmedQuery: item.confirmed_query,
    categories,
    categorySlugs: Object.fromEntries(item.categories.map((category) => [category.name, category.slug])),
    conditions: item.conditions,
    graphState: item.graph_state,
    activeCategory: categories[0],
    activePageByCategory: Object.fromEntries(item.categories.map((category) => [category.name, item.graph_state[category.slug]?.page ?? 1])),
    cacheDaysRemaining: Math.max(0, Math.ceil((Date.parse(item.expires_at) - Date.now()) / 86_400_000)),
    workspace: item.workspace,
    createdAt: displayAge(item.created_at),
    qaCount: item.messages.filter((message) => message.role === "user").length,
    chatMessages: item.messages.map((message) => ({
      id: message.id, role: message.role, text: message.text,
      groundedFields: message.grounded_fields,
      // Saved product IDs also describe the question's scope, including plain totals.
      matchedProductIds: message.role === "assistant" && message.grounded_fields?.length
        ? message.product_ids : [],
    })) as GraphChatMessage[],
  };
}

export async function listSavedSessions(workspace: "personal" | "temporary"): Promise<SavedSession[]> {
  const rows = await request<ApiSession[]>(`/assistant/sessions/?workspace=${workspace}`);
  return rows.map(mapSession);
}
