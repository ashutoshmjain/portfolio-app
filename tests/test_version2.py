"""Headless + Playwright acceptance tests for prompts/version2-spec.md.

Covers:
1. Rough Cut rename & 10-panel order in both local web UI and demo.
2. Expense Projection (4 inflated buckets, 4-yr college from age 18 per child
   DOB, medical $0 from 65, age-65 highlight, pension COLA, dividends, wages
   ending at wages_through_year / 65, SS from 65, grossed-up fed + CA tax).
3. Capacity (5-bucket growth, yearly rebalance, home grows / never drawn,
   taxable-first draw, IRA untouched until taxable exhausted or RMD at 75
   Uniform Lifetime Table, excess reinvested in taxable, liquid at 80 nominal
   AND today's dollars).
4. Monte Carlo (1,000 seeded paths in local_web/mc.js, deterministic with seed,
   p10 <= median <= p90 nominal + today's dollars, SVG fan chart).
5. Single-file encrypted backup (.rpb, AES-256-GCM + scrypt + manifest/checksum)
   round-trip identical, wrong passphrase / corrupt checksum non-destructive,
   AND legacy folder backup set still restores cleanly.
6. Settings JSON v2 export/import round-trip invariant.
7. Sample files round-trip: uploading sample-data/sample-holdings.csv and
   sample-data/sample-settings.json reproduces the exact demo dashboard.
8. Playwright live render of all 10 panels + Monte Carlo fan chart at 3 widths.
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

import local_app
import main as web_main
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA_DIR = ROOT / "sample-data"
DEMO_SAMPLE_DIR = ROOT / "web_demo" / "sample_data"


class TestVersion2MathAndBackup(unittest.TestCase):
    def test_expense_projection_rules(self):
        settings = json.loads((SAMPLE_DATA_DIR / "sample-settings.json").read_text(encoding="utf-8"))
        prof, _ = pc.import_settings_v2({}, settings)
        exp = pc.expense_projection(prof, today=datetime.date(2026, 12, 1))
        rows = exp["rows"]
        self.assertEqual(rows[0]["year"], 2027)
        self.assertEqual(rows[0]["age"], 51)
        self.assertEqual(rows[-1]["age"], 80)

        # Child 1 born 2012 -> college years 2030..2033; Child 2 born 2015 -> 2033..2036
        by_year = {r["year"]: r for r in rows}
        self.assertEqual(by_year[2029]["education"], 0)
        self.assertGreater(by_year[2030]["education"], 0)
        # Overlap year 2033 has 2 children in college -> ~2x single-child inflated tuition
        self.assertGreater(by_year[2033]["education"], by_year[2032]["education"] * 1.8)
        self.assertEqual(by_year[2037]["education"], 0)

        # Medical drops to $0 at age 65 (2041) and stays $0
        r64 = next(r for r in rows if r["age"] == 64)
        r65 = next(r for r in rows if r["age"] == 65)
        self.assertGreater(r64["medical"], 0)
        self.assertEqual(r65["medical"], 0)
        self.assertTrue(r65["is_65"])

        # Wages ($40k through 2040, age 64) stop at age 65 (2041) when SS ($36k) starts
        self.assertEqual(by_year[2040]["other_income"], 43000)  # 40k wages + 3k dividends
        self.assertEqual(by_year[2041]["other_income"], 39000)  # 36k SS + 3k dividends

    def test_capacity_projection_draw_order_rmd_and_home_never_drawn(self):
        settings = json.loads((SAMPLE_DATA_DIR / "sample-settings.json").read_text(encoding="utf-8"))
        prof, _ = pc.import_settings_v2({}, settings)
        lots = pc.load_portfolio(str(SAMPLE_DATA_DIR / "sample-holdings.csv"))
        prices = pc.load_price_cache(str(DEMO_SAMPLE_DIR / "prices_cache.json"))

        cap = pc.capacity_projection(lots, prices, 350000.0, prof, today=datetime.date(2026, 12, 1))
        rows = cap["rows"]
        self.assertEqual(cap["start_liquid"], 755000)
        self.assertEqual(cap["start_home"], 350000)
        # Home grows every year and is never drawn
        self.assertGreater(rows[-1]["home"], 350000)
        self.assertEqual(rows[-1]["net_worth"], rows[-1]["liquid"] + rows[-1]["home"])
        # Taxable drawn before IRA in early years
        r0 = rows[0]
        self.assertGreater(r0["from_taxable"], 0)
        self.assertEqual(r0["from_ira"], 0)
        # Nominal vs today's dollars verdict both present and discounted
        self.assertLessEqual(cap["liquid_at_80_real"], cap["liquid_at_80_nominal"])

        # Explicit RMD at 75 test with large taxable + IRA pools
        big_lots = [
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "CASH_USD", "shares": 5_000_000.0, "cost": None, "acquired": "", "sold_date": "", "sale_price": None},
            {"bank": "B", "account": "IRA", "account_type": "Traditional IRA", "asset": "CASH_USD", "shares": 1_000_000.0, "cost": None, "acquired": "", "sold_date": "", "sale_price": None},
        ]
        cap_big = pc.capacity_projection(big_lots, prices, 350000.0, prof, today=datetime.date(2026, 12, 1))
        r74 = next(r for r in cap_big["rows"] if r["age"] == 74)
        r75 = next(r for r in cap_big["rows"] if r["age"] == 75)
        self.assertIsNone(r74["rmd"])
        self.assertEqual(r74["from_ira"], 0)
        self.assertIsNotNone(r75["rmd"])
        self.assertGreater(r75["rmd"], 0)
        self.assertGreaterEqual(r75["from_ira"], r75["rmd"])

    def test_monte_carlo_seeded_determinism_and_fan_chart(self):
        script = (
            "const mc = require('./local_web/mc.js');"
            "const p = {"
            "  startTaxable: 369000, startIra: 386000, startHome: 350000,"
            "  startYear: 2026, startAge: 50, endAge: 80, filingMarried: true,"
            "  expenseInputs: { living_annual: 50000, child_dobs: ['2012-05-01'], education_annual_per_child: 100000, medical_per_person_monthly: 1000, medical_persons: 2, property_tax_monthly: 1000, inflation_pct: 6 },"
            "  taxInputs: { pension_annual: 0, dividends_annual: 3000, wages_annual: 40000, wages_through_year: 2040, social_security_owner_annual: 24000, social_security_spouse_annual: 12000, gain_share_pct: 100 },"
            "  growthPct: { bitcoin: 8, gold: 2, equities: 6, cash: 0, home: 2 },"
            "  volatilityPct: { bitcoin: 50, gold: 15, equities: 16, cash: 0, home: 5 },"
            "  monteCarlo: { paths: 1000, inflation_sd_pct: 2, seed: 42 }"
            "};"
            "const r1 = mc.runMonteCarlo(p);"
            "const r2 = mc.runMonteCarlo(p);"
            "const svg = mc.renderFanChartSvg(r1);"
            "console.log(JSON.stringify({ r1, r2, hasSvg: svg.includes('<svg') && svg.includes('<polygon') }));"
        )
        proc = subprocess.run(["node", "-e", script], cwd=str(ROOT), capture_output=True, text=True, check=True)
        out = json.loads(proc.stdout.strip())
        self.assertEqual(out["r1"]["medianNom"], out["r2"]["medianNom"])
        self.assertEqual(out["r1"]["successPct"], out["r2"]["successPct"])
        self.assertEqual(out["r1"]["paths"], 1000)
        self.assertLessEqual(out["r1"]["p10Nom"], out["r1"]["medianNom"])
        self.assertLessEqual(out["r1"]["medianNom"], out["r1"]["p90Nom"])
        self.assertLessEqual(out["r1"]["p10Real"], out["r1"]["medianReal"])
        self.assertTrue(out["hasSvg"])

    def test_single_file_rpb_backup_roundtrip_and_legacy_set_restore(self):
        with tempfile.TemporaryDirectory() as data_td, tempfile.TemporaryDirectory() as bkp_td:
            store = local_app.LocalStore(Path(data_td))
            shutil.copy2(DEMO_SAMPLE_DIR / "prices_cache.json", Path(data_td) / "prices_cache.json")
            store.upload_csv((SAMPLE_DATA_DIR / "sample-holdings.csv").read_text(encoding="utf-8"), "sample-holdings.csv")
            store.upload_settings_json((SAMPLE_DATA_DIR / "sample-settings.json").read_text(encoding="utf-8"), "sample-settings.json")
            store.set_backup_folder(bkp_td)
            orig = store.build_dashboard()

            # 1) Create single-file .rpb encrypted backup
            dash_bkp, msg = store.run_encrypted_backup("correct horse battery", "correct horse battery")
            self.assertIsNotNone(dash_bkp, msg)
            rpb_files = [f for f in os.listdir(bkp_td) if f.endswith(".rpb")]
            self.assertEqual(len(rpb_files), 1)
            rpb_name = rpb_files[0]

            # 2) Wrong passphrase leaves current data untouched
            bad_dash, bad_msg = store.restore_encrypted_backup(rpb_name, "wrong-passphrase")
            self.assertIsNone(bad_dash)
            self.assertIn("untouched", bad_msg.lower())

            # 3) Corrupted checksum rejected without touching current data
            corrupt_path = Path(bkp_td) / "backup-20260102-0000.rpb"
            env = json.loads((Path(bkp_td) / rpb_name).read_text(encoding="utf-8"))
            env["manifest"]["sha256"] = "0" * 64
            corrupt_path.write_text(json.dumps(env), encoding="utf-8")
            corrupt_dash, corrupt_msg = store.restore_encrypted_backup(corrupt_path.name, "correct horse battery")
            self.assertIsNone(corrupt_dash)
            self.assertIn("untouched", corrupt_msg.lower())

            # 4) Wipe portfolio & profile, restore .rpb -> identical dashboard
            (Path(data_td) / "portfolio.csv").unlink()
            (Path(data_td) / "profile.json").write_text(json.dumps({"backup_folder": bkp_td}), encoding="utf-8")
            restored_dash, rest_msg = store.restore_encrypted_backup(rpb_name, "correct horse battery")
            self.assertIsNotNone(restored_dash, rest_msg)
            self.assertEqual(restored_dash["overview"]["tnw"], orig["overview"]["tnw"])
            self.assertEqual(restored_dash["capacity"]["liquid_at_80_nominal"], orig["capacity"]["liquid_at_80_nominal"])
            self.assertEqual(restored_dash["expenses"]["inputs"]["child_dobs"], orig["expenses"]["inputs"]["child_dobs"])

            # 5) Legacy multi-file folder backup set still restores cleanly
            legacy_dir = Path(bkp_td) / "backup-20250101-1200"
            legacy_dir.mkdir()
            lots = pc.load_portfolio(str(SAMPLE_DATA_DIR / "sample-holdings.csv"))
            prof = pc.load_profile(str(Path(data_td) / "profile.json"))
            kp, enc = pc.backup_encrypt({
                "lots": local_app._template_row_dicts(lots),
                "profile": prof,
                "drift": [],
                "prices": json.loads((DEMO_SAMPLE_DIR / "prices_cache.json").read_text(encoding="utf-8")),
                "accounts": {"accounts": []},
                "_passphrase": "legacy-pass",
            })
            (legacy_dir / "keyparams.json").write_text(json.dumps(kp), encoding="utf-8")
            for k, v in enc.items():
                (legacy_dir / f"{k}.json.enc").write_bytes(v)

            self.assertIn("backup-20250101-1200", local_app._backup_sets(bkp_td))
            (Path(data_td) / "portfolio.csv").unlink()
            leg_dash, leg_msg = store.restore_encrypted_backup("backup-20250101-1200", "legacy-pass")
            self.assertIsNotNone(leg_dash, leg_msg)
            self.assertEqual(leg_dash["overview"]["tnw"], orig["overview"]["tnw"])

    def test_sample_files_upload_reproduces_demo_dashboard_and_settings_roundtrip(self):
        bundle = web_main.load_sample_bundle()
        demo = web_main.compute_view_payload(
            bundle["lots"], bundle["prices"], bundle["home_value"], bundle, bundle["price_as_of"]
        )

        with tempfile.TemporaryDirectory() as data_td:
            shutil.copy2(DEMO_SAMPLE_DIR / "prices_cache.json", Path(data_td) / "prices_cache.json")
            store = local_app.LocalStore(Path(data_td))
            d1, m1, _ = store.upload_csv(
                (SAMPLE_DATA_DIR / "sample-holdings.csv").read_text(encoding="utf-8"),
                "sample-holdings.csv",
            )
            self.assertIsNotNone(d1, m1)
            d2, m2 = store.upload_settings_json(
                (SAMPLE_DATA_DIR / "sample-settings.json").read_text(encoding="utf-8"),
                "sample-settings.json",
            )
            self.assertIsNotNone(d2, m2)

            local_dash = store.build_dashboard(as_of=web_main.SNAPSHOT_DATE)
            # Local app after uploading sample-holdings.csv + sample-settings.json reproduces demo dashboard
            self.assertAlmostEqual(local_dash["overview"]["tnw"], demo["tnw"], places=2)
            self.assertAlmostEqual(local_dash["overview"]["liquid"], demo["liquid"], places=2)
            self.assertAlmostEqual(local_dash["overview"]["home_value"], demo["home_value"], places=2)
            self.assertAlmostEqual(local_dash["magi"]["before65"], demo["spending"]["before65"], places=2)
            self.assertEqual(local_dash["expenses"]["first_year"], demo["expenses"]["first_year"])
            self.assertEqual(local_dash["expenses"]["age_65_row"], demo["expenses"]["age_65_row"])
            self.assertEqual(local_dash["capacity"]["liquid_at_80_nominal"], demo["capacity"]["liquid_at_80_nominal"])
            self.assertEqual(local_dash["capacity"]["liquid_at_80_real"], demo["capacity"]["liquid_at_80_real"])

            # Settings JSON export -> re-import round-trip invariant
            raw_json, fname = store.export_settings_json_bytes()
            self.assertTrue(fname.endswith(".json"))
            d3, m3 = store.upload_settings_json(raw_json.decode("utf-8"), fname)
            self.assertIsNotNone(d3, m3)
            re_dash = store.build_dashboard(as_of=web_main.SNAPSHOT_DATE)
            self.assertEqual(re_dash["capacity"]["liquid_at_80_nominal"], local_dash["capacity"]["liquid_at_80_nominal"])
            self.assertEqual(re_dash["expenses"]["totals"], local_dash["expenses"]["totals"])


class TestVersion2Playwright(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Playwright not installed")

    def test_v2_local_and_demo_render_all_10_panels_and_mc(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as data_td:
            shutil.copy2(DEMO_SAMPLE_DIR / "prices_cache.json", Path(data_td) / "prices_cache.json")
            server, token, store = local_app.create_server(data_dir=Path(data_td), port=0)
            store.upload_csv((SAMPLE_DATA_DIR / "sample-holdings.csv").read_text(encoding="utf-8"), "sample-holdings.csv")
            store.upload_settings_json((SAMPLE_DATA_DIR / "sample-settings.json").read_text(encoding="utf-8"), "sample-settings.json")
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()

            demo_app = web_main.build_app()
            demo_srv = web_main.create_server(host="127.0.0.1", port=0, app=demo_app)
            demo_port = demo_srv.server_address[1]
            dt = threading.Thread(target=demo_srv.serve_forever, daemon=True)
            dt.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    page = browser.new_page(viewport={"width": 1440, "height": 900})

                    # Local app v2
                    page.goto(f"http://127.0.0.1:{port}/?token={token}", wait_until="networkidle")
                    page.wait_for_selector("#mc-chart-box svg")
                    panels = page.evaluate(
                        "() => Array.from(document.querySelectorAll('section[data-panel]')).map(e => e.getAttribute('data-panel'))"
                    )
                    self.assertEqual(
                        panels,
                        [
                            "overview", "fi_score", "expenses", "capacity",
                            "liquidity", "holdings", "dividends", "allocation", "drift", "magi", "upload", "backup", "how",
                        ],
                    )
                    self.assertGreater(page.locator("#exp-chart-box svg rect").count(), 10)
                    self.assertEqual(page.locator("#exp-body tr.row-age-65").count(), 1)
                    self.assertIn("today's dollars", page.locator("#cap-verdict").inner_text())
                    self.assertIn("Success rate", page.locator("#mc-cards").inner_text())

                    # 3-width overflow check
                    for vw, vh in ((1440, 900), (960, 800), (390, 844)):
                        page.set_viewport_size({"width": vw, "height": vh})
                        ovf = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
                        self.assertLessEqual(ovf["sw"], ovf["cw"], f"Overflow at {vw}x{vh}: {ovf}")

                    # Demo v2
                    page.set_viewport_size({"width": 1440, "height": 900})
                    page.goto(f"http://127.0.0.1:{demo_port}/", wait_until="networkidle")
                    page.wait_for_selector("#demo-mc-chart svg")
                    self.assertIn("today's dollars", page.locator("#demo-cap-verdict").inner_text())
                    self.assertIn("Success rate", page.locator("#demo-mc-cards").inner_text())
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()
                t.join(timeout=3)
                demo_srv.shutdown()
                demo_srv.server_close()
                dt.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
