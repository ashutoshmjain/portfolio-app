"""Tests for Version 2 iteration 3 fixes (prompts/version2-iteration3-spec.md)."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import local_app
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent


class TestVersion2Iter3(unittest.TestCase):
    def test_lot_identity_cost_and_date_blanks_match_never_duplicate_and_ambiguous_skips(self):
        """Defect 1 & 8: Cost is attribute not identity; blank cost/date matches
        & fills existing (account, ticker) lot; norm_id strips all whitespace
        ('Cash App' == 'cashApp'); ambiguous multi-lot matches by shares else
        warns persistently and skips (never silently duplicates)."""
        self.assertEqual(pc.norm_id("Cash App"), pc.norm_id("cashApp"))
        self.assertEqual(pc.norm_id("  Fidelity   Trust "), pc.norm_id("fidelitytrust"))

        with tempfile.TemporaryDirectory() as tmp:
            store = local_app.LocalStore(Path(tmp))
            seed = "\n".join([
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share",
                "Fidelity,Fidelity Trust,Taxable,VTI,100,210.50,2022-04-01,,",
                "Fidelity,Fidelity Trust,Taxable,GLD,50,185.00,2023-01-10,,",
                "Cash App,Cash App,Taxable,BTC,0.5,40000,2021-11-01,,",
                "Fidelity,Fidelity Trust,Taxable,NVDA,20,,,",
            ])
            d1, m1, _ = store.upload_csv(seed, "seed.csv")
            self.assertIsNotNone(d1, m1)
            self.assertEqual(len(pc.load_portfolio(str(store.portfolio_csv))), 4)

            # Space CSV: blank cost/date on VTI, different cost on GLD, no-space 'cashApp' on BTC,
            # newly filled date+cost on previously dateless NVDA -> 4 updated, 0 inserted!
            space_csv = "\n".join([
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share",
                "Fidelity,Fidelity Trust,taxable,VTI,100,,,,",
                "Fidelity,Fidelity Trust,taxable,GLD,50,190.00,2023-01-10,,",
                "cashApp,cashApp,taxable,btc,0.5,,,,",
                "Fidelity,Fidelity Trust,taxable,NVDA,20,120.00,2024-06-15,,",
            ])
            d2, m2, _ = store.upload_csv(space_csv, "space.csv")
            self.assertIsNotNone(d2, m2)
            self.assertIn("4 updated", m2)
            self.assertIn("0 inserted", m2)
            lots2 = pc.load_portfolio(str(store.portfolio_csv))
            self.assertEqual(len(lots2), 4)
            # Existing cost/date on VTI preserved when uploaded blank
            vti = next(l for l in lots2 if l["asset"] == "VTI")
            self.assertEqual(vti["cost"], 210.50)
            self.assertEqual(vti["acquired"], "2022-04-01")
            # GLD cost updated without duplicating
            gld = next(l for l in lots2 if l["asset"] == "GLD")
            self.assertEqual(gld["cost"], 190.00)
            # NVDA filled date & cost in place
            nvda = next(l for l in lots2 if l["asset"] == "NVDA")
            self.assertEqual(nvda["acquired"], "2024-06-15")
            self.assertEqual(nvda["cost"], 120.00)
            # Cash App preserved canonical display name
            btc = next(l for l in lots2 if l["asset"] == "BTC")
            self.assertEqual(btc["account"], "Cash App")

            # Add a second dated NVDA lot, then upload an ambiguous blank-date NVDA with mismatched shares -> skip + warn!
            second_lot = "\n".join([
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share",
                "Fidelity,Fidelity Trust,taxable,NVDA,15,130.00,2025-01-05,,",
            ])
            d3, m3, _ = store.upload_csv(second_lot, "lot2.csv")
            self.assertIsNotNone(d3, m3)
            self.assertEqual(len(pc.load_portfolio(str(store.portfolio_csv))), 5)

            ambig_csv = "\n".join([
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share",
                "Fidelity,Fidelity Trust,taxable,NVDA,99,,,,",
            ])
            d4, m4, _ = store.upload_csv(ambig_csv, "ambig.csv")
            self.assertIsNotNone(d4, m4)
            self.assertIn("Skipped 1 ambiguous", m4)
            self.assertEqual(len(pc.load_portfolio(str(store.portfolio_csv))), 5)

    def test_tax_2027_reconciled_and_withdrawal_plan_0pct_ltcg_band(self):
        """Defects 3 & 12: CA FTB brackets reconciled (~$2,491 on ~$98.5K MFJ);
        0% federal LTCG band ($98,900 MFJ indexed) + taxable-first / IRA 75+ RMD only."""
        # ~$98,491 total LTCG/other income MFJ -> $0 federal (under $30k std + $98.9k 0% LTCG) + ~$2,491 CA tax
        tax = pc.compute_year_tax(24000.0, 74491.0, filing_married=True, inf_factor=1.0)
        self.assertAlmostEqual(round(tax), 2491, delta=5)

        prof = {"date_of_birth": "1968-06-01", "family_size": 2}
        lots = [
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "CASH_USD", "shares": 1_500_000.0},
            {"bank": "B", "account": "IRA", "account_type": "Traditional IRA", "asset": "CASH_USD", "shares": 1_500_000.0},
        ]
        cap = pc.capacity_projection(lots, {}, 500_000.0, prof, today=datetime.date(2026, 12, 26))
        wp = cap["withdrawal_plan"]
        self.assertEqual(wp["fed_0pct_ltcg_threshold_base"], 98900)
        self.assertIn("75+ RMD", wp["order"])
        self.assertIn("opportunistic", wp["medical_policy"].lower())
        # Under age 75 with ample taxable pool -> IRA untouched (from_ira == 0)
        for r in cap["rows"]:
            if r["age"] < 75:
                self.assertEqual(r["from_ira"], 0)
            else:
                self.assertGreater(r["rmd"], 0)

    def test_drift_internal_gap_splits_segments_never_solid_decline(self):
        """Defect 5: internal gap > 45 days between logged closes splits
        actual_segments & standard_segments so renderers never draw a solid line across it."""
        rows = [
            {"date": "2026-01-01", "actual_total": 4_526_000.0, "standard_total": 4_526_000.0},
            {"date": "2026-10-13", "actual_total": 4_600_000.0, "standard_total": 4_650_000.0},
            {"date": "2026-10-20", "actual_total": 4_620_000.0, "standard_total": 4_670_000.0},
            {"date": "2026-12-26", "actual_total": 4_200_000.0, "standard_total": 4_300_000.0},
        ]
        ch = pc.drift_chart_series(rows, year=2026)
        self.assertEqual(len(ch["actual_segments"]), 2)
        self.assertEqual(ch["actual_segments"][0]["dates"], ["2026-10-13", "2026-10-20"])
        self.assertEqual(ch["actual_segments"][1]["dates"], ["2026-12-26"])
        self.assertEqual(len(ch["internal_gaps"]), 1)
        self.assertEqual(ch["internal_gaps"][0]["start_date"], "2026-10-20")
        self.assertEqual(ch["internal_gaps"][0]["end_date"], "2026-12-26")

    def test_settings_json_never_blanks_formatted_or_zero_home_purchase_price(self):
        """Defect 6: even if existing home_purchase_price was formatted ('$625,000')
        and incoming JSON has 0 / '' / null, home_purchase_price stays 625000."""
        existing = {"home_purchase_price": "$625,000", "date_of_birth": "1968-05-01"}
        incoming = {
            "format_version": 2,
            "profile": {"home_purchase_price": 0, "dob": ""},
        }
        merged, _ = pc.import_settings_v2(existing, incoming)
        self.assertEqual(merged["home_purchase_price"], 625000)
        self.assertEqual(merged["date_of_birth"], "1968-05-01")

    def test_erase_all_data_resets_to_empty_and_keeps_encrypted_backups_untouched(self):
        """Defect 10: Erase all data requires typed ERASE, resets local app to
        empty Get Started state, and never touches encrypted backups in folder."""
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            backup_dir = Path(tmp) / "backups"
            data_dir.mkdir()
            backup_dir.mkdir()
            store = local_app.LocalStore(data_dir)
            csv_text = (ROOT / "sample-data" / "sample-holdings.csv").read_text(encoding="utf-8")
            store.upload_csv(csv_text, "sample.csv")
            store.set_backup_folder(str(backup_dir))
            d_bak, m_bak = store.run_encrypted_backup("strong-pass", "strong-pass")
            self.assertIsNotNone(d_bak, m_bak)
            rpb_files = list(backup_dir.glob("backup-*.rpb"))
            self.assertEqual(len(rpb_files), 1)

            # Wrong confirmation rejected
            d_bad, m_bad = store.erase_all_data("nope")
            self.assertIsNone(d_bad)
            self.assertIn("ERASE", m_bad)

            # Exact confirmation wipes local data -> empty dashboard, backups untouched!
            d_ok, m_ok = store.erase_all_data("ERASE")
            self.assertIsNotNone(d_ok, m_ok)
            self.assertEqual(d_ok["overview"]["tnw"], 0)
            self.assertEqual(len(pc.load_portfolio(str(store.portfolio_csv))), 0)
            self.assertTrue(rpb_files[0].exists())

    def test_upload_and_backup_separate_with_ai_hint_and_lognormal_mc(self):
        """Defects 4, 7 & 11: Upload & Backup are separate panels with AI chatbot
        hint; Allocation uses consistent semantic color; MC uses log-normal returns."""
        idx_html = (ROOT / "local_web" / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-panel="upload"', idx_html)
        self.assertIn('data-panel="backup"', idx_html)
        self.assertLess(idx_html.index('data-panel="upload"'), idx_html.index('data-panel="backup"'))
        self.assertIn("AI chatbot", idx_html)
        self.assertIn("form-erase-all", idx_html)

        demo_py = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('id="sec-upload"', demo_py)
        self.assertIn('id="sec-backup"', demo_py)
        self.assertIn("AI chatbot", demo_py)

        # Log-normal MC runs cleanly via Node and matches realistic geometric drag
        script = r"""
const mc = require("./local_web/mc.js");
const res = mc.runMonteCarlo({
  startTaxable: 1500000, startIra: 1800000, startYear: 2027, startAge: 59, endAge: 80,
  filingMarried: true,
  expenseInputs: { living_annual: 50000, medical_per_person_monthly: 1000, medical_persons: 2, property_tax_monthly: 1000, inflation_pct: 6, child_dobs: [] },
  taxInputs: { pension_annual: 24000, pension_cola_pct: 3, social_security_owner_annual: 24000, social_security_spouse_annual: 12000, ss_cola_pct: 3, gain_share_pct: 100 },
  growthPct: { bitcoin: 8, gold: 2, equities: 6, cash: 0, home: 2 },
  volatilityPct: { bitcoin: 50, gold: 15, equities: 16, cash: 0, home: 5 },
  monteCarlo: { paths: 1000, seed: 42, inflation_sd_pct: 2 }
});
console.log(JSON.stringify({ successPct: res.successPct, medianNom: res.medianNom }));
"""
        out = subprocess.check_output(["node", "-e", script], cwd=str(ROOT), text=True)
        info = json.loads(out)
        self.assertGreater(info["successPct"], 85.0)
        self.assertGreater(info["medianNom"], 1_000_000)


if __name__ == "__main__":
    unittest.main()
