# FI Math (FIMA) — Financial Independence Math

**FI Math — rolling calculator.** Horizon: minimum age 75, then rolls two decades ahead (`age + 20`) — examples: `30 → 75`, `59 → 79`, `70 → 90`, `79 → 99`. **A rolling tracker, not a lifetime forecast.**

Your Financial Independence Math on your own computer — **your data never leaves your computer, no ads, no in-app purchases, no account.**

It computes net worth, FI Score, Expense Projection, Capacity over your rolling horizon with Monte Carlo simulation, allocation against a target STANDARD, calendar-year drift, Medi-Cal gains headroom & MAGI status, taxable-account dividends, and liquidity by account — all deterministically from your holdings, never typed in as guesses.

---

## 1. Download for Windows (recommended)

Download the latest Windows installer directly from **[GitHub Releases](https://github.com/ashutoshmjain/portfolio-app/releases/latest)** (all versions: [Releases](https://github.com/ashutoshmjain/portfolio-app/releases)).

1. Download **`FI Math Setup *.exe`** (Windows 10/11, 64-bit). Optionally verify its checksum against the matching `.sha256` file attached to the release.
2. Run the installer. **The installed app needs no Python** — the Python computation engine (`portfolio_calc.py` + `cryptography`) is bundled inside the installer.
3. **Windows SmartScreen note:** GitHub releases are unsigned until Microsoft Store signing is set up, so Windows may show *"Windows protected your PC"*. Click **More info → Run anyway** to install.
4. **First run (Get Started):** The app opens to a clean empty state with four paths:
   - **Restore encrypted backup** (single-file `.rpb` or legacy backup folder),
   - **Upload template CSV + settings JSON** (case-insensitive upsert of lots & cash without deleting existing rows; sample templates at [sample-data](https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data)),
   - **Add your first holding or cash balance**, or
   - **Complete one-time setup** (family size / MAGI ceiling, date of birth, Social Security, home value) in **How This Works** — there is no separate Settings panel.

- **Where your data lives:** `%APPDATA%\FI Math` (`portfolio.csv`, `profile.json`, `drift_log.csv`, `prices_cache.json`, `accounts.json`). Upgrading from an earlier install? Existing `%APPDATA%\Retirement Portfolio` data is detected and read automatically so your data is never stranded. Startup diagnostics are written to `engine.log` in the active data folder with tokens redacted.
- **Encrypted backup & CSV:** Choose any cloud-synced folder (Google Drive, OneDrive, Dropbox) with the native folder picker to write single-file `.rpb` AES-256-GCM + scrypt encrypted backups (passphrase is never stored or logged; legacy backup folders also restore). Plaintext template CSV and settings JSON export/import are in the **Upload** panel, and encrypted backups live in the **Backup** panel.

---

## Try the live sample demo first

**Live demo:** https://retirement-portfolio.cloud.run/ — runs on synthetic sample data matching the local app's layout, calculations, and How This Works guide. Look at that first; it holds nobody's real data, stores nothing, and resets on reload.

---

## 2. Use with Meta Muse (your private Muse Space)

If you use Meta Muse, paste this in your Meta Muse main chat to build your own private Space from this repo:

> Clone https://github.com/ashutoshmjain/portfolio-app, read
> FOR-MUSE.md, and render it as my private Retirement Portfolio
> Space, matching the layout of https://retirement-portfolio.cloud.run/.
>
> Walk me through portfolio setup options:
> a) automated through Plaid accounts, or
> b) one account at a time — I provide screenshots of holdings,
> without account numbers, just account names (manual process).
>
> Tip: most people start manual, and when they see the benefit of
> a real-time connection, they set up Plaid.

**Ask Muse anything about your Space** — why a number moved, what a sale would do, whether you are inside your gains ceiling. Your Muse reads [`FOR-MUSE.md`](FOR-MUSE.md), the feature and method guide written for Muse, so its answers trace back to your holdings and the computation core.

Your real portfolio belongs on your own computer or in your own private Space — never in this repo and never on a public page.

---

## 3. Build from source (developers)

Prerequisites on Windows: **Node.js (LTS)**, **Python 3.11+**, and **PyInstaller**. (PowerShell 5.1-safe commands, one per line:)

```powershell
git clone https://github.com/ashutoshmjain/portfolio-app
cd portfolio-app
pip install -r requirements.txt pyinstaller
cd electron
npm install
npm run dist:win
```

`npm run dist:win` builds the bundled `portfolio-engine.exe` (PyInstaller `--onedir`) and packages the unsigned NSIS installer to `electron/dist/Retirement Portfolio Setup *.exe` (no admin or Developer Mode needed).

- **Automated GitHub Releases:** Pushing a `v*` tag whose version matches `electron/package.json` triggers `.github/workflows/release-windows.yml` on `windows-latest`, builds the installer + `.sha256`, and publishes the GitHub Release. You can also trigger the workflow manually via **Actions → Release Windows Installer → Run workflow** (`workflow_dispatch`) for a dry-run build that uploads artifacts without publishing a release.
- **Alternative local dev modes (require Python 3):**
  - Electron dev launch (uses local Python): `npm start` inside `electron/`
  - Browser tab (`127.0.0.1` + per-launch token): `python local_app.py`
  - Legacy Tkinter GUI (deprecated during transition): `python portfolio_app.py`

---

## How it works — the repo is the method

This repo encodes a deterministic method for tracking a retirement portfolio in [`portfolio_calc.py`](portfolio_calc.py):

- **Overview** — total net worth, liquid vs home, and summary cards.
- **Spending capacity** — computed from the portfolio, before and after 65 (not guessed).
- **Gains headroom & MAGI status** — how much more realized capital gain fits this year under your income ceiling.
- **Liquidity by bank & account** — every account grouped by when you can touch it; IRAs unlock at 59½.
- **Holdings & home value** — editable lots and cash balances, quote refresh with as-of timestamps, and home value.
- **Allocation vs STANDARD** — target allocation `15 / 15 / 35 / 15 / 20%` across BTC, gold, equities, cash, and real estate, with deviation and rebalance dollars.
- **Drift vs STANDARD** — actual total vs logged standard total over time, with a Show-standard toggle. Calendar-year drift requires a Dec Y−1 or Jan 1–7 baseline row in `drift_log.csv` (never the first-available mid-year row); without one, drift reads `—` with a notice until seeded in **Drift → Seed / edit Jan-1 drift baseline**.

### Data model

One row per security lot (`bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share`), and **one `CASH_USD` balance row per account** (amount in `shares`, cost/dates blank; uploading cash overwrites the account's cash balance rather than adding a second row; deleting removes the row for a `$0` balance; cash-like securities like `STRC` remain lots). Account types drive tax treatment.

### One layout, three widths

A single capped content column (~1050px, centered on wide desktop windows) plus a collapsible, persisted left navigation sidebar serves full desktop, split-screen (~960px), and mobile with no separate mobile layout to maintain. This is built Windows-first (targeting the Microsoft Store next) and carries to other OSes unchanged.

---

## Privacy, safety, and license

- **Private by design:** Your data never leaves your computer (encrypted backups go only to a folder you pick). No ads, no in-app purchases, no account, no telemetry.
- **Code only:** This repository contains no personal holdings, no account data, and no API keys.
- **Open source, no warranty:** Provided as-is for personal financial tracking, with no financial, tax, or legal advice and no warranty of any kind.
