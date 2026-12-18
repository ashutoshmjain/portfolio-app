# Web demo v5 — mobile fix pass

Status: OWNER-APPROVED 2026-12-18 — built and verified at 390px.
Build only; deploy waits for the owner's word. Desktop layout and
behavior unchanged; all mobile changes scoped to `<= 700px` unless
noted. Sample data only; `README.md`, `portfolio_app.py`, and
`portfolio_calc.py` untouched.

## Items

1. **Compact top nav on mobile:** Sidebar collapses to a compact top
   nav on mobile: brand + wrapping nav links only. The Live guide
   quest panel must NOT sit above Overview — collapse it behind a
   "Live guide" toggle (closed by default on mobile, open state
   remembered in-session) or move it below Overview. Overview content
   must start within the first phone screen.
2. **No horizontal overflow at 390px** on `/` and `/install`: no
   page-level sideways scrolling anywhere.
3. **Allocation, Liquidity, and Holdings tables:** Fix overflow
   properly — first column sticky while swiping, or reflow to fit
   318px; row identity must never be lost. Same treatment for
   Holdings; Delete buttons reachable without hunting.
4. **Readable chart labels at 390px:** Drift and allocation chart
   axis labels at least ~10px effective (responsive label sizing or
   fewer ticks on small screens) — no ~5px text.
5. **Tap targets >= 44px & iOS anti-zoom on mobile:** Nav links,
   buttons (Refresh/Fetch/Reset/Apply/Add/Copy prompt),
   Delete/Dismiss, guide-note summaries; checkbox enlarged; inputs
   `font-size >= 16px` on mobile to stop iOS focus zoom.
6. **`/install` on mobile:** Windows command block wraps (no hidden
   `git clone` text behind internal scrolling); Copy prompt and
   GitHub buttons full-width stacked.
7. **Fold-in:** `DEMO_URL` in `main.py` →
   `https://retirement-portfolio.cloud.run/` (canonical custom URL;
   default `.run.app` stays active).

## Verification requirements

- Render `/` and `/install` at 390px width (headless browser or
  device emulation) and confirm: top nav compact, Overview in first
  screen, zero horizontal overflow, allocation/liquidity tables usable
  with row identity kept, chart labels legible, tap targets >= 44px,
  paste block names `retirement-portfolio.cloud.run`.
- Run headless tests (`node --check web_demo/static/app.js`; `unittest`
  web demo + rebalance + refresh) and add/extend tests for the mobile
  rules where testable.

## Guardrails

- Desktop layout and behavior unchanged; mobile styles scoped to
  `@media (max-width: 700px)`.
- Sample data only; no real figures or keys anywhere.
- `README.md`, `portfolio_app.py`, `portfolio_calc.py`, `plugins/`,
  `.gitignore`, `.gcloudignore`, and `web_demo/sample_data/*`
  untouched.

## Build summary (2026-12-18)

**Scope built:** Items 1–7 (base commit `3c6c0fd`). Build only — no
deployment executed.

**Files modified / added:**

- `main.py` — Updated `DEMO_URL` from the `.run.app` URL to
  `https://retirement-portfolio.cloud.run/` (propagating automatically
  to `MUSE_PASTE_PROMPT`, `/install`, and the final quest). Updated
  `#btn-reopen-guide` initial label to `Live guide (0 / 7)` with
  `aria-expanded="false"` and `aria-controls="guide-panel"`.
- `web_demo/static/app.js` — Added `MOBILE_MQ` (`(max-width: 700px)`)
  and `COMPACT_BUCKETS` helpers. On mobile (`<= 700px`), both
  Allocation and Drift SVGs render with a `330px` `viewBox` width
  (matching the ~340px container width for ~1:1 pixel scale), compact
  bucket labels (`BTC`, `Gold`, `Eq.`, `Cash`, `Home`), and fewer
  drift X-axis ticks (`Jan`, `Jul`, `Live`); desktop `680px` charts
  are unchanged. Added `cell-*` classes and `data-label` attributes to
  Holdings rows for mobile card reflow. Defaulted the Live guide panel
  to **closed** on mobile when `sessionStorage` has no saved state
  (remembering open/closed state in-session), synced `#btn-reopen-guide`
  text to `Live guide (X / 7)` with `aria-expanded`, and added a
  `MOBILE_MQ` change listener to re-render SVGs when crossing `700px`.
- `web_demo/static/style.css` — Appended a mobile-only
  `@media (max-width: 700px)` block (desktop untouched): compact top
  nav (hiding `.brand-sub` and `.sidebar-foot`), `overflow-x: clip`,
  tighter padding, sticky first column with opaque background/shadow
  on Allocation and Liquidity tables, CSS card reflow on `#sec-holdings`
  with Delete buttons placed top-right inside every card, `min-height:
  44px` tap targets on all interactive controls/summaries/quest links,
  `22x22px` checkbox, `font-size: 16px` inputs, wrapped `.cmd-pre`
  (`white-space: pre-wrap; word-break: break-word`), and full-width
  stacked `.paste-actions` buttons on `/install`.
- `tests/test_web_demo.py` — Added `TestV5MobileAndCanonicalUrl` (3
  new tests, 18 total): canonical `DEMO_URL` and no stale `.run.app`
  URL in `/` or `/install`, mobile CSS rule checks, and Live guide
  toggle attributes.
- `prompts/web-demo-v5-mobile-spec.md` — Created spec with this build
  summary.

**Verification (Python 3.12.16, `DISPLAY` unset, headless Chromium via Playwright):**

- `node --check web_demo/static/app.js`: **OK**.
- `env -u DISPLAY python3 -m unittest tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v`: **30/30 passed** (18 web demo, 9 rebalance account, 3 refresh progress).
- `tests/test_plugin_loader.py`: **4/6 passed** (1 failure + 1 error from `plugins/medical.py` importing `customtkinter` — unchanged baseline).
- `gcloud meta list-files-for-upload --quiet`: **8 files, 217,525 bytes** (~212 KiB uncompressed, well under the 1 MiB target and 250 MiB Starter cap): `portfolio_calc.py` (98,063 B), `main.py` (58,041 B), `web_demo/static/app.js` (36,269 B), `web_demo/static/style.css` (22,575 B), `web_demo/sample_data/portfolio.csv` (1,001 B), `web_demo/sample_data/profile.json` (785 B), `web_demo/sample_data/drift_log.csv` (549 B), `web_demo/sample_data/prices_cache.json` (242 B).
- **Playwright `390x844` mobile `/`:** `overflowPx: 0` (`scrollWidth: 390`), `sidebarHeight: 244px` (`.sidebar-foot` `display: none`), `overviewH1Top: 358px`, `firstCardTop: 628px` (Overview + cards in first screen), `guidePanelHidden: true`, `guideToggleText: "Live guide (0 / 7)"`, toggle opens on click and persists across reload (`sessionStorage`), 8/8 guide notes collapsed by default, SVG `viewBox` `330px -> 340px` (`minEffectiveSvgFontPx: 10.3px`, `maxEffectiveSvgFontPx: 11.3px`, 0 labels `< 9.5px`), `minInputFontPx: 16px` (0 below 16px), checkbox `22x22px`, Allocation/Liquidity first column `position: sticky` (stays pinned on `scrollLeft = 180`), Holdings 12/12 Delete buttons onscreen (`0` offscreen), **52/52** tap targets `>= 44x44px` (`0` issues), **9/9** quest tap targets `>= 44x44px` (`0` issues), `0` page errors.
- **Playwright `390x844` mobile `/install`:** `overflowPx: 0` (`scrollWidth: 390`), `.cmd-pre` wraps (`white-space: pre-wrap`, `scrollWidth: 338 == clientWidth: 338`, no internal overflow), `Copy prompt` (`340x44px`) and GitHub (`340x64px`) buttons full-width stacked, paste block contains `retirement-portfolio.cloud.run` and no `run.app`, **4/4** tap targets `>= 44x44px` (`0` issues).
- **Playwright `1280x800` desktop sanity:** `sidebarWidth: 256px`, `guidePanelOpen: true`, `allocViewBox: "0 0 680 235"`, `driftViewBox: "0 0 680 220"`, `overflowPx: 0`.
