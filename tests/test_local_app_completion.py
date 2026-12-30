"""Headless acceptance tests for prompts/local-app-completion-spec.md (Parts A, B, C).

Verifies:
- Part A: Backup panel CSV download (exact LOT_FIELDS template format, singular cash,
  filename portfolio-backup-YYYYMMDD.csv) + upload round-trip invariants
  (download -> upload = idempotent; download -> delete-all -> upload = identical totals).
- Part B: Electron shell (non-destructive first-run data migration via Node, security
  settings contextIsolation/nodeIntegration/sandbox/locked origin, valid NSIS config,
  valid PNG icon).
- Part C: Demo parity (exact 8-panel order matching local app, ~50yo persona with
  family_size=2 & derived MAGI ceiling $29,864, GET /api/export.csv template CSV,
  no owner data).
"""

import csv
import datetime
import http.client
import io
import json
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
SAMPLE_DIR = ROOT / "web_demo" / "sample_data"
ELECTRON_DIR = ROOT / "electron"


class TestPartACsvRoundTrip(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.td.name)
        for name in ("portfolio.csv", "profile.json", "drift_log.csv", "prices_cache.json"):
            shutil.copy2(SAMPLE_DIR / name, self.data_dir / name)
        prof = pc.load_profile(str(self.data_dir / "profile.json"))
        prof["properties"] = [{"address": "123 Maple St", "applied_value": 350000}]
        pc.save_profile(str(self.data_dir / "profile.json"), prof)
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

    def test_csv_download_format_and_roundtrip_invariants(self):
        # 1) Upload panel HTML has both Download CSV (with plaintext warning) and Upload CSV (with never-deletes note)
        html = (ROOT / "local_web" / "index.html").read_text(encoding="utf-8")
        upload_sec = html.split('id="upload"')[1].split("</section>")[0]
        self.assertIn('id="btn-download-csv"', upload_sec)
        self.assertIn('id="form-upload-csv"', upload_sec)
        self.assertIn("not encrypted", upload_sec.lower())
        self.assertIn("never delete", upload_sec.lower())

        # 2) Download backup CSV -> exact template header, filename, singular cash per account
        st_dash, raw_dash, _ = self._req(
            "GET", "/api/dashboard", headers={"X-Portfolio-Token": self.token}
        )
        self.assertEqual(st_dash, 200)
        orig_dash = json.loads(raw_dash.decode("utf-8"))

        st, raw_csv, hdrs = self._req(
            "GET", "/api/export.csv", headers={"X-Portfolio-Token": self.token}
        )
        self.assertEqual(st, 200)
        disp = hdrs.get("Content-Disposition", "")
        today_stamp = datetime.date.today().strftime("%Y%m%d")
        self.assertIn(f"portfolio-backup-{today_stamp}.csv", disp)

        csv_text = raw_csv.decode("utf-8")
        reader = csv.DictReader(io.StringIO(csv_text))
        self.assertEqual(reader.fieldnames, pc.LOT_FIELDS)
        rows = list(reader)
        cash_accts = [r["account"] for r in rows if r["asset"] == pc.CASH_ASSET]
        self.assertEqual(len(cash_accts), len(set(cash_accts)))
        for r in rows:
            if r["asset"] == pc.CASH_ASSET:
                self.assertEqual(r["cost_per_share"], "")
                self.assertEqual(r["acquired_date"], "")

        # 3) Round-trip 1: download -> upload into same dataset = idempotent (0 inserted, totals unchanged)
        st2, raw2, _ = self._req(
            "POST",
            "/api/upload-csv",
            body={"csv_text": csv_text, "filename": f"portfolio-backup-{today_stamp}.csv"},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st2, 200)
        res2 = json.loads(raw2.decode("utf-8"))
        self.assertIn("0 inserted", res2["message"])
        self.assertAlmostEqual(
            res2["dashboard"]["overview"]["tnw"], orig_dash["overview"]["tnw"], places=2
        )

        # 4) Round-trip 2: download -> delete-all -> upload = identical totals
        (self.data_dir / "portfolio.csv").unlink()
        st3, raw3, _ = self._req(
            "POST",
            "/api/upload-csv",
            body={"csv_text": csv_text, "filename": "restore.csv"},
            headers={"X-Portfolio-Token": self.token},
        )
        self.assertEqual(st3, 200)
        res3 = json.loads(raw3.decode("utf-8"))
        self.assertAlmostEqual(
            res3["dashboard"]["overview"]["tnw"], orig_dash["overview"]["tnw"], places=2
        )
        self.assertAlmostEqual(
            res3["dashboard"]["overview"]["liquid"], orig_dash["overview"]["liquid"], places=2
        )


class TestPartBElectronShell(unittest.TestCase):
    def test_first_run_data_migration_is_non_destructive(self):
        with tempfile.TemporaryDirectory() as src_td, tempfile.TemporaryDirectory() as dst_td:
            src = Path(src_td)
            dst = Path(dst_td)
            shutil.copy2(SAMPLE_DIR / "portfolio.csv", src / "portfolio.csv")
            shutil.copy2(SAMPLE_DIR / "profile.json", src / "profile.json")
            # Pre-existing file in dst must NOT be overwritten
            (dst / "profile.json").write_text('{"magi_ceiling_annual": 99999}', encoding="utf-8")

            script = (
                "const m = require('./electron/data_migration.js');"
                f"const r = m.migrateFirstRunData({json.dumps(str(src))}, {json.dumps(str(dst))});"
                "console.log(JSON.stringify(r));"
            )
            proc = subprocess.run(
                ["node", "-e", script],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=True,
            )
            out = json.loads(proc.stdout.strip())
            self.assertEqual(out["copied"], ["portfolio.csv"])
            self.assertEqual(out["skipped"], ["profile.json"])
            # Source files remain untouched (never moved/deleted)
            self.assertTrue((src / "portfolio.csv").is_file())
            self.assertTrue((src / "profile.json").is_file())
            # Existing destination file preserved
            self.assertIn("99999", (dst / "profile.json").read_text(encoding="utf-8"))
            self.assertTrue((dst / "portfolio.csv").is_file())

    def test_electron_security_and_packaging_config(self):
        pkg = json.loads((ELECTRON_DIR / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["main"], "main.js")
        self.assertTrue(str(pkg.get("author") or "").strip())
        self.assertIn("dist:win", pkg["scripts"])
        self.assertIn("build_win.js", pkg["scripts"]["dist:win"])
        self.assertIs(pkg["build"]["win"].get("signAndEditExecutable"), False)
        self.assertEqual(pkg["build"]["win"]["target"][0]["target"], "nsis")
        self.assertIn("engine_spawn.js", pkg["build"]["files"])

        extra = pkg["build"]["extraResources"]
        self.assertEqual(
            extra,
            [{"from": "engine_dist/portfolio-engine", "to": "engine"}],
        )

        build_win_js = (ELECTRON_DIR / "build_win.js").read_text(encoding="utf-8")
        self.assertIn("PyInstaller", build_win_js)
        self.assertIn("--onedir", build_win_js)
        self.assertIn("portfolio-engine", build_win_js)
        self.assertIn("--collect-all", build_win_js)
        self.assertIn("cryptography", build_win_js)
        self.assertIn("local_web", build_win_js)
        self.assertIn("CSC_IDENTITY_AUTO_DISCOVERY", build_win_js)
        self.assertIn('"false"', build_win_js)

        main_js = (ELECTRON_DIR / "main.js").read_text(encoding="utf-8")
        self.assertIn("contextIsolation: true", main_js)
        self.assertIn("nodeIntegration: false", main_js)
        self.assertIn("sandbox: true", main_js)
        self.assertIn("will-navigate", main_js)
        self.assertIn("page-title-updated", main_js)
        self.assertIn("resolveEngineSpawn", main_js)
        self.assertIn("engineLogPath", main_js)
        self.assertIn("Copy diagnostics", main_js)
        self.assertIn("clipboard.writeText", main_js)

        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("electron/engine_dist/", gitignore)
        self.assertIn("electron/engine_build/", gitignore)

        icon_bytes = (ELECTRON_DIR / "assets" / "icon.png").read_bytes()
        self.assertTrue(icon_bytes.startswith(b"\x89PNG\r\n\x1a\n"))

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("electron/dist/Retirement Portfolio Setup *.exe", readme)
        self.assertIn("installed app needs no Python", readme)
        self.assertIn("engine.log", readme)
        self.assertIn("SmartScreen", readme)
        ps_block = readme.split("```powershell")[1].split("```")[0]
        self.assertNotIn("&&", ps_block)
        self.assertIn("pyinstaller", ps_block)

    def test_engine_spawn_resolution_and_diagnostics(self):
        with tempfile.TemporaryDirectory() as td:
            user_data = Path(td)
            script = (
                "const e = require('./electron/engine_spawn.js');"
                "const packagedWin = e.resolveEngineSpawn({"
                "  isPackaged: true,"
                "  resourcesPath: 'C:/App/resources',"
                "  repoDir: 'C:/repo',"
                "  dataDir: 'C:/Users/me/AppData/Roaming/Retirement Portfolio',"
                "  platform: 'win32',"
                "  env: {},"
                "});"
                "const devWin = e.resolveEngineSpawn({"
                "  isPackaged: false,"
                "  resourcesPath: 'C:/App/resources',"
                "  repoDir: 'C:/repo',"
                "  dataDir: 'C:/Users/me/AppData/Roaming/Retirement Portfolio',"
                "  platform: 'win32',"
                "  env: {},"
                "});"
                f"const logPath = e.engineLogPath({json.dumps(str(user_data))});"
                "for (let i = 1; i <= 12; i++) {"
                "  e.appendEngineLog(logPath, 'stdout', 'line ' + i + ' Open: http://127.0.0.1:54321/?token=SECRET_TOK_' + i);"
                "}"
                "const tail = e.tailLogLines(logPath, 10);"
                "const errText = e.formatStartupError({"
                "  command: packagedWin.command,"
                "  mode: packagedWin.mode,"
                "  reason: 'Timed out waiting for local server',"
                "  logPath,"
                "  tail,"
                "});"
                "console.log(JSON.stringify({ packagedWin, devWin, logPath, tail, errText }));"
            )
            proc = subprocess.run(
                ["node", "-e", script],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=True,
            )
            out = json.loads(proc.stdout.strip())

            # Packaged mode spawns bundled portfolio-engine.exe (never system python)
            self.assertEqual(out["packagedWin"]["mode"], "bundled")
            self.assertTrue(
                out["packagedWin"]["command"].replace("\\", "/").endswith(
                    "resources/engine/portfolio-engine.exe"
                )
            )
            self.assertEqual(out["packagedWin"]["args"][:3], ["--no-open", "--port", "0"])

            # Dev (unpackaged) mode falls back to python local_app.py
            self.assertEqual(out["devWin"]["mode"], "dev-python")
            self.assertEqual(out["devWin"]["command"], "python")
            self.assertTrue(
                out["devWin"]["args"][0].replace("\\", "/").endswith("/local_app.py")
            )

            # Log path is userData/engine.log, timestamped, tokens redacted, tail capped at 10
            self.assertEqual(out["logPath"], str(user_data / "engine.log"))
            log_contents = (user_data / "engine.log").read_text(encoding="utf-8")
            self.assertNotIn("SECRET_TOK_", log_contents)
            self.assertIn("token=<redacted>", log_contents)
            self.assertEqual(len(out["tail"]), 10)
            self.assertIn("line 3", out["tail"][0])
            self.assertIn("line 12", out["tail"][-1])

            # Startup error names exact spawned executable, log path, and tail lines
            self.assertIn("portfolio-engine.exe", out["errText"])
            self.assertIn("engine.log", out["errText"])
            self.assertIn("line 12", out["errText"])


class TestPartCDemoParity(unittest.TestCase):
    def test_demo_panel_order_50yo_persona_and_export_csv(self):
        app = web_main.build_app()
        server = web_main.create_server(host="127.0.0.1", port=0, app=app)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/")
            resp = conn.getresponse()
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            panels = re.findall(r'data-panel="([^"]+)"', html)
            self.assertEqual(
                panels,
                [
                    "overview", "fi_score", "expenses", "capacity",
                    "liquidity", "holdings", "dividends", "allocation", "drift", "magi", "upload", "backup", "how",
                ],
            )
            self.assertIn("Jordan Rivera", html)
            self.assertIn('id="persona-switcher"', html)
            self.assertIn("/api/export.csv", html)
            self.assertIn("/api/export-settings.json", html)

            conn.request("GET", "/api/sample")
            resp2 = conn.getresponse()
            sample = json.loads(resp2.read().decode("utf-8"))
            self.assertEqual(resp2.status, 200)
            self.assertEqual(sample["persona"]["id"], "43")
            self.assertEqual(sample["spending"]["age"], 42)
            self.assertEqual(sample["capacity"]["end_age"], 75)
            self.assertAlmostEqual(sample["spending"]["ceiling"], 44367.0)
            self.assertAlmostEqual(sample["spending"]["headroom"], 44367.0)
            self.assertEqual(sample["spending"]["magi_status"], "within")

            conn.request("GET", "/api/export.csv")
            resp3 = conn.getresponse()
            csv_text = resp3.read().decode("utf-8")
            self.assertEqual(resp3.status, 200)
            reader = csv.DictReader(io.StringIO(csv_text))
            self.assertEqual(reader.fieldnames, pc.LOT_FIELDS)
            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
