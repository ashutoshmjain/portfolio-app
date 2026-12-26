"""Headless acceptance tests for the Jan-1 drift baseline rule (prompts/drift-baseline-spec.md).

Verifies:
- Incident test: log starting Oct 13 ($4,618,711), no Jan row -> drift unknown + notice (NOT -3.6pp).
- Seeded test: Jan-1 row $4,526,000, today $4,174,155 -> actual -7.8%, standard from Jan-1 prices,
  drift = actual - standard.
- Dec-row test: last row of Dec Y-1 (e.g. Dec 30) -> used as baseline.
- Jan-8-alone test: outside Jan 1-7 window -> drift unknown + notice.
- Both legs require their start; chart standard line anchors at baseline date/total.
- Web demo sample drift log unchanged; docs and desktop app wiring verified.
"""

import ast
import csv
import datetime
import os
import tempfile
import unittest

import portfolio_calc as pc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _std_prices():
    return {
        "BTC": 78000.0,
        "GLD": 240.0,
        "VTI": 267.0,
        "MSTR": 200.0,
    }


def _jan1_start_prices():
    # Chosen so standard YTD is around -8.5% (making actual -7.8% beat standard by ~+0.7pp)
    return {
        "BTC": 100000.0,
        "GLD": 260.0,
        "VTI": 300.0,
        "MSTR": 320.0,
    }


class TestDriftBaseline(unittest.TestCase):
    def test_incident_oct13_start_log_is_unknown_not_negative_drift(self):
        """Log starting Oct 13 ($4,618,711), no Dec Y-1 or Jan 1-7 row ->
        drift unknown ('--') + persistent notice, NOT -3.6pp."""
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
        base = pc.year_baseline(rows, 2026)
        self.assertIsNone(base)

        positions = [
            {"account": "Trust", "ticker": "CASH_USD", "qty": 3243155.0, "bucket": "Cash"},
        ]
        comp = pc.compute(
            positions,
            _std_prices(),
            home_value=931000.0,
            drift_start=_jan1_start_prices(),
            drift_baseline=base,
            as_of=datetime.date(2026, 12, 25),
        )
        d = comp["drift"]
        self.assertIsNone(d["baseline_total"])
        self.assertIsNone(d["actual_ytd"])
        self.assertIsNone(d["standard_ytd"])
        self.assertIsNone(d["drift_pp"])
        self.assertIsNone(d["standard_total"])
        self.assertIn("missing Jan-1 2026 baseline", d["baseline_notice"])

        cards = pc.overview_cards(
            d, {"headroom": None, "agi_threshold": None, "agi_total": None},
            None, "", "", None,
        )
        self.assertEqual(cards[0]["value"], "--")

        # Chart honesty: Actual plots, Standard line omitted without baseline
        series = pc.drift_chart_series(rows, year=2026)
        self.assertEqual(series["actual_dates"], ["2026-10-13", "2026-12-24"])
        self.assertEqual(series["standard_dates"], [])
        self.assertEqual(series["standard"], [])

    def test_seeded_jan1_baseline_computes_actual_standard_and_drift(self):
        """Seeded Jan-1 row ($3,595,000 liquid + $931,000 home = $4,526,000),
        today $4,174,155 -> actual ~ -7.8%, standard from Jan-1 prices,
        drift = actual - standard."""
        with tempfile.TemporaryDirectory() as td:
            log_path = os.path.join(td, "drift_log.csv")
            # Pre-existing Oct-13 log row
            with open(log_path, "w", newline="") as f:
                w = csv.DictWriter(
                    f,
                    fieldnames=["date", "liquid", "home", "actual_total", "standard_total"],
                )
                w.writeheader()
                w.writerow({
                    "date": "2026-10-13",
                    "liquid": 3687711,
                    "home": 931000,
                    "actual_total": 4618711,
                    "standard_total": 4380000,
                })

            row, msg = pc.seed_drift_baseline(
                log_path,
                "2026-01-01",
                3595000,
                931000,
                as_of=datetime.date(2026, 12, 25),
            )
            self.assertIsNotNone(row)
            self.assertEqual(row["actual_total"], 4526000)
            self.assertEqual(row["standard_total"], 4526000)
            self.assertIn("2026-01-01", msg)

            rows = pc.load_drift_log(log_path)
            self.assertEqual(len(rows), 2)
            base = pc.year_baseline(rows, 2026)
            self.assertIsNotNone(base)
            self.assertEqual(base["date"], "2026-01-01")
            self.assertEqual(base["actual_total"], 4526000.0)

            positions = [
                {"account": "Trust", "ticker": "CASH_USD", "qty": 3243155.0, "bucket": "Cash"},
            ]
            comp = pc.compute(
                positions,
                _std_prices(),
                home_value=931000.0,
                drift_start=_jan1_start_prices(),
                drift_baseline=base,
                as_of=datetime.date(2026, 12, 25),
            )
            d = comp["drift"]
            self.assertEqual(d["baseline_date"], "2026-01-01")
            self.assertEqual(d["baseline_notice"], "")
            expected_actual = (4174155.0 - 4526000.0) / 4526000.0
            self.assertAlmostEqual(d["actual_ytd"], expected_actual, places=6)
            self.assertAlmostEqual(d["actual_ytd"], -0.07774, places=4)
            self.assertIsNotNone(d["standard_ytd"])
            self.assertAlmostEqual(
                d["drift_pp"], d["actual_ytd"] - d["standard_ytd"], places=9
            )
            self.assertGreater(d["drift_pp"], 0.0)  # actual beats standard here

            # Chart has baseline dot at 2026-01-01, logged standard at 2026-10-13, and gap
            series = pc.drift_chart_series(rows, year=2026)
            self.assertEqual(series["baseline_point"], {"date": "2026-01-01", "value": 4526000.0})
            self.assertEqual(series["standard_source"], "logged")
            self.assertEqual(series["standard_dates"], ["2026-10-13"])
            self.assertEqual(series["standard"], [4380000.0])
            self.assertIsNotNone(series["gap"])

    def test_dec_prior_year_row_is_used_as_baseline(self):
        """Last row of December Y-1 (e.g. 2025-12-30) is selected as baseline for Y,
        even ahead of a Jan 1-7 row."""
        rows = [
            {"date": "2025-11-28", "liquid": 3400000.0, "home": 900000.0,
             "actual_total": 4300000.0, "standard_total": 4300000.0},
            {"date": "2025-12-15", "liquid": 3500000.0, "home": 931000.0,
             "actual_total": 4431000.0, "standard_total": 4431000.0},
            {"date": "2025-12-30", "liquid": 3595000.0, "home": 931000.0,
             "actual_total": 4526000.0, "standard_total": 4400000.0},
            {"date": "2026-01-02", "liquid": 3610000.0, "home": 931000.0,
             "actual_total": 4541000.0, "standard_total": 4541000.0},
        ]
        base = pc.year_baseline(rows, 2026)
        self.assertIsNotNone(base)
        self.assertEqual(base["date"], "2025-12-30")
        self.assertEqual(base["actual_total"], 4526000.0)

        # Chart anchors standard line at baseline date (2025-12-30) and baseline actual_total
        # (4526000), excluding earlier Nov row from the standard line.
        series = pc.drift_chart_series(rows, year=2026)
        self.assertEqual(series["standard_dates"], ["2025-12-30", "2026-01-02"])
        self.assertEqual(series["standard"][0], 4526000.0)

        # November alone (no December row) is NOT a baseline for 2026
        self.assertIsNone(pc.year_baseline([rows[0]], 2026))

    def test_jan8_row_alone_is_unknown(self):
        """Jan 8 is outside the Jan 1-7 window -> baseline None, drift unknown + notice."""
        rows = [
            {"date": "2026-01-08", "liquid": 3595000.0, "home": 931000.0,
             "actual_total": 4526000.0, "standard_total": 4526000.0},
        ]
        self.assertIsNone(pc.year_baseline(rows, 2026))

        # Jan 7 IS inside the window
        jan7 = [dict(rows[0], date="2026-01-07")]
        self.assertEqual(pc.year_baseline(jan7, 2026)["date"], "2026-01-07")

        # seed_drift_baseline rejects Jan 8 and Oct 13
        with tempfile.TemporaryDirectory() as td:
            log_path = os.path.join(td, "drift_log.csv")
            r1, err1 = pc.seed_drift_baseline(
                log_path, "2026-01-08", 3595000, 931000,
                as_of=datetime.date(2026, 12, 25),
            )
            self.assertIsNone(r1)
            self.assertIn("Jan 1", err1)
            self.assertFalse(os.path.exists(log_path))

            r2, err2 = pc.seed_drift_baseline(
                log_path, "2026-10-13", 3687711, 931000,
                as_of=datetime.date(2026, 12, 25),
            )
            self.assertIsNone(r2)
            self.assertIn("December", err2)

    def test_missing_year_start_prices_keeps_drift_unknown(self):
        base = {
            "date": "2026-01-01",
            "liquid": 3595000.0,
            "home": 931000.0,
            "actual_total": 4526000.0,
            "standard_total": 4526000.0,
        }
        positions = [
            {"account": "Trust", "ticker": "CASH_USD", "qty": 3243155.0, "bucket": "Cash"},
        ]
        comp = pc.compute(
            positions,
            _std_prices(),
            home_value=931000.0,
            drift_start={"BTC": 100000.0},  # missing GLD, VTI, MSTR
            drift_baseline=base,
            as_of=datetime.date(2026, 12, 25),
        )
        d = comp["drift"]
        self.assertIsNone(d["standard_ytd"])
        self.assertIsNone(d["drift_pp"])
        self.assertIsNone(d["standard_total"])
        self.assertIn("GLD", d["baseline_notice"])

    def test_web_demo_sample_drift_and_docs_wiring(self):
        sample_drift = os.path.join(
            ROOT, "web_demo", "sample_data", "drift_log.csv"
        )
        rows = pc.load_drift_log(sample_drift)
        base = pc.year_baseline(rows, 2026)
        self.assertIsNotNone(base)
        self.assertEqual(base["date"], "2026-01-02")

        app_path = os.path.join(ROOT, "portfolio_app.py")
        with open(app_path, encoding="utf-8") as f:
            src = f.read()
        ast.parse(src)
        for token in ("seed_drift_baseline", "baseline_notice", "_save_drift_baseline"):
            self.assertIn(token, src)

        with open(os.path.join(ROOT, "FOR-MUSE.md"), encoding="utf-8") as f:
            muse_md = f.read()
        self.assertIn("Calendar-year baseline rule", muse_md)
        self.assertIn("Jan 1–7", muse_md)

        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme_md = f.read()
        self.assertIn("Jan 1–7", readme_md)
        self.assertIn("Drift → Seed / edit Jan-1 drift baseline", readme_md)
        self.assertNotIn("Danger Zone", readme_md)


if __name__ == "__main__":
    unittest.main()
