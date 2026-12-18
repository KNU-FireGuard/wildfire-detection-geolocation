# SAHI inference archive

The folder contains prediction JSONL files and one visual preview for each cloud-model and slice-size combination.

Input images are not stored in Git. For the archived run, place the 120 `청성2` frames under `data/working/dataset/청성2/images` or pass another image directory to the evaluator.

Run sliced inference with:

```bash
python ai/evaluate_sahi_images.py \
  --model ai/weights/yolo26s_cloud_baseline/weights/best.pt \
  --source data/working/dataset/청성2/images \
  --output-dir ai/experiments/sahi/reproduced/baseline-slice640 \
  --slice-size 640 --overlap 0.2 --confidence 0.25
```

The saved counts are inference outputs and do not measure accuracy. The archived validation frames produced smoke detections only; no fire or cloud boxes were recorded.
