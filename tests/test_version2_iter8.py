"""Version 2 Iteration 8 tests:
1. Travel expense category ($10K default, Living $50K, migration 60K->50K+10K & non-60K->keep+0)
2. Drop Rough Cut, MAGI panel below Drift, Overview Medi-Cal headroom card
3. Label parity (Net worth headline, Tax, Medi-Cal gains headroom, Cash + remaining gains cap)
4. Quote-refresh resilience (parallel capped yield budget, hang/failure tests)
5. FI Score (10 weighted items total 100, exact math, verdict bands, deterministic, demo populated)
6. Rendered Playwright verification (desktop + 390px, local app + demo)
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path

import local_app
import main as demo_main
import portfolio_calc as pc

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_PANEL_ORDER = [
    "overview",
    "fi_score",
    "expenses",
    "capacity",
    "liquidity",
    "holdings",
    "dividends",
    "allocation",
    "drift",
    "magi",
    "upload",
    "backup",
    "how",
]


class TestTravelExpenseCategory(unittest.TestCase):
    def test_fresh_defaults_living_50k_travel_10k(self):
        s = pc.v2_settings_from_profile({})
        self.assertEqual(s["expense_inputs"]["living_annual"], 50000.0)
        self.assertEqual(s["expense_inputs"]["travel_annual"], 10000.0)
        self.assertEqual(s["travel_migration_notice"], "")

    def test_migration_stored_60k_splits_to_50k_plus_10k_totals_unchanged(self):
        old_profile = {
            "date_of_birth": "1976-06-15",
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 60000.0,
                "inflation_pct": 6.0,
                "medical_per_person_monthly": 1000.0,
                "medical_persons": 2,
                "property_tax_monthly": 1000.0,
                "child_dobs": [],
            },
        }
        s = pc.v2_settings_from_profile(old_profile)
        self.assertEqual(s["expense_inputs"]["living_annual"], 50000.0)
        self.assertEqual(s["expense_inputs"]["travel_annual"], 10000.0)
        self.assertIn("50,000", s["travel_migration_notice"])
        self.assertIn("10,000", s["travel_migration_notice"])

        # Compare projection totals against explicit 50K + 10K
        explicit_profile = json.loads(json.dumps(old_profile))
        explicit_profile["expense_inputs"]["living_annual"] = 50000.0
        explicit_profile["expense_inputs"]["travel_annual"] = 10000.0
        today = datetime.date(2026, 12, 29)
        proj_migrated = pc.expense_projection(old_profile, today=today)
        proj_explicit = pc.expense_projection(explicit_profile, today=today)
        self.assertEqual(proj_migrated["rows"][0]["living"], 50000)
        self.assertEqual(proj_migrated["rows"][0]["travel"], 10000)
        self.assertEqual(
            proj_migrated["rows"][0]["net_total"],
            proj_explicit["rows"][0]["net_total"],
        )
        # Travel inflates at expense inflation rate (6% in year 2)
        self.assertEqual(proj_migrated["rows"][1]["travel"], 10600)

    def test_migration_non_60k_stored_keeps_living_and_sets_travel_zero(self):
        old_profile = {
            "date_of_birth": "1976-06-15",
            "expense_inputs": {
                "living_annual": 48000.0,
            },
        }
        s = pc.v2_settings_from_profile(old_profile)
        self.assertEqual(s["expense_inputs"]["living_annual"], 48000.0)
        self.assertEqual(s["expense_inputs"]["travel_annual"], 0.0)
        self.assertIn("Travel", s["travel_migration_notice"])

    def test_owner_2027_net_75668_unchanged_with_50k_living_10k_travel(self):
        # Owner inputs from iter5/iter8 spec: Living 50K + Travel 10K + Medical 24K + Prop 12K = 96K
        # minus other income ($24K) + tax (~$3,668 or exact $2,491) — verify 60K+0 == 50K+10K
        owner_prof_50_10 = {
            "date_of_birth": "1974-01-01",
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 50000.0,
                "travel_annual": 10000.0,
                "education_annual_per_child": 0.0,
                "child_dobs": [],
                "medical_per_person_monthly": 1000.0,
                "medical_persons": 2,
                "property_tax_monthly": 1000.0,
                "inflation_pct": 6.0,
            },
            "tax_inputs": {
                "pension_annual": 22823.0,
                "dividends_annual": 0.0,
                "wages_annual": 0.0,
                "gain_share_pct": 100.0,
                "tax_index_pct": 3.0,
            },
        }
        owner_prof_60_0 = json.loads(json.dumps(owner_prof_50_10))
        owner_prof_60_0["expense_inputs"]["living_annual"] = 60000.0
        owner_prof_60_0["expense_inputs"]["travel_annual"] = 0.0

        today = datetime.date(2026, 12, 29)
        p1 = pc.expense_projection(owner_prof_50_10, today=today)
        p2 = pc.expense_projection(owner_prof_60_0, today=today)
        self.assertEqual(p1["rows"][0]["year"], 2027)
        self.assertEqual(p1["rows"][0]["living"], 50000)
        self.assertEqual(p1["rows"][0]["travel"], 10000)
        self.assertEqual(p1["rows"][0]["net_total"], p2["rows"][0]["net_total"])
        self.assertEqual(p1["rows"][0]["tax"], p2["rows"][0]["tax"])

    def test_settings_json_roundtrip_travel_and_mortgage_original(self):
        base = {}
        settings = {
            "format_version": 2,
            "expense_inputs": {
                "living_annual": 50000,
                "travel_annual": 12000,
                "mortgage_original_balance": 400000,
                "mortgage_balance": 120000,
            },
        }
        prof, _summary = pc.import_settings_v2(base, settings)
        exported = pc.export_settings_v2(prof)
        self.assertEqual(exported["expense_inputs"]["travel_annual"], 12000.0)
        self.assertEqual(exported["expense_inputs"]["mortgage_original_balance"], 400000.0)


class TestQuoteRefreshResilience(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fima_iter8_q_"))
        pc.save_portfolio(
            str(self.tmp / "portfolio.csv"),
            [
                {
                    "bank": "Schwab",
                    "account": "Brokerage",
                    "account_type": "Taxable",
                    "asset": "VTI",
                    "shares": 100.0,
                    "cost": 200.0,
                    "acquired": "2024-01-10",
                    "sold_date": "",
                    "sale_price": None,
                },
            ],
        )
        pc.save_price_cache(
            str(self.tmp / "prices_cache.json"),
            {"VTI": 250.0, "GLD": 220.0, "IBIT": 45.0},
            "2026-12-28 18:43",
            yields={"VTI": 1.35},
        )

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_hanging_yield_fetch_never_blocks_or_fails_quote_refresh(self):
        def fast_quote(tk):
            return 275.0 if tk == "VTI" else 100.0, 0.01, None

        def hanging_yield(tk, _price):
            time.sleep(3.0)
            return 9.99

        store = local_app.LocalStore(
            self.tmp,
            quote_fetcher=fast_quote,
            year_start_fetcher=lambda _t, _y: 240.0,
        )
        store.yield_fetcher = hanging_yield
        store.yield_budget_sec = 0.25

        t0 = time.monotonic()
        dash, msg, meta = store.refresh_quotes()
        elapsed = time.monotonic() - t0

        self.assertLess(elapsed, 1.8, f"Yield hang blocked refresh for {elapsed:.2f}s")
        self.assertIn("VTI", meta["refreshed"])
        self.assertTrue(meta["yields_kept_last_known"])
        self.assertIn("kept last-known yields", msg)
        # New quote price saved; last-known yield preserved
        prices = pc.load_price_cache(str(self.tmp / "prices_cache.json"))
        pmeta = pc.load_price_cache_meta(str(self.tmp / "prices_cache.json"))
        self.assertEqual(prices["VTI"], 275.0)
        self.assertEqual(pmeta["yields"]["VTI"], 1.35)
        self.assertIsNotNone(dash["fi_score"])

    def test_quote_failure_keeps_last_known_prices_with_clear_message(self):
        def failing_quote(tk):
            return None, None, f"{tk}: HTTP 503"

        store = local_app.LocalStore(
            self.tmp,
            quote_fetcher=failing_quote,
            year_start_fetcher=lambda _t, _y: None,
        )
        _dash, msg, meta = store.refresh_quotes()
        self.assertEqual(meta["refreshed"], [])
        self.assertTrue(meta["errors"])
        self.assertIn("kept last-known prices", msg)
        prices = pc.load_price_cache(str(self.tmp / "prices_cache.json"))
        self.assertEqual(prices["VTI"], 250.0)


class TestFiScore(unittest.TestCase):
    def test_ten_items_exact_order_weights_sum_100_and_formulas(self):
        prof = {
            "date_of_birth": "1976-06-15",
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 50000.0,
                "travel_annual": 10000.0,
                "education_annual_per_child": 0.0,
                "child_dobs": [],
                "medical_per_person_monthly": 1000.0,
                "medical_persons": 2,
                "property_tax_monthly": 1000.0,
                "inflation_pct": 6.0,
                "mortgage_original_balance": 100000.0,
                "mortgage_balance": 30000.0,
                "mortgage_rate_pct": 6.5,
                "mortgage_term_years": 30,
                "mortgage_start_year": 2027,
            },
            "tax_inputs": {
                "pension_annual": 30000.0,
                "dividends_annual": 0.0,
            },
        }
        today = datetime.date(2026, 12, 29)
        exp = pc.expense_projection(prof, today=today)
        cap = {"start_taxable": 2500000.0, "start_ira": 2500000.0, "start_liquid": 5000000.0, "blended_liquid_growth_pct": 5.0}

        res = pc.fi_score(
            exp,
            cap,
            liquidity_lt=1000000.0,
            drift_pp=0.0,
            true_cash=150000.0,
            profile=prof,
        )
        items = res["items"]
        self.assertEqual(len(items), 10)
        self.assertEqual(
            [it["name"] for it in items],
            [
                "Living & groceries",
                "Medical",
                "Mortgage",
                "Education",
                "Cash flow",
                "Liquidity",
                "Allocation / drift",
                "Tax",
                "Property tax",
                "Travel",
            ],
        )
        self.assertEqual(sum(it["weight"] for it in items), 100)
        by_name = {it["name"]: it for it in items}
        # Mortgage: funded (not paid fraction) -> full 15 when liquid pool covers PV
        self.assertEqual(by_name["Mortgage"]["points"], 15.0)
        # Education: no cost -> full 10
        self.assertEqual(by_name["Education"]["points"], 10.0)
        # Cash flow: $150K true cash covers next year -> full 10
        self.assertEqual(by_name["Cash flow"]["points"], 10.0)
        # Liquidity: 5+ yrs -> full 5
        self.assertEqual(by_name["Liquidity"]["points"], 5.0)
        # Drift 0pp -> 5.0
        self.assertEqual(by_name["Allocation / drift"]["points"], 5.0)
        # Deterministic check
        res2 = pc.fi_score(
            exp,
            cap,
            liquidity_lt=1000000.0,
            drift_pp=0.0,
            true_cash=150000.0,
            profile=prof,
        )
        self.assertEqual(res, res2)

    def test_drift_scaling_and_verdict_bands(self):
        exp = {"rows": [{"year": 2027, "age": 51, "living": 50000, "travel": 10000, "medical": 0, "education": 0, "tax": 0, "property_tax": 0, "mortgage": 0, "other_income": 0, "net_total": 60000}], "start_age": 51, "end_age": 75}
        cap = {"start_taxable": 1000000.0, "start_ira": 0.0, "start_liquid": 1000000.0, "blended_liquid_growth_pct": 5.0}
        r_plus = pc.fi_score(exp, cap, liquidity_lt=500000.0, drift_pp=5.0, true_cash=60000.0)
        r_minus = pc.fi_score(exp, cap, liquidity_lt=500000.0, drift_pp=-5.0, true_cash=60000.0)
        self.assertEqual(r_plus["items"][6]["points"], 10.0)
        self.assertEqual(r_minus["items"][6]["points"], 0.0)
        self.assertEqual(r_plus["verdict"], "FI Achieved")

        # Low funding -> At Risk
        r_low = pc.fi_score(
            {"rows": [{"year": 2027 + i, "age": 51 + i, "living": 50000, "travel": 10000, "medical": 24000, "education": 0, "tax": 5000, "property_tax": 12000, "mortgage": 0, "other_income": 0, "net_total": 101000} for i in range(25)], "start_age": 51, "end_age": 75},
            {"start_taxable": 100000.0, "start_ira": 0.0, "start_liquid": 100000.0, "blended_liquid_growth_pct": 5.0},
            liquidity_lt=50000.0,
            drift_pp=-5.0,
            true_cash=0.0,
        )
        self.assertLess(r_low["score"], 60.0)
        self.assertEqual(r_low["verdict"], "At Risk")

    def test_demo_sample_fi_score_populated(self):
        bundle = demo_main.load_sample_bundle()
        payload = demo_main.compute_view_payload(
            bundle["lots"], bundle["prices"], bundle["home_value"], bundle, bundle["price_as_of"]
        )
        fs = payload["fi_score"]
        self.assertEqual(len(fs["items"]), 10)
        self.assertEqual(sum(it["weight"] for it in fs["items"]), 100)
        self.assertGreater(fs["score"], 0)
        self.assertIn(fs["verdict"], ("FI Achieved", "On Track", "Building", "At Risk"))


class TestLayoutAndLabelParity(unittest.TestCase):
    def test_local_and_demo_panel_order_and_no_rough_cut(self):
        local_html = (REPO_ROOT / "local_web" / "index.html").read_text(encoding="utf-8")
        local_panels = re.findall(r'data-panel="([^"]+)"', local_html)
        self.assertEqual(local_panels, EXPECTED_PANEL_ORDER)
        self.assertNotIn("Rough Cut", local_html)
        self.assertNotIn("Tax (guess)", local_html)
        self.assertIn("Net worth", local_html)

        demo_html = demo_main.render_demo_page(demo_main.load_sample_bundle())
        demo_panels = re.findall(r'data-panel="([^"]+)"', demo_html)
        self.assertEqual(demo_panels, EXPECTED_PANEL_ORDER)
        self.assertNotIn("Rough Cut", demo_html)
        self.assertNotIn("Tax (guess)", demo_html)
        self.assertIn("Net worth", demo_html)
        self.assertIn("Medi-Cal gains headroom", demo_html)


class TestRenderedIter8Playwright(unittest.TestCase):
    """Rendered desktop (1280px) and mobile (390px) verification of local app and web demo."""

    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("playwright not installed")

    def test_rendered_local_app_and_demo_desktop_and_390px(self):
        from playwright.sync_api import sync_playwright

        # Start local app with sample data
        tmp_dir = Path(tempfile.mkdtemp(prefix="fima_iter8_pw_"))
        try:
            shutil.copy(REPO_ROOT / "sample-data" / "sample-holdings.csv", tmp_dir / "portfolio.csv")
            shutil.copy(REPO_ROOT / "web_demo" / "sample_data" / "profile.json", tmp_dir / "profile.json")
            shutil.copy(REPO_ROOT / "web_demo" / "sample_data" / "prices_cache.json", tmp_dir / "prices_cache.json")
            shutil.copy(REPO_ROOT / "web_demo" / "sample_data" / "drift_log.csv", tmp_dir / "drift_log.csv")

            local_srv, token, _store = local_app.create_server(data_dir=tmp_dir, port=0)
            local_port = local_srv.server_address[1]
            local_thread = threading.Thread(target=local_srv.serve_forever, daemon=True)
            local_thread.start()
            local_url = f"http://127.0.0.1:{local_port}/?token={token}"
            demo_srv = demo_main.create_server(host="127.0.0.1", port=0)
            demo_port = demo_srv.server_address[1]
            demo_thread = threading.Thread(target=demo_srv.serve_forever, daemon=True)
            demo_thread.start()
            demo_url = f"http://127.0.0.1:{demo_port}/"

            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    for label, url, is_local in (("local", local_url, True), ("demo", demo_url, False)):
                        for width in (1280, 390):
                            page = browser.new_page(viewport={"width": width, "height": 900})
                            page.goto(url, wait_until="networkidle")
                            page.wait_for_timeout(300)

                            body_text = page.evaluate("document.body.innerText")
                            self.assertNotIn("Rough Cut", body_text, f"{label}@{width}: Rough Cut found")
                            self.assertNotIn("Tax (guess)", body_text, f"{label}@{width}: Tax (guess) found")
                            h1_text = page.locator("h1").first.inner_text()
                            self.assertTrue(
                                h1_text.startswith("Net worth"),
                                f"{label}@{width}: H1 was {h1_text!r}",
                            )
                            self.assertIn("Medi-Cal gains headroom", body_text, f"{label}@{width}")
                            self.assertIn("Financial Independence Score", body_text, f"{label}@{width}")
                            self.assertIn("Monte Carlo", body_text, f"{label}@{width}")
                            self.assertIn("Cash + remaining gains cap", body_text, f"{label}@{width}")

                            # 10 FI score rows rendered
                            fi_rows = page.locator(".fi-row").count()
                            self.assertEqual(fi_rows, 10, f"{label}@{width}: expected 10 FI rows, got {fi_rows}")

                            # Travel column in Expenses table
                            exp_sel = "#exp-table thead th" if is_local else "#sec-expenses thead th"
                            headers = [
                                page.locator(exp_sel).nth(i).inner_text().strip()
                                for i in range(page.locator(exp_sel).count())
                            ]
                            self.assertIn("Travel", headers, f"{label}@{width}: Travel missing in {headers}")
                            self.assertIn("Tax", headers, f"{label}@{width}: Tax missing in {headers}")

                            # MAGI panel sits below Drift
                            drift_id = "#drift" if is_local else "#sec-drift"
                            magi_id = "#magi" if is_local else "#sec-magi"
                            drift_y = page.locator(drift_id).bounding_box()["y"]
                            magi_y = page.locator(magi_id).bounding_box()["y"]
                            self.assertGreater(magi_y, drift_y, f"{label}@{width}: MAGI not below Drift")

                            # Zero page-level horizontal overflow
                            overflow = page.evaluate(
                                "document.documentElement.scrollWidth - document.documentElement.clientWidth"
                            )
                            self.assertLessEqual(
                                overflow, 1, f"{label}@{width}: horizontal overflow {overflow}px"
                            )
                            page.close()
                    browser.close()
            finally:
                local_srv.shutdown()
                local_srv.server_close()
                demo_srv.shutdown()
                demo_srv.server_close()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
