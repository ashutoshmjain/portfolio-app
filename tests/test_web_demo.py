"""Headless tests for the interactive Starter web demo v2 (main.py)."""

from __future__ import annotations

import ast
import copy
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


def _start_test_server(quote_fetcher=None):
    def _default_fail(ticker):
        raise RuntimeError("network disabled in tests")

    fetcher = _default_fail if quote_fetcher is None else quote_fetcher
    app = web_main.build_app(quote_fetcher=fetcher)
    server = web_main.create_server(host="127.0.0.1", port=0, app=app)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port, thread


def _stop_test_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def _request_json(port: int, method: str, path: str, payload=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    hdrs = dict(headers or {})
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8") if not isinstance(payload, (bytes, str)) else payload
        if isinstance(body, str):
            body = body.encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    conn.request(method, path, body=body, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8")
    status = resp.status
    resp_headers = dict(resp.getheaders())
    conn.close()
    return status, json.loads(raw), resp_headers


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
            "app = main.build_app(); "
            "print(json.dumps({"
            "'loaded': sorted(sys.modules.keys()), "
            "'routes': sorted(app['static_routes'].keys())"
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
        self.assertIn("/static/app.js", payload["routes"])


class TestSampleDataSafety(unittest.TestCase):
    def test_profile_has_no_rentcast_key(self):
        profile = json.loads(
            (SAMPLE_DIR / "profile.json").read_text(encoding="utf-8")
        )
        self.assertEqual(profile.get("rentcast_key", ""), "")

    def test_sample_files_have_no_secrets_or_real_identifiers(self):
        files = sorted(p for p in SAMPLE_DIR.rglob("*") if p.is_file())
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


class TestComputeAndValidation(unittest.TestCase):
    def test_compute_bundled_and_edited_state_is_stateless(self):
        server, port, thread = _start_test_server()
        try:
            st, sample, _ = _request_json(port, "GET", "/api/sample")
            self.assertEqual(st, 200)
            self.assertEqual(sample["persona"]["id"], "43")
            self.assertAlmostEqual(sample["liquid"], 3_301_000.0)
            self.assertAlmostEqual(sample["home_value"], 650_000.0)
            self.assertAlmostEqual(sample["tnw"], 3_951_000.0)
            self.assertAlmostEqual(sample["spending"]["headroom"], 44_367.0)

            # Edit first VTI lot (+100 shares @ $280 = +$28,000) and home (+$50,000).
            edited_lots = copy.deepcopy(sample["lots"])
            self.assertEqual(edited_lots[0]["asset"], "VTI")
            edited_lots[0]["shares"] += 100
            st, edited, _ = _request_json(
                port,
                "POST",
                "/api/compute",
                {
                    "persona": "43",
                    "lots": edited_lots,
                    "home_value": 700_000.0,
                    "prices": sample["prices"],
                    "price_as_of": sample["price_as_of"],
                },
            )
            self.assertEqual(st, 200)
            self.assertAlmostEqual(edited["liquid"], 3_329_000.0)
            self.assertAlmostEqual(edited["home_value"], 700_000.0)
            self.assertAlmostEqual(edited["tnw"], 4_029_000.0)
            # Live drift point reflects edited net worth.
            self.assertAlmostEqual(
                edited["drift_series"][-1]["actual_total"], 4_029_000.0
            )
            self.assertTrue(edited["drift_series"][-1]["live"])

            # Add a holding and verify statelessness on subsequent GET /api/sample.
            edited_lots.append(
                {
                    "account": "Checking",
                    "asset": "CASH_USD",
                    "shares": 10_000.0,
                }
            )
            st, added, _ = _request_json(
                port, "POST", "/api/compute", {"persona": "43", "lots": edited_lots, "home_value": 700_000.0}
            )
            self.assertEqual(st, 200)
            self.assertAlmostEqual(added["liquid"], 3_339_000.0)

            st, sample_again, _ = _request_json(port, "GET", "/api/sample")
            self.assertEqual(st, 200)
            self.assertAlmostEqual(sample_again["tnw"], 3_951_000.0)
            self.assertEqual(len(sample_again["lots"]), len(sample["lots"]))
        finally:
            _stop_test_server(server, thread)

    def test_compute_rejects_invalid_inputs(self):
        server, port, thread = _start_test_server()
        try:
            bad_cases = [
                "not-json",
                {"lots": "nope"},
                {"lots": [{"account": "Checking", "asset": "CASH_USD", "shares": -5}]},
                {"lots": [{"account": "Checking", "asset": "VTI", "shares": "abc"}]},
                {"lots": [{"account": "Checking", "asset": "BAD TICKER!", "shares": 1}]},
                {"lots": [], "home_value": -100},
                {"lots": [], "home_value": "many"},
                {
                    "lots": [
                        {"account": "Checking", "asset": "VTI", "shares": 1}
                        for _ in range(web_main.MAX_LOTS + 1)
                    ]
                },
            ]
            for bad in bad_cases:
                st, body, _ = _request_json(port, "POST", "/api/compute", bad)
                self.assertEqual(st, 400, f"Expected 400 for {bad!r}, got {st}: {body}")
                self.assertIn("error", body)
        finally:
            _stop_test_server(server, thread)


class TestRefreshQuotesAndHomeEstimate(unittest.TestCase):
    def test_refresh_failure_keeps_last_prices(self):
        def _boom(ticker):
            raise ConnectionError(f"blocked {ticker}")

        server, port, thread = _start_test_server(quote_fetcher=_boom)
        try:
            st, res, _ = _request_json(
                port,
                "POST",
                "/api/refresh-quotes",
                {
                    "tickers": ["VTI", "GLD"],
                    "prices": {"VTI": 280.0, "GLD": 250.0},
                    "price_as_of": {"VTI": "2026-12-01 16:00", "GLD": "2026-12-01 16:00"},
                },
            )
            self.assertEqual(st, 200)
            self.assertEqual(res["status"], "error")
            self.assertAlmostEqual(res["prices"]["VTI"], 280.0)
            self.assertAlmostEqual(res["prices"]["GLD"], 250.0)
            self.assertEqual(len(res["errors"]), 2)
            self.assertIn("failed", res["message"].lower())
        finally:
            _stop_test_server(server, thread)

    def test_refresh_caches_skips_non_sample_and_rate_limits(self):
        calls: list[str] = []

        def _fake(ticker):
            calls.append(ticker)
            if ticker == "GLD":
                raise TimeoutError("slow")
            return 301.25, "2026-12-18 03:00 UTC"

        bundle = web_main.load_sample_bundle()
        now = [1000.0]
        qs = web_main.QuoteService(
            allowed_tickers=bundle["allowed_tickers"],
            fetcher=_fake,
            ttl_seconds=900,
            rate_max=2,
            rate_window_seconds=300,
            clock=lambda: now[0],
        )

        # First call: partial (VTI ok, GLD fails, AAPL skipped).
        st, r1 = qs.refresh(
            ["VTI", "GLD", "AAPL"],
            {"VTI": 280.0, "GLD": 250.0},
            {"VTI": "old", "GLD": "old"},
            "10.0.0.1",
        )
        self.assertEqual(st, 200)
        self.assertEqual(r1["status"], "partial")
        self.assertAlmostEqual(r1["prices"]["VTI"], 301.25)
        self.assertEqual(r1["price_as_of"]["VTI"], "2026-12-18 03:00 UTC")
        self.assertAlmostEqual(r1["prices"]["GLD"], 250.0)
        self.assertEqual(r1["skipped"], ["AAPL"])
        self.assertEqual(calls, ["VTI", "GLD"])

        # Second call for VTI within TTL: served from cache (no new fetch).
        calls.clear()
        st, r2 = qs.refresh(
            ["VTI"], {"VTI": 280.0}, {"VTI": "old"}, "10.0.0.1"
        )
        self.assertEqual(st, 200)
        self.assertEqual(r2["status"], "cached")
        self.assertEqual(calls, [])

        # Third call within rate window: HTTP 429.
        st, r3 = qs.refresh(
            ["VTI"], {"VTI": 280.0}, {"VTI": "old"}, "10.0.0.1"
        )
        self.assertEqual(st, 429)
        self.assertEqual(r3["status"], "rate_limited")

    def test_home_estimate_is_honest_unavailable(self):
        server, port, thread = _start_test_server()
        try:
            st, res, _ = _request_json(port, "POST", "/api/home-estimate")
            self.assertEqual(st, 200)
            self.assertFalse(res["available"])
            self.assertIsNone(res["price"])
            self.assertIn("no public, no-key", res["message"].lower())
        finally:
            _stop_test_server(server, thread)


class TestPagesPortAndFence(unittest.TestCase):
    def test_get_port_defaults_and_overrides(self):
        self.assertEqual(web_main.get_port({}), 8080)
        self.assertEqual(web_main.get_port({"PORT": ""}), 8080)
        self.assertEqual(web_main.get_port({"PORT": "9090"}), 9090)
        for bad in ("0", "70000", "-1", "abc"):
            with self.assertRaises(ValueError):
                web_main.get_port({"PORT": bad})

    def test_pages_and_muse_install_framing(self):
        server, port, thread = _start_test_server()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)

            conn.request("GET", "/")
            resp = conn.getresponse()
            body = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("SAMPLE DATA", body)
            self.assertIn("Jordan Rivera", body)
            self.assertIn('id="persona-switcher"', body)
            self.assertIn("$3,951,000", body)
            self.assertIn("$3,301,000", body)
            self.assertIn("$44,367", body)
            self.assertIn("toggle-standard", body)
            self.assertIn("btn-refresh", body)
            self.assertIn("btn-home-est", body)
            self.assertIn("btn-reset", body)
            self.assertIn("/static/app.js", body)
            self.assertIn("/static/mc.js", body)
            self.assertNotIn('type="file"', body.lower())
            # Verify Version 2 demo parity section order on page.
            order = [
                "sec-overview",
                "sec-fi-score",
                "sec-expenses",
                "sec-capacity",
                "sec-liquidity",
                "sec-holdings",
                "sec-dividends",
                "sec-allocation",
                "sec-drift",
                "sec-magi",
                "sec-upload",
                "sec-backup",
                "sec-how",
            ]
            positions = [body.index(f'id="{sid}"') for sid in order]
            self.assertEqual(positions, sorted(positions))

            conn.request("GET", "/install")
            resp = conn.getresponse()
            body = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            # v4 Item 1: paste-in-Meta-Muse block with copy button
            self.assertIn("paste this in your Meta Muse main chat", body)
            self.assertIn('id="muse-paste-block"', body)
            self.assertIn('id="btn-copy-prompt"', body)
            self.assertIn("/static/app.js", body)
            self.assertIn(web_main.REPO_URL, body)
            self.assertIn(web_main.DEMO_URL, body)
            self.assertIn("read FOR-MUSE.md", body)
            self.assertNotIn("portfolio-app and render it", body)
            self.assertIn("Plaid accounts", body)
            self.assertIn("screenshots of holdings", body)
            self.assertIn("without account numbers", body)
            self.assertIn("manual process", body)
            self.assertIn("Tip: most people start manual", body)
            # Privacy line
            self.assertIn("private Space", body)
            self.assertIn("code only", body)
            # Independent Windows app door
            self.assertIn("Or run it as an independent Windows app", body)
            self.assertIn("git clone", body)
            self.assertIn("pip install -r requirements.txt", body)
            self.assertIn("python portfolio_app.py", body)
            self.assertIn("gitignored", body)
            self.assertIn("Encrypted backup", body)
            # Old 3-step wording gone
            self.assertNotIn("three steps", body.lower())
            self.assertNotIn("3-step", body.lower())
            self.assertNotIn("Fork and clone", body)
            self.assertNotIn("Ask Muse to render it", body)

            for path in ("/static/style.css", "/static/app.js", "/healthz", "/health"):
                conn.request("GET", path)
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 200, f"GET {path} failed")

            conn.request("HEAD", "/")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read(), b"")

            conn.request("GET", "/does-not-exist")
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 404)

            for method, path in (("POST", "/"), ("PUT", "/api/compute"), ("DELETE", "/api/compute")):
                conn.request(method, path, body=b"{}")
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 405)

            conn.close()
        finally:
            _stop_test_server(server, thread)

    def test_gcloudignore_fence(self):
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
        for allowed in ("!main.py", "!portfolio_calc.py", "!web_demo/static/**"):
            self.assertIn(allowed, text)


class TestV3GuideAndFixes(unittest.TestCase):
    def test_guide_copy_present_beside_each_view(self):
        server, port, thread = _start_test_server()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/")
            body = conn.getresponse().read().decode("utf-8")
            conn.close()
        finally:
            _stop_test_server(server, thread)

        expected_phrases = {
            "overview": "does not pay grocery bills",
            "allocation": "Five buckets, each with a job",
            "drift": "Did you beat your own standard",
            "gains": "Realized capital gains are the lever you control",
            "liquidity": "Net worth is not access",
            "holdings": "The whole method in one table",
            "how": "The repo is the method",
        }
        for key, phrase in expected_phrases.items():
            self.assertIn(f'data-guide="{key}"', body)
            self.assertIn(phrase, body)

    def test_quest_checklist_and_final_quest_render(self):
        server, port, thread = _start_test_server()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/")
            body = conn.getresponse().read().decode("utf-8")
            conn.close()
        finally:
            _stop_test_server(server, thread)

        # Iter4: duplicate Live guide quests removed; ONE unified How This Works section remains.
        self.assertNotIn('id="guide-panel"', body)
        self.assertNotIn('id="quest-list"', body)
        self.assertNotIn('id="btn-reopen-guide"', body)
        self.assertIn('id="sec-how"', body)
        self.assertIn("<h3>Install</h3>", body)
        self.assertIn("<h3>Guide</h3>", body)
        self.assertIn("<h3>Opinionated framework</h3>", body)
        self.assertIn('href="/install#paste-prompt"', body)
        self.assertNotIn("3-step", body.lower())

    def test_bucket_label_has_no_zillow(self):
        server, port, thread = _start_test_server()
        try:
            st, sample, _ = _request_json(port, "GET", "/api/sample")
            self.assertEqual(st, 200)
            buckets = [r["bucket"] for r in sample["view3"]]
            self.assertIn("Real Estate (home)", buckets)
            for b in buckets:
                self.assertNotIn("Zillow", b)

            st, comp, _ = _request_json(
                port,
                "POST",
                "/api/compute",
                {"lots": sample["lots"], "home_value": sample["home_value"]},
            )
            self.assertEqual(st, 200)
            comp_buckets = [r["bucket"] for r in comp["view3"]]
            self.assertIn("Real Estate (home)", comp_buckets)
            for b in comp_buckets:
                self.assertNotIn("Zillow", b)
        finally:
            _stop_test_server(server, thread)


class TestV5MobileAndCanonicalUrl(unittest.TestCase):
    def test_demo_url_is_canonical_cloud_run_custom_domain(self):
        self.assertEqual(web_main.DEMO_URL, "https://retirement-portfolio.cloud.run/")
        self.assertIn("retirement-portfolio.cloud.run", web_main.MUSE_PASTE_PROMPT)
        self.assertNotIn("portfolio-demo-91672859639.us-east1.run.app", web_main.MUSE_PASTE_PROMPT)

    def test_mobile_css_rules_scoped_to_700px(self):
        css = (REPO_ROOT / "web_demo" / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width: 700px)", css)
        # Sticky first column for Allocation & Liquidity
        self.assertIn("position: sticky;", css)
        self.assertIn("#sec-allocation table th:first-child", css)
        self.assertIn("#sec-liquidity table th:first-child", css)
        # Holdings card reflow
        self.assertIn("#sec-holdings tbody td::before", css)
        # Tap targets >= 44px and iOS anti-zoom 16px inputs
        self.assertIn("min-height: 44px;", css)
        self.assertIn("font-size: 16px;", css)
        # /install wrapping & stacking
        self.assertIn(".cmd-pre {", css)
        self.assertIn("white-space: pre-wrap;", css)
        self.assertIn(".paste-actions {", css)

    def test_live_guide_removed_and_no_stale_run_app_url(self):
        server, port, thread = _start_test_server()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            for path in ("/", "/install"):
                conn.request("GET", path)
                body = conn.getresponse().read().decode("utf-8")
                self.assertNotIn("portfolio-demo-91672859639.us-east1.run.app", body)
                if path == "/install":
                    self.assertIn("https://retirement-portfolio.cloud.run/", body)
                if path == "/":
                    self.assertNotIn('id="btn-reopen-guide"', body)
                    self.assertNotIn('id="guide-panel"', body)
                    self.assertIn('id="sec-how"', body)
            conn.close()
        finally:
            _stop_test_server(server, thread)


class TestV6ThemeSelector(unittest.TestCase):
    def test_theme_selector_and_prepaint_script_on_both_pages(self):
        server, port, thread = _start_test_server()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            for path in ("/", "/install"):
                conn.request("GET", path)
                body = conn.getresponse().read().decode("utf-8")
                self.assertIn('id="theme-select"', body, path)
                self.assertIn('<option value="auto" selected>', body, path)
                self.assertIn('<option value="light">', body, path)
                self.assertIn('<option value="dark">', body, path)
                self.assertIn("portfolio_demo_theme", body, path)
                self.assertIn("prefers-color-scheme: light", body, path)
                # Pre-paint script must appear before stylesheet link to avoid FOUC.
                script_pos = body.index("portfolio_demo_theme")
                css_pos = body.index('/static/style.css')
                self.assertLess(script_pos, css_pos, f"Pre-paint script must precede CSS on {path}")
            conn.close()
        finally:
            _stop_test_server(server, thread)

    def test_light_theme_css_and_no_hardcoded_chart_hex(self):
        css = (REPO_ROOT / "web_demo" / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn(':root[data-theme="light"]', css)
        self.assertIn("@media (prefers-color-scheme: light)", css)
        self.assertIn("--chart-bg:", css)
        self.assertIn("--chart-grid:", css)
        self.assertIn("--neg-text:", css)

        js = (REPO_ROOT / "web_demo" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("var(--chart-bg)", js)
        self.assertIn("var(--chart-grid)", js)
        self.assertIn("var(--series-actual)", js)
        self.assertIn("var(--series-standard)", js)


if __name__ == "__main__":
    unittest.main()
