"""Offline dataset inspection, deduplication, and leakage-safe splitting."""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from ml.training.class_mapping import (
    ClassMappingEntry,
    extract_source_image_id,
    resolve_kaggle_class,
)

from krishinetra_api.security.images import InvalidImageError, detect_image_content_type

SUPPORTED_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp"})


@dataclass(frozen=True)
class DatasetSample:
    """Single validated image sample with class label and content hash."""

    relative_path: str
    crop_code: str
    disease_label: str
    class_label: str
    content_sha256: str


@dataclass(frozen=True)
class CorruptSample:
    """Rejected image path and safe failure reason."""

    relative_path: str
    reason: str


@dataclass(frozen=True)
class DatasetInspectionReport:
    """Summary of dataset quality, class counts, duplicates, and imbalance."""

    dataset_root: str
    total_files_scanned: int
    valid_samples: int
    corrupt_files: list[CorruptSample]
    duplicate_groups: int
    duplicate_files_extra: int
    class_counts: dict[str, int]
    imbalance_ratio: float | None
    severe_imbalance: bool


@dataclass(frozen=True)
class SplitResult:
    """Reproducible train/validation/test split without cross-split duplicate leakage."""

    seed: int
    train: list[DatasetSample]
    val: list[DatasetSample]
    test: list[DatasetSample]
    class_labels: list[str]


def _parse_class_directory(dataset_root: Path, image_path: Path) -> tuple[str, str, str] | None:
    rel = image_path.relative_to(dataset_root)
    parts = rel.parts
    if len(parts) == 2:
        folder = parts[0]
        if "__" in folder:
            crop_code, disease = folder.split("__", 1)
            return crop_code.strip().lower(), disease.strip().lower(), folder
        return folder.strip().lower(), folder.strip().lower(), folder
    if len(parts) == 3:
        crop_code, disease = parts[0].strip().lower(), parts[1].strip().lower()
        return crop_code, disease, f"{crop_code}__{disease}"
    return None


def inspect_dataset(
    dataset_root: Path,
    *,
    imbalance_threshold: float = 5.0,
) -> tuple[list[DatasetSample], DatasetInspectionReport]:
    """Scan local dataset directories, validate images, and record duplicates/imbalance."""
    root = dataset_root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Dataset directory not found: {root}")

    samples: list[DatasetSample] = []
    corrupt: list[CorruptSample] = []
    hashes: Counter[str] = Counter()
    class_counts: Counter[str] = Counter()
    total_files = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        total_files += 1
        rel_str = path.relative_to(root).as_posix()
        parsed = _parse_class_directory(root, path)
        if parsed is None:
            corrupt.append(
                CorruptSample(relative_path=rel_str, reason="Unexpected directory nesting.")
            )
            continue
        crop_code, disease_label, class_label = parsed
        try:
            data = path.read_bytes()
            detect_image_content_type(data)
        except (OSError, InvalidImageError) as exc:
            corrupt.append(CorruptSample(relative_path=rel_str, reason=str(exc)))
            continue

        digest = hashlib.sha256(data).hexdigest()
        hashes[digest] += 1
        class_counts[class_label] += 1
        samples.append(
            DatasetSample(
                relative_path=rel_str,
                crop_code=crop_code,
                disease_label=disease_label,
                class_label=class_label,
                content_sha256=digest,
            )
        )

    dup_groups = sum(1 for count in hashes.values() if count > 1)
    dup_extra = sum(count - 1 for count in hashes.values() if count > 1)

    if class_counts:
        max_c = max(class_counts.values())
        min_c = min(class_counts.values())
        ratio = round(max_c / min_c, 4) if min_c > 0 else None
        severe = ratio is None or ratio >= imbalance_threshold
    else:
        ratio = None
        severe = False

    report = DatasetInspectionReport(
        dataset_root=str(root),
        total_files_scanned=total_files,
        valid_samples=len(samples),
        corrupt_files=corrupt,
        duplicate_groups=dup_groups,
        duplicate_files_extra=dup_extra,
        class_counts=dict(sorted(class_counts.items())),
        imbalance_ratio=ratio,
        severe_imbalance=severe,
    )
    return samples, report


def build_leakage_safe_splits(
    samples: list[DatasetSample],
    *,
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
    deduplicate: bool = True,
) -> SplitResult:
    """Create reproducible stratified splits grouped by SHA-256 to avoid duplicate leakage."""
    if abs((train_ratio + val_ratio + test_ratio) - 1.0) > 1e-6:
        raise ValueError("Split ratios must sum to 1.0.")
    if not samples:
        raise ValueError("Cannot split an empty dataset.")

    rng = random.Random(seed)
    by_class_and_hash: dict[str, list[list[DatasetSample]]] = defaultdict(list)

    hash_groups: dict[tuple[str, str], list[DatasetSample]] = defaultdict(list)
    for sample in samples:
        hash_groups[(sample.class_label, sample.content_sha256)].append(sample)

    for (class_label, _), group in sorted(hash_groups.items()):
        selected = [group[0]] if deduplicate else list(group)
        by_class_and_hash[class_label].append(selected)

    train: list[DatasetSample] = []
    val: list[DatasetSample] = []
    test: list[DatasetSample] = []

    for class_label in sorted(by_class_and_hash):
        groups = list(by_class_and_hash[class_label])
        rng.shuffle(groups)
        n_groups = len(groups)
        if n_groups < 3:
            raise ValueError(
                f"Class {class_label!r} has only {n_groups} unique sample(s); "
                "at least 3 unique samples are required for train/val/test splitting."
            )
        n_test = max(1, round(n_groups * test_ratio))
        n_val = max(1, round(n_groups * val_ratio))
        while n_test + n_val >= n_groups:
            if n_test >= n_val and n_test > 1:
                n_test -= 1
            elif n_val > 1:
                n_val -= 1
            else:
                break

        test_groups = groups[:n_test]
        val_groups = groups[n_test : n_test + n_val]
        train_groups = groups[n_test + n_val :]

        for g in train_groups:
            train.extend(g)
        for g in val_groups:
            val.extend(g)
        for g in test_groups:
            test.extend(g)

    return SplitResult(
        seed=seed,
        train=train,
        val=val,
        test=test,
        class_labels=sorted(by_class_and_hash),
    )


def save_split_manifest(split: SplitResult, output_path: Path) -> None:
    """Persist split manifest JSON with explicit seed and sample paths."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "seed": split.seed,
        "class_labels": split.class_labels,
        "counts": {
            "train": len(split.train),
            "val": len(split.val),
            "test": len(split.test),
        },
        "train": [asdict(s) for s in split.train],
        "val": [asdict(s) for s in split.val],
        "test": [asdict(s) for s in split.test],
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


@dataclass(frozen=True)
class MappedDatasetSample:
    """Validated image sample with preserved Kaggle label, normalized label, and source ID."""

    relative_path: str
    original_split: str
    source_label: str
    crop_code: str
    disease_label: str
    class_label: str
    task: Literal["disease", "pest"]
    source_image_id: str
    ambiguous_source_id: bool
    content_sha256: str


@dataclass(frozen=True)
class MappedInspectionReport:
    """Inspection report for a mapped source dataset."""

    dataset_root: str
    total_files_scanned: int
    valid_samples: int
    corrupt_files: list[CorruptSample]
    unmapped_folders: list[str]
    ambiguous_source_id_files: list[str]
    duplicate_groups: int
    duplicate_files_extra: int
    class_counts: dict[str, int]
    imbalance_ratio: float | None
    severe_imbalance: bool


@dataclass(frozen=True)
class GroupSplitResult:
    """Leakage-verified train/val/test split grouped by source_image_id and content_sha256."""

    seed: int
    train: list[MappedDatasetSample]
    val: list[MappedDatasetSample]
    test: list[MappedDatasetSample]
    class_labels: list[str]
    class_mapping: dict[str, ClassMappingEntry]
    shared_source_ids_cross_split: int
    shared_hashes_cross_split: int


def inspect_mapped_dataset(
    source_root: Path,
    *,
    splits: tuple[str, ...] = ("train", "valid"),
    imbalance_threshold: float = 5.0,
) -> tuple[list[MappedDatasetSample], MappedInspectionReport]:
    """Scan extracted Kaggle <split>/<KaggleClass>/* tree and validate every image."""
    root = source_root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Source dataset directory not found: {root}")

    samples: list[MappedDatasetSample] = []
    corrupt: list[CorruptSample] = []
    unmapped_folders: set[str] = set()
    ambiguous_files: list[str] = []
    hashes: Counter[str] = Counter()
    class_counts: Counter[str] = Counter()
    total_files = 0

    for split_name in splits:
        split_dir = root / split_name
        if not split_dir.is_dir():
            continue
        for class_dir in sorted(p for p in split_dir.iterdir() if p.is_dir()):
            try:
                mapping = resolve_kaggle_class(class_dir.name)
            except KeyError:
                unmapped_folders.add(f"{split_name}/{class_dir.name}")
                continue

            for path in sorted(class_dir.iterdir()):
                if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue
                total_files += 1
                rel_str = path.relative_to(root).as_posix()
                try:
                    data = path.read_bytes()
                    detect_image_content_type(data)
                except (OSError, InvalidImageError) as exc:
                    corrupt.append(CorruptSample(relative_path=rel_str, reason=str(exc)))
                    continue

                source_id, is_ambiguous = extract_source_image_id(path.name)
                if is_ambiguous or not source_id:
                    ambiguous_files.append(rel_str)
                    if not source_id:
                        source_id = rel_str

                digest = hashlib.sha256(data).hexdigest()
                hashes[digest] += 1
                class_counts[mapping.class_label] += 1
                samples.append(
                    MappedDatasetSample(
                        relative_path=rel_str,
                        original_split=split_name,
                        source_label=mapping.source_label,
                        crop_code=mapping.crop_code,
                        disease_label=mapping.disease_label,
                        class_label=mapping.class_label,
                        task=mapping.task,
                        source_image_id=source_id,
                        ambiguous_source_id=is_ambiguous,
                        content_sha256=digest,
                    )
                )

    dup_groups = sum(1 for count in hashes.values() if count > 1)
    dup_extra = sum(count - 1 for count in hashes.values() if count > 1)
    if class_counts:
        max_c = max(class_counts.values())
        min_c = min(class_counts.values())
        ratio = round(max_c / min_c, 4) if min_c > 0 else None
        severe = ratio is None or ratio >= imbalance_threshold
    else:
        ratio = None
        severe = False

    report = MappedInspectionReport(
        dataset_root=str(root),
        total_files_scanned=total_files,
        valid_samples=len(samples),
        corrupt_files=corrupt,
        unmapped_folders=sorted(unmapped_folders),
        ambiguous_source_id_files=ambiguous_files,
        duplicate_groups=dup_groups,
        duplicate_files_extra=dup_extra,
        class_counts=dict(sorted(class_counts.items())),
        imbalance_ratio=ratio,
        severe_imbalance=severe,
    )
    return samples, report


def build_group_aware_splits(
    samples: list[MappedDatasetSample],
    *,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> GroupSplitResult:
    """Create reproducible 70/15/15 splits grouped by source_image_id and content_sha256."""
    if abs((train_ratio + val_ratio + test_ratio) - 1.0) > 1e-6:
        raise ValueError("Split ratios must sum to 1.0.")
    if not samples:
        raise ValueError("Cannot split an empty dataset.")

    # Union-find over samples so any shared (class_label, source_image_id) OR shared content_sha256
    # always lands in the exact same split.
    n = len(samples)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_source: dict[str, int] = {}
    by_hash: dict[str, int] = {}
    class_mapping: dict[str, ClassMappingEntry] = {}

    for idx, sample in enumerate(samples):
        class_mapping[sample.class_label] = ClassMappingEntry(
            source_label=sample.source_label,
            crop_code=sample.crop_code,
            disease_label=sample.disease_label,
            class_label=sample.class_label,
            task=sample.task,
        )
        src_key = sample.source_image_id
        if src_key in by_source:
            union(idx, by_source[src_key])
        else:
            by_source[src_key] = idx

        if sample.content_sha256 in by_hash:
            union(idx, by_hash[sample.content_sha256])
        else:
            by_hash[sample.content_sha256] = idx

    components: dict[int, list[MappedDatasetSample]] = defaultdict(list)
    for idx, sample in enumerate(samples):
        components[find(idx)].append(sample)

    by_class: dict[str, list[list[MappedDatasetSample]]] = defaultdict(list)
    for comp in components.values():
        # Deterministic ordering within component
        ordered = sorted(comp, key=lambda s: s.relative_path)
        by_class[ordered[0].class_label].append(ordered)

    rng = random.Random(seed)
    train: list[MappedDatasetSample] = []
    val: list[MappedDatasetSample] = []
    test: list[MappedDatasetSample] = []

    for class_label in sorted(by_class):
        groups = sorted(by_class[class_label], key=lambda g: g[0].source_image_id)
        rng.shuffle(groups)
        n_groups = len(groups)
        if n_groups < 3:
            raise ValueError(
                f"Class {class_label!r} has only {n_groups} independent source group(s); "
                "at least 3 are required for train/val/test splitting."
            )
        n_test = max(1, round(n_groups * test_ratio))
        n_val = max(1, round(n_groups * val_ratio))
        while n_test + n_val >= n_groups:
            if n_test >= n_val and n_test > 1:
                n_test -= 1
            elif n_val > 1:
                n_val -= 1
            else:
                break

        for g in groups[:n_test]:
            test.extend(g)
        for g in groups[n_test : n_test + n_val]:
            val.extend(g)
        for g in groups[n_test + n_val :]:
            train.extend(g)

    def _cross_split_count(sets: tuple[set[str], set[str], set[str]]) -> int:
        a, b, c = sets
        return len(a & b) + len(a & c) + len(b & c)

    shared_sources = _cross_split_count(
        (
            {s.source_image_id for s in train},
            {s.source_image_id for s in val},
            {s.source_image_id for s in test},
        )
    )
    shared_hashes = _cross_split_count(
        (
            {s.content_sha256 for s in train},
            {s.content_sha256 for s in val},
            {s.content_sha256 for s in test},
        )
    )
    if shared_sources != 0 or shared_hashes != 0:
        raise RuntimeError(
            f"Leakage check failed: shared_sources={shared_sources}, shared_hashes={shared_hashes}."
        )

    return GroupSplitResult(
        seed=seed,
        train=train,
        val=val,
        test=test,
        class_labels=sorted(by_class),
        class_mapping=dict(sorted(class_mapping.items())),
        shared_source_ids_cross_split=shared_sources,
        shared_hashes_cross_split=shared_hashes,
    )


def save_group_split_manifest(split: GroupSplitResult, output_path: Path) -> None:
    """Persist leakage-verified group split manifest JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    per_class: dict[str, dict[str, int]] = {}
    for label in split.class_labels:
        per_class[label] = {
            "train": sum(1 for s in split.train if s.class_label == label),
            "val": sum(1 for s in split.val if s.class_label == label),
            "test": sum(1 for s in split.test if s.class_label == label),
        }

    payload = {
        "seed": split.seed,
        "class_labels": split.class_labels,
        "class_mapping": {k: asdict(v) for k, v in split.class_mapping.items()},
        "counts": {
            "train": len(split.train),
            "val": len(split.val),
            "test": len(split.test),
        },
        "per_class_counts": per_class,
        "leakage_verification": {
            "shared_source_ids_cross_split": split.shared_source_ids_cross_split,
            "shared_hashes_cross_split": split.shared_hashes_cross_split,
        },
        "train": [asdict(s) for s in split.train],
        "val": [asdict(s) for s in split.val],
        "test": [asdict(s) for s in split.test],
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_group_split_manifest(manifest_path: Path) -> SplitResult:
    """Load an existing leakage-verified split manifest JSON into a SplitResult."""
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Split manifest not found: {manifest_path}")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))

    def _to_samples(entries: list[dict[str, object]]) -> list[DatasetSample]:
        return [
            DatasetSample(
                relative_path=str(item["relative_path"]),
                crop_code=str(item["crop_code"]),
                disease_label=str(item["disease_label"]),
                class_label=str(item["class_label"]),
                content_sha256=str(item["content_sha256"]),
            )
            for item in entries
        ]

    return SplitResult(
        seed=int(payload["seed"]),
        train=_to_samples(payload["train"]),
        val=_to_samples(payload["val"]),
        test=_to_samples(payload["test"]),
        class_labels=[str(label) for label in payload["class_labels"]],
    )
