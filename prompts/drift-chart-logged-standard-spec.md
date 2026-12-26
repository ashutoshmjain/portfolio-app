# Drift chart: plot logged standard closes (no ruler)

## Standing instructions
1. Save this spec into the repo at `prompts/drift-chart-logged-standard-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Owner correction (2026-12-25)
"standard didnt move in a straight line! dont we log the 'standard'
performance just like actual ones?" — Yes: every drift-log row carries
`standard_total` beside `actual_total`. The local-web-UI spec's
"standard = baseline → today segment" threw away logged history.
Space fixed first (owner verified flow); this spec brings repo
surfaces to the same rule. Mock: `prompts/drift-chart-logged-standard-mock.html`
(Brownie-drawn, sample data).

## Fix requirements
1. **Standard line = logged `standard_total` per close**, dashed red,
   same dates as actual line. Legend explicitly labels
   "Actual (logged closes)" vs "Standard (logged closes, dashed)".
2. Baseline dot at Jan-1 (or Dec Y−1); both lines faint dotted
   connector across unlogged gap + derived "No closes logged …"
   caption. No solid interpolation (drift-chart-gap rule stands).
3. Straight baseline→today segment ONLY as fallback when no logged
   standard totals exist; label it as such in caption.
4. All surfaces: local web UI, Tkinter, web demo; FOR-MUSE.md updated.
   Series semantics in `portfolio_calc.drift_chart_series` — one
   source, renderers consume.

## Code sketch (deterministic core)
```python
def drift_chart_series(log_rows, year=None, today_standard_total=None,
                       today_date=None, baseline=None):
    rows = [r for r in log_rows if r["date"].startswith(str(year))]
    actual   = [(r["date"], r["actual_total"])   for r in rows]
    standard = [(r["date"], r["standard_total"]) for r in rows
                if r.get("standard_total")]
    return {
        "baseline": (baseline["date"], baseline["actual_total"])
                    if baseline else None,   # dot, never connected solid
        "actual": actual,                    # logged closes only
        "standard": standard,                # logged closes only
        "standard_source": "logged" if standard else "segment-fallback",
        "gap": (baseline["date"], rows[0]["date"])
               if baseline and rows and rows[0]["date"] > baseline["date"]
               else None,                    # dotted connector + caption
    }
```
Renderers: solid polyline per series over its own points; dotted
connector baseline→first point per series when gap; legend always.

## Acceptance
- Owner case: standard wiggles Oct 13–Dec 25 from logged totals,
  legend present, baseline dot, gap caption, drift unchanged.
- No-logged-standard case: segment fallback + caption says so.
- Full-year log: both lines continuous from January, no gap.
- Series tests for three cases; full suite green.
- Manual GUI check is the owner's step; builder stops after push.

## Out of scope
- Recomputing/backfilling historical standard totals.
- Drift computation or baseline rule changes.

---

## Build summary (2026-12-25)

### Implemented
1. **Logged standard closes in deterministic core (`portfolio_calc.py`):**
   - Updated `drift_chart_series(log_rows, year=None, today_standard_total=None, today_date=None, today_actual_total=None, baseline=None)`:
     - Plots `actual` over logged `actual_total` closes and `standard` over logged `standard_total` closes (real wiggles on the same dates, `standard_source = "logged"`).
     - Uses the straight baseline → today segment **only** as a fallback when no logged `standard_total` values exist (`standard_source = "segment-fallback"`), with an explicit `standard_caption` labelling it as a fallback.
     - Emits `baseline_point` (`{"date", "value"}`) as a distinct dot, and when an unlogged gap (`> 45` days) separates baseline from the first logged close, excludes baseline from both polylines and emits `gap = {"start_date", "end_date", "days", "note"}` with derived caption `"No closes logged <Mon D> – <Mon D>"` (e.g. `"No closes logged Jan 1 – Oct 13"`).
     - Full-year logs with closes from January emit both lines continuously from January with `gap = None` (and anchor `standard[0]` at `base_total` on `base_date`).
     - Drift-unknown logs emit logged actual closes only, `baseline_point = None`, `standard = []`, `standard_source = "none"`, `gap = None`.
   - Updated `make_drift_chart(...)` (Tkinter matplotlib chart): legend explicitly labels `"Actual (logged closes)"` vs `"Standard (logged closes, dashed)"` (or fallback label), renders the baseline dot, and draws faint dotted connectors (`linestyle=":"`, `alpha=0.5`) from the baseline dot to both series' first logged close across any unlogged gap.
2. **Local web UI & web demo (`local_web/index.html`, `local_web/style.css`, `local_web/app.js`, `web_demo/static/app.js`):**
   - Added explicit legend above the SVG (`━ Actual (logged closes)`, `┄ Standard (logged closes, dashed)` or fallback label, `● Jan-1 baseline (<date>)`).
   - Added faint dotted connectors (`stroke-dasharray="2 6"`, `opacity="0.5"`) from the baseline dot to the first Actual close and first logged Standard close across unlogged gaps, plus derived `"No closes logged …"` caption.
   - Standard renders as dashed red (`stroke-dasharray="7 5"`) over logged `standard_total` values; fallback caption replaces the default caption when `standard_source === "segment-fallback"`.
3. **Documentation (`FOR-MUSE.md`):**
   - Updated the Chart honesty section to document logged `standard_total` wiggles, explicit legend labels, baseline dot + faint dotted gap connectors, derived `"No closes logged …"` caption, and labelled fallback-only straight segment.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py local_app.py` — passed.
- `node --check web_demo/static/app.js && node --check local_web/app.js` — passed.
- `env -u DISPLAY python3 -m unittest tests/test_drift_chart_gap.py tests/test_local_web_ui.py tests/test_drift_baseline.py tests/test_cash_balance.py tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -q` — **60/60 passed** (including owner logged-standard wiggles + gap caption + baseline dot, no-logged-standard labelled fallback, full-year continuous log, drift-unknown, and all surface/doc checks).
- Manual GUI check is the owner's step; stopped after push (no deploy).
