from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = PROJECT_ROOT / "ai" / "config" / "augmentation_study_profiles.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ai" / "experiments"


def parse_args() -> argparse.Namespace:
    profiles = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description="Train a YOLO detection model with a named augmentation profile")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--model", default="yolo26n.pt")
    parser.add_argument("--profile", choices=tuple(profiles), default="baseline")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=-1)
    parser.add_argument("--device", default=None)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--patience", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--name", default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def resolve_path(value: Path) -> Path:
    expanded = value.expanduser()
    return expanded.resolve() if expanded.is_absolute() else (PROJECT_ROOT / expanded).resolve()


def resolve_model(value: str) -> str:
    candidate = Path(value).expanduser()
    if candidate.is_absolute():
        if not candidate.is_file():
            raise FileNotFoundError(f"Model checkpoint not found: {candidate}")
        return str(candidate.resolve())
    project_candidate = PROJECT_ROOT / candidate
    if project_candidate.is_file():
        return str(project_candidate.resolve())
    if "/" in value or "\\" in value:
        raise FileNotFoundError(f"Model checkpoint not found: {project_candidate}")
    return value


def build_recipe(args: argparse.Namespace, profile: dict[str, Any], data_path: Path, model_path: str, run_name: str) -> dict[str, Any]:
    return {
        "model": model_path,
        "data": str(data_path),
        "profile": args.profile,
        "augmentation": profile,
        "epochs": args.epochs,
        # 프로필이 정한 값(예: resolution_960)이 있으면 실제 학습에 쓴 그 값을 기록
        "imgsz": profile.get("imgsz", args.imgsz),
        "batch": args.batch,
        "device": args.device,
        "workers": args.workers,
        "patience": args.patience,
        "seed": args.seed,
        "run_name": run_name,
    }


def train_options(args: argparse.Namespace, profile: dict[str, Any], data_path: Path, output_dir: Path, run_name: str) -> dict[str, Any]:
    """model.train() 인자: 프로필 값(예: resolution_960의 imgsz)이 명령행 기본값보다 우선하고 한 번만 전달"""
    options = {
        "data": str(data_path),
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "device": args.device,
        "workers": args.workers,
        "patience": args.patience,
        "seed": args.seed,
        "deterministic": True,
        "pretrained": True,
        "optimizer": "auto",
        "amp": True,
        "cache": False,
        "val": True,
        "plots": True,
        "save": True,
        "save_period": 10,
        "project": str(output_dir),
        "name": run_name,
        "exist_ok": False,
    }
    return {**options, **profile}


def main() -> None:
    args = parse_args()
    data_path = resolve_path(args.data)
    output_dir = resolve_path(args.output_dir)
    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_path}")
    profiles = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    augmentation = profiles[args.profile]
    model_path = resolve_model(args.model)
    run_name = args.name or f"{Path(args.model).stem}_{args.profile}_{datetime.now():%Y%m%d_%H%M%S}"
    recipe = build_recipe(args, augmentation, data_path, model_path, run_name)
    print(json.dumps(recipe, ensure_ascii=False, indent=2))

    from ultralytics import YOLO  # 학습할 때만 필요, 인자 구성은 YOLO 없이 테스트

    model = YOLO(model_path)
    model.train(**train_options(args, augmentation, data_path, output_dir, run_name))

    trainer = getattr(model, "trainer", None)
    run_dir = Path(getattr(trainer, "save_dir", output_dir / run_name)).resolve()
    (run_dir / "training_recipe.json").write_text(
        json.dumps(recipe, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Training artifacts: {run_dir}")


if __name__ == "__main__":
    main()
