"""Rough A-weighted noise estimate at home. A heuristic, not a calibrated model."""
from __future__ import annotations

import math

from .geo import Aircraft

D_REF = 300.0          # reference distance, metres
ABSORB_DB_PER_KM = 2.0  # atmospheric absorption, A-weighted ballpark

# Level in dBA at 300 m directly beneath, by rough class. Tunable in config.
CLASS_LEVEL = {
    "heavy": 100.0,
    "jet": 94.0,
    "bizjet": 88.0,
    "turboprop": 88.0,
    "helicopter": 92.0,
    "light": 80.0,
    "unknown": 90.0,
}

HEAVY_TYPES = {"B744", "B748", "B77W", "B77L", "B772", "B773", "B788", "B789", "B78X",
               "A332", "A333", "A338", "A339", "A359", "A35K", "A388", "A346", "B763", "B764"}
TURBOPROPS = {"AT72", "AT76", "AT75", "DH8D", "DH8C", "DH8A", "DH8B", "E120", "SF34", "B190", "C208", "PC12"}


def classify(ac: Aircraft) -> str:
    t = ac.type_code.upper()
    if t in HEAVY_TYPES or ac.category in ("A5", "A4"):
        return "heavy" if t in HEAVY_TYPES or ac.category == "A5" else "jet"
    if ac.category == "A7" or t.startswith(("R22", "R44", "EC", "AS3", "H60", "B06", "B407")):
        return "helicopter"
    if t in TURBOPROPS:
        return "turboprop"
    if ac.category in ("A1", "A2") or t.startswith(("C1", "C2", "PA", "SR2", "DA4")):
        return "light"
    if ac.category == "A3" or t.startswith(("A3", "B73", "E1", "E2", "CRJ", "B72")):
        return "jet"
    return "unknown"


def level_dba(ac: Aircraft, slant_m: float, level_overrides: dict[str, float] | None = None) -> float:
    levels = {**CLASS_LEVEL, **(level_overrides or {})}
    base = levels[classify(ac)]
    d = max(slant_m, 50.0)
    return base - 20 * math.log10(d / D_REF) - ABSORB_DB_PER_KM * (d - D_REF) / 1000.0


def severity(outdoor_dba: float, indoor_reduction: float, thresholds: tuple[float, float]) -> str:
    """Return 'quiet' | 'noticeable' | 'loud' based on outdoor level and thresholds (dBA)."""
    _ = indoor_reduction
    lo, hi = thresholds
    if outdoor_dba >= hi:
        return "loud"
    if outdoor_dba >= lo:
        return "noticeable"
    return "quiet"
