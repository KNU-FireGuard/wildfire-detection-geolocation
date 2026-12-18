# SAHI image inference archive

Twenty model and slice-size combinations were run over the same 120 CCTV frames. Each combination completed all 120 predictions with no recorded failures.

The archived predictions contain one smoke detection per image on average and no fire or cloud detections. This is an inference record, not an accuracy score: the source frames and matching ground-truth labels are not included here.

Full rendered frame sets were omitted to keep the repository manageable. Each run keeps the complete prediction JSONL and one preview image; `ai/evaluate_sahi_images.py` regenerates full visual output.

The recorded Linux guest paths were normalized to project-relative paths in these manifests. The source image files remain external and should be placed under `data/working/dataset/청성2/images` to reproduce the run.

See `new2_sahi_inference_summary.csv` for per-run counts and confidence.
