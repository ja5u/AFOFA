export type ApiHealth =
  | { state: "checking" }
  | { state: "online"; name?: string }
  | { state: "offline" };

type HealthResponse = {
  status: string;
  application: string;
};

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api";

export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch(`${apiBaseUrl}/health/`, { signal: AbortSignal.timeout(2500) });
  if (!response.ok) throw new Error(`API returned ${response.status}`);
  return response.json() as Promise<HealthResponse>;
}
