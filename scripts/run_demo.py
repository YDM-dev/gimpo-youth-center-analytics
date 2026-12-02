"""Run a synthetic, multi-site attendance workflow. No operational data is read."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from preprocess_logs import prepare_workbooks


def run_demo(output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        # Two explicitly mapped example schemas; these are not actual site exports.
        pd.DataFrame({
            "check_in": ["2026-03-04 11:00", "2026-03-04 14:15", "2026-03-04 19:15"],
            "check_out": ["2026-03-04 12:30", None, "2026-03-04 19:20"],
            "purpose": ["스터디", "상담", "출력"], "site": ["본원"] * 3,
        }).to_excel(root / "01_demo.xlsx", index=False)
        pd.DataFrame({
            "입실시간": ["2026-03-05 09:10", "2026-03-05 10:10", "2026-04-01 10:00", "2026-04-01 12:00", "2026-04-02 08:00"],
            "퇴실시간": ["2026-03-05 09:05", "2026-03-05 10:13", "invalid", "2026-04-01 13:00", "2026-04-02 21:00"],
            "이용목적": ["프로그램", "대여", "출력", "프로그램", "스터디"], "거점": ["외곽"] * 5,
        }).to_excel(root / "02_demo.xlsx", index=False)
        csv_path = root / "processed.csv"
        stats = prepare_workbooks(root, csv_path, closing_time="21:00", max_stay_minutes=720)
        frame = pd.read_csv(csv_path, parse_dates=["check_in", "check_out"])
        valid = frame[frame["report_minutes"].notna()]
        grouped = (frame.assign(month=frame["check_in"].dt.strftime("%Y-%m"),
                                valid_duration=frame["report_minutes"].notna().astype(int))
                   .groupby(["month", "site"], dropna=False)
                   .agg(records=("quality_status", "size"), valid_duration_records=("valid_duration", "sum"))
                   .reset_index())
        report = {
            "dataset": "synthetic demonstration only; not Gimpo operational records",
            "total_rows": stats["total_rows"],
            "closing_time_example": "21:00",
            "max_stay_minutes": 720,
            "checkout_adjusted": stats["checkout_adjusted"],
            "quality_status_counts": stats["quality_status_counts"],
            "visit_category_counts": stats["visit_category_counts"],
            "valid_duration_percent": round(100 * len(valid) / len(frame), 2),
            "monthly_site_counts": grouped.to_dict(orient="records"),
        }
        (output_dir / "data_quality_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # Save only synthetic examples and aggregate counts, never private records.
        frame.to_json(output_dir / "synthetic_processed_logs.json", orient="records", force_ascii=False, date_format="iso", indent=2)
        fig, ax = plt.subplots(figsize=(8.5, 4.2), dpi=150)
        counts = report["quality_status_counts"]
        labels = list(counts)
        bars = ax.barh(labels, [counts[label] for label in labels], color=["#0F766E" if label in {"valid", "closing_time_adjusted"} else "#94A3B8" for label in labels])
        ax.bar_label(bars, padding=4)
        ax.set_xlim(0, max(counts.values()) + 1)
        ax.invert_yaxis()
        ax.set_xlabel("Records")
        ax.set_title("Attendance data quality | Synthetic demo only", loc="left", fontweight="bold")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(output_dir / "data_quality_report.png", bbox_inches="tight")
        plt.close(fig)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/demo"))
    args = parser.parse_args()
    print(json.dumps(run_demo(args.output_dir), ensure_ascii=False, indent=2))
