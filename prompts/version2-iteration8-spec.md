# Version 2 Iteration 8 Spec — Travel category, MAGI section, label parity, quote-refresh resilience

Standing instructions: save at `prompts/version2-iteration8-spec.md`; append build summary BEFORE commit/push, same commit; demo parity + deploy; Space parity by Brownie after build; do not tag/release; security/login v3 do not build.

## Evidence (owner Dec 29, 2026)
- Overview headline circled: should read "Net worth"; left-pane "Overview" fine.
- Finer-details review: label drift app/Space/demo, no data defect.
- New Travel expense category $10,000 default, inflates; Living default $50,000; total $60,000 unchanged.
- Drop Rough Cut; keep MAGI detailed section below Drift in left panel; Overview headroom card stays as snapshot.
- App Refresh quotes: "Failed to fetch" banner Dec 29 (screenshot), quotes stuck Dec 28 18:43. Iteration 7 added sequential per-ticker Yahoo yield fetch inside refresh.

## 1. Travel expense category
- Sixth bucket: Living, Travel, Education, Medical, Property tax, Mortgage (+ Tax line).
- Defaults: Living $50,000/yr, Travel $10,000/yr, both inflate at expense inflation.
- Migration: stored living $60,000 with no travel field → Living $50,000 + Travel $10,000 (split, total unchanged, persistent notice). Other stored living values: keep living, Travel default $10,000 only for fresh/sample; never silently change totals for non-60K stored data — if living != 60000 and no travel field, travel $0 with notice to set it. Sample data Living 50K + Travel 10K.
- Chart stack + legend, table column, edit form field, settings JSON `travel_annual`, old settings import clean, Capacity/MC unchanged totals for owner data (2027 net $75,668).

## 2. Drop Rough Cut, MAGI section below Drift
- Remove Rough Cut nav + panel (capacity rows gone; Capacity panel is the detailed view).
- New nav order: Overview, Expenses, Capacity, Liquidity, Holdings, Dividends, Allocation, Drift, MAGI, Upload, Backup, How This Works.
- MAGI panel: Gains Headroom & MAGI detail (headroom, annual cap, realized YTD, MAGI vs ceiling, status, after-65 AGI line labeled with purpose or removed if unexplained), Medi-Cal opportunistic note.
- Overview Gains headroom card stays, qualified label "Medi-Cal gains headroom", "of the $5,092 cap (Medi-Cal)".
- Guide/How updated: no Rough Cut references; MAGI section described.

## 3. Label parity (app + demo; Space mirrored by Brownie)
- Headline "Net worth — $X"; nav Overview unchanged; delete duplicated Liquid·Home right-note.
- Never bare "Gains headroom": Medi-Cal vs 0% federal qualified everywhere.
- Nav = panel titles: Expenses panel "Expenses" (subtitle Expense Projection allowed), Capacity, Liquidity, Holdings, Dividends, Allocation, Drift, MAGI.
- Casing: Medi-Cal; Tax (drop "(guess)" or keep both surfaces same — pick "Tax"); Drift signed pp (+0.0pp); Liquid one term.
- Chart y-ticks round ($100K/$200K/$300K), age-65 marker labeled.
- "Realizable now" renamed plainly in MAGI panel (e.g. "Cash + remaining gains cap").

## 4. Quote-refresh resilience
- Diagnose "Failed to fetch": refresh must never die silently. Yield fetch must not block/fail quote refresh: parallel or capped total budget (e.g. 10s), per-ticker timeout ≤3s, failures keep last-known yields.
- Progress on Refresh button (existing long-task rule: live %, async, status reattachable) or at minimum busy state + persistent result message with counts/errors, never bare "Failed to fetch" — message names cause (engine unreachable / Yahoo timeout / partial).
- Test: simulated yield endpoint hang/failure → quotes still refresh, message reports yields kept last-known; simulated quote failure → last-known prices, clear message.

## Acceptance
- Owner data: 2027 Living $50,000 + Travel $10,000, net $75,668 unchanged; Capacity unchanged modulo quotes.
- No Rough Cut anywhere (nav/panel/Guide/demo); MAGI below Drift; Overview headroom card present.
- Headline Net worth; label sweep verified rendered desktop + 390px.
- Refresh quotes succeeds with yields populated or clear partial message; hang simulation test green.
- Suite green, explicit PyYAML skip only; demo deployed live checks.

## Out of scope
Security/login v3, auto-log close, ARM, Roth conversions, signing/Store, macOS/Linux.

## 5. FI Score (gamification, owner Dec 29, 2026)
Mock: prompts/fi-score-mock.html (sample figures only).
- Overview: score summary below top four cards — big score /100, verdict, Monte Carlo success badge (confidence only, not in score), link to FI Score panel.
- Separate FI Score panel (nav after Overview) detailing each category: weight, points granted, bar, one-line why (funded fraction / paid fraction / drift pp / years liquidity / income coverage).
- 10 weighted items total 100, ordered: Living & groceries 20, Medical 15, Mortgage 15, Education 10, Liquidity 10, Allocation/drift 10, Cash flow 5, Tax 5, Property tax 5, Travel 5.
- Provisioned buckets: funded fraction of lifetime bucket cost (Expense Projection cumulative, discounted consistently — document formula in Guide) × weight, capped at weight; no need (education none, no mortgage) = full weight.
- Mortgage: paid fraction × 15 (70K/100K paid = 10.5); inputs original balance + current balance, default no mortgage = 15.
- Liquidity: years of net expenses in Available-now pool, 5+ years = 10, linear below.
- Allocation/drift: exactly STANDARD performance (drift 0pp) = 5/10; above standard 6–10 scaled by pp ahead (cap +5pp = 10); below standard under 5 scaled by pp behind (floor 0 at −5pp).
- Cash flow: (dividends MAGI-countable + pension + SS when applicable) / (living+travel) × 5 capped.
- Verdict bands: 90+ FI Achieved, 75+ On Track, 60+ Building, below At Risk.
- Deterministic, formula in Guide with worked mean example (~60.5 average household). Demo sample score populated. Space parity by Brownie.

## Build Summary (Dec 29, 2026)

### Implemented
1. **Travel expense category (`portfolio_calc.py`, `local_web/mc.js`, `web_demo/static/mc.js`, `local_web/`, `main.py`, `web_demo/static/app.js`, `sample-data/sample-settings.json`, `web_demo/sample_data/profile.json`):**
   - Added sixth bucket (`Travel`, default `$10,000/yr`) alongside `Living` (default `$50,000/yr`), both inflating at `inflation_pct`.
   - Implemented non-destructive migration in `v2_settings_from_profile`: stored `living == 60000` with no `travel_annual` splits to `Living $50,000 + Travel $10,000` (totals unchanged, persistent notice); stored `living != 60000` with no `travel_annual` keeps stored living and sets `Travel $0` with persistent notice; fresh/sample defaults to `$50,000 + $10,000`.
   - Added Travel bar/legend/tooltip, table column, edit form input (`#exp-travel`), `travel_annual` settings JSON round-trip, and `travelBase` in client-side Monte Carlo (`mc.js`).
2. **Drop Rough Cut, MAGI panel below Drift (`local_web/`, `main.py`, `web_demo/static/app.js`):**
   - Removed Rough Cut nav link, panel, and Guide/How references across local app and web demo.
   - New 13-panel order: `Overview`, `FI Score`, `Expenses`, `Capacity`, `Liquidity`, `Holdings`, `Dividends`, `Allocation`, `Drift`, `MAGI`, `Upload`, `Backup`, `How This Works`.
   - Added dedicated `MAGI` panel below `Drift` showing `Medi-Cal gains headroom`, `Annual gains cap (Medi-Cal)`, `Realized gains YTD`, `Cash + remaining gains cap`, `MAGI vs ceiling`, `MAGI status`, and `After-65 AGI vs threshold (IRMAA / tax planning guardrail)` plus Medi-Cal opportunistic note. Overview `Medi-Cal gains headroom` snapshot card stays.
3. **Label parity (app + demo):**
   - Overview headline updated to `Net worth — $X` (duplicated `Liquid · Home` right-note removed); left nav remains `Overview`.
   - Qualified `Medi-Cal gains headroom` everywhere; renamed `Tax (guess)` → `Tax`; aligned nav and panel titles; signed `Drift YTD` (`+0.0pp`); round chart y-ticks (`niceChartAxis` / `demoNiceAxis`) and labeled `Age 65` vertical marker.
4. **Quote-refresh resilience (`local_app.py`, `local_web/app.js`):**
   - Parallelized quote and trailing-yield fetches via `ThreadPoolExecutor` with per-ticker timeout (`2.5s`) and capped total yield budget (`8.0s`, configurable for tests) so slow/hung Yahoo dividend endpoints never block or fail quote refresh. Fixed `pc.YAHOO` symbol lookup in `_fetch_yahoo_trailing_yield`.
   - Yield failures/timeouts preserve last-known yields and report a clear partial message (`kept last-known yields`); quote failures preserve last-known prices with a clear error cause. Client `runRefreshQuotes` shows busy state, 25s abort timeout, and clear error cause (never bare `"Failed to fetch"`).
5. **FI Score (`portfolio_calc.py::fi_score`, `local_app.py`, `local_web/`, `main.py`, `web_demo/`):**
   - Added deterministic 10-item FI Score (total 100) in exact order: `Living & groceries` (20), `Medical` (15), `Mortgage` (15, paid fraction via `mortgage_original_balance` + `mortgage_balance`, default no mortgage = 15), `Education` (10), `Liquidity` (10, 5+ yrs Available-now = 10), `Allocation / drift` (10, 0pp = 5, +5pp = 10, -5pp = 0), `Cash flow` (5), `Tax` (5), `Property tax` (5), `Travel` (5). Verdict bands: `90+ FI Achieved`, `75+ On Track`, `60+ Building`, `<60 At Risk`.
   - Added Overview FI Score summary below top 4 cards with big score `/100`, verdict, Monte Carlo success confidence badge (not in score), and link to the `FI Score` detail panel. Documented formula + worked mean example (`~60.5` average household) in How This Works.

### Verification
- Syntax checks: `py_compile` (`portfolio_calc.py`, `local_app.py`, `main.py`) and `node --check` (`local_web/app.js`, `local_web/mc.js`, `web_demo/static/app.js`, `web_demo/static/mc.js`) clean.
- Full headless suite (18 modules, including `tests/test_version2_iter8.py` with Travel migration, quote/yield hang resilience, FI Score formulas, and Playwright desktop 1280px + mobile 390px rendering for both local app and demo): **124 tests ran — OK (1 explicit PyYAML skip in `test_release_and_readme.py`; zero silent skips)**.
- Demo deployed to Cloud Run Starter Tier (`https://retirement-portfolio.cloud.run/`, 9-file `.gcloudignore` fence) and verified live.

