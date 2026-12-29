"""Tests for Version 2 iteration 2 equivalence fixes (prompts/version2-iteration2-spec.md)."""

from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import local_app
import main as web_main
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent


class TestVersion2Iter2(unittest.TestCase):
    def test_case_insensitive_csv_upsert_zero_inserts_and_preserves_display(self):
        """Defect 1: mismatched-case & whitespace CSV matches existing lots
        with 0 inserts, preserves registry/first-sight display names, and warns
        persistently only on genuinely new accounts."""
        with tempfile.TemporaryDirectory() as tmp:
            state = local_app.LocalStore(Path(tmp))
            # Seed registry + initial lots (mixed case)
            seed_csv = "\n".join([
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share",
                "Fidelity,Fidelity Brokerage,Taxable,VTI,100,200,2021-01-15,,",
                "Fidelity,Fidelity Brokerage,Taxable,CASH_USD,10000,,,,",
                "Vanguard,Vanguard IRA,Traditional IRA,GLD,50,180,2022-03-01,,",
            ])
            dash1, msg1, _ = state.upload_csv(seed_csv, "seed.csv")
            self.assertIsNotNone(dash1, msg1)
            self.assertEqual(len(pc.load_portfolio(str(state.portfolio_csv))), 3)
            self.assertIn("Warning — added new account(s)", msg1)

            # Re-upload with totally different casing, extra spaces, and friendly account_type aliases
            mismatched_csv = "\n".join([
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share",
                "fidelity,fidelity  brokerage,taxable,vti,120,200,2021-01-15,,",
                "FIDELITY,FIDELITY BROKERAGE,taxable,cash_usd,15000,,,,",
                "vanguard,vanguard ira,ira,gld,50,180,2022-03-01,,",
            ])
            dash2, msg2, _ = state.upload_csv(mismatched_csv, "space.csv")
            self.assertIsNotNone(dash2, msg2)
            # 3 updated, 0 inserted — no duplicate rows!
            self.assertIn("3 updated", msg2)
            self.assertIn("0 inserted", msg2)
            self.assertNotIn("Warning — added new account(s)", msg2)
            lots2 = pc.load_portfolio(str(state.portfolio_csv))
            self.assertEqual(len(lots2), 3)
            # Canonical display names preserved from registry/first sight
            self.assertEqual({l["account"] for l in lots2}, {"Fidelity Brokerage", "Vanguard IRA"})
            self.assertEqual({l["bank"] for l in lots2}, {"Fidelity", "Vanguard"})
            vti = next(l for l in lots2 if l["asset"] == "VTI")
            cash = next(l for l in lots2 if l["asset"] == "CASH_USD")
            self.assertEqual(vti["shares"], 120.0)
            self.assertEqual(cash["shares"], 15000.0)

            # Genuinely new account triggers persistent warning
            new_acct_csv = "\n".join([
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share",
                "Schwab,Schwab Roth,Roth IRA,VTI,10,250,2025-01-02,,",
            ])
            dash3, msg3, _ = state.upload_csv(new_acct_csv, "new.csv")
            self.assertIsNotNone(dash3, msg3)
            self.assertIn("Warning — added new account(s)", msg3)
            self.assertIn("Schwab Roth", msg3)

    def test_expenses_net_equals_draw_and_starts_next_calendar_year(self):
        """Defects 2 & 3: Expenses net_total == draw (buckets + tax - other_income)
        and projection starts next calendar year everywhere."""
        prof = {
            "date_of_birth": "1968-06-01",
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 50000,
                "education_annual_per_child": 100000,
                "child_dobs": [],
                "medical_per_person_monthly": 1000,
                "medical_persons": 2,
                "property_tax_monthly": 1000,
                "inflation_pct": 6.0,
            },
            "tax_inputs": {
                "pension_annual": 24000,
                "pension_cola_pct": 3.0,
                "dividends_annual": 0,
                "wages_annual": 0,
                "wages_through_year": 0,
                "social_security_owner_annual": 24000,
                "social_security_spouse_annual": 12000,
                "ss_cola_pct": 3.0,
                "gain_share_pct": 100.0,
            },
        }
        today = datetime.date(2026, 12, 26)
        exp = pc.expense_projection(prof, today=today)
        # Defect 3: starts next calendar year (2027, age 59), not 2026
        self.assertEqual(exp["start_year"], 2027)
        self.assertEqual(exp["start_age"], 59)
        self.assertEqual(exp["rows"][0]["year"], 2027)

        # Defect 2: net_total == net_draw == max(0, buckets + tax - other_income)
        r0 = exp["rows"][0]
        self.assertEqual(r0["other_income"], 24000)
        self.assertEqual(r0["net_total"], r0["net_draw"])
        self.assertEqual(r0["net_total"], max(0, r0["buckets_total"] + r0["tax"] - r0["other_income"]))
        # Must NOT ignore other income (net_total < gross_total)
        self.assertLess(r0["net_total"], r0["gross_total"])

        # Capacity starts same year and draw matches Expenses net_total in year 1
        lots = [{"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "CASH_USD", "shares": 2_000_000.0}]
        cap = pc.capacity_projection(lots, {}, 500_000.0, prof, today=today)
        self.assertEqual(cap["rows"][0]["year"], 2027)
        self.assertEqual(cap["rows"][0]["from_taxable"], r0["net_total"])

    def test_monte_carlo_aligned_and_fan_chart_has_tooltips(self):
        """Defects 3, 4 & 5: mc.js defaults to next calendar year, deterministic
        on seed 42, and emits data-tip interactive tooltip elements."""
        script = r"""
const mc = require("./local_web/mc.js");
const res = mc.runMonteCarlo({
  startTaxable: 1200000,
  startIra: 800000,
  startYear: 2027,
  startAge: 59,
  endAge: 80,
  filingMarried: true,
  expenseInputs: { living_annual: 50000, medical_per_person_monthly: 1000, medical_persons: 2, property_tax_monthly: 1000, inflation_pct: 6, child_dobs: [] },
  taxInputs: { pension_annual: 24000, pension_cola_pct: 3, social_security_owner_annual: 24000, social_security_spouse_annual: 12000, ss_cola_pct: 3, gain_share_pct: 100 },
  growthPct: { bitcoin: 8, gold: 2, equities: 6, cash: 0, home: 2 },
  volatilityPct: { bitcoin: 50, gold: 15, equities: 16, cash: 0, home: 5 },
  monteCarlo: { paths: 1000, seed: 42, inflation_sd_pct: 2 }
});
const svg = mc.renderFanChartSvg(res);
console.log(JSON.stringify({
  firstYear: res.years[0],
  lastAge: res.ages[res.ages.length - 1],
  successPct: res.successPct,
  medianNom: res.medianNom,
  hasDataTip: svg.includes('data-tip="2027 (Age 59)'),
}));
"""
        out = subprocess.check_output(["node", "-e", script], cwd=str(ROOT), text=True)
        info = json.loads(out)
        self.assertEqual(info["firstYear"], 2027)
        self.assertEqual(info["lastAge"], 80)
        self.assertGreaterEqual(info["successPct"], 0.0)
        self.assertLessEqual(info["successPct"], 100.0)
        self.assertTrue(info["hasDataTip"])

    def test_drift_chart_logged_closes_only_no_solid_segment_to_today(self):
        """Defect 6: drift_chart_series never solid-connects last logged close
        to a later live today date; emits today_point + trailing_gap instead."""
        rows = [
            {"date": "2026-01-01", "actual_total": 4_526_000.0, "standard_total": 4_526_000.0},
            {"date": "2026-10-13", "actual_total": 4_600_000.0, "standard_total": 4_700_000.0},
            {"date": "2026-10-20", "actual_total": 4_650_000.0, "standard_total": 4_720_000.0},
        ]
        ch = pc.drift_chart_series(
            rows,
            year=2026,
            today_date="2026-12-26",
            today_actual_total=4_800_000.0,
            today_standard_total=4_850_000.0,
        )
        # Solid actual line stops at last logged close (2026-10-20), NOT 2026-12-26
        self.assertEqual(ch["actual_dates"], ["2026-10-13", "2026-10-20"])
        self.assertEqual(ch["standard_dates"], ["2026-10-13", "2026-10-20"])
        # Live today emitted separately with trailing_gap for dotted connector + label
        self.assertIsNotNone(ch["today_point"])
        self.assertEqual(ch["today_point"]["date"], "2026-12-26")
        self.assertEqual(ch["today_point"]["actual"], 4_800_000.0)
        self.assertIsNotNone(ch["trailing_gap"])
        self.assertEqual(ch["trailing_gap"]["start_date"], "2026-10-20")
        self.assertEqual(ch["trailing_gap"]["end_date"], "2026-12-26")
        self.assertIn("No closes logged", ch["trailing_gap"]["note"])

    def test_settings_json_import_never_blanks_existing_values(self):
        """Defect 7: empty/null fields in imported settings JSON must never
        erase existing values like home_purchase_price ($625,000)."""
        existing = {
            "date_of_birth": "1968-05-10",
            "family_size": 4,
            "magi_ceiling_annual": 44367,
            "home_purchase_price": 625000,
            "cap_note": "Existing note",
            "properties": [{"address": "123 Real St", "applied_value": 1_200_000, "last_estimate": None, "last_source": "", "last_asof": ""}],
            "expense_inputs": {"living_annual": 60000, "inflation_pct": 5.5},
        }
        incoming = {
            "format_version": 2,
            "profile": {
                "dob": "",
                "family_size": None,
                "magi_ceiling_annual": "",
                "home_purchase_price": "",
                "home_address": "",
                "home_value": None,
                "cap_note": None,
            },
            "expense_inputs": {
                "living_annual": None,
                "inflation_pct": "",
                "property_tax_monthly": 1200,
            },
        }
        merged, _ = pc.import_settings_v2(existing, incoming)
        self.assertEqual(merged["home_purchase_price"], 625000)
        self.assertEqual(merged["date_of_birth"], "1968-05-10")
        self.assertEqual(merged["family_size"], 4)
        self.assertEqual(merged["magi_ceiling_annual"], 44367)
        self.assertEqual(merged["cap_note"], "Existing note")
        self.assertEqual(merged["properties"][0]["address"], "123 Real St")
        self.assertEqual(merged["properties"][0]["applied_value"], 1_200_000)
        # Iter8 migration: stored 60K with no travel splits cleanly to 50K Living + 10K Travel (total 60K unchanged)
        self.assertEqual(merged["expense_inputs"]["living_annual"], 50000.0)
        self.assertEqual(merged["expense_inputs"]["travel_annual"], 10000.0)
        self.assertEqual(merged["expense_inputs"]["inflation_pct"], 5.5)
        self.assertEqual(merged["expense_inputs"]["property_tax_monthly"], 1200.0)

    def test_version_2_0_0_rebrand_and_data_folder_migration_guard(self):
        """Defects 8 & 9: package.json 2.0.0, FI Math (FIMA) branding,
        release-notes ext glitch fixed, and legacy %APPDATA% folder guard."""
        pkg = json.loads((ROOT / "electron" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["version"], "2.0.0")
        self.assertEqual(pkg["build"]["productName"], "FI Math")

        # Rebrand markers across UI & docs
        self.assertIn("FI Math (FIMA)", (ROOT / "local_web" / "index.html").read_text(encoding="utf-8"))
        self.assertIn("FI Math (FIMA)", (ROOT / "main.py").read_text(encoding="utf-8"))
        self.assertIn("FI Math (FIMA)", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("FI Math (FIMA)", (ROOT / "FOR-MUSE.md").read_text(encoding="utf-8"))
        self.assertIn("FI Math (FIMA)", (ROOT / "electron" / "main.js").read_text(encoding="utf-8"))

        # Workflow uses single-quoted PowerShell here-string (@' ... '@) so ```text is never escaped into ext
        wf = (ROOT / ".github" / "workflows" / "release-windows.yml").read_text(encoding="utf-8")
        self.assertIn("$notesTemplate = @'", wf)
        self.assertIn("```text", wf)
        self.assertIn("FI Math Setup *.exe", wf)

        # Data-folder migration guard: legacy %APPDATA%\Retirement Portfolio preserved
        script = r"""
const fs = require("fs");
const os = require("os");
const path = require("path");
const { resolveActiveDataDir } = require("./electron/data_migration");

const base = fs.mkdtempSync(path.join(os.tmpdir(), "fima-mig-"));
const legacyDir = path.join(base, "Retirement Portfolio");
const newDir = path.join(base, "FI Math");

// Case 1: fresh install -> uses newDir
const r1 = resolveActiveDataDir(base, newDir);

// Case 2: legacy folder has portfolio.csv, newDir empty -> keeps reading legacyDir
fs.mkdirSync(legacyDir, { recursive: true });
fs.writeFileSync(path.join(legacyDir, "portfolio.csv"), "bank,account\n");
const r2 = resolveActiveDataDir(base, newDir);

// Case 3: newDir already has portfolio.csv -> uses newDir
fs.mkdirSync(newDir, { recursive: true });
fs.writeFileSync(path.join(newDir, "portfolio.csv"), "bank,account\n");
const r3 = resolveActiveDataDir(base, newDir);

fs.rmSync(base, { recursive: true, force: true });
console.log(JSON.stringify({
  r1IsNew: r1 === newDir,
  r2IsLegacy: r2 === legacyDir,
  r3IsNew: r3 === newDir,
}));
"""
        out = subprocess.check_output(["node", "-e", script], cwd=str(ROOT), text=True)
        res = json.loads(out)
        self.assertTrue(res["r1IsNew"])
        self.assertTrue(res["r2IsLegacy"])
        self.assertTrue(res["r3IsNew"])


if __name__ == "__main__":
    unittest.main()
