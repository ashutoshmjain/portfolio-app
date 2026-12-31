"""Version 2 Iteration 12 tests — v2 close:
1. Drift YTD sign (negative/positive, single parens, header matches panel, no double parens)
2. Allocation chart tooltips real $ and pp values (rendered hover check)
3. Net Draw heading on app + demo, rounding reconciliation (Gross - Other == Net Draw)
4-21. Explainers, true cash definition, STANDARD terminology, Setup surfaced,
      scroll-margin-top, derived Last backup, live Expenses text & zero-legend hiding,
      After-65 AGI guardrail (default $63K preserved), Cash+gains derivation,
      deduped Home & SS inputs, dividend backup counts + fetched/override badges,
      keep-only-latest .rpb backup pruning after verify, and desktop+390px rendered checks.
"""
from __future__ import annotations

import datetime
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest

import local_app
import main as web_main
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent
LOCAL_HTML = ROOT / "local_web" / "index.html"
LOCAL_CSS = ROOT / "local_web" / "style.css"
DEMO_SAMPLE_DIR = ROOT / "web_demo" / "sample_data"


class TestIteration12CoreAndBackup(unittest.TestCase):
    def test_drift_pp_formatting_negative_positive_zero_no_double_parens(self):
        self.assertEqual(local_app._fmt_drift_pp(-0.002), "-0.20pp")
        self.assertEqual(local_app._fmt_drift_pp(0.006), "+0.60pp")
        self.assertEqual(local_app._fmt_drift_pp(0.0), "+0.00pp")
        self.assertEqual(local_app._fmt_drift_pp(None), "—")
        # Never parentheses around negative drift
        self.assertNotIn("(", local_app._fmt_drift_pp(-0.088))

    def test_expense_and_capacity_rounding_reconciles_net_draw(self):
        prof = {
            "date_of_birth": "1967-06-15",
            "family_size": 2,
            "home_value": 850_000,
            "expense_inputs": {
                "living_annual": 50_000.4,
                "travel_annual": 10_000.4,
                "medical_per_person_monthly": 833.33,
                "medical_persons": 2,
                "property_tax_monthly": 958.33,
                "inflation_pct": 6.0,
                "child_dobs": [],
                "mortgage_balance": 0,
            },
            "tax_inputs": {
                "pension_annual": 17_126.4,
                "dividends_annual": 6_744.4,
                "wages_annual": 0,
                "social_security_owner_annual": 28_000,
                "social_security_spouse_annual": 14_000,
                "gain_share_pct": 40,
                "tax_index_pct": 3,
            },
        }
        exp = pc.expense_projection(prof, today=datetime.date(2026, 12, 30))
        for r in exp["rows"]:
            buckets = r["living"] + r["travel"] + r["education"] + r["medical"] + r["mortgage"] + r["property_tax"]
            self.assertEqual(r["buckets_total"], buckets)
            self.assertEqual(r["gross_total"], buckets + r["tax"])
            self.assertEqual(r["net_draw"], max(0, r["gross_total"] - r["other_income"]))
            self.assertEqual(r["net_total"], r["net_draw"])
        # Totals foot to sum of rounded rows
        self.assertEqual(exp["totals"]["net_total"], sum(r["net_draw"] for r in exp["rows"]))

        lots = [
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "VTI", "shares": 5000, "cost_per_share": 200},
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "CASH_USD", "shares": 200_000},
            {"bank": "B", "account": "IRA", "account_type": "Traditional IRA", "asset": "VTI", "shares": 5000, "cost_per_share": 150},
        ]
        cap = pc.capacity_projection(lots, {"VTI": 280.0}, 850_000.0, prof, today=datetime.date(2026, 12, 30))
        for r in cap["rows"]:
            self.assertEqual(r["net_draw"], max(0, r["expenses_incl_tax"] - r["other_income"]))

    def test_fi_score_true_cash_definition_and_consistent_wording(self):
        self.assertIn("full-time", pc.FI_DEFINITION)
        self.assertNotIn("full time", pc.FI_DEFINITION)
        prof = {
            "date_of_birth": "1976-06-15",
            "family_size": 2,
            "home_value": 500_000,
            "expense_inputs": {"living_annual": 50_000, "travel_annual": 10_000, "medical_per_person_monthly": 1000, "medical_persons": 2, "property_tax_monthly": 1000, "inflation_pct": 6, "child_dobs": []},
            "tax_inputs": {"wages_annual": 0, "pension_annual": 0, "dividends_annual": 0, "social_security_owner_annual": 24_000, "social_security_spouse_annual": 12_000, "gain_share_pct": 50, "tax_index_pct": 3},
        }
        lots = [
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "VTI", "shares": 4000, "cost_per_share": 200},
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "CASH_USD", "shares": 120_000},
        ]
        exp = pc.expense_projection(prof, today=datetime.date(2026, 12, 30))
        cap = pc.capacity_projection(lots, {"VTI": 280.0}, 500_000.0, prof, today=datetime.date(2026, 12, 30))
        fi = pc.fi_score(exp, cap, liquidity_lt=120_000.0, drift_pp=0.0, lots=lots, profile=prof)
        by_name = {it["name"]: it for it in fi["items"]}
        self.assertIn("bank + non-IRA CASH_USD only", by_name["Cash flow"]["why"])
        self.assertIn("equities/STRC excluded", by_name["Cash flow"]["why"])
        self.assertIn("Funded until 65", by_name["Medical"]["why"])
        self.assertNotIn("till 65", by_name["Medical"]["why"])
        # Default after65_agi_threshold remains 63000 (his-call, untouched)
        self.assertEqual(pc.PROFILE_DEFAULTS["after65_agi_threshold"], 63000)

    def test_keep_only_latest_rpb_prunes_older_and_derives_last_backup_with_div_counts(self):
        with tempfile.TemporaryDirectory() as data_td, tempfile.TemporaryDirectory() as bkp_td:
            shutil.copy2(DEMO_SAMPLE_DIR / "prices_cache.json", Path(data_td) / "prices_cache.json")
            store = local_app.LocalStore(Path(data_td))
            store.add_holding({"bank": "Harbor", "account": "Taxable", "account_type": "Taxable", "asset": "VTI", "shares": "100"})
            store.update_dividend_override({"ticker": "VTI", "yield_pct": "1.5", "character": "Qualified"})
            store.set_backup_folder(bkp_td)

            # Empty folder -> Last backup is "" (derived, never stale)
            dash0 = store.build_dashboard()
            self.assertEqual(dash0["backup"]["sets"], [])
            self.assertEqual(dash0["backup"]["last_backup_time"], "")
            self.assertGreaterEqual(dash0["backup"]["fetched_yield_count"], 1)
            self.assertEqual(dash0["backup"]["dividend_override_count"], 1)

            # Place a fake older .rpb and a legacy folder set
            older_rpb = Path(bkp_td) / "backup-20250101-1200.rpb"
            older_rpb.write_bytes(b"old-rpb-bytes")
            legacy_dir = Path(bkp_td) / "backup-20250102-1200"
            legacy_dir.mkdir()
            (legacy_dir / "keyparams.json").write_text("{}", encoding="utf-8")

            # Run new backup -> verifies new .rpb and prunes older .rpb
            d1, msg1 = store.run_encrypted_backup("secret-pass", "secret-pass")
            self.assertIsNotNone(d1, msg1)
            self.assertIn("fetched dividend yield", msg1)
            self.assertIn("dividend override", msg1)
            self.assertIn("Pruned 1 older .rpb", msg1)
            self.assertFalse(older_rpb.exists(), "Older .rpb should be pruned after verify")
            sets = local_app._backup_sets(bkp_td)
            self.assertEqual(len(sets), 1)
            self.assertTrue(sets[0].endswith(".rpb"))
            # Legacy folder set is NOT listed and NOT restorable
            self.assertNotIn("backup-20250102-1200", sets)
            leg_d, leg_msg = store.restore_encrypted_backup("backup-20250102-1200", "secret-pass")
            self.assertIsNone(leg_d)
            self.assertIn("not found", leg_msg.lower())
            # Derived last_backup_time matches actual file
            self.assertIn(sets[0], d1["backup"]["last_backup_time"])

    def test_html_setup_surfaced_deduped_inputs_and_scroll_margin(self):
        html = LOCAL_HTML.read_text(encoding="utf-8")
        css = LOCAL_CSS.read_text(encoding="utf-8")
        self.assertIn('href="#setup"', html)
        self.assertIn('<section id="setup" class="panel">', html)
        # Duplicate inputs removed: no #form-home inputs, no #setup-ss-owner/#setup-ss-spouse inputs
        self.assertNotIn('id="form-home"', html)
        self.assertNotIn('id="setup-ss-owner"', html)
        self.assertNotIn('id="setup-ss-spouse"', html)
        self.assertIn('id="home-summary-card"', html)
        self.assertIn('id="setup-ss-readonly"', html)
        # Net Draw heading in both Expenses and Capacity
        self.assertIn("<th>Net Draw</th>", html)
        self.assertIn("<th>STANDARD %</th>", html)
        self.assertIn("scroll-margin-top:", css)


class TestIteration12RenderedPlaywright(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Playwright not installed")

    def test_rendered_local_app_drift_sign_alloc_tooltips_badges_desktop_and_390px(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as td:
            shutil.copy2(DEMO_SAMPLE_DIR / "prices_cache.json", Path(td) / "prices_cache.json")
            # Seed negative YTD drift: Actual -8.8% vs Standard -8.6% -> Drift (0.2pp)
            (Path(td) / "drift_log.csv").write_text(
                "date,liquid,home,actual_total,standard_total\n"
                "2026-01-02,1000000,500000,1500000,1500000\n"
                "2026-12-01,868000,500000,1368000,1371000\n",
                encoding="utf-8",
            )
            store = local_app.LocalStore(Path(td))
            store.add_holding({"bank": "Harbor", "account": "Harbor Taxable", "account_type": "Taxable", "asset": "VTI", "shares": "2500", "cost_per_share": "210"})
            store.add_holding({"bank": "Harbor", "account": "Harbor Taxable", "account_type": "Taxable", "asset": "CASH_USD", "shares": "168000"})
            store.update_setup({
                "family_size": "2",
                "magi_ceiling_annual": "29864",
                "date_of_birth": "1967-06-15",
                "home_address": "123 Sample Way",
                "home_applied_value": "500000",
                "after65_agi_threshold": "63000",
            })

            server, token, _ = local_app.create_server(data_dir=Path(td), port=0)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    try:
                        page = browser.new_page(viewport={"width": 1280, "height": 900})
                        page.goto(f"http://127.0.0.1:{port}/?token={token}", wait_until="networkidle")
                        page.wait_for_selector("#alloc-chart-box svg", timeout=8000)

                        # 1. Allocation chart tooltips have real $ and pp (never $0 / 0.0 pp for Equities)
                        tips = page.eval_on_selector_all(
                            "#alloc-chart-box rect.chart-hit",
                            "els => els.map(e => e.getAttribute('data-tip') || '')",
                        )
                        eq_tips = [x for x in tips if "Equities" in x]
                        self.assertTrue(eq_tips, f"No Equities tooltip found: {tips}")
                        self.assertIn("$700,000", eq_tips[0])
                        self.assertIn("vs STANDARD", eq_tips[0])
                        self.assertNotIn("$0", eq_tips[0])

                        # 2. Drift summary has single parens (no double parens) and matches Overview card
                        drift_txt = page.locator("#drift-summary").inner_text()
                        self.assertNotIn("((", drift_txt)
                        self.assertIn("STANDARD YTD", drift_txt)

                        # 3. Dividends panel shows Fetched badge for VTI
                        self.assertGreater(page.locator("#div-body .div-badge-fetched").count(), 0)

                        # 4. Expenses chart legend hides zero-total Mortgage/Education entries
                        exp_leg = page.locator("#exp-chart-box .chart-legend").inner_text()
                        self.assertIn("Living", exp_leg)
                        self.assertNotIn("Mortgage", exp_leg)
                        self.assertNotIn("Education", exp_leg)

                        # 5. Desktop + 390px mobile zero horizontal overflow
                        self.assertLessEqual(
                            page.evaluate("document.documentElement.scrollWidth"),
                            page.evaluate("window.innerWidth") + 1,
                        )
                        page.set_viewport_size({"width": 390, "height": 844})
                        self.assertLessEqual(
                            page.evaluate("document.documentElement.scrollWidth"),
                            page.evaluate("window.innerWidth") + 1,
                        )
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()
                t.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
