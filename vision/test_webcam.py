#!/usr/bin/env python3
"""Standalone utility to probe USB webcam indices, video files, and YOLO/fallback FPS."""

import argparse
from pathlib import Path
import time

import cv2
import numpy as np


def scan_webcams(max_index: int = 5) -> None:
    print(f"Scanning webcam indices 0..{max_index - 1}...")
    found = []
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx)
        if cap.isOpened():
            ret, frame = cap.read()
            if ret and frame is not None:
                h, w = frame.shape[:2]
                print(f"  [OK] Index {idx}: {w}x{h}")
                found.append(idx)
            else:
                print(f"  [WARN] Index {idx}: opened but failed to read frame")
            cap.release()
        else:
            print(f"  [--] Index {idx}: unavailable")
    print(f"Available webcam indices: {found}")


def run_benchmark(
    source: str,
    weights: str,
    frames: int,
    conf: float,
    color_fallback: bool,
    show: bool,
) -> None:
    cap_arg: int | str = int(source) if source.isdigit() else source
    cap = cv2.VideoCapture(cap_arg)
    if not cap.isOpened():
        raise SystemExit(f"[ERROR] Unable to open source: {source}")

    model = None
    weights_path = Path(weights)
    if weights and weights_path.exists():
        from ultralytics import YOLO

        model = YOLO(str(weights_path))
        print(f"[INFO] Loaded YOLO weights: {weights_path}")
    else:
        print(
            f"[INFO] Weights not found at {weights_path}. "
            f"Running {'HSV color fallback' if color_fallback else 'capture-only FPS test'}."
        )

    t_start = time.monotonic()
    processed = 0
    detections_total = 0

    try:
        while processed < frames:
            ret, frame = cap.read()
            if not ret or frame is None:
                if isinstance(cap_arg, str):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ret, frame = cap.read()
                if not ret or frame is None:
                    break

            processed += 1
            frame_dets = 0

            if model is not None:
                results = model.predict(source=frame, conf=conf, verbose=False)
                for res in results:
                    if res.boxes is not None:
                        frame_dets += len(res.boxes)
                        if show:
                            frame = res.plot()
            elif color_fallback:
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                m1 = cv2.inRange(hsv, np.array([0, 140, 180]), np.array([25, 255, 255]))
                m2 = cv2.inRange(hsv, np.array([165, 140, 180]), np.array([180, 255, 255]))
                mask = cv2.bitwise_or(m1, m2)
                contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                frame_area = float(max(1, frame.shape[0] * frame.shape[1]))
                for cnt in contours:
                    if cv2.contourArea(cnt) / frame_area >= 0.005:
                        frame_dets += 1
                        if show:
                            x, y, bw, bh = cv2.boundingRect(cnt)
                            cv2.rectangle(frame, (x, y), (x + bw, y + bh), (68, 68, 239), 2)

            detections_total += frame_dets
            if show:
                cv2.imshow("Wildfire Sentinel - Webcam Test (q to quit)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        cap.release()
        if show:
            cv2.destroyAllWindows()

    elapsed = max(1e-3, time.monotonic() - t_start)
    fps = processed / elapsed
    print(f"[RESULT] Frames={processed} | Elapsed={elapsed:.2f}s | Avg FPS={fps:.2f} | Detections={detections_total}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test USB webcam indices, video file, and YOLO inference speed")
    parser.add_argument("--scan", action="store_true", help="Scan webcam indices 0..4 and exit")
    parser.add_argument("--source", default="0", help="Webcam index (0, 1, ...) or path to video file")
    parser.add_argument("--weights", default="vision/weights/fire_smoke_yolo11n.pt", help="Path to YOLO .pt/.onnx weights")
    parser.add_argument("--frames", type=int, default=60, help="Number of frames to benchmark (default: 60)")
    parser.add_argument("--conf", type=float, default=0.55, help="YOLO confidence threshold")
    parser.add_argument("--color-fallback", action="store_true", help="Enable HSV flame color fallback if weights missing")
    parser.add_argument("--show", action="store_true", help="Display OpenCV preview window")
    args = parser.parse_args()

    if args.scan:
        scan_webcams()
        return

    run_benchmark(
        source=args.source,
        weights=args.weights,
        frames=args.frames,
        conf=args.conf,
        color_fallback=args.color_fallback,
        show=args.show,
    )


if __name__ == "__main__":
    main()

