"""Held-out test evaluation metrics, confusion matrix, and calibration analysis."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ClassMetrics:
    class_label: str
    support: int
    precision: float
    recall: float
    f1_score: float


@dataclass(frozen=True)
class CalibrationBin:
    bin_lower: float
    bin_upper: float
    count: int
    avg_confidence: float | None
    empirical_accuracy: float | None


@dataclass(frozen=True)
class EvaluationReport:
    model_name: str
    model_version: str
    total_samples: int
    accuracy: float
    macro_precision: float
    macro_recall: float
    macro_f1: float
    weighted_precision: float
    weighted_recall: float
    weighted_f1: float
    expected_calibration_error: float
    class_labels: list[str]
    class_distribution: dict[str, int]
    confusion_matrix: list[list[int]]
    per_class: list[ClassMetrics]
    calibration_bins: list[CalibrationBin]


def compute_evaluation_report(
    *,
    model_name: str,
    model_version: str,
    class_labels: list[str],
    y_true: list[int],
    y_pred: list[int],
    y_conf: list[float],
    num_calibration_bins: int = 10,
) -> EvaluationReport:
    """Compute held-out classification, imbalance-aware, and ECE calibration metrics."""
    if not class_labels:
        raise ValueError("class_labels must not be empty.")
    if not (len(y_true) == len(y_pred) == len(y_conf)) or not y_true:
        raise ValueError("y_true, y_pred, and y_conf must be equal-length and non-empty.")

    n_classes = len(class_labels)
    matrix = [[0 for _ in range(n_classes)] for _ in range(n_classes)]
    correct_total = 0

    for truth, pred in zip(y_true, y_pred, strict=True):
        if not (0 <= truth < n_classes) or not (0 <= pred < n_classes):
            raise ValueError("Class index out of bounds.")
        matrix[truth][pred] += 1
        if truth == pred:
            correct_total += 1

    total = len(y_true)
    accuracy = correct_total / total
    per_class: list[ClassMetrics] = []
    distribution: dict[str, int] = {}

    for idx, label in enumerate(class_labels):
        tp = matrix[idx][idx]
        fp = sum(matrix[r][idx] for r in range(n_classes) if r != idx)
        fn = sum(matrix[idx][c] for c in range(n_classes) if c != idx)
        support = sum(matrix[idx])
        distribution[label] = support

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        per_class.append(
            ClassMetrics(
                class_label=label,
                support=support,
                precision=round(precision, 4),
                recall=round(recall, 4),
                f1_score=round(f1, 4),
            )
        )

    macro_p = sum(c.precision for c in per_class) / n_classes
    macro_r = sum(c.recall for c in per_class) / n_classes
    macro_f1 = sum(c.f1_score for c in per_class) / n_classes

    weighted_p = sum(c.precision * c.support for c in per_class) / total
    weighted_r = sum(c.recall * c.support for c in per_class) / total
    weighted_f1 = sum(c.f1_score * c.support for c in per_class) / total

    bins: list[CalibrationBin] = []
    ece = 0.0
    for b in range(num_calibration_bins):
        low = b / num_calibration_bins
        high = (b + 1) / num_calibration_bins
        indices = [
            i
            for i, conf in enumerate(y_conf)
            if (low <= conf < high) or (b == num_calibration_bins - 1 and conf == 1.0)
        ]
        if not indices:
            bins.append(
                CalibrationBin(
                    bin_lower=round(low, 2),
                    bin_upper=round(high, 2),
                    count=0,
                    avg_confidence=None,
                    empirical_accuracy=None,
                )
            )
            continue
        avg_conf = sum(y_conf[i] for i in indices) / len(indices)
        emp_acc = sum(1 for i in indices if y_true[i] == y_pred[i]) / len(indices)
        ece += (len(indices) / total) * abs(emp_acc - avg_conf)
        bins.append(
            CalibrationBin(
                bin_lower=round(low, 2),
                bin_upper=round(high, 2),
                count=len(indices),
                avg_confidence=round(avg_conf, 4),
                empirical_accuracy=round(emp_acc, 4),
            )
        )

    return EvaluationReport(
        model_name=model_name,
        model_version=model_version,
        total_samples=total,
        accuracy=round(accuracy, 4),
        macro_precision=round(macro_p, 4),
        macro_recall=round(macro_r, 4),
        macro_f1=round(macro_f1, 4),
        weighted_precision=round(weighted_p, 4),
        weighted_recall=round(weighted_r, 4),
        weighted_f1=round(weighted_f1, 4),
        expected_calibration_error=round(ece, 4),
        class_labels=list(class_labels),
        class_distribution=distribution,
        confusion_matrix=matrix,
        per_class=per_class,
        calibration_bins=bins,
    )


def save_evaluation_report(report: EvaluationReport, output_path: Path) -> None:
    """Write held-out evaluation metrics to JSON under ml/evaluation/."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")


@dataclass(frozen=True)
class LatencyMetrics:
    """Model artifact size and P50/P95 inference latency metrics."""

    device: str
    model_size_mb: float | None
    warmup_runs: int
    timed_runs: int
    p50_ms: float
    p95_ms: float


def measure_inference_latency(
    model: Any,
    *,
    device: str,
    image_size: int = 224,
    warmup_runs: int = 5,
    timed_runs: int = 30,
    weights_path: Path | None = None,
) -> LatencyMetrics:
    """Measure single-image P50 and P95 inference latency on CPU or CUDA."""
    import torch

    model = model.to(device).eval()
    sample = torch.randn(1, 3, image_size, image_size, device=device)

    with torch.inference_mode():
        for _ in range(warmup_runs):
            _ = model(sample)
        if device.startswith("cuda"):
            torch.cuda.synchronize()

        timings_ms: list[float] = []
        for _ in range(timed_runs):
            start = time.perf_counter()
            _ = model(sample)
            if device.startswith("cuda"):
                torch.cuda.synchronize()
            timings_ms.append((time.perf_counter() - start) * 1000.0)

    timings_ms.sort()
    p50_idx = min(len(timings_ms) - 1, int(0.50 * (len(timings_ms) - 1)))
    p95_idx = min(len(timings_ms) - 1, int(0.95 * (len(timings_ms) - 1)))
    size_mb = (
        round(weights_path.stat().st_size / (1024 * 1024), 3)
        if weights_path is not None and weights_path.is_file()
        else None
    )
    return LatencyMetrics(
        device=device,
        model_size_mb=size_mb,
        warmup_runs=warmup_runs,
        timed_runs=timed_runs,
        p50_ms=round(timings_ms[p50_idx], 3),
        p95_ms=round(timings_ms[p95_idx], 3),
    )
