from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

import cv2
from sahi import AutoDetectionModel
from sahi.predict import get_sliced_prediction


PROJECT_ROOT = Path(__file__).resolve().parents[1]
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
PALETTE = ((0, 190, 255), (0, 0, 255), (40, 210, 40), (255, 180, 0))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run SAHI sliced inference over an image directory")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--slice-size", type=int, default=640)
    parser.add_argument("--overlap", type=float, default=0.2)
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--device", default="0")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def resolve_path(value: Path) -> Path:
    expanded = value.expanduser()
    return expanded.resolve() if expanded.is_absolute() else (PROJECT_ROOT / expanded).resolve()


def normalize_device(value: str) -> str:
    return f"cuda:{value}" if value.isdigit() else value


def output_paths(output_dir: Path) -> tuple[Path, Path, Path]:
    return output_dir / "predictions.jsonl", output_dir / "visuals", output_dir / "inference_info.json"


def collect_images(source_dir: Path, limit: int | None) -> list[Path]:
    images = sorted(path for path in source_dir.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)
    return images[:limit] if limit is not None else images


def prediction_record(image_path: Path, source_dir: Path, prediction: Any) -> dict[str, Any]:
    objects = []
    for item in prediction.object_prediction_list:
        objects.append(
            {
                "class_id": int(item.category.id or 0),
                "class_name": str(item.category.name),
                "confidence": float(item.score.value),
                "bbox_xyxy": [float(value) for value in item.bbox.to_xyxy()],
            }
        )
    return {
        "image": image_path.relative_to(source_dir).as_posix(),
        "predicted_objects": len(objects),
        "predictions": objects,
    }


def draw_predictions(image_path: Path, destination: Path, predictions: list[dict[str, Any]]) -> None:
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Could not decode image: {image_path}")
    height, width = image.shape[:2]
    for item in predictions:
        x1, y1, x2, y2 = [int(round(value)) for value in item["bbox_xyxy"]]
        x1 = max(0, min(width - 1, x1))
        x2 = max(0, min(width - 1, x2))
        y1 = max(0, min(height - 1, y1))
        y2 = max(0, min(height - 1, y2))
        color = PALETTE[item["class_id"] % len(PALETTE)]
        cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
        caption = f"{item['class_name']} {item['confidence']:.2f}"
        cv2.putText(image, caption, (x1, max(18, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(destination), image):
        raise OSError(f"Could not write visualization: {destination}")


def predict_image(image_path: Path, model: Any, args: argparse.Namespace) -> Any:
    return get_sliced_prediction(
        str(image_path),
        model,
        slice_height=args.slice_size,
        slice_width=args.slice_size,
        overlap_height_ratio=args.overlap,
        overlap_width_ratio=args.overlap,
        postprocess_type="GREEDYNMM",
        postprocess_match_metric="IOS",
        postprocess_match_threshold=0.5,
    )


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    model_path = resolve_path(args.model)
    source_dir = resolve_path(args.source)
    output_dir = resolve_path(args.output_dir)
    if not model_path.is_file():
        raise FileNotFoundError(f"Model checkpoint not found: {model_path}")
    if not source_dir.is_dir():
        raise NotADirectoryError(f"Image directory not found: {source_dir}")
    if args.slice_size <= 0:
        raise ValueError("--slice-size must be positive")
    if not 0.0 <= args.overlap < 1.0:
        raise ValueError("--overlap must be in [0, 1)")
    if not 0.0 <= args.confidence <= 1.0:
        raise ValueError("--confidence must be in [0, 1]")
    if args.limit is not None and args.limit <= 0:
        raise ValueError("--limit must be positive")

    predictions_path, visuals_dir, info_path = output_paths(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()) and not args.overwrite:
        raise FileExistsError(f"Output directory is not empty: {output_dir}; pass --overwrite to replace outputs")
    images = collect_images(source_dir, args.limit)
    if not images:
        raise FileNotFoundError(f"No supported images found under {source_dir}")

    detector = AutoDetectionModel.from_pretrained(
        model_type="ultralytics",
        model_path=str(model_path),
        confidence_threshold=args.confidence,
        device=normalize_device(args.device),
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    visuals_dir.mkdir(parents=True, exist_ok=True)
    successes = 0
    failures = []
    class_counts = Counter()
    confidence_values = []

    with predictions_path.open("w", encoding="utf-8") as prediction_stream:
        for index, image_path in enumerate(images, start=1):
            name = f"{index:06d}"
            try:
                result = predict_image(image_path, detector, args)
                record = prediction_record(image_path, source_dir, result)
                draw_predictions(image_path, visuals_dir / f"{name}.png", record["predictions"])
                prediction_stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                successes += 1
                for item in record["predictions"]:
                    class_counts[item["class_name"]] += 1
                    confidence_values.append(item["confidence"])
            except Exception as error:
                failures.append({"image": image_path.relative_to(source_dir).as_posix(), "error": str(error)})

    info = {
        "model": str(model_path),
        "source": str(source_dir),
        "slice_size": args.slice_size,
        "overlap_ratio": args.overlap,
        "confidence": args.confidence,
        "device": normalize_device(args.device),
        "total_images": len(images),
        "successful_images": successes,
        "failed_images": failures,
        "predicted_objects_by_class": dict(sorted(class_counts.items())),
        "mean_confidence": sum(confidence_values) / len(confidence_values) if confidence_values else None,
    }
    write_json(info_path, info)
    print(
        f"SAHI inference complete: {successes}/{len(images)} images, "
        f"{sum(class_counts.values())} detections, mean confidence "
        f"{info['mean_confidence'] if info['mean_confidence'] is not None else math.nan:.3f}"
    )
    print(f"Results: {output_dir}")


if __name__ == "__main__":
    main()
