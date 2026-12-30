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

## Build Summary

- **Three demo personas & sample datasets (`sample-data/persona-{32,43,58}/` + `web_demo/sample_data/persona-{32,43,58}/`):**
  - **Age 32 — Maya Chen (`Building`):** Salary \$115K/yr, \$420K mortgage (6.5%, 30yr), 2 young kids (`2022`, `2024`), \$229K liquid / \$540K home (\$769K TNW), all 5 STANDARD buckets present, rolling horizon **75**, FI Score **38.8 (`At Risk`)** (target band 30–50). Cartoon SVG avatar: **backpack + laptop**.
  - **Age 43 — Jordan Rivera (`Near FI`, default):** Wages \$90K/yr through 2036, \$120K remaining mortgage of \$360K, 2 kids approaching college (`2012`, `2015`), \$3.301M liquid / \$650K home (\$3.951M TNW), all 5 STANDARD buckets present (incl. STRC + ample true cash), rolling horizon **75**, FI Score **78.8 (`On Track`)** (target band 70–85). Cartoon SVG avatar: **house + family**.
  - **Age 58 — Alex Patel (`FI Achieved`):** Mortgage-free, no college remaining, \$18K pension + SS, \$4.31M liquid / \$900K home (\$5.21M TNW), all 5 STANDARD buckets present (incl. STRC + \$200K true cash), rolling horizon **78** (`max(75, 58 + 20)`), FI Score **93.5 (`FI Achieved`)** (target band 90+). Cartoon SVG avatar: **garden + coffee + dog**.
  - Deterministic sample prices (`web_demo/sample_data/prices_cache.json` updated with `"STRC": 100.0`). Each persona's `sample-data/persona-{32,43,58}/{holdings.csv,settings.json}` uploads cleanly into `local_app.LocalStore` reproducing the demo dashboard's TNW, liquid, home, horizon, and expenses.
- **Switcher & shareable `?persona=32|43|58` (`main.py`, `web_demo/static/app.js`, `web_demo/static/style.css`):**
  - Top `#persona-switcher` bar with cartoon SVG avatars, name, age, stage, and real computed FI Score/verdict pills; active persona avatar also shown in Overview (`#ov-persona-avatar`).
  - `?persona=32|43|58` (default `43`) supported on `/`, `/demo`, `/api/sample`, `/api/export.csv`, `/api/export-settings.json`, and `POST /api/compute` (`persona` field).
  - Client-side switching fetches `/api/sample?persona=<id>`, updates all panels + Overview avatar + export links, and syncs `?persona=<id>` via `history.replaceState` with zero horizontal overflow at 1280px desktop and 390px mobile.
- **Verification:**
  - `node --check web_demo/static/app.js`: OK.
  - Full headless test suite (20 modules, including new `tests/test_version2_iter11.py` with Playwright desktop + 390px switcher checks): **135 tests OK, 1 explicit skip** (`PyYAML` optional YAML-parse check in `test_release_and_readme.py`; zero silent skips).

