# Drift chart: no invented slopes — gap where no closes logged

## Standing instructions
1. Save this spec into the repo at `prompts/drift-chart-gap-spec.md` at
   the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Evidence (owner screenshot, 2026-12-25, local web UI)
- Drift chart: blue Actual line rises in a straight slope Jan-1 →
  Oct 13 (first logged close), then falls; red Standard segment slopes
  down Jan-1 → today. Visually a huge divergence/crash that never
  happened. Numbers correct (drift −0.1pp); drawing is fiction.
- Root cause: chart series connects baseline point to first logged
  close with a solid segment, interpolating 9 months with zero data.

## Fix requirements
1. **Actual line only where closes exist:** polyline over logged drift
   rows only (plus today's point). Baseline rendered as a distinct
   dot/marker at its date/total, NOT connected by a solid line to the
   first logged close.
2. **Gap honesty:** between baseline date and first logged close, draw
   either nothing or a faint dotted connector with chart note
   "no closes logged Jan–Oct" (actual months derived from data).
   Builder's call, document it; solid interpolation is banned.
3. **Standard segment unchanged:** Jan-1 baseline → today's standard
   total, one segment, dashed, anchored at the baseline dot. Omitted
   when drift unknown (existing rule).
4. **All surfaces:** local web UI chart, Tkinter chart
   (`make_drift_chart`/`drift_chart_series`), web demo chart — same
   series semantics everywhere. FOR-MUSE.md documents the rule so the
   Space follows (Brownie fine-tunes Space after pull).
5. Axis, labels, Show-standard toggle, Log-today's-close unchanged.

## Acceptance
- Owner case: baseline Jan-1 $4,526,000, first close Oct 13 → actual
  line starts Oct 13, baseline dot at Jan-1, no solid Jan–Oct slope.
- Full-year log case: closes from January → continuous actual line,
  no gap rendering.
- Drift-unknown case: actual closes only, no standard, no baseline dot
  fiction.
- Series-level tests for the three cases; full suite green.
- Manual GUI check is the owner's step; builder stops after push.

## Out of scope
- Backfilling historical closes or standard totals.
- Changing drift computation, baseline rule, or STANDARD weights.

---

## Build summary (2026-12-25)

### Implemented
1. **Unified gap-honest chart series (`portfolio_calc.py`):**
   - Updated `drift_chart_series(log_rows, year=None, today_standard_total=None, today_date=None, today_actual_total=None)`:
     - Emits `baseline_point` (`{"date", "value"}`) whenever a valid calendar-year baseline exists (Dec Y−1 or Jan 1–7 Y), or `None` when drift is unknown.
     - Detects unlogged gaps (`> DRIFT_GAP_DAYS = 45` days between the baseline date and the first subsequent logged close): excludes the baseline row from the solid `actual_dates`/`actual` polyline (banning solid interpolation across the gap) and emits `gap = {"start_date", "end_date", "days", "note"}` with a derived-month label (e.g. `"no closes logged Jan–Oct"`).
     - Full-year logs with closes from January emit a continuous `actual` polyline with `gap = None`.
     - Drift-unknown logs emit logged closes only, `baseline_point = None`, `standard_dates = []`, `gap = None`.
     - Standard segment remains unchanged: one dashed segment from the baseline dot to today's standard total (omitted when drift is unknown).
   - Updated `make_drift_chart(...)` (Tkinter matplotlib surface) to plot `actual` over logged closes only, draw `baseline_point` as a distinct marker, draw Standard as a dashed line, and show the derived `gap["note"]` when a gap exists (with an empty gap — no solid interpolation).
2. **All surfaces aligned:**
   - **Local web UI (`local_app.py`, `local_web/app.js`):** passes `today_actual_total` to `pc.drift_chart_series`; `renderDriftChart` plots `actual_dates`/`actual` over logged closes only, draws `.baseline-dot` at `baseline_point`, leaves any gap empty with `.gap-note` (`"no closes logged ..."`), and keeps the 1-segment dashed Standard line.
   - **Tkinter (`portfolio_app.py`):** Overview and Diversification pass `today_standard_total`, `today_date`, and `today_actual_total` to `pc.make_drift_chart`.
   - **Web demo (`main.py`, `web_demo/static/app.js`):** `compute_view_payload` emits `drift_chart` via `pc.drift_chart_series`, and `renderDriftSvg` renders the same baseline dot, gap-honest actual polyline, gap note when present, and 1-segment dashed standard line (full-year sample log has `gap = None`).
3. **Documentation (`FOR-MUSE.md`):**
   - Documented the gap-honesty rule (no solid interpolation across unlogged gaps, baseline rendered as a distinct dot, derived-month `"no closes logged ..."` note, 1-segment dashed standard line) so the Space implements identical semantics.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py local_app.py` — passed.
- `node --check web_demo/static/app.js && node --check local_web/app.js` — passed.
- `env -u DISPLAY python3 -m unittest tests/test_drift_chart_gap.py tests/test_local_web_ui.py tests/test_drift_baseline.py tests/test_cash_balance.py tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -q` — **59/59 passed** (4 new tests in `tests/test_drift_chart_gap.py` covering the owner Jan-1→Oct-13 gap case, full-year log case, drift-unknown case, and surface/doc parity).
- Manual GUI check is the owner's step; stopped after push (no deploy).
