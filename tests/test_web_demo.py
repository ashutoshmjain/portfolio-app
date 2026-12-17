"""Headless tests for the read-only Starter web demo (main.py)."""

from __future__ import annotations

import ast
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = REPO_ROOT / "web_demo" / "sample_data"
MAIN_PY = REPO_ROOT / "main.py"
GCLOUDIGNORE = REPO_ROOT / ".gcloudignore"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import main as web_main  # noqa: E402

FORBIDDEN_MODULES = (
    "customtkinter",
    "matplotlib",
    "yfinance",
    "cryptography",
    "portfolio_app",
    "plugins",
    "plugins.medical",
    "tkinter",
)

SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z\-_]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"sk-[0-9A-Za-z]{16,}"),
    re.compile(r"ghp_[0-9A-Za-z]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)bearer\s+[0-9a-zA-Z\-._~+/]+=*"),
)

FORBIDDEN_ACCOUNT_TERMS = (
    "schwab",
    "vanguard",
    "fidelity",
    "chase",
    "ashutosh",
    "shutosha",
    "jain",
)


class TestWebDemoImports(unittest.TestCase):
    def test_ast_imports_only_stdlib_and_portfolio_calc(self):
        tree = ast.parse(MAIN_PY.read_text(encoding="utf-8"), filename=str(MAIN_PY))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        allowed = set(sys.stdlib_module_names) | {"portfolio_calc"}
        disallowed = imported - allowed
        self.assertEqual(disallowed, set(), f"Unexpected imports: {disallowed}")
        self.assertIn("portfolio_calc", imported)

    def test_fresh_import_headless_no_forbidden_modules(self):
        env = dict(os.environ)
        env.pop("DISPLAY", None)
        code = (
            "import json, sys, main; "
            "routes = main.build_site(); "
            "print(json.dumps({"
            "'loaded': sorted(sys.modules.keys()), "
            "'routes': sorted(routes.keys())"
            "}))"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        payload = json.loads(proc.stdout)
        loaded = set(payload["loaded"])
        for mod in FORBIDDEN_MODULES:
            self.assertNotIn(mod, loaded, f"Forbidden module loaded: {mod}")
            self.assertFalse(
                any(m.startswith(mod + ".") for m in loaded),
                f"Forbidden submodule of {mod} loaded",
            )
        self.assertIn("/", payload["routes"])
        self.assertIn("/install", payload["routes"])


class TestSampleDataSafety(unittest.TestCase):
    def test_profile_has_no_rentcast_key(self):
        profile = json.loads(
            (SAMPLE_DIR / "profile.json").read_text(encoding="utf-8")
        )
        self.assertEqual(profile.get("rentcast_key", ""), "")

    def test_sample_files_have_no_secrets_or_real_identifiers(self):
        files = sorted(SAMPLE_DIR.iterdir())
        self.assertTrue(files, "Sample data directory must not be empty")
        for path in files:
            text = path.read_text(encoding="utf-8")
            for pat in SECRET_PATTERNS:
                self.assertIsNone(
                    pat.search(text), f"Secret-like pattern in {path.name}"
                )
            for term in FORBIDDEN_ACCOUNT_TERMS:
                self.assertIsNone(
                    re.search(rf"(?i)\b{re.escape(term)}\b", text),
                    f"Forbidden identifier {term!r} in {path.name}",
                )


class TestSampleComputations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = web_main.load_sample_state()

    def test_totals_and_buckets(self):
        computed = self.state["computed"]
        self.assertAlmostEqual(computed["liquid"], 1_248_000.0)
        self.assertAlmostEqual(self.state["home_value"], 350_000.0)
        self.assertAlmostEqual(computed["tnw"], 1_598_000.0)

        by_bucket = {r["bucket"]: r["actual"] for r in computed["view3"]}
        self.assertAlmostEqual(by_bucket["BTC & related"], 195_000.0)
        self.assertAlmostEqual(by_bucket["Gold & silver"], 175_000.0)
        self.assertAlmostEqual(by_bucket["Equities"], 728_000.0)
        self.assertAlmostEqual(by_bucket["Cash & cash-like"], 150_000.0)
        self.assertAlmostEqual(by_bucket["Real Estate (home, Zillow)"], 350_000.0)
        self.assertAlmostEqual(sum(by_bucket.values()), computed["tnw"])

    def test_spending_and_gains_headroom(self):
        sp = self.state["spending"]
        self.assertAlmostEqual(sp["under65"], 678_000.0)
        self.assertAlmostEqual(sp["ira"], 570_000.0)
        self.assertEqual(sp["div_years"], 8)
        self.assertEqual(sp["turns65"], "Jun 2034")
        self.assertAlmostEqual(sp["before65"], 84_750.0)
        self.assertAlmostEqual(sp["after65_base"], 28_500.0)
        self.assertAlmostEqual(sp["after65_allin"], 60_900.0)
        self.assertAlmostEqual(sp["cap"], 19_000.0)
        self.assertAlmostEqual(sp["realized"], 4_000.0)
        self.assertAlmostEqual(sp["headroom"], 15_000.0)
        self.assertAlmostEqual(sp["magi"], 10_000.0)
        self.assertEqual(sp["magi_status"], "within")
        self.assertAlmostEqual(sp["agi_total"], 34_500.0)
        self.assertAlmostEqual(sp["agi_threshold"], 63_000.0)

    def test_liquidity_sums_to_liquid_total(self):
        liq = self.state["liquidity"]
        self.assertEqual(
            set(liq.keys()),
            {"harbor brokerage", "oakridge bank", "summit trust"},
        )
        total = sum(b["total"] for b in liq.values())
        self.assertAlmostEqual(total, self.state["computed"]["liquid"])
        self.assertEqual(self.state["unlock_59_half"], "Dec 2028")

    def test_drift_computed_from_baseline(self):
        drift = self.state["computed"]["drift"]
        self.assertAlmostEqual(drift["baseline_total"], 1_460_000.0)
        self.assertAlmostEqual(drift["today_total"], 1_598_000.0)
        self.assertIsNotNone(drift["actual_ytd"])
        self.assertIsNotNone(drift["standard_ytd"])
        self.assertIsNotNone(drift["drift_pp"])


class TestPortAndServer(unittest.TestCase):
    def test_get_port_defaults_and_overrides(self):
        self.assertEqual(web_main.get_port({}), 8080)
        self.assertEqual(web_main.get_port({"PORT": ""}), 8080)
        self.assertEqual(web_main.get_port({"PORT": "9090"}), 9090)
        for bad in ("0", "70000", "-1", "abc"):
            with self.assertRaises(ValueError):
                web_main.get_port({"PORT": bad})

    def test_http_routes_and_read_only_enforcement(self):
        server = web_main.create_server(host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)

            conn.request("GET", "/")
            resp = conn.getresponse()
            body = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("text/html", resp.getheader("Content-Type", ""))
            self.assertIn("SAMPLE DATA", body)
            self.assertIn("JOHN DOE", body)
            self.assertIn("$1,598,000", body)
            self.assertIn("$1,248,000", body)
            self.assertIn("$84,750", body)
            self.assertIn("$15,000", body)
            self.assertIn("Allocation vs STANDARD", body)
            self.assertIn("Liquidity by Bank", body)
            self.assertIn("Harbor Brokerage", body)
            self.assertIn("<svg ", body)
            # No forms or file uploads in v1 read-only demo.
            self.assertNotIn("<form", body.lower())
            self.assertNotIn('type="file"', body.lower())

            conn.request("GET", "/install")
            resp = conn.getresponse()
            body = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("Install on Windows", body)
            self.assertIn("pip install -r requirements.txt", body)
            self.assertIn("portfolio_app.py", body)
            self.assertIn(web_main.REPO_URL, body)
            self.assertIn("never leaves your machine", body)
            self.assertIn("no telemetry", body.lower())

            conn.request("GET", "/static/style.css")
            resp = conn.getresponse()
            css = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("text/css", resp.getheader("Content-Type", ""))
            self.assertIn("--bg-main", css)

            conn.request("GET", "/healthz")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read(), b"ok\n")

            conn.request("HEAD", "/")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read(), b"")

            conn.request("GET", "/does-not-exist")
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 404)

            for method in ("POST", "PUT", "DELETE"):
                conn.request(method, "/", body=b"x")
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 405)

            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


class TestGcloudIgnoreFence(unittest.TestCase):
    def test_gcloudignore_present_and_excludes_required_entries(self):
        self.assertTrue(GCLOUDIGNORE.is_file())
        text = GCLOUDIGNORE.read_text(encoding="utf-8")
        for required in (
            ".git/",
            "prompts/",
            "tests/",
            "portfolio_app.py",
            "plugins/",
            ".venv/",
            "__pycache__/",
            "*.pyc",
            ".env*",
            "requirements.txt",
        ):
            self.assertIn(required, text)
        for allowed in ("!main.py", "!portfolio_calc.py"):
            self.assertIn(allowed, text)


if __name__ == "__main__":
    unittest.main()
