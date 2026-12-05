"""Extensible disease severity assessment contract.

Severity must never be inferred solely from classification confidence. Until a
validated severity classifier or leaf-area segmentation model is trained and
evaluated, assessments explicitly report not_assessed / unknown.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

from krishinetra_api.services.preprocessing import PreprocessedImage


@dataclass(frozen=True)
class SeverityResult:
    """Honest disease severity output."""

    status: Literal["not_assessed", "assessed"]
    level: Literal["unknown", "none", "mild", "moderate", "severe"]
    method: str | None
    affected_area_percent: float | None
    note: str


@runtime_checkable
class SeverityAssessor(Protocol):
    """Protocol for future validated leaf-lesion segmentation or severity models."""

    def assess(
        self,
        *,
        preprocessed: PreprocessedImage,
        predicted_disease: str | None,
        is_uncertain: bool,
    ) -> SeverityResult: ...


class UnavailableSeverityAssessor:
    """Default assessor when no validated severity model is deployed."""

    def assess(
        self,
        *,
        preprocessed: PreprocessedImage,
        predicted_disease: str | None,
        is_uncertain: bool,
    ) -> SeverityResult:
        del preprocessed, predicted_disease, is_uncertain
        return SeverityResult(
            status="not_assessed",
            level="unknown",
            method=None,
            affected_area_percent=None,
            note=(
                "Severity was not assessed because no validated severity grading or "
                "leaf-lesion segmentation model is deployed. Classification confidence "
                "is not a measure of disease severity."
            ),
        )
