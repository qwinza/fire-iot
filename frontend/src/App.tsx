import { useState } from "react";
import { IncidentList } from "./components/IncidentList";
import { LiveCameraCard } from "./components/LiveCameraCard";
import { MetricGrid } from "./components/MetricGrid";
import { OverridePanel } from "./components/OverridePanel";
import { StatusHeader } from "./components/StatusHeader";
import { TelemetryChart } from "./components/TelemetryChart";
import { useSentinelSocket } from "./hooks/useSentinelSocket";

export function App() {
  const { state, wsStatus, error, refreshState } = useSentinelSocket();
  const [incidentRefreshTick, setIncidentRefreshTick] = useState(0);

  return (
    <div className="min-h-screen bg-[#F5F6F8] text-[#111827]">
      <StatusHeader state={state} wsStatus={wsStatus} />

      <main className="mx-auto max-w-[1600px] p-3 sm:p-4">
        {error && (
          <div className="tabular-mono mb-3 rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-3 py-1.5 text-xs font-medium text-[#B45309]">
            LINK NOTICE: {error} — auto-reconnect active
          </div>
        )}

        {/* Desktop Command Grid: Left 60% / Right 40% */}
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-[3fr_2fr]">
          {/* Left Column (60%): Optical Feed + Telemetry Trend */}
          <div className="flex flex-col gap-3">
            <LiveCameraCard
              vision={state.vision}
              onSnapshotSaved={() => setIncidentRefreshTick((n) => n + 1)}
            />
            <TelemetryChart liveState={state} />
          </div>

          {/* Right Column (40%): Metrics + Tactical Override + Incidents */}
          <div className="flex flex-col gap-3">
            <MetricGrid node={state.node} />
            <OverridePanel
              control={state.control}
              nodeId={state.node.node_id}
              onActionCompleted={() => void refreshState()}
            />
            <IncidentList
              systemStatus={state.system_status}
              refreshSignal={incidentRefreshTick}
            />
          </div>
        </div>
      </main>
    </div>
  );
}

export default App;

