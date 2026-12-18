# Web demo v3 — live guide: learn the app like a game guide

Status: OWNER-APPROVED 2026-12-17 — posted for Antigravity web to
build. Build only; deploy waits for the owner's word. Builder pulls
first, appends the build summary to this spec before any
commit/push, pushes when done. One builder at a time.

## Why

v2 is deployed and live: interactive demo reflecting the Muse
Space, editable sample holdings, real Yahoo quote refresh, honest
home-estimate behavior, Muse install story. Two things remain
from the owner's direction:

1. The demo page is also the guide — allocation rationale and
   plain-language method explanation beside each view (v2 spec
   Item 5, added at `35085ff` mid-build, so v2 shipped without it).
2. **The viewer should be able to learn the app like a game
   guide** (owner, 2026-12-17) — by playing with the sample data,
   not by reading a manual.

All v2 separation guarantees stay in force: sample data only, no
owner figures anywhere, no server-side persistence, stdlib +
`portfolio_calc` only, `.gcloudignore` fence, desktop app and
`portfolio_calc` behavior untouched, additive web changes only.

## Items

### Item 1 — Guide copy beside each view

One short paragraph under each section heading, numbers first,
explanation beside them; collapsible on phone width if it pushes
figures too far down. Generic method text, no owner figures.
Approved copy (edit only for fit, not meaning):

- **Overview:** One number first: total net worth, split liquid
  vs home. The home is real wealth but it does not pay grocery
  bills, so the app never lets it hide inside the liquid total.
  Every figure is computed from holdings — edit a quantity and
  watch this page move.
- **Allocation vs STANDARD (15 / 15 / 35 / 15 / 20):** The
  STANDARD is a specific way to look at a portfolio, not a
  prediction. Five buckets, each with a job: BTC & related (15%)
  the growth sleeve, sized to matter without breaking the plan;
  gold & silver (15%) the hedge; equities (35%) the engine;
  cash & cash-like (15%) the spending buffer, years of expenses
  never sold into a down market; real estate (20%) the home,
  counted in net worth, kept separate from spendable money.
  Deviation is percentage points; rebalance dollars bring a
  bucket back to target. Display only — never places orders.
- **Drift vs STANDARD:** Did you beat your own standard, or just
  ride the market? The standard line is the same starting money
  grown at the target mix's returns. Actual above standard means
  your holdings beat the plan; below means the plan was the
  better portfolio. The toggle hides the standard.
- **Spending capacity:** Spending is computed, not entered.
  Before 65, reachable money (non-IRA) divided by whole years to
  65; after 65, IRAs spread over 65 to 85 plus Social Security.
  Change a holding and allowed spending moves — the budget
  answers to the portfolio.
- **Gains headroom & MAGI status:** Realized capital gains are
  the lever you control. The annual gains cap is derived —
  ceiling minus other income — never hardcoded. Headroom is how
  much more gain fits this year before crossing the ceiling.
  Demo ceiling is a sample value; in your Space it is your
  household's.
- **Liquidity by bank & account:** Net worth is not access.
  Cash, taxable, and HSA money is available now; Traditional and
  Roth IRA money unlocks at 59½. Grouped by when you can touch
  it, so rich-on-paper cannot disguise a thin bridge to 59½.
- **Holdings & home value:** The whole method in one table.
  Edit, add, delete, refresh, reset — every view recomputes
  through the same `portfolio_calc` core. Edits live in the
  browser session only; nothing is stored on this server.
- **How this works:** The repo is the method. Muse reads the
  computation core and this layout, then writes your private
  Space around your holdings — intelligence once, at build time;
  deterministic code renders it every day after. Your real
  numbers belong in that private Space, never in the repo and
  never on a public page like this one.

### Item 2 — Live guide: quests, not a manual

- **Guided quests in the left panel**, in order, each one action
  plus one observation:
  1. Change a share quantity — watch net worth, allocation, and
     spending move together.
  2. Break the allocation on purpose — make one bucket heavy,
     read deviation and rebalance dollars.
  3. Toggle Show standard on the drift graph — beat the plan or
     ride the market?
  4. Refresh quotes — real prices, as-of times, today's drift
     point moves.
  5. Edit the home value — net worth moves, liquid total does
     not. That difference is the lesson.
  6. Fetch home estimate — see the honest unavailable message;
     no fake numbers, ever.
  7. Reset to sample — the sandbox forgives everything.
- **Progress checklist** checks quests off as the visitor does
  them. Browser session only; nothing stored server-side. No
  score, no timer, no account. Skipping always allowed; guide
  can be dismissed and reopened.
- **Hint at the moment of action:** completing a quest shows one
  line of method (Item 1 copy, shortened) — explanation after
  action, not before.
- **Final quest:** "Now make it yours" — the 3-step Muse setup
  with the demo link as layout reference. The game ends where
  the real Space begins.
- Quest detection is client-side observation of the visitor's
  own actions in the session; no new server endpoints, no
  tracking, no persistence.

### Item 3 — Small fixes from the live check

- Bucket label "Real Estate (home, Zillow)" in the sample API:
  the sample home is fictional and no Zillow value was fetched.
  Rename to "Real Estate (home)"; label a source only when a
  fetch actually supplied it.
- `/install` step 2 gains the layout-reference wording the
  README has: matching the sample demo's layout — same sections,
  same drift graph, same cards — with the demo URL.

### Item 4 — Tests

- Headless tests: guide copy present beside each view; quest
  checklist renders and final quest links the 3-step setup;
  bucket label fixed; `/install` step 2 wording; existing v2
  tests stay green (compute, refresh failure/cache/rate-limit,
  home-estimate honesty, import fence, sample safety,
  `.gcloudignore` fence). No network in tests.
- Desktop app and `portfolio_calc` unchanged.

### Item 5 — Deploy (separate, owner word only)

- Build only until the owner says deploy. Then redeploy to the
  same Starter app/URL, free tier only, stop if billing/upgrade
  is requested. Verify `/`, `/install`, `/healthz`, one compute
  round-trip, one refresh attempt, and the quest checklist live.
  Report URL, shipped file list, quote outcome.

## Guardrails

- Additive only: `main.py`, `web_demo/`, tests, this spec's
  build summary. No edits to `portfolio_app.py`, `plugins/`, or
  `portfolio_calc` behavior. README untouched in this build.
- No real data or keys anywhere — code, sample, tests, spec.
- Status/error messages persistent until dismissed and copyable.
- Manual GUI launch-check of the desktop app remains the owner's
  step; builder does not launch or GUI-test it.
