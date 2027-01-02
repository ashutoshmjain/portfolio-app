"""Acceptance tests for Version 2 Iteration 5 (prompts/version2-iteration5-spec.md):
1. Tax indexing (tax_index_pct, default 3.0) separate from expense inflation (6.0),
   in deterministic Expenses, Capacity, LTCG 0% headroom, and Monte Carlo; old settings
   without tax_index_pct default cleanly to 3.0 without blanking other fields.
2. RMD on prior year-end IRA balance (IRS basis), capped at current IRA balance,
   in deterministic Capacity and Monte Carlo.
3. Rendered Playwright test: multi-gap Drift chart (Jan-Oct, Nov-Dec, Dec trailing)
   asserts SVG <text> getBBox() bounding boxes do NOT intersect at desktop & 390px.
4. Rendered Playwright test: Erase panel instruction renders on 1 line at desktop
   and zero horizontal overflow at 390px.
5. Electron main-process unit test: external https:// URLs route to shell.openExternal
   and do not navigate in-window; local 127.0.0.1 navigation still works.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path

import local_app
import portfolio_calc as pc


ROOT = Path(__file__).resolve().parent.parent


class TestTaxIndexingAndPriorYearEndRmd(unittest.TestCase):
    def test_tax_index_3pct_vs_expense_6pct_divergence_and_2027_unchanged(self) -> None:
        base_prof = {
            "date_of_birth": "1976-06-15",
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 50_000,
                "child_dobs": [],
                "medical_per_person_monthly": 1000,
                "medical_persons": 2,
                "property_tax_monthly": 1000,
                "inflation_pct": 6.0,
            },
            "tax_inputs": {
                "gain_share_pct": 100.0,
                "tax_index_pct": 3.0,
            },
        }
        prof_6 = json.loads(json.dumps(base_prof))
        prof_6["tax_inputs"]["tax_index_pct"] = 6.0

        e3 = pc.expense_projection(base_prof, today=date(2026, 12, 27))
        e6 = pc.expense_projection(prof_6, today=date(2026, 12, 27))

        # Base year 2027 (t=0): tax_inf == 1.0 in both -> identical 2027 tax
        self.assertEqual(e3["rows"][0]["year"], 2027)
        self.assertEqual(e3["rows"][0]["tax"], e6["rows"][0]["tax"])
        self.assertEqual(e3["tax_index_pct"], 3.0)

        # Later years: 3% tax index means narrower brackets than 6%, so higher tax
        self.assertGreater(e3["rows"][15]["tax"], e6["rows"][15]["tax"])
        self.assertGreater(e3["totals"]["tax"], e6["totals"]["tax"])

        # Same divergence in Capacity & LTCG 0% band headroom
        lots = [
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "VTI", "shares": 12_000, "cost_per_share": 100, "acquired_date": "2020-01-01"},
            {"bank": "B", "account": "IRA", "account_type": "Traditional IRA", "asset": "VTI", "shares": 4_000, "cost_per_share": 100, "acquired_date": "2020-01-01"},
        ]
        prices = {"VTI": 250.0}
        c3 = pc.capacity_projection(lots, prices, 800_000.0, base_prof, today=date(2026, 12, 27))
        c6 = pc.capacity_projection(lots, prices, 800_000.0, prof_6, today=date(2026, 12, 27))
        self.assertEqual(c3["tax_index_pct"], 3.0)
        self.assertEqual(c3["rmd_basis"], "RMD on prior year-end IRA balance (IRS basis)")
        self.assertLess(c3["rows"][15]["ltcg_0pct_room"], c6["rows"][15]["ltcg_0pct_room"])
        self.assertLess(c3["liquid_at_80_nominal"], c6["liquid_at_80_nominal"])

    def test_old_settings_without_tax_index_pct_imports_cleanly_default_3(self) -> None:
        existing = {
            "date_of_birth": "1976-06-15",
            "family_size": 2,
            "home_purchase_price": 500_000,
            "expense_inputs": {"living_annual": 60_000, "inflation_pct": 6.0},
            "tax_inputs": {"dividends_annual": 4_000, "gain_share_pct": 80.0},
        }
        old_json = json.dumps({
            "format_version": 2,
            "expense_inputs": {"living_annual": 65_000},
            "tax_inputs": {"dividends_annual": 5_000},
        })
        merged, _summary = pc.import_settings_v2(existing, json.loads(old_json))
        self.assertEqual(merged["tax_inputs"]["tax_index_pct"], 3.0)
        self.assertEqual(merged["tax_inputs"]["dividends_annual"], 5_000.0)
        self.assertEqual(merged["tax_inputs"]["gain_share_pct"], 80.0)
        self.assertEqual(merged["home_purchase_price"], 500_000)

    def test_rmd_uses_prior_year_end_ira_balance_irs_basis(self) -> None:
        # Age 74 in 2027 (DOB 1953-01-01) -> age 75 in 2028
        lots = [
            {"bank": "B", "account": "Tax", "account_type": "Taxable", "asset": "VTI", "shares": 10_000, "cost_per_share": 100, "acquired_date": "2010-01-01"},
            {"bank": "B", "account": "IRA", "account_type": "Traditional IRA", "asset": "VTI", "shares": 4_000, "cost_per_share": 100, "acquired_date": "2010-01-01"},
        ]
        prices = {"VTI": 250.0}  # Taxable = $2.5M, IRA = $1.0M
        prof = {
            "date_of_birth": "1953-01-01",
            "family_size": 2,
            "expense_inputs": {
                "living_annual": 50_000,
                "child_dobs": [],
                "medical_per_person_monthly": 0,
                "medical_persons": 2,
                "property_tax_monthly": 500,
                "inflation_pct": 3.0,
            },
            "growth_pct": {"bitcoin": 10, "gold": 10, "equities": 10, "cash": 10, "strc_yield_pct": 10, "home": 2},
        }
        cap = pc.capacity_projection(lots, prices, 500_000.0, prof, today=date(2026, 12, 27))
        r74 = next(r for r in cap["rows"] if r["age"] == 74)
        r75 = next(r for r in cap["rows"] if r["age"] == 75)
        self.assertIsNone(r74["rmd"])
        # Age-74 ends at $1,000,000 * 1.10 = $1,100,000 (taxable covers expenses).
        # Age-75 RMD MUST be prior year-end IRA ($1,100,000) / 24.6 = $44,715 (NOT grown $1,210,000 / 24.6 = $49,187!).
        self.assertEqual(r74["ira_end"], 1_100_000)
        self.assertEqual(r75["rmd_basis_ira"], 1_100_000)
        self.assertEqual(r75["rmd"], round(1_100_000 / 24.6))

    def test_mc_js_uses_tax_index_pct_and_prior_year_end_rmd(self) -> None:
        script = r"""
        const mc = require('./local_web/mc.js');
        const common = {
          startTaxable: 2500000, startIra: 1500000, startHome: 800000,
          startYear: 2027, startAge: 51, endAge: 80, filingMarried: true,
          expenseInputs: { living_annual: 50000, child_dobs: [], medical_per_person_monthly: 1000, medical_persons: 2, property_tax_monthly: 1000, inflation_pct: 6 },
          growthPct: { bitcoin: 8, gold: 2, equities: 6, cash: 0, home: 2 },
          effectiveCashGrowthPct: 0,
          volatilityPct: { bitcoin: 50, gold: 15, equities: 16, cash: 0, home: 5 },
          monteCarlo: { paths: 200, seed: 42, inflation_sd_pct: 2 }
        };
        const r3 = mc.runMonteCarlo(Object.assign({}, common, { taxInputs: { gain_share_pct: 100, tax_index_pct: 3 } }));
        const r6 = mc.runMonteCarlo(Object.assign({}, common, { taxInputs: { gain_share_pct: 100, tax_index_pct: 6 } }));
        console.log(JSON.stringify({ m3: r3.medianNom, m6: r6.medianNom }));
        """
        out = subprocess.check_output(["node", "-e", script], cwd=str(ROOT), text=True)
        res = json.loads(out.strip())
        # Lower tax index (3% vs 6%) produces higher taxes -> lower median liquid at 80
        self.assertLess(res["m3"], res["m6"])


class TestElectronExternalLinks(unittest.TestCase):
    def test_external_https_opens_external_and_local_stays_in_window(self) -> None:
        script = r"""
        const assert = require('assert');
        const fs = require('fs');
        const ext = require('./electron/external_links.js');

        const allowed = 'http://127.0.0.1:54321';
        const opened = [];
        const openFn = (u) => opened.push(u);

        // 1. External https:// via will-navigate -> prevented + openExternal called
        let prevented = false;
        const r1 = ext.handleWillNavigate(
          { preventDefault: () => { prevented = true; } },
          'https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data',
          allowed,
          openFn
        );
        assert.strictEqual(prevented, true);
        assert.strictEqual(r1.action, 'open-external');
        assert.strictEqual(opened.length, 1);
        assert.strictEqual(opened[0], 'https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data');

        // 2. External https:// via target=_blank window.open -> denied in-window + openExternal called
        const r2 = ext.handleWindowOpen(
          { url: 'https://github.com/ashutoshmjain/portfolio-app/releases/latest' },
          openFn
        );
        assert.deepStrictEqual(r2, { action: 'deny' });
        assert.strictEqual(opened.length, 2);
        assert.strictEqual(opened[1], 'https://github.com/ashutoshmjain/portfolio-app/releases/latest');

        // 3. Local 127.0.0.1 navigation -> allowed, NOT prevented, NOT openExternal
        let localPrevented = false;
        const r3 = ext.handleWillNavigate(
          { preventDefault: () => { localPrevented = true; } },
          'http://127.0.0.1:54321/#upload',
          allowed,
          openFn
        );
        assert.strictEqual(localPrevented, false);
        assert.strictEqual(r3.action, 'allow-local');
        assert.strictEqual(opened.length, 2);

        // 4. Non-https external schemes -> denied and NOT passed to openExternal
        for (const bad of ['http://example.com', 'file:///etc/passwd', 'javascript:alert(1)']) {
          let badPrev = false;
          const rb = ext.handleWillNavigate({ preventDefault: () => { badPrev = true; } }, bad, allowed, openFn);
          assert.strictEqual(badPrev, true);
          assert.strictEqual(rb.action, 'deny');
          ext.handleWindowOpen({ url: bad }, openFn);
        }
        assert.strictEqual(opened.length, 2);

        // 5. Verify electron/main.js wires shell.openExternal through external_links
        const mainSrc = fs.readFileSync('./electron/main.js', 'utf8');
        assert.ok(mainSrc.includes('shell.openExternal'));
        assert.ok(mainSrc.includes('handleWillNavigate'));
        assert.ok(mainSrc.includes('handleWindowOpen'));
        console.log('ELECTRON_LINKS_OK');
        """
        out = subprocess.check_output(["node", "-e", script], cwd=str(ROOT), text=True)
        self.assertIn("ELECTRON_LINKS_OK", out)


class TestRenderedPlaywrightDriftAndErase(unittest.TestCase):
    def test_rendered_multi_gap_drift_no_overlap_and_erase_one_line(self) -> None:
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            # Seed owner-like holdings + multi-gap drift log (Jan 1 -> Oct 13 -> Nov 2 -> Dec 24 -> today Dec 27)
            (data_dir / "portfolio.csv").write_text(
                "bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share\n"
                "Bank,Tax,Taxable,VTI,4000,200,2020-01-01,,\n"
                "Bank,Tax,Taxable,CASH_USD,100000,,,\n",
                encoding="utf-8",
            )
            (data_dir / "prices_cache.json").write_text(
                json.dumps({"prices": {"VTI": 280.0}, "as_of": {"VTI": "2026-12-27 16:00"}}),
                encoding="utf-8",
            )
            (data_dir / "profile.json").write_text(
                json.dumps({
                    "setup_saved": True,
                    "date_of_birth": "1976-06-15",
                    "family_size": 2,
                    "properties": [{"address": "123 Main", "applied_value": 500000}],
                }),
                encoding="utf-8",
            )
            import datetime
            (data_dir / "drift_log.csv").write_text(
                "date,liquid,home,actual_total,standard_total\n"
                "2026-01-02,1100000,500000,1600000,1600000\n"
                "2026-10-13,1150000,500000,1650000,1630000\n"
                "2026-11-02,1160000,500000,1660000,1640000\n"
                "2026-12-24,1190000,500000,1690000,1670000\n",
                encoding="utf-8",
            )

            server, token, _store = local_app.create_server(data_dir=data_dir, port=0)
            _orig_build = _store.build_dashboard
            _store.build_dashboard = lambda as_of=None: _orig_build(as_of=as_of or datetime.date(2026, 12, 28))
            port = server.server_address[1]
            url = f"http://127.0.0.1:{port}/?token={token}"
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    for vw, vh, label in ((1280, 880, "desktop"), (390, 844, "mobile")):
                        page = browser.new_page(viewport={"width": vw, "height": vh})
                        page.goto(url, wait_until="networkidle")
                        page.wait_for_selector("#drift-chart-box svg text.drift-gap-lbl", timeout=8000)

                        # 1. Measure all rendered Drift gap SVG <text> bounding boxes
                        info = page.evaluate(
                            """() => {
                              const svg = document.querySelector('#drift-chart-box svg');
                              const vb = svg.viewBox.baseVal;
                              const lbls = Array.from(svg.querySelectorAll('text.drift-gap-lbl')).map(el => {
                                const b = el.getBBox();
                                return { text: el.textContent, x: b.x, y: b.y, w: b.width, h: b.height };
                              });
                              const dots = Array.from(svg.querySelectorAll('circle.baseline-dot, circle.today-dot')).map(el => {
                                const b = el.getBBox();
                                return { x: b.x, y: b.y, w: b.width, h: b.height };
                              });
                              const ovf = { sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth };
                              const instr = document.getElementById('erase-instruction');
                              const rects = instr ? instr.getClientRects().length : 0;
                              const detail = document.getElementById('erase-detail');
                              const detailH = detail ? detail.getBoundingClientRect().height : 0;
                              return { vb: { w: vb.width, h: vb.height }, lbls, dots, ovf, instrRects: rects, detailH };
                            }"""
                        )

                        # Multi-gap fixture must render >= 2 gap labels (Jan-Oct, Nov-Dec, and trailing if today > Dec 24)
                        self.assertGreaterEqual(len(info["lbls"]), 2, f"{label}: expected >=2 gap labels, got {info['lbls']}")
                        # Zero pairwise bounding-box intersections between gap labels
                        lbls = info["lbls"]
                        for i in range(len(lbls)):
                            a = lbls[i]
                            self.assertGreaterEqual(a["x"], 0, f"{label}: label clipped left {a}")
                            self.assertLessEqual(a["x"] + a["w"], info["vb"]["w"] + 1, f"{label}: label clipped right {a}")
                            for j in range(i + 1, len(lbls)):
                                b = lbls[j]
                                overlap = not (
                                    a["x"] + a["w"] < b["x"]
                                    or b["x"] + b["w"] < a["x"]
                                    or a["y"] + a["h"] < b["y"]
                                    or b["y"] + b["h"] < a["y"]
                                )
                                self.assertFalse(overlap, f"{label}: Drift gap labels overlap: {a} vs {b}")
                            for d in info["dots"]:
                                dot_overlap = not (
                                    a["x"] + a["w"] < d["x"]
                                    or d["x"] + d["w"] < a["x"]
                                    or a["y"] + a["h"] < d["y"]
                                    or d["y"] + d["h"] < a["y"]
                                )
                                self.assertFalse(dot_overlap, f"{label}: Drift gap label collides with dot: {a} vs {d}")

                        # Zero horizontal overflow at both desktop and 390px
                        self.assertLessEqual(info["ovf"]["sw"], info["ovf"]["cw"], f"{label} overflow: {info['ovf']}")

                        # Erase instruction is 1 rendered line at desktop
                        if label == "desktop":
                            self.assertEqual(info["instrRects"], 1, f"Erase instruction wrapped: {info['instrRects']} rects")
                            self.assertLessEqual(info["detailH"], 28, f"Erase detail wrapped too tall: {info['detailH']}px")
                        page.close()
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
