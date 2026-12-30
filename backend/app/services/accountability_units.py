"""Deterministic unit compatibility and physical quantity normalization helpers."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.services.commitment_validation import normalize_unit


@dataclass(frozen=True)
class UnitConversionResult:
    """Result of comparing two canonical units."""

    compatible: bool
    canonical_expected: str | None
    canonical_reported: str | None
    reported_in_expected_unit: Decimal | None
    reason: str | None = None


# Maps canonical unit -> (dimension_family, multiplier_to_base)
_CONVERSION_TABLE: dict[str, tuple[str, Decimal]] = {
    "m": ("length", Decimal("1")),
    "km": ("length", Decimal("1000")),
    "m2": ("area", Decimal("1")),
    "acres": ("area", Decimal("4046.8564224")),
    "hectares": ("area", Decimal("10000")),
    "km2": ("area", Decimal("1000000")),
    "g": ("mass", Decimal("0.001")),
    "kg": ("mass", Decimal("1")),
    "tonnes": ("mass", Decimal("1000")),
    "liters": ("volume", Decimal("1")),
    "kL": ("volume", Decimal("1000")),
    "m3": ("volume", Decimal("1000")),
    "KLD": ("flow_daily", Decimal("1")),
    "MLD": ("flow_daily", Decimal("1000")),
    "TPD": ("mass_daily", Decimal("1")),
    "TPA": ("mass_annual", Decimal("1")),
    "W": ("power", Decimal("0.001")),
    "kW": ("power", Decimal("1")),
    "MW": ("power", Decimal("1000")),
    "kWh": ("energy", Decimal("1")),
    "MWh": ("energy", Decimal("1000")),
    "trees": ("plantation_stems", Decimal("1")),
    "saplings": ("plantation_stems", Decimal("1")),
    "%": ("percentage", Decimal("1")),
    "mg/L": ("concentration_liquid", Decimal("1")),
    "mg/Nm3": ("concentration_gas", Decimal("1")),
    "ug/m3": ("concentration_air", Decimal("1")),
    "ppm": ("concentration_ppm", Decimal("1")),
    "dB(A)": ("noise_dba", Decimal("1")),
    "dB": ("noise_db", Decimal("1")),
    "days": ("duration", Decimal("1")),
    "months": ("duration_months", Decimal("1")),
    "years": ("duration_years", Decimal("1")),
}


def compare_units_and_convert(
    expected_unit: str | None,
    reported_value: Decimal | None,
    reported_unit: str | None,
) -> UnitConversionResult:
    """Deterministically verify unit compatibility and convert reported quantity if comparable."""
    canon_exp, _ = normalize_unit(expected_unit)
    canon_rep, _ = normalize_unit(reported_unit)

    if canon_exp is None or canon_rep is None:
        return UnitConversionResult(
            compatible=False,
            canonical_expected=canon_exp,
            canonical_reported=canon_rep,
            reported_in_expected_unit=None,
            reason="missing_unit_for_comparison",
        )

    if canon_exp.lower() == canon_rep.lower():
        return UnitConversionResult(
            compatible=True,
            canonical_expected=canon_exp,
            canonical_reported=canon_rep,
            reported_in_expected_unit=reported_value,
            reason=None,
        )

    exp_spec = _CONVERSION_TABLE.get(canon_exp)
    rep_spec = _CONVERSION_TABLE.get(canon_rep)
    if exp_spec is None or rep_spec is None:
        return UnitConversionResult(
            compatible=False,
            canonical_expected=canon_exp,
            canonical_reported=canon_rep,
            reported_in_expected_unit=None,
            reason="unrecognized_or_incompatible_units",
        )

    exp_family, exp_mult = exp_spec
    rep_family, rep_mult = rep_spec
    if exp_family != rep_family:
        return UnitConversionResult(
            compatible=False,
            canonical_expected=canon_exp,
            canonical_reported=canon_rep,
            reported_in_expected_unit=None,
            reason=f"incompatible_unit_families:{exp_family}!={rep_family}",
        )

    if reported_value is None:
        return UnitConversionResult(
            compatible=True,
            canonical_expected=canon_exp,
            canonical_reported=canon_rep,
            reported_in_expected_unit=None,
            reason=None,
        )

    converted = ((reported_value * rep_mult) / exp_mult).quantize(Decimal("0.000001"))
    return UnitConversionResult(
        compatible=True,
        canonical_expected=canon_exp,
        canonical_reported=canon_rep,
        reported_in_expected_unit=converted,
        reason=None,
    )
