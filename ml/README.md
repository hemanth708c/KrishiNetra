# KrishiNetra ML Pipeline

## Current Status

- **Dataset status**: No crop disease image dataset is currently present in `ml/data/` or any configured local path.
- **Training status**: No model weights have been trained or evaluated yet; no fabricated metrics or placeholder weights are included.
- **Optional ML dependencies**: `torch`, `torchvision`, and `pillow` are required only for offline model training, evaluation, and loading real PyTorch `.pt` weights. The FastAPI API starts cleanly without a GPU or weights and returns `503 Service Unavailable` for `/predict` until a verified model artifact is configured.

## Expected Local Dataset Directory Format

Place rights-audited, license-verified datasets outside Git under `ml/data/raw/<dataset_name>/`:

```text
ml/data/raw/<dataset_name>/
  tomato__healthy/
    img_001.jpg
  tomato__early_blight/
    img_002.jpg
  maize__northern_leaf_blight/
    img_003.jpg
```

Alternatively, two-level `<crop_code>/<disease_label>/*.jpg|png|webp` nesting is supported by `ml.training.dataset.inspect_dataset()`.

## Leakage-Safe Training & Held-Out Evaluation Workflow

1. Inspect dataset quality, corrupt files, SHA-256 duplicates, and class imbalance via `ml.training.dataset.inspect_dataset()`.
2. Generate reproducible stratified splits grouped by SHA-256 (`build_leakage_safe_splits()`) so exact duplicates never cross between `train`, `val`, and `test`.
3. Train transfer-learning classifier (`ml.training.train.train_model()`) with `mobilenet_v3_small`, `resnet18`, or `resnet50` (`ml/artifacts/model.pt` + `ml/artifacts/metadata.json`).
4. Evaluate strictly on the held-out `test` split (`ml.evaluation.evaluate.compute_evaluation_report()`) and write evaluation JSON under `ml/evaluation/` plus a filled model card under `ml/model_cards/`.
5. Configure the API runtime with `KRISHINETRA_MODEL_ARTIFACT_DIR=<path-to-artifacts>` (and optional `KRISHINETRA_MODEL_CONFIDENCE_THRESHOLD=0.70`).
