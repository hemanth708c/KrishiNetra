"""Unit tests for Phase 1 & Phase 2 38-class Kaggle mapping and group-aware splits."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import pytest
from ml.training.class_mapping import (
    KAGGLE_38_CLASS_MAPPING,
    extract_source_image_id,
    resolve_kaggle_class,
)
from ml.training.dataset import (
    build_group_aware_splits,
    inspect_mapped_dataset,
    save_group_split_manifest,
)


def _png_bytes(seed: int) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    raw = b"\x00" + bytes([seed & 0xFF, 128, 64] * 2) + b"\x00" + bytes([seed & 0xFF, 64, 128] * 2)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def test_all_38_kaggle_classes_are_mapped_explicitly() -> None:
    assert len(KAGGLE_38_CLASS_MAPPING) == 38

    crops = {entry.crop_code for entry in KAGGLE_38_CLASS_MAPPING.values()}
    assert crops == {
        "apple",
        "bell_pepper",
        "blueberry",
        "cherry",
        "grape",
        "maize",
        "orange",
        "peach",
        "potato",
        "raspberry",
        "soybean",
        "squash",
        "strawberry",
        "tomato",
    }
    assert len({entry.class_label for entry in KAGGLE_38_CLASS_MAPPING.values()}) == 38

    assert resolve_kaggle_class("Tomato___Early_blight").class_label == "tomato__early_blight"
    assert resolve_kaggle_class("Corn_(maize)___Common_rust_").class_label == "maize__common_rust"
    assert resolve_kaggle_class("Apple___Apple_scab").class_label == "apple__apple_scab"
    assert (
        resolve_kaggle_class("Pepper,_bell___Bacterial_spot").class_label
        == "bell_pepper__bacterial_spot"
    )

    spider_mite = resolve_kaggle_class("Tomato___Spider_mites Two-spotted_spider_mite")
    assert spider_mite.class_label == "tomato__spider_mites_two_spotted_spider_mite"
    assert spider_mite.task == "pest"

    orange = resolve_kaggle_class("Orange___Haunglongbing_(Citrus_greening)")
    assert orange.source_label == "Orange___Haunglongbing_(Citrus_greening)"
    assert orange.class_label == "orange__huanglongbing_citrus_greening"
    assert orange.task == "disease"

    for source_name, entry in KAGGLE_38_CLASS_MAPPING.items():
        assert entry.source_label == source_name
        assert entry.class_label == f"{entry.crop_code}__{entry.disease_label}"

    with pytest.raises(KeyError, match="Unmapped Kaggle source class"):
        resolve_kaggle_class("Unknown___Class")


def test_extract_source_image_id_identifies_augmented_variants() -> None:
    base_id, amb_base = extract_source_image_id(
        "00075aa8-d81a-4184-8541-b692b78d398a___FREC_Scab 3335.JPG"
    )
    aug_id, amb_aug = extract_source_image_id(
        "00075aa8-d81a-4184-8541-b692b78d398a___FREC_Scab 3335_270deg.JPG"
    )
    assert amb_base is False
    assert amb_aug is False
    assert base_id == aug_id == "00075aa8-d81a-4184-8541-b692b78d398a"

    fallback_id, amb_fallback = extract_source_image_id("leaf_sample_90deg.JPG")
    assert amb_fallback is True
    assert fallback_id == "leaf_sample"


def test_group_aware_splits_prevent_source_id_and_hash_leakage(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    train_cls = source_root / "train" / "Tomato___Early_blight"
    valid_cls = source_root / "valid" / "Tomato___Early_blight"
    train_cls.mkdir(parents=True)
    valid_cls.mkdir(parents=True)

    # Create 4 independent source IDs, with ID 0 having augmented variants in BOTH train and valid.
    for idx in range(4):
        sid = f"00000000-0000-0000-0000-00000000000{idx}"
        (train_cls / f"{sid}___leaf.png").write_bytes(_png_bytes(10 + idx * 10))
    # Augmented variant of source 0 in valid (different bytes, same source_image_id).
    (valid_cls / "00000000-0000-0000-0000-000000000000___leaf_270deg.png").write_bytes(
        _png_bytes(99)
    )
    # Identical byte hash duplicate of source 1 under a different filename.
    (valid_cls / "11111111-1111-1111-1111-111111111111___dup.png").write_bytes(_png_bytes(20))

    samples, report = inspect_mapped_dataset(source_root)
    assert report.valid_samples == 6
    assert report.duplicate_groups == 1
    assert report.duplicate_files_extra == 1
    assert report.unmapped_folders == []

    split_a = build_group_aware_splits(samples, seed=42)
    split_b = build_group_aware_splits(samples, seed=42)
    assert [s.relative_path for s in split_a.train] == [s.relative_path for s in split_b.train]
    assert split_a.shared_source_ids_cross_split == 0
    assert split_a.shared_hashes_cross_split == 0
    assert len(split_a.train) + len(split_a.val) + len(split_a.test) == 6

    manifest_path = tmp_path / "processed" / "splits.json"
    save_group_split_manifest(split_a, manifest_path)
    loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert loaded["seed"] == 42
    assert loaded["leakage_verification"] == {
        "shared_source_ids_cross_split": 0,
        "shared_hashes_cross_split": 0,
    }
