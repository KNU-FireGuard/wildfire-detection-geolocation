# YOLO26 augmentation experiment results

Archived runs summarized from `results.csv`: **20**

Scores are the validation metrics from the epoch with the highest mAP50–95 in each run. They are not an independent test-set comparison.

| Model | Classes | Experiment | Variant | Epochs | Best epoch | Precision | Recall | mAP50 | mAP50–95 | Weights |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---|
| YOLO26n | smoke, fire | `exp01_baseline` | baseline | 47 | 32 | 52.77% | 49.05% | 47.66% | 25.85% | best + last |
| YOLO26n | smoke, fire, cloud | `exp01_baseline` | baseline | 100 | 83 | 92.72% | 94.06% | 93.90% | 90.94% | best + last |
| YOLO26n | smoke, fire, cloud | `exp02_mosaic_off` | mosaic-disabled | 100 | 99 | 92.56% | 94.28% | 94.18% | 90.79% | best + last |
| YOLO26n | smoke, fire | `exp02_mosaic_off` | mosaic-disabled | 36 | 21 | 51.75% | 46.80% | 47.70% | 25.89% | best + last |
| YOLO26n | smoke, fire, cloud | `exp03_mixup_010` | mixup-010 | 100 | 84 | 93.83% | 92.61% | 93.81% | 89.99% | best + last |
| YOLO26n | smoke, fire | `exp03_mixup_010` | mixup-010 | 43 | 28 | 55.41% | 49.05% | 50.01% | 26.94% | best + last |
| YOLO26n | smoke, fire, cloud | `exp04_hsv_change` | hsv-adjusted | 100 | 82 | 92.01% | 94.44% | 94.15% | 91.05% | best + last |
| YOLO26n | smoke, fire | `exp04_hsv_change` | hsv-adjusted | 50 | 35 | 54.04% | 49.00% | 48.17% | 26.41% | best + last |
| YOLO26n | smoke, fire, cloud | `exp05_rotation_5deg` | rotation-5deg | 100 | 88 | 95.17% | 91.26% | 93.57% | 90.54% | best + last |
| YOLO26n | smoke, fire | `exp05_rotation_5deg` | rotation-5deg | 50 | 41 | 52.12% | 52.21% | 48.93% | 26.44% | best + last |
| YOLO26n | smoke, fire, cloud | `exp06_translate_015` | translation-015 | 100 | 88 | 92.66% | 94.19% | 93.87% | 90.83% | best + last |
| YOLO26n | smoke, fire | `exp06_translate_015` | translation-015 | 44 | 29 | 53.76% | 48.18% | 48.90% | 26.44% | best + last |
| YOLO26n | smoke, fire, cloud | `exp07_scale_070` | scale-070 | 100 | 89 | 94.84% | 91.76% | 93.91% | 90.23% | best + last |
| YOLO26n | smoke, fire | `exp07_scale_070` | scale-070 | 50 | 35 | 55.53% | 49.33% | 49.74% | 27.04% | best + last |
| YOLO26n | smoke, fire, cloud | `exp08_horizontal_flip_off` | horizontal-flip-disabled | 100 | 81 | 92.76% | 92.72% | 93.77% | 91.37% | best + last |
| YOLO26n | smoke, fire | `exp08_horizontal_flip_off` | horizontal-flip-disabled | 50 | 49 | 52.27% | 49.58% | 46.17% | 25.54% | best + last |
| YOLO26n | smoke, fire | `exp09_close_mosaic_15` | close-mosaic-15 | 50 | 37 | 54.72% | 47.09% | 47.04% | 25.87% | best + last |
| YOLO26n | smoke, fire, cloud | `exp09_close_mosaic_15` | close-mosaic-15 | 100 | 82 | 93.46% | 93.70% | 94.03% | 90.91% | best + last |
| YOLO26n | smoke, fire, cloud | `exp10_imgsz_960` | resolution-960 | 100 | 89 | 94.16% | 92.61% | 93.87% | 91.00% | best + last |
| YOLO26n | smoke, fire | `exp10_imgsz_960` | resolution-960 | 50 | 48 | 54.04% | 49.72% | 46.69% | 25.42% | best + last |

## Provenance

The archived run arguments recorded `/home/guest/fire_project/ai/data.yaml`. That file and its dataset split manifest were not included with the transferred runs, so the original dataset revision cannot be independently reconstructed from these artifacts.
