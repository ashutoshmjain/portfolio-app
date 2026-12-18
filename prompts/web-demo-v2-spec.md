# Web demo v2 — interactive demo that reflects the Muse Space

Status: OWNER-APPROVED 2026-12-17 ("yes - muse story instead of
windows install") — posted for Antigravity web to build. Build only;
deploy waits for the owner's word. Builder appends the build summary
to this spec before any commit/push.

## Why

Direction decided by owner 2026-12-17: **it is a Muse app.** The
personal Retirement Portfolio Space (private, in Muse) is the
product; the GCP web demo is its public shop window and must
reflect the Space — same design language, same views, and now the
same interactivity — running on synthetic sample data only.

v1 was a fixed "dumb demo" to flush the deploy pipe. That job is
done. v2 supersedes v1's fixed-views scope (Item 3 of
`prompts/web-demo-spec.md`); every v1 separation guarantee that is
not explicitly changed below stays in force.

Owner's v2 requirements (2026-12-17): "similar interactive demo —
where I could refresh the stocks or fetch home price and change
the holding quantities etc", and the demo should look like the
Space (font/style parity), not like v1.

## Separation guarantees (non-negotiable, carried from v1)

- Web program imports `portfolio_calc` only. Never `portfolio_app`
  or `plugins/medical`. No customtkinter, matplotlib, yfinance, or
  cryptography in the web path, directly or transitively.
- **Sample data only.** John Doe lots/profile/prices. No owner
  figures, holdings, account names, keys, or credentials anywhere
  in code, sample data, tests, or this spec. If a figure looks
  real, stop and ask.
- **No server-side persistence.** No disk writes, no database, no
  accounts, no upload endpoint. Visitor edits live in the browser
  session only and vanish on reset/reload. Nothing a visitor does
  is stored or logged beyond ordinary HTTP access logs.
- `.gcloudignore` fence unchanged in spirit: shipped artifact is
  `main.py`, `portfolio_calc.py`, and `web_demo/` (static assets +
  sample data) — nothing else. Verify with
  `gcloud meta list-files-for-upload` and report the file list.
- Desktop app and `portfolio_calc` computation behavior unchanged;
  web code additive only.

## Items

### Item 1 — Design parity with the Space

- Match the Space's look: dark theme, typography scale, card
  layout, section order — Overview (net worth, liquid/home split),
  Allocation vs STANDARD with rebalance dollars, Drift line graph,
  Spending capacity, Gains headroom + MAGI status, Liquidity by
  bank/account, Holdings, How this works / Install.
- **Drift line graph:** Actual total $ (blue) vs Standard total $
  (red) over the bundled sample drift series, axis fitted to the
  sample range, **Show-standard toggle**, same behavior as the
  Space. Today's point recomputes live from the visitor's edited
  state.
- Readable at phone width and 960px split-screen; no horizontal
  overflow. Charts client-side SVG/JS; no matplotlib.
- All status/error messages persistent until dismissed and
  copyable (standing rule) — no transient toast-only errors.

### Item 2 — Interactive holdings (visitor-editable sample state)

- Holdings table with editable share quantities; add a holding
  (ticker + shares + account from the sample account list) and
  delete a holding. Cash positions and home value editable too.
- Every edit recomputes all views live: net worth, allocation vs
  STANDARD + rebalance dollars, drift (today's point), spending
  capacity, gains headroom, liquidity.
- Compute path: browser POSTs the sample-state JSON to
  `/api/compute`; server runs `portfolio_calc` and returns figures.
  Stateless: the server stores nothing between requests.
- **Reset to sample** button restores the bundled John Doe state.
- Invalid input (negative shares, non-numeric) is rejected with a
  persistent, copyable message; last good figures stay on screen.

### Item 3 — Refresh stocks (real quotes, sample tickers)

- **Refresh quotes** button: server fetches current quotes for the
  sample tickers only, via stdlib `urllib` against a public
  no-key quote endpoint (Yahoo Finance chart API is the expected
  source — the same feed the desktop app and Space use). No
  yfinance, no API key.
- Cache server-side ~15 minutes; rate-limit refreshes per visitor
  so the demo cannot be used as a quote proxy. Only tickers in the
  current sample state are fetched; cap the ticker count.
- Every price shows its as-of time. On fetch failure: keep last
  prices, show a persistent copyable status saying the refresh
  failed and prices are as of the labeled time. Never fabricate a
  quote.
- Builder verifies the quote endpoint actually answers from the
  deployment environment and reports the source used; if it is
  blocked, report that plainly instead of simulating prices.

### Item 4 — Fetch home price (honest sample behavior)

- Sample home value is editable (Item 2). **Fetch home estimate**
  button attempts a public, no-key estimate source for the sample
  property and labels the result with source + date.
- No Zillow scraping (bot-walled, against their terms) and no
  simulated number presented as fetched. If no public source
  works from the deployment environment, the button says so in a
  persistent message and manual edit remains the path. Builder
  reports which source, if any, actually worked live.

### Item 5 — Install / how-it-works (Muse app framing)

- Replace v1 install framing entirely: the Muse story instead of
  a Windows install walkthrough (owner, 2026-12-17). This is a
  Muse app — fork and clone the repo in Muse, ask Muse to render
  it as a Space, answer Muse's questions to figure out your
  portfolio, ask Muse to explain how the app works as a Space.
  No Windows install steps on the demo/install page; the desktop
  app is documented in the README only.
- State plainly: demo runs on sample data; your real portfolio
  belongs in your own private Space, never in the repo or on a
  public page. Windows desktop app still in the repo, documented
  in the README; same computation core.
- **The demo page is also the guide** (owner, 2026-12-17). Beside
  each view, plain-language explanation of the method: why the
  STANDARD buckets exist (BTC growth sleeve, gold hedge, equities
  engine, cash spending buffer, real estate), what drift against
  the standard means, how spending capacity is computed, what
  gains headroom protects, and why liquidity splits at 59½. The
  repo is the method — a specific way to look at a portfolio —
  and the demo teaches it while the visitor edits sample data.
  Guide text is generic method explanation; no owner figures.
- Link the GitHub repo. No sign-up, no data collection, no
  telemetry claims that are not true of the deployment.

### Item 6 — Tests

- Headless tests: `/api/compute` returns expected figures for the
  bundled sample and for an edited state (quantity change moves
  net worth/allocation correctly); invalid input rejected;
  refresh-quotes failure path keeps last prices and reports status
  (mock the fetch; no network in tests); import fence (no
  customtkinter/matplotlib/yfinance/cryptography/`portfolio_app`/
  `plugins` loaded); sample data contains no keys and no
  real-account identifiers; `.gcloudignore` fence contents.
- Existing `portfolio_calc` tests stay green; desktop unchanged.

### Item 7 — Deploy (separate, owner word only)

- Build only until the owner says deploy. Then redeploy to the
  same Antigravity Starter app/URL, free tier only — stop if
  billing or upgrade is requested. Verify `/`, `/install`,
  `/healthz`, one compute round-trip, and one refresh attempt live;
  report URL, shipped file list, and quote/home source outcomes.
- README repositioning ("a Muse app", sample link, three install
  steps) is a separate owner-reviewed change; do not edit README
  in this build unless the owner folds it in.

## Guardrails

- Additive only: `main.py`, `web_demo/`, tests. No edits to
  `portfolio_app.py`, `plugins/`, or `portfolio_calc` behavior.
- No real data or keys anywhere — code, sample, tests, spec.
- Manual GUI launch-check of the desktop app remains the owner's
  step; builder does not launch or GUI-test it.
- Build summary appended to this spec before any commit/push, per
  standing prompt-file practice. Builder pulls first, pushes when
  done; one builder at a time.

## Notes

- Supersedes v1 fixed-views scope by owner direction 2026-12-17,
  after the Space was built and the direction chosen. v1 spec
  remains the record of the deploy-pipe test.
- Pending merged Prompt 15+16 (desktop Inputs colors + Medi-Cal
  plugin) remains pending behind this; not part of v2.
## Build summary (2026-12-17)

**Scope built:** Items 1–6 (base commit `5eedf86`). Item 7 (deploy) is intentionally not executed — awaits owner word. `README.md`, `portfolio_app.py`, `portfolio_calc.py`, `plugins/`, `requirements.txt`, `.gitignore`, `.gcloudignore`, and `web_demo/sample_data/*` are untouched.

**Files added / modified:**

- `main.py` — Upgraded stdlib-only `ThreadingHTTPServer` (still importing `portfolio_calc` only) with stateless `POST /api/compute`, `GET /api/sample`, `POST /api/refresh-quotes` (Yahoo Finance v8 chart API via stdlib `urllib`, 15-min in-memory TTL cache, per-IP rate limit of 6 refreshes / 5 min, restricted to the 5 bundled sample tickers `BTC`, `GLD`, `IBIT`, `MSTR`, `VTI`), `POST /api/home-estimate` (honest unavailable response), and `/health` alongside `/healthz`. Replaced `/install` with the Muse app 3-step story (no Windows install steps).
- `web_demo/static/app.js` — Vanilla ES2020 zero-dependency client script: renders all views from server-computed JSON, inline SVG allocation bar chart and drift line chart with **Show standard** toggle and live today point, editable holding/cash quantities and home value, add/delete holding controls, **Reset to sample**, **Refresh quotes**, **Fetch home estimate**, and persistent, dismissible, copyable status/error banners (`#status-stack`).
- `web_demo/static/style.css` — Updated dark-theme + blue-accent stylesheet aligned with the Muse Space & `prompts/app-style-guide.md` (body 14px, headings 18px, card values 20px, page title 28px, table headers/notes 12px, red parenthesized negatives, persistent status stack, sticky sidebar, responsive at 960px split-screen and phone width).
- `tests/test_web_demo.py` — Expanded to 12 headless tests covering AST import fence, fresh headless import (`DISPLAY` unset, no forbidden modules), sample-data safety, `/api/compute` bundled/edited/stateless behavior, invalid input rejection (HTTP 400), mocked `/api/refresh-quotes` (failure keeps last prices, partial failure, 15-min cache hit, non-sample ticker skipping, HTTP 429 rate limit), honest `/api/home-estimate`, section order & Muse install page (confirming no Windows install steps), `$PORT` validation, and `.gcloudignore` fence.

**Per-item status:**

- **Item 1 (Design parity with the Space):** Done — dark theme, type scale, exact section order (Overview → Allocation vs STANDARD → Drift → Spending capacity → Gains headroom & MAGI → Liquidity → Holdings → How this works), client-side SVG drift chart with **Show standard** toggle and live today point, persistent copyable status/error messages, phone + 960px responsive.
- **Item 2 (Interactive holdings):** Done — editable open-lot quantities/cash amounts, editable home value, add holding (ticker + shares + sample account) and delete holding, stateless `POST /api/compute`, **Reset to sample**, persistent error on invalid input keeping last good figures.
- **Item 3 (Refresh stocks):** Done — `POST /api/refresh-quotes` via Yahoo Finance v8 chart API (`query1.finance.yahoo.com`, stdlib `urllib`, no `yfinance`, no API key), 15-min server-side cache, per-IP rate limit (6 / 5 min), restricted to the 5 bundled sample tickers (`BTC`, `GLD`, `IBIT`, `MSTR`, `VTI`), per-ticker as-of timestamps, honest failure/partial messages keeping last-known prices.
- **Item 4 (Fetch home price):** Done — `POST /api/home-estimate` returns an honest unavailable response (`available: false`, `price: null`) explaining that no public no-key AVM API exists, Zillow/Redfin are not scraped, RentCast requires an API key, and the sample address is fictional; manual Home Value edit remains the path.
- **Item 5 (Install / how-it-works — Muse app framing):** Done — `/install` (and `/how-it-works`) tells the 3-step Muse story (fork & clone in Muse, ask Muse to render as a Space, answer Muse's questions & ask Muse to explain it), states real data belongs in a private Space, notes the Windows desktop app remains documented in the README, links the GitHub repo, and contains no Windows install steps.
- **Item 6 (Tests):** Done — `tests/test_web_demo.py` (12/12 passed).
- **Item 7 (Deploy):** Not started — build only; awaits owner's word.

**Quote & home source probe (from this build VM, 2026-12-18 UTC):**

- **Yahoo Finance v8 chart API (`query1.finance.yahoo.com` & `query2.finance.yahoo.com`, stdlib `urllib`, no key):** **HTTP 200** for all 5 sample tickers (`VTI`, `BTC-USD`, `GLD`, `MSTR`, `IBIT`) returning `regularMarketPrice` and `regularMarketTime`.
- **Stooq CSV (`stooq.com`):** Timed out (`URLError`).
- **Home estimate (public no-key AVM):** **None available** (Zillow/Redfin have no public API and scraping is disallowed; RentCast requires an API key; sample address is fictional).

*Note:* Cloud Run egress from the deployed Starter service will be re-verified during Item 7 when the owner approves deploy (and note from v1 that Cloud Run's frontend reserves `/healthz` externally; `/health` is also exposed alongside `/healthz`).

**Verification (Python 3.12.16, `DISPLAY` unset, no `customtkinter`/`matplotlib`/`yfinance` installed):**

- `node --check web_demo/static/app.js`: **OK**.
- `env -u DISPLAY python3 -m unittest tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v`: **24/24 passed** (12 web demo, 9 rebalance account, 3 refresh progress).
- `tests/test_plugin_loader.py`: **4/6 passed**; 1 failure + 1 error solely because `plugins/medical.py` imports `customtkinter` at top level (unchanged from baseline).
- `tests/test_medical.py` and `tests/test_prompt11.py`–`test_prompt14.py` (96 tests): untouched; require `customtkinter` to import.
- `gcloud meta list-files-for-upload --quiet`: **8 files, 192,506 bytes** (~188 KiB uncompressed, well under the 1 MiB target and 250 MiB Starter compressed cap): `portfolio_calc.py` (98,063 B), `main.py` (52,568 B), `web_demo/static/app.js` (26,606 B), `web_demo/static/style.css` (12,692 B), `web_demo/sample_data/portfolio.csv` (1,001 B), `web_demo/sample_data/profile.json` (785 B), `web_demo/sample_data/drift_log.csv` (549 B), `web_demo/sample_data/prices_cache.json` (242 B).

**Addendum (2026-12-17, after build):** Item 5 guide content (demo page as guide, allocation rationale) was added to this spec at 35085ff while the v2 build was in flight, so the built demo does not yet include the guide explanations. Pending a follow-up build; deploy still waits for the owner word.
