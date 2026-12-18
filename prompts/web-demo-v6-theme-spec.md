# Web demo v6 — light/dark theme selection

Status: OWNER-APPROVED 2026-12-18 — built and verified at 390px and
desktop in both themes. Build only; deploy waits for the owner's word.
Sample data only; `README.md`, `portfolio_app.py`, and
`portfolio_calc.py` untouched; desktop/mobile layout otherwise
unchanged.

## Items

1. **Theme selector (`Light` / `Dark` / `Auto`)** in the sidebar/top
   nav on `/` and `/install`. Default `Auto` = follow
   `prefers-color-scheme`. Manual choice persists in `localStorage`
   and overrides auto until `Auto` is reselected. No flash of wrong
   theme on load (inline pre-paint script).
2. **Dark & light palettes:** Dark theme = current look, unchanged.
   Light theme genuinely readable in sunlight: light shell/panels,
   dark text, same layout/tables, red negatives and accents legible on
   light, chart lines/labels/grid recolored for light, guide
   notes/quests/banners/status messages all themed.
3. **Mobile ergonomics:** Tap target `>= 44px` on mobile; selector
   usable in compact top nav at 390px.

## Verification requirements

- Headless render `/` and `/install` at 390px and desktop in both
  themes: zero horizontal overflow, text contrast sane, charts
  legible, selector persists across reload, `Auto` follows emulated
  `prefers-color-scheme` both ways.
- Run headless tests (`node --check web_demo/static/app.js`; `unittest`
  web demo + rebalance + refresh) and add tests for theme
  markup/default where testable.

## Guardrails

- Sample data only; no real figures or keys anywhere.
- `README.md`, `portfolio_app.py`, `portfolio_calc.py`, `plugins/`,
  `.gitignore`, `.gcloudignore`, and `web_demo/sample_data/*`
  untouched.
- Desktop and mobile layout otherwise unchanged.

## Build summary (2026-12-18)

**Scope built:** Items 1–3 (base commit `841188b`). Build only — no
deployment executed.

**Files modified / added:**

- `main.py` — Added an inline pre-paint `<script>` in `_render_shell`
  before `<link rel="stylesheet">` that reads
  `localStorage['portfolio_demo_theme']` (default `'auto'`), resolves
  `prefers-color-scheme: light` when `'auto'`, and sets `data-theme`
  and `data-theme-pref` on `<html>` before first paint (eliminating
  FOUC). Added `.brand-row` with `#theme-select` (`Auto` selected by
  default, `Light`, `Dark`) in `<aside class="sidebar">` so it appears
  on both `/` and `/install`. Replaced hardcoded hex colors on the 4
  chart legend swatches with CSS variables (`var(--target-bar)`,
  `var(--actual-bar)`, `var(--series-actual)`, `var(--series-standard)`).
- `web_demo/static/style.css` — Preserved the exact existing dark
  palette in `:root` (adding `color-scheme: dark` and helper vars
  `--row-border`, `--card-divider`, `--sticky-shadow`, `--btn-hover`,
  `--chart-bg`, `--chart-grid`, `--neg-text` to eliminate hardcoded
  hexes outside `:root`). Added `:root[data-theme="light"]` (and a
  no-JS `@media (prefers-color-scheme: light)` fallback on
  `:root:not([data-theme])`) with a crisp, sunlight-readable palette
  (`#f6f8fa` canvas, `#ffffff` panels, `#111827` text, `#475569`
  muted, `#b91c1c` negatives, `#0f56b3`/`#155a92` accents, themed
  banners/status/guide/chart tokens, `color-scheme: light`). Added
  `.sr-only`, `.brand-row`, `.theme-control`, and `.theme-select`
  styles: stacked under the brand on desktop, side-by-side in the
  compact top nav on mobile (`<= 700px`) with `min-height: 44px` and
  `font-size: 16px`.
- `web_demo/static/app.js` — Added the shared theme controller above
  the `#initial-state` guard (active on both `/` and `/install`):
  syncs `#theme-select` from `localStorage`, persists manual choices,
  and listens to `(prefers-color-scheme: light)` changes when set to
  `auto`. Replaced all hardcoded hex fills/strokes inside
  `renderAllocationSvg` and `renderDriftSvg` with CSS variables
  (`var(--chart-bg)`, `var(--chart-grid)`, `var(--text)`,
  `var(--text-muted)`, `var(--target-bar)`, `var(--actual-bar)`,
  `var(--series-actual)`, `var(--series-standard)`) so charts recolor
  instantly on theme switch.
- `tests/test_web_demo.py` — Added `TestV6ThemeSelector` (2 new tests,
  20 total): theme selector markup + `auto` default + pre-paint script
  preceding stylesheet on both `/` and `/install`; light theme CSS
  tokens and CSS-variable usage in SVG chart code.
- `prompts/web-demo-v6-theme-spec.md` — Created spec with this build
  summary.

**Verification (Python 3.12.16, `DISPLAY` unset, headless Chromium via Playwright):**

- `node --check web_demo/static/app.js`: **OK**.
- `env -u DISPLAY python3 -m unittest tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v`: **32/32 passed** (20 web demo, 9 rebalance account, 3 refresh progress).
- `tests/test_plugin_loader.py`: **4/6 passed** (1 failure + 1 error from `plugins/medical.py` importing `customtkinter` — unchanged baseline).
- `gcloud meta list-files-for-upload --quiet`: **8 files, 223,605 bytes** (~218 KiB uncompressed): `portfolio_calc.py` (98,063 B), `main.py` (59,141 B), `web_demo/static/app.js` (38,083 B), `web_demo/static/style.css` (25,741 B), `web_demo/sample_data/portfolio.csv` (1,001 B), `web_demo/sample_data/profile.json` (785 B), `web_demo/sample_data/drift_log.csv` (549 B), `web_demo/sample_data/prices_cache.json` (242 B).
- **Playwright `Auto` mode (`1280x800`):** starts `dark` under dark OS scheme and dynamically switches to `light` without reload; starts `light` under light OS scheme and dynamically switches to `dark` without reload.
- **Playwright persistence & override:** selecting `light` over dark OS saves `localStorage['portfolio_demo_theme'] = 'light'`, stays `light` across reload and on `/install`; selecting `dark` over light OS stays `dark` across reload; reselecting `auto` immediately resolves back to `light`.
- **WCAG contrast ratios (computed):**
  - *Light theme:* text/panel **17.74:1**, muted/panel **7.58:1**, neg/panel **6.47:1**, banner text/bg **6.84:1**, chart label/panel **7.58:1**, chart label/chart bg **7.24:1**.
  - *Dark theme (unchanged):* text/panel **12.09:1**, muted/panel **5.82:1**, neg/panel **4.06:1**, banner text/bg **8.74:1**, chart label/panel **5.82:1**, chart label/chart bg **6.38:1**.
- **Overflow & mobile `390x844`:** `overflowPx: 0` on `/` and `/install` at both `390x844` and `1280x800` in both `light` and `dark` themes; `#theme-select` measures **`148x44px`** (`right: 378px`, `fontSize: 16px`), `sidebarHeight: 266px`, `overviewH1Top: 380px`, `guidePanelHidden: true`, `0` page errors.
