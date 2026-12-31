"""Tests for Version 2.1 Demo Polish (prompts/version21-demo-spec.md).

DEMO ONLY — verifies all 13 items on main.py + web_demo/* with synthetic personas:
1. FISCO rename everywhere, expanded once as 'FISCO (Financial Independence Score)'.
2. 'How This Works' once, 'Install FI Math' nav, 'FISCO Explained' section.
3. /install Windows v2.0.0 .exe primary CTA, SmartScreen notice, SHA-256 verification,
   developers & Meta Muse collapsed in <details>.
4. Net worth = Liquid + Home - Mortgage, Mortgage overview tile, Capacity EOY headers.
5. Verdict gate: depletion < horizon never shows 'On Track' or 'FI Achieved' + FISCO vs MC reconciliation.
6. Maya (32) accumulation assumptions note (flat salary, $0 savings, $0 post-65 medical) + chart depletion marker.
7. Allocation liquid-only table (4 sleeves = 100%) + Home context note.
8. MAGI arithmetic: MAGI-countable dividends subtracted from ceiling -> annual gains cap.
9. Sample snapshot dates + sandbox refresh copy.
10. Liquidity years covered uses one denominator (next-year Net Draw, matching FISCO Liquidity).
11. Plain labels (no internal code/variable names in visible prose) + leading-minus drift sign.
12. Upload privacy warning + 3-step encrypted Backup walkthrough.
13. 3-persona comparison table + assumptions + not-advice callout near FISCO.
"""

import threading
import unittest
from http.server import ThreadingHTTPServer

import main as demo


class TestVersion21DemoAll13Items(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = demo.build_app()
        cls.personas = cls.app["personas"]
        cls.payloads = {
            pid: demo.compute_view_payload(
                b["lots"], b["prices"], b["home_value"], b, b["price_as_of"]
            )
            for pid, b in cls.personas.items()
        }
        cls.home_html = cls.app["demo_pages"]["43"].decode("utf-8")
        cls.install_html = cls.app["static_routes"]["/install"][1].decode("utf-8")

    def test_item1_and_item2_fisco_rename_how_once_install_and_explained(self):
        # Expanded once as FISCO (Financial Independence Score)
        self.assertIn("FISCO (Financial Independence Score)", self.home_html)
        self.assertIn(">FISCO</a>", self.home_html)
        self.assertIn("<h2>FISCO</h2>", self.home_html)
        self.assertIn('id="fisco-explained"', self.home_html)
        self.assertIn("FISCO Explained", self.home_html)
        # Nav has Install FI Math and How This Works once (no duplicate "How it works / Install")
        self.assertIn(">Install FI Math</a>", self.home_html)
        self.assertNotIn("How it works / Install", self.home_html)
        self.assertEqual(self.home_html.count(">How This Works</a>"), 1)

    def test_item3_install_page_windows_v200_primary_smartscreen_sha256_dev_collapsed(self):
        self.assertIn("v2.0.0", self.install_html)
        self.assertIn("FI Math Setup 2.0.0.exe", self.install_html)
        self.assertIn("releases/tag/v2.0.0", self.install_html)
        self.assertIn("SmartScreen", self.install_html)
        self.assertIn("More info &rarr; Run anyway", self.install_html)
        self.assertIn("SHA-256", self.install_html)
        self.assertIn("SHA256SUMS.txt", self.install_html)
        self.assertIn("Get-FileHash", self.install_html)
        # Developers / Meta Muse section is collapsed (<details id="dev-options" without open)
        self.assertIn('<details class="panel" id="dev-options"', self.install_html)
        self.assertNotIn('<details class="panel" id="dev-options" open', self.install_html)
        # Primary download appears before collapsed developer section
        self.assertLess(
            self.install_html.index('id="btn-download-exe"'),
            self.install_html.index('id="dev-options"'),
        )

    def test_item4_net_worth_liquid_plus_home_minus_mortgage_and_eoy_labels(self):
        # Maya: liquid $229k + home $540k - mortgage $420k = $349k
        p32 = self.payloads["32"]
        self.assertAlmostEqual(
            p32["net_worth"],
            p32["liquid"] + p32["home_value"] - p32["mortgage_balance"],
            places=2,
        )
        self.assertEqual(p32["net_worth_fmt"], "$349,000")
        self.assertEqual(p32["mortgage_balance_fmt"], "$420,000")
        # Jordan: liquid $3,301k + home $650k - mortgage $120k = $3,831k
        p43 = self.payloads["43"]
        self.assertEqual(p43["net_worth_fmt"], "$3,831,000")
        # Alex: mortgage $0
        p58 = self.payloads["58"]
        self.assertEqual(p58["mortgage_balance"], 0.0)
        self.assertEqual(p58["net_worth_fmt"], p58["tnw_fmt"])
        # Capacity table headers use EOY labels
        self.assertIn("EOY Liquid", self.home_html)
        self.assertIn("EOY Home", self.home_html)
        self.assertIn("EOY Net worth", self.home_html)
        self.assertIn('<div class="card-title">Mortgage</div>', self.home_html)

    def test_item5_verdict_gate_depletion_before_horizon_and_reconciliation(self):
        # Jordan depletes at age 74 < horizon 75 -> MUST NOT be On Track or FI Achieved
        p43 = self.payloads["43"]
        self.assertIsNotNone(p43["capacity"]["depleted_age"])
        self.assertLess(p43["capacity"]["depleted_age"], p43["capacity"]["end_age"])
        self.assertNotIn(p43["fi_score"]["verdict"], ("On Track", "FI Achieved"))
        self.assertEqual(p43["fi_score"]["verdict"], "Building")
        self.assertTrue(p43["fi_score"]["verdict_gated"])
        self.assertIn("deplete at age 74", p43["fi_score"]["verdict_note"])
        self.assertIn("Monte Carlo", p43["fi_score"]["reconciliation_note"])
        # Alex never depletes -> FI Achieved unaffected
        p58 = self.payloads["58"]
        self.assertIsNone(p58["capacity"]["depleted_age"])
        self.assertEqual(p58["fi_score"]["verdict"], "FI Achieved")
        self.assertFalse(p58["fi_score"]["verdict_gated"])

    def test_item6_maya_assumptions_note(self):
        p32 = self.payloads["32"]
        note = p32["assumptions_note"]
        self.assertIn("flat nominal salary", note)
        self.assertIn("$0 ongoing savings", note)
        self.assertIn("post-65 medical", note)

    def test_item7_allocation_liquid_only_and_home_context(self):
        for pid in ("32", "43", "58"):
            p = self.payloads[pid]
            liq_alloc = p["liquid_allocation"]
            self.assertEqual(len(liq_alloc), 4)
            self.assertAlmostEqual(sum(r["actual_pct"] for r in liq_alloc), 1.0, places=5)
            self.assertAlmostEqual(sum(r["target_pct"] for r in liq_alloc), 1.0, places=5)
            self.assertIn("home equity", p["home_context"]["note"])
        self.assertIn("Liquid-only allocation", self.home_html)

    def test_item8_magi_dividends_subtracted(self):
        for pid in ("32", "43", "58"):
            p = self.payloads[pid]
            sp = p["spending"]
            div_magi = p["dividends"]["magi_countable_total"]
            self.assertGreater(div_magi, 0)
            self.assertAlmostEqual(sp["magi_dividends"], div_magi, places=2)
            self.assertAlmostEqual(
                sp["cap"],
                max(0.0, sp["ceiling"] - sp["other"] - div_magi),
                places=2,
            )
            self.assertIn("MAGI-countable dividends", sp["cap_formula"])

    def test_item9_10_11_12_13_sandbox_liquidity_denominator_plain_labels_privacy_comparison(self):
        # Item 10: Liquidity years covered uses exact next-year Net Draw denominator
        for pid in ("32", "43", "58"):
            p = self.payloads[pid]
            next_net = p["expenses"]["rows"][0]["net_draw"]
            self.assertEqual(p["liquidity"]["denominator_label"], "next-year Net Draw")
            self.assertEqual(p["liquidity"]["denominator_fmt"], f"${next_net:,}")

        # Item 9 & 11: Sandbox banner, no internal portfolio_calc.py or tax_index_pct in visible HTML prose
        visible_html = self.home_html.split('<script id="initial-state"')[0]
        self.assertIn("SANDBOX SAMPLE DATA", visible_html)
        self.assertNotIn("portfolio_calc.py", visible_html)
        self.assertNotIn("tax_index_pct", visible_html)
        # Item 12: Upload privacy warning & 3-step Backup walkthrough
        self.assertIn("Privacy warning:", self.home_html)
        self.assertIn("Pick a folder:", self.home_html)
        self.assertIn("Enter a passphrase:", self.home_html)
        # Item 13: Not-advice callout & 3-persona comparison table near FISCO
        self.assertIn("not financial, tax, legal, or investment advice", self.home_html)
        self.assertIn('id="persona-compare-table"', self.home_html)
        for name in ("Maya Chen", "Jordan Rivera", "Alex Patel"):
            self.assertIn(name, self.home_html)

    def test_rendered_desktop_and_390px_home_and_install(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("playwright not installed")

        srv = ThreadingHTTPServer(("127.0.0.1", 0), demo.make_handler(self.app))
        port = srv.server_address[1]
        base = f"http://127.0.0.1:{port}"
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                for width in (1280, 390):
                    page = browser.new_page(viewport={"width": width, "height": 900})
                    page.goto(base + "/", wait_until="networkidle")
                    page.wait_for_selector("#alloc-liquid-tbody tr")
                    overflow = page.evaluate(
                        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
                    )
                    self.assertLessEqual(overflow, 1, f"Home overflow at {width}px: {overflow}")
                    self.assertEqual(page.locator("#hdr-tnw").inner_text().strip(), "$3,831,000")
                    self.assertIn("FISCO (Financial Independence Score)", page.locator("#demo-ov-fi-score").inner_text())
                    self.assertIn("Building", page.locator("#demo-ov-fi-score").inner_text())
                    self.assertEqual(page.locator("#alloc-liquid-tbody tr").count(), 4)
                    self.assertIn("MAGI-countable dividends subtracted", page.locator("#gains-kv").inner_text())
                    self.assertIn("next-year Net Draw", page.locator("#liq-foot").inner_text())

                    # Switch to Maya (32) and confirm net worth + depletion marker
                    page.locator('button[data-persona="32"]').click()
                    page.wait_for_function("() => document.getElementById('hdr-tnw').textContent.trim() === '$349,000'")
                    self.assertIn("Liquid $0 (Age 37)", page.locator("#demo-cap-chart").inner_text())

                    # Check /install at this width
                    page.goto(base + "/install", wait_until="networkidle")
                    ov_inst = page.evaluate(
                        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
                    )
                    self.assertLessEqual(ov_inst, 1, f"Install overflow at {width}px: {ov_inst}")
                    self.assertTrue(page.locator("#btn-download-exe").is_visible())
                    self.assertFalse(page.locator("#dev-options").evaluate("el => el.open"))
                    page.close()
                browser.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
