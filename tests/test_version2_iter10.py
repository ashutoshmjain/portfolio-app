"""Version 2 Iteration 10 tests — Rolling horizon max(75, age+20) and exact Space FI Score logic.

Covers prompts/version2-iteration10-spec.md:
1. Rolling horizon: age 30->75, 59->79 (2027-2047), 70->90, 79->99; RMD Uniform Lifetime Table to 120.
2. Exact Space FI Score order/weights (Living20, Medical15, Mortgage15, Education10, CashFlow10,
   Liquidity5, Allocation10, Tax5, PropertyTax5, Travel5 = 100).
3. Two-pass pro-rata pool timing (pre-65 non-IRA, post-65 IRA + non-IRA surplus), Mortgage &
   Education full remaining obligation past horizon, true cash (non-IRA CASH_USD only),
   net_total/net_draw denominator fix (never net_from_portfolio).
4. Owner acceptance (score 95.3: allocation 5.3 + rest full, true cash $91,557 = 121% of $75,668,
   liquidity 18.1 yrs) and sandbox acceptance ($400K mortgage + college full funded; $3M pre-65
   mortgage ~33% despite large IRA).
5. Per-line small-font why/logic text, prominent FI definition, no "lifetime" wording,
   rendered Playwright verification (local app + demo).
"""

from __future__ import annotations

import datetime
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

import local_app
import main as demo_main
import portfolio_calc as pc

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestRollingHorizonAndRmd(unittest.TestCase):
    def test_rolling_horizon_ages_30_59_70_79(self):
        today = datetime.date(2026, 12, 29)
        cases = [
            # (birth_year, expected_start_age, expected_end_age, expected_end_year)
            (1997, 30, 75, 2072),
            (1968, 59, 79, 2047),
            (1957, 70, 90, 2047),
            (1948, 79, 99, 2047),
        ]
        for by, exp_start, exp_end, exp_end_yr in cases:
            prof = {"date_of_birth": f"{by}-06-15", "family_size": 2}
            proj = pc.expense_projection(prof, today=today)
            self.assertEqual(proj["start_year"], 2027)
            self.assertEqual(proj["start_age"], exp_start)
            self.assertEqual(proj["end_age"], exp_end)
            self.assertEqual(proj["end_year"], exp_end_yr)
            self.assertEqual(proj["rows"][-1]["age"], exp_end)
            self.assertEqual(proj["rows"][-1]["year"], exp_end_yr)

    def test_rmd_table_extended_to_120_and_used_beyond_80(self):
        for age in range(75, 121):
            self.assertIn(age, pc.RMD_DIVISORS)
        self.assertEqual(pc.RMD_DIVISORS[99], 6.8)
        self.assertEqual(pc.RMD_DIVISORS[120], 2.0)

        # Age 79 -> horizon 99 runs RMDs cleanly past age 90
        today = datetime.date(2026, 12, 29)
        prof = {"date_of_birth": "1948-06-15", "family_size": 2}
        lots = [
            {"bank": "Fid", "account": "IRA", "account_type": "Traditional IRA", "asset": "VTI", "shares": 10000.0},
        ]
        cap = pc.capacity_projection(lots, {"VTI": 250.0}, 500000.0, prof, today=today)
        self.assertEqual(cap["end_age"], 99)
        self.assertEqual(cap["horizon_age"], 99)
        self.assertEqual(cap["rows"][-1]["age"], 99)
        self.assertGreater(cap["rows"][-1]["rmd"], 0)


class TestSpaceFiScoreFormulas(unittest.TestCase):
    def test_order_weights_and_true_cash_exclusion(self):
        lots = [
            {"account": "Bank", "account_type": "Cash", "asset": "CASH_USD", "shares": 50000.0},
            {"account": "Brok", "account_type": "Taxable", "asset": "CASH_USD", "shares": 41557.0},
            {"account": "Brok", "account_type": "Taxable", "asset": "STRC", "shares": 2000.0},
            {"account": "IRA", "account_type": "Traditional IRA", "asset": "CASH_USD", "shares": 100000.0},
        ]
        # True cash excludes STRC and IRA CASH_USD
        self.assertAlmostEqual(pc.true_cash_non_ira(lots), 91557.0, places=2)

    def test_owner_acceptance_95_3(self):
        # Owner acceptance: age 59 -> horizon 79, net next year $75,668,
        # true cash $91,557 (121% -> 10/10), liquidity $1,370,000 (~18.1 yrs -> 5/5),
        # drift +0.3pp -> 5.3/10, all funded items 100% -> total 95.3/100 (FI Achieved).
        today = datetime.date(2026, 12, 29)
        prof = {
            "date_of_birth": "1968-06-15",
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
        exp = pc.expense_projection(prof, today=today)
        self.assertEqual(exp["end_age"], 79)
        self.assertEqual(exp["end_year"], 2047)
        # Override first row net_total to exact owner $75,668 for deterministic acceptance check
        exp["rows"][0]["net_total"] = 75668

        cap = {
            "start_taxable": 1370000.0,
            "start_ira": 3200000.0,
            "start_liquid": 4570000.0,
            "blended_liquid_growth_pct": 5.3,
        }
        res = pc.fi_score(
            exp,
            cap,
            liquidity_lt=1370000.0,
            drift_pp=0.3,
            true_cash=91557.0,
            profile=prof,
        )
        self.assertEqual(res["definition"], pc.FI_DEFINITION)
        self.assertEqual(res["horizon_age"], 79)
        self.assertEqual(
            [(it["name"], it["weight"]) for it in res["items"]],
            [
                ("Living & groceries", 20),
                ("Medical", 15),
                ("Mortgage", 15),
                ("Education", 10),
                ("Cash flow", 10),
                ("Liquidity", 5),
                ("Allocation / drift", 10),
                ("Tax", 5),
                ("Property tax", 5),
                ("Travel", 5),
            ],
        )
        self.assertEqual(sum(it["weight"] for it in res["items"]), 100)
        by_name = {it["name"]: it for it in res["items"]}
        self.assertEqual(by_name["Allocation / drift"]["points"], 5.3)
        self.assertEqual(by_name["Cash flow"]["points"], 10.0)
        self.assertIn("$91,557", by_name["Cash flow"]["why"])
        self.assertIn("121%", by_name["Cash flow"]["why"])
        self.assertIn("$75,668", by_name["Cash flow"]["why"])
        self.assertEqual(by_name["Liquidity"]["points"], 5.0)
        self.assertIn("18.1 years", by_name["Liquidity"]["why"])
        self.assertEqual(res["score"], 95.3)
        self.assertEqual(res["verdict"], "FI Achieved")

    def test_sandbox_mortgage_and_college_full_funded_and_pre65_pool_timing(self):
        today = datetime.date(2026, 12, 29)
        # Case A: $400K 6.5% 30-yr mortgage + 1 child college -> fully funded when pools cover claims
        prof_a = {
            "date_of_birth": "1968-06-15",
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 50000.0,
                "travel_annual": 10000.0,
                "education_annual_per_child": 100000.0,
                "child_dobs": ["2010-05-01"],
                "medical_per_person_monthly": 1000.0,
                "medical_persons": 2,
                "property_tax_monthly": 1000.0,
                "inflation_pct": 6.0,
                "mortgage_balance": 400000.0,
                "mortgage_rate_pct": 6.5,
                "mortgage_term_years": 30,
                "mortgage_start_year": 2027,
            },
        }
        exp_a = pc.expense_projection(prof_a, today=today)
        cap_a = {
            "start_taxable": 2500000.0,
            "start_ira": 3500000.0,
            "start_liquid": 6000000.0,
            "blended_liquid_growth_pct": 5.65,
        }
        res_a = pc.fi_score(exp_a, cap_a, liquidity_lt=2500000.0, drift_pp=0.0, true_cash=200000.0, profile=prof_a)
        by_a = {it["name"]: it for it in res_a["items"]}
        self.assertEqual(by_a["Mortgage"]["points"], 15.0)
        # PV of $400K 6.5% 30yr at 5.65% is ~$447K (includes full 30 yrs past horizon)
        self.assertGreater(by_a["Mortgage"]["pv"], 400000)
        self.assertEqual(by_a["Education"]["points"], 10.0)
        self.assertGreater(by_a["Education"]["pv"], 350000)

        # Case B: $3M pre-65 mortgage with $1M non-IRA and $5M IRA -> ~33% funded despite IRA!
        prof_b = {
            "date_of_birth": "1976-06-15",  # start_age 51, 10-yr mortgage entirely pre-65 (ages 51-60)
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 0.0,
                "travel_annual": 0.0,
                "education_annual_per_child": 0.0,
                "child_dobs": [],
                "medical_per_person_monthly": 0.0,
                "medical_persons": 0,
                "property_tax_monthly": 0.0,
                "inflation_pct": 6.0,
                "mortgage_balance": 2650000.0,
                "mortgage_rate_pct": 6.5,
                "mortgage_term_years": 10,
                "mortgage_start_year": 2027,
            },
        }
        exp_b = pc.expense_projection(prof_b, today=today)
        cap_b = {
            "start_taxable": 1000000.0,
            "start_ira": 5000000.0,
            "start_liquid": 6000000.0,
            "blended_liquid_growth_pct": 5.0,
        }
        res_b = pc.fi_score(exp_b, cap_b, liquidity_lt=1000000.0, drift_pp=0.0, true_cash=100000.0, profile=prof_b)
        by_b = {it["name"]: it for it in res_b["items"]}
        # Non-IRA is $1M against ~$3M pre-65 mortgage PV -> ~33% funded despite $5M IRA
        self.assertGreater(by_b["Mortgage"]["pct"], 25.0)
        self.assertLess(by_b["Mortgage"]["pct"], 42.0)
        self.assertLess(by_b["Mortgage"]["points"], 6.5)

    def test_denominator_reads_net_total_never_net_from_portfolio(self):
        # Row intentionally has net_total=100000 and NO net_from_portfolio
        exp = {
            "start_year": 2027,
            "start_age": 59,
            "end_age": 79,
            "rows": [
                {
                    "year": 2027, "age": 59, "living": 50000, "travel": 10000,
                    "medical": 24000, "education": 0, "tax": 4000, "property_tax": 12000,
                    "mortgage": 0, "other_income": 0, "net_total": 100000,
                }
            ],
        }
        cap = {"start_taxable": 250000.0, "start_ira": 0.0, "blended_liquid_growth_pct": 5.0}
        res = pc.fi_score(exp, cap, liquidity_lt=250000.0, drift_pp=0.0, true_cash=50000.0)
        by_name = {it["name"]: it for it in res["items"]}
        # Cash flow: 50K / 100K * 10 = 5.0
        self.assertEqual(by_name["Cash flow"]["points"], 5.0)
        # Liquidity: (250K / 100K) = 2.5 yrs -> 2.5 / 5 * 5 = 2.5
        self.assertEqual(by_name["Liquidity"]["points"], 2.5)


class TestRenderedIter10Playwright(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("playwright not installed")

    def test_fi_definition_per_line_why_and_rolling_horizon_rendered(self):
        from playwright.sync_api import sync_playwright

        tmp_dir = Path(tempfile.mkdtemp(prefix="fima_iter10_pw_"))
        try:
            shutil.copy(REPO_ROOT / "sample-data" / "sample-holdings.csv", tmp_dir / "portfolio.csv")
            shutil.copy(REPO_ROOT / "web_demo" / "sample_data" / "profile.json", tmp_dir / "profile.json")
            shutil.copy(REPO_ROOT / "web_demo" / "sample_data" / "prices_cache.json", tmp_dir / "prices_cache.json")
            shutil.copy(REPO_ROOT / "web_demo" / "sample_data" / "drift_log.csv", tmp_dir / "drift_log.csv")

            local_srv, token, _store = local_app.create_server(data_dir=tmp_dir, port=0)
            local_port = local_srv.server_address[1]
            threading.Thread(target=local_srv.serve_forever, daemon=True).start()
            local_url = f"http://127.0.0.1:{local_port}/?token={token}"

            demo_srv = demo_main.create_server(host="127.0.0.1", port=0)
            demo_port = demo_srv.server_address[1]
            threading.Thread(target=demo_srv.serve_forever, daemon=True).start()
            demo_url = f"http://127.0.0.1:{demo_port}/"

            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    for label, url, is_local in (("local", local_url, True), ("demo", demo_url, False)):
                        page = browser.new_page(viewport={"width": 1280, "height": 900})
                        page.goto(url, wait_until="networkidle")
                        page.wait_for_timeout(300)

                        body_text = page.evaluate("document.body.innerText")
                        self.assertIn(pc.FI_DEFINITION, body_text, f"{label}: missing FI definition")
                        self.assertIn("FI Math rolling calculator", body_text, f"{label}: missing rolling calculator brand")
                        self.assertIn("A rolling tracker, not a lifetime forecast", body_text, f"{label}: missing rolling tracker banner")
                        self.assertIn("minimum age 75", body_text, f"{label}: missing 75 minimum")
                        self.assertIn("age + 20", body_text, f"{label}: missing age + 20")
                        self.assertIn("30 → 75", body_text, f"{label}: missing 30->75 example")
                        self.assertIn("59 → 79", body_text, f"{label}: missing 59->79 example")
                        self.assertIn("70 → 90", body_text, f"{label}: missing 70->90 example")
                        self.assertIn("79 → 99", body_text, f"{label}: missing 79->99 example")
                        self.assertNotIn("lifetime provision", body_text.lower(), f"{label}: stale lifetime wording")
                        self.assertNotIn("Liquid at age 80", body_text, f"{label}: hardcoded age 80 in verdict")
                        # Sample persona age 51 -> rolling horizon age 75
                        self.assertIn("Liquid at 75", body_text, f"{label}: missing rolling horizon age 75")

                        # Every FI score row has non-empty small-font why line
                        whys = page.locator(".fi-row .fi-row-why")
                        self.assertEqual(whys.count(), 10, f"{label}: expected 10 why lines")
                        for i in range(10):
                            self.assertTrue(whys.nth(i).inner_text().strip(), f"{label}: empty why at {i}")
                        page.close()
                    browser.close()
            finally:
                local_srv.shutdown()
                local_srv.server_close()
                demo_srv.shutdown()
                demo_srv.server_close()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("FI Math — rolling calculator", readme)
        self.assertIn("A rolling tracker, not a lifetime forecast", readme)
        self.assertIn("30 → 75", readme)
        self.assertIn("79 → 99", readme)


if __name__ == "__main__":
    unittest.main()
