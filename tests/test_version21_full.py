"""Version 2.1 full acceptance tests (Section A year rollover + bucket YTD,
Section B FISCO rename + score-only share card, plus Playwright desktop/390px checks)."""
import csv
import datetime
import json
import os
import re
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import portfolio_calc as pc
import local_app
import main as demo_main


def _has_playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True
    except Exception:
        return False


class TestYearRolloverAndBucketYTD(unittest.TestCase):
    """Section A — Items 1-5: Jan-1 auto-seed, STANDARD drift, MAGI reset, idempotency, bucket YTD."""

    def test_dec31_to_jan1_rollover_and_idempotency(self):
        with tempfile.TemporaryDirectory() as td:
            drift_path = os.path.join(td, "drift_log.csv")
            profile_path = os.path.join(td, "profile.json")
            prices_path = os.path.join(td, "prices_cache.json")

            # Seed prior-year Dec 31, 2026 close in drift_log.csv
            with open(drift_path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["date", "liquid", "home", "actual_total", "standard_total"])
                w.writerow(["2026-12-31", "1000000.00", "500000.00", "1500000.00", "1480000.00"])

            # Seed prior-year profile with realized gains and 2026 family-size ceiling
            with open(profile_path, "w", encoding="utf-8") as f:
                json.dump({
                    "family_size": 2,
                    "derive_magi_ceiling": True,
                    "magi_ceiling_annual": pc.magi_ceiling_for_family_size(2, year=2026),
                    "other_realized_gains_current_year": 14500.0,
                    "other_annual_income": 2000.0,
                    "magi_year": 2026,
                }, f)

            # Seed prior close prices (no 2027 year_start_prices yet)
            with open(prices_path, "w", encoding="utf-8") as f:
                json.dump({
                    "prices": {
                        "BTC": 95000.0,
                        "MSTR": 320.0,
                        "GLD": 260.0,
                        "VTI": 295.0,
                    },
                    "year_start_prices": {},
                }, f)

            res1 = pc.auto_rollover_year(
                drift_path, profile_path, prices_path,
                today=datetime.date(2027, 1, 1),
            )
            self.assertTrue(res1["baseline_seeded"], "Expected Jan-1 baseline auto-seeded")
            self.assertTrue(res1["year_start_seeded"], "Expected year-start proxy prices seeded")
            self.assertTrue(res1["magi_reset"], "Expected MAGI reset on new year")

            # Verify drift baseline is now 2027-01-01 matching Dec-31 close
            dlog = pc.load_drift_log(drift_path)
            jan1_rows = [r for r in dlog if r["date"] == "2027-01-01"]
            self.assertEqual(len(jan1_rows), 1)
            self.assertAlmostEqual(jan1_rows[0]["liquid"], 1000000.0, places=2)
            self.assertAlmostEqual(jan1_rows[0]["home"], 500000.0, places=2)
            self.assertAlmostEqual(jan1_rows[0]["actual_total"], 1500000.0, places=2)

            # Verify STANDARD drift is known (0.00pp on Jan 1)
            with open(prices_path, encoding="utf-8") as f:
                pcache = json.load(f)
            ys_2027 = pcache["year_start"]["2027"]
            for tk in ("BTC", "MSTR", "GLD", "VTI"):
                self.assertIn(tk, ys_2027)

            comp_res = pc.compute(
                [{"bank": "Chase", "account": "Checking", "account_type": "Cash", "ticker": "CASH_USD", "qty": 1000000.0, "bucket": "Cash & cash-like"}],
                {**pcache["prices"], "CASH_USD": 1.0},
                home_value=500000.0,
                drift_start=ys_2027,
                drift_baseline=jan1_rows[0],
                as_of=datetime.date(2027, 1, 1),
            )
            drift_res = comp_res["drift"]
            self.assertIsNotNone(drift_res["drift_pp"])
            self.assertAlmostEqual(drift_res["drift_pp"], 0.0, places=2)

            # Verify MAGI archived 2026, reset realized gains to 0, recast ceiling to 2027 FPL
            with open(profile_path, encoding="utf-8") as f:
                prof = json.load(f)
            self.assertEqual(prof["magi_year"], 2027)
            self.assertEqual(prof["other_realized_gains_current_year"], 0.0)
            self.assertIn("2026", prof.get("magi_archive", {}))
            self.assertAlmostEqual(
                prof["magi_archive"]["2026"]["other_realized_gains_current_year"], 14500.0, places=2
            )
            self.assertEqual(
                prof["magi_ceiling_annual"],
                pc.magi_ceiling_for_family_size(2, year=2027),
            )
            self.assertGreater(
                prof["magi_ceiling_annual"],
                pc.magi_ceiling_for_family_size(2, year=2026),
            )

            # Strict idempotency: manual edits after rollover must NOT be overwritten
            prof["other_realized_gains_current_year"] = 3210.0
            with open(profile_path, "w", encoding="utf-8") as f:
                json.dump(prof, f)

            res2 = pc.auto_rollover_year(
                drift_path, profile_path, prices_path,
                today=datetime.date(2027, 1, 15),
            )
            self.assertFalse(res2["baseline_seeded"])
            self.assertFalse(res2["year_start_seeded"])
            self.assertFalse(res2["magi_reset"])
            with open(profile_path, encoding="utf-8") as f:
                prof2 = json.load(f)
            self.assertAlmostEqual(prof2["other_realized_gains_current_year"], 3210.0, places=2)
            self.assertEqual(len([r for r in pc.load_drift_log(drift_path) if r["date"] == "2027-01-01"]), 1)

    def test_bucket_ytd_performance(self):
        lots = [
            {"bank": "Coinbase", "account": "Taxable", "account_type": "Taxable", "asset": "BTC", "shares": 1.0},
            {"bank": "Schwab", "account": "Taxable", "account_type": "Taxable", "asset": "GLD", "shares": 100.0},
            {"bank": "Schwab", "account": "Taxable", "account_type": "Taxable", "asset": "VTI", "shares": 100.0},
            {"bank": "Chase", "account": "Checking", "account_type": "Cash", "asset": "CASH_USD", "shares": 50000.0},
        ]
        prices = {"BTC": 110000.0, "GLD": 250.0, "VTI": 330.0, "CASH_USD": 1.0}
        ys = {"BTC": 100000.0, "GLD": 260.0, "VTI": 300.0}
        ytd = pc.bucket_ytd_performance(lots, prices, ys, home_value=525000.0, baseline_home=500000.0)

        self.assertEqual(ytd["BTC & related"]["ytd_dollar"], 10000)
        self.assertAlmostEqual(ytd["BTC & related"]["ytd_pct"], 0.10, places=4)
        self.assertEqual(ytd["Gold & silver"]["ytd_dollar"], -1000)
        self.assertTrue(ytd["Gold & silver"]["ytd_neg"])
        self.assertEqual(ytd["Equities"]["ytd_dollar"], 3000)
        self.assertAlmostEqual(ytd["Equities"]["ytd_pct"], 0.10, places=4)
        self.assertEqual(ytd["Real Estate (home)"]["ytd_dollar"], 25000)
        self.assertAlmostEqual(ytd["Real Estate (home)"]["ytd_pct"], 0.05, places=4)
        # Cash is interest-only -> None / '—'
        self.assertIsNone(ytd["Cash & cash-like"]["ytd_dollar"])
        self.assertEqual(ytd["Cash & cash-like"]["ytd_dollar_fmt"], "—")
        self.assertEqual(ytd["Cash & cash-like"]["ytd_pct_fmt"], "—")


class TestFiscoShareCardAndPrivacy(unittest.TestCase):
    """Section B — Items 6-9: FISCO rename, score-only share card, zero dollar amounts, settings persistence."""

    def test_fisco_share_payload_has_zero_dollar_amounts(self):
        payload = pc.fisco_share_payload(
            {"score": 94.8, "verdict": "FI Achieved", "horizon_age": 79},
            display_name="Alex",
            as_of=datetime.date(2027, 1, 2),
        )
        self.assertEqual(payload["brand"], "FI Math · FIMA")
        self.assertEqual(payload["card_title"], "FISCO (FI Score)")
        self.assertEqual(payload["display_name"], "Alex")
        self.assertEqual(payload["score_fmt"], "94.8")
        self.assertEqual(payload["verdict"], "FI Achieved")
        self.assertEqual(payload["horizon_age"], 79)
        self.assertEqual(payload["date"], "2027-01-02")
        self.assertEqual(payload["tagline"], "FI is not only how rich. It is also how little you need.")
        self.assertEqual(payload["demo_url"], "https://retirement-portfolio.cloud.run/")
        self.assertEqual(payload["demo_url_short"], "retirement-portfolio.cloud.run")

        raw = json.dumps(payload)
        self.assertNotIn("$", raw, "Share payload must NEVER contain dollar signs or dollar amounts")

    def test_demo_personas_fisco_share_and_ytd(self):
        expected_names = {"32": "Maya", "43": "Jordan", "58": "Alex"}
        for pid, expected_name in expected_names.items():
            bundle = demo_main.load_sample_bundle(persona_id=pid)
            res = demo_main.compute_view_payload(
                bundle["lots"], bundle["prices"], bundle["home_value"], bundle
            )
            self.assertIn("fisco_share", res)
            share = res["fisco_share"]
            self.assertIn(expected_name, share["display_name"])
            self.assertEqual(share["card_title"], "FISCO (FI Score)")
            self.assertEqual(share["demo_url_short"], "retirement-portfolio.cloud.run")
            self.assertNotIn("$", json.dumps(share), f"Persona {pid} share card leaked $")
            # Bucket YTD fields present on view3
            self.assertTrue(len(res["view3"]) >= 4)
            for row in res["view3"]:
                self.assertIn("ytd_dollar_fmt", row)
                self.assertIn("ytd_pct_fmt", row)

    def test_local_app_share_display_name_persists_in_settings_and_dashboard(self):
        with tempfile.TemporaryDirectory() as td:
            store = local_app.LocalStore(Path(td))
            sample_csv = (ROOT / "sample-data" / "sample-holdings.csv").read_text(encoding="utf-8")
            store.upload_csv(sample_csv, "sample-holdings.csv")
            store.update_setup({"date_of_birth": "1976-06-15", "family_size": 2, "share_display_name": "Jordan R."})

            dash = store.build_dashboard()
            self.assertEqual(dash["setup"]["share_display_name"], "Jordan R.")
            self.assertEqual(dash["fisco_share"]["display_name"], "Jordan R.")
            self.assertNotIn("$", json.dumps(dash["fisco_share"]))

            # Export settings v2 and re-import into a fresh dir
            raw_bytes, _fname = store.export_settings_json_bytes()
            exported = json.loads(raw_bytes.decode("utf-8"))
            self.assertEqual(exported["profile"]["share_display_name"], "Jordan R.")
            with tempfile.TemporaryDirectory() as td2:
                store2 = local_app.LocalStore(Path(td2))
                store2.upload_settings_json(json.dumps(exported), "settings.json")
                dash2 = store2.build_dashboard()
                self.assertEqual(dash2["setup"]["share_display_name"], "Jordan R.")

    @unittest.skipUnless(_has_playwright(), "Playwright not installed")
    def test_rendered_fisco_share_card_and_mobile_no_overflow(self):
        from playwright.sync_api import sync_playwright

        # 1. Start demo server
        demo_srv = demo_main.create_server("127.0.0.1", 0)
        demo_port = demo_srv.server_address[1]
        t_demo = threading.Thread(target=demo_srv.serve_forever, daemon=True)
        t_demo.start()

        # 2. Start local app server with sample holdings
        td = tempfile.TemporaryDirectory()
        store = local_app.LocalStore(Path(td.name))
        sample_csv = (ROOT / "sample-data" / "sample-holdings.csv").read_text(encoding="utf-8")
        store.upload_csv(sample_csv, "sample-holdings.csv")
        store.update_setup({"date_of_birth": "1968-05-01", "family_size": 2, "share_display_name": "Sam"})
        token = "test-v21-token"
        handler_cls = local_app.make_handler(store, token)
        local_srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        local_port = local_srv.server_address[1]
        t_local = threading.Thread(target=local_srv.serve_forever, daemon=True)
        t_local.start()

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                for vp in ({"width": 1280, "height": 900}, {"width": 390, "height": 844}):
                    # Demo page check (Alex 58)
                    page = browser.new_page(viewport=vp)
                    page.goto(f"http://127.0.0.1:{demo_port}/?persona=58", wait_until="networkidle")
                    card_text = page.locator("#fisco-share-card").inner_text()
                    self.assertIn("FI MATH", card_text.upper())
                    self.assertIn("FISCO (FI Score)", card_text)
                    self.assertIn("Alex", card_text)
                    self.assertIn("/ 100", card_text)
                    self.assertIn("retirement-portfolio.cloud.run", card_text)
                    self.assertIn("FI is not only how rich.", card_text)
                    self.assertNotIn("$", card_text, f"Demo share card leaked $ at {vp}")
                    self.assertEqual(page.locator("#fisco-share-card svg[role='img']").count(), 1)
                    if vp["width"] == 390:
                        ov = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                        self.assertLessEqual(ov, 1, f"Demo horizontal overflow at 390px: {ov}px")
                    page.close()

                    # Local app check
                    page = browser.new_page(viewport=vp)
                    page.goto(f"http://127.0.0.1:{local_port}/?token={token}", wait_until="networkidle")
                    page.wait_for_selector("#fisco-share-card .fisco-card-score")
                    local_card_text = page.locator("#fisco-share-card").inner_text()
                    self.assertIn("FISCO (FI Score)", local_card_text)
                    self.assertIn("Sam", local_card_text)
                    self.assertIn("/ 100", local_card_text)
                    self.assertIn("retirement-portfolio.cloud.run", local_card_text)
                    self.assertNotIn("$", local_card_text, f"Local share card leaked $ at {vp}")
                    self.assertEqual(page.locator("#fisco-share-card svg[role='img']").count(), 1)
                    # Nav says FISCO
                    nav_text = page.locator("#nav-links").inner_text()
                    self.assertIn("FISCO", nav_text)
                    # Allocation header has YTD $ and YTD %
                    alloc_hdr = page.locator("#alloc-table thead").inner_text()
                    self.assertIn("YTD $", alloc_hdr)
                    self.assertIn("YTD %", alloc_hdr)
                    if vp["width"] == 390:
                        ov = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                        self.assertLessEqual(ov, 1, f"Local app horizontal overflow at 390px: {ov}px")
                    page.close()
                browser.close()
        finally:
            demo_srv.shutdown()
            local_srv.shutdown()
            td.cleanup()


if __name__ == "__main__":
    unittest.main()
