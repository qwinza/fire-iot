import { BellRing, Power, PowerOff, RotateCcw, Sliders } from "lucide-react";
import { useState } from "react";
import { sendCommand, setAutoSuppress } from "../lib/api";
import type { CmdCode, ControlState } from "../types/sentinel";

interface OverridePanelProps {
  control: ControlState;
  nodeId: number;
  onActionCompleted?: () => void;
}

const CMD_STEPS = ["IDLE", "QUEUED", "SENT", "CONFIRMED"] as const;

export function OverridePanel({ control, nodeId, onActionCompleted }: OverridePanelProps) {
  const [busyCmd, setBusyCmd] = useState<CmdCode | null>(null);
  const [togglingSuppress, setTogglingSuppress] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const handleSend = async (cmd: CmdCode, label: string) => {
    setBusyCmd(cmd);
    setFeedback(null);
    try {
      const res = await sendCommand(cmd, nodeId, 0.0);
      setFeedback(`CMD #${res.command_id} (${label}) QUEUED`);
      onActionCompleted?.();
    } catch {
      setFeedback(`FAILED TO QUEUE ${label}`);
    } finally {
      setBusyCmd(null);
    }
  };

  const handleToggleAutoSuppress = async () => {
    setTogglingSuppress(true);
    setFeedback(null);
    try {
      await setAutoSuppress(!control.auto_suppress);
      onActionCompleted?.();
    } catch {
      setFeedback("FAILED TO UPDATE AUTO-SUPPRESS");
    } finally {
      setTogglingSuppress(false);
    }
  };

  const currentStep = control.last_cmd_status ?? "IDLE";

  return (
    <section className="overflow-hidden rounded-md border border-[#E2E6EC] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E6EC] px-3 py-2">
        <div className="flex items-center gap-2">
          <Sliders className="h-4 w-4 text-[#4B5563]" aria-hidden="true" />
          <h2 className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
            Override Controls
          </h2>
        </div>

        <button
          type="button"
          role="switch"
          aria-checked={control.auto_suppress}
          disabled={togglingSuppress}
          onClick={() => void handleToggleAutoSuppress()}
          className="inline-flex items-center gap-2 rounded-md border border-[#CBD5E1] bg-[#FFFFFF] px-2.5 py-1 text-[11px] font-medium text-[#111827] transition-colors hover:bg-[#F8FAFC] disabled:opacity-50"
        >
          <span className="text-[#4B5563]">Auto-Suppress</span>
          <span
            aria-hidden="true"
            className={`relative inline-flex h-4 w-7 shrink-0 items-center rounded-full border transition-colors ${
              control.auto_suppress
                ? "border-[#0F172A] bg-[#0F172A]"
                : "border-[#CBD5E1] bg-[#E2E6EC]"
            }`}
          >
            <span
              className={`inline-block h-3 w-3 rounded-full bg-[#FFFFFF] transition-transform ${
                control.auto_suppress ? "translate-x-3.5" : "translate-x-0.5"
              }`}
            />
          </span>
          <span className="tabular-mono font-semibold text-[#111827]">
            {control.auto_suppress ? "ON" : "OFF"}
          </span>
        </button>
      </div>

      {/* Instrument Action Grid */}
      <div className="grid grid-cols-2 gap-2 p-3">
        <button
          type="button"
          disabled={busyCmd !== null}
          onClick={() => void handleSend(0, "AUTO")}
          className={`flex items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-semibold tracking-wide transition-colors disabled:opacity-50 ${
            control.mode === "AUTO"
              ? "border-[#0F172A] bg-[#0F172A] text-[#FFFFFF]"
              : "border-[#CBD5E1] bg-[#FFFFFF] text-[#111827] hover:bg-[#F8FAFC]"
          }`}
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>AUTO MODE</span>
        </button>

        <button
          type="button"
          disabled={busyCmd !== null}
          onClick={() => void handleSend(1, "FORCE PUMP ON")}
          className={`flex items-center justify-center gap-1.5 rounded-md border border-[#B91C1C] bg-[#B91C1C] px-3 py-2 text-xs font-semibold tracking-wide text-[#FFFFFF] transition-colors hover:bg-[#991B1B] disabled:opacity-50 ${
            control.mode === "MANUAL_PUMP_ON" ? "ring-2 ring-[#B91C1C]/30 ring-offset-1" : ""
          }`}
        >
          <Power className="h-3.5 w-3.5" aria-hidden="true" />
          <span>FORCE PUMP ON</span>
        </button>

        <button
          type="button"
          disabled={busyCmd !== null}
          onClick={() => void handleSend(2, "FORCE PUMP OFF")}
          className={`flex items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-semibold tracking-wide transition-colors disabled:opacity-50 ${
            control.mode === "MANUAL_PUMP_OFF"
              ? "border-[#0F172A] bg-[#0F172A] text-[#FFFFFF]"
              : "border-[#CBD5E1] bg-[#FFFFFF] text-[#111827] hover:bg-[#F8FAFC]"
          }`}
        >
          <PowerOff className="h-3.5 w-3.5" aria-hidden="true" />
          <span>FORCE PUMP OFF</span>
        </button>

        <button
          type="button"
          disabled={busyCmd !== null}
          onClick={() => void handleSend(3, "TEST SIREN")}
          className={`flex items-center justify-center gap-1.5 rounded-md border px-3 py-2 text-xs font-semibold tracking-wide transition-colors disabled:opacity-50 ${
            control.mode === "TEST_SIREN"
              ? "border-[#0F172A] bg-[#0F172A] text-[#FFFFFF]"
              : "border-[#CBD5E1] bg-[#FFFFFF] text-[#111827] hover:bg-[#F8FAFC]"
          }`}
        >
          <BellRing className="h-3.5 w-3.5" aria-hidden="true" />
          <span>TEST SIREN</span>
        </button>
      </div>

      {/* Single-Row Command Queue Status */}
      <div className="border-t border-[#E2E6EC] bg-[#F8FAFC] px-3 py-2">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <span className="tabular-mono text-[#6B7280]">
            MODE: <strong className="text-[#111827]">{control.mode}</strong>
          </span>

          <div className="flex items-center gap-1">
            {CMD_STEPS.map((step) => {
              const isCurrent = currentStep === step;
              let chipClass = "border-[#E2E6EC] bg-[#FFFFFF] text-[#6B7280]";
              if (isCurrent) {
                if (step === "CONFIRMED") {
                  chipClass = "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]";
                } else if (step === "QUEUED" || step === "SENT") {
                  chipClass = "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]";
                } else {
                  chipClass = "border-[#0F172A] bg-[#0F172A] text-[#FFFFFF]";
                }
              }
              return (
                <span
                  key={step}
                  className={`tabular-mono rounded border px-1.5 py-0.5 text-[10px] font-semibold ${chipClass}`}
                >
                  {step}
                </span>
              );
            })}
          </div>
        </div>

        {(control.pending_cmd || feedback) && (
          <div className="mt-1.5 flex items-center justify-between text-[10px]">
            <span className="tabular-mono font-medium text-[#B45309]">
              {control.pending_cmd
                ? `PENDING DOWNLINK: cmd=${control.pending_cmd.cmd}`
                : ""}
            </span>
            <span className="tabular-mono text-[#4B5563]">{feedback ?? ""}</span>
          </div>
        )}
      </div>
    </section>
  );
}

