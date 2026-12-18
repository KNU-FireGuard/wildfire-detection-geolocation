from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUNS_DIR = PROJECT_ROOT / "ai" / "weights"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "ai" / "reports"
METRIC_KEYS = (
    "metrics/precision(B)",
    "metrics/recall(B)",
    "metrics/mAP50(B)",
    "metrics/mAP50-95(B)",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a metrics report from archived YOLO experiment runs")
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def resolve_path(value: Path) -> Path:
    expanded = value.expanduser()
    return expanded.resolve() if expanded.is_absolute() else (PROJECT_ROOT / expanded).resolve()


def number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def collect_experiments(runs_dir: Path) -> list[dict[str, Any]]:
    records = []
    for manifest_path in sorted(runs_dir.rglob("experiment_manifest.json")):
        run_dir = manifest_path.parent
        results_path = run_dir / "results.csv"
        if not results_path.is_file():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        with results_path.open(newline="", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        scored = [
            (number(row.get(METRIC_KEYS[3])), index, row)
            for index, row in enumerate(rows)
            if number(row.get(METRIC_KEYS[3])) is not None
        ]
        if not scored:
            continue
        best_score, best_index, best_row = max(scored, key=lambda item: item[0])
        weights_dir = run_dir / "weights"
        records.append(
            {
                "experiment": manifest["experiment"],
                "model": manifest["model"],
                "classes": ", ".join(manifest.get("classes", [])),
                "variant": manifest["variant"],
                "epochs_logged": len(rows),
                "best_epoch": int(number(best_row.get("epoch")) or best_index),
                "best_precision": number(best_row.get(METRIC_KEYS[0])),
                "best_recall": number(best_row.get(METRIC_KEYS[1])),
                "best_map50": number(best_row.get(METRIC_KEYS[2])),
                "best_map50_95": best_score,
                "best_weight_present": (weights_dir / "best.pt").is_file(),
                "last_weight_present": (weights_dir / "last.pt").is_file(),
                "recorded_data_path": manifest.get("recorded_data_path", ""),
                "artifact_dir": run_dir.relative_to(PROJECT_ROOT).as_posix(),
            }
        )
    return sorted(records, key=lambda item: (item["model"], item["experiment"]))


def write_report(output_dir: Path, records: list[dict[str, Any]], overwrite: bool) -> tuple[Path, Path]:
    if not records:
        raise RuntimeError("No archived experiment contains a manifest and results.csv")
    csv_path = output_dir / "new2_detection_experiments.csv"
    markdown_path = output_dir / "new2_detection_experiments.md"
    if not overwrite and (csv_path.exists() or markdown_path.exists()):
        raise FileExistsError(f"Report already exists under {output_dir}; pass --overwrite")
    output_dir.mkdir(parents=True, exist_ok=True)
    fields = list(records[0])
    with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

    lines = [
        "# YOLO26 augmentation experiment results",
        "",
        f"Archived runs summarized from `results.csv`: **{len(records)}**",
        "",
        "Scores are the validation metrics from the epoch with the highest mAP50–95 in each run. They are not an independent test-set comparison.",
        "",
        "| Model | Classes | Experiment | Variant | Epochs | Best epoch | Precision | Recall | mAP50 | mAP50–95 | Weights |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for record in records:
        pct = lambda key: "—" if record[key] is None else f"{100 * record[key]:.2f}%"
        weight_status = "best + last" if record["best_weight_present"] and record["last_weight_present"] else "check files"
        lines.append(
            f"| {record['model']} | {record['classes']} | `{record['experiment']}` | {record['variant']} | {record['epochs_logged']} | "
            f"{record['best_epoch']} | {pct('best_precision')} | {pct('best_recall')} | {pct('best_map50')} | "
            f"{pct('best_map50_95')} | {weight_status} |"
        )
    lines.extend(
        [
            "",
            "## Provenance",
            "",
            "The archived run arguments recorded `/home/guest/fire_project/ai/data.yaml`. That file and its dataset split manifest were not included with the transferred runs, so the original dataset revision cannot be independently reconstructed from these artifacts.",
            "",
        ]
    )
    markdown_path.write_text("\n".join(lines), encoding="utf-8")
    return csv_path, markdown_path


def main() -> None:
    args = parse_args()
    runs_dir = resolve_path(args.runs_dir)
    output_dir = resolve_path(args.output_dir)
    if not runs_dir.is_dir():
        raise NotADirectoryError(f"Experiment archive not found: {runs_dir}")
    csv_path, markdown_path = write_report(output_dir, collect_experiments(runs_dir), args.overwrite)
    print(f"CSV: {csv_path}")
    print(f"Markdown: {markdown_path}")


if __name__ == "__main__":
    main()
