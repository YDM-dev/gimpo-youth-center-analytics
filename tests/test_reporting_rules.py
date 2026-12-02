import pandas as pd
import pytest
from preprocess_logs import clean_log


def row(start, end, **kwargs):
    return clean_log(pd.DataFrame({"check_in": [start], "check_out": [end], "purpose": ["스터디"]}), **kwargs).iloc[0]


def test_closing_time_correction():
    r = row("2026-03-01 13:00", None, closing_time="21:00")
    assert pd.isna(r.check_out) and pd.isna(r.observed_minutes)
    assert r.reported_checkout == pd.Timestamp("2026-03-01 21:00")
    assert r.checkout_adjusted and r.report_minutes == 480
    assert r.quality_status == "closing_time_adjusted"


def test_closing_time_does_not_replace_existing():
    r = row("2026-03-01 13:00", "2026-03-01 14:00", closing_time="21:00")
    assert not r.checkout_adjusted and r.report_minutes == 60


@pytest.mark.parametrize("start,end", [("2026-03-01 22:00", None), ("2026-03-01 08:00", None), ("2026-03-01 13:00", "bad")])
def test_correction_requires_valid_interval(start, end):
    r = row(start, end, closing_time="21:00")
    assert not r.checkout_adjusted and pd.isna(r.report_minutes)


@pytest.mark.parametrize("end,status", [("2026-03-01 21:00", "valid"), ("2026-03-01 21:01", "excessive_duration")])
def test_duration_boundary(end, status):
    r = row("2026-03-01 09:00", end)
    assert r.quality_status == status
    if status != "valid":
        assert pd.isna(r.report_minutes)


@pytest.mark.parametrize("kwargs", [{"closing_time": "25:00"}, {"max_stay_minutes": 0}])
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        row("2026-03-01 09:00", None, **kwargs)
