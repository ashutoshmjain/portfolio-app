# Version 2 iteration 5 spec

Standing instructions:
- Save this spec at `prompts/version2-iteration5-spec.md`.
- Append the build summary to this spec BEFORE any commit or
  push, so the summary travels in the same commit as the code.
- Demo parity + deploy included in this pass.
- Do not tag or release. Owner tags v2.0.0 only after local
  equivalence passes and he says so.
- Security/login (Nostr sign-in) is version 3. Do not build.

Evidence (owner screenshots + agy probe, 2026-12-27 evening):
- Iteration 4 app (head e2699b5) liquid at 80 $5,441,812.
  Space, after STRC-sleeve fix same evening, $5,311,760.
  Remaining gap ~$130K is not STRC.
- Space builder traced gap to two app model choices:
  tax brackets indexed at 6% expense inflation, and RMD
  struck on grown IRA balance. Space uses editable 3% tax
  index and prior year-end RMD basis. Owner ruled: fix app.
- Drift gap labels still overlap top-right ("No closes
  logged Nov 2 - Dec 24" / "Dec 25 - Dec 27"). Probe root
  cause: placeGapLabel collision check 185px, labels are
  200-220px wide, row bump only 14px; sample data has at
  most one gap label, so no test ever rendered collision.
- Erase panel text wraps three lines ("Type / ERASE / to
  confirm" plus 176-char instruction). Probe root cause:
  copy never shortened; test checked CSS substring only,
  never rendered line count.
- Sample templates link dead in installed app (owner
  screenshot 2026-12-27 19:58 PT, Upload panel highlighted
  link, weekend close banner also visible).

## 1. Tax indexing separate from expense inflation

- New tax input `tax_index_pct`, default 3.0, editable in
  Expense/Capacity assumptions, persisted in profile,
  settings JSON round-trip (tax_inputs.tax_index_pct),
  sample-settings.json updated, samples still reproduce demo.
- Federal standard deduction, 0% LTCG threshold, federal
  brackets, California deduction and brackets all index at
  tax_index_pct per year from base year — never at expense
  inflation_pct. Expense buckets keep inflating at
  inflation_pct (owner 6%).
- Gains-vs-0%-band cap/headroom figures use same tax index.
- Monte Carlo (local_web/mc.js + web_demo/static/mc.js)
  uses same tax_index_pct; expense inflation randomness
  (inflation_sd_pct) does not leak into tax indexing.
- Backward compatible: old profile/settings without
  tax_index_pct default to 3.0, never blank other fields.

## 2. RMD on prior year-end IRA balance

- RMD for age 75+ = prior year-end Traditional IRA balance
  / Uniform Lifetime Table divisor for that age (IRS rule:
  Dec 31 prior-year balance). First RMD year uses IRA
  balance at end of age-74 year.
- Cap RMD at current IRA balance after growth (cannot
  distribute more than exists); excess over need+tax still
  reinvested in taxable; taxable-first order unchanged.
- Deterministic Capacity and Monte Carlo both. In MC each
  path carries its own prior year-end IRA balance.
- Label in Capacity/How: "RMD on prior year-end IRA
  balance (IRS basis)".

## 3. Drift gap labels never overlap — rendered proof

- Collision check uses measured label width (getBBox or
  text-length estimate >= actual), stagger rows with real
  padding (>=18px), clamp inside chart, never collide with
  baseline/today dots. App + demo.
- Shortening labels allowed ("No closes Nov 2 - Dec 24")
  if needed, dates must stay exact.
- Test: rendered multi-gap fixture (at least Jan-Oct,
  Nov-Dec, Dec trailing gaps like owner's) in Playwright,
  assert SVG text bounding boxes do not intersect, at
  desktop and 390px. Static substring tests do not count.

## 4. Erase panel one-line instruction — rendered proof

- Shorten copy: instruction one line at desktop capped
  column, e.g. "Type ERASE to confirm." Detail sentence
  max ~80 chars or split into its own short line by design,
  not by wrap accident.
- Test: rendered line count (getClientRects) for instruction
  == 1 at desktop width; no horizontal overflow at 390px.

## 5. External links open in system browser

- Owner screenshot 2026-12-27: sample templates link in
  Upload panel does nothing in installed Electron app.
  Href is correct exact GitHub URL; Electron navigation
  lock (127.0.0.1 only, window-open denied) swallows it.
- Fix: https links (sample-data, GitHub Releases, demo,
  repo) open via shell.openExternal in default browser;
  app window itself stays locked to local server. Same
  for any target=_blank https anchor, present and future
  (delegate, do not special-case one link).
- Test: Electron main-process unit/e2e asserting external
  https URL handed to openExternal and not navigated
  in-window; local 127.0.0.1 navigation still works.

## Acceptance

- Owner inputs: app liquid at 80 matches Space $5,311,760
  within quote-timing tolerance (same holdings/settings;
  STRC yield now rides in Space settings JSON).
- Equivalence still: Space CSV import 33 updated, 0
  inserted, totals unchanged; 2027 tax still $2,491.
- Unit tests: tax index 3% vs expense 6% divergence case;
  RMD prior-year-end case (known balance/divisor); old
  settings without tax_index_pct import clean.
- Full suite green, no silent skips (explicit PyYAML skip
  only, verified separately with disposable PyYAML).
- Demo deployed, live checks: /, /install, /health,
  /api/compute returns tax_index_pct and RMD basis label.

## Out of scope

- Security/login lock (version 3, Nostr sign-in).
- Auto-log close on refresh (owner question pending).
- ARM adjustment modeling, Roth conversions, signing/Store,
  macOS/Linux, Replace-all-lots upload mode.

---

## Build Summary

- **Tax indexing separate from expense inflation (`portfolio_calc.py`, `local_web/`, `main.py`, `web_demo/static/`, `sample-data/sample-settings.json`):**
  - Added `tax_index_pct` (default `3.0`) to `V2_TAX_DEFAULTS`, `v2_settings_from_profile`, settings JSON round-trip, `sample-data/sample-settings.json`, and editable UI input (`#tax-index`).
  - Federal standard deduction, 0% LTCG threshold, federal ordinary brackets, California standard deduction/brackets, and LTCG 0% headroom all index at `tax_index_pct` (never at expense `inflation_pct`), while expense buckets keep inflating at `inflation_pct`.
  - Monte Carlo (`local_web/mc.js` & `web_demo/static/mc.js`) uses `tax_index_pct` deterministically per year `t` so `inflation_sd_pct` randomness never leaks into tax indexing.
  - Old profiles/settings without `tax_index_pct` default cleanly to `3.0` without blanking existing fields; 2027 (`t=0`) tax stays identically `$2,491`.
- **RMD on prior year-end IRA balance (`portfolio_calc.py`, `local_web/mc.js`, `web_demo/static/mc.js`, `local_web/index.html`, `main.py`):**
  - Age 75+ RMD computed from prior year-end Traditional IRA balance divided by Uniform Lifetime Table divisor (capped at current IRA balance after growth), in both deterministic Capacity and per-path Monte Carlo.
  - Labeled `"RMD on prior year-end IRA balance (IRS basis)"` in Capacity, How This Works, and API payload (`capacity.rmd_basis`).
- **Drift gap labels never overlap — rendered proof (`local_web/app.js`, `web_demo/static/app.js`):**
  - Replaced fixed heuristic with a post-render measured SVG `getBBox()` layout pass (`layoutDemoDriftGapLabels` / inline pass in `renderDriftChart`), shortening `"No closes logged ..."` → `"No closes ..."` (exact dates preserved), clamping inside plot bounds, staggering rows by `>= 18px`, and avoiding baseline/today dots.
- **Erase panel one-line instruction — rendered proof (`local_web/index.html`, `local_web/style.css`):**
  - Shortened Erase copy to a one-line instruction (`#erase-instruction`: `"Type ERASE to confirm."`) and a 70-character detail line (`#erase-detail`).
- **External `https://` links open in system browser (`electron/external_links.js`, `electron/main.js`):**
  - Added `electron/external_links.js` and wired `electron/main.js` (`will-navigate` + `setWindowOpenHandler`) to open all external `https://` URLs via `shell.openExternal` while keeping the Electron window strictly locked to the `127.0.0.1` loopback server (non-https external schemes denied).
- **Verification:**
  - `py_compile` (`portfolio_calc.py`, `main.py`, `local_app.py`) and `node --check` (`local_web/app.js`, `local_web/mc.js`, `web_demo/static/app.js`, `web_demo/static/mc.js`, `electron/main.js`, `electron/external_links.js`) clean.
  - Full headless test suite (15 modules, including new `tests/test_version2_iter5.py`): **106 tests ran — 105 OK, 1 explicit skip** (`test_workflow_yaml_parse_with_pyyaml`, PyYAML not installed in base VM). Verified **4/4 OK** with disposable PyYAML.
  - Rendered Playwright assertions verified: multi-gap Drift chart (Jan–Oct, Nov–Dec, Dec trailing) has zero pairwise SVG `<text>` `getBBox()` intersections and zero dot collisions at desktop (1280×880) and mobile (390×844); Erase instruction has `getClientRects().length === 1` at desktop and zero overflow at 390px.
  - Electron external-link unit test verified `https://` URLs route to `openExternal` (never in-window) while local `127.0.0.1` navigation stays allowed.
  - No git tag or GitHub release created; v3 security/login not built.
