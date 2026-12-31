# Version 2.1 Spec — FISCO + DEMO ONLY polish — no app/Space changes (code-level synthetic)

Standing prompts/version21-spec.md summary before push demo deploy no tag (v2.0.0 exists).
1 FISCO rename everywhere expand once. 2 How This Works once, Install FI Math, FISCO Explained. 3 Windows binary v2.0.0 exe primary SmartScreen SHA256 developers collapsed. 4 Net worth Liquid+Home-Mortgage tile Capacity EOY labels. 5 Verdict gate depletion<horizon not On Track score vs MC reconciliation. 6 Maya salary growth savings post65 medical assumptions chart. 7 Allocation liquid-only home context. 8 MAGI arithmetic dividends subtracted. 9 Sample dates refresh sandbox. 10 Liquidity years one denominator. 11 Plain labels no internal names drift sign. 12 Upload privacy warning backup walkthrough. 13 Persona comparison assumptions not-advice near FISCO.
Scope demo web only (main.py/web_demo), app untouched. Acceptance synthetic personas, suite green, rendered desktop390, demo deploy verify.

## Build Summary (Version 2.1 — Demo Only)

Scope strictly demo-only (`main.py`, `web_demo/static/app.js`, and tests; `portfolio_calc.py`, `local_app.py`, `local_web/*`, `electron/*`, `README.md`, `FOR-MUSE.md` untouched):

1. **FISCO rename everywhere, expanded once:** Renamed `FI Score` → `FISCO` across sidebar nav, panel heading, summary card, and JS renderers, expanding once on first appearance as `FISCO (Financial Independence Score)`.
2. **Navigation & sections:** Kept `How This Works` once (`#sec-how`), renamed `/install` nav link to `Install FI Math`, and added `#fisco-explained` (`FISCO Explained`).
3. **Windows binary v2.0.0 primary on `/install`:** Primary CTA links directly to `FI Math Setup 2.0.0.exe` on GitHub Releases (`releases/tag/v2.0.0`), with Windows SmartScreen ("More info → Run anyway") notice and PowerShell `Get-FileHash` / `SHA256SUMS.txt` verification; developer & Meta Muse paste/source options collapsed inside `<details id="dev-options">`.
4. **Net worth = Liquid + Home − Mortgage + EOY labels:** Overview headline displays `net_worth = Liquid + Home - Mortgage` (Maya `$349,000`, Jordan `$3,831,000`, Alex `$5,210,000`), added Mortgage overview tile with Home equity detail, and labeled Capacity table columns `EOY Liquid`, `EOY Home`, `EOY Net worth`.
5. **Verdict gate & score vs Monte Carlo reconciliation:** Gated demo verdicts so any persona depleting liquid savings before horizon age is never labeled `On Track` or `FI Achieved` (Jordan age 43 depletes at 74 < 75 → capped to `Building` with explicit note), plus FISCO vs Monte Carlo reconciliation note.
6. **Maya accumulation assumptions & chart:** Added explicit assumptions note on Expenses & Capacity (flat nominal salary, $0 ongoing savings contributions, $0 post-65 medical/Medicare assumed) and vertical `Liquid $0 (Age N)` depletion marker on `#demo-cap-chart`.
7. **Allocation liquid-only + home context:** Added `liquid_allocation` (4 liquid sleeves summing to 100% vs STANDARD liquid targets) and `#alloc-home-context` (Home value − Mortgage = Home equity kept separate from spendable liquid).
8. **MAGI arithmetic (dividends subtracted):** Subtracted `dividends_summary["magi_countable_total"]` (ROC excluded) from `MAGI ceiling − other income` to compute demo `cap`, `headroom`, and `realizable`, with explicit formula line and `MAGI-countable dividends subtracted` row.
9. **Sample dates & sandbox copy:** Clarified sample snapshot date (`2026-12-17`) and stateless sandbox behavior (Refresh quotes fetches live Yahoo quotes for sample tickers only without saving).
10. **Liquidity years — one denominator:** Unified `liquidity.years_covered` onto `next-year Net Draw` (the exact same denominator as FISCO Liquidity), displayed with explicit `$/yr next-year Net Draw`.
11. **Plain labels & drift sign:** Removed internal code/variable names (`portfolio_calc.py`, `tax_index_pct`, `CASH_USD`) from visible demo prose and kept leading-minus drift sign (`+ ahead, − behind`).
12. **Upload privacy warning & Backup walkthrough:** Added prominent redaction/privacy warning on Upload & Templates and a 3-step encrypted `.rpb` backup walkthrough on Backup.
13. **Persona comparison, assumptions & not-advice near FISCO:** Added a `Planning estimates only — not financial, tax, legal, or investment advice` banner and 3-persona comparison table (`#persona-compare-table`) directly inside the FISCO section.

- **Verification:** `node --check web_demo/static/app.js` passed; full 24-module headless test suite `167 tests OK (skipped=1)` (explicit PyYAML skip in `tests/test_release_and_readme.py`, zero silent skips), including `tests/test_version21_demo.py` desktop (1280px) & mobile (390px) Playwright checks on `/` and `/install`. Deployed to Cloud Run Starter Tier (`https://retirement-portfolio.cloud.run/`).
