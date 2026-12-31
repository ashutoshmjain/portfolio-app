"""Tests for Version 2 Iteration 14 (prompts/version2-iteration14-spec.md).

All tests use synthetic fixtures (no owner data):
1. One shared tax/draw engine: expense_projection & capacity_projection produce identical
   tax/net_draw/rmd/from_taxable/from_ira every year (age 74 -> 75 RMD jump -> 76) +
   hand-computed liquid progression with pre-growth prior_year_end_ira.
2. Net Draw one definition: gross_total = expenses_incl_tax = buckets + tax,
   net_draw = max(0, buckets + tax - other_income), footing exact on both panels.
3. Single-source dividends (Live vs Override precedence in projections & settings JSON)
   and STRC (Fetched trailing yield vs Assumption growth rate never conflated).
4. Known non-payers (TSLA, GLD, SLV, IBIT, TBIT, BTC, ETH) -> None, '—', '$0', no badge;
   '?' only when fetch fails for a known/potential payer.
5. Rounding/DOB/backup/refresh: DOB stored/exported YYYY-MM-DD (no float), refresh partial
   message reports explicit quote & yield counts, rendered desktop + 390px checks.
"""

import json
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path

import local_app
import main as web_demo_main
import portfolio_calc as pc


def _lot(account, asset, shares, cost_basis=None, account_type="Taxable"):
    return {
        "account": account,
        "asset": asset,
        "shares": float(shares),
        "cost_basis": float(cost_basis if cost_basis is not None else shares),
        "account_type": account_type,
        "lot_id": "",
        "acquired": "",
        "sold_date": "",
        "sold_price": None,
    }


def _synthetic_profile(**overrides):
    prof = {
        "date_of_birth": "1953-01-01",  # age 74 in 2027 (start_year), 75 in 2028 (RMD), 76 in 2029
        "family_size": 2,
        "home_value": 500_000.0,
        "expense_inputs": {
            "living_annual": 50_000.0,
            "travel_annual": 10_000.0,
            "medical_per_person_monthly": 800.0,
            "medical_persons": 2,
            "property_tax_monthly": 500.0,
            "inflation_pct": 3.0,
            "child_dobs": [],
            "mortgage_balance": 0.0,
        },
        "tax_inputs": {
            "pension_annual": 0.0,
            "dividends_annual": 0.0,
            "wages_annual": 0.0,
            "social_security_owner_annual": 20_000.0,
            "social_security_spouse_annual": 10_000.0,
            "gain_share_pct": 50.0,
            "tax_index_pct": 3.0,
        },
        "growth_pct": {
            "bitcoin": 8.0,
            "gold": 2.0,
            "equities": 6.0,
            "cash": 0.0,
            "home": 2.0,
            "strc_yield_pct": 10.0,
        },
    }
    prof.update(overrides)
    return prof


class TestIteration14SharedEngineAndNetDraw(unittest.TestCase):
    def test_age_74_to_76_identical_rows_and_rmd_tax_jump(self):
        # Synthetic profile age 74 in 2027 -> age 75 in 2028 (RMD starts) -> age 76 in 2029
        prof = _synthetic_profile()
        lots = [
            _lot("Taxable", "VTI", 2000.0, 400_000.0, "Taxable"),         # $600k taxable
            _lot("Trad IRA", "VTI", 10000.0, 1_500_000.0, "Traditional IRA"),  # $3M IRA -> large RMD at 75
            _lot("Checking", "CASH_USD", 100_000.0, 100_000.0, "Bank"),
        ]
        prices = {"VTI": 300.0, "CASH_USD": 1.0}
        today = date(2026, 6, 1)

        sim = pc._simulate_projection_years(
            prof, lots=lots, prices=prices, home_value=500_000.0, today=today, live_dividends=4_500.0
        )
        exp = pc.expense_projection(prof, today=today, _sim=sim)
        cap = pc.capacity_projection(lots, prices, 500_000.0, prof, today=today, _sim=sim)

        self.assertEqual(len(exp["rows"]), len(cap["rows"]))
        self.assertEqual(exp["rows"][0]["age"], 74)
        self.assertEqual(exp["rows"][1]["age"], 75)
        self.assertEqual(exp["rows"][2]["age"], 76)

        # Every single year: Expenses rows == Capacity rows for all shared tax/draw fields
        for er, cr in zip(exp["rows"], cap["rows"]):
            for key in ("tax", "net_draw", "net_total", "other_income", "rmd", "from_taxable", "from_ira", "gross_total", "expenses_incl_tax"):
                self.assertEqual(er[key], cr[key], f"Mismatch on {key} at age {er['age']}")
            # Net Draw one definition & exact footing
            buckets = er["living"] + er["travel"] + er["education"] + er["medical"] + er["mortgage"] + er["property_tax"]
            self.assertEqual(er["buckets_total"], buckets)
            self.assertEqual(er["gross_total"], buckets + er["tax"])
            self.assertEqual(er["expenses_incl_tax"], buckets + er["tax"])
            self.assertEqual(er["net_draw"], max(0, buckets + er["tax"] - er["other_income"]))
            self.assertEqual(er["net_total"], er["net_draw"])

        # Age 74 has no RMD; age 75 RMD triggers a clear tax jump
        r74, r75, r76 = exp["rows"][0], exp["rows"][1], exp["rows"][2]
        self.assertIsNone(r74["rmd"])
        self.assertGreater(r75["rmd"], 100_000)
        self.assertGreater(r75["tax"], r74["tax"] + 10_000)
        self.assertGreater(r76["rmd"], 100_000)

    def test_hand_computed_liquid_progression_and_pre_growth_rmd_basis(self):
        # Clean synthetic numbers: $1,000,000 taxable + $1,000,000 IRA, 0% STRC, 0% other income
        # Blended liquid growth = (15*8 + 15*2 + 35*6 + 15*0) / 80 = 360 / 80 = 4.5%
        prof = _synthetic_profile(
            date_of_birth="1952-01-01",  # age 75 in 2027 (start_year)
            tax_inputs={
                "pension_annual": 0.0,
                "dividends_annual": 0.0,
                "wages_annual": 0.0,
                "social_security_owner_annual": 0.0,
                "social_security_spouse_annual": 0.0,
                "gain_share_pct": 0.0,
                "tax_index_pct": 3.0,
            },
            expense_inputs={
                "living_annual": 40_000.0,
                "travel_annual": 0.0,
                "medical_per_person_monthly": 0.0,
                "medical_persons": 0,
                "property_tax_monthly": 0.0,
                "inflation_pct": 0.0,
                "child_dobs": [],
                "mortgage_balance": 0.0,
            },
        )
        lots = [
            _lot("Taxable", "VTI", 1000.0, 1_000_000.0, "Taxable"),
            _lot("IRA", "VTI", 1000.0, 1_000_000.0, "Traditional IRA"),
        ]
        prices = {"VTI": 1000.0}
        cap = pc.capacity_projection(lots, prices, 0.0, prof, today=date(2026, 6, 1))
        self.assertAlmostEqual(cap["blended_liquid_growth_pct"], 4.5, places=4)

        r0 = cap["rows"][0]
        # Prior year-end IRA saved BEFORE growth = $1,000,000
        self.assertEqual(r0["rmd_basis_ira"], 1_000_000)
        expected_rmd = 1_000_000.0 / pc.RMD_DIVISORS[75]
        self.assertAlmostEqual(r0["rmd"], round(expected_rmd), delta=1)
        # Pools grow 4.5% before draw: taxable = 1,045,000; ira = 1,045,000
        # RMD (~$40,650) covers $40,000 living + small tax; any surplus reinvested in taxable
        expected_end_ira = 1_045_000.0 - expected_rmd
        self.assertAlmostEqual(r0["ira_end"], round(expected_end_ira), delta=2)
        expected_end_liq = 2_090_000.0 - (40_000.0 + r0["tax"])
        self.assertAlmostEqual(r0["liquid"], round(expected_end_liq), delta=3)


class TestIteration14DividendsStrcAndNonPayers(unittest.TestCase):
    def test_single_source_dividends_live_vs_override_precedence(self):
        prof_live = _synthetic_profile()
        lots = [_lot("Taxable", "VTI", 1000.0, 200_000.0, "Taxable")]
        prices = {"VTI": 300.0}
        today = date(2026, 6, 1)

        # 1) No override -> live_dividends flows into projection and is labeled 'live'
        exp_live = pc.expense_projection(prof_live, today=today, lots=lots, prices=prices, live_dividends=6_500.0)
        self.assertEqual(exp_live["dividends_source"], "live")
        self.assertEqual(exp_live["dividends_effective"], 6_500.0)

        # 2) Explicit override -> overrides live_dividends and is labeled 'override'
        prof_ov = _synthetic_profile()
        prof_ov["tax_inputs"]["dividends_override"] = 2_000.0
        exp_ov = pc.expense_projection(prof_ov, today=today, lots=lots, prices=prices, live_dividends=6_500.0)
        self.assertEqual(exp_ov["dividends_source"], "override")
        self.assertEqual(exp_ov["dividends_effective"], 2_000.0)
        # Year-1 other_income reflects exact $6,500 - $2,000 = $4,500 difference
        self.assertEqual(exp_live["rows"][0]["other_income"] - exp_ov["rows"][0]["other_income"], 4_500)

        # 3) Settings JSON export/import round-trip preserves override & clearing reverts to live
        exported = pc.export_settings_v2(prof_ov)
        self.assertEqual(exported["tax_inputs"]["dividends_source"], "override")
        self.assertEqual(exported["tax_inputs"]["dividends_override"], 2_000.0)
        exported["tax_inputs"]["dividends_override"] = None
        exported["tax_inputs"]["dividends_source"] = "live"
        reimported, _ = pc.import_settings_v2(prof_ov, exported)
        exp_back = pc.expense_projection(reimported, today=today, lots=lots, prices=prices, live_dividends=6_500.0)
        self.assertEqual(exp_back["dividends_source"], "live")
        self.assertEqual(exp_back["dividends_effective"], 6_500.0)

    def test_strc_fetched_vs_assumption_never_conflated(self):
        lots = [
            _lot("Taxable", "STRC", 250.0, 25_000.0, "Taxable"),
            _lot("Checking", "CASH_USD", 75_000.0, 75_000.0, "Bank"),
        ]
        prices = {"STRC": 100.0, "CASH_USD": 1.0}
        prof = _synthetic_profile()
        prof["growth_pct"]["strc_yield_pct"] = 10.0  # Assumption

        # Fetched trailing yield differs (e.g., 8.4%) — Dividends shows Fetched, Capacity uses Assumption
        div = pc.dividends_summary(lots, prices, prof, fetched_yields={"STRC": 8.4})
        strc_row = next(r for r in div["rows"] if r["ticker"] == "STRC")
        self.assertEqual(strc_row["yield_source"], "fetched")
        self.assertEqual(strc_row["yield_pct"], 8.4)
        self.assertEqual(strc_row["character"], "ROC")
        self.assertEqual(div["magi_countable_total"], 0.0)

        cap = pc.capacity_projection(lots, prices, 0.0, prof, today=date(2026, 6, 1))
        self.assertEqual(cap["strc_yield_pct"], 10.0)
        self.assertEqual(cap["strc_yield_label"], "Assumption")
        # 25% STRC * 10% assumption = 2.5% effective cash growth (not 8.4%)
        self.assertAlmostEqual(cap["effective_cash_growth_pct"], 2.5, places=2)

    def test_known_non_payers_tsla_and_others_none_dash_zero_no_badge(self):
        for tk in ("TSLA", "GLD", "SLV", "IBIT", "TBIT", "BTC", "ETH"):
            self.assertIn(tk, pc.NON_DIVIDEND_TICKERS)
        lots = [
            _lot("Taxable", "TSLA", 100.0, 20_000.0, "Taxable"),
            _lot("Taxable", "GLD", 50.0, 15_000.0, "Taxable"),
            _lot("Taxable", "TBIT", 200.0, 4_000.0, "Taxable"),
            _lot("Taxable", "VTI", 100.0, 25_000.0, "Taxable"),  # known payer, missing fetch -> '?'
        ]
        prices = {"TSLA": 250.0, "GLD": 400.0, "TBIT": 20.0, "VTI": 300.0}
        div = pc.dividends_summary(lots, prices, prof={}, fetched_yields={})
        by_tk = {r["ticker"]: r for r in div["rows"]}

        for non_payer in ("TSLA", "GLD", "TBIT"):
            r = by_tk[non_payer]
            self.assertEqual(r["character"], "None")
            self.assertEqual(r["yield_fmt"], "—")
            self.assertEqual(r["annual_income"], 0.0)
            self.assertEqual(r["annual_income_fmt"], "$0")
            self.assertEqual(r["yield_source"], "none")

        # Only VTI (known payer with missing fetch) triggers '?'
        self.assertEqual(by_tk["VTI"]["yield_fmt"], "?")
        self.assertEqual(by_tk["VTI"]["annual_income_fmt"], "?")
        self.assertEqual(by_tk["VTI"]["yield_source"], "missing")
        self.assertEqual(div["unknown_yield_count"], 1)


class TestIteration14DobRefreshAndRendered(unittest.TestCase):
    def test_dob_stored_yyyy_mm_dd_no_float_and_refresh_partial_counts(self):
        self.assertEqual(pc.normalize_dob("1968-06-15"), "1968-06-15")
        self.assertEqual(pc.normalize_dob("1968-06-15T00:00:00Z"), "1968-06-15")
        self.assertEqual(pc.normalize_dob(1968.0), "")
        self.assertEqual(pc.normalize_dob("1968.0"), "")

        with tempfile.TemporaryDirectory() as td:
            def _q(tk):
                if tk == "VTI":
                    return (340.0, 0.5, None)
                return (None, None, f"{tk}: timeout")

            store = local_app.LocalStore(
                Path(td),
                quote_fetcher=_q,
                year_start_fetcher=lambda sym, y: 336.31 if sym == "VTI" else None,
            )
            store.yield_fetcher = lambda tk, px: (_ for _ in ()).throw(TimeoutError("slow"))
            # Add two lots so 1 quote succeeds, 1 fails, and 1 yield fails
            csv_txt = (
                "account,account_type,asset,shares,cost_basis\n"
                "Taxable,Taxable,VTI,100,25000\n"
                "Taxable,Taxable,MSFT,50,15000\n"
            )
            store.upload_csv(csv_txt, "lots.csv")
            # Reject float DOB via update_setup
            bad_dash, bad_msg = store.update_setup({"date_of_birth": "1968.0"})
            self.assertIsNone(bad_dash)
            self.assertIn("YYYY-MM", bad_msg)
            ok_dash, _ = store.update_setup({"date_of_birth": "1968-06-15"})
            self.assertEqual(ok_dash["setup"]["date_of_birth"], "1968-06-15")

            # Partial refresh message reports explicit X/Y quote counts and yield counts
            _dash, msg, meta = store.refresh_quotes()
            self.assertIn("1/", msg)
            self.assertIn("kept last-known", msg)
            self.assertIn("yields 0/", msg)
            self.assertIn("timed out/unavailable", msg)
            self.assertEqual(meta["refreshed"], ["VTI"])

    def test_rendered_desktop_and_390px_expenses_dividends_strc(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright not installed")

        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            data_dir.mkdir()
            srv, token, store = local_app.create_server(data_dir=data_dir, port=0)
            csv_txt = (
                "bank,account,account_type,asset,shares\n"
                "Broker,Taxable,Taxable,TSLA,10\n"
                "Broker,Taxable,Taxable,STRC,100\n"
                "Broker,Taxable,Taxable,VTI,200\n"
                "Bank,Checking,Cash,CASH_USD,40000\n"
            )
            up_dash, up_msg, _ = store.upload_csv(csv_txt, "lots.csv")
            self.assertIsNotNone(up_dash, up_msg)
            store.prices_cache.write_text(
                json.dumps({
                    "prices": {"TSLA": 250.0, "STRC": 100.0, "VTI": 300.0},
                    "yields": {"STRC": 8.5, "VTI": 1.3},
                }),
                encoding="utf-8",
            )
            store.update_setup({"date_of_birth": "1968-06-15", "family_size": 2})

            port = srv.server_address[1]
            url = f"http://127.0.0.1:{port}/?token={token}"
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    for width in (1280, 390):
                        page = browser.new_page(viewport={"width": width, "height": 900})
                        page.goto(url, wait_until="networkidle")
                        page.wait_for_selector("#exp-body tr")
                        overflow = page.evaluate(
                            "document.documentElement.scrollWidth - document.documentElement.clientWidth"
                        )
                        self.assertLessEqual(overflow, 1, f"Horizontal overflow at {width}px: {overflow}")
                        headers = page.eval_on_selector_all(
                            "#exp-table thead th", "els => els.map(e => e.textContent.trim())"
                        )
                        self.assertIn("Gross incl. tax", headers)
                        self.assertIn("Net Draw", headers)
                        # TSLA row in Dividends: $0 and NO badge
                        tsla_badges = page.eval_on_selector_all(
                            'tr[data-div-ticker="TSLA"] .div-badge', "els => els.length"
                        )
                        self.assertEqual(tsla_badges, 0)
                        tsla_text = page.locator('tr[data-div-ticker="TSLA"]').inner_text()
                        self.assertIn("$0", tsla_text)
                        # Open expense inputs details and verify Live badge
                        page.locator("#exp-inputs-details summary").click()
                        self.assertEqual(page.locator("#tax-div-source-badge").inner_text().strip(), "Live")
                        # Capacity STRC banner labels Assumption and Fetched distinctly
                        strc_note = page.locator("#cap-strc-note").inner_text()
                        self.assertIn("Assumption", strc_note)
                        self.assertIn("Fetched", strc_note)
                        page.close()
                    browser.close()
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
