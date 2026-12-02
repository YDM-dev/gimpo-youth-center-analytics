"""Attendance-log standardization and configurable daily quality checks."""

from __future__ import annotations

import argparse
import re
from datetime import date, datetime, time
from numbers import Real
from pathlib import Path

import numpy as np
import pandas as pd

# Explicit allowlist prevents additional columns (including free-text PII) from leaking.
REQUIRED = {"check_in", "check_out", "purpose"}
OPTIONAL = {"site"}
UTILITY_PURPOSES = {"출력", "대여"}
# Open-text location labels are not exported. Add a known site only after schema review.
KNOWN_SITES = {"본원", "외곽", "하성", "통진", "고촌", "장기", "양촌", "운양", "구래"}


# Explicit aliases for the example workbooks. No fuzzy matching of unknown headers.
COLUMN_ALIASES = {"입실시간": "check_in", "퇴실시간": "check_out", "이용목적": "purpose", "거점": "site"}


def standardize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    renamed = frame.rename(columns=COLUMN_ALIASES)
    if renamed.columns.duplicated().any():
        raise ValueError("Duplicate columns after schema mapping")
    return renamed


def parse_timestamp(value):
    """Return (timestamp, status). Time-only values have no reliable date.

    Numeric Excel serials are interpreted using the 1900 date system (serial >= 61).
    Workbooks using the 1904 system are handled by openpyxl for date-formatted cells;
    unformatted numeric 1904 serials are outside this input contract.
    """
    if pd.isna(value) or (isinstance(value, str) and not value.strip()):
        return pd.NaT, "missing"
    try:
        if isinstance(value, Real) and not isinstance(value, (bool, np.bool_)):
            if not np.isfinite(value) or not 61 <= value <= 132000:
                return pd.NaT, "parse_error"
            ts = pd.to_datetime(value, unit="D", origin="1899-12-30")
            ts = ts.round("ms")
        elif isinstance(value, (datetime, date, np.datetime64, pd.Timestamp)):
            ts = pd.Timestamp(value)
        elif isinstance(value, str) and re.fullmatch(
            r"\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?)?", value.strip()
        ):
            ts = pd.Timestamp(value.strip())
        else:
            return pd.NaT, "parse_error"
        if pd.isna(ts) or ts.tzinfo is not None:
            return pd.NaT, "parse_error"
        return ts.as_unit("ns"), "valid"
    except (ValueError, TypeError, OverflowError):
        return pd.NaT, "parse_error"


def parse_column(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    parsed = [parse_timestamp(value) for value in values]
    return (pd.Series([v[0] for v in parsed], index=values.index, dtype="datetime64[ns]"),
            pd.Series([v[1] for v in parsed], index=values.index, dtype="object"))


def clean_log(frame: pd.DataFrame, *, source_label: str = "workbook_001", short_visit_min: int = 5, closing_time: str | None = None, max_stay_minutes: int = 720) -> pd.DataFrame:
    frame = standardize_columns(frame)
    missing = REQUIRED - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    if not isinstance(short_visit_min, int) or isinstance(short_visit_min, bool) or short_visit_min < 0:
        raise ValueError("short_visit_min must be non-negative")

    if not isinstance(max_stay_minutes, int) or isinstance(max_stay_minutes, bool) or max_stay_minutes <= 0:
        raise ValueError("max_stay_minutes must be positive")
    if closing_time is not None:
        if not isinstance(closing_time, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", closing_time):
            raise ValueError("closing_time must use HH:MM")
        cutoff = time.fromisoformat(closing_time)

    # No names, personal identifiers, dates of birth, contact details, or notes are retained.
    fields = sorted(REQUIRED | (OPTIONAL & set(frame.columns)))
    result = frame.loc[:, fields].copy()
    result["source_batch"] = source_label
    result["source_row"] = np.arange(2, len(result) + 2)
    result["check_in"], result["checkin_parse_status"] = parse_column(result["check_in"])
    result["check_out"], result["checkout_parse_status"] = parse_column(result["check_out"])

    # Restrict open-ended purpose text to known categories. The original value is discarded.
    purpose = result["purpose"].fillna("").astype(str).str.strip()
    known_purposes = {"프로그램", "스터디", "대관", "출력", "대여", "상담", "기타"}
    result["purpose"] = purpose.where(purpose.isin(known_purposes), "기타")
    if "site" in result:
        site = result["site"].fillna("").astype(str).str.strip()
        result["site"] = site.where(site.isin(KNOWN_SITES), "기타")

    # Preserve the parsed source time and record corrections separately.
    result["reported_checkout"] = result["check_out"].copy()
    result["checkout_adjusted"] = False
    if closing_time is not None:
        candidate = result["check_in"].dt.normalize() + pd.Timedelta(hours=cutoff.hour, minutes=cutoff.minute)
        candidate_minutes = (candidate - result["check_in"]).dt.total_seconds() / 60
        eligible = (result["checkout_parse_status"].eq("missing") & result["checkin_parse_status"].eq("valid")
                    & candidate_minutes.ge(0) & candidate_minutes.le(max_stay_minutes))
        result.loc[eligible, "reported_checkout"] = candidate.loc[eligible]
        result.loc[eligible, "checkout_adjusted"] = True
    minutes = (result["reported_checkout"] - result["check_in"]).dt.total_seconds() / 60
    missing_checkin = result["check_in"].isna()
    missing_checkout = result["reported_checkout"].isna()
    reversed_times = minutes.lt(0)
    excessive = minutes.gt(max_stay_minutes)
    valid_duration = ~(missing_checkin | missing_checkout | reversed_times | excessive)
    result["report_minutes"] = minutes.where(valid_duration).astype("Float64")
    result["observed_minutes"] = result["report_minutes"].where(~result["checkout_adjusted"])
    result["quality_status"] = np.select(
        [result["checkin_parse_status"].eq("missing"),
         result["checkin_parse_status"].eq("parse_error"),
         result["checkout_parse_status"].eq("parse_error"), missing_checkout,
         reversed_times, excessive, result["checkout_adjusted"]],
        ["missing_checkin", "invalid_checkin_format", "invalid_checkout_format", "missing_checkout",
         "invalid_time_order", "excessive_duration", "closing_time_adjusted"], default="valid",
    )
    categories = {"프로그램": "program", "스터디": "study", "상담": "consultation",
                  "대관": "space_rental", "출력": "utility", "대여": "utility", "기타": "other"}
    result["visit_category"] = result["purpose"].map(categories)
    result["is_short_visit"] = result["report_minutes"].lt(short_visit_min).astype("boolean")
    result["visit_type"] = np.select(
        [missing_checkin, result["checkout_parse_status"].eq("parse_error"), missing_checkout,
         reversed_times, excessive, result["purpose"].isin(UTILITY_PURPOSES),
         result["is_short_visit"].fillna(False).to_numpy(dtype=bool)],
        ["invalid_checkin", "invalid_checkout_format", "missing_checkout", "invalid_time_order", "excessive_duration", "utility_visit", "short_visit"],
        default="regular_visit",
    )
    return result


def prepare_workbooks(input_dir: Path, output_file: Path, *, short_visit_min: int = 5, closing_time: str | None = None, max_stay_minutes: int = 720) -> dict:
    files = sorted(path for path in input_dir.glob("*.xlsx") if not path.name.startswith("~$"))
    if not files:
        raise FileNotFoundError(f"No .xlsx workbooks found in {input_dir}")
    rows = []
    for index, path in enumerate(files, 1):
        frame = pd.read_excel(path, engine="openpyxl")
        rows.append(clean_log(frame, source_label=f"batch_{index:03d}", short_visit_min=short_visit_min, closing_time=closing_time, max_stay_minutes=max_stay_minutes))
    merged = pd.concat(rows, ignore_index=True)
    if merged.empty:
        raise ValueError("No attendance rows found in workbooks")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(output_file, index=False, encoding="utf-8-sig")
    return {
        "total_rows": len(merged),
        "checkout_adjusted": int(merged["checkout_adjusted"].sum()),
        "excessive_duration": int(merged["quality_status"].eq("excessive_duration").sum()),
        "missing_checkout": int((merged["visit_type"] == "missing_checkout").sum()),
        "invalid_time_order": int((merged["visit_type"] == "invalid_time_order").sum()),
        "short_visits": int((merged["visit_type"] == "short_visit").sum()),
        "utility_visits": int((merged["visit_type"] == "utility_visit").sum()),
        "quality_status_counts": {str(k): int(v) for k, v in merged["quality_status"].value_counts().items()},
        "visit_category_counts": {str(k): int(v) for k, v in merged["visit_category"].value_counts().items()},
        "note": "Row-level output is private. Review schema and authority before any external use.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/private"))
    parser.add_argument("--output", type=Path, default=Path("data/private/processed_logs.csv"))
    parser.add_argument("--short-visit-min", type=int, default=5)
    parser.add_argument("--closing-time", help="Daily closing cutoff HH:MM for missing checkout correction")
    parser.add_argument("--max-stay-minutes", type=int, default=720)
    args = parser.parse_args()
    stats = prepare_workbooks(args.input_dir, args.output, short_visit_min=args.short_visit_min, closing_time=args.closing_time, max_stay_minutes=args.max_stay_minutes)
    print(f"Local preprocessing: {stats}")


if __name__ == "__main__":
    main()
