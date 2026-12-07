import { TrendingUp } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getTelemetryHistory } from "../lib/api";
import type { SystemStatePayload, TelemetryLogItem } from "../types/sentinel";

interface TelemetryChartProps {
  liveState: SystemStatePayload;
}

interface ChartPoint {
  time: string;
  temp_c: number;
  soil_pct: number;
  packet_id: number;
}

const WINDOW_OPTIONS = [50, 120, 300] as const;

function formatShortTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "--:--:--";
  return d.toLocaleTimeString("en-GB", { hour12: false });
}

export function TelemetryChart({ liveState }: TelemetryChartProps) {
  const [limit, setLimit] = useState<(typeof WINDOW_OPTIONS)[number]>(120);
  const [points, setPoints] = useState<ChartPoint[]>([]);
  const lastPacketKeyRef = useRef<string>("");

  useEffect(() => {
    let active = true;
    const loadHistory = async () => {
      try {
        const rows: TelemetryLogItem[] = await getTelemetryHistory(limit);
        if (!active) return;
        const mapped = rows.map((r) => ({
          time: formatShortTime(r.timestamp),
          temp_c: Number(r.temp_c.toFixed(1)),
          soil_pct: r.soil_pct,
          packet_id: r.packet_id,
        }));
        setPoints(mapped);
        const tail = rows[rows.length - 1];
        if (tail) {
          lastPacketKeyRef.current = `${tail.packet_id}-${tail.timestamp}`;
        }
      } catch {
        // Keep existing points if backend temporarily unreachable
      }
    };
    void loadHistory();
    return () => {
      active = false;
    };
  }, [limit]);

  useEffect(() => {
    if (!liveState.node.online || !liveState.timestamp || liveState.node.packet_id === 0) {
      return;
    }
    const key = `${liveState.node.packet_id}-${liveState.timestamp}`;
    if (key === lastPacketKeyRef.current) return;
    lastPacketKeyRef.current = key;

    const nextPoint: ChartPoint = {
      time: formatShortTime(liveState.timestamp),
      temp_c: Number(liveState.node.temp_c.toFixed(1)),
      soil_pct: liveState.node.soil_pct,
      packet_id: liveState.node.packet_id,
    };

    setPoints((prev) => {
      const updated = [...prev, nextPoint];
      return updated.length > limit ? updated.slice(updated.length - limit) : updated;
    });
  }, [liveState, limit]);

  const summary = useMemo(() => {
    if (points.length === 0) return { maxTemp: "--", minSoil: "--" };
    const maxTemp = Math.max(...points.map((p) => p.temp_c)).toFixed(1);
    const minSoil = String(Math.min(...points.map((p) => p.soil_pct)));
    return { maxTemp, minSoil };
  }, [points]);

  return (
    <section className="rounded-md border border-[#E2E6EC] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E6EC] px-3 py-2">
        <div className="flex items-center gap-2">
          <TrendingUp className="h-4 w-4 text-[#4B5563]" aria-hidden="true" />
          <h2 className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
            Telemetry Trend — Temp & Soil
          </h2>
        </div>

        <div className="flex items-center gap-3">
          <div className="hidden items-center gap-3 text-[11px] sm:flex">
            <span className="tabular-mono font-medium text-[#DC2626]">
              MAX TEMP: {summary.maxTemp}°C
            </span>
            <span className="tabular-mono font-medium text-[#0284C7]">
              MIN SOIL: {summary.minSoil}%
            </span>
          </div>
          <div className="flex overflow-hidden rounded-md border border-[#CBD5E1] bg-[#FFFFFF]">
            {WINDOW_OPTIONS.map((opt) => (
              <button
                key={opt}
                type="button"
                onClick={() => setLimit(opt)}
                className={`tabular-mono px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
                  limit === opt
                    ? "bg-[#0F172A] text-[#FFFFFF]"
                    : "bg-[#FFFFFF] text-[#4B5563] hover:bg-[#F8FAFC] hover:text-[#111827]"
                }`}
              >
                {opt}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="h-[220px] w-full bg-[#FFFFFF] p-3">
        {points.length === 0 ? (
          <div className="flex h-full items-center justify-center rounded-md border border-dashed border-[#E2E6EC] bg-[#F8FAFC]">
            <span className="tabular-mono text-xs text-[#6B7280]">
              WAITING FOR TELEMETRY SAMPLES...
            </span>
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ top: 6, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid stroke="#EDF0F4" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="time"
                stroke="#E2E6EC"
                tick={{
                  fill: "#6B7280",
                  fontSize: 10,
                  fontFamily: "IBM Plex Mono, ui-monospace, monospace",
                }}
                minTickGap={24}
              />
              <YAxis
                yAxisId="temp"
                stroke="#E2E6EC"
                tick={{
                  fill: "#6B7280",
                  fontSize: 10,
                  fontFamily: "IBM Plex Mono, ui-monospace, monospace",
                }}
                domain={[0, 70]}
              />
              <YAxis
                yAxisId="soil"
                orientation="right"
                stroke="#E2E6EC"
                tick={{
                  fill: "#6B7280",
                  fontSize: 10,
                  fontFamily: "IBM Plex Mono, ui-monospace, monospace",
                }}
                domain={[0, 100]}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#FFFFFF",
                  border: "1px solid #E2E6EC",
                  borderRadius: "6px",
                  boxShadow: "0 1px 2px rgba(15,23,42,0.04)",
                  fontSize: "11px",
                  fontFamily: "IBM Plex Mono, ui-monospace, monospace",
                  color: "#111827",
                }}
                labelStyle={{ color: "#4B5563", marginBottom: "4px", fontWeight: 600 }}
              />
              <Line
                yAxisId="temp"
                type="monotone"
                dataKey="temp_c"
                name="Temp (°C)"
                stroke="#DC2626"
                strokeWidth={1.75}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="soil"
                type="monotone"
                dataKey="soil_pct"
                name="Soil (%)"
                stroke="#0284C7"
                strokeWidth={1.75}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}

