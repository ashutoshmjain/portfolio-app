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
