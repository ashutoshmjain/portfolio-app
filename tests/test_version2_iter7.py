"""Acceptance tests for Version 2 Iteration 7 (prompts/version2-iteration7-spec.md):
1. Expenses Mortgage / Property-tax column fix — rendered Playwright header-lookup test
   (never hardcoded cell index) for both default $0 mortgage and $400K/6.5%/30yr mortgage.
2. Liquidity account holdings — every account expands to lots + Cash balance summing to
   account total; Expand all / Collapse all; persisted across reload; 390px no overflow.
3. Dividends panel (after Holdings) — taxable/non-IRA lots only, yield fetch + editable
   override persisted in settings JSON round-trip, Qualified/Ordinary/ROC/None/? characters,
   MAGI-countable subtotal excluding ROC, missing yield '?', December MAGI warning, demo parity.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

import local_app
import main as demo_main
import portfolio_calc as pc


ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = ROOT / "web_demo" / "sample_data"


class TestDividendsAndLiquidityCalc(unittest.TestCase):
    def test_liquidity_account_lots_sum_to_account_total_and_include_cash(self) -> None:
        lots = [
            {"bank": "Harbor", "account": "Taxable", "account_type": "Taxable", "asset": "VTI", "shares": 100, "cost": 200, "acquired": "2020-01-01"},
            {"bank": "Harbor", "account": "Taxable", "account_type": "Taxable", "asset": "GLD", "shares": 50, "cost": 180, "acquired": "2021-01-01"},
            {"bank": "Harbor", "account": "Taxable", "account_type": "Taxable", "asset": "CASH_USD", "shares": 12500},
            {"bank": "Summit", "account": "IRA", "account_type": "Traditional IRA", "asset": "VTI", "shares": 200, "cost": 150, "acquired": "2019-01-01"},
        ]
        prices = {"VTI": 280.0, "GLD": 250.0}
        liq = pc.liquidity_by_bank(lots, prices)
        for bank in liq.values():
            for acct_name, acct in bank["accounts"].items():
                acct_total = acct["under"] + acct["over"]
                lot_sum = sum(l["value"] for l in acct["lots"])
                self.assertAlmostEqual(lot_sum, acct_total, delta=1.0, msg=f"{acct_name} lots != total")
        tax_lots = liq["harbor"]["accounts"]["Taxable"]["lots"]
        cash_rows = [l for l in tax_lots if l["is_cash"]]
        self.assertEqual(len(cash_rows), 1)
        self.assertEqual(cash_rows[0]["label"], "Cash balance")
        self.assertEqual(cash_rows[0]["value"], 12500.0)

    def test_dividends_totals_magi_excludes_roc_and_ira_excluded(self) -> None:
        lots = [
            # Taxable Qualified
            {"bank": "Schwab", "account": "Trust", "account_type": "Taxable", "asset": "VTI", "shares": 1000, "cost": 200, "acquired": "2020-01-01"},
            # Taxable ROC (STRC) — MUST be excluded from MAGI-countable subtotal
            {"bank": "Schwab", "account": "Trust", "account_type": "Taxable", "asset": "STRC", "shares": 1000, "cost": 100, "acquired": "2025-01-01"},
            # Taxable Ordinary (overridden)
            {"bank": "Schwab", "account": "Trust", "account_type": "Taxable", "asset": "JEPI", "shares": 200, "cost": 50, "acquired": "2025-01-01"},
            # Taxable None-character (GLD) -> '—'
            {"bank": "Schwab", "account": "Trust", "account_type": "Taxable", "asset": "GLD", "shares": 100, "cost": 180, "acquired": "2021-01-01"},
            # Taxable unknown ticker without yield -> '?' (never silently $0)
            {"bank": "Schwab", "account": "Trust", "account_type": "Taxable", "asset": "MYSTERY", "shares": 50, "cost": 100, "acquired": "2024-01-01"},
            # IRA / Roth / HSA -> MUST be excluded
            {"bank": "Fidelity", "account": "Trad IRA", "account_type": "Traditional IRA", "asset": "VTI", "shares": 5000, "cost": 150, "acquired": "2018-01-01"},
            {"bank": "Fidelity", "account": "Roth", "account_type": "Roth IRA", "asset": "VTSAX", "shares": 1000, "cost": 100, "acquired": "2019-01-01"},
            {"bank": "Fidelity", "account": "HSA", "account_type": "HSA", "asset": "VTI", "shares": 300, "cost": 200, "acquired": "2022-01-01"},
            # Idle cash without yield -> excluded
            {"bank": "Bank", "account": "Checking", "account_type": "Cash", "asset": "CASH_USD", "shares": 50000},
        ]
        prices = {"VTI": 280.0, "STRC": 100.0, "JEPI": 50.0, "GLD": 250.0, "MYSTERY": 100.0, "VTSAX": 130.0}
        fetched_yields = {"VTI": 1.5, "STRC": 10.0, "JEPI": 7.0}
        prof = {"dividend_overrides": {"JEPI": {"character": "Ordinary"}}}

        dv = pc.dividends_summary(lots, prices, prof, fetched_yields=fetched_yields)
        by_tk = {r["ticker"]: r for r in dv["rows"]}

        # IRA/Roth/HSA & idle cash excluded
        self.assertEqual(dv["excluded_ira_hsa_lots"], 3)
        self.assertNotIn("VTSAX", by_tk)
        self.assertNotIn("CASH_USD", by_tk)
        self.assertEqual(by_tk["VTI"]["shares"], 1000.0)  # only taxable 1000 sh, not IRA's 5000

        # Exact arithmetic:
        # VTI: 1000 * 280 * 1.5% = $4,200 (Qualified)
        # STRC: 1000 * 100 * 10.0% = $10,000 (ROC)
        # JEPI: 200 * 50 * 7.0% = $700 (Ordinary)
        self.assertAlmostEqual(dv["qualified_total"], 4200.0, places=2)
        self.assertAlmostEqual(dv["roc_total"], 10000.0, places=2)
        self.assertAlmostEqual(dv["ordinary_total"], 700.0, places=2)
        self.assertAlmostEqual(dv["annual_total"], 14900.0, places=2)
        # MAGI-countable = Qualified + Ordinary = $4,900 (ROC $10,000 EXCLUDED!)
        self.assertAlmostEqual(dv["magi_countable_total"], 4900.0, places=2)

        # GLD is None-character -> yield '—', annual '$0' (Iteration 14 non-payers)
        self.assertEqual(by_tk["GLD"]["character"], "None")
        self.assertEqual(by_tk["GLD"]["yield_fmt"], "—")
        self.assertEqual(by_tk["GLD"]["annual_income_fmt"], "$0")

        # MYSTERY missing yield -> '?', never silently zero
        self.assertEqual(by_tk["MYSTERY"]["character"], "?")
        self.assertEqual(by_tk["MYSTERY"]["yield_fmt"], "?")
        self.assertEqual(by_tk["MYSTERY"]["annual_income_fmt"], "?")
        self.assertEqual(dv["unknown_yield_count"], 1)

        # December warning present
        self.assertIn("December distributions count", dv["december_warning"])

    def test_dividend_override_persists_and_settings_json_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            shutil.copy2(SAMPLE_DIR / "portfolio.csv", data_dir / "portfolio.csv")
            shutil.copy2(SAMPLE_DIR / "prices_cache.json", data_dir / "prices_cache.json")
            shutil.copy2(SAMPLE_DIR / "profile.json", data_dir / "profile.json")
            srv, _tok, store = local_app.create_server(data_dir=data_dir, port=0)
            srv.server_close()
            dash, msg = store.update_dividend_override({"ticker": "VTI", "yield_pct": "2.5", "character": "Ordinary"})
            self.assertIsNotNone(dash)
            self.assertIn("VTI", msg)
            vti_row = next(r for r in dash["dividends"]["rows"] if r["ticker"] == "VTI")
            self.assertEqual(vti_row["yield_pct"], 2.5)
            self.assertEqual(vti_row["character"], "Ordinary")
            self.assertEqual(vti_row["yield_source"], "override")
            # Round-trip through export_settings_v2 / import_settings_v2
            raw_bytes, _fname = store.export_settings_json_bytes()
            exported = json.loads(raw_bytes.decode("utf-8"))
            self.assertEqual(exported["dividend_overrides"]["VTI"], {"yield_pct": 2.5, "character": "Ordinary"})
            # Old settings without dividend_overrides import cleanly without blanking
            old_settings = {"format_version": 2, "expense_inputs": {"living_annual": 52000}}
            merged, _ = pc.import_settings_v2(pc.load_profile(str(data_dir / "profile.json")), old_settings)
            self.assertEqual(merged["dividend_overrides"]["VTI"], {"yield_pct": 2.5, "character": "Ordinary"})

    def test_demo_sample_dividends_populated_and_ira_excluded(self) -> None:
        bundle = demo_main.load_sample_bundle()
        payload = demo_main.compute_view_payload(
            bundle["lots"], bundle["prices"], bundle["home_value"], bundle, bundle["price_as_of"]
        )
        dv = payload["dividends"]
        # Sample taxable VTI: 800 * $280 * 1.35% = $3,024 Qualified (Summit IRA 1200 sh VTI excluded)
        self.assertAlmostEqual(dv["qualified_total"], 3024.0, places=2)
        self.assertAlmostEqual(dv["magi_countable_total"], 3024.0, places=2)
        self.assertGreater(dv["excluded_ira_hsa_lots"], 0)


class TestRenderedPlaywrightExpensesLiquidityDividends(unittest.TestCase):
    def test_rendered_expenses_header_lookup_liquidity_expand_and_dividends(self) -> None:
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            shutil.copy2(SAMPLE_DIR / "portfolio.csv", data_dir / "portfolio.csv")
            shutil.copy2(SAMPLE_DIR / "prices_cache.json", data_dir / "prices_cache.json")
            shutil.copy2(SAMPLE_DIR / "profile.json", data_dir / "profile.json")
            shutil.copy2(SAMPLE_DIR / "drift_log.csv", data_dir / "drift_log.csv")

            server, token, store = local_app.create_server(data_dir=data_dir, port=0)
            port = server.server_address[1]
            url = f"http://127.0.0.1:{port}/?token={token}"
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    page = browser.new_page(viewport={"width": 1280, "height": 880})
                    page.goto(url, wait_until="networkidle")
                    page.wait_for_selector("#exp-body tr", timeout=8000)

                    # 1. Header-lookup Expenses test (default $0 mortgage): Mortgage '—', Property tax '$12,000'
                    def read_expense_by_header():
                        return page.evaluate(
                            """() => {
                              const ths = Array.from(document.querySelectorAll('#exp-table thead th')).map(e => e.textContent.trim());
                              const idxYear = ths.indexOf('Year');
                              const idxMort = ths.indexOf('Mortgage');
                              const idxProp = ths.indexOf('Property tax');
                              const rows = Array.from(document.querySelectorAll('#exp-body tr')).map(tr => {
                                const tds = Array.from(tr.querySelectorAll('td')).map(td => td.textContent.trim());
                                return { year: tds[idxYear], mortgage: tds[idxMort], propTax: tds[idxProp] };
                              });
                              return { idxMort, idxProp, r0: rows[0], r5: rows[5] };
                            }"""
                        )

                    import datetime
                    next_yr = datetime.date.today().year + 1
                    exp_default = read_expense_by_header()
                    self.assertGreaterEqual(exp_default["idxMort"], 0)
                    self.assertGreaterEqual(exp_default["idxProp"], 0)
                    self.assertEqual(exp_default["r0"]["year"], str(next_yr))
                    self.assertEqual(exp_default["r0"]["mortgage"], "—")
                    self.assertEqual(exp_default["r0"]["propTax"], "$12,000")

                    # Now apply $400K / 6.5% / 30yr mortgage starting next_yr and re-verify by header lookup
                    store.update_v2_inputs({
                        "expense_inputs": {
                            "mortgage_balance": 400_000,
                            "mortgage_rate_pct": 6.5,
                            "mortgage_term_years": 30,
                            "mortgage_start_year": next_yr,
                        }
                    })
                    page.reload(wait_until="networkidle")
                    page.wait_for_selector("#exp-body tr", timeout=8000)
                    exp_mort = read_expense_by_header()
                    self.assertEqual(exp_mort["r0"]["mortgage"], "$30,339")
                    self.assertEqual(exp_mort["r5"]["mortgage"], "$30,339")  # fixed nominal!
                    self.assertEqual(exp_mort["r0"]["propTax"], "$12,000")
                    self.assertNotEqual(exp_mort["r5"]["propTax"], "$12,000")  # inflated!

                    # 2. Liquidity Expand all -> lots + Cash balance visible, persists across reload
                    page.click("#btn-liq-expand-all")
                    page.wait_for_selector("#liq-body tr.lot-sub-row", timeout=4000)
                    lot_texts_before = page.eval_on_selector_all(
                        "#liq-body tr.lot-sub-row", "els => els.map(e => e.textContent)"
                    )
                    self.assertTrue(any("Cash balance" in s for s in lot_texts_before))
                    self.assertTrue(any("VTI" in s for s in lot_texts_before))

                    page.reload(wait_until="networkidle")
                    page.wait_for_selector("#liq-body tr.lot-sub-row", timeout=4000)
                    lot_count_after = page.locator("#liq-body tr.lot-sub-row").count()
                    self.assertEqual(lot_count_after, len(lot_texts_before))

                    # 3. Dividends panel rendered after Holdings with December warning & sample VTI income
                    div_text = page.locator("#dividends").inner_text()
                    self.assertIn("December distributions count", div_text)
                    self.assertIn("$3,024", div_text)

                    # 4. Phone width (390px) zero horizontal overflow with Liquidity expanded & Dividends rendered
                    page.set_viewport_size({"width": 390, "height": 844})
                    ovf = page.evaluate(
                        "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
                    )
                    self.assertLessEqual(ovf["sw"], ovf["cw"], f"390px overflow: {ovf}")
                    page.close()
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
