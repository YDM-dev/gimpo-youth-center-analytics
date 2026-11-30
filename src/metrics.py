"""Aggregate loading and like-for-like operating metrics."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd


DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "aggregates.json"


def load_aggregates(path: str | Path = DEFAULT_DATA) -> dict:
    with Path(path).open(encoding="utf-8") as handle:
        payload = json.load(handle)

    validate_aggregates(payload)
    return payload


def validate_aggregates(payload: dict) -> None:
    monthly = payload["monthly"]
    if not {"2025", "2026"}.issubset(monthly):
        raise ValueError("Required baseline and comparison years are missing")
    for year, rows in monthly.items():
        if not rows or any(type(row.get("month")) is not int or not 1 <= row["month"] <= 12 for row in rows):
            raise ValueError(f"Invalid month range or type: {year}")
        frame = pd.DataFrame(rows)
        if not {"month", "visitors", "enrollments"}.issubset(frame):
            raise ValueError(f"Missing monthly columns for {year}")
        if frame["month"].duplicated().any() or not frame["month"].is_monotonic_increasing:
            raise ValueError(f"Duplicate or unordered month in {year}")
        if frame["month"].tolist() != list(range(1, len(frame) + 1)):
            raise ValueError(f"Months must form a sequence from January: {year}")
        if frame[["visitors", "enrollments"]].isna().any().any():
            raise ValueError(f"Missing counts in {year}")
        if (frame[["visitors", "enrollments"]].lt(0)).any().any():
            raise ValueError(f"Negative counts in {year}")
        if not all(pd.api.types.is_integer_dtype(frame[col]) for col in ("visitors", "enrollments")):
            raise ValueError(f"Counts must be integers: {year}")

    if len(monthly["2025"]) != 12 or len(monthly["2026"]) < 6:
        raise ValueError("Expected full 2025 baseline and January–June 2026 coverage")
    residence = pd.DataFrame(payload["residence_2025_mar_oct"])
    if not {"zone", "count"}.issubset(residence):
        raise ValueError("Missing residence columns")
    if any(not isinstance(zone, str) or not zone.strip() for zone in residence["zone"]) or residence["zone"].duplicated().any():
        raise ValueError("Invalid or duplicate residence zone")
    if any(type(row["count"]) is not int or row["count"] < 0 for row in payload["residence_2025_mar_oct"]):
        raise ValueError("Residence counts must be non-negative integers")
    expected = sum(row["visitors"] for row in monthly["2025"] if 3 <= row["month"] <= 10)
    if expected <= 0 or int(residence["count"].sum()) != expected:
        raise ValueError("Residence counts do not match March–October visit totals")
    for key, rate in payload["reported_rates"].items():
        value = rate.get("percent")
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError(f"Invalid reported rate: {key}")
        if not all(isinstance(rate.get(field), str) and rate[field].strip() for field in ("period", "basis")):
            raise ValueError(f"Missing rate provenance: {key}")


def validate_months(months: tuple[int, ...]) -> None:
    if not months:
        raise ValueError("Comparison period cannot be empty")
    if any(type(month) is not int or not 1 <= month <= 12 for month in months):
        raise ValueError("Months must be integers from 1 to 12")
    if len(months) != len(set(months)):
        raise ValueError("Duplicate comparison months")
    if tuple(months) != tuple(range(min(months), max(months) + 1)):
        raise ValueError("Comparison months must be ordered and continuous")


def monthly_frame(payload: dict, year: int) -> pd.DataFrame:
    return pd.DataFrame(payload["monthly"][str(year)]).copy()


def compare_periods(payload: dict, *, months: tuple[int, ...]) -> dict:
    """Compare identical calendar months; never mix annual and interim rates."""
    validate_months(months)
    years = {year: monthly_frame(payload, year).set_index("month") for year in (2025, 2026)}
    missing = [month for year, df in years.items() for month in months if month not in df.index]
    if missing:
        raise ValueError(f"Unavailable comparison months: {sorted(set(missing))}")

    result = {"period": f"{min(months):02d}-{max(months):02d}"}
    for metric in ("visitors", "enrollments"):
        baseline = int(years[2025].loc[list(months), metric].sum())
        current = int(years[2026].loc[list(months), metric].sum())
        result[metric] = {
            "2025": baseline,
            "2026": current,
            "ratio": round(current / baseline, 4) if baseline else None,
        }
    return result


def kpi_summary(payload: dict) -> dict:
    return {
        "mar_may": compare_periods(payload, months=(3, 4, 5)),
        "jan_may": compare_periods(payload, months=(1, 2, 3, 4, 5)),
        "mar_jun": compare_periods(payload, months=(3, 4, 5, 6)),
        "reported_rates": payload["reported_rates"],
        "note": "Only monthly counts are recomputed. Reported rates use different periods and are not causal evidence.",
    }
