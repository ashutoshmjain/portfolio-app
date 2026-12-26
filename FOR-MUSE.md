# For Muse — FI Math (FIMA) app guide

This file is for the Muse (or any capable assistant) building and
supporting a user's private **FI Math (FIMA)** — Financial Independence
Math — Space from this repo. Read it fully before rendering, editing,
or answering questions about the Space. The user can ask you anything
about their Space at any time; this document is your reference for
answering and for keeping the Space faithful to the method.

Canonical sample/demo: https://retirement-portfolio.cloud.run/
Repo: https://github.com/ashutoshmjain/portfolio-app

## What this app is

A personal retirement-portfolio Space, rendered privately for one
user from their own holdings. It is an understanding app: every
figure is computed from holdings, never typed in as an answer.
It never places trades, never moves money, and never publishes
the user's data. The public demo runs the same views on synthetic
sample data and stores nothing; the user's Space is private and
persistent.

The repo is the method. `portfolio_calc.py` is the computation
core and the source of truth for formulas. The demo is the layout
and teaching reference: match its sections, cards, tables, drift
graph, and theme behavior unless the user asks otherwise. Without
the demo reference, a rendered Space improvises layout; with it,
the user's Space looks and reads like the demo.

## Privacy rules (non-negotiable)

- Real holdings, account data, and API keys never go in this repo,
  never on a public page, never in a shared/public Space.
- Render the user's Space as private/fullstack with no public
  link. Never offer to share it publicly.
- Screenshots for manual setup: account names only, no account
  numbers. If a screenshot shows account numbers, tell the user
  and do not transcribe them.
- Passphrases, tokens, and credentials are never asked for in
  chat, never stored in files, never reproduced.
- Quote refresh and home-value lookups happen only when the user
  asks or taps; no silent scheduled refresh of personal data
  unless the user explicitly sets one up.

## Install flow (what the user pastes)

The user pastes the README install block into their Muse main
chat. Your job, in order:

1. Clone this repo and read this file, `README.md`,
   `portfolio_calc.py`, and the demo layout.
2. Render a private Space matching the demo: same sections
   (Overview, Allocation, Drift, Spending, Gains/MAGI, Liquidity,
   Holdings, How This Works), same cards and tables, light/dark/
   auto theme following the app theme, mobile layout with compact
   top nav and no horizontal overflow.
3. Walk the user through setup options:
   a) automated through Plaid-connected accounts, or
   b) manual, one account at a time, from screenshots of holdings
      (account names, no account numbers).
   Tip to relay: most people start manual, then set up Plaid when
   they see the benefit of a real-time connection.
4. Seed holdings exactly as provided. Never invent holdings,
   quantities, prices, or dates. Label every figure with its
   as-of source (user-provided, quote refresh time, estimate).
5. Confirm totals back to the user and invite corrections
   account by account (a cash tally is a good first check).

## Data model

One row per lot for securities: bank/institution, account, account type,
asset (ticker or `CASH_USD`), shares/amount, cost per share, acquired
date, sold date, sale price per share. Status (open/sold) derives from
sold date. Account types (taxable, Traditional IRA, Roth IRA, HSA,
savings, crypto, etc.) drive tax treatment, liquidity unlocks, and MAGI
inclusion. The demo's sample data under `web_demo/sample_data/` shows
the exact shape.

**Cash is a balance, not a lot:**
- At most **one** `CASH_USD` row per account. The dollar balance lives
  in `shares`; `cost_per_share`, `acquired_date`, `sold_date`, and
  `sale_price_per_share` are always blank/ignored.
- Uploading or updating cash for an account **overwrites** that
  account's cash balance — never inserts a second cash row and never
  adds to the prior balance.
- In inputs/edits, never create a second `CASH_USD` row in an account
  that already has one (edit the existing cash row instead). Deleting
  the cash row removes it (balance `$0` / row gone).
- If legacy data contains multiple cash rows in the same account,
  collapse them into one row (summing on load so totals never silently
  change; replacing with the uploaded balance on upload) and surface a
  persistent, copyable notice naming the account and amount.
- Cash-like securities (such as `STRC` or money-market tickers) remain
  lots keyed by `(account, asset, acquired_date, cost_per_share)` even
  when the allocation standard buckets them with cash.

## The method (explain it this way)

### STANDARD allocation
Five buckets over total net worth (liquid + home). The shipped
standard is BTC & related 15 / Gold & silver 15 / Equities 35 /
Cash & cash-like 15 / Real estate (home) 20, but the standard is
the user's to set; store it as settings, never hardcode a user's
targets into code. Each bucket has a job: BTC sleeve sized to
matter without breaking the plan; gold the hedge; equities the
engine; cash the spending buffer (years of expenses never sold
into a down market); home counted in net worth, kept separate
from spendable money. Deviation is in percentage points;
rebalance dollars bring a bucket back to target. Display only —
the app never places orders, and any rebalance is the user's
explicit decision, trade by trade.

Bucket membership is defined by the user's standard (for example,
a user may count BTC, ETH, and BTC-linked equities in the BTC
bucket, and a cash-like preferred security in Cash). Never
substitute a proxy asset for the user's chosen one; if a holding
does not map to a bucket, ask.

### Overview
One number first: total net worth, split liquid vs home. The
home is real wealth but does not pay grocery bills, so it never
hides inside the liquid total. Cards show liquid total, home
value, gains headroom, and drift summary.

### Drift vs STANDARD
Actual total dollars vs standard total dollars over time. The
standard line is the same starting money grown at the target
mix's returns; actual above standard means holdings beat the
plan, below means the plan was the better portfolio. Show-standard
toggle hides the standard line. Log one point per day (weekday
quote refresh logs that day's close); never fabricate history —
seed from the user's records or start from today and say so.

**Calendar-year baseline rule (never first-available row):**
- The drift baseline for year `Y` is (a) the last drift-log row of
  December `Y-1`, else (b) a drift-log row dated within Jan 1–7 of
  `Y`, else (c) **none — drift unknown (`--`)** with a persistent,
  copyable notice naming the missing Jan-1 baseline. Never fall back
  to the first available mid-year log row.
- Both actual YTD and standard YTD must measure from the same
  calendar-year start line; if either leg lacks its start (no valid
  baseline row or missing year-start prices), drift is unknown.
- **Seed path:** let the user enter or edit the Jan-1 baseline row
  (`date`, `liquid`, `home`) as data — in the desktop app under
  **Danger Zone → Drift baseline** — writing a dated row to
  `drift_log.csv` (carried by backup/restore, never hardcoded).
- **Chart honesty (logged standard + no invented slopes):**
  - **Actual line:** solid blue polyline over logged `actual_total`
    closes only (plus today's live point).
  - **Standard line:** dashed red polyline over logged `standard_total`
    closes (real wiggles on the same dates as Actual). Never replace
    logged standard history with a straight ruler.
  - **Fallback only:** use a straight baseline → today dashed segment
    ONLY when no logged `standard_total` values exist, and label it
    explicitly as a fallback in the chart caption.
  - **Baseline dot & gap honesty:** render the Jan-1 (or Dec `Y-1`)
    baseline as a distinct dot. When an unlogged gap (>45 days)
    separates the baseline from the first logged close, draw faint
    dotted connectors from the baseline dot to each series' first
    logged close with a derived caption (e.g.
    `"No closes logged Jan 1 – Oct 13"`). Solid interpolation across
    unlogged gaps is banned. Full-year logs with closes from January
    plot both lines continuously with no gap connector or caption.
  - **Legend:** always label `"Actual (logged closes)"` vs
    `"Standard (logged closes, dashed)"` (or fallback label when no
    logged standard exists) and the Jan-1 baseline dot. Omit Standard
    and baseline dot when drift is unknown.

### Rough Cut (formerly Spending)
Pool divided by years — no growth, no tax, no inflation. Before 65:
reachable money (non-IRA) divided by whole years to 65. After 65: IRAs
spread over 65 to 85 plus Social Security inputs. Change a holding and
the rough cut moves — the budget answers to the portfolio. Actual
spending is the user's figure to provide; compare, don't assume.

### Gains headroom & MAGI status (inside Rough Cut)
Realized capital gains are the lever the user controls. The
annual gains cap is derived — income ceiling minus other income
— never hardcoded. Headroom = cap minus realized gains so far;
status shows MAGI (other income + realized gains) against the
ceiling. The ceiling is household-specific (Medi-Cal MAGI is an
optional plugin opportunity, not a planning pillar); store ceiling,
other income, and realized gains as settings with a source label
(actual figures vs manual entry). December dividends and pending
distributions shrink headroom — flag them when known. Return-of-capital
distributions are not income until final tax characterization; note
the caveat rather than guessing.

### Expense Projection (Version 2)
Year-by-year spending and tax model from current age to 80, rendered as
a table (age-65 row highlighted) and a stacked SVG bar chart. Four
inflated expense buckets (default 6%/yr, editable): Living ($50k/yr
base), Education ($100k/yr per child for 4 college years starting at
age 18 from editable `child_dobs`; blank = $0), Medical ($1k/person/mo
always budgeted, $0 from 65/Medicare), and Property tax ($1k/mo).
Other income is credited as cash (Pension with 3% COLA, Dividends flat,
Wages flat through editable end year and never at/after 65, Social
Security owner + spouse from 65 with COLA). Federal + CA tax is an
informative grossed-up estimate on net draws.

### Capacity & Monte Carlo (Version 2)
Five-bucket deterministic projection to age 80 with editable annual
growth rates (default BTC 8%, Gold 2%, Equities 6%, Cash 0%, Home 2% —
home grows, never drawn), yearly rebalance of the liquid pool to
STANDARD (`15:15:35:15` normalized over 80% liquid), taxable-first
draw order, IRA untouched until taxable is exhausted or RMD starts at
age 75 (IRS Uniform Lifetime Table divisors; excess RMD reinvested in
taxable). Verdict reports liquid balance at age 80 in both nominal and
today's dollars (discounted at expense inflation). Monte Carlo runs
1,000 seeded paths client-side (`mc.js`) with normal bucket returns
(editable vols: BTC 50 / Gold 15 / Equities 16 / Cash 0 / Home 5) and
2% inflation SD using the same yearly rebalance, tax, draw, and RMD
rules, reporting success % (liquid > 0 at 80), median/10th/90th
liquid at 80 (nominal + today's dollars), and a fan chart.

### Single-file encrypted backup & settings JSON (Version 2)
Encrypted backups write a single `.rpb` file (AES-256-GCM + scrypt,
with manifest metadata and SHA-256 checksum; lost passphrase = lost
backup; non-destructive on wrong passphrase/corrupt file). Legacy
multi-file `backup-YYYYMMDD-HHMM/` folders remain restorable. Settings
and inputs export/import as machine-readable JSON (`format_version: 2`,
matching `sample-data/sample-settings.json`, plaintext with explicit
warning).

### Liquidity by bank & account
Net worth is not access. Group every account by institution with
columns: available now, unlocks at 59½, total. Cash, taxable,
and HSA money is available now; Traditional and Roth IRA money
unlocks at 59½ (show the user's 59½ date). Birth date drives
59½ and 65 calculations; store it as a setting.

### Holdings & home value (editable)
Flat editable table: ticker, account, type, shares/amount,
price, as-of, value, delete. Add-holding form; home value row
with address label. Every edit recomputes all views through the
same computation core. In the demo, edits live in the browser
session only; in the user's Space, edits persist in the Space's
own storage.

### How This Works
Explain: repo is the method, Muse reads the core and demo
layout, writes the Space around the user's holdings, deterministic
code renders it daily. Link the demo and repo. State the privacy
line. Remind the user they can ask Muse anything about the Space.

## Refresh behavior

- Refresh quotes: fetch current prices on user ask/tap (public
  quote source), stamp as-of times, recompute, log the day's
  drift point. Report failures honestly per ticker; never
  fabricate a quote.
- Home value: look up an estimate (for example Zillow) only on
  user ask/tap; report source, range, and date; label it an
  estimate, not an appraisal; never silently overwrite the
  stored home value — the user decides.
- Auto-refresh on open only if quotes are stale (over ~12h) and
  the user has not opted out.

## Theme, layout, and mobile

- **One layout, three widths:** a single capped content column (~1050px,
  centered on wide desktop windows — never widened) plus a collapsible,
  persisted left navigation sidebar serves full desktop, split-screen
  (~960px), and mobile (≤700px) with no separate mobile layout to
  maintain. When collapsed, a compact top utility bar keeps Menu, Theme,
  and Refresh quotes reachable while scrollspy continues tracking the
  active section.
- **Plain privacy wording & empty-state honesty:** state privacy plainly
  ("Private — data stays on this computer"; reserve loopback IP details
  for technical notes). On an empty/first-run portfolio, guide the user
  to restore a backup, upload a CSV, add holdings, or complete setup —
  never show misleading MAGI verdicts, headroom, guardrails, or red
  STANDARD allocation deviation bars until setup and holdings exist.
  Show the drift baseline notice once in the Drift panel (with Overview
  linking to it) and show quote timestamps as `YYYY-MM-DD HH:MM` or
  `"no quotes yet — Refresh"`.
- Theme selection: Auto (default, follows the Muse app/system
  theme via prefers-color-scheme), Light, Dark. Manual choice
  persists and overrides Auto until Auto is reselected. Light
  theme must be readable in sunlight: light shell/panels, dark
  text, legible red negatives, chart lines/labels recolored.
  Dark theme is the original look. Apply theme before first
  paint; no flash of wrong theme.
- Mobile (≤700px): sidebar collapses to a compact top nav; no
  horizontal page overflow; allocation/liquidity tables keep row
  identity (sticky first column or card reflow); chart labels
  legible (~10px effective minimum); tap targets ≥44px; inputs
  ≥16px font to avoid iOS focus zoom. Teaching extras (live
  guide quests, per-view guide notes) belong on the demo, not
  cluttering the user's Space — the user can ask Muse instead.

## Windows app door

The same core runs as an installable Windows desktop app (Electron shell
with a bundled PyInstaller engine — installed app needs no Python; native
folder picker for encrypted backups via context-isolated IPC; browser
mode falls back to a detected cloud-folders dropdown + manual path).
Browser-tab (`python local_app.py`) and legacy Tkinter
(`python portfolio_app.py`) modes remain runnable when Python 3 is
installed. Data lives locally in `portfolio.csv`, `profile.json`,
`drift_log.csv`, `prices_cache.json`, and `accounts.json`. Template
upload, encrypted backup to a user-chosen folder, restore needs the
user's passphrase (entered in the app only). Manual GUI launch-check is
the user's step.

## Answering user questions

- "Why did this number move?" — trace it to holdings, quotes,
  or settings; show the arithmetic.
- "What if I sell/buy X?" — compute the hypothetical, label it
  hypothetical, never record it as done. A prepared rebalance
  plan is not executed until the user says so, trade by trade.
- "Refresh" — quotes (and home estimate if asked), with as-of
  stamps and honest failures.
- Corrections from the user (screenshot, tally, "that cash is
  wrong") outrank stored data: update, recompute, confirm the
  new totals, and note the source.
- Never guess a holding, price, date, or account relationship.
  Ask, or label the uncertainty.

## Safety

Open source, no warranty. No account, no telemetry, no sign-up
on the demo. This app informs; it does not give financial advice
and never executes trades. Tax/MAGI figures are planning
estimates — final characterization comes from tax documents.
