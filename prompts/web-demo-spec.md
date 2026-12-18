# Web demo + install page — live demo for the repo (Antigravity Starter)

Status: BUILT + DEPLOYED 2026-12-17 — fixed-scope "dumb demo"
(sample views only). Items 1-6 built by Antigravity remote
(13811d2, code review PASS, tests 23/23); deployed to Antigravity
Starter on the owner's word, live at
https://portfolio-demo-91672859639.us-east1.run.app/ (demo +
install pages verified live). Item 7 README "Live demo" link added
2026-12-17. Posted as a named spec ahead of the pending merged
Prompt 15+16, by owner direction.

## Why

Two goals, one artifact:

1. Test a web deployment through Antigravity free apps (no-cost
   Starter tier) with a low-stakes app.
2. Create a live demo for the portfolio-app GitHub repo, linked from
   the README: a visitor sees the app working on sample data, then
   installs the real Windows app if they want it.

Sequence (owner, 2026-12-17): flush the deploy pipe first with a
fixed demo, look at it live, link it in the README — and only if
that is promising, choose the direction: continue Windows app
development, or pivot to web. Interactivity is a later iteration,
decided after that direction call, not part of v1.

The desktop app and the owner's real data are not part of this. The
web demo is a separate program that shares only the computation core.

## Separation guarantees (non-negotiable)

- The web program imports `portfolio_calc` only. It must not import
  `portfolio_app` (desktop GUI) or `plugins/medical` (imports
  customtkinter at top level).
- Sample data only: John Doe lots/profile/prices bundled with the
  demo. No real portfolio data, no API keys, no credentials anywhere
  in the web code, the sample data, or the deployment artifact.
- No persistence: no disk writes, no database, no accounts, no upload
  endpoint. Nothing a visitor does is stored.
- No outbound price fetching (no yfinance/RentCast): sample prices
  are static and bundled.
- Deployment artifact is fenced by `.gcloudignore` (below) so
  `prompts/`, `tests/`, the desktop GUI, and plugins never ship.

## Items

### Item 1 — Stdlib web front end

- New `main.py` at repo root: Python stdlib only (`http.server`),
  imports `portfolio_calc`, binds `$PORT` (default 8080), serves the
  demo page and the install page. No new third-party dependencies;
  the web path must not import customtkinter, matplotlib, yfinance,
  or cryptography (directly or transitively at startup).
- Target artifact size < 1 MiB; hard ceiling is the Starter 250 MiB
  compressed cap.

### Item 2 — Bundled sample data

- Bundle the John Doe sample (lots, profile, static prices) with the
  demo, sourced from the existing sample-data set. Before bundling,
  verify it contains no real figures and no keys (rentcast key
  empty/absent).
- Sample data loads in memory at startup; nothing is read from or
  written to disk at request time.

### Item 3 — Demo views (computed, fixed)

Render from `portfolio_calc` on the sample data:

- Overview: liquid total, net worth (with sample home value),
  allocation vs the STANDARD buckets, drift.
- Spending capacity and gains headroom from the sample profile.
- Liquidity by bank/account.

Fixed sample views only in v1 — no visitor-adjustable inputs. The
point of v1 is to prove the deploy pipe end to end and see the demo
live; interactivity is a possible later iteration, decided only
after the owner evaluates the live demo and chooses the direction
(Windows app development vs pivot to web).

Charts, if any, are client-side HTML/SVG/CSS — no matplotlib.

### Item 4 — Install page

- Plain Windows install walkthrough: clone the repo, install
  Python, `pip install -r requirements.txt`, run
  `portfolio_app.py`, replace the sample data files with your own
  (template provided in the repo/app).
- State the principle plainly: open source, local-first, your data
  never leaves your machine, no account, no telemetry.
- Link to the GitHub repo.

### Item 5 — Deployment fence (build-time; deploy is separate)

- Add `.gcloudignore` excluding `.git/`, `prompts/`, `tests/`,
  `portfolio_app.py`, `plugins/`, `.venv/`, `__pycache__/`, `*.pyc`,
  `.env*`. The shipped artifact is `main.py`, `portfolio_calc.py`,
  the static page assets, and the bundled sample data — nothing
  else.
- Starter constraints honored: no Dockerfile, no system binaries,
  scale-to-zero friendly (stateless), single region.
- Deploying to Antigravity Starter is NOT part of this build. It
  happens only on the owner's explicit word, after build review.

### Item 6 — Tests

- Headless tests for the web module: sample-data compute paths
  return the expected figures; `$PORT` binding honored; the web
  module imports no forbidden package (customtkinter, matplotlib,
  yfinance, cryptography); bundled sample data contains no keys and
  no real-account identifiers.
- Existing `portfolio_calc` tests stay green; desktop app behavior
  unchanged (web code is additive only).

### Item 7 — README live-demo link (post-deploy follow-up)

- After a deploy URL exists (separate owner-approved step), add a
  "Live demo" link near the top of README.md in a follow-up commit.
  Not part of this build; no placeholder URL.
- The direction decision (continue Windows app development vs pivot
  to web) is made by the owner after seeing the live demo linked
  from the README. Nothing in this spec prejudges it.

## Guardrails

- Desktop app (`portfolio_app.py`), plugin framework, and
  `portfolio_calc` computation behavior are unchanged. The web demo
  is additive: new files plus `.gcloudignore`; no edits to existing
  computation paths.
- No real data, keys, or credentials in code, sample data, tests,
  or the deployment artifact — ever. If a figure looks real, stop
  and ask.
- Manual GUI launch-check of the desktop app remains the owner's
  step; the builder does not launch or GUI-test it.
- Build summary appended to this spec before any commit/push, per
  standing prompt-file practice.

## Notes

- Posted as `prompts/web-demo-spec.md` (named spec) ahead of the
  pending merged Prompt 15+16, by owner direction 2026-12-17. The
  15+16 work remains pending behind this pivot.

## Build summary (2026-12-17)

**Scope built:** Items 1–6 (base commit `71dbba6`). Item 7 (README live-demo link) is intentionally skipped pending deploy. No deployment was run.

**Files added (additive only; `portfolio_app.py`, `portfolio_calc.py`, `plugins/`, `requirements.txt`, `README.md`, and existing tests are untouched):**

- `main.py` — Stdlib-only HTTP server (`http.server.ThreadingHTTPServer`) importing `portfolio_calc` only. Loads bundled sample data once at startup, pre-renders HTML/CSS bytes into memory (zero disk I/O at request time), binds `$PORT` (default `8080`), serves `GET`/`HEAD` for `/`, `/demo`, `/install`, `/static/style.css`, and `/healthz`, returns `404` on unknown routes and `405` on `POST`/`PUT`/`PATCH`/`DELETE`.
- `web_demo/sample_data/` — Synthetic **John Doe** dataset (`portfolio.csv`, `profile.json`, `prices_cache.json`, `drift_log.csv`) with round fictional figures, fictional institutions (`Harbor Brokerage`, `Summit Trust`, `Oakridge Bank`), `rentcast_key: ""`, and no real-account identifiers or secrets. *Note:* no pre-existing John Doe sample-data file was present in the repository at `71dbba6`, so a fresh synthetic set matching `portfolio_calc`'s exact schemas was created.
- `web_demo/static/style.css` — Dark-theme + blue-accent stylesheet aligned with `prompts/app-style-guide.md` (body 14px, headings 18px, card values 20px, page title 28px, table headers/notes 12px, red parenthesized negatives, split-screen safe at 960px and mobile).
- `.gcloudignore` — Default-deny fence shipping only `main.py`, `portfolio_calc.py`, and `web_demo/` (`static/` + `sample_data/`). Excludes `.git/`, `.gitignore`, `.gcloudignore`, `.env*`, `.venv/`, `venv/`, `__pycache__/`, `*.pyc`, `prompts/`, `tests/`, `plugins/`, `portfolio_app.py`, `requirements.txt`, `README.md`, and `LICENSE`.
- `tests/test_web_demo.py` — 11 headless tests covering AST import restrictions, fresh headless import (`DISPLAY` unset, no `customtkinter`/`matplotlib`/`yfinance`/`cryptography`/`portfolio_app`/`plugins`/`tkinter` loaded), sample-data key/identifier safety, computed sample figures, `$PORT` handling, live HTTP routes + read-only `405` enforcement, and `.gcloudignore` fence contents.

**Per-item status:**

- **Item 1 (Stdlib web front end):** Done (`main.py`, stdlib + `portfolio_calc` only, `$PORT` default `8080`).
- **Item 2 (Bundled sample data):** Done (`web_demo/sample_data/*`, loaded once at startup, verified key-free).
- **Item 3 (Demo views, fixed):** Done — Overview (liquid `$1,248,000`, home `$350,000`, net worth `$1,598,000`), Allocation vs STANDARD (15/15/35/15/20 table + inline SVG grouped bar chart), Drift vs STANDARD (2026 YTD table + inline SVG line chart), Spending capacity & MAGI status, Gains headroom (`$19,000` derived cap, `$4,000` realized, `$15,000` remaining), Liquidity by bank/account (Available now vs unlocks at 59½ `Dec 2028`). No forms, uploads, or visitor-adjustable inputs; inline SVG charts only (no matplotlib).
- **Item 4 (Install page):** Done (`/install` — plain Windows walkthrough, local-first/no-account/no-telemetry statement, link to `https://github.com/ashutoshmjain/portfolio-app`).
- **Item 5 (Deployment fence):** Done (`.gcloudignore`). Verified locally with `gcloud meta list-files-for-upload`: exactly 7 files totaling **140,237 bytes** (~137 KiB uncompressed, well under the 1 MiB target and 250 MiB Starter compressed cap).
- **Item 6 (Tests):** Done (`tests/test_web_demo.py`).
- **Item 7 (README live-demo link):** Not started (post-deploy follow-up).

**Verification (Python 3.12.16, `DISPLAY` unset, no `customtkinter`/`matplotlib`/`yfinance` installed):**

- `env -u DISPLAY python3 -m unittest tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v`: **23/23 passed** (11 web demo, 9 rebalance account, 3 refresh progress).
- `tests/test_plugin_loader.py`: **4/6 passed**; 1 failure + 1 error solely because `plugins/medical.py` imports `customtkinter` at top level (unchanged from baseline).
- `tests/test_medical.py` and `tests/test_prompt11.py`–`test_prompt14.py` (96 tests total): skipped/unimportable without `customtkinter` (unchanged from baseline).
- `gcloud meta list-files-for-upload --quiet`: verified only the 7 fenced files (140,237 bytes uncompressed).
