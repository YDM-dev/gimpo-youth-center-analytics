import copy
from datetime import time
from pathlib import Path
import sys

import pandas as pd
import pytest

from metrics import compare_periods, load_aggregates, validate_aggregates
from preprocess_logs import clean_log, prepare_workbooks


def sample(check_in="2026-03-01 09:00", check_out="2026-03-01 09:05", purpose="스터디"):
    return pd.DataFrame({"check_in": [check_in], "check_out": [check_out], "purpose": [purpose]})


@pytest.mark.parametrize("value", ["invalid", "09:00", 0.5, time(9), "2026-02-30 10:00", "2026-03-01T10:00:00+09:00"])
def test_invalid_timestamp_format(value):
    row = clean_log(sample(check_out=value)).iloc[0]
    assert row.quality_status == "invalid_checkout_format"
    assert pd.isna(row.observed_minutes)


def test_excel_serial_timestamp():
    row = clean_log(sample(check_in=45000.5, check_out=45000.75)).iloc[0]
    assert row.quality_status == "valid"
    assert row.observed_minutes == 360
    assert row.check_in.year == 2023


def test_quality_and_purpose_independent():
    row = clean_log(sample(check_out=None, purpose="출력")).iloc[0]
    assert row.quality_status == "missing_checkout"
    assert row.visit_category == "utility"
    assert pd.isna(row.is_short_visit)


def test_short_visit_boundary():
    assert not clean_log(sample()).iloc[0].is_short_visit
    assert clean_log(sample(check_out="2026-03-01 09:04")).iloc[0].is_short_visit


@pytest.mark.parametrize("months", [(), (3, 3, 4), (3, 5), (6, 3), (13,), (True,), (3.0,)])
def test_invalid_comparison_period(months):
    with pytest.raises(ValueError):
        compare_periods(load_aggregates(), months=months)


@pytest.mark.parametrize("change", ["month", "fractional_residence", "residence_total", "duplicate_zone", "rate", "missing_baseline"])
def test_invalid_aggregate(change):
    payload = copy.deepcopy(load_aggregates())
    if change == "month":
        payload["monthly"]["2025"].append({"month": 13, "visitors": 0, "enrollments": 0})
    elif change == "fractional_residence":
        payload["residence_2025_mar_oct"][0]["count"] += .5
    elif change == "residence_total":
        payload["residence_2025_mar_oct"][0]["count"] += 1
    elif change == "duplicate_zone":
        payload["residence_2025_mar_oct"][0]["zone"] = payload["residence_2025_mar_oct"][1]["zone"]
    elif change == "rate":
        payload["reported_rates"]["2025_completion"]["percent"] = 101
    else:
        payload["monthly"]["2025"].pop()
    with pytest.raises(ValueError):
        validate_aggregates(payload)


def test_zero_baseline():
    payload = load_aggregates()
    payload["monthly"]["2025"][0]["visitors"] = 0
    assert compare_periods(payload, months=(1,))["visitors"]["ratio"] is None


def test_multiple_workbooks(tmp_path):
    sample().to_excel(tmp_path / "a.xlsx", index=False)
    sample().rename(columns={"check_in": "입실시간", "check_out": "퇴실시간", "purpose": "이용목적"}).to_excel(tmp_path / "b.xlsx", index=False)
    output = tmp_path / "result.csv"
    report = prepare_workbooks(tmp_path, output)
    assert report["total_rows"] == 2
    assert report["quality_status_counts"] == {"valid": 2}
    assert pd.read_csv(output)["source_batch"].nunique() == 2


def test_empty_workbook(tmp_path):
    sample().iloc[:0].to_excel(tmp_path / "empty.xlsx", index=False)
    with pytest.raises(ValueError, match="No attendance rows"):
        prepare_workbooks(tmp_path, tmp_path / "result.csv")


def test_duplicate_schema_alias():
    frame = sample().assign(입실시간="2026-03-01 09:00")
    with pytest.raises(ValueError, match="Duplicate columns"):
        clean_log(frame)


def test_synthetic_demo(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from run_demo import run_demo
    report = run_demo(tmp_path)
    assert report["total_rows"] == 8
    assert report["quality_status_counts"] == {"valid": 4, "closing_time_adjusted": 1, "invalid_time_order": 1, "invalid_checkout_format": 1, "excessive_duration": 1}
    assert sum(row["records"] for row in report["monthly_site_counts"]) == 8
    assert (tmp_path / "data_quality_report.png").is_file()
