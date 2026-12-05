"""Explicit, auditable 38-class mapping for New Plant Diseases Dataset (Augmented)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal

_AUG_SUFFIX_RE = re.compile(
    r"(_(?:90deg|180deg|270deg|flipLR|flipTB|new30degFlipLR|newPixel|masked).*)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ClassMappingEntry:
    """Explicit mapping from Kaggle source folder name to KrishiNetra labels."""

    source_label: str
    crop_code: str
    disease_label: str
    class_label: str
    task: Literal["disease", "pest"]


KAGGLE_38_CLASS_MAPPING: dict[str, ClassMappingEntry] = {
    "Apple___Apple_scab": ClassMappingEntry(
        source_label="Apple___Apple_scab",
        crop_code="apple",
        disease_label="apple_scab",
        class_label="apple__apple_scab",
        task="disease",
    ),
    "Apple___Black_rot": ClassMappingEntry(
        source_label="Apple___Black_rot",
        crop_code="apple",
        disease_label="black_rot",
        class_label="apple__black_rot",
        task="disease",
    ),
    "Apple___Cedar_apple_rust": ClassMappingEntry(
        source_label="Apple___Cedar_apple_rust",
        crop_code="apple",
        disease_label="cedar_apple_rust",
        class_label="apple__cedar_apple_rust",
        task="disease",
    ),
    "Apple___healthy": ClassMappingEntry(
        source_label="Apple___healthy",
        crop_code="apple",
        disease_label="healthy",
        class_label="apple__healthy",
        task="disease",
    ),
    "Blueberry___healthy": ClassMappingEntry(
        source_label="Blueberry___healthy",
        crop_code="blueberry",
        disease_label="healthy",
        class_label="blueberry__healthy",
        task="disease",
    ),
    "Cherry_(including_sour)___Powdery_mildew": ClassMappingEntry(
        source_label="Cherry_(including_sour)___Powdery_mildew",
        crop_code="cherry",
        disease_label="powdery_mildew",
        class_label="cherry__powdery_mildew",
        task="disease",
    ),
    "Cherry_(including_sour)___healthy": ClassMappingEntry(
        source_label="Cherry_(including_sour)___healthy",
        crop_code="cherry",
        disease_label="healthy",
        class_label="cherry__healthy",
        task="disease",
    ),
    "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot": ClassMappingEntry(
        source_label="Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot",
        crop_code="maize",
        disease_label="cercospora_leaf_spot_gray_leaf_spot",
        class_label="maize__cercospora_leaf_spot_gray_leaf_spot",
        task="disease",
    ),
    "Corn_(maize)___Common_rust_": ClassMappingEntry(
        source_label="Corn_(maize)___Common_rust_",
        crop_code="maize",
        disease_label="common_rust",
        class_label="maize__common_rust",
        task="disease",
    ),
    "Corn_(maize)___Northern_Leaf_Blight": ClassMappingEntry(
        source_label="Corn_(maize)___Northern_Leaf_Blight",
        crop_code="maize",
        disease_label="northern_leaf_blight",
        class_label="maize__northern_leaf_blight",
        task="disease",
    ),
    "Corn_(maize)___healthy": ClassMappingEntry(
        source_label="Corn_(maize)___healthy",
        crop_code="maize",
        disease_label="healthy",
        class_label="maize__healthy",
        task="disease",
    ),
    "Grape___Black_rot": ClassMappingEntry(
        source_label="Grape___Black_rot",
        crop_code="grape",
        disease_label="black_rot",
        class_label="grape__black_rot",
        task="disease",
    ),
    "Grape___Esca_(Black_Measles)": ClassMappingEntry(
        source_label="Grape___Esca_(Black_Measles)",
        crop_code="grape",
        disease_label="esca_black_measles",
        class_label="grape__esca_black_measles",
        task="disease",
    ),
    "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)": ClassMappingEntry(
        source_label="Grape___Leaf_blight_(Isariopsis_Leaf_Spot)",
        crop_code="grape",
        disease_label="leaf_blight_isariopsis_leaf_spot",
        class_label="grape__leaf_blight_isariopsis_leaf_spot",
        task="disease",
    ),
    "Grape___healthy": ClassMappingEntry(
        source_label="Grape___healthy",
        crop_code="grape",
        disease_label="healthy",
        class_label="grape__healthy",
        task="disease",
    ),
    "Orange___Haunglongbing_(Citrus_greening)": ClassMappingEntry(
        source_label="Orange___Haunglongbing_(Citrus_greening)",
        crop_code="orange",
        disease_label="huanglongbing_citrus_greening",
        class_label="orange__huanglongbing_citrus_greening",
        task="disease",
    ),
    "Peach___Bacterial_spot": ClassMappingEntry(
        source_label="Peach___Bacterial_spot",
        crop_code="peach",
        disease_label="bacterial_spot",
        class_label="peach__bacterial_spot",
        task="disease",
    ),
    "Peach___healthy": ClassMappingEntry(
        source_label="Peach___healthy",
        crop_code="peach",
        disease_label="healthy",
        class_label="peach__healthy",
        task="disease",
    ),
    "Pepper,_bell___Bacterial_spot": ClassMappingEntry(
        source_label="Pepper,_bell___Bacterial_spot",
        crop_code="bell_pepper",
        disease_label="bacterial_spot",
        class_label="bell_pepper__bacterial_spot",
        task="disease",
    ),
    "Pepper,_bell___healthy": ClassMappingEntry(
        source_label="Pepper,_bell___healthy",
        crop_code="bell_pepper",
        disease_label="healthy",
        class_label="bell_pepper__healthy",
        task="disease",
    ),
    "Potato___Early_blight": ClassMappingEntry(
        source_label="Potato___Early_blight",
        crop_code="potato",
        disease_label="early_blight",
        class_label="potato__early_blight",
        task="disease",
    ),
    "Potato___Late_blight": ClassMappingEntry(
        source_label="Potato___Late_blight",
        crop_code="potato",
        disease_label="late_blight",
        class_label="potato__late_blight",
        task="disease",
    ),
    "Potato___healthy": ClassMappingEntry(
        source_label="Potato___healthy",
        crop_code="potato",
        disease_label="healthy",
        class_label="potato__healthy",
        task="disease",
    ),
    "Raspberry___healthy": ClassMappingEntry(
        source_label="Raspberry___healthy",
        crop_code="raspberry",
        disease_label="healthy",
        class_label="raspberry__healthy",
        task="disease",
    ),
    "Soybean___healthy": ClassMappingEntry(
        source_label="Soybean___healthy",
        crop_code="soybean",
        disease_label="healthy",
        class_label="soybean__healthy",
        task="disease",
    ),
    "Squash___Powdery_mildew": ClassMappingEntry(
        source_label="Squash___Powdery_mildew",
        crop_code="squash",
        disease_label="powdery_mildew",
        class_label="squash__powdery_mildew",
        task="disease",
    ),
    "Strawberry___Leaf_scorch": ClassMappingEntry(
        source_label="Strawberry___Leaf_scorch",
        crop_code="strawberry",
        disease_label="leaf_scorch",
        class_label="strawberry__leaf_scorch",
        task="disease",
    ),
    "Strawberry___healthy": ClassMappingEntry(
        source_label="Strawberry___healthy",
        crop_code="strawberry",
        disease_label="healthy",
        class_label="strawberry__healthy",
        task="disease",
    ),
    "Tomato___Bacterial_spot": ClassMappingEntry(
        source_label="Tomato___Bacterial_spot",
        crop_code="tomato",
        disease_label="bacterial_spot",
        class_label="tomato__bacterial_spot",
        task="disease",
    ),
    "Tomato___Early_blight": ClassMappingEntry(
        source_label="Tomato___Early_blight",
        crop_code="tomato",
        disease_label="early_blight",
        class_label="tomato__early_blight",
        task="disease",
    ),
    "Tomato___Late_blight": ClassMappingEntry(
        source_label="Tomato___Late_blight",
        crop_code="tomato",
        disease_label="late_blight",
        class_label="tomato__late_blight",
        task="disease",
    ),
    "Tomato___Leaf_Mold": ClassMappingEntry(
        source_label="Tomato___Leaf_Mold",
        crop_code="tomato",
        disease_label="leaf_mold",
        class_label="tomato__leaf_mold",
        task="disease",
    ),
    "Tomato___Septoria_leaf_spot": ClassMappingEntry(
        source_label="Tomato___Septoria_leaf_spot",
        crop_code="tomato",
        disease_label="septoria_leaf_spot",
        class_label="tomato__septoria_leaf_spot",
        task="disease",
    ),
    "Tomato___Spider_mites Two-spotted_spider_mite": ClassMappingEntry(
        source_label="Tomato___Spider_mites Two-spotted_spider_mite",
        crop_code="tomato",
        disease_label="spider_mites_two_spotted_spider_mite",
        class_label="tomato__spider_mites_two_spotted_spider_mite",
        task="pest",
    ),
    "Tomato___Target_Spot": ClassMappingEntry(
        source_label="Tomato___Target_Spot",
        crop_code="tomato",
        disease_label="target_spot",
        class_label="tomato__target_spot",
        task="disease",
    ),
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus": ClassMappingEntry(
        source_label="Tomato___Tomato_Yellow_Leaf_Curl_Virus",
        crop_code="tomato",
        disease_label="tomato_yellow_leaf_curl_virus",
        class_label="tomato__tomato_yellow_leaf_curl_virus",
        task="disease",
    ),
    "Tomato___Tomato_mosaic_virus": ClassMappingEntry(
        source_label="Tomato___Tomato_mosaic_virus",
        crop_code="tomato",
        disease_label="tomato_mosaic_virus",
        class_label="tomato__tomato_mosaic_virus",
        task="disease",
    ),
    "Tomato___healthy": ClassMappingEntry(
        source_label="Tomato___healthy",
        crop_code="tomato",
        disease_label="healthy",
        class_label="tomato__healthy",
        task="disease",
    ),
}


def resolve_kaggle_class(source_label: str) -> ClassMappingEntry:
    """Resolve an exact Kaggle class folder name or raise KeyError."""
    if source_label not in KAGGLE_38_CLASS_MAPPING:
        raise KeyError(f"Unmapped Kaggle source class: {source_label!r}")
    return KAGGLE_38_CLASS_MAPPING[source_label]


def extract_source_image_id(filename: str) -> tuple[str, bool]:
    """Extract the canonical original source-image ID from a PlantVillage/Augmented filename.

    Returns (source_id, is_ambiguous).
    """
    stem = PurePosixPath(filename).stem.strip()
    if not stem:
        return "", True
    if "___" in stem:
        uuid_part, _ = stem.split("___", 1)
        cleaned = uuid_part.strip().lower()
        if cleaned:
            return cleaned, False
    stripped = _AUG_SUFFIX_RE.sub("", stem).strip().lower()
    if not stripped:
        return stem.lower(), True
    return stripped, True
