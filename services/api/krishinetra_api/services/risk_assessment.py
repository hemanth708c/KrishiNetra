"""Rule-based environmental disease risk assessment separated from disease diagnosis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from krishinetra_api.services.risk_rules import (
    ENVIRONMENTAL_RISK_RULES,
    UNSUPPORTED_DISEASE_REASONS,
    DiseaseEnvironmentalRule,
)

ENVIRONMENTAL_RISK_DISCLAIMER = (
    "Environmental risk reflects weather suitability only. Favorable weather conditions do not "
    "confirm that a disease is present; inspect plants directly or consult an agronomist."
)


@dataclass(frozen=True)
class EnvironmentalRiskResult:
    """Structured weather-suitability risk output."""

    crop_code: str
    disease_name: str
    risk_level: Literal["low", "moderate", "high", "unknown"]
    rule_available: bool
    is_environmental_suitability_only: Literal[True]
    contributing_factors: tuple[str, ...]
    summary: str
    rule_source: str | None
    limitations: str | None
    disclaimer: str


def _evaluate_rule(
    rule: DiseaseEnvironmentalRule,
    *,
    temperature_c: float,
    relative_humidity_percent: float,
    precipitation_mm: float,
) -> tuple[Literal["low", "moderate", "high"], tuple[str, ...]]:
    factors: list[str] = []
    temp_favorable = rule.temp_min_c <= temperature_c <= rule.temp_max_c
    if temp_favorable:
        factors.append(
            f"Temperature ({temperature_c:.1f} C) is within the favorable "
            f"{rule.temp_min_c:.0f}–{rule.temp_max_c:.0f} C range."
        )
    else:
        factors.append(
            f"Temperature ({temperature_c:.1f} C) is outside the primary "
            f"{rule.temp_min_c:.0f}–{rule.temp_max_c:.0f} C range."
        )

    high_hum = relative_humidity_percent >= rule.high_humidity_min_percent
    mod_hum = relative_humidity_percent >= rule.moderate_humidity_min_percent
    if high_hum:
        factors.append(
            f"Relative humidity ({relative_humidity_percent:.0f}%) exceeds the high-suitability "
            f"threshold (>= {rule.high_humidity_min_percent:.0f}%)."
        )
    elif mod_hum:
        factors.append(
            f"Relative humidity ({relative_humidity_percent:.0f}%) is moderately elevated "
            f"(>= {rule.moderate_humidity_min_percent:.0f}%)."
        )
    else:
        factors.append(
            f"Relative humidity ({relative_humidity_percent:.0f}%) is below the "
            f"{rule.moderate_humidity_min_percent:.0f}% suitability threshold."
        )

    has_rain = precipitation_mm > 0.0
    if rule.rain_increases_risk:
        if has_rain:
            factors.append(
                f"Measured/forecast precipitation ({precipitation_mm:.1f} mm) increases surface "
                "moisture suitability (ambient proxy; leaf-wetness hours are not measured)."
            )
        else:
            factors.append("No precipitation reported (0.0 mm).")
    elif has_rain:
        factors.append(
            f"Measured/forecast precipitation ({precipitation_mm:.1f} mm) can wash spores off "
            "foliage and reduce dry-weather powdery-mildew suitability."
        )

    if temp_favorable and high_hum and (not rule.rain_increases_risk or has_rain):
        return "high", tuple(factors)
    if temp_favorable and mod_hum:
        return "moderate", tuple(factors)
    if high_hum and (rule.rain_increases_risk and has_rain):
        return "moderate", tuple(factors)
    return "low", tuple(factors)


def assess_weather_disease_risk(
    *,
    crop_code: str,
    disease_name: str,
    temperature_c: float | None,
    relative_humidity_percent: float | None,
    precipitation_mm: float | None,
) -> EnvironmentalRiskResult:
    """Assess environmental disease suitability using curated rules without inventing thresholds."""
    norm_crop = crop_code.strip().casefold()
    norm_disease = disease_name.strip().casefold()
    rule = ENVIRONMENTAL_RISK_RULES.get((norm_crop, norm_disease))

    if rule is None:
        reason = UNSUPPORTED_DISEASE_REASONS.get((norm_crop, norm_disease))
        limitations = (
            reason
            if reason is not None
            else "Thresholds are not fabricated when curated rules are unavailable."
        )
        return EnvironmentalRiskResult(
            crop_code=norm_crop,
            disease_name=norm_disease,
            risk_level="unknown",
            rule_available=False,
            is_environmental_suitability_only=True,
            contributing_factors=(),
            summary=(
                f"No validated environmental risk rule is configured for "
                f"'{norm_disease}' on '{norm_crop}'."
            ),
            rule_source=None,
            limitations=limitations,
            disclaimer=ENVIRONMENTAL_RISK_DISCLAIMER,
        )

    if temperature_c is None or relative_humidity_percent is None or precipitation_mm is None:
        return EnvironmentalRiskResult(
            crop_code=norm_crop,
            disease_name=norm_disease,
            risk_level="unknown",
            rule_available=True,
            is_environmental_suitability_only=True,
            contributing_factors=("Required weather observation fields were unavailable.",),
            summary=(
                f"Environmental suitability for '{norm_disease}' on '{norm_crop}' cannot be "
                "assessed without temperature, humidity, and precipitation data."
            ),
            rule_source=rule.source,
            limitations=rule.limitations,
            disclaimer=ENVIRONMENTAL_RISK_DISCLAIMER,
        )

    level, factors = _evaluate_rule(
        rule,
        temperature_c=temperature_c,
        relative_humidity_percent=relative_humidity_percent,
        precipitation_mm=precipitation_mm,
    )
    return EnvironmentalRiskResult(
        crop_code=norm_crop,
        disease_name=norm_disease,
        risk_level=level,
        rule_available=True,
        is_environmental_suitability_only=True,
        contributing_factors=factors,
        summary=(
            f"Current weather conditions indicate {level} environmental suitability and may "
            f"favour '{norm_disease}' on '{norm_crop}'."
        ),
        rule_source=rule.source,
        limitations=rule.limitations,
        disclaimer=ENVIRONMENTAL_RISK_DISCLAIMER,
    )
