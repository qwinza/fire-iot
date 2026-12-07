import { useCallback, useEffect, useRef, useState } from "react";
import { buildWsUrl, getSystemState } from "../lib/api";
import type { SystemStatePayload, WsConnectionStatus } from "../types/sentinel";

const DEFAULT_STATE: SystemStatePayload = {
  timestamp: "",
  system_status: "NORMAL",
  ingest_mode: "HTTP",
  node: {
    node_id: 1,
    online: false,
    last_seen_sec: null,
    packet_id: 0,
    temp_c: 0,
    humidity: 0,
    soil_raw: 0,
    soil_pct: 0,
    bat_volt: 0,
    bat_pct: 0,
    fire_alert: false,
    pump_on: false,
  },
  vision: {
    camera_active: false,
    fps: 0,
    cv_alert: false,
    fire_detected: false,
    smoke_detected: false,
    max_confidence: 0,
    streak_sec: 0,
  },
  control: {
    mode: "AUTO",
    auto_suppress: false,
    pending_cmd: null,
    last_cmd_status: null,
  },
};

export interface SentinelSocketState {
  state: SystemStatePayload;
  wsStatus: WsConnectionStatus;
  hydrated: boolean;
  error: string | null;
  refreshState: () => Promise<void>;
}

export function useSentinelSocket(): SentinelSocketState {
  const [state, setState] = useState<SystemStatePayload>(DEFAULT_STATE);
  const [wsStatus, setWsStatus] = useState<WsConnectionStatus>("CONNECTING");
  const [hydrated, setHydrated] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const retryCountRef = useRef(0);
  const disposedRef = useRef(false);

  const refreshState = useCallback(async () => {
    try {
      const snapshot = await getSystemState();
      if (!disposedRef.current) {
        setState(snapshot);
        setHydrated(true);
        setError(null);
      }
    } catch (err) {
      if (!disposedRef.current) {
        setError(err instanceof Error ? err.message : "Failed to fetch /api/state");
      }
    }
  }, []);

  useEffect(() => {
    disposedRef.current = false;
    void refreshState();

    const connect = () => {
      if (disposedRef.current) return;
      setWsStatus("CONNECTING");

      const ws = new WebSocket(buildWsUrl());
      wsRef.current = ws;

      ws.onopen = () => {
        if (disposedRef.current) {
          ws.close();
          return;
        }
        retryCountRef.current = 0;
        setWsStatus("CONNECTED");
        setError(null);
      };

      ws.onmessage = (event) => {
        if (disposedRef.current) return;
        try {
          const parsed = JSON.parse(event.data as string) as SystemStatePayload;
          setState(parsed);
          setHydrated(true);
        } catch {
          // Ignore malformed frame
        }
      };

      ws.onerror = () => {
        if (!disposedRef.current) {
          setError("WebSocket connection error");
        }
      };

      ws.onclose = () => {
        if (disposedRef.current) return;
        setWsStatus("DISCONNECTED");
        wsRef.current = null;

        const delayMs = Math.min(8000, 1000 * 2 ** retryCountRef.current);
        retryCountRef.current += 1;
        reconnectTimerRef.current = window.setTimeout(() => {
          void refreshState();
          connect();
        }, delayMs);
      };
    };

    connect();

    return () => {
      disposedRef.current = true;
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current !== null) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [refreshState]);

  return { state, wsStatus, hydrated, error, refreshState };
}

