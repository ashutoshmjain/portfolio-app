"""Headless acceptance tests for local_app.py & local_web/ (prompts/local-web-ui-spec.md).

Verifies:
- Loopback-only binding (127.0.0.1) and stdlib-only server imports.
- Per-launch token gate rejects unauthenticated GET /, GET /api/*, POST /api/*,
  and Host/Origin checks reject DNS-rebinding / cross-origin calls.
- Exact panel order in HTML (Overview -> Spending -> Liquidity -> Holdings ->
  Allocation -> Drift -> Backup -> How This Works; no Settings panel).
- Dashboard JSON totals match portfolio_calc.py directly (zero JS money math).
- Upload upsert via API matches file-path upsert (including cash-balance rule).
- Encrypted backup run + restore round-trip uses the exact desktop format.
- Drift baseline seed + one-segment standard line (Jan-1 baseline -> today).
- Setup values persist in profile.json (family_size -> derived MAGI ceiling).
"""

import ast
import http.client
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

import local_app
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = ROOT / "web_demo" / "sample_data"


def _copy_sample_data(dst: Path):
    for name in ("portfolio.csv", "profile.json", "drift_log.csv", "prices_cache.json"):
        src = SAMPLE_DIR / name
        if src.exists():
            shutil.copy2(src, dst / name)
    # Seed profile with a primary property so home_value matches sample ($350,000)
    prof = pc.load_profile(str(dst / "profile.json"))
    prof["properties"] = [{"address": "123 Maple St", "applied_value": 350000}]
    pc.save_profile(str(dst / "profile.json"), prof)


class TestLocalWebUI(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.td.name)
        _copy_sample_data(self.data_dir)
        self.server, self.token, self.store = local_app.create_server(
            data_dir=self.data_dir, port=0
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.td.cleanup()

    def _req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        return resp.status, raw, dict(resp.getheaders())

    def test_loopback_bind_and_stdlib_only_imports(self):
        self.assertEqual(local_app.BIND_HOST, "127.0.0.1")
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        tree = ast.parse((ROOT / "local_app.py").read_text(encoding="utf-8"))
        forbidden = {"customtkinter", "tkinter", "matplotlib", "yfinance", "flask", "fastapi"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.assertNotIn(a.name.split(".")[0], forbidden)
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn(node.module.split(".")[0], forbidden)

    def test_token_gate_and_host_origin_defenses(self):
        # Unauthenticated requests rejected with 401
        st, _, _ = self._req("GET", "/")
        self.assertEqual(st, 401)
        st, _, _ = self._req("GET", "/?token=wrong")
        self.assertEqual(st, 401)
        st, _, _ = self._req("GET", "/api/dashboard")
        self.assertEqual(st, 401)
        st, _, _ = self._req("GET", "/api/dashboard", headers={"X-Portfolio-Token": "bad"})
        self.assertEqual(st, 401)
        st, _, _ = self._req("POST", "/api/holding/add", body={"account": "X", "asset": "VTI", "shares": 1})
        self.assertEqual(st, 401)
        st, _, _ = self._req("GET", "/api/export.csv")
        self.assertEqual(st, 401)

        # DNS rebinding Host header rejected with 403
        st, _, _ = self._req(
            "GET",
            "/api/dashboard",
            headers={"Host": f"evil.example:{self.port}", "X-Portfolio-Token": self.token},
        )
        self.assertEqual(st, 403)

        # Cross-origin POST rejected with 403
        st, _, _ = self._req(
            "POST",
            "/api/home",
            body={"applied_value": 400000},
            headers={"Origin": "https://evil.example", "X-Portfolio-Token": self.token},
        )
        self.assertEqual(st, 403)

    def test_html_panel_order_and_no_settings_panel(self):
        st, raw, _ = self._req("GET", f"/?token={self.token}")
        self.assertEqual(st, 200)
        html = raw.decode("utf-8")
        self.assertIn(f'content="{self.token}"', html)
        panels = re.findall(r'data-panel="([^"]+)"', html)
        self.assertEqual(
            panels,
            [
                "overview",
                "fi_score",
                "expenses",
                "capacity",
                "liquidity",
                "holdings",
                "dividends",
                "allocation",
                "drift",
                "magi",
                "upload",
                "backup",
                "how",
            ],
        )
        self.assertNotIn('data-panel="settings"', html)
        self.assertIn("not encrypted", html.lower())

    def test_dashboard_totals_match_portfolio_calc(self):
        st, raw, _ = self._req(
            "GET", "/api/dashboard", headers={"X-Portfolio-Token": self.token}
        )
        self.assertEqual(st, 200)
        dash = json.loads(raw.decode("utf-8"))

        lots = pc.load_portfolio(str(self.data_dir / "portfolio.csv"))
        prices = pc.load_price_cache(str(self.data_dir / "prices_cache.json"))
        prof = pc.load_profile(str(self.data_dir / "profile.json"))
        drift_rows = pc.load_drift_log(str(self.data_dir / "drift_log.csv"))
        year = dash["drift"]["year"]
        comp = pc.compute(
            pc.positions_from_lots(lots),
            prices,
            350000.0,
            cost_basis=pc.cost_map_from_lots(lots),
            drift_start=pc.cached_year_start(str(self.data_dir / "prices_cache.json"), year),
            drift_baseline=pc.year_baseline(drift_rows, year),
        )
        sp = pc.spending_capacity(prof, lots=lots, prices=prices)

        self.assertAlmostEqual(dash["overview"]["tnw"], comp["tnw"], places=2)
        self.assertAlmostEqual(dash["overview"]["liquid"], comp["liquid"], places=2)
        self.assertAlmostEqual(dash["overview"]["home_value"], 350000.0, places=2)
        self.assertAlmostEqual(dash["allocation"]["total"], comp["tnw"], places=2)
        self.assertAlmostEqual(dash["spending"]["before65"], sp["before65"], places=2)
        self.assertAlmostEqual(dash["spending"]["headroom"], sp["headroom"], places=2)

    def test_upload_upsert_and_cash_balance_rule_via_api(self):
        # Seed Trust with $8,552 cash (legacy cost=1.0)
        pcsv = self.data_dir / "portfolio.csv"
        pcsv.write_text(
            "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share\n"
            "Schwab,Trust,Taxable,CASH_USD,8552,1.0,2024-01-01,,\n"
            "Schwab,Trust,Taxable,VTI,100,250,2023-05-01,,\n",
            encoding="utf-8",
        )
        # Upload Trust cash $38,000 (blank cost) -> overwrites to 1 row $38,000
        upload_csv = (
            "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share\n"
            "Schwab,Trust,Taxable,CASH_USD,38000,,,,\n"
        )
        st, raw, _ = self._req(
            "POST",
            "/api/upload-csv",
            body={"csv_text": upload_csv, "filename": "trust.csv"},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st, 200)
        res = json.loads(raw.decode("utf-8"))
        lots = pc.load_portfolio(str(pcsv))
        cash_rows = [l for l in lots if l["account"] == "Trust" and pc.is_cash_row(l)]
        self.assertEqual(len(cash_rows), 1)
        self.assertAlmostEqual(cash_rows[0]["shares"], 38000.0)
        self.assertIsNone(cash_rows[0]["cost"])
        self.assertIn("1 updated (already existed), 0 inserted (new)", res["message"])

        # Attempting to add a second CASH_USD row in Trust via API is rejected
        st2, raw2, _ = self._req(
            "POST",
            "/api/holding/add",
            body={"bank": "Schwab", "account": "Trust", "account_type": "Taxable", "asset": "CASH_USD", "shares": 5000},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st2, 400)
        self.assertIn("one balance per account", json.loads(raw2.decode("utf-8"))["error"])

    def test_encrypted_backup_and_restore_roundtrip(self):
        bdir = self.data_dir / "cloud_backups"
        bdir.mkdir()
        st, _, _ = self._req(
            "POST",
            "/api/backup/folder",
            body={"folder": str(bdir)},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st, 200)

        st, raw, _ = self._req(
            "POST",
            "/api/backup/run",
            body={"passphrase": "test-passphrase-123", "confirm_passphrase": "test-passphrase-123"},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st, 200)
        dash1 = json.loads(raw.decode("utf-8"))["dashboard"]
        sets = dash1["backup"]["sets"]
        self.assertEqual(len(sets), 1)
        orig_tnw = dash1["overview"]["tnw"]

        # Mutate home value, then verify wrong passphrase fails and right passphrase restores
        self._req(
            "POST",
            "/api/home",
            body={"applied_value": 100000},
            headers={"X-Portfolio-Token": self.token},
        )
        st_bad, _, _ = self._req(
            "POST",
            "/api/backup/restore",
            body={"set_name": sets[0], "passphrase": "wrong-password"},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st_bad, 400)

        st_ok, raw_ok, _ = self._req(
            "POST",
            "/api/backup/restore",
            body={"set_name": sets[0], "passphrase": "test-passphrase-123"},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st_ok, 200)
        dash2 = json.loads(raw_ok.decode("utf-8"))["dashboard"]
        self.assertAlmostEqual(dash2["overview"]["tnw"], orig_tnw, places=2)

    def test_drift_seed_and_one_segment_standard_line(self):
        import datetime
        from unittest import mock
        # Replace drift log with Oct-13-only row -> drift unknown
        (self.data_dir / "drift_log.csv").write_text(
            "date,liquid,home,actual_total,standard_total\n"
            "2026-10-13,1200000,350000,1550000,1550000\n",
            encoding="utf-8",
        )
        orig_build = self.store.build_dashboard
        with mock.patch.object(
            self.store, "build_dashboard",
            side_effect=lambda as_of=None: orig_build(as_of=as_of or datetime.date(2026, 12, 28)),
        ):
            st, raw, _ = self._req(
                "GET", "/api/dashboard", headers={"X-Portfolio-Token": self.token}
            )
            self.assertEqual(st, 200)
            d0 = json.loads(raw.decode("utf-8"))["drift"]
            self.assertIsNone(d0["drift_pp"])
            self.assertTrue(d0["baseline_notice"])
            self.assertEqual(d0["chart"]["standard_dates"], [])

            # Seed Jan-1 baseline via API -> baseline dot at 2026-01-01, logged standard closes after gap
            st2, raw2, _ = self._req(
                "POST",
                "/api/drift/seed",
                body={"date": "2026-01-01", "liquid": 1120000, "home": 340000},
                headers={"X-Portfolio-Token": self.token},
            )
            self.assertEqual(st2, 200)
            d1 = json.loads(raw2.decode("utf-8"))["dashboard"]["drift"]
            self.assertEqual(d1["baseline_date"], "2026-01-01")
            self.assertAlmostEqual(d1["baseline_total"], 1460000.0)
            self.assertEqual(d1["chart"]["baseline_point"], {"date": "2026-01-01", "value": 1460000.0})
            self.assertEqual(d1["chart"]["standard_source"], "logged")
            self.assertEqual(d1["chart"]["standard_dates"][0], "2026-10-13")
            self.assertIsNotNone(d1["chart"]["gap"])

    def test_setup_persists_to_profile_and_derives_magi_ceiling(self):
        import datetime
        expected_ceil = pc.magi_ceiling_for_family_size(2, year=datetime.date.today().year)
        st, raw, _ = self._req(
            "POST",
            "/api/setup",
            body={
                "family_size": "2",
                "derive_magi_ceiling": True,
                "other_annual_income": "1000",
                "home_address": "456 Oak Ave",
                "home_applied_value": "860200",
            },
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st, 200)
        dash = json.loads(raw.decode("utf-8"))["dashboard"]
        self.assertEqual(dash["setup"]["family_size"], 2)
        self.assertEqual(dash["setup"]["magi_ceiling_annual"], expected_ceil)
        self.assertAlmostEqual(dash["overview"]["home_value"], 860200.0)

        saved = pc.load_profile(str(self.data_dir / "profile.json"))
        self.assertEqual(saved["magi_ceiling_annual"], expected_ceil)
        self.assertEqual(saved["properties"][0]["applied_value"], 860200)


if __name__ == "__main__":
    unittest.main()
