# AI training and SAHI experiments

## Training runs

The archived `new2` runs are grouped by class configuration and augmentation behavior:

| Weight folder pattern | Classes | Runs |
|---|---|---:|
| `ai/weights/yolo26s_{profile}` | smoke, fire | 10 |
| `ai/weights/yolo26s_cloud_{profile}` | smoke, fire, cloud | 10 |

Profiles cover the baseline, mosaic, mixup, HSV, rotation, translation, scale, horizontal flip, close mosaic, and image-size settings. Each run includes `best.pt`, `last.pt`, `results.csv`, the recorded `args.yaml`, validation curves, confusion matrices, and a small set of training previews.

The directory names follow the original run folders (`yolo26s_*`). The training configuration in `args.yaml` records `yolo26n.pt`; the original folder names are retained in each `experiment_manifest.json` as `source_folder`.

## Provenance and interpretation

The original run arguments record `/home/guest/fire_project/ai/data.yaml` and output folders under `/home/guest/fire_project/ai/runs/new`. Those locations are from the training machine and are not paths in this repository. The original data YAML and dataset split manifest were not transferred with the runs.

Validation metrics are summarized in `ai/reports/new2_detection_experiments.md`. Runs with different class counts or unrecorded dataset revisions must not be treated as a controlled model comparison. These experimental weights do not replace the model currently configured for the application.

## Reproducing training

Install the core AI requirements and pass a local Ultralytics dataset YAML:

```bash
python -m pip install -r ai/requirements.txt
python ai/train_detection_experiment.py \
  --data /path/to/data.yaml \
  --model yolo26n.pt \
  --profile rotation_5deg \
  --epochs 100 --imgsz 640
```

The run writes its resolved settings to `training_recipe.json`. The external dataset must provide compatible train/validation images, labels, and class names.

## SAHI inference

`ai/evaluate_sahi_images.py` runs sliced inference over an image directory and writes a `predictions.jsonl`, annotated preview frames, and `inference_info.json`. Install the optional dependency with `python -m pip install -r ai/requirements-sahi.txt`.

`ai/inference/compare_full_frame_and_sahi.py` compares full-frame and sliced inference on a video. The transferred results are under `ai/experiments/sahi`; each of the 20 runs contains all 120 prediction records and one preview image. Full rendered frame sets were omitted from Git because they add about 1.1 GB.

The archived SAHI predictions recorded one smoke box per source image and no fire or cloud boxes. These are inference records, not accuracy metrics. The 120 source images are external and were not added to this repository.
