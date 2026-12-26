"""Headless + Playwright 3-width acceptance tests for prompts/local-ui-polish-spec.md.

Covers:
- Items 1-5: collapsible persisted left nav (local + demo), Backup equal-height
  grid alignment, plain privacy wording, Electron folder-picker IPC contract +
  browser cloud-folder fallback, FOR-MUSE.md updates.
- Items 6-13: empty/first-run state verdict suppression + Get Started guide,
  drift warning dedupe + Drift-panel wording, centered 1050px capped column,
  Allocation chart empty state + Actual/Standard legend, Holdings placeholder
  styling & balanced grid, Backup overflow fix + custom persistent validation,
  first-run blank setup defaults, quotes as-of / "no quotes yet — Refresh".
- Design vision: one layout verified at desktop (1440px), split-screen (960px),
  and mobile (390px) via Playwright.
"""

import http.client
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

import local_app
import main as web_main
import portfolio_calc as pc

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = ROOT / "web_demo" / "sample_data"


class TestLocalUiPolishContracts(unittest.TestCase):
    def test_wording_nav_backup_grid_and_electron_ipc(self):
        html = (ROOT / "local_web" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "local_web" / "style.css").read_text(encoding="utf-8")
        js = (ROOT / "local_web" / "app.js").read_text(encoding="utf-8")
        preload = (ROOT / "electron" / "preload.js").read_text(encoding="utf-8")
        emain = (ROOT / "electron" / "main.js").read_text(encoding="utf-8")
        for_muse = (ROOT / "FOR-MUSE.md").read_text(encoding="utf-8")

        # Item 3: Plain privacy wording in sidebar; 127.0.0.1 only in How This Works
        sidebar_html = html.split("</nav>")[0]
        self.assertIn("Private — data stays on this computer", sidebar_html)
        self.assertNotIn("127.0.0.1", sidebar_html)
        how_html = html.split('id="how"')[1]
        self.assertIn("127.0.0.1", how_html)

        # Item 1: Collapsible nav + pre-paint restore + collapsed bar controls
        self.assertIn("rp_local_nav", html)
        self.assertIn('id="btn-nav-toggle"', html)
        self.assertIn('id="btn-nav-reopen"', html)
        self.assertIn('id="theme-select-collapsed"', html)
        self.assertIn('id="btn-refresh-collapsed"', html)
        self.assertIn('html[data-nav="collapsed"] .sidebar', css)

        # Item 2 & 11: Backup equal-height grid + minmax(0, 1fr) + novalidate
        self.assertIn("repeat(2, minmax(0, 1fr))", css)
        self.assertIn("equal-cards", html)
        self.assertIn("backup-card", html)
        self.assertIn('id="form-backup-restore" class="subcard form-card backup-card" novalidate', html)

        # Item 8: Centered 1050px capped column
        self.assertIn("max-width: 1050px;", css)
        self.assertIn("margin: 0 auto;", css)

        # Item 10: Distinct placeholder styling
        self.assertIn("input::placeholder", css)
        self.assertIn("font-style: italic", css)

        # Item 4: Electron native folder-picker IPC contract with contextIsolation kept
        self.assertIn("contextBridge.exposeInMainWorld", preload)
        self.assertIn("portfolio:choose-backup-folder", preload)
        self.assertIn("portfolio:choose-backup-folder", emain)
        self.assertIn("dialog.showOpenDialog", emain)
        self.assertIn("contextIsolation: true", emain)
        self.assertIn("nodeIntegration: false", emain)
        self.assertIn("window.portfolioDesktop", js)

        # Item 5: Demo parity + FOR-MUSE.md updated
        demo_html = web_main.render_demo_page(web_main.load_sample_bundle())
        self.assertIn('id="btn-nav-toggle"', demo_html)
        self.assertIn('id="btn-nav-reopen"', demo_html)
        self.assertIn("portfolio_demo_nav", demo_html)
        self.assertIn("One layout, three widths", for_muse)

    def test_detect_cloud_folders_and_empty_first_run_dashboard(self):
        with tempfile.TemporaryDirectory() as fake_home, tempfile.TemporaryDirectory() as data_td:
            fh = Path(fake_home)
            (fh / "Google Drive").mkdir()
            (fh / "Dropbox").mkdir()
            detected = local_app._detect_cloud_folders(home_dir=fh)
            labels = [d["label"] for d in detected]
            self.assertIn("Google Drive", labels)
            self.assertIn("Dropbox", labels)

            store = local_app.LocalStore(Path(data_td))
            dash = store.build_dashboard()
            # Item 6 & 12: Empty first-run state has blank setup defaults & empty_state flags
            self.assertTrue(dash["empty_state"]["is_empty"])
            self.assertFalse(dash["empty_state"]["setup_configured"])
            self.assertEqual(dash["overview"]["tnw_fmt"], "$0")
            self.assertEqual(dash["setup"]["magi_ceiling_annual"], "")
            self.assertEqual(dash["setup"]["after65_agi_threshold"], "")
            # Item 7: Drift notice points to Drift panel, never Danger Zone
            self.assertNotIn("Danger Zone", dash["drift"]["baseline_notice"])
            self.assertIn("Drift → Seed / edit Jan-1 drift baseline", dash["drift"]["baseline_notice"])
            # Item 13: No quotes yet -> empty as_of
            self.assertEqual(dash["as_of"], "")


class TestPlaywrightThreeWidths(unittest.TestCase):
    """Live browser render checks at desktop (1440px), split-screen (960px), and mobile (390px)."""

    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Playwright not installed")

    def _start_server(self, data_dir: Path):
        server, token, store = local_app.create_server(data_dir=data_dir, port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, token, port, thread

    def test_empty_and_populated_three_widths(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as empty_td, tempfile.TemporaryDirectory() as pop_td:
            # Prepare populated dataset
            pop_dir = Path(pop_td)
            for name in ("portfolio.csv", "profile.json", "drift_log.csv", "prices_cache.json"):
                shutil.copy2(SAMPLE_DIR / name, pop_dir / name)
            # Clear drift_log so baseline_notice triggers cleanly for dedupe test
            (pop_dir / "drift_log.csv").write_text("date,liquid,home,total\n", encoding="utf-8")

            s_empty, tok_empty, port_empty, t_empty = self._start_server(Path(empty_td))
            s_pop, tok_pop, port_pop, t_pop = self._start_server(pop_dir)
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                    page = ctx.new_page()

                    # --- 1) Empty / first-run state at desktop (1440px) ---
                    page.goto(f"http://127.0.0.1:{port_empty}/?token={tok_empty}", wait_until="networkidle")
                    page.wait_for_selector("#ov-empty-guide:not(.hidden)")

                    # Item 6: Empty state suppresses misleading MAGI/headroom/guardrail verdicts
                    ov_text = page.locator("#overview").inner_text()
                    sp_text = page.locator("#rough-cut").inner_text()
                    self.assertIn("Welcome — your portfolio is empty", ov_text)
                    self.assertNotIn("UNDER by", ov_text)
                    self.assertNotIn("25,000", ov_text)
                    self.assertNotIn("WITHIN", sp_text)

                    # Item 9: Allocation empty state shows no red STANDARD bars or -15pp deviations
                    self.assertEqual(page.locator("#alloc-chart-box svg").count(), 0)
                    alloc_text = page.locator("#allocation").inner_text()
                    self.assertNotIn("-15.0pp", alloc_text)
                    self.assertIn("Actual vs STANDARD", alloc_text)

                    # Item 12: Setup defaults blank + first-run prompt visible
                    self.assertEqual(page.locator("#setup-magi-ceiling").input_value(), "")
                    self.assertEqual(page.locator("#setup-agi-thresh").input_value(), "")
                    self.assertTrue(page.locator("#setup-first-run-note").is_visible())

                    # Item 13: Quotes status shows "no quotes yet — Refresh"
                    self.assertIn("no quotes yet — Refresh", page.locator("#nav-asof").inner_text())

                    # Item 4 & 11: Backup unset wording + custom persistent validation (no native tooltip)
                    self.assertIn("Choose your backup folder", page.locator("#backup-folder-status").inner_text())
                    page.locator("#form-backup-restore button[type='submit']").click()
                    self.assertTrue(page.locator("#msg-backup-restore").is_visible())
                    self.assertIn("Choose a backup folder", page.locator("#msg-backup-restore").inner_text())

                    # Item 2 & 11: Backup Download & Upload cards aligned and within panel right edge
                    geom = page.evaluate("""() => {
                        const panel = document.querySelector('#backup').getBoundingClientRect();
                        const dl = document.querySelector('#backup .warn-card').getBoundingClientRect();
                        const ul = document.querySelector('#form-upload-csv').getBoundingClientRect();
                        const mainRect = document.querySelector('#main-content').getBoundingClientRect();
                        return {
                            panelRight: panel.right,
                            dlTop: dl.top, dlBottom: dl.bottom, dlRight: dl.right,
                            ulTop: ul.top, ulBottom: ul.bottom, ulRight: ul.right,
                            mainWidth: mainRect.width, mainLeft: mainRect.left,
                            vw: window.innerWidth
                        };
                    }""")
                    self.assertAlmostEqual(geom["dlTop"], geom["ulTop"], delta=2)
                    self.assertAlmostEqual(geom["dlBottom"], geom["ulBottom"], delta=2)
                    self.assertLessEqual(geom["ulRight"], geom["panelRight"] + 1)
                    self.assertLessEqual(geom["mainWidth"], 1051)

                    # Item 1: Collapsible nav persists across reload; Refresh & Theme reachable
                    page.locator("#btn-nav-toggle").click()
                    self.assertEqual(page.evaluate("document.documentElement.getAttribute('data-nav')"), "collapsed")
                    self.assertTrue(page.locator("#collapsed-bar").is_visible())
                    self.assertTrue(page.locator("#btn-refresh-collapsed").is_visible())
                    self.assertTrue(page.locator("#theme-select-collapsed").is_visible())
                    page.reload(wait_until="networkidle")
                    self.assertEqual(page.evaluate("document.documentElement.getAttribute('data-nav')"), "collapsed")

                    # Item 8: Capped 1050px column centered on wide window when nav collapsed
                    centered = page.evaluate("""() => {
                        const r = document.querySelector('#main-content').getBoundingClientRect();
                        return { left: r.left, rightGap: window.innerWidth - r.right, width: r.width };
                    }""")
                    self.assertLessEqual(centered["width"], 1051)
                    self.assertAlmostEqual(centered["left"], centered["rightGap"], delta=4)

                    # Reopen nav
                    page.locator("#btn-nav-reopen").click()
                    self.assertEqual(page.evaluate("document.documentElement.getAttribute('data-nav')"), "expanded")

                    # --- 2) Populated state + 3-width overflow check ---
                    page.goto(f"http://127.0.0.1:{port_pop}/?token={tok_pop}", wait_until="networkidle")
                    page.wait_for_selector("#alloc-chart-box svg")
                    # Item 9: Allocation chart labels Actual vs Standard
                    legend = page.locator("#alloc-chart-box .chart-legend").inner_text()
                    self.assertIn("Actual", legend)
                    self.assertIn("Standard", legend)
                    # Item 7: Drift warning shown once (in Drift, not duplicated in Overview notices)
                    self.assertEqual(page.locator("#ov-notices .notice-item").count(), 0)
                    self.assertEqual(page.locator("#drift-notice-box .notice-item").count(), 1)
                    self.assertIn("Seed in Drift", page.locator("#ov-cards").inner_text())

                    # Check all three widths (desktop 1440, split-screen 960, mobile 390) in both nav states
                    for vw, vh in ((1440, 900), (960, 800), (390, 844)):
                        page.set_viewport_size({"width": vw, "height": vh})
                        for nav_state in ("expanded", "collapsed"):
                            page.evaluate(
                                "(s) => document.documentElement.setAttribute('data-nav', s)",
                                nav_state,
                            )
                            ovf = page.evaluate(
                                "() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
                            )
                            self.assertLessEqual(
                                ovf["sw"],
                                ovf["cw"],
                                f"Horizontal overflow at {vw}x{vh} ({nav_state}): {ovf}",
                            )

                    browser.close()
            finally:
                s_empty.shutdown()
                s_empty.server_close()
                t_empty.join(timeout=3)
                s_pop.shutdown()
                s_pop.server_close()
                t_pop.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
