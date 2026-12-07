import { AlertTriangle, ExternalLink, RefreshCw, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { buildApiUrl, getIncidents } from "../lib/api";
import type { IncidentItem, SystemStatus } from "../types/sentinel";

interface IncidentListProps {
  systemStatus: SystemStatus;
  refreshSignal: number;
}

const SEVERITY_BADGE: Record<string, string> = {
  CRITICAL_FIRE: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
  VISUAL_ALERT: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
  PRE_FIRE_WARNING: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
  NORMAL: "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]",
};

function formatDateTime(iso: string | null): string {
  if (!iso) return "ACTIVE";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { hour12: false });
}

export function IncidentList({ systemStatus, refreshSignal }: IncidentListProps) {
  const [incidents, setIncidents] = useState<IncidentItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<IncidentItem | null>(null);
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  const loadIncidents = useCallback(async () => {
    setLoading(true);
    try {
      const items = await getIncidents(25);
      setIncidents(items);
    } catch {
      // Keep existing list on transient error
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadIncidents();
  }, [loadIncidents, systemStatus, refreshSignal]);

  // Open native modal dialog when an incident snapshot is selected
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (selected && !dlg.open) {
      dlg.showModal();
    } else if (!selected && dlg.open) {
      dlg.close();
    }
  }, [selected]);

  // Fallback light-dismiss for browsers without native <dialog closedby> support
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const rect = dlg.getBoundingClientRect();
      return (
        e.clientX < rect.left ||
        e.clientX > rect.right ||
        e.clientY < rect.top ||
        e.clientY > rect.bottom
      );
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dlg.close();
      }
      pressedOutside = false;
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, []);

  const handleDialogClose = () => {
    if (dialogRef.current) {
      dialogRef.current.returnValue = "";
    }
    setSelected(null);
  };

  return (
    <section className="flex flex-col overflow-hidden rounded-md border border-[#E2E6EC] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="flex items-center justify-between border-b border-[#E2E6EC] px-3 py-2">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-[#B45309]" aria-hidden="true" />
          <h2 className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
            Incident Log & Evidence
          </h2>
        </div>

        <button
          type="button"
          onClick={() => void loadIncidents()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#CBD5E1] bg-[#FFFFFF] px-2.5 py-0.5 text-[11px] font-medium text-[#111827] transition-colors hover:bg-[#F8FAFC] disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 text-[#4B5563] ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          <span>Sync</span>
        </button>
      </div>

      <div className="max-h-[250px] divide-y divide-[#EDF0F4] overflow-y-auto">
        {incidents.length === 0 ? (
          <div className="p-4 text-center">
            <p className="tabular-mono text-xs text-[#6B7280]">
              NO RECORDED INCIDENTS IN LOG
            </p>
          </div>
        ) : (
          incidents.map((inc) => {
            const badgeStyle = SEVERITY_BADGE[inc.severity] ?? SEVERITY_BADGE.NORMAL;
            return (
              <div
                key={inc.id}
                className="flex items-center justify-between gap-2.5 px-3 py-2 transition-colors hover:bg-[#F8FAFC]"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="tabular-mono text-[11px] font-semibold text-[#111827]">
                      #{inc.id}
                    </span>
                    <span
                      className={`tabular-mono rounded border px-1.5 py-0.5 text-[10px] font-semibold ${badgeStyle}`}
                    >
                      {inc.severity}
                    </span>
                    <span className="tabular-mono rounded border border-[#E2E6EC] bg-[#F8FAFC] px-1.5 py-0.5 text-[10px] font-medium text-[#4B5563]">
                      {inc.trigger_source}
                    </span>
                  </div>
                  <div className="tabular-mono mt-1 flex flex-wrap items-center gap-3 text-[11px] text-[#6B7280]">
                    <span>{formatDateTime(inc.started_at)}</span>
                    <span>PEAK: {inc.peak_temp_c.toFixed(1)}°C</span>
                    <span>CONF: {(inc.max_confidence * 100).toFixed(0)}%</span>
                  </div>
                </div>

                {inc.snapshot_url ? (
                  <button
                    type="button"
                    onClick={() => setSelected(inc)}
                    className="group relative h-11 w-16 shrink-0 overflow-hidden rounded border border-[#E2E6EC] bg-[#F8FAFC] p-0.5 transition-colors hover:border-[#0F172A]"
                    title="Inspect snapshot evidence"
                  >
                    <img
                      src={buildApiUrl(inc.snapshot_url)}
                      alt={`Incident #${inc.id} snapshot`}
                      className="h-full w-full rounded-[2px] object-cover"
                    />
                    <span className="absolute right-1 bottom-1 rounded-[2px] border border-[#E2E6EC] bg-[#FFFFFF]/95 p-0.5 text-[#111827]">
                      <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
                    </span>
                  </button>
                ) : (
                  <span className="tabular-mono shrink-0 rounded border border-[#E2E6EC] bg-[#F8FAFC] px-2 py-1 text-[10px] text-[#6B7280]">
                    NO IMG
                  </span>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Native Light Modal Snapshot Preview */}
      <dialog
        ref={dialogRef}
        aria-labelledby="snapshot-modal-title"
        onClose={handleDialogClose}
        {...({ closedby: "any" } as Record<string, string>)}
        className="w-[min(92vw,860px)] overflow-hidden rounded-md border border-[#E2E6EC] bg-[#FFFFFF] p-0 text-[#111827] shadow-[0_1px_2px_rgba(15,23,42,0.04)]"
      >
        {selected && (
          <div>
            <div className="flex items-center justify-between border-b border-[#E2E6EC] bg-[#FFFFFF] px-4 py-2.5">
              <div className="flex items-center gap-2">
                <h1
                  id="snapshot-modal-title"
                  className="tabular-mono text-xs font-semibold tracking-wide text-[#111827] uppercase"
                >
                  Evidence Snapshot — Incident #{selected.id} ({selected.severity})
                </h1>
              </div>
              <form method="dialog">
                <button
                  type="submit"
                  autoFocus
                  aria-label="Close snapshot preview"
                  className="inline-flex items-center gap-1 rounded-md border border-[#CBD5E1] bg-[#FFFFFF] px-2.5 py-1 text-xs font-medium text-[#111827] hover:bg-[#F8FAFC]"
                >
                  <X className="h-3.5 w-3.5 text-[#4B5563]" aria-hidden="true" />
                  <span>Close</span>
                </button>
              </form>
            </div>

            <div className="bg-[#F8FAFC] p-3">
              {selected.snapshot_url && (
                <img
                  src={buildApiUrl(selected.snapshot_url)}
                  alt={`Full evidence for incident #${selected.id}`}
                  className="max-h-[70vh] w-full rounded border border-[#E2E6EC] bg-[#111827] object-contain"
                />
              )}
            </div>

            <div className="tabular-mono flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E6EC] bg-[#FFFFFF] px-4 py-2 text-[11px] text-[#4B5563]">
              <span>STARTED: {formatDateTime(selected.started_at)}</span>
              <span>RESOLVED: {formatDateTime(selected.resolved_at)}</span>
              <span>SOURCE: {selected.trigger_source}</span>
              <span>PEAK TEMP: {selected.peak_temp_c.toFixed(1)}°C</span>
              <span>CONF: {(selected.max_confidence * 100).toFixed(0)}%</span>
            </div>
          </div>
        )}
      </dialog>
    </section>
  );
}

