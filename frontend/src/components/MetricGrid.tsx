import { BatteryCharging, Droplets, Flame, Sprout, Thermometer, Waves } from "lucide-react";
import type { NodeState } from "../types/sentinel";

interface MetricGridProps {
  node: NodeState;
}

export function MetricGrid({ node }: MetricGridProps) {
  const tempDanger = node.temp_c >= 40;
  const soilDry = node.soil_pct <= 25 && node.online;
  const batLow = node.bat_volt > 0 && node.bat_volt < 10.2;

  return (
    <section className="overflow-hidden rounded-md border border-[#E2E6EC] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="flex items-center justify-between border-b border-[#E2E6EC] px-3 py-2">
        <h2 className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
          Field Node Telemetry — #{node.node_id}
        </h2>
        <span className="tabular-mono text-[11px] font-medium text-[#6B7280]">
          PKT #{node.packet_id}
        </span>
      </div>

      {/* 4 Uniform Metric Tiles in 2x2 Grid */}
      <div className="grid grid-cols-2 gap-px bg-[#E2E6EC]">
        {/* Tile 1: Temperature */}
        <div className="bg-[#FFFFFF] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              Air Temp
            </span>
            <Thermometer
              className={`h-3.5 w-3.5 ${tempDanger ? "text-[#B91C1C]" : "text-[#6B7280]"}`}
              aria-hidden="true"
            />
          </div>
          <div className="mt-1.5 flex items-baseline gap-1">
            <span
              className={`tabular-mono text-[26px] leading-tight font-semibold ${
                tempDanger ? "text-[#B91C1C]" : "text-[#111827]"
              }`}
            >
              {node.temp_c.toFixed(1)}
            </span>
            <span className="tabular-mono text-xs font-medium text-[#4B5563]">°C</span>
          </div>
          <p className="mt-1 text-[11px] text-[#6B7280]">DHT Sensor</p>
        </div>

        {/* Tile 2: Air Humidity */}
        <div className="bg-[#FFFFFF] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              Air Humidity
            </span>
            <Droplets className="h-3.5 w-3.5 text-[#6B7280]" aria-hidden="true" />
          </div>
          <div className="mt-1.5 flex items-baseline gap-1">
            <span className="tabular-mono text-[26px] leading-tight font-semibold text-[#111827]">
              {node.humidity.toFixed(1)}
            </span>
            <span className="tabular-mono text-xs font-medium text-[#4B5563]">%</span>
          </div>
          <p className="mt-1 text-[11px] text-[#6B7280]">Relative RH</p>
        </div>

        {/* Tile 3: Soil Moisture */}
        <div className="bg-[#FFFFFF] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              Soil Moisture
            </span>
            <Sprout
              className={`h-3.5 w-3.5 ${soilDry ? "text-[#B45309]" : "text-[#15803D]"}`}
              aria-hidden="true"
            />
          </div>
          <div className="mt-1.5 flex items-baseline gap-1">
            <span
              className={`tabular-mono text-[26px] leading-tight font-semibold ${
                soilDry ? "text-[#B45309]" : "text-[#111827]"
              }`}
            >
              {node.soil_pct}
            </span>
            <span className="tabular-mono text-xs font-medium text-[#4B5563]">%</span>
          </div>
          <p className="tabular-mono mt-1 text-[11px] text-[#6B7280]">
            ADC {node.soil_raw} / 4095
          </p>
        </div>

        {/* Tile 4: 3S Battery */}
        <div className="bg-[#FFFFFF] p-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              3S Battery
            </span>
            <BatteryCharging
              className={`h-3.5 w-3.5 ${batLow ? "text-[#B91C1C]" : "text-[#15803D]"}`}
              aria-hidden="true"
            />
          </div>
          <div className="mt-1.5 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-1">
              <span
                className={`tabular-mono text-[26px] leading-tight font-semibold ${
                  batLow ? "text-[#B91C1C]" : "text-[#111827]"
                }`}
              >
                {node.bat_volt.toFixed(2)}
              </span>
              <span className="tabular-mono text-xs font-medium text-[#4B5563]">V</span>
            </div>
            <span
              className={`tabular-mono text-xs font-semibold ${
                batLow ? "text-[#B91C1C]" : "text-[#4B5563]"
              }`}
            >
              {node.bat_pct}%
            </span>
          </div>
          <div className="mt-2 h-[6px] w-full overflow-hidden rounded-sm bg-[#EDF0F4]">
            <div
              className={`h-full transition-all duration-300 ${
                batLow
                  ? "bg-[#B91C1C]"
                  : node.bat_pct < 35
                    ? "bg-[#B45309]"
                    : "bg-[#15803D]"
              }`}
              style={{ width: `${Math.max(0, Math.min(100, node.bat_pct))}%` }}
            />
          </div>
        </div>
      </div>

      {/* Local Node Flags */}
      <div className="grid grid-cols-2 gap-px border-t border-[#E2E6EC] bg-[#E2E6EC]">
        <div className="flex items-center justify-between bg-[#F8FAFC] px-3 py-2 text-xs">
          <span className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
            <Flame className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Fire Alert</span>
          </span>
          <span
            className={`tabular-mono text-[11px] font-semibold ${
              node.fire_alert ? "text-[#B91C1C]" : "text-[#15803D]"
            }`}
          >
            {node.fire_alert ? "TRIGGERED" : "CLEAR"}
          </span>
        </div>
        <div className="flex items-center justify-between bg-[#F8FAFC] px-3 py-2 text-xs">
          <span className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
            <Waves className="h-3.5 w-3.5" aria-hidden="true" />
            <span>12V Pump</span>
          </span>
          <span
            className={`tabular-mono text-[11px] font-semibold ${
              node.pump_on ? "text-[#B45309]" : "text-[#4B5563]"
            }`}
          >
            {node.pump_on ? "RUNNING" : "OFF"}
          </span>
        </div>
      </div>
    </section>
  );
}

