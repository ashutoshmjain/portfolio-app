# Drift baseline must be Jan-1 — never first-available row

## Standing instructions
1. Save this spec into the repo at `prompts/drift-baseline-spec.md` at the
   start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so the
   summary travels in the same commit as the code.

## Evidence (owner's live incident, 2026-12-25)
- Windows app Overview: drift **(3.6pp)**, actual −9.6% vs standard −6.0%.
  Space same day: actual ahead of standard (~+0.7pp). Owner spotted the
  contradiction.
- Root cause in `year_baseline()` (portfolio_calc.py): baseline = first
  drift-log row dated ≥ Jan 1, assuming the log starts in January. The
  owner's log starts **Oct 13, 2026** ($4,618,711) — when logging began —
  so Oct 13 silently became the "Jan-1 baseline". Actual YTD measured
  from Oct 13; standard YTD measured from Jan-1 prices. Two start lines,
  one drift number: fiction.
- True Jan-1 baseline (owner's sheet/Space): liquid $3,595,000, home
  $931,000, total $4,526,000.

## Fix requirements
1. **Baseline rule:** the drift baseline for year Y is
   (a) the last log row of December Y−1, else
   (b) a log row dated within Jan 1–Jan 7 of Y, else
   (c) **none — drift unknown** ("--"), with a persistent, copyable
   notice naming the missing Jan-1 baseline. Never first-available row.
2. **Seed path:** user can enter/edit the Jan-1 baseline row (date,
   liquid, home) in the app (Inputs or Danger Zone — builder's call,
   document it); it writes a dated log row so backup/restore carries it.
   Seeding is data entry, never a hardcoded constant in code.
3. **Both legs same start line:** actual YTD and standard YTD must use
   the same baseline date; if baseline is a Dec Y−1 row, standard prices
   are that date's year-start prices (existing cache behavior — verify,
   don't assume). If either leg lacks its start, drift is unknown.
4. **Chart honesty:** Actual vs Standard chart standard line anchors at
   baseline total on the baseline date; no standard line before the
   first actual log row unless baseline row exists (then it starts
   there). Axis/labels unchanged otherwise.
5. **FOR-MUSE.md + README:** document the baseline rule (Jan-1 or
   unknown, seed path) so a Muse building a Space implements identical
   semantics. Separation of duties: deterministic code carries the rule.
6. **Web demo:** sample drift log starts at its Jan-1 row — verify demo
   drift unchanged; if demo shares `year_baseline`, same fix applies.

## Acceptance
- Incident test: log starting Oct 13 ($4,618,711), no Jan row → drift
  unknown + notice, NOT −3.6pp.
- Seeded test: Jan-1 row total $4,526,000, today $4,174,155 → actual
  −7.8%±price-date tolerance, standard from Jan-1 prices, drift =
  actual − standard (sign matches Space given same inputs).
- Dec-row test: last row Dec 30 Y−1 → used as baseline.
- Jan-8 row alone → unknown (outside Jan 1–7 window).
- Full suite green; new tests for the four cases above.
- Manual GUI check is the owner's step; builder stops after push.

## Out of scope
- Rewriting historical drift-log rows or backfilling Oct–Dec standard
  totals.
- Changing STANDARD weights or standard-leg formula.
- Space changes (Brownie fine-tunes after pull, per separation of duties).

---

## Build summary (2026-12-25)

### Implemented
1. **Strict calendar-year baseline rule (`portfolio_calc.py`):**
   - Updated `year_baseline(rows, year)` to pick (a) the last drift-log row of December `year - 1`, else (b) the earliest row dated within Jan 1–7 of `year`, else (c) `None` (drift unknown). Never falls back to an arbitrary mid-year first-available row.
   - Added `drift_baseline_notice(year, baseline, drift_start=None)` returning a persistent, copyable notice when the Jan-1 baseline row or year-start prices are missing.
2. **In-app Jan-1 seed path (`portfolio_calc.py`, `portfolio_app.py`):**
   - Added `seed_drift_baseline(path, date_str, liquid, home)` validating that the date is in December (prior year-end) or Jan 1–7 and upserting a dated row (`actual_total = standard_total = round(liquid + home)`) into `drift_log.csv` (carried by encrypted backup/restore; no hardcoded constants).
   - Added a **Drift baseline (Jan-1 seed)** section in **Danger Zone** (`build_data_danger` + `_save_drift_baseline`) with Date, Liquid, and Home inputs, current baseline readout, and persistent copyable feedback (`baseline_msg` + `status_var`).
3. **Both legs on the same start line (`portfolio_calc.py`, `portfolio_app.py`):**
   - Updated `compute(..., as_of=None)` so both `actual_ytd` and `standard_ytd` require a valid `drift_baseline` and year-start prices (`cached_year_start` for `year` — verified unchanged); if either leg lacks its start, `drift_pp`, `drift_dollar`, and `standard_total` are `None` (`"--"`).
   - Surfaced `d["baseline_notice"]` persistently (copyable `SelectableMsg`) on both **Overview** and **Diversification** whenever drift is unknown.
4. **Chart honesty (`portfolio_calc.py`, `portfolio_app.py`):**
   - Added pure helper `drift_chart_series(log_rows, year=None)` and updated `make_drift_chart(..., year=None)`: when a valid baseline exists, the Standard line starts on `baseline["date"]` anchored at `baseline["actual_total"]` (no standard line before the baseline row); when no valid baseline exists, the Standard line is omitted rather than plotted from a mid-year start. Axis/ticks/labels unchanged.
5. **Documentation (`FOR-MUSE.md`, `README.md`):**
   - Documented the Jan-1/Dec Y−1 baseline rule, unknown fallback with notice, Danger Zone seed path, same-start-line rule, and chart anchoring in `FOR-MUSE.md` and `README.md`.
6. **Web demo (`main.py`, `web_demo/sample_data/drift_log.csv`):**
   - Verified `web_demo/sample_data/drift_log.csv` starts at `2026-01-02` (inside Jan 1–7); demo shares `pc.year_baseline` and renders unchanged.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py` — passed.
- `node --check web_demo/static/app.js` — passed.
- `env -u DISPLAY python3 -m unittest tests/test_drift_baseline.py tests/test_cash_balance.py tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v` — **47/47 passed** (including 6 new tests in `tests/test_drift_baseline.py` covering the Oct-13 incident → unknown + notice, seeded Jan-1 `$4,526,000` case, Dec-30 Y−1 case, Jan-8-alone unknown, missing year-start prices, chart anchoring, sample drift log, and docs/app wiring).
- Manual GUI check is the owner's step; stopped after push without deploying.
