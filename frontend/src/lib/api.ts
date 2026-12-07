import type {
  CmdCode,
  CommandQueueResponse,
  ControlState,
  HealthResponse,
  IncidentItem,
  SnapshotResponse,
  SystemStatePayload,
  TelemetryLogItem,
} from "../types/sentinel";

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";

export function buildApiUrl(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE}${normalized}`;
}

export function buildWsUrl(): string {
  const envWs = import.meta.env.VITE_WS_URL as string | undefined;
  if (envWs) return envWs;
  if (API_BASE) {
    return `${API_BASE.replace(/^http/, "ws")}/ws`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws`;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(buildApiUrl(path), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status} ${resp.statusText}`);
  }
  return (await resp.json()) as T;
}

export function getSystemState(): Promise<SystemStatePayload> {
  return fetchJson<SystemStatePayload>("/api/state");
}

export function getTelemetryHistory(limit = 120): Promise<TelemetryLogItem[]> {
  return fetchJson<TelemetryLogItem[]>(`/api/history?limit=${limit}`);
}

export function getIncidents(limit = 30): Promise<IncidentItem[]> {
  return fetchJson<IncidentItem[]>(`/api/incidents?limit=${limit}`);
}

export function getHealth(): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/api/health");
}

export function sendCommand(
  cmd: CmdCode,
  targetId = 1,
  tempThresh = 0.0
): Promise<CommandQueueResponse> {
  return fetchJson<CommandQueueResponse>("/api/command", {
    method: "POST",
    body: JSON.stringify({
      target_id: targetId,
      cmd,
      temp_thresh: tempThresh,
    }),
  });
}

export function setAutoSuppress(enabled: boolean): Promise<ControlState> {
  return fetchJson<ControlState>("/api/auto-suppress", {
    method: "POST",
    body: JSON.stringify({ enabled }),
  });
}

export function captureManualSnapshot(): Promise<SnapshotResponse> {
  return fetchJson<SnapshotResponse>("/api/snapshot", {
    method: "POST",
  });
}

