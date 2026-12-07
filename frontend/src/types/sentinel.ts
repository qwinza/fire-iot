export type SystemStatus =
  | "NORMAL"
  | "PRE_FIRE_WARNING"
  | "VISUAL_ALERT"
  | "CRITICAL_FIRE";

export type IngestMode = "HTTP" | "SERIAL";

export type CmdCode = 0 | 1 | 2 | 3;

export type CmdStatus = "QUEUED" | "SENT" | "CONFIRMED" | null;

export type WsConnectionStatus = "CONNECTED" | "CONNECTING" | "DISCONNECTED";

export interface PendingCmdPayload {
  cmd: CmdCode;
  temp_thresh: number;
}

export interface NodeState {
  node_id: number;
  online: boolean;
  last_seen_sec: number | null;
  packet_id: number;
  temp_c: number;
  humidity: number;
  soil_raw: number;
  soil_pct: number;
  bat_volt: number;
  bat_pct: number;
  fire_alert: boolean;
  pump_on: boolean;
}

export interface VisionState {
  camera_active: boolean;
  fps: number;
  cv_alert: boolean;
  fire_detected: boolean;
  smoke_detected: boolean;
  max_confidence: number;
  streak_sec: number;
}

export interface ControlState {
  mode: string;
  auto_suppress: boolean;
  pending_cmd: PendingCmdPayload | null;
  last_cmd_status: CmdStatus;
}

export interface SystemStatePayload {
  timestamp: string;
  system_status: SystemStatus;
  ingest_mode: IngestMode;
  node: NodeState;
  vision: VisionState;
  control: ControlState;
}

export interface TelemetryLogItem {
  id: number;
  timestamp: string;
  node_id: number;
  packet_id: number;
  temp_c: number;
  humidity: number;
  soil_raw: number;
  soil_pct: number;
  bat_volt: number;
  fire_alert: boolean;
  pump_on: boolean;
  cv_alert: boolean;
  cv_confidence: number;
  fusion_status: SystemStatus;
}

export interface IncidentItem {
  id: number;
  started_at: string;
  resolved_at: string | null;
  severity: SystemStatus;
  trigger_source: "SENSOR" | "VISION" | "FUSION" | string;
  peak_temp_c: number;
  max_confidence: number;
  snapshot_path: string | null;
  snapshot_url: string | null;
  notes: string | null;
}

export interface CommandQueueResponse {
  queued: boolean;
  command_id: number;
}

export interface SnapshotResponse {
  saved: boolean;
  snapshot_url: string | null;
}

export interface HealthResponse {
  status: string;
  camera_ok: boolean;
  model_loaded: boolean;
  model_status: string;
  ingest_mode: IngestMode;
  serial_enabled: boolean;
  serial_connected: boolean;
  uptime_sec: number;
  node_online: boolean;
}

