# Version 2 Iteration 11 Spec — Demo personas with pictures

Standing: save prompts/version2-iteration11-spec.md; persona images prompts/persona-32.webp persona-43.webp persona-58.webp (sample only, supplied); append summary before push same commit; demo deploy; do not tag/release; v3 untouched. Build after iteration10 addendum (one builder at a time).

## Personas (demo switcher top, avatar+name+age+verdict)
1. Age 32 Building — not FI. Salary/wages, mortgage large remaining, young kids college ahead, modest liquid, score target 30-50 At Risk/Building, horizon75.
2. Age 43 Near FI — mortgage mostly funded, college near, solid liquid, score 70-85 On Track, horizon75.
3. Age 58 FI Achieved — no mortgage, ample true cash, score 90+, horizon78.
Each: fictional holdings CSV + settings JSON in sample-data/persona-32|43|58/, uploadable into app reproducing demo; STANDARD allocation buckets present; deterministic sample prices.
Switcher changes all panels (Overview/FI Score/Expenses/Capacity/etc), avatar in switcher+Overview, URL param ?persona=32|43|58 shareable, default 43.
Tests: each persona score in band, horizon, weights100, upload round-trip, rendered switcher desktop+390px no overflow.
Live verify each persona URL + /api/sample?persona=.
