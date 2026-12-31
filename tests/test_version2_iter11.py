"""Version 2 Iteration 11 tests: Three demo personas with cartoon SVG avatars,
shareable ?persona=32|43|58 switcher, uploadable sample CSV+JSON datasets,
FI Score bands, rolling horizons, and desktop + 390px rendered checks.
"""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest

import local_app
import main as web_main
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA_DIR = ROOT / "sample-data"
DEMO_SAMPLE_DIR = ROOT / "web_demo" / "sample_data"


def _start_demo():
    app = web_main.build_app()
    server = web_main.create_server(host="127.0.0.1", port=0, app=app)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, port, t


def _get(port: int, path: str) -> tuple[int, str]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8")
    finally:
        conn.close()


class TestIteration11Personas(unittest.TestCase):
    def test_three_personas_score_bands_horizons_weights_and_standard_buckets(self):
        expected = {
            "32": {"lo": 30.0, "hi": 50.0, "horizon": 75, "verdicts": {"At Risk", "Building"}},
            "43": {"lo": 70.0, "hi": 85.0, "horizon": 75, "verdicts": {"Building"}},
            "58": {"lo": 90.0, "hi": 100.0, "horizon": 78, "verdicts": {"FI Achieved"}},
        }
        personas = web_main.load_all_personas()
        self.assertEqual(tuple(personas.keys()), ("32", "43", "58"))

        for pid, spec in expected.items():
            bundle = personas[pid]
            payload = web_main.compute_view_payload(
                bundle["lots"],
                bundle["prices"],
                bundle["home_value"],
                bundle,
                bundle["price_as_of"],
            )
            fi = payload["fi_score"]
            cap = payload["capacity"]
            self.assertEqual(payload["persona"]["id"], pid)
            self.assertGreaterEqual(fi["score"], spec["lo"], f"persona {pid}: {fi['score']}")
            self.assertLessEqual(fi["score"], spec["hi"], f"persona {pid}: {fi['score']}")
            self.assertIn(fi["verdict"], spec["verdicts"], f"persona {pid}: {fi['verdict']}")
            self.assertEqual(cap["end_age"], spec["horizon"], f"persona {pid} horizon")
            self.assertEqual(sum(r["weight"] for r in fi["items"]), 100)
            # All 5 STANDARD buckets present (> 0)
            for row in payload["view3"]:
                self.assertGreater(
                    row["actual"],
                    0.0,
                    f"persona {pid} missing STANDARD bucket {row['bucket']}",
                )

    def test_persona_sample_files_upload_into_local_app_reproducing_demo(self):
        for pid in ("32", "43", "58"):
            pdir = SAMPLE_DATA_DIR / f"persona-{pid}"
            csv_path = pdir / "holdings.csv"
            json_path = pdir / "settings.json"
            self.assertTrue(csv_path.is_file(), f"Missing {csv_path}")
            self.assertTrue(json_path.is_file(), f"Missing {json_path}")

            bundle = web_main.load_sample_bundle(persona_id=pid)
            demo = web_main.compute_view_payload(
                bundle["lots"],
                bundle["prices"],
                bundle["home_value"],
                bundle,
                bundle["price_as_of"],
            )

            with tempfile.TemporaryDirectory() as td:
                shutil.copy2(DEMO_SAMPLE_DIR / "prices_cache.json", Path(td) / "prices_cache.json")
                store = local_app.LocalStore(Path(td))
                d1, m1, _ = store.upload_csv(csv_path.read_text(encoding="utf-8"), "holdings.csv")
                self.assertIsNotNone(d1, m1)
                d2, m2 = store.upload_settings_json(json_path.read_text(encoding="utf-8"), "settings.json")
                self.assertIsNotNone(d2, m2)

                local_dash = store.build_dashboard(as_of=web_main.SNAPSHOT_DATE)
                self.assertAlmostEqual(local_dash["overview"]["tnw"], demo["tnw"], places=2)
                self.assertAlmostEqual(local_dash["overview"]["liquid"], demo["liquid"], places=2)
                self.assertAlmostEqual(local_dash["overview"]["home_value"], demo["home_value"], places=2)
                self.assertEqual(local_dash["capacity"]["end_age"], demo["capacity"]["end_age"])
                self.assertEqual(local_dash["expenses"]["totals"], demo["expenses"]["totals"])

    def test_http_routes_default_43_and_shareable_persona_query_params(self):
        server, port, t = _start_demo()
        try:
            # Default / and /api/sample return persona 43
            st_def, html_def = _get(port, "/")
            self.assertEqual(st_def, 200)
            self.assertIn('id="persona-switcher"', html_def)
            self.assertIn('id="ov-persona-avatar"', html_def)
            self.assertIn("backpack and laptop", html_def)
            self.assertIn("house and family", html_def)
            self.assertIn("garden, coffee cup, and dog", html_def)

            st_api_def, raw_def = _get(port, "/api/sample")
            self.assertEqual(st_api_def, 200)
            data_def = json.loads(raw_def)
            self.assertEqual(data_def["persona"]["id"], "43")

            for pid, expected_horizon in (("32", 75), ("43", 75), ("58", 78)):
                st_h, html_p = _get(port, f"/?persona={pid}")
                self.assertEqual(st_h, 200)
                self.assertIn(f'data-persona="{pid}" aria-pressed="true"', html_p)

                st_a, raw_a = _get(port, f"/api/sample?persona={pid}")
                self.assertEqual(st_a, 200)
                data_p = json.loads(raw_a)
                self.assertEqual(data_p["persona"]["id"], pid)
                self.assertEqual(data_p["capacity"]["end_age"], expected_horizon)

                st_c, csv_p = _get(port, f"/api/export.csv?persona={pid}")
                self.assertEqual(st_c, 200)
                self.assertIn("bank,account,account_type,asset,shares", csv_p)

                st_s, set_p = _get(port, f"/api/export-settings.json?persona={pid}")
                self.assertEqual(st_s, 200)
                self.assertEqual(json.loads(set_p)["format_version"], 2)
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=3)


class TestIteration11RenderedSwitcher(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Playwright not installed")

    def test_rendered_switcher_desktop_and_390px_no_overflow(self):
        from playwright.sync_api import sync_playwright

        server, port, t = _start_demo()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                try:
                    # Desktop 1280px: default 43, switch to 32, switch to 58
                    page = browser.new_page(viewport={"width": 1280, "height": 900})
                    page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
                    self.assertEqual(
                        page.locator('#persona-switcher .persona-card[aria-pressed="true"]').get_attribute("data-persona"),
                        "43",
                    )
                    tnw_43 = page.locator("#hdr-tnw").inner_text()
                    self.assertEqual(page.locator("#ov-persona-avatar svg").count(), 1)
                    self.assertLessEqual(
                        page.evaluate("document.documentElement.scrollWidth"),
                        page.evaluate("window.innerWidth") + 1,
                    )

                    # Click Age 32
                    page.locator('#persona-switcher .persona-card[data-persona="32"]').click()
                    page.wait_for_function("() => window.location.search.includes('persona=32')")
                    tnw_32 = page.locator("#hdr-tnw").inner_text()
                    self.assertNotEqual(tnw_32, tnw_43)
                    self.assertIn("Maya Chen", page.locator("#ov-persona-tag").inner_text())

                    # Click Age 58
                    page.locator('#persona-switcher .persona-card[data-persona="58"]').click()
                    page.wait_for_function("() => window.location.search.includes('persona=58')")
                    tnw_58 = page.locator("#hdr-tnw").inner_text()
                    self.assertNotEqual(tnw_58, tnw_32)
                    self.assertIn("horizon age 78", page.locator("#ov-persona-tag").inner_text())

                    # Mobile 390px: zero horizontal overflow and switcher usable
                    mob = browser.new_page(viewport={"width": 390, "height": 844})
                    mob.goto(f"http://127.0.0.1:{port}/?persona=58", wait_until="networkidle")
                    self.assertEqual(
                        mob.locator('#persona-switcher .persona-card[aria-pressed="true"]').get_attribute("data-persona"),
                        "58",
                    )
                    self.assertLessEqual(
                        mob.evaluate("document.documentElement.scrollWidth"),
                        mob.evaluate("window.innerWidth") + 1,
                    )
                    mob.locator('#persona-switcher .persona-card[data-persona="32"]').click()
                    mob.wait_for_function("() => window.location.search.includes('persona=32')")
                    self.assertLessEqual(
                        mob.evaluate("document.documentElement.scrollWidth"),
                        mob.evaluate("window.innerWidth") + 1,
                    )
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
