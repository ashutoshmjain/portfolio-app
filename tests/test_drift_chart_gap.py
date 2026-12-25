"""Headless acceptance tests for drift chart gap honesty (prompts/drift-chart-gap-spec.md).

Verifies:
- Owner case: Jan-1 baseline $4,526,000 + first logged close Oct 13 -> actual polyline starts
  Oct 13 (no solid Jan-Oct slope), baseline_point is a dot at Jan-1, gap note 'no closes logged Jan–Oct',
  standard is one segment Jan-1 -> today.
- Full-year log case: closes from January -> continuous actual line, gap is None.
- Drift-unknown case: Oct 13..Dec 24 closes only -> no baseline_point, no standard, gap is None.
- Surface parity across local_app, main.py (web demo), and FOR-MUSE.md.
"""

import os
import tempfile
import unittest
from pathlib import Path

import local_app
import main as web_demo_main
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent


class TestDriftChartGap(unittest.TestCase):
    def test_owner_case_jan1_baseline_first_close_oct13_has_gap_no_solid_slope(self):
        rows = [
            {
                "date": "2026-01-01",
                "liquid": 3595000.0,
                "home": 931000.0,
                "actual_total": 4526000.0,
                "standard_total": 4526000.0,
            },
            {
                "date": "2026-10-13",
                "liquid": 3687711.0,
                "home": 931000.0,
                "actual_total": 4618711.0,
                "standard_total": 4400000.0,
            },
            {
                "date": "2026-12-24",
                "liquid": 3243155.0,
                "home": 931000.0,
                "actual_total": 4174155.0,
                "standard_total": 4180000.0,
            },
        ]
        s = pc.drift_chart_series(
            rows,
            year=2026,
            today_standard_total=4178000.0,
            today_date="2026-12-25",
            today_actual_total=4174155.0,
        )
        # Actual polyline starts at Oct 13 (baseline Jan-1 is NOT in actual_dates!)
        self.assertEqual(s["actual_dates"], ["2026-10-13", "2026-12-24", "2026-12-25"])
        self.assertNotIn("2026-01-01", s["actual_dates"])
        # Baseline is a distinct dot at Jan-1 $4,526,000
        self.assertEqual(s["baseline_point"], {"date": "2026-01-01", "value": 4526000.0})
        # Gap note derived from actual dates
        self.assertIsNotNone(s["gap"])
        self.assertEqual(s["gap"]["start_date"], "2026-01-01")
        self.assertEqual(s["gap"]["end_date"], "2026-10-13")
        self.assertEqual(s["gap"]["note"], "no closes logged Jan–Oct")
        # Standard is one segment anchored at baseline dot -> today
        self.assertEqual(s["standard_dates"], ["2026-01-01", "2026-12-25"])
        self.assertEqual(s["standard"], [4526000.0, 4178000.0])

        # Dec Y-1 baseline with first close Oct 13 also labels Jan–Oct
        dec_rows = [dict(rows[0], date="2025-12-30"), rows[1], rows[2]]
        s_dec = pc.drift_chart_series(
            dec_rows,
            year=2026,
            today_standard_total=4178000.0,
            today_date="2026-12-25",
        )
        self.assertEqual(s_dec["baseline_point"]["date"], "2025-12-30")
        self.assertEqual(s_dec["actual_dates"], ["2026-10-13", "2026-12-24"])
        self.assertEqual(s_dec["gap"]["note"], "no closes logged Jan–Oct")

    def test_full_year_log_case_continuous_actual_no_gap(self):
        sample_drift = ROOT / "web_demo" / "sample_data" / "drift_log.csv"
        rows = pc.load_drift_log(str(sample_drift))
        s = pc.drift_chart_series(
            rows,
            year=2026,
            today_standard_total=1580000.0,
            today_date="2026-12-25",
            today_actual_total=1598000.0,
        )
        # Continuous actual line starting at Jan 2
        self.assertEqual(s["actual_dates"][0], "2026-01-02")
        self.assertEqual(s["actual_dates"][-1], "2026-12-25")
        self.assertEqual(len(s["actual_dates"]), len(rows) + 1)
        self.assertEqual(s["baseline_point"], {"date": "2026-01-02", "value": 1460000.0})
        self.assertIsNone(s["gap"])
        self.assertEqual(s["standard_dates"], ["2026-01-02", "2026-12-25"])
        self.assertEqual(s["standard"], [1460000.0, 1580000.0])

    def test_drift_unknown_case_actual_closes_only_no_baseline_or_standard(self):
        rows = [
            {
                "date": "2026-10-13",
                "liquid": 3687711.0,
                "home": 931000.0,
                "actual_total": 4618711.0,
                "standard_total": 4618711.0,
            },
            {
                "date": "2026-12-24",
                "liquid": 3243155.0,
                "home": 931000.0,
                "actual_total": 4174155.0,
                "standard_total": 4341588.0,
            },
        ]
        s = pc.drift_chart_series(rows, year=2026)
        self.assertEqual(s["actual_dates"], ["2026-10-13", "2026-12-24"])
        self.assertIsNone(s["baseline_point"])
        self.assertEqual(s["standard_dates"], [])
        self.assertEqual(s["standard"], [])
        self.assertIsNone(s["gap"])

    def test_surfaces_and_docs_share_semantics(self):
        # 1) Local web UI emits gap metadata on owner-case drift log
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            (dd / "drift_log.csv").write_text(
                "date,liquid,home,actual_total,standard_total\n"
                "2026-01-01,3595000,931000,4526000,4526000\n"
                "2026-10-13,3687711,931000,4618711,4400000\n",
                encoding="utf-8",
            )
            store = local_app.LocalStore(dd)
            dash = store.build_dashboard()
            ch = dash["drift"]["chart"]
            self.assertEqual(ch["baseline_point"], {"date": "2026-01-01", "value": 4526000.0})
            self.assertNotIn("2026-01-01", ch["actual_dates"])
            self.assertEqual(ch["gap"]["note"], "no closes logged Jan–Oct")

        # 2) Web demo emits drift_chart with gap=None on full-year sample log
        bundle = web_demo_main.load_sample_bundle()
        payload = web_demo_main.compute_view_payload(
            bundle["lots"], bundle["prices"], bundle["home_value"], bundle
        )
        dc = payload["drift_chart"]
        self.assertIsNone(dc["gap"])
        self.assertEqual(dc["baseline_point"]["date"], "2026-01-02")
        self.assertEqual(dc["actual_dates"][0], "2026-01-02")

        # 3) FOR-MUSE.md documents the gap-honesty rule
        muse_md = (ROOT / "FOR-MUSE.md").read_text(encoding="utf-8")
        self.assertIn("no closes logged", muse_md)
        self.assertIn("solid interpolation", muse_md.lower())


if __name__ == "__main__":
    unittest.main()
