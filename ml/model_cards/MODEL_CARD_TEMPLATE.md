# Model Card Template — KrishiNetra Crop Disease Classifier

> **Status**: Template only. No model has been trained yet because no dataset is present in `ml/data/`. Do not populate metrics without an executed held-out test run.

## Model Details
- **Model Name**: `[TBD]`
- **Model Version**: `[TBD]`
- **Architecture**: `mobilenet_v3_small` / `resnet18` / `resnet50` (PyTorch transfer learning)
- **Task**: `disease`

## Dataset Provenance & Splits
- **Dataset Name & License**: `[TBD — verify rights before use]`
- **Supported Crop & Disease Classes**: `[TBD]`
- **Split Methodology**: Stratified train / validation / held-out test split grouped by SHA-256 content hash with fixed random seed.

## Training Configuration
- **Image Size**: `224 x 224` (RGB, ImageNet normalization)
- **Batch Size / LR / Epochs / Seed**: `[TBD]`

## Held-Out Test Evaluation Results
- **Accuracy / Macro F1 / Weighted F1**: `[Not evaluated — no dataset]`
- **Expected Calibration Error (ECE)**: `[Not evaluated]`
- **Evaluation Artifact**: `ml/evaluation/<version>_eval.json`

## Intended Use, Out-of-Scope & Limitations
- **Intended Use**: Preliminary AI screening support for farmers using uploaded leaf/crop photographs.
- **Out-of-Scope**: Not a substitute for laboratory diagnostics or agronomist inspection; does not prescribe chemical pesticide dosages; does not assess disease severity unless a separately validated severity model is deployed.
- **Known Limitations**: Softmax confidence is uncalibrated unless verified on held-out calibration bins; predictions below the configured threshold return an `uncertain` outcome.
