import { Camera, RefreshCw, Video } from "lucide-react";
import { useState } from "react";
import { buildApiUrl, captureManualSnapshot } from "../lib/api";
import type { VisionState } from "../types/sentinel";

interface LiveCameraCardProps {
  vision: VisionState;
  onSnapshotSaved?: () => void;
}

export function LiveCameraCard({ vision, onSnapshotSaved }: LiveCameraCardProps) {
  const [streamKey, setStreamKey] = useState(0);
  const [streamError, setStreamError] = useState(false);
  const [capturing, setCapturing] = useState(false);
  const [snapshotNotice, setSnapshotNotice] = useState<string | null>(null);

  const feedUrl = `${buildApiUrl("/video_feed")}?v=${streamKey}`;

  const handleManualSnapshot = async () => {
    setCapturing(true);
    setSnapshotNotice(null);
    try {
      const res = await captureManualSnapshot();
      if (res.saved && res.snapshot_url) {
        setSnapshotNotice(`SAVED: ${res.snapshot_url.split("/").pop()}`);
        onSnapshotSaved?.();
      } else {
        setSnapshotNotice("NO FRAME AVAILABLE");
      }
    } catch {
      setSnapshotNotice("SNAPSHOT FAILED");
    } finally {
      setCapturing(false);
    }
  };

  const handleReconnect = () => {
    setStreamError(false);
    setStreamKey((prev) => prev + 1);
  };

  return (
    <section className="overflow-hidden rounded-md border border-[#E2E6EC] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      {/* Thin Panel Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E6EC] px-3 py-2">
        <div className="flex items-center gap-2">
          <Video className="h-4 w-4 text-[#4B5563]" aria-hidden="true" />
          <h2 className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
            Live Camera Feed
          </h2>
          <span
            className={`tabular-mono rounded-md border px-1.5 py-0.5 text-[10px] font-semibold ${
              vision.camera_active
                ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]"
                : "border-[#E2E6EC] bg-[#F8FAFC] text-[#4B5563]"
            }`}
          >
            {vision.camera_active ? "CAM ACTIVE" : "STANDBY"}
          </span>
          <span className="tabular-mono text-[11px] font-medium text-[#4B5563]">
            {vision.fps.toFixed(1)} FPS
          </span>
        </div>

        <div className="flex items-center gap-2">
          {snapshotNotice && (
            <span className="tabular-mono text-[11px] font-medium text-[#15803D]">
              {snapshotNotice}
            </span>
          )}
          <button
            type="button"
            onClick={handleReconnect}
            title="Reload MJPEG stream"
            className="inline-flex items-center gap-1.5 rounded-md border border-[#CBD5E1] bg-[#FFFFFF] px-2.5 py-1 text-xs font-medium text-[#111827] transition-colors hover:bg-[#F8FAFC]"
          >
            <RefreshCw className="h-3.5 w-3.5 text-[#4B5563]" aria-hidden="true" />
            <span>Reload</span>
          </button>
          <button
            type="button"
            onClick={() => void handleManualSnapshot()}
            disabled={capturing}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#CBD5E1] bg-[#FFFFFF] px-2.5 py-1 text-xs font-medium text-[#111827] transition-colors hover:bg-[#F8FAFC] disabled:opacity-50"
          >
            <Camera className="h-3.5 w-3.5 text-[#4B5563]" aria-hidden="true" />
            <span>{capturing ? "Saving..." : "Snapshot"}</span>
          </button>
        </div>
      </div>

      {/* 16:9 Stream Viewport (#111827 for camera contrast) */}
      <div className="aspect-video w-full overflow-hidden bg-[#111827]">
        {!streamError ? (
          <img
            src={feedUrl}
            alt="Pos Jaga live camera MJPEG feed"
            onError={() => setStreamError(true)}
            className="h-full w-full object-contain"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2.5 text-center">
            <p className="tabular-mono text-xs text-[#E2E6EC]">
              MJPEG STREAM DISCONNECTED (/video_feed)
            </p>
            <button
              type="button"
              onClick={handleReconnect}
              className="rounded-md border border-[#CBD5E1] bg-[#FFFFFF] px-3 py-1 text-xs font-medium text-[#111827] hover:bg-[#F8FAFC]"
            >
              Retry Connection
            </button>
          </div>
        )}
      </div>

      {/* Clean Detection Metadata Strip Below Viewport */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E6EC] bg-[#FFFFFF] px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              CV Alert
            </span>
            <span
              className={`tabular-mono rounded-md border px-1.5 py-0.5 text-[11px] font-semibold ${
                vision.cv_alert
                  ? "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                  : "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]"
              }`}
            >
              {vision.cv_alert ? "ACTIVE" : "CLEAR"}
            </span>
          </div>

          <span className="tabular-mono text-[11px] text-[#4B5563]">
            FIRE:{" "}
            <strong className={vision.fire_detected ? "text-[#B91C1C]" : "text-[#111827]"}>
              {vision.fire_detected ? "YES" : "NO"}
            </strong>
          </span>

          <span className="tabular-mono text-[11px] text-[#4B5563]">
            SMOKE:{" "}
            <strong className={vision.smoke_detected ? "text-[#B45309]" : "text-[#111827]"}>
              {vision.smoke_detected ? "YES" : "NO"}
            </strong>
          </span>
        </div>

        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              Confidence
            </span>
            <span className="tabular-mono text-xs font-semibold text-[#111827]">
              {(vision.max_confidence * 100).toFixed(0)}%
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              Streak
            </span>
            <span className="tabular-mono text-xs font-semibold text-[#111827]">
              {vision.streak_sec.toFixed(1)}s
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

