# Local app completion: CSV up/download, Electron shell, demo parity

## Standing instructions
1. Save this spec into the repo at `prompts/local-app-completion-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Owner direction (2026-12-25)
1. "there is no download/upload feature in the app .. we need to add
   that" — owner wants to download CSV and diff it against Space data
   before trusting backup.
2. "my expectation was that it will be an installable electron app ..
   not a local webserver"
3. "change the demo page exactly as the app .. same flow, same tech
   with just the sample data that reflects more like 50 years old
   looking at retirement with applicable MAGI"

## A. CSV download + upload (local web UI, Backup panel)
- Download backup CSV exists — verify it produces template format
  (bank,account,account_type,asset,shares,cost_per_share,
  acquired_date,sold_date,sale_price_per_share), one row per lot,
  cash singular per account, filename `portfolio-backup-YYYYMMDD.csv`.
- Add **Upload template CSV**: file picker, server-side upsert with
  existing rules (lot key, cash overwrite, collapse notices),
  persistent copyable result (inserted/updated/collapsed counts).
  Round-trip invariant: download → upload into same dataset = no
  change; download → delete-all → upload = identical totals.
- Plaintext warning stays on download; upload note: never deletes.

## B. Electron installable shell
- Electron wrapper around the existing local server + UI: app window
  (no browser chrome, no visible token URL), launches server on
  127.0.0.1 with per-launch token internally, data dir = user data
  dir (existing data files migrate/copy on first run — never move
  destructively; document where data lives).
- Windows installer (NSIS or equivalent) + `npm`/build instructions
  in README; app icon from repo assets or simple generated mark.
- Security: contextIsolation on, nodeIntegration off, no remote
  content, navigation locked to local origin, token never in
  window title/URL bar visible to screenshots.
- Tkinter + browser-tab modes remain runnable; Electron is the
  recommended door in README. Signing/notarization out of scope —
  document unsigned-installer warning honestly.

## C. Demo parity (GCP, deploy included)
- Demo page = exactly the app: same flow/panel order (Overview →
  Spending+Gains folded → Liquidity → Holdings → Allocation → Drift →
  Backup → How), same tech/layout as local_web UI, live guide/quests
  retained only if they don't break parity of panels.
- Sample persona: ~50 years old looking at retirement, MAGI
  applicable (family size, ceiling derived, gains headroom shown with
  realistic figures). Sample data only — no owner figures anywhere.
- Backup panel on demo: download sample CSV works; encrypted backup
  honestly disabled/sample-only with explanation; upload works
  in-session (stateless) if feasible, else labelled demo limitation.
- Deploy to retirement-portfolio.cloud.run in same pass; verify live
  /, /install, /health; install paste prompt unchanged in meaning.

## Acceptance
- CSV round-trip tests (above) green; upload notices persistent.
- Electron app launches headless-verified where possible; installer
  builds; data-dir first-run behavior tested with sample data.
- Demo live-verified: panel order, sample persona/MAGI figures,
  no owner data, mobile 390px no overflow, theme selector works.
- Full suite green. Manual GUI/install check is the owner's step;
  builder stops after push + demo deploy verification.

## Out of scope
- Code signing, auto-update, macOS/Linux installers (Windows first).
- Plaid, multi-user, cloud sync of real data (deal breaker stands).
