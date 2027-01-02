"""Headless acceptance tests for drift chart gap honesty & logged standard closes
(prompts/drift-chart-gap-spec.md + prompts/drift-chart-logged-standard-spec.md).

Verifies:
- Owner case: Jan-1 baseline $4,526,000 + logged closes Oct 13..Dec 25 -> actual AND
  standard both plot logged closes (real wiggles, standard_source == 'logged'),
  baseline_point is a dot at Jan-1, gap caption 'No closes logged Jan 1 – Oct 13',
  no solid interpolation across the gap.
- No-logged-standard fallback case: baseline exists, logged closes lack standard_total ->
  standard_source == 'segment-fallback', straight baseline -> today segment, caption
  explicitly labels it as a fallback.
- Full-year log case: closes from January -> both actual and standard continuous from
  January, gap is None.
- Drift-unknown case: Oct 13..Dec 24 closes only -> no baseline_point, no standard,
  standard_source == 'none', gap is None.
- Surface parity across local_app, local_web/app.js, main.py, web_demo/static/app.js,
  and FOR-MUSE.md.
"""

import tempfile
import unittest
from pathlib import Path

import local_app
import main as web_demo_main
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent


class TestDriftChartGap(unittest.TestCase):
    def test_owner_case_logged_standard_wiggles_with_gap_and_baseline_dot(self):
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
                "date": "2026-11-15",
                "liquid": 3500000.0,
                "home": 931000.0,
                "actual_total": 4431000.0,
                "standard_total": 4460000.0,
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
        # Actual AND Standard plot strictly logged closes Oct 13..Dec 24 (real wiggles!)
        # Live Dec 25 is emitted separately in today_point + trailing_gap (no solid segment).
        self.assertEqual(
            s["actual_dates"],
            ["2026-10-13", "2026-11-15", "2026-12-24"],
        )
        self.assertEqual(
            s["standard_dates"],
            ["2026-10-13", "2026-11-15", "2026-12-24"],
        )
        self.assertEqual(
            s["standard"],
            [4400000.0, 4460000.0, 4180000.0],
        )
        self.assertEqual(s["today_point"], {"date": "2026-12-25", "actual": 4174155.0, "standard": 4178000.0})
        self.assertIsNotNone(s["trailing_gap"])
        self.assertEqual(s["trailing_gap"]["start_date"], "2026-12-24")
        self.assertEqual(s["trailing_gap"]["end_date"], "2026-12-25")
        self.assertEqual(s["standard_source"], "logged")
        self.assertNotIn("2026-01-01", s["actual_dates"])
        self.assertNotIn("2026-01-01", s["standard_dates"])
        # Baseline is a distinct dot at Jan-1 $4,526,000
        self.assertEqual(s["baseline_point"], {"date": "2026-01-01", "value": 4526000.0})
        # Gap caption derived from actual dates
        self.assertIsNotNone(s["gap"])
        self.assertEqual(s["gap"]["start_date"], "2026-01-01")
        self.assertEqual(s["gap"]["end_date"], "2026-10-13")
        self.assertEqual(s["gap"]["note"], "No closes logged Jan 1 – Oct 13")

    def test_no_logged_standard_uses_labelled_segment_fallback(self):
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
                "standard_total": 0.0,
            },
            {
                "date": "2026-12-24",
                "liquid": 3243155.0,
                "home": 931000.0,
                "actual_total": 4174155.0,
                "standard_total": None,
            },
        ]
        s = pc.drift_chart_series(
            rows,
            year=2026,
            today_standard_total=4178000.0,
            today_date="2026-12-25",
            today_actual_total=4174155.0,
        )
        self.assertEqual(s["standard_source"], "segment-fallback")
        self.assertEqual(s["standard_dates"], ["2026-01-01", "2026-12-25"])
        self.assertEqual(s["standard"], [4526000.0, 4178000.0])
        self.assertIn("fallback", s["standard_caption"].lower())
        self.assertIn("no logged standard", s["standard_caption"].lower())

    def test_full_year_log_case_both_lines_continuous_no_gap(self):
        sample_drift = ROOT / "web_demo" / "sample_data" / "drift_log.csv"
        rows = pc.load_drift_log(str(sample_drift))
        s = pc.drift_chart_series(
            rows,
            year=2026,
            today_standard_total=1580000.0,
            today_date="2026-12-25",
            today_actual_total=1598000.0,
        )
        self.assertEqual(s["actual_dates"][0], "2026-01-02")
        self.assertEqual(s["actual_dates"][-1], rows[-1]["date"])
        self.assertEqual(len(s["actual_dates"]), len(rows))
        self.assertEqual(s["standard_source"], "logged")
        self.assertEqual(s["standard_dates"], s["actual_dates"])
        self.assertEqual(s["standard"][0], 1460000.0)
        self.assertEqual(s["today_point"], {"date": "2026-12-25", "actual": 1598000.0, "standard": 1580000.0})
        self.assertIsNotNone(s["trailing_gap"])
        self.assertEqual(s["baseline_point"], {"date": "2026-01-02", "value": 1460000.0})
        self.assertIsNone(s["gap"])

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
        self.assertEqual(s["standard_source"], "none")
        self.assertIsNone(s["gap"])

    def test_surfaces_and_docs_share_semantics(self):
        # 1) Local web UI emits logged standard + gap metadata on owner-case drift log
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            (dd / "drift_log.csv").write_text(
                "date,liquid,home,actual_total,standard_total\n"
                "2026-01-01,3595000,931000,4526000,4526000\n"
                "2026-10-13,3687711,931000,4618711,4400000\n"
                "2026-11-15,3500000,931000,4431000,4460000\n",
                encoding="utf-8",
            )
            import datetime
            store = local_app.LocalStore(dd)
            dash = store.build_dashboard(as_of=datetime.date(2026, 12, 1))
            ch = dash["drift"]["chart"]
            self.assertEqual(ch["baseline_point"], {"date": "2026-01-01", "value": 4526000.0})
            self.assertEqual(ch["standard_source"], "logged")
            self.assertNotIn("2026-01-01", ch["actual_dates"])
            self.assertEqual(ch["standard"][:2], [4400000.0, 4460000.0])
            self.assertEqual(ch["gap"]["note"], "No closes logged Jan 1 – Oct 13")

        # 2) Web demo emits logged standard with gap=None on full-year sample log
        bundle = web_demo_main.load_sample_bundle()
        payload = web_demo_main.compute_view_payload(
            bundle["lots"], bundle["prices"], bundle["home_value"], bundle
        )
        dc = payload["drift_chart"]
        self.assertIsNone(dc["gap"])
        self.assertEqual(dc["standard_source"], "logged")
        self.assertEqual(dc["baseline_point"]["date"], "2026-01-02")
        self.assertEqual(dc["standard_dates"], dc["actual_dates"])

        # 3) Local web UI JS & web demo JS render explicit legend + dotted gap connectors
        local_js = (ROOT / "local_web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("Actual (logged closes)", local_js)
        self.assertIn("Standard (logged closes, dashed)", local_js)
        self.assertIn("gap-connector-standard", local_js)

        demo_js = (ROOT / "web_demo" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("Actual (logged closes)", demo_js)
        self.assertIn("Standard (logged closes, dashed)", demo_js)

        # 4) FOR-MUSE.md documents logged standard + dotted connectors + fallback
        muse_md = (ROOT / "FOR-MUSE.md").read_text(encoding="utf-8")
        self.assertIn("No closes logged", muse_md)
        self.assertIn("logged `standard_total`", muse_md)
        self.assertIn("fallback", muse_md.lower())


if __name__ == "__main__":
    unittest.main()
