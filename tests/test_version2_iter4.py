"""Acceptance tests for Version 2 Iteration 4 (prompts/version2-iteration4-spec.md):
- Mortgage fifth expense category (balance, rate %, 30/20/15/10 fixed with monthly preview,
  ARM note, amortization, payoff year, total interest, fixed nominal never inflated,
  Capacity net worth nets remaining balance, MC includes mortgage, settings JSON round-trip,
  default $0 leaves figures unchanged).
- STRC yield in Cash bucket (editable 10% ROC on STRC portion, idle cash at cash rate,
  effective cash growth labeled, used in Capacity & MC).
- Sticky copyable status messages in local app and public web demo.
- Exact GitHub sample-data URL (https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data).
- How This Works parity (Install / Guide / Opinionated framework) in local app and demo,
  and duplicate Live guide quests removed from demo.
- Drift gap labels staggered/clamped; Erase panel wraps cleanly.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from datetime import date
from pathlib import Path

import main
import portfolio_calc as pc


ROOT = Path(__file__).resolve().parent.parent
SAMPLE_URL = "https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data"


class TestMortgageFifthCategory(unittest.TestCase):
    def test_acceptance_400k_6_5pct_30yr_start_2027(self) -> None:
        m = pc.mortgage_amortization(400_000, 6.5, 30, 2027)
        self.assertEqual(m["balance"], 400_000.0)
        self.assertEqual(m["rate_pct"], 6.5)
        self.assertEqual(m["term_years"], 30)
        self.assertEqual(m["start_year"], 2027)
        self.assertAlmostEqual(m["monthly_payment"], 2528.27, places=2)
        self.assertEqual(m["payoff_year"], 2056)
        self.assertEqual(m["total_interest"], 510178)
        # All 4 fixed terms previewed
        self.assertEqual(sorted(m["term_previews"].keys()), ["10", "15", "20", "30"])
        self.assertAlmostEqual(m["term_previews"]["30"], 2528.27, places=2)
        # Schedule amortizes down to 0 by payoff year
        self.assertEqual(m["by_year"][2056]["ending_balance"], 0.0)
        self.assertGreater(m["by_year"][2027]["ending_balance"], 390_000.0)

    def test_mortgage_payment_fixed_nominal_never_inflated(self) -> None:
        profile = {
            "dob": "1976-06-15",
            "filing_status": "MFJ",
            "expense_inputs": {
                "living_annual": 50_000,
                "child_dobs": [],
                "medical_per_person_monthly": 1000,
                "medical_persons": 2,
                "property_tax_monthly": 1000,
                "inflation_pct": 6.0,
                "mortgage_balance": 400_000,
                "mortgage_rate_pct": 6.5,
                "mortgage_term_years": 30,
                "mortgage_start_year": 2027,
            },
        }
        exp = pc.expense_projection(profile, today=date(2026, 12, 27))
        self.assertIn("ARM", exp["mortgage_summary"]["arm_note"])
        rows = exp["rows"]
        self.assertEqual(rows[0]["year"], 2027)
        # Living inflates year-over-year, mortgage stays constant nominal every year
        self.assertGreater(rows[5]["living"], rows[0]["living"])
        self.assertEqual(rows[0]["mortgage"], rows[5]["mortgage"])
        self.assertEqual(rows[0]["mortgage"], rows[20]["mortgage"])
        self.assertAlmostEqual(rows[0]["mortgage"], 2528.27 * 12, delta=2.0)

    def test_default_zero_mortgage_unchanged(self) -> None:
        p_none = {"dob": "1976-06-15", "filing_status": "MFJ"}
        p_zero = {
            "dob": "1976-06-15",
            "filing_status": "MFJ",
            "expense_inputs": {"mortgage_balance": 0},
        }
        e1 = pc.expense_projection(p_none, today=date(2026, 12, 27))
        e2 = pc.expense_projection(p_zero, today=date(2026, 12, 27))
        self.assertEqual(e1["rows"], e2["rows"])
        self.assertEqual(e1["totals"]["mortgage"], 0)

    def test_capacity_nets_remaining_mortgage_balance(self) -> None:
        lots = [
            {"bank": "Bank", "account": "Taxable", "account_type": "Taxable", "asset": "VTI", "shares": 20_000, "cost_per_share": 100, "acquired_date": "2020-01-01"},
            {"bank": "Bank", "account": "Taxable", "account_type": "Taxable", "asset": "CASH_USD", "shares": 500_000, "cost_per_share": 1, "acquired_date": "2020-01-01"},
        ]
        prices = {"VTI": 250.0}
        profile_base = {
            "dob": "1976-06-15",
            "filing_status": "MFJ",
            "home_value": 1_000_000.0,
        }
        profile_mort = {
            "dob": "1976-06-15",
            "filing_status": "MFJ",
            "home_value": 1_000_000.0,
            "expense_inputs": {
                "mortgage_balance": 400_000,
                "mortgage_rate_pct": 6.5,
                "mortgage_term_years": 30,
                "mortgage_start_year": 2027,
            },
        }
        cap_base = pc.capacity_projection(lots, prices, 1_000_000.0, profile_base, today=date(2026, 12, 27))
        cap_mort = pc.capacity_projection(lots, prices, 1_000_000.0, profile_mort, today=date(2026, 12, 27))
        r0 = cap_mort["rows"][0]
        self.assertGreater(r0["mortgage_balance"], 390_000)
        self.assertEqual(r0["net_worth"], round(r0["liquid"] + r0["home"] - r0["mortgage_balance"]))
        # Higher expenses with mortgage reduce liquid at 80
        self.assertLess(cap_mort["liquid_at_80_nominal"], cap_base["liquid_at_80_nominal"])

    def test_settings_json_roundtrip_preserves_mortgage_and_strc(self) -> None:
        profile = {
            "expense_inputs": {
                "mortgage_balance": 400_000,
                "mortgage_rate_pct": 6.5,
                "mortgage_term_years": 15,
                "mortgage_start_year": 2027,
            },
            "growth_pct": {
                "strc_yield_pct": 11.5,
            },
        }
        s = pc.v2_settings_from_profile(profile)
        self.assertEqual(s["expense_inputs"]["mortgage_balance"], 400_000.0)
        self.assertEqual(s["expense_inputs"]["mortgage_rate_pct"], 6.5)
        self.assertEqual(s["expense_inputs"]["mortgage_term_years"], 15)
        self.assertEqual(s["expense_inputs"]["mortgage_start_year"], 2027)
        self.assertEqual(s["growth_pct"]["strc_yield_pct"], 11.5)


class TestStrcYieldInCashBucket(unittest.TestCase):
    def test_strc_share_raises_effective_cash_growth(self) -> None:
        lots_with_strc = [
            {"bank": "Bank", "account": "Taxable", "account_type": "Taxable", "asset": "STRC", "shares": 2_000, "cost_per_share": 100, "acquired_date": "2024-01-01"},
            {"bank": "Bank", "account": "Taxable", "account_type": "Taxable", "asset": "CASH_USD", "shares": 200_000, "cost_per_share": 1, "acquired_date": "2024-01-01"},
            {"bank": "Bank", "account": "Taxable", "account_type": "Taxable", "asset": "VTI", "shares": 10_000, "cost_per_share": 100, "acquired_date": "2020-01-01"},
        ]
        lots_cash_only = [
            {"bank": "Bank", "account": "Taxable", "account_type": "Taxable", "asset": "CASH_USD", "shares": 400_000, "cost_per_share": 1, "acquired_date": "2024-01-01"},
            {"bank": "Bank", "account": "Taxable", "account_type": "Taxable", "asset": "VTI", "shares": 10_000, "cost_per_share": 100, "acquired_date": "2020-01-01"},
        ]
        prices = {"STRC": 100.0, "VTI": 250.0}
        profile = {"dob": "1976-06-15", "filing_status": "MFJ", "home_value": 500_000.0}
        cap_strc = pc.capacity_projection(lots_with_strc, prices, 500_000.0, profile, today=date(2026, 12, 27))
        cap_cash = pc.capacity_projection(lots_cash_only, prices, 500_000.0, profile, today=date(2026, 12, 27))
        # 50% STRC at 10% + 50% idle cash at 0% = 5.0% effective cash growth
        self.assertAlmostEqual(cap_strc["strc_share_pct"], 50.0, places=1)
        self.assertAlmostEqual(cap_strc["effective_cash_growth_pct"], 5.0, places=2)
        self.assertEqual(cap_cash["strc_share_pct"], 0.0)
        self.assertEqual(cap_cash["effective_cash_growth_pct"], 0.0)
        self.assertGreater(cap_strc["blended_liquid_growth_pct"], cap_cash["blended_liquid_growth_pct"])
        self.assertGreater(cap_strc["liquid_at_80_nominal"], cap_cash["liquid_at_80_nominal"])

    def test_mc_js_accepts_effective_cash_growth_and_mortgage(self) -> None:
        script = r"""
        const mc = require('./local_web/mc.js');
        const base = mc.runMonteCarlo({
          startTaxable: 2500000, startIra: 1000000, startHome: 1000000,
          startYear: 2027, startAge: 50, endAge: 80, filingMarried: true,
          expenseInputs: { living_annual: 50000, child_dobs: [], medical_per_person_monthly: 1000, medical_persons: 2, property_tax_monthly: 1000, inflation_pct: 6 },
          taxInputs: { gain_share_pct: 100 },
          growthPct: { bitcoin: 8, gold: 2, equities: 6, cash: 0, home: 2 },
          effectiveCashGrowthPct: 0,
          volatilityPct: { bitcoin: 50, gold: 15, equities: 16, cash: 0, home: 5 },
          monteCarlo: { paths: 200, seed: 42, inflation_sd_pct: 2 }
        });
        const withStrc = mc.runMonteCarlo({
          startTaxable: 2500000, startIra: 1000000, startHome: 1000000,
          startYear: 2027, startAge: 50, endAge: 80, filingMarried: true,
          expenseInputs: { living_annual: 50000, child_dobs: [], medical_per_person_monthly: 1000, medical_persons: 2, property_tax_monthly: 1000, inflation_pct: 6 },
          taxInputs: { gain_share_pct: 100 },
          growthPct: { bitcoin: 8, gold: 2, equities: 6, cash: 0, home: 2 },
          effectiveCashGrowthPct: 5.0,
          volatilityPct: { bitcoin: 50, gold: 15, equities: 16, cash: 0, home: 5 },
          monteCarlo: { paths: 200, seed: 42, inflation_sd_pct: 2 }
        });
        const withMort = mc.runMonteCarlo({
          startTaxable: 2500000, startIra: 1000000, startHome: 1000000,
          startYear: 2027, startAge: 50, endAge: 80, filingMarried: true,
          expenseInputs: { living_annual: 50000, child_dobs: [], medical_per_person_monthly: 1000, medical_persons: 2, property_tax_monthly: 1000, inflation_pct: 6, mortgage_balance: 400000, mortgage_rate_pct: 6.5, mortgage_term_years: 30, mortgage_start_year: 2027 },
          taxInputs: { gain_share_pct: 100 },
          growthPct: { bitcoin: 8, gold: 2, equities: 6, cash: 0, home: 2 },
          effectiveCashGrowthPct: 0,
          volatilityPct: { bitcoin: 50, gold: 15, equities: 16, cash: 0, home: 5 },
          monteCarlo: { paths: 200, seed: 42, inflation_sd_pct: 2 }
        });
        console.log(JSON.stringify({ base: base.medianNom, strc: withStrc.medianNom, mort: withMort.medianNom }));
        """
        out = subprocess.check_output(["node", "-e", script], cwd=str(ROOT), text=True)
        res = json.loads(out.strip())
        self.assertGreater(res["strc"], res["base"])
        self.assertLess(res["mort"], res["base"])


class TestIter4UiParityAndCleanup(unittest.TestCase):
    def test_sticky_messages_in_both_stylesheets(self) -> None:
        local_css = (ROOT / "local_web" / "style.css").read_text(encoding="utf-8")
        demo_css = (ROOT / "web_demo" / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn("position: sticky;", local_css)
        self.assertIn(".erase-note", local_css)
        self.assertIn("overflow-wrap: anywhere", local_css)
        self.assertIn(".status-stack {\n  position: sticky;", demo_css)

    def test_exact_sample_data_url_everywhere(self) -> None:
        local_html = (ROOT / "local_web" / "index.html").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        bundle = main.load_sample_bundle()
        demo_html = main.render_demo_page(bundle)
        self.assertIn(SAMPLE_URL, local_html)
        self.assertIn(SAMPLE_URL, readme)
        self.assertIn(SAMPLE_URL, demo_html)

    def test_how_parity_and_demo_live_guide_removed(self) -> None:
        local_html = (ROOT / "local_web" / "index.html").read_text(encoding="utf-8")
        bundle = main.load_sample_bundle()
        demo_html = main.render_demo_page(bundle)
        for html_doc in (local_html, demo_html):
            self.assertTrue(
                "<h3>Install</h3>" in html_doc or "<h3>Install FI Math</h3>" in html_doc
            )
            self.assertIn("<h3>Guide</h3>", html_doc)
            self.assertIn("<h3>Opinionated framework</h3>", html_doc)
            self.assertIn("bonds are dead", html_doc.lower())
            self.assertIn("sweat the ira to 75", html_doc.lower())
            self.assertIn("0% ltcg", html_doc.lower())
            self.assertIn("medi-cal opportunistic", html_doc.lower())
        # Duplicate Live guide quests removed from demo
        self.assertNotIn('id="guide-panel"', demo_html)
        self.assertNotIn('id="btn-reopen-guide"', demo_html)
        self.assertNotIn('id="quest-list"', demo_html)


if __name__ == "__main__":
    unittest.main()
