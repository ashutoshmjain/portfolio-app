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
