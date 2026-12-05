"""Unit tests for Phase 6 ML dataset, preprocessing, evaluation, and inference logic."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import pytest
from ml.evaluation.evaluate import compute_evaluation_report, save_evaluation_report
from ml.training.dataset import (
    build_leakage_safe_splits,
    inspect_dataset,
    save_split_manifest,
)
from ml.training.model import (
    ModelArtifactMetadata,
    ModelMetadataError,
    build_classification_model,
    load_metadata_file,
)

from krishinetra_api.core.config import ModelInferenceSettings
from krishinetra_api.services.inference import (
    IncompatibleModelMetadataError,
    UnsupportedCropForModelError,
    UnsupportedTaskForModelError,
    build_inference_output,
    load_classifier_from_settings,
)
from krishinetra_api.services.preprocessing import (
    ImagePreprocessingError,
    preprocess_image_bytes,
)
from krishinetra_api.services.recommendations import PRELIMINARY_DISCLAIMER, get_recommendations
from krishinetra_api.services.severity import UnavailableSeverityAssessor


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _make_png(
    *,
    width: int = 4,
    height: int = 4,
    color_type: int = 2,
    filter_type: int = 0,
    seed_byte: int = 40,
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    bpp_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    bpp = bpp_map[color_type]
    stride = width * bpp

    rows: list[bytes] = []
    prev_raw = bytearray(stride)
    for y in range(height):
        raw_row = bytearray(stride)
        for i in range(stride):
            raw_row[i] = (seed_byte + y * 13 + i * 7) & 0xFF
        filtered = bytearray(stride)
        for i in range(stride):
            left = raw_row[i - bpp] if i >= bpp else 0
            up = prev_raw[i]
            up_left = prev_raw[i - bpp] if i >= bpp else 0
            if filter_type == 0:
                pred = 0
            elif filter_type == 1:
                pred = left
            elif filter_type == 2:
                pred = up
            elif filter_type == 3:
                pred = (left + up) >> 1
            elif filter_type == 4:
                p = left + up - up_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                pred = left if (pa <= pb and pa <= pc) else (up if pb <= pc else up_left)
            else:
                raise ValueError(f"Unsupported filter_type {filter_type}")
            filtered[i] = (raw_row[i] - pred) & 0xFF
        rows.append(bytes([filter_type]) + bytes(filtered))
        prev_raw = raw_row

    chunks = [_png_chunk(b"IHDR", ihdr)]
    if color_type == 3:
        palette = b"".join(bytes((idx, (idx * 2) & 0xFF, (idx * 3) & 0xFF)) for idx in range(256))
        chunks.append(_png_chunk(b"PLTE", palette))
    chunks.append(_png_chunk(b"IDAT", zlib.compress(b"".join(rows))))
    chunks.append(_png_chunk(b"IEND", b""))
    return b"\x89PNG\r\n\x1a\n" + b"".join(chunks)


def _sample_metadata(
    *,
    confidence_threshold: float = 0.70,
    calibration_evaluated: bool = False,
) -> ModelArtifactMetadata:
    return ModelArtifactMetadata(
        model_name="krishinetra-disease-classifier",
        model_version="0.1.0",
        architecture="mobilenet_v3_small",
        task="disease",
        image_size=224,
        normalization_mean=(0.485, 0.456, 0.406),
        normalization_std=(0.229, 0.224, 0.225),
        supported_crops=("tomato", "maize"),
        class_labels=("tomato__early_blight", "tomato__healthy", "maize__healthy"),
        class_to_crop={
            "tomato__early_blight": "tomato",
            "tomato__healthy": "tomato",
            "maize__healthy": "maize",
        },
        class_to_disease={
            "tomato__early_blight": "early_blight",
            "tomato__healthy": "healthy",
            "maize__healthy": "healthy",
        },
        confidence_threshold=confidence_threshold,
        calibration_evaluated=calibration_evaluated,
        created_at="2026-01-01T00:00:00+00:00",
    )


@pytest.mark.parametrize("color_type", [0, 2, 3, 4, 6])
@pytest.mark.parametrize("filter_type", [0, 1, 2, 3, 4])
def test_preprocess_valid_png_variants_is_deterministic(color_type: int, filter_type: int) -> None:
    png = _make_png(width=6, height=5, color_type=color_type, filter_type=filter_type)
    first = preprocess_image_bytes(png, image_size=224)
    second = preprocess_image_bytes(png, image_size=224)

    assert first.shape == (1, 3, 224, 224)
    assert first.dtype == "float32"
    assert first.original_width == 6
    assert first.original_height == 5
    assert first.content_type == "image/png"
    assert len(first.channels_first_data) == 1 * 3 * 224 * 224
    assert first.channels_first_data == second.channels_first_data


def test_preprocess_rejects_corrupt_unsupported_and_invalid_parameters() -> None:
    with pytest.raises(ImagePreprocessingError):
        preprocess_image_bytes(b"%PDF-1.7\nnot an image")
    with pytest.raises(ImagePreprocessingError):
        preprocess_image_bytes(b"\x89PNG\r\n\x1a\ncorrupted-payload")

    valid_png = _make_png(width=4, height=4)
    with pytest.raises(ValueError, match="image_size"):
        preprocess_image_bytes(valid_png, image_size=16)
    with pytest.raises(ValueError, match="mean and std"):
        preprocess_image_bytes(valid_png, std=(0.2, 0.0, 0.2))


def test_dataset_inspection_deduplication_and_leakage_safe_splitting(tmp_path: Path) -> None:
    root = tmp_path / "raw"
    tomato_healthy = root / "tomato__healthy"
    tomato_blight = root / "tomato" / "early_blight"
    tomato_healthy.mkdir(parents=True)
    tomato_blight.mkdir(parents=True)

    # Create 4 unique healthy samples + 1 exact duplicate to verify zero cross-split leakage.
    for idx in range(4):
        (tomato_healthy / f"h_{idx}.png").write_bytes(_make_png(seed_byte=10 + idx))
    (tomato_healthy / "h_0_duplicate.png").write_bytes(_make_png(seed_byte=10))

    # Create 20 blight samples so raw class imbalance_ratio = 20 / 5 = 4.0.
    for idx in range(20):
        (tomato_blight / f"b_{idx}.png").write_bytes(_make_png(seed_byte=60 + idx))

    # Add one corrupt file and one unsupported nesting file.
    (tomato_healthy / "bad.png").write_bytes(b"\x89PNG\r\n\x1a\nbad")
    (root / "stray.png").write_bytes(_make_png(seed_byte=99))

    samples, report = inspect_dataset(root, imbalance_threshold=4.0)
    assert report.total_files_scanned == 27
    assert report.valid_samples == 25
    assert len(report.corrupt_files) == 2
    assert report.duplicate_groups == 1
    assert report.duplicate_files_extra == 1
    assert report.class_counts == {"tomato__early_blight": 20, "tomato__healthy": 5}
    assert report.imbalance_ratio == 4.0
    assert report.severe_imbalance is True

    split_a = build_leakage_safe_splits(samples, seed=123, deduplicate=True)
    split_b = build_leakage_safe_splits(samples, seed=123, deduplicate=True)
    assert [s.relative_path for s in split_a.train] == [s.relative_path for s in split_b.train]
    assert [s.relative_path for s in split_a.val] == [s.relative_path for s in split_b.val]
    assert [s.relative_path for s in split_a.test] == [s.relative_path for s in split_b.test]

    train_hashes = {s.content_sha256 for s in split_a.train}
    val_hashes = {s.content_sha256 for s in split_a.val}
    test_hashes = {s.content_sha256 for s in split_a.test}
    assert train_hashes.isdisjoint(val_hashes)
    assert train_hashes.isdisjoint(test_hashes)
    assert val_hashes.isdisjoint(test_hashes)
    assert len(split_a.train) + len(split_a.val) + len(split_a.test) == 24

    # Even with deduplicate=False, identical hashes stay in the same split.
    grouped_split = build_leakage_safe_splits(samples, seed=123, deduplicate=False)
    g_train = {s.content_sha256 for s in grouped_split.train}
    g_val = {s.content_sha256 for s in grouped_split.val}
    g_test = {s.content_sha256 for s in grouped_split.test}
    assert g_train.isdisjoint(g_val)
    assert g_train.isdisjoint(g_test)
    assert g_val.isdisjoint(g_test)
    assert len(grouped_split.train) + len(grouped_split.val) + len(grouped_split.test) == 25

    manifest_path = tmp_path / "splits" / "split.json"
    save_split_manifest(split_a, manifest_path)
    saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert saved["seed"] == 123
    assert saved["counts"] == {
        "train": len(split_a.train),
        "val": len(split_a.val),
        "test": len(split_a.test),
    }


def test_evaluation_metrics_confusion_matrix_and_ece(tmp_path: Path) -> None:
    report = compute_evaluation_report(
        model_name="krishinetra-disease-classifier",
        model_version="0.1.0",
        class_labels=["healthy", "early_blight"],
        y_true=[0, 0, 1, 1],
        y_pred=[0, 1, 1, 1],
        y_conf=[0.90, 0.80, 0.95, 0.85],
        num_calibration_bins=5,
    )
    assert report.total_samples == 4
    assert report.accuracy == 0.75
    assert report.confusion_matrix == [[1, 1], [0, 2]]
    assert report.class_distribution == {"healthy": 2, "early_blight": 2}
    assert report.per_class[0].precision == 1.0
    assert report.per_class[0].recall == 0.5
    assert report.per_class[1].precision == 0.6667
    assert report.per_class[1].recall == 1.0
    assert 0.0 <= report.expected_calibration_error <= 1.0
    assert len(report.calibration_bins) == 5

    out_path = tmp_path / "eval.json"
    save_evaluation_report(report, out_path)
    loaded = json.loads(out_path.read_text(encoding="utf-8"))
    assert loaded["accuracy"] == 0.75
    assert loaded["confusion_matrix"] == [[1, 1], [0, 2]]


def test_model_metadata_validation_and_safe_unavailable_loader(tmp_path: Path) -> None:
    meta = _sample_metadata()
    meta_path = tmp_path / "metadata.json"
    meta_path.write_text(meta.to_json(), encoding="utf-8")
    loaded = load_metadata_file(meta_path)
    assert loaded == meta

    bad_payload = json.loads(meta.to_json())
    bad_payload["architecture"] = "unknown_net"
    with pytest.raises(ModelMetadataError, match="Unsupported architecture"):
        ModelArtifactMetadata.from_dict(bad_payload)

    missing_mapping = json.loads(meta.to_json())
    missing_mapping["class_to_disease"].pop("maize__healthy")
    with pytest.raises(ModelMetadataError, match="cover all class_labels"):
        ModelArtifactMetadata.from_dict(missing_mapping)

    # Unconfigured or missing weight artifacts return None cleanly without crashing API startup.
    assert load_classifier_from_settings(ModelInferenceSettings(artifact_dir=None)) is None
    assert load_classifier_from_settings(ModelInferenceSettings(artifact_dir=tmp_path)) is None


def test_inference_output_crop_task_validation_and_uncertainty_threshold() -> None:
    meta = _sample_metadata(calibration_evaluated=False)

    confident = build_inference_output(
        metadata=meta,
        probabilities=[0.88, 0.08, 0.04],
        crop_code="tomato",
        submission_type="disease",
        confidence_threshold=0.70,
    )
    assert confident.predicted_class == "tomato__early_blight"
    assert confident.disease_name == "early_blight"
    assert confident.is_uncertain is False
    assert confident.is_calibrated is False
    assert confident.confidence == 0.88
    assert confident.ranked_probabilities[0].class_label == "tomato__early_blight"

    uncertain = build_inference_output(
        metadata=meta,
        probabilities=[0.52, 0.30, 0.18],
        crop_code="tomato",
        submission_type="disease",
        confidence_threshold=0.70,
    )
    assert uncertain.predicted_class == "uncertain"
    assert uncertain.disease_name is None
    assert uncertain.top_candidate_class == "tomato__early_blight"
    assert uncertain.is_uncertain is True
    assert uncertain.confidence == 0.52

    with pytest.raises(UnsupportedCropForModelError):
        build_inference_output(
            metadata=meta,
            probabilities=[0.88, 0.08, 0.04],
            crop_code="banana",
            submission_type="disease",
            confidence_threshold=0.70,
        )

    with pytest.raises(UnsupportedTaskForModelError):
        build_inference_output(
            metadata=meta,
            probabilities=[0.88, 0.08, 0.04],
            crop_code="tomato",
            submission_type="pest",
            confidence_threshold=0.70,
        )

    with pytest.raises(IncompatibleModelMetadataError):
        build_inference_output(
            metadata=meta,
            probabilities=[0.5, 0.5],
            crop_code="tomato",
            submission_type="disease",
            confidence_threshold=0.70,
        )


def test_inference_detects_crop_mismatch_pest_and_healthy_automatically() -> None:
    meta = ModelArtifactMetadata(
        model_name="krishinetra-resnet50",
        model_version="1.0.0",
        architecture="resnet50",
        task="disease",
        image_size=224,
        normalization_mean=(0.485, 0.456, 0.406),
        normalization_std=(0.229, 0.224, 0.225),
        supported_crops=("tomato", "apple"),
        class_labels=(
            "tomato__healthy",
            "tomato__spider_mites_two_spotted_spider_mite",
            "apple__apple_scab",
        ),
        class_to_crop={
            "tomato__healthy": "tomato",
            "tomato__spider_mites_two_spotted_spider_mite": "tomato",
            "apple__apple_scab": "apple",
        },
        class_to_disease={
            "tomato__healthy": "healthy",
            "tomato__spider_mites_two_spotted_spider_mite": "spider_mites_two_spotted_spider_mite",
            "apple__apple_scab": "apple_scab",
        },
        confidence_threshold=0.70,
        calibration_evaluated=True,
        created_at="2026-12-05T00:00:00+00:00",
    )

    healthy = build_inference_output(
        metadata=meta,
        probabilities=[0.94, 0.04, 0.02],
        crop_code="tomato",
        submission_type="disease",
        confidence_threshold=0.70,
    )
    assert healthy.predicted_class == "tomato__healthy"
    assert healthy.detected_condition_kind == "healthy"
    assert healthy.crop_mismatch is False

    pest = build_inference_output(
        metadata=meta,
        probabilities=[0.04, 0.91, 0.05],
        crop_code="tomato",
        submission_type="disease",
        confidence_threshold=0.70,
    )
    assert pest.predicted_class == "tomato__spider_mites_two_spotted_spider_mite"
    assert pest.detected_condition_kind == "pest"
    assert pest.crop_mismatch is False

    mismatch = build_inference_output(
        metadata=meta,
        probabilities=[0.02, 0.03, 0.95],
        crop_code="tomato",
        submission_type="disease",
        confidence_threshold=0.70,
    )
    assert mismatch.predicted_class == "crop_mismatch"
    assert mismatch.disease_name is None
    assert mismatch.detected_crop_code == "apple"
    assert mismatch.crop_mismatch is True
    assert mismatch.top_candidate_class == "apple__apple_scab"


def test_recommendations_and_unavailable_severity_remain_honest() -> None:
    curated = get_recommendations(
        crop_code="tomato",
        predicted_disease="early_blight",
        is_uncertain=False,
    )
    assert curated.available is True
    assert curated.guidance_level == "curated"
    assert curated.disclaimer == PRELIMINARY_DISCLAIMER
    joined = " ".join(
        [
            curated.summary,
            *curated.preventive_practices,
            *curated.crop_management,
            *curated.monitoring,
            curated.expert_consultation,
        ]
    ).lower()
    for banned_term in ("ml/l", "kg/ha", "spray schedule", "mancozeb", "carbendazim"):
        assert banned_term not in joined

    uncertain = get_recommendations(
        crop_code="tomato",
        predicted_disease=None,
        is_uncertain=True,
    )
    assert uncertain.available is False
    assert uncertain.guidance_level == "general_precautionary"

    unknown_disease = get_recommendations(
        crop_code="tomato",
        predicted_disease="unmapped_syndrome",
        is_uncertain=False,
    )
    assert unknown_disease.available is False
    assert unknown_disease.guidance_level == "general_precautionary"

    from ml.training.class_mapping import KAGGLE_38_CLASS_MAPPING

    for entry in KAGGLE_38_CLASS_MAPPING.values():
        rec = get_recommendations(
            crop_code=entry.crop_code,
            predicted_disease=entry.disease_label,
            is_uncertain=False,
        )
        assert rec.available is True, f"Missing curated KB for {entry.class_label}"
        assert rec.guidance_level == "curated"
        rec_text = " ".join(
            [
                rec.summary,
                *rec.preventive_practices,
                *rec.crop_management,
                *rec.monitoring,
                rec.expert_consultation,
            ]
        ).lower()
        for banned_term in ("ml/l", "kg/ha", "spray schedule", "mancozeb", "carbendazim"):
            assert banned_term not in rec_text
        if entry.task == "pest":
            assert "pest" in rec.summary.lower()

    preprocessed = preprocess_image_bytes(_make_png(), image_size=224)
    severity = UnavailableSeverityAssessor().assess(
        preprocessed=preprocessed,
        predicted_disease="early_blight",
        is_uncertain=False,
    )
    assert severity.status == "not_assessed"
    assert severity.level == "unknown"
    assert severity.method is None
    assert severity.affected_area_percent is None


def test_pytorch_classifier_loads_weights_and_runs_inference_when_installed(
    tmp_path: Path,
) -> None:
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")

    from krishinetra_api.services.inference import PyTorchDiseaseClassifier

    meta = _sample_metadata()
    model = build_classification_model(
        architecture=meta.architecture,
        num_classes=len(meta.class_labels),
        use_pretrained_backbone=False,
    )
    torch.save(model.state_dict(), tmp_path / "model.pt")
    (tmp_path / "metadata.json").write_text(meta.to_json(), encoding="utf-8")

    classifier = PyTorchDiseaseClassifier(artifact_dir=tmp_path, device="cpu")
    preprocessed = preprocess_image_bytes(_make_png(), image_size=224)
    output = classifier.predict(
        preprocessed,
        crop_code="tomato",
        submission_type="disease",
        confidence_threshold=0.70,
    )
    assert output.model_name == meta.model_name
    assert len(output.ranked_probabilities) == len(meta.class_labels)
