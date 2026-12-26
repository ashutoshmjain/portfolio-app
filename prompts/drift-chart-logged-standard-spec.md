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
