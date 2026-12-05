"""Idempotent 14-crop catalogue seed script for KrishiNetra.

Defaults to safe dry-run mode and requires ``--apply`` for database writes.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any
from uuid import uuid4

from ml.training.class_mapping import KAGGLE_38_CLASS_MAPPING
from sqlalchemy import URL, create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from krishinetra_api.core.config import MIGRATION_ROLE, DatabaseSettings, migration_database_url
from krishinetra_api.db.session import write_transaction
from krishinetra_api.models.crop import Crop
from krishinetra_api.security.prompts import secure_getpass

ALLOWED_APPLY_DATABASE = "krishinetra_auth_test"


@dataclass(frozen=True, slots=True)
class CropSeedSpec:
    """Canonical crop catalogue entry aligned with the 38-class dataset mapping."""

    code: str
    name_en: str
    name_kn: str
    is_active: bool = True


# Verified 14-crop catalogue matching all crop_code values in KAGGLE_38_CLASS_MAPPING.
VERIFIED_CROP_CATALOGUE: tuple[CropSeedSpec, ...] = (
    CropSeedSpec(code="apple", name_en="Apple", name_kn="ಸೇಬು"),
    CropSeedSpec(code="bell_pepper", name_en="Bell Pepper", name_kn="ದೊಣ್ಣೆ ಮೆಣಸಿನಕಾಯಿ"),
    CropSeedSpec(code="blueberry", name_en="Blueberry", name_kn="ಬ್ಲೂಬೆರಿ"),
    CropSeedSpec(code="cherry", name_en="Cherry", name_kn="ಚೆರ್ರಿ"),
    CropSeedSpec(code="grape", name_en="Grape", name_kn="ದ್ರಾಕ್ಷಿ"),
    CropSeedSpec(code="maize", name_en="Maize", name_kn="ಮೆಕ್ಕೆಜೋಳ"),
    CropSeedSpec(code="orange", name_en="Orange", name_kn="ಕಿತ್ತಳೆ"),
    CropSeedSpec(code="peach", name_en="Peach", name_kn="ಪೀಚ್"),
    CropSeedSpec(code="potato", name_en="Potato", name_kn="ಆಲೂಗಡ್ಡೆ"),
    CropSeedSpec(code="raspberry", name_en="Raspberry", name_kn="ರಾಸ್ಪ್ಬೆರಿ"),
    CropSeedSpec(code="soybean", name_en="Soybean", name_kn="ಸೋಯಾಬೀನ್"),
    CropSeedSpec(code="squash", name_en="Squash", name_kn="ಕುಂಬಳಕಾಯಿ"),
    CropSeedSpec(code="strawberry", name_en="Strawberry", name_kn="ಸ್ಟ್ರಾಬೆರಿ"),
    CropSeedSpec(code="tomato", name_en="Tomato", name_kn="ಟೊಮೆಟೊ"),
)

# No verified crop varieties exist in the repository; do not invent varieties.
VERIFIED_CROP_VARIETIES: tuple[()] = ()


@dataclass(frozen=True, slots=True)
class CropSeedSummary:
    """Structured outcome of a crop seed or dry-run execution."""

    dry_run: bool
    database: str | None
    total_catalog_crops: int
    total_varieties: int
    planned_codes: tuple[str, ...]
    inserted_codes: tuple[str, ...]
    skipped_existing_codes: tuple[str, ...]
    duplicate_input_codes: tuple[str, ...]


def validate_crop_catalogue(
    crops: Sequence[CropSeedSpec] = VERIFIED_CROP_CATALOGUE,
) -> tuple[CropSeedSpec, ...]:
    """Validate uniqueness, field lengths, and 100% coverage of KAGGLE_38_CLASS_MAPPING."""
    seen_codes: set[str] = set()
    unique_specs: list[CropSeedSpec] = []
    for spec in crops:
        code = spec.code.strip()
        if not code or len(code) > 40:
            raise ValueError(f"Invalid crop code {spec.code!r}: must be 1..40 characters.")
        if not spec.name_en.strip() or len(spec.name_en) > 120:
            raise ValueError(f"Invalid English name for {code!r}.")
        if not spec.name_kn.strip() or len(spec.name_kn) > 120:
            raise ValueError(f"Invalid Kannada name for {code!r}.")
        if code in seen_codes:
            raise ValueError(f"Duplicate crop code in catalogue: {code!r}.")
        seen_codes.add(code)
        unique_specs.append(
            CropSeedSpec(
                code=code,
                name_en=spec.name_en.strip(),
                name_kn=spec.name_kn.strip(),
                is_active=spec.is_active,
            )
        )

    mapping_crop_codes = {entry.crop_code for entry in KAGGLE_38_CLASS_MAPPING.values()}
    missing_from_catalogue = sorted(mapping_crop_codes - seen_codes)
    if missing_from_catalogue:
        raise ValueError(
            "Catalogue is missing crop codes from KAGGLE_38_CLASS_MAPPING: "
            f"{missing_from_catalogue}"
        )
    extra_in_catalogue = sorted(seen_codes - mapping_crop_codes)
    if extra_in_catalogue:
        raise ValueError(
            f"Catalogue contains unexpected crop codes not in KAGGLE_38_CLASS_MAPPING: "
            f"{extra_in_catalogue}"
        )
    return tuple(unique_specs)


def seed_crops(
    session: Session | Any,
    *,
    dry_run: bool = True,
    crops: Sequence[CropSeedSpec] = VERIFIED_CROP_CATALOGUE,
    database_name: str | None = None,
) -> CropSeedSummary:
    """Idempotently seed missing crops into ``session`` when ``dry_run=False``."""
    deduped_specs: list[CropSeedSpec] = []
    seen_input_codes: set[str] = set()
    duplicate_input_codes: list[str] = []
    for spec in crops:
        if spec.code in seen_input_codes:
            duplicate_input_codes.append(spec.code)
            continue
        seen_input_codes.add(spec.code)
        deduped_specs.append(spec)

    existing_codes = set(session.scalars(select(Crop.code)).all())
    planned_codes: list[str] = []
    inserted_codes: list[str] = []
    skipped_existing_codes: list[str] = []

    for spec in deduped_specs:
        if spec.code in existing_codes:
            skipped_existing_codes.append(spec.code)
            continue
        planned_codes.append(spec.code)
        if not dry_run:
            session.add(
                Crop(
                    id=uuid4(),
                    code=spec.code,
                    name_en=spec.name_en,
                    name_kn=spec.name_kn,
                    is_active=spec.is_active,
                )
            )
            inserted_codes.append(spec.code)

    if not dry_run and inserted_codes:
        session.flush()

    return CropSeedSummary(
        dry_run=dry_run,
        database=database_name,
        total_catalog_crops=len(deduped_specs),
        total_varieties=0,
        planned_codes=tuple(planned_codes),
        inserted_codes=tuple(inserted_codes),
        skipped_existing_codes=tuple(skipped_existing_codes),
        duplicate_input_codes=tuple(duplicate_input_codes),
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for the crop seed script."""
    parser = argparse.ArgumentParser(
        description="Seed the verified 14-crop KrishiNetra catalogue (dry-run by default).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply missing crop inserts to PostgreSQL. Without this flag, runs in dry-run mode.",
    )
    parser.add_argument(
        "--database",
        type=str,
        default=None,
        help="Target PostgreSQL database name (required with --apply).",
    )
    return parser


def validate_apply_database(database: str | None) -> str:
    """Allow --apply writes only when targeting ``krishinetra_auth_test``."""
    if database != ALLOWED_APPLY_DATABASE:
        raise ValueError(
            f"Refusing --apply: target database must be {ALLOWED_APPLY_DATABASE!r}, "
            f"got {database!r}."
        )
    return database


def validate_apply_connection_url(db_url: URL) -> URL:
    """Ensure the connection URL targets ``krishinetra_auth_test`` as ``krishinetra_migrator``."""
    if db_url.database != ALLOWED_APPLY_DATABASE:
        raise ValueError(
            f"Refusing --apply: connection URL database must be {ALLOWED_APPLY_DATABASE!r}, "
            f"got {db_url.database!r}."
        )
    if db_url.username != MIGRATION_ROLE:
        raise ValueError(
            f"Refusing --apply: connection URL username must be {MIGRATION_ROLE!r}, "
            f"got {db_url.username!r}."
        )
    return db_url


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for dry-run inspection or idempotent database seeding."""
    args = build_parser().parse_args(argv)
    validated_catalogue = validate_crop_catalogue(VERIFIED_CROP_CATALOGUE)

    if not args.apply:
        summary = CropSeedSummary(
            dry_run=True,
            database=args.database,
            total_catalog_crops=len(validated_catalogue),
            total_varieties=0,
            planned_codes=tuple(spec.code for spec in validated_catalogue),
            inserted_codes=(),
            skipped_existing_codes=(),
            duplicate_input_codes=(),
        )
        print(json.dumps(asdict(summary), indent=2))
        return 0

    try:
        target_database = validate_apply_database(args.database)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    settings = DatabaseSettings().model_copy(update={"name": target_database})
    password = secure_getpass(f"Password for {MIGRATION_ROLE}@{settings.name}: ")
    db_url = migration_database_url(settings, password)
    try:
        validate_apply_connection_url(db_url)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    engine = create_engine(
        db_url,
        future=True,
        pool_pre_ping=True,
    )
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with session_factory() as session, write_transaction(session):
            summary = seed_crops(
                session,
                dry_run=False,
                crops=validated_catalogue,
                database_name=settings.name,
            )
    finally:
        engine.dispose()

    print(json.dumps(asdict(summary), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
