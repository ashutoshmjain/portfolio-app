"""Headless acceptance tests for the cash-balance model (prompts/cash-balance-model-spec.md).

Verifies:
- CASH_USD is a single balance per account (cost/date/sold blank/ignored).
- Upload overwrites the account's cash balance (reproduces the $8,552 -> $38,000 incident).
- Legacy duplicate cash rows collapse on load (summing, totals unchanged, persistent notice)
  and on upload (replacing with uploaded balance, collapse reported in upload_result_text).
- Export -> upload round-trip is idempotent; export -> delete-all -> upload reproduces totals.
- Equity upsert and cash-like securities (STRC) remain lot-keyed and unchanged.
- Web demo sample data, docs (FOR-MUSE.md, README.md), and desktop app wiring are consistent.
"""

import ast
import csv
import os
import tempfile
import unittest

import portfolio_calc as pc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _csv_row(**kw):
    base = {f: "" for f in pc.LOT_FIELDS}
    base.update(kw)
    return base


class TestCashBalanceModel(unittest.TestCase):
    def test_owner_incident_upload_replaces_cash_balance(self):
        """Trust cash $8,552 (legacy cost=1.0) + upload CSV Trust cash $38,000 (blank cost)
        -> exactly one Trust cash row, $38,000, total cash moves by +$29,448 only."""
        existing = [
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "CASH_USD",
                "shares": 8552.0,
                "cost": 1.0,
                "acquired": "2024-01-15",
                "sold_date": "",
                "sale_price": None,
            },
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "VOO",
                "shares": 100.0,
                "cost": 400.0,
                "acquired": "2023-05-01",
                "sold_date": "",
                "sale_price": None,
            },
        ]
        pre_cash = sum(
            l["shares"] for l in pc.open_lots(existing) if pc.is_cash_row(l)
        )
        self.assertAlmostEqual(pre_cash, 8552.0)

        upload = [
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="CASH_USD",
                shares="38000",
                cost_per_share="",
                acquired_date="",
            )
        ]
        errs = pc.validate_lot_rows(upload, existing=existing)
        self.assertEqual(errs, [])

        merged, inserted, derrs, collapses = pc.merge_upload_detailed(
            existing, upload
        )
        self.assertEqual(derrs, [])
        self.assertEqual(inserted, [])
        self.assertEqual(collapses, [])

        trust_cash = [
            l for l in merged
            if l["account"] == "Trust" and pc.is_cash_row(l)
        ]
        self.assertEqual(len(trust_cash), 1)
        self.assertAlmostEqual(trust_cash[0]["shares"], 38000.0)
        self.assertIsNone(trust_cash[0]["cost"])
        self.assertEqual(trust_cash[0]["acquired"], "")
        self.assertEqual(trust_cash[0]["sold_date"], "")
        self.assertIsNone(trust_cash[0]["sale_price"])

        post_cash = sum(
            l["shares"] for l in pc.open_lots(merged) if pc.is_cash_row(l)
        )
        self.assertAlmostEqual(post_cash - pre_cash, 29448.0)

        # Equity lot untouched
        voo = [l for l in merged if l["asset"] == "VOO"]
        self.assertEqual(len(voo), 1)
        self.assertAlmostEqual(voo[0]["shares"], 100.0)

    def test_legacy_duplicate_migration_on_load_preserves_total(self):
        """Two legacy cash rows in same account ($8,552 + $38,000) load ->
        one row $46,552, persistent notice names account & total, totals unchanged."""
        raw_rows = [
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="CASH_USD",
                shares="8552",
                cost_per_share="1.0",
                acquired_date="2024-01-10",
            ),
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="CASH_USD",
                shares="38000",
                cost_per_share="",
                acquired_date="",
            ),
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="VOO",
                shares="10",
                cost_per_share="450",
                acquired_date="2023-01-01",
            ),
        ]
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "portfolio.csv")
            with open(path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=pc.LOT_FIELDS)
                w.writeheader()
                w.writerows(raw_rows)

            pre_positions = pc.positions_from_lots(
                [pc.row_to_lot(r) for r in raw_rows]
            )
            prices = {"VOO": 500.0}
            pre_comp = pc.compute(pre_positions, prices, home_value=0.0)

            lots, collapses = pc.load_portfolio_with_notices(path)
            self.assertEqual(len(collapses), 1)
            self.assertEqual(collapses[0]["account"], "Trust")
            self.assertEqual(collapses[0]["count"], 2)
            self.assertAlmostEqual(collapses[0]["total"], 46552.0)

            notice = pc.format_cash_collapse_notice(collapses, mode="load")
            self.assertIn("Trust", notice)
            self.assertIn("$46,552", notice)

            trust_cash = [
                l for l in lots
                if l["account"] == "Trust" and pc.is_cash_row(l)
            ]
            self.assertEqual(len(trust_cash), 1)
            self.assertAlmostEqual(trust_cash[0]["shares"], 46552.0)
            self.assertIsNone(trust_cash[0]["cost"])
            self.assertEqual(trust_cash[0]["acquired"], "")

            post_comp = pc.compute(
                pc.positions_from_lots(lots), prices, home_value=0.0
            )
            self.assertAlmostEqual(post_comp["liquid"], pre_comp["liquid"])
            self.assertAlmostEqual(post_comp["tnw"], pre_comp["tnw"])
            self.assertEqual(post_comp["mix"], pre_comp["mix"])

            # Re-saving writes normalized single cash row; reload has no collapses
            pc.save_portfolio(path, lots)
            lots2, collapses2 = pc.load_portfolio_with_notices(path)
            self.assertEqual(collapses2, [])
            self.assertEqual(len(lots2), 2)
            with open(path, newline="") as f:
                saved_rows = list(csv.DictReader(f))
            cash_saved = [r for r in saved_rows if r["asset"] == "CASH_USD"]
            self.assertEqual(len(cash_saved), 1)
            self.assertEqual(cash_saved[0]["cost_per_share"], "")
            self.assertEqual(cash_saved[0]["acquired_date"], "")
            self.assertEqual(cash_saved[0]["sold_date"], "")
            self.assertEqual(cash_saved[0]["sale_price_per_share"], "")

    def test_legacy_duplicate_collapse_on_upload_reports_notice(self):
        """If existing in-memory data has >1 legacy cash rows for an account,
        uploading cash collapses them to one row with the uploaded balance and
        reports the collapse in upload_result_text."""
        existing = [
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "CASH_USD",
                "shares": 8552.0,
                "cost": 1.0,
                "acquired": "",
                "sold_date": "",
                "sale_price": None,
            },
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "CASH_USD",
                "shares": 12000.0,
                "cost": None,
                "acquired": "",
                "sold_date": "",
                "sale_price": None,
            },
        ]
        upload = [
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="CASH_USD",
                shares="38000",
            )
        ]
        merged, ins, derrs, collapses = pc.merge_upload_detailed(
            existing, upload
        )
        self.assertEqual(derrs, [])
        self.assertEqual(ins, [])
        self.assertEqual(len(merged), 1)
        self.assertAlmostEqual(merged[0]["shares"], 38000.0)
        self.assertEqual(len(collapses), 1)
        self.assertEqual(collapses[0]["account"], "Trust")
        self.assertEqual(collapses[0]["count"], 2)
        self.assertAlmostEqual(collapses[0]["replaced_by"], 38000.0)

        full, short = pc.upload_result_text(
            1, 1, 0, "trust.csv", collapses=collapses
        )
        self.assertIn("Trust", full)
        self.assertIn("$38,000", full)
        self.assertIn("Collapsed legacy duplicate cash rows", full)
        self.assertIn("Trust", short)

    def test_duplicate_cash_in_same_upload_rejected(self):
        upload = [
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="CASH_USD",
                shares="8552",
                cost_per_share="1",
            ),
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="CASH_USD",
                shares="38000",
                cost_per_share="",
            ),
        ]
        errs = pc.validate_lot_rows(upload)
        self.assertTrue(
            any("cash is one balance per account" in e for e in errs),
            f"Expected cash duplicate error, got: {errs}",
        )

    def test_cash_ignores_cost_date_sold_fields(self):
        upload = [
            _csv_row(
                bank="Ally",
                account="Savings",
                account_type="Cash",
                asset="CASH_USD",
                shares="25000",
                cost_per_share="not-a-number",
                acquired_date="not-a-date",
                sold_date="2025-01-01",
                sale_price_per_share="1.0",
            )
        ]
        errs = pc.validate_lot_rows(upload)
        self.assertEqual(errs, [])
        lot = pc.row_to_lot(upload[0])
        self.assertAlmostEqual(lot["shares"], 25000.0)
        self.assertIsNone(lot["cost"])
        self.assertEqual(lot["acquired"], "")
        self.assertEqual(lot["sold_date"], "")
        self.assertIsNone(lot["sale_price"])

    def test_export_upload_roundtrip_idempotent_and_delete_all_reproduces(self):
        """Export -> upload into same dataset changes nothing (idempotent);
        export -> delete-all -> upload reproduces identical totals."""
        lots = [
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "CASH_USD",
                "shares": 38000.0,
                "cost": None,
                "acquired": "",
                "sold_date": "",
                "sale_price": None,
            },
            {
                "bank": "Ally",
                "account": "HYSA",
                "account_type": "Cash",
                "asset": "CASH_USD",
                "shares": 50000.0,
                "cost": None,
                "acquired": "",
                "sold_date": "",
                "sale_price": None,
            },
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "VOO",
                "shares": 120.0,
                "cost": 410.5,
                "acquired": "2023-03-10",
                "sold_date": "",
                "sale_price": None,
            },
        ]
        prices = {"VOO": 520.0}
        orig_comp = pc.compute(
            pc.positions_from_lots(lots), prices, home_value=400000.0
        )

        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "export.csv")
            pc.save_portfolio(path, lots)
            with open(path, newline="") as f:
                exported_rows = list(csv.DictReader(f))

            # Exactly one cash row per cash-holding account
            cash_accts = [
                r["account"] for r in exported_rows if r["asset"] == "CASH_USD"
            ]
            self.assertEqual(cash_accts, ["Trust", "HYSA"])

            # 1) export -> upload into same dataset: idempotent
            self.assertEqual(pc.validate_lot_rows(exported_rows, existing=lots), [])
            merged, ins, derrs, collapses = pc.merge_upload_detailed(
                lots, exported_rows
            )
            self.assertEqual(derrs, [])
            self.assertEqual(ins, [])
            self.assertEqual(collapses, [])
            self.assertEqual(merged, lots)

            # 2) export -> delete-all -> upload: reproduces identical totals
            merged_fresh, ins_fresh, derrs_fresh, collapses_fresh = (
                pc.merge_upload_detailed([], exported_rows)
            )
            self.assertEqual(derrs_fresh, [])
            self.assertEqual(len(ins_fresh), len(lots))
            self.assertEqual(collapses_fresh, [])
            fresh_comp = pc.compute(
                pc.positions_from_lots(merged_fresh),
                prices,
                home_value=400000.0,
            )
            self.assertAlmostEqual(fresh_comp["liquid"], orig_comp["liquid"])
            self.assertAlmostEqual(fresh_comp["tnw"], orig_comp["tnw"])
            self.assertEqual(fresh_comp["mix"], orig_comp["mix"])

    def test_equity_upsert_and_strc_lots_unchanged(self):
        """Equity upsert stays lot-keyed (same-key update, new-key insert, never delete);
        STRC remains a lot even though it is cash-like."""
        existing = [
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "VOO",
                "shares": 50.0,
                "cost": 400.0,
                "acquired": "2023-01-15",
                "sold_date": "",
                "sale_price": None,
            },
            {
                "bank": "Schwab",
                "account": "Trust",
                "account_type": "Taxable",
                "asset": "GLD",
                "shares": 25.0,
                "cost": 180.0,
                "acquired": "2022-06-01",
                "sold_date": "",
                "sale_price": None,
            },
        ]
        upload = [
            # Update existing VOO lot (same key)
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="VOO",
                shares="55",
                cost_per_share="400",
                acquired_date="2023-01-15",
            ),
            # Insert two distinct STRC lots (different date/cost -> must remain two lots)
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="STRC",
                shares="100",
                cost_per_share="99.5",
                acquired_date="2025-01-10",
            ),
            _csv_row(
                bank="Schwab",
                account="Trust",
                account_type="Taxable",
                asset="STRC",
                shares="200",
                cost_per_share="100.25",
                acquired_date="2025-02-15",
            ),
        ]
        self.assertEqual(pc.validate_lot_rows(upload, existing=existing), [])
        merged, ins, derrs, collapses = pc.merge_upload_detailed(
            existing, upload
        )
        self.assertEqual(derrs, [])
        self.assertEqual(collapses, [])
        self.assertEqual(len(ins), 2)
        self.assertEqual({k[1] for k in ins}, {"STRC"})

        strc_lots = [l for l in merged if l["asset"] == "STRC"]
        self.assertEqual(len(strc_lots), 2)
        self.assertAlmostEqual(sum(l["shares"] for l in strc_lots), 300.0)

        voo_lots = [l for l in merged if l["asset"] == "VOO"]
        self.assertEqual(len(voo_lots), 1)
        self.assertAlmostEqual(voo_lots[0]["shares"], 55.0)

        # Unmentioned GLD lot is never deleted
        gld_lots = [l for l in merged if l["asset"] == "GLD"]
        self.assertEqual(len(gld_lots), 1)
        self.assertAlmostEqual(gld_lots[0]["shares"], 25.0)

    def test_web_demo_sample_data_has_singular_cash_rows(self):
        sample_csv = os.path.join(
            ROOT, "web_demo", "sample_data", "portfolio.csv"
        )
        lots, collapses = pc.load_portfolio_with_notices(sample_csv)
        self.assertEqual(collapses, [])
        cash_accts = [l["account"] for l in lots if pc.is_cash_row(l)]
        self.assertEqual(len(cash_accts), len(set(cash_accts)))

    def test_docs_and_desktop_app_wiring(self):
        app_path = os.path.join(ROOT, "portfolio_app.py")
        with open(app_path, encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        for token in (
            "load_portfolio_with_notices",
            "merge_upload_detailed",
            "collapse_cash_rows",
            "normalize_cash_lot",
        ):
            self.assertIn(token, src)
        strings = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        self.assertTrue(
            any("Cash is one balance per account" in s for s in strings)
        )

        with open(os.path.join(ROOT, "FOR-MUSE.md"), encoding="utf-8") as f:
            muse_md = f.read()
        self.assertIn("Cash is a balance, not a lot", muse_md)
        self.assertIn("overwrites", muse_md)

        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme_md = f.read()
        self.assertIn("CASH_USD", readme_md)
        self.assertIn("overwrites", readme_md)


if __name__ == "__main__":
    unittest.main()
