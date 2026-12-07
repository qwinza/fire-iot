import { Activity, Radio, ShieldAlert, ShieldCheck, Wifi, WifiOff } from "lucide-react";
import type { SystemStatePayload, SystemStatus, WsConnectionStatus } from "../types/sentinel";

interface StatusHeaderProps {
  state: SystemStatePayload;
  wsStatus: WsConnectionStatus;
}

const FUSION_STYLES: Record<
  SystemStatus,
  { label: string; badgeClass: string; dotClass: string; pulse?: boolean }
> = {
  NORMAL: {
    label: "NORMAL",
    badgeClass: "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]",
    dotClass: "bg-[#15803D]",
  },
  PRE_FIRE_WARNING: {
    label: "PRE-FIRE WARNING",
    badgeClass: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
    dotClass: "bg-[#B45309]",
  },
  VISUAL_ALERT: {
    label: "VISUAL ALERT",
    badgeClass: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
    dotClass: "bg-[#B91C1C]",
  },
  CRITICAL_FIRE: {
    label: "CRITICAL FIRE",
    badgeClass: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
    dotClass: "bg-[#B91C1C]",
    pulse: true,
  },
};

function formatTime(iso: string): string {
  if (!iso) return "--:--:--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "--:--:--";
  return d.toLocaleTimeString("en-GB", { hour12: false });
}

export function StatusHeader({ state, wsStatus }: StatusHeaderProps) {
  const fusion = FUSION_STYLES[state.system_status];
  const nodeOnline = state.node.online;
  const lastSeenText =
    state.node.last_seen_sec !== null ? `${state.node.last_seen_sec.toFixed(1)}s` : "--";

  return (
    <header className="border-b border-[#E2E6EC] bg-[#FFFFFF] px-4">
      <div className="mx-auto flex min-h-[56px] max-w-[1600px] flex-wrap items-center justify-between gap-3 py-2">
        {/* Left: Short System Title */}
        <div className="flex items-center gap-2">
          {state.system_status === "NORMAL" ? (
            <ShieldCheck className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
          ) : (
            <ShieldAlert
              className={`h-4 w-4 ${
                state.system_status === "PRE_FIRE_WARNING"
                  ? "text-[#B45309]"
                  : "text-[#B91C1C]"
              }`}
              aria-hidden="true"
            />
          )}
          <h1 className="text-sm font-semibold tracking-tight text-[#111827]">
            Wildfire Sentinel — Pos Jaga
          </h1>
        </div>

        {/* Right: Fusion Pill, Node 1 Heartbeat, Ingest Mode, WebSocket, Monospace Clock */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-semibold ${fusion.badgeClass}`}
          >
            <span
              className={`h-2 w-2 rounded-full ${fusion.dotClass} ${
                fusion.pulse ? "animate-pulse" : ""
              }`}
              aria-hidden="true"
            />
            <span className="tabular-mono text-[11px] tracking-wide">{fusion.label}</span>
          </div>

          <div
            className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1 ${
              nodeOnline
                ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]"
                : "border-[#E2E6EC] bg-[#F8FAFC] text-[#4B5563]"
            }`}
          >
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="text-[11px] font-medium text-[#4B5563]">
              Node {state.node.node_id}
            </span>
            <span className="tabular-mono text-[11px] font-semibold">
              {nodeOnline ? "ONLINE" : "OFFLINE"}
            </span>
            <span className="tabular-mono text-[11px] text-[#6B7280]">{lastSeenText}</span>
          </div>

          <div className="flex items-center gap-1.5 rounded-md border border-[#E2E6EC] bg-[#FFFFFF] px-2.5 py-1">
            <Radio className="h-3.5 w-3.5 text-[#6B7280]" aria-hidden="true" />
            <span className="text-[11px] font-medium text-[#6B7280]">INGEST</span>
            <span className="tabular-mono text-[11px] font-semibold text-[#111827]">
              {state.ingest_mode}
            </span>
          </div>

          <div
            className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1 ${
              wsStatus === "CONNECTED"
                ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]"
                : wsStatus === "CONNECTING"
                  ? "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]"
                  : "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
            }`}
          >
            {wsStatus === "CONNECTED" ? (
              <Wifi className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span className="tabular-mono text-[11px] font-medium">WS:{wsStatus}</span>
          </div>

          <div className="hidden rounded-md border border-[#E2E6EC] bg-[#FFFFFF] px-2.5 py-1 sm:block">
            <span className="tabular-mono text-[11px] font-medium text-[#111827]">
              {formatTime(state.timestamp)}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}

