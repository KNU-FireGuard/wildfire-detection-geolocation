from __future__ import annotations

import argparse
import csv
import gc
import json
import math
import statistics
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = PROJECT_ROOT / "ai/weights/yolo26s_cloud_baseline/weights/best.pt"
DEFAULT_VIDEO = PROJECT_ROOT / "data/videos/test/청성.mp4"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--source", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--method", choices=("full", "sahi", "both"), default="both")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--device", default="0", help="GPU index such as 0, or cpu")
    parser.add_argument("--imgsz", type=int, default=960)
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--slice-size", type=int, default=640)
    parser.add_argument("--overlap", type=float, default=0.2)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def _sahi_device(device: str) -> str:
    if device.isdigit():
        return f"cuda:{device}"
    return device


def _percentile95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def _predict_full(model: Any, frame: np.ndarray, args: argparse.Namespace):
    result = model.predict(
        source=frame,
        imgsz=args.imgsz,
        conf=args.confidence,
        device=args.device,
        verbose=False,
    )[0]
    detections = []
    if result.boxes is not None:
        boxes = result.boxes.xyxy.cpu().numpy()
        scores = result.boxes.conf.cpu().numpy()
        classes = result.boxes.cls.cpu().numpy().astype(int)
        names = result.names
        for box, score, class_id in zip(boxes, scores, classes):
            name = names.get(int(class_id), str(class_id)) if isinstance(names, dict) else str(class_id)
            detections.append((name, float(score), box.tolist()))
    return detections, result.plot()


def _predict_sahi(model: Any, frame: np.ndarray, args: argparse.Namespace):
    from sahi.predict import get_sliced_prediction

    result = get_sliced_prediction(
        frame,
        model,
        slice_height=args.slice_size,
        slice_width=args.slice_size,
        overlap_height_ratio=args.overlap,
        overlap_width_ratio=args.overlap,
        postprocess_type="GREEDYNMM",
        postprocess_match_metric="IOS",
        postprocess_match_threshold=0.5,
    )
    detections = []
    annotated = frame.copy()
    height, width = frame.shape[:2]
    palette = ((0, 190, 255), (0, 0, 255), (40, 210, 40), (255, 180, 0))
    for prediction in result.object_prediction_list:
        box = prediction.bbox.to_xyxy()
        score = float(prediction.score.value)
        name = str(prediction.category.name)
        x1, y1, x2, y2 = [int(round(value)) for value in box]
        x1, x2 = max(0, min(width - 1, x1)), max(0, min(width - 1, x2))
        y1, y2 = max(0, min(height - 1, y1)), max(0, min(height - 1, y2))
        detections.append((name, score, [x1, y1, x2, y2]))
        class_id = int(prediction.category.id or 0)
        color = palette[class_id % len(palette)]
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        label = f"{name} {score:.2f}"
        cv2.putText(annotated, label, (x1, max(18, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
    return detections, annotated


def run_method(method: str, model_path: Path, source: Path, out_dir: Path, args: argparse.Namespace) -> dict[str, Any]:
    method_dir = out_dir / method
    video_out = method_dir / f"{source.stem}_{method}.mp4"
    csv_out = method_dir / "detections.csv"
    summary_out = method_dir / "summary.json"
    planned = (video_out, csv_out, summary_out)
    if not args.overwrite and any(path.exists() for path in planned):
        raise FileExistsError(f"Outputs already exist in {method_dir}; pass --overwrite to replace them")

    if method == "full":
        from ultralytics import YOLO

        model = YOLO(str(model_path))
    else:
        from sahi import AutoDetectionModel

        model = AutoDetectionModel.from_pretrained(
            model_type="ultralytics",
            model_path=str(model_path),
            confidence_threshold=args.confidence,
            device=_sahi_device(args.device),
        )

    method_dir.mkdir(parents=True, exist_ok=True)

    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise RuntimeError(f"Could not open video: {source}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(str(video_out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        capture.release()
        raise RuntimeError(f"Could not create output video: {video_out}")

    latencies: list[float] = []
    detection_count = 0
    frame_number = 0
    try:
        with csv_out.open("w", newline="", encoding="utf-8") as csv_file:
            rows = csv.writer(csv_file)
            rows.writerow(("frame", "class", "confidence", "x1", "y1", "x2", "y2", "latency_ms"))
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                started = time.perf_counter()
                if method == "full":
                    detections, annotated = _predict_full(model, frame, args)
                else:
                    detections, annotated = _predict_sahi(model, frame, args)
                latency_ms = (time.perf_counter() - started) * 1000.0
                latencies.append(latency_ms)
                frame_number += 1
                detection_count += len(detections)
                for class_name, score, box in detections:
                    rows.writerow((frame_number, class_name, f"{score:.6f}", *box, f"{latency_ms:.3f}"))
                writer.write(annotated)
    finally:
        capture.release()
        writer.release()
        del model
        gc.collect()

    total_inference_s = sum(latencies) / 1000.0
    summary = {
        "method": method,
        "model": str(model_path),
        "source": str(source),
        "frames": frame_number,
        "detections": detection_count,
        "inference_seconds": round(total_inference_s, 4),
        "throughput_fps": round(frame_number / total_inference_s, 4) if total_inference_s else 0.0,
        "mean_latency_ms": round(statistics.mean(latencies), 3) if latencies else 0.0,
        "p95_latency_ms": round(_percentile95(latencies), 3),
        "confidence_threshold": args.confidence,
        "image_size": args.imgsz,
        "slice_size": args.slice_size if method == "sahi" else None,
        "overlap_ratio": args.overlap if method == "sahi" else None,
        "video_output": str(video_out),
        "detections_csv": str(csv_out),
    }
    summary_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    args = parse_args()
    model_path = args.model.expanduser()
    if not model_path.is_absolute():
        model_path = PROJECT_ROOT / model_path
    source = args.source.expanduser()
    if not source.is_absolute():
        source = PROJECT_ROOT / source
    if not model_path.is_file():
        raise FileNotFoundError(f"Model checkpoint not found: {model_path}")
    if model_path.stat().st_size == 0:
        raise ValueError(f"Model checkpoint is empty: {model_path}")
    if not source.is_file():
        raise FileNotFoundError(f"Video not found: {source}")
    if not 0.0 <= args.overlap < 1.0:
        raise ValueError("--overlap must be in [0, 1)")

    out_dir = args.output_dir or PROJECT_ROOT / "outputs" / "cctv_benchmarks" / source.stem
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    index_path = out_dir / "comparison.json"
    if index_path.exists() and not args.overwrite:
        raise FileExistsError(f"Comparison summary already exists: {index_path}; pass --overwrite")
    out_dir.mkdir(parents=True, exist_ok=True)
    methods = ("full", "sahi") if args.method == "both" else (args.method,)
    for method in methods:
        method_dir = out_dir / method
        planned = (
            method_dir / f"{source.stem}_{method}.mp4",
            method_dir / "detections.csv",
            method_dir / "summary.json",
        )
        if not args.overwrite and any(path.exists() for path in planned):
            raise FileExistsError(f"Outputs already exist in {method_dir}; pass --overwrite to replace them")
    summaries = [run_method(method, model_path.resolve(), source.resolve(), out_dir, args) for method in methods]
    index_path.write_text(json.dumps(summaries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for summary in summaries:
        print(
            f"{summary['method']}: frames={summary['frames']} detections={summary['detections']} "
            f"throughput={summary['throughput_fps']:.2f} FPS p95={summary['p95_latency_ms']:.1f} ms"
        )
    print(f"Benchmark outputs: {out_dir}")


if __name__ == "__main__":
    main()
