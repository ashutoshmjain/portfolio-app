# Version 2 Iteration 12 Spec — v2 close: drift sign, allocation tooltips, Net Draw, review defects

Standing: save prompts/version2-iteration12-spec.md; mock prompts/version2-iteration12-mock.html sample-only; append summary before push same commit; demo parity+deploy; Space parity by Brownie after build for shared items (Net Draw heading both); do not tag/release — owner Windows test, backup, then tag v2.0.0 closes v2. Security/login v3 untouched.

## Evidence (owner Dec 30, 2026)
App vs Space FI gap was stale app data/settings, fixed by Space CSV+settings import; app score 94.8, net $4,126,146, ARKB duplicate deleted, address fixed 485 W Bonaventure Ave, Mountain House, CA.

## Confirmed bugs
1. Drift YTD sign: Actual -8.8% vs Standard -8.6% displayed wrong sign/header, double parens. Fix signs everywhere, single parens negative, header matches panel. Test negative/positive.
2. Allocation chart tooltips $0/0.0pp. Fix real $ and pp values, rendered hover test.
3. Capacity/Expenses heading: simply "Net Draw" on BOTH app and Space, headings legible; gross column labeled clearly; reconcile $75,668 vs $75,667 rounding (one rounding rule, totals foot).

## Review defects
4. Missing Liquidity/Allocation explainers — add small-font logic like FI Score lines.
5. Define true cash in FI Score why text.
6. Terminology: STANDARD vs Standard vs Target one term; Medi-Cal casing consistent.
7. Setup buried in How This Works — surface Setup nav/section.
8. Sticky banner covering headings — offset scroll margin.
9. Explainer contrast — readable both themes, render check.
10. Stale Last backup label vs restore list — derive from actual backups.
11. Expenses hard-coded $1,000/person/mo text — live input value; chart gross vs net tooltip labeled; zero legend entries hidden.
12. Drift gap labels overlap — stagger/clamp rendered proof; no-interpolation line across gaps.
13. After-65 AGI $119,771 vs $63,000 threshold: label purpose (IRMAA/tax guardrail, not tax-free), warning state when above; threshold editable, his call keep/change value — do not change default.
14. Cash+gains cap derivation shown (cash + remaining cap math).
15. Price precision consistent; BTC quantity comma/format.
16. Wording full-time / till consistent.
17. Destructive buttons styled/warned consistently (Erase/Delete).
18. Account casing display preserved canonical.

## His-call, do not decide
- Tax PV app $54,566 vs Space $121,441 model diff — report cause in build summary, no model change without owner word.
- Dividends panel $7,173 vs tax input $6,744 — flag, no auto-sync.

## Acceptance
Owner data: drift signs correct, allocation tooltips real, Net Draw both surfaces, score/net unchanged 94.8/$4,126,146 quote timing aside. Suite green explicit skip only, rendered desktop+390px, demo deployed.

## 19. Duplicate inputs (owner Dec 30, 2026)
"Why do we have same input in two places?" Home address + home value editable in Setup (How) and Home value form (Holdings). One source of truth, one editable place, other display-only/removed. Audit all duplicated inputs (address, home value, SS monthly vs yearly, etc.) dedupe, list in build summary.

## 20. Dividend backup clarity (owner Dec 30, 2026)
Verified: fetched yields stored in prices_cache.json (backed up with prices); overrides+character in profile/settings (backed up); amounts computed, not stored. Backup explainer+banner must state this explicitly with counts. Dividends panel fetched-vs-override badge per ticker; blank yield unambiguous (? = unavailable, fetch on Refresh).

## 21. Only latest backup (owner Dec 30, 2026)
"We dont care for the older backups .. keep only last backup - this is not a version control system - less confusion is better." New backup prunes older .rpb, restore list shows one, no backward-compat for old formats. Audit other version-like lists same principle.

## Investigation history (full, Dec 30, 2026)
- App FI 89 vs Space 95.3 gap: root cause stale app data/settings, not model. Fixed by Space CSV+settings import; app score 94.8, net $4,126,146.
- ARKB duplicate lot deleted (TBIT canonical), address fixed 485 W Bonaventure Ave, Mountain House, CA.
- Backup backup-20261230-1120 taken before iteration.
- Owner decisions: drift sign + allocation tooltips real bugs fix; Net Draw heading app+Space; dedupe duplicate inputs; dividend backup verified in code (yields prices_cache, overrides settings, amounts computed) explainer+badge; keep only last backup, prune backup-*.rpb after new backup verifies.
- Open his-call: tax PV app $54,566 vs Space $121,441; dividends $7,173 vs tax input $6,744; $63K after-65 AGI threshold keep/change.
- Input tokens cheap, output expensive: this spec is deliberately complete to minimize iterations. Builder: read all, implement all numbered items in one pass, report concisely.

## Build Summary

### Confirmed Bugs & Review Defects Implemented (Items 1–21, App + Demo Parity)
1. **Drift YTD sign & formatting (`local_app.py`, `local_web/app.js`, `web_demo/static/app.js`):** Standardized `_fmt_drift_pp` / `fmtSignedDrift` / `demoFmtSignedDrift` to single parentheses for negatives (`(0.2pp)`, `($8,000)` — never double parens `((...))` or flipped sign) and `+` for positives. Overview Drift YTD card matches Drift panel verbatim with `.neg`/`.pos` coloring.
2. **Allocation chart tooltips (`local_web/app.js`, `web_demo/static/app.js`):** Fixed `renderAllocationChart` to read `r.actual` / `r.actual_fmt` and `r.deviation_pp` / `r.deviation_pp_fmt` (replacing nonexistent `r.value` / `r.diff_pp` that caused `$0 / 0.0pp`), labeled `vs STANDARD`, verified by Playwright rendered test.
3. **Net Draw heading & rounding reconciliation (`portfolio_calc.py`, `local_web/`, `main.py`, `web_demo/`):** Renamed Expenses column to `Net Draw` and added `Gross incl. tax` + `Net Draw` to Capacity on both app and demo (Space parity by Brownie). Unified row rounding in `expense_projection` and `capacity_projection` so every row and footer total foots to the exact dollar (`Gross − Other income == Net Draw`) without altering floating-point pool balances or FI score/net worth.
4. **Liquidity & Allocation explainers:** Added small-font `.panel-explainer` lines matching FI Score style in both app and demo.
5. **True cash definition in FI Score (`portfolio_calc.py`):** Cash flow `why` text explicitly defines true cash as `(bank + non-IRA CASH_USD only; equities/STRC excluded)`.
6. **Terminology & casing:** Standardized `STANDARD` across Allocation headers, legends, tooltips, and Drift controls/captions; consistent `Medi-Cal` casing.
7. **Setup surfaced (`local_web/index.html`, `local_web/app.js`):** Moved Setup out of How This Works into its own `<section id="setup" class="panel">` with a left-nav `#setup` link and updated empty/incomplete-setup links to `#setup`.
8. **Sticky banner scroll offset (`local_web/style.css`, `web_demo/static/style.css`):** Added `scroll-margin-top: 88px` (112px on mobile) on panels/sections so headings are never covered on anchor jump.
9. **Explainer contrast (`local_web/style.css`):** Raised `--muted` contrast in dark (`#b3bfce`) and light (`#374151`) themes for legible small-font explainers in both themes.
10. **Derived Last backup label (`local_app.py`):** `_derive_last_backup_label` derives `last_backup_time` directly from the actual `.rpb` file in the backup folder (shows `never` when empty, never stale `profile.json` text).
11. **Expenses live text, Gross/Net Draw tooltip, zero-legend hiding (`local_web/app.js`):** Replaced hard-coded `$1,000/person/mo` with live `medical_per_person_monthly` × `medical_persons`; tooltip explicitly shows `Gross expenses`, `Other income`, and `Net Draw`; legend hides zero-total series (e.g., Mortgage/Education when `$0`).
12. **Drift gap labels & no-interpolation:** Preserved faint dotted gap connectors only (zero solid interpolation across gaps) with staggered/clamped gap labels.
13. **After-65 AGI label & warning (`local_app.py`, `local_web/app.js`, `web_demo/static/app.js`):** Labeled `IRMAA / tax guardrail, not tax-free`, highlighted warning state when above threshold, kept `$63,000` default untouched and editable in Setup.
14. **Cash + remaining gains cap derivation:** Displayed explicit `(= True cash $X + remaining cap $Y)` derivation in MAGI on both app and demo.
15. **Price & BTC formatting:** Consistent price formatting and locale-comma formatting for BTC (up to 6 decimals) and shares (up to 4 decimals).
16. **Wording:** Standardized `full-time` (hyphenated) and `until` (replacing `till 65`) across `portfolio_calc.py`, app, and demo.
17. **Destructive buttons:** Consistent `.btn.danger` styling on Erase/Delete actions.
18. **Account casing:** Canonical account display casing preserved in Holdings, Liquidity, and Dividends.
19. **Duplicate inputs audit & deduplication (`local_web/index.html`, `local_web/app.js`):**
    - **Home address & Applied home value:** Removed duplicate editable `#form-home` from Holdings; **Setup (`#form-setup`)** is the single editable source of truth, and Holdings shows a read-only Home summary card linking to `#setup`.
    - **Social Security (`ss_owner_monthly`/`ss_spouse_monthly` vs `social_security_*_annual`):** Removed duplicate monthly SS inputs from Setup; **Expenses (`#form-exp-inputs`)** is the single editable source of truth (`$/yr`), and Setup shows a read-only summary linking to `#expenses`.
    - **Other current-year MAGI income:** Relabeled clearly in Setup as `Other current-year MAGI income ($/yr)` to distinguish it from multi-year projection inputs.
20. **Dividend backup clarity & badges (`local_app.py`, `local_web/index.html`, `local_web/app.js`):** Backup explainer & success banner explicitly state fetched dividend yield count (in `prices_cache.json` with prices), dividend override/character count (in `profile.json` settings), and that annual dollar amounts are computed, not stored. Dividends table shows `Fetched`, `Override`, `None`, or `? Fetch on Refresh` badge per ticker.
21. **Keep only latest `.rpb` backup (`local_app.py`, `local_web/index.html`):** `_backup_sets` lists `.rpb` files only (legacy multi-file folder sets removed). `run_encrypted_backup` decrypt-verifies the newly written `.rpb` before pruning all older `backup-*.rpb` files so only the latest backup remains.

### His-Call Items (Reported Cause Only — No Model Changes)
- **Tax PV app `$54,566` vs Space `$121,441`:** `portfolio_calc.fi_score` discounts `exp_proj["rows"][i]["tax"]` (the standalone Expense Projection tax gross-up, which models taxable LTCG + other income only and does not include ordinary-income tax on IRA draws / age-75+ RMDs). `capacity_projection` rows include IRA withdrawal & RMD taxes in `cap_proj["rows"][i]["tax"]`, which produces the higher Tax PV (`~$121K`) when discounted in Space. Left unchanged pending owner decision.
- **Dividends panel `$7,173` vs tax input `$6,744`:** Dividends panel computes live `shares × price × yield%` from taxable holdings (fetched Yahoo yields or overrides), whereas `tax_inputs.dividends_annual` (`$6,744`) is a manual flat projection input in `profile.json`. Intentionally independent (no auto-sync); flagged for owner's call.
- **After-65 AGI `$63,000` threshold:** Default `63000` preserved untouched; labeled as IRMAA / tax planning guardrail with warning state when exceeded, editable in Setup.

### Verification
- `node --check local_web/app.js` and `node --check web_demo/static/app.js`: **OK**.
- Full headless test suite (21 modules, including new `tests/test_version2_iter12.py` with Playwright desktop 1280px + mobile 390px rendered checks): **141 tests OK, 1 explicit skip** (`PyYAML` optional YAML-parse check in `test_release_and_readme.py`; zero silent skips).

