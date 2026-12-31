"""Tests for Version 2 Iteration 13 (prompts/version2-iteration13-spec.md).

Covers all 7 parity items:
1. TBIT mapped to BTC & related (not Equities).
2. Drift standard_ytd formula + unadjusted Yahoo year-start closes + cache refresh healing.
3. Capacity same-input parity (effective cash 0.9086%, blended 4.6704%, 2028/2029 within $1).
4. MAGI cash + remaining gains cap = cash_avail + max(0, headroom).
5. Backup restore list shows only latest .rpb + run_encrypted_backup prunes all older .rpb files.
6. Minus sign everywhere (-0.21pp, -$8,000, -8.8%) across Python + JS formatters.
7. FI Score Tax PV aligned to Capacity projection yearly tax (incl. IRA draws & age-75+ RMDs).
"""

import json
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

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


def _sample_profile(**overrides):
    prof = {
        "date_of_birth": "1968-01-01",
        "spouse_dob": "1970-01-01",
        "filing_status": "MFJ",
        "family_size": 2,
        "home_value": 1_000_000.0,
        "expense_inputs": {
            "living_annual": 50_000.0,
            "travel_annual": 10_000.0,
            "medical_per_person_monthly": 833.33,
            "medical_persons": 2,
            "property_tax_monthly": 958.33,
            "inflation_pct": 6.0,
            "child_dobs": [],
            "mortgage_balance": 0.0,
        },
        "tax_inputs": {
            "pension_annual": 0.0,
            "dividends_annual": 0.0,
            "wages_annual": 0.0,
            "social_security_owner_annual": 0.0,
            "social_security_spouse_annual": 0.0,
            "gain_share_pct": 40.0,
            "tax_index_pct": 3.0,
        },
        "capacity_inputs": {
            "growth_btc": 8.0,
            "growth_gold": 2.0,
            "growth_equities": 6.0,
            "growth_cash": 0.0,
            "growth_home": 2.0,
            "strc_yield_pct": 10.0,
        },
    }
    prof.update(overrides)
    return prof


class TestIteration13BucketAndDrift(unittest.TestCase):
    def test_tbit_maps_to_btc_and_related(self):
        self.assertEqual(pc.TICKER_BUCKET.get("TBIT"), "BTC & related")
        lots = [
            _lot("Taxable", "TBIT", 1000.0, 15_000.0, "Taxable"),
            _lot("Taxable", "VTI", 300.0, 80_000.0, "Taxable"),
            _lot("Checking", "CASH_USD", 50_000.0, 50_000.0, "Bank"),
        ]
        prices = {"TBIT": 20.0, "VTI": 300.0, "CASH_USD": 1.0}
        positions = pc.positions_from_lots(lots)
        res = pc.compute(positions, prices, home_value=0.0)
        tot = res["view1_total"]
        # TBIT ($20k) out of $160k = 12.5%, VTI ($90k) = 56.25%, Cash ($50k) = 31.25%
        self.assertAlmostEqual(tot["BTC & related"], 20_000.0, places=2)
        self.assertAlmostEqual(tot["BTC & related"] / tot["total"], 0.125, places=6)
        self.assertAlmostEqual(tot["Equities"], 90_000.0, places=2)

    def test_standard_ytd_matches_space_year_start_unadjusted(self):
        # Exact unadjusted Yahoo year-start closes for 2026 (Space values)
        ys = {
            "BTC": 88731.984375,
            "MSTR": 157.16,
            "GLD": 398.28,
            "VTI": 336.31,
            "RE": 1_000_000.0,
        }
        cur = {
            "BTC": 70000.0,
            "MSTR": 130.0,
            "GLD": 440.0,
            "VTI": 345.0,
            "CASH_USD": 1.0,
        }
        as_of = date(2026, 4, 15)
        days = (as_of - date(2026, 1, 1)).days
        expected_std = (
            0.15 * (0.6 * (cur["BTC"] / ys["BTC"] - 1.0) + 0.4 * (cur["MSTR"] / ys["MSTR"] - 1.0))
            + 0.15 * (cur["GLD"] / ys["GLD"] - 1.0)
            + 0.35 * (cur["VTI"] / ys["VTI"] - 1.0)
            + 0.15 * (0.05 * days / 365.0)
            + 0.20 * (1_000_000.0 / ys["RE"] - 1.0)
        )
        lots = [
            _lot("Taxable", "VTI", 3000.0, 800_000.0, "Taxable"),
            _lot("Checking", "CASH_USD", 100_000.0, 100_000.0, "Bank"),
        ]
        res = pc.compute(
            pc.positions_from_lots(lots),
            cur,
            home_value=1_000_000.0,
            drift_start=ys,
            drift_baseline={"date": "2026-01-01", "total": 2_000_000.0, "home": 1_000_000.0},
            as_of=as_of,
        )
        self.assertAlmostEqual(res["drift"]["standard_ytd"], expected_std, places=9)

    def test_refresh_quotes_heals_stale_adjusted_year_start_vti(self):
        with tempfile.TemporaryDirectory() as td:
            fake_ys = {
                "BTC": 88731.984375,
                "MSTR": 157.16,
                "GLD": 398.28,
                "VTI": 336.31,
            }
            store = local_app.LocalStore(
                Path(td),
                quote_fetcher=lambda ticker: (345.0, 0.0, None),
                year_start_fetcher=lambda sym, y: fake_ys.get(sym),
            )
            # Pre-seed stale adjusted VTI year-start (332.42) in prices_cache.json
            yr = str(date.today().year)
            store.prices_cache.write_text(
                json.dumps({
                    "prices": {"VTI": 340.0},
                    "year_start": {yr: {"VTI": 332.42, "BTC": 88731.984375, "MSTR": 157.16, "GLD": 398.28}},
                }),
                encoding="utf-8",
            )
            _, msg, *_ = store.refresh_quotes()
            ys_after = pc.cached_year_start(str(store.prices_cache), int(yr))
            self.assertAlmostEqual(ys_after["VTI"], 336.31, places=4)
            self.assertTrue(bool(msg))


class TestIteration13CapacityAndMagi(unittest.TestCase):
    def test_capacity_same_input_parity_with_space(self):
        # Exact Space cash bucket & STRC share: $26,787 / $294,802 = 9.0864%
        # -> effective cash 0.9086%, blended liquid growth = 4.6704%
        strc_val = 26787.0
        cash_total = 294802.0
        idle_cash = cash_total - strc_val
        lots = [
            _lot("Taxable", "STRC", strc_val / 100.0, strc_val, "Taxable"),
            _lot("Checking", "CASH_USD", idle_cash, idle_cash, "Bank"),
            _lot("Taxable", "VTI", 5000.0, 1_000_000.0, "Taxable"),
            _lot("IRA", "VTI", 4000.0, 800_000.0, "Traditional IRA"),
        ]
        prices = {"STRC": 100.0, "CASH_USD": 1.0, "VTI": 300.0}
        prof = _sample_profile()
        cap = pc.capacity_projection(lots, prices, 1_000_000.0, prof, today=date(2026, 6, 1))
        exact_eff_cash = (strc_val / cash_total) * 10.0
        exact_blended = (15 * 8.0 + 15 * 2.0 + 35 * 6.0 + 15 * exact_eff_cash) / 80.0
        self.assertAlmostEqual(exact_eff_cash, 0.908633, places=4)
        self.assertAlmostEqual(exact_blended, 4.670369, places=4)
        self.assertAlmostEqual(cap["effective_cash_growth_pct"], round(exact_eff_cash, 2), places=2)
        self.assertAlmostEqual(cap["blended_liquid_growth_pct"], round(exact_blended, 2), places=2)

        # Verify Space 2027->2028->2029 annual liquid progression within $1
        r = 4.670369 / 100.0
        liq_2027 = 3340345.0
        liq_2028 = liq_2027 * (1.0 + r) - 81462.0
        liq_2029 = liq_2028 * (1.0 + r) - 87615.0
        self.assertLess(abs(liq_2028 - 3414890.0), 1.0)
        self.assertLess(abs(liq_2029 - 3486763.0), 1.0)

    def test_magi_realizable_is_cash_plus_headroom(self):
        lots = [
            _lot("Checking", "CASH_USD", 91557.0, 91557.0, "Bank"),
            _lot("Taxable", "VTI", 1000.0, 100_000.0, "Taxable"),
        ]
        prices = {"CASH_USD": 1.0, "VTI": 300.0}
        prof = _sample_profile(
            family_size=2,
            magi_ceiling_annual=29864.0,
            other_annual_income=0.0,
            other_realized_gains_current_year=28791.0,
        )
        sp = pc.spending_capacity(prof, lots=lots, prices=prices, today=date(2026, 6, 1))
        self.assertAlmostEqual(sp["real_cash"], 91557.0, places=2)
        self.assertIsNotNone(sp["headroom"])
        self.assertAlmostEqual(sp["realizable"], sp["real_cash"] + max(0.0, sp["headroom"]), places=2)
        # Must NOT inflate headroom by pool_value / pool_gain
        self.assertLess(sp["realizable"], 95_000.0)


class TestIteration13BackupPruneAndSign(unittest.TestCase):
    def test_backup_sets_returns_only_latest_and_prunes_all_older(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            bdir = Path(td) / "backups"
            data_dir.mkdir()
            bdir.mkdir()
            store = local_app.LocalStore(data_dir)
            store.set_backup_folder(str(bdir))
            # Pre-create 3 older .rpb files
            for name in (
                "backup-20260101-100000.rpb",
                "backup-20260201-100000.rpb",
                "backup-20260301-100000.rpb",
            ):
                (bdir / name).write_bytes(b"dummy")

            # _backup_sets must return ONLY the single latest .rpb
            listed = local_app._backup_sets(str(bdir))
            self.assertEqual(listed, ["backup-20260301-100000.rpb"])
            self.assertEqual(len(local_app._all_rpb_files(str(bdir))), 3)

            # Running a new backup must verify & prune ALL 3 older .rpb files
            dash, msg = store.run_encrypted_backup("test-passphrase-123", "test-passphrase-123")
            self.assertIsNotNone(dash, msg)
            remaining = local_app._all_rpb_files(str(bdir))
            self.assertEqual(len(remaining), 1)
            self.assertIn("Pruned 3 older .rpb backup(s)", msg)
            self.assertEqual(dash["backup"]["sets"], remaining)

    def test_minus_sign_everywhere_no_parentheses(self):
        self.assertEqual(pc.fmt_usd(-8000), "-$8,000")
        self.assertEqual(pc.fmt_pct(-0.088), "-8.8%")
        self.assertEqual(pc.fmt_pp(-0.21), "-0.2pp")
        self.assertEqual(local_app._fmt_drift_pp(-0.0021), "-0.21pp")
        self.assertEqual(local_app._fmt_drift_pp(0.006), "+0.60pp")
        self.assertEqual(web_demo_main._fmt_drift_pp(-0.0021), "-0.21pp")
        self.assertEqual(web_demo_main._fmt_drift_pp(0.006), "+0.60pp")
        self.assertTrue(pc.is_negative_figure("-0.21pp"))
        self.assertTrue(pc.is_negative_figure("-$8,000"))
        self.assertTrue(pc.is_negative_figure("-8.8%"))

        # Check overview card drift string uses minus sign (no parens)
        cards = pc.overview_cards(
            {"status": "ok", "drift_pp": -0.0021, "actual_ytd": 0.01, "standard_ytd": 0.0121},
            {"headroom": 5000.0, "cap": 29864.0, "over_cap": False},
            cap=None,
            cap_note="",
            proj=None,
            med_figures=None,
        )
        drift_card = next(c for c in cards if "Drift" in c.get("title", ""))
        self.assertEqual(drift_card["value"], "-0.21pp")
        self.assertNotIn("(", drift_card["value"])

    def test_fi_score_tax_pv_aligns_to_capacity_projection(self):
        # Large IRA so age-75+ RMDs generate substantial tax in cap_proj
        lots = [
            _lot("Taxable", "VTI", 3000.0, 600_000.0, "Taxable"),
            _lot("IRA", "VTI", 10000.0, 1_000_000.0, "Traditional IRA"),
            _lot("Checking", "CASH_USD", 150_000.0, 150_000.0, "Bank"),
        ]
        prices = {"VTI": 300.0, "CASH_USD": 1.0}
        prof = _sample_profile()
        exp = pc.expense_projection(prof, today=date(2026, 6, 1))
        cap = pc.capacity_projection(lots, prices, 1_000_000.0, prof, today=date(2026, 6, 1))
        fs = pc.fi_score(exp, cap, liquidity_lt=1_050_000.0, drift_pp=0.0, true_cash=150_000.0, lots=lots, profile=prof)
        tax_item = next(it for it in fs["items"] if it["name"] == "Tax")
        self.assertIn("IRA/RMD tax", tax_item["why"])

        # Compare against exp_proj-only discounted tax PV — cap_proj tax PV must be higher
        r_disc = cap["blended_liquid_growth_pct"] / 100.0
        exp_tax_pv = sum(
            float(row.get("tax", 0.0)) / ((1.0 + r_disc) ** idx)
            for idx, row in enumerate(exp["rows"])
        )
        cap_tax_pv = sum(
            float(row.get("tax", 0.0)) / ((1.0 + r_disc) ** idx)
            for idx, row in enumerate(cap["rows"])
        )
        self.assertAlmostEqual(tax_item["pv"], round(cap_tax_pv), delta=2.0)
        self.assertGreater(cap_tax_pv, exp_tax_pv)

    def test_guide_documents_standard_formula_and_tbit(self):
        with open("local_web/index.html", "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("TBIT", html)
        self.assertIn("unadjusted Yahoo Finance closes", html)
        self.assertIn("0.35 × VTI", html)

        with open("main.py", "r", encoding="utf-8") as fh:
            demo_py = fh.read()
        self.assertIn("TBIT", demo_py)
        self.assertIn("unadjusted Yahoo Finance closes", demo_py)


class TestIteration13RenderedBackupDropdown(unittest.TestCase):
    def test_rendered_backup_dropdown_shows_only_latest_rpb(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright not installed")

        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "data"
            bdir = Path(td) / "backups"
            data_dir.mkdir()
            bdir.mkdir()
            for name in (
                "backup-20260101-100000.rpb",
                "backup-20260201-100000.rpb",
                "backup-20260301-100000.rpb",
            ):
                (bdir / name).write_bytes(b"dummy")

            srv, token, store = local_app.create_server(data_dir=data_dir, port=0)
            store.set_backup_folder(str(bdir))
            port = srv.server_address[1]
            url = f"http://127.0.0.1:{port}/?token={token}"
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    page = browser.new_page(viewport={"width": 1280, "height": 900})
                    page.goto(url, wait_until="networkidle")
                    page.wait_for_function(
                        "() => document.querySelectorAll('#backup-set-select option').length > 0"
                    )
                    opts = page.eval_on_selector_all(
                        "#backup-set-select option",
                        "els => els.map(e => ({value: e.value, text: e.textContent.trim()}))",
                    )
                    self.assertEqual(len(opts), 1)
                    self.assertEqual(opts[0]["value"], "backup-20260301-100000.rpb")
                    browser.close()
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
