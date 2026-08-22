const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const devAuthEnabled = process.env.NEXT_PUBLIC_PILOT_DEV_AUTH === "true";

export type PilotConfig = {
  enabled: boolean;
  configured: boolean;
  corridor_code: string | null;
  corridor_name: string | null;
  bounds: {
    min_latitude: number;
    min_longitude: number;
    max_latitude: number;
    max_longitude: number;
  } | null;
  support_mode: string;
  stage: string;
};

export type Vehicle = {
  id: string;
  kind: string;
  nickname: string | null;
  make: string | null;
  model: string | null;
  height_cm: number | null;
  width_cm: number | null;
  length_cm: number | null;
  weight_kg: number | null;
};

export type Trip = {
  id: string;
  name: string;
  vehicle_id: string | null;
  state: string;
  origin: { latitude: number; longitude: number; label?: string | null };
  destination: { latitude: number; longitude: number; label?: string | null };
  waypoints: Array<{ latitude: number; longitude: number; label?: string | null }>;
  route_distance_m: number;
  route_duration_s: number;
  routing_provider: string;
  routing_provider_version: string;
  route_revision: number;
  calculated_at: string;
  route_expires_at: string;
};

export type CorridorItem = {
  resource_type: string;
  resource_id: string;
  title: string;
  category: string;
  latitude: number;
  longitude: number;
  route_distance_m: number;
  compatibility: string | null;
  confidence: string | null;
  freshness: string | null;
  explanation: string[];
};

export type PilotMetrics = {
  window_days: number;
  unique_sessions: number;
  total_events: number;
  event_counts: Array<{ key: string; count: number }>;
  corridor_searches: number;
  corridor_zero_results: number;
  search_success_rate: number | null;
  open_cases: number;
  critical_open_cases: number;
};

export function pilotIdentityHeaders(subject: string): Record<string, string> {
  if (!devAuthEnabled || !subject.trim()) return {};
  const normalized = subject.trim().toLowerCase().replace(/[^a-z0-9-]/g, "-");
  return {
    "X-Dev-Auth-Subject": normalized,
    "X-Dev-Auth-Email": `${normalized}@pilot.local`,
  };
}

export function isPilotDevAuthEnabled() {
  return devAuthEnabled;
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
  subject = "",
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  for (const [key, value] of Object.entries(pilotIdentityHeaders(subject))) {
    headers.set(key, value);
  }
  const response = await fetch(`${apiBase}${path}`, { ...options, headers });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as
      | { error?: { message?: string }; detail?: string }
      | null;
    const message =
      payload?.error?.message ?? payload?.detail ?? `Request failed (${response.status})`;
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function getPilotSessionId(): string {
  const key = "nomadgrid-pilot-session";
  const existing = window.localStorage.getItem(key);
  if (existing) return existing;
  const created = crypto.randomUUID();
  window.localStorage.setItem(key, created);
  return created;
}

export async function recordPilotEvent(
  eventType: string,
  outcome?: string,
  screen?: string,
  latencyMs?: number,
) {
  if (typeof window === "undefined") return;
  await api("/v1/pilot/events", {
    method: "POST",
    body: JSON.stringify({
      anonymous_session_id: getPilotSessionId(),
      event_type: eventType,
      screen,
      outcome,
      latency_ms: latencyMs,
    }),
  }).catch(() => undefined);
}
