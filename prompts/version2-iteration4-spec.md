# Version 2 iteration 4 spec

Standing: save at prompts/version2-iteration4-spec.md; append
build summary before commit/push. Demo parity + deploy.
Do not tag/release.

Evidence: owner screenshots 2026-12-27 (app equivalence
33/0 passed; demo How duplication). Space mortgage built
first; Space How restructured first.

1. Mortgage fifth expense category (Space parity): balance,
   rate %, term options 30/20/15/10 fixed with live monthly
   P&I preview, ARM note 5/7/10 adjusts not modeled,
   amortization, payoff year, total interest, payment fixed
   nominal never inflated, Capacity net worth nets remaining
   balance, MC included, settings JSON round-trip, default
   $0 figures unchanged. Sample persona may carry a mortgage
   so demo shows it; samples reproduce demo.
2. STRC yield in Cash bucket (Space parity): editable 10%
   ROC yield on STRC portion, idle cash at cash rate,
   effective cash growth labeled. Acceptance capacity
   matches Space $5,274,714 at owner inputs.
3. Status messages: persistent, copyable, visible wherever
   user is (sticky banner until dismissed), never hidden
   at top after nav click. App + demo.
4. Sample templates link exact GitHub folder URL:
   https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data
   Verify live, no broken relative link. App + demo + README.
5. How This Works parity: app gains Space's full guide text.
   Demo: ONE How section (remove duplicate / Live guide
   quests — owner: pretty useless), subheadings Install
   (GitHub Release), Guide (full text), Opinionated
   framework: standardized allocation hunting most
   diversified; no bonds, bonds are dead; major expense
   brackets; sweat the IRA to 75; taxable-first; 0% LTCG
   band; Medi-Cal opportunistic.
6. Drift gap labels never overlap (stagger/clamp).
7. Erase panel text wraps cleanly, one line instruction.

Acceptance: equivalence still 33/0; capacity/MC match Space
at same inputs/seed; mortgage test $400K 6.5% 30yr =
$2,528.27/mo payoff 2056; links verified live; suite green
no silent skips; demo deployed.
Out of scope: ARM adjustment modeling, Roth conversions,
signing/Store, macOS/Linux, security/login lock (Nostr
sign-in design parked for version 3, owner 2026-12-27).

---

## Build Summary

- **Mortgage fifth expense category (`portfolio_calc.py`, `local_web/`, `main.py`, `web_demo/static/`):**
  - Added `mortgage_amortization(balance, rate_pct, term_years, start_year)` and `mortgage_balance`, `mortgage_rate_pct`, `mortgage_term_years`, `mortgage_start_year` defaults & settings JSON round-trip in `portfolio_calc.py`.
  - Fixed nominal P&I (never inflated), 30/20/15/10 fixed options with live monthly P&I preview, ARM note (`5/7/10` adjusts not modeled), payoff year, total interest, Capacity net worth nets remaining balance (`liquid + home - mortgage_balance`), Monte Carlo (`local_web/mc.js` & `web_demo/static/mc.js`) includes fixed nominal mortgage payments, and default `$0` leaves existing figures unchanged.
  - Acceptance verified: `$400,000`, `6.5%`, `30yr`, start `2027` → `$2,528.27/mo`, payoff `2056`, total interest `$510,178`.
- **STRC yield in Cash bucket (`portfolio_calc.py`, `local_web/`, `main.py`, `web_demo/static/`):**
  - Added editable `strc_yield_pct` (default `10%` ROC) on STRC portion of Cash bucket with idle cash at cash rate (`0%`); effective cash growth (`strc_share * strc_yield + (1 - strc_share) * cash_rate`) labeled and applied in Capacity & Monte Carlo.
- **Sticky copyable status messages (`local_web/style.css`, `web_demo/static/style.css`):**
  - Made `#message-banner.banner` and `.status-stack` `position: sticky; top: 10px; z-index: 50` so copyable status banners stay visible wherever the user is scrolled until dismissed.
- **Exact GitHub sample-data URL (`local_web/index.html`, `main.py`, `README.md`):**
  - Wired `https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data` (verified HTTP 200 live).
- **How This Works parity & Demo Live guide removal (`local_web/index.html`, `main.py`):**
  - Unified **How This Works** with **Install**, **Guide**, and **Opinionated framework** (standardized allocation hunting most diversified, no bonds — bonds are dead, major expense brackets, sweat the IRA to 75, taxable-first, 0% LTCG band, Medi-Cal opportunistic) in both local app and public demo; removed duplicate Live guide quests (`#guide-panel`, `#btn-reopen-guide`, `#quest-list`) from the demo.
- **Drift gap labels & Erase wrap (`local_web/app.js`, `web_demo/static/app.js`, `local_web/style.css`, `local_web/index.html`):**
  - Staggered and clamped Drift gap labels (`placeGapLabel`) so labels never overlap; wrapped Erase panel text cleanly with `.erase-note` (`overflow-wrap: anywhere`).
- **Verification:**
  - `py_compile` (`portfolio_calc.py`, `main.py`) and `node --check` (`local_web/app.js`, `local_web/mc.js`, `web_demo/static/app.js`, `web_demo/static/mc.js`) clean.
  - Headless test suite (14 modules, including new `tests/test_version2_iter4.py`): **100 tests ran — 99 OK, 1 explicit skip** (`test_workflow_yaml_parse_with_pyyaml`, PyYAML not installed in base VM). Verified **4/4 OK** in `tests/test_release_and_readme.py` with disposable PyYAML.
  - Desktop/split-screen/390px mobile Playwright tests pass with zero horizontal overflow.
  - No security/login lock built (v3, out of scope); no git tag or GitHub release created.
