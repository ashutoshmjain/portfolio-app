# Windows app: local web UI (route 2) — retire Tkinter

## Standing instructions
1. Save this spec into the repo at `prompts/local-web-ui-spec.md` at the
   start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so the
   summary travels in the same commit as the code.

## Owner decision (2026-12-25)
"Go with route 2 .. I am done with Tkinter !" — the Space UI (React/
TypeScript, single scrolling page, sticky left nav with scrollspy) is the
flow he loves. Windows app gets the same flow via a local web UI.
Deterministic Python core (`portfolio_calc.py`) is unchanged in role:
all computation, lot/cash/baseline rules live there; the web layer only
renders and collects input. Separation of duties stands.

## Architecture
1. **Local server:** Python stdlib only (no new heavy deps; reuse the
   web demo's `ThreadingHTTPServer` pattern from `main.py`). Binds
   **127.0.0.1 only**, ephemeral or fixed-local port, prints/opens the
   URL. A per-launch random token in the URL gates every API call
   (localhost is not automatically private — other local processes and
   DNS-rebinding must not reach portfolio data). No external network
   calls except existing quote refresh (Yahoo) — same as today.
2. **Data stays local:** same files beside the app (`portfolio.csv`,
   `profile.json`, `drift_log.csv`, `prices_cache.json`,
   `accounts.json`), same encrypted backup format/passphrase flow,
   same template upload/download. Zero data migration: existing data
   dir opens as-is. Portfolio data/API keys never leave the machine —
   deal breaker, unchanged.
3. **Shell:** browser tab first (zero install). Electron/Tauri wrapper
   is a later, separate decision — do not build it in this pass.
   Tkinter entry point remains runnable during transition but is
   deprecated; removal is a follow-up spec after owner verification.

## UI — identical flow to the Space
Single scrolling page, sticky left nav (scrollspy, active state),
panels in this exact order:
1. Overview (net worth, KPI cards)
2. Spending (Gains Headroom & MAGI folded in, side by side wide /
   stacked narrow)
3. Liquidity by Bank & Account
4. Holdings & Home Value (editable; one summary row per ticker,
   expandable lots, sort ticker/Day %, avg purchase, "?" for unknown
   cost — same as Space)
5. Allocation vs STANDARD
6. Drift vs STANDARD
7. Backup (Drive folder reminder, last backup, encrypted backup run/
   restore with passphrase, plaintext CSV download with explicit
   not-encrypted warning)
8. How This Works (incl. setup-question model: family size and home
   address are one-time setup questions; MAGI ceiling derived from
   family size; home value live-searched/manual applied value)
- Theme Auto/Light/Dark selector + Refresh quotes in left nav.
- Mobile/narrow: nav collapses to top, no horizontal overflow,
  44px tap targets (demo v5 rules).
- Status/success/error messages persistent until dismissed, copyable.
  No toast-only errors.
- **Chart standard line fix (folded in):** standard = Jan-1 baseline
  point → today's standard total, one segment; actual = logged
  closes; no flat Jan–Oct segment, no stale logged standard totals.
  Drift unknown state per drift-baseline spec.
- Settings: no Settings panel. Setup values (family size/MAGI ceiling,
  other income, realized gains, home address/applied value, SS,
  thresholds) edited via a setup section inside How This Works or a
  modal from the nav — builder's call, document it; values persist in
  `profile.json` exactly as today.

## API surface (JSON, token-gated)
- GET dashboard (computed views from portfolio_calc — one source of
  truth, no JS recomputation of money math)
- POST holding add/update/delete (cash-balance rule enforced server-
  side), account add, home applied value, setup values
- POST refresh quotes; POST upload template CSV (upsert rules server-
  side, collapse notices returned); GET template/backup CSV download
- POST backup run/restore (passphrase in request body over localhost
  only, never stored/logged), drift baseline seed
- Every write returns the recomputed dashboard + persistent message.

## Acceptance
- Owner's real data dir opens unchanged; totals match Tkinter app and
  Space (home $860,200, cash $219,481, drift ≈ Space sign/magnitude).
- Incident tests still green: cash-balance, drift-baseline suites;
  new tests: token gate rejects unauthenticated API, bind is
  loopback-only, dashboard JSON totals = portfolio_calc totals,
  upload upsert via API = file-path upsert.
- Panel order/nav/theme/narrow-width verified headless (390px, no
  overflow) + screenshots in build summary.
- Full suite green. Manual GUI check is the owner's step; builder
  stops after push. No deploy — this is local-only software.

## Out of scope
- Electron/Tauri packaging, auto-update, installers.
- Removing Tkinter code (follow-up after owner sign-off).
- GCP/demo changes (demo already mirrors Space; sync is a later spec).
- Plaid or any new data source. Multi-user/auth beyond launch token.

## Mock
`prompts/local-web-ui-mock.html` — Brownie-drawn, sample data only, exact Space flow/panel order. Build to the mock; spec text wins on any conflict. No real-data screenshot exists in this repo, by design.
