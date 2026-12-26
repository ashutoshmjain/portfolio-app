# Retirement Portfolio — a Muse app

A personal retirement-portfolio Space you build with your own Muse,
from this open-source repo. It shows net worth, allocation against
your target standard, drift over time, spending capacity, gains
headroom, and liquidity by account — computed from your holdings,
not typed in as answers.

**Ask Muse anything about this Space** — why a number moved,
what a sale would do, whether you are inside your gains ceiling.
Your Muse reads [`FOR-MUSE.md`](FOR-MUSE.md), the exhaustive
feature and method guide written for Muse, so its answers trace
back to your holdings and the computation core.

**Sample:** https://retirement-portfolio.cloud.run/ —
the app running on synthetic sample data, with a live guide that
teaches it like a game. Look at that first; it holds nobody's real
data.

## Install — paste this in your Meta Muse main chat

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

Your real portfolio belongs in your own private Space, never in
this repo and never on a public page. This repo is code only: no
holdings, no account data, no API keys.

## Or run it locally on Windows (installable desktop app)

Same computation core (`portfolio_calc.py`), same Space flow, same local files on your PC — no Muse needed.

**Recommended — installable Electron desktop app** (no browser chrome, no visible token URL; bundles the Python computation engine inside the installer so **the installed app needs no Python**):

To build the Windows installer from source (dev build prerequisites: Node.js + Python 3 + PyInstaller):

```powershell
git clone https://github.com/ashutoshmjain/portfolio-app
cd portfolio-app
pip install -r requirements.txt pyinstaller
cd electron
npm install
npm run dist:win
```

`npm run dist:win` first builds the standalone `portfolio-engine.exe` (via PyInstaller `--onedir`, bundling `local_app.py`, `portfolio_calc.py`, `local_web/`, and `cryptography`), then packages the unsigned installer (no admin or Developer Mode needed) to `electron/dist/Retirement Portfolio Setup *.exe`. Once installed, the app spawns its bundled `portfolio-engine.exe` and does not require Python on the machine. To launch in dev mode without building the installer (uses your local Python), run `npm start` inside `electron/`.

- **Where your data lives:** Electron stores `portfolio.csv`, `profile.json`, `drift_log.csv`, `prices_cache.json`, and `accounts.json` in your Windows user data folder (`%APPDATA%\Retirement Portfolio`). On first run, any existing data files next to the app are **copied** non-destructively (never moved or deleted).
- **Diagnostics log:** Engine startup output is appended with timestamps to `%APPDATA%\Retirement Portfolio\engine.log` (launch tokens redacted). If startup ever fails, the error dialog shows the exact executable spawned, the log path, and the last 10 log lines with a **Copy diagnostics** button.
- **Unsigned installer warning:** The local NSIS build is unsigned, so Windows SmartScreen may show *"Windows protected your PC"* — choose **More info → Run anyway** if you built it yourself from this repo.
- **Backup & CSV:** Encrypted backup (AES-256-GCM + passphrase) to a cloud-synced folder you choose, plus plaintext template CSV download and upload (upserts by lot key, overwrites `CASH_USD` per account, never deletes) in the **Backup** panel.
- **Setup values:** Family size / MAGI ceiling, income, DOB, SS, and home address & value live in **How This Works** — there is no separate Settings panel.

**Alternative local modes (require Python 3):**
- Browser tab (`127.0.0.1` + per-launch token): `python local_app.py`
- Legacy Tkinter GUI (deprecated during transition): `python portfolio_app.py`

## How it works on Muse — the repo is the method

This repo encodes a specific way to look at a retirement portfolio.
The computation core (`portfolio_calc.py`) carries the method: a
target allocation STANDARD across five buckets (BTC, gold,
equities, cash, real estate), drift measured against that standard
over time, spending capacity computed from the portfolio rather
than guessed, capital-gains headroom against an income ceiling,
and liquidity split by when money unlocks.

When your Muse clones this repo, it reads that method, writes its
own Space code around your holdings, and from then on deterministic
code renders your page — intelligence is sprinkled once, at build
time; daily use is ordinary software.

## What it shows

- **Overview** — net worth, liquid vs home, allocation vs
  STANDARD with rebalance dollars.
- **Drift** — actual total vs standard total over time, with a
  Show-standard toggle. Calendar-year drift requires a Dec Y−1 or
  Jan 1–7 baseline row in `drift_log.csv` (never the first-available
  mid-year row); without one, drift reads `--` with a notice until
  seeded in **Danger Zone → Drift baseline**.
- **Spending capacity** — computed from the portfolio, before and
  after 65.
- **Gains headroom & MAGI status** — how much more gain fits this
  year under your income ceiling.
- **Liquidity** — every account grouped by when you can touch it;
  IRAs unlock at 59½.
- **Holdings** — editable quantities, quote refresh with as-of
  times, home value.

Data model: one row per security lot (bank, account, account type,
asset, shares, cost, dates), and **one `CASH_USD` balance row per
account** (amount in `shares`, cost/dates blank; uploading cash
overwrites the account's cash balance rather than adding a second row;
deleting removes the row for a `$0` balance; cash-like securities like
`STRC` remain lots). Account types drive tax treatment. The demo's
sample data shows the exact shape.

## Safety

Open source, no warranty. No account, no telemetry, no sign-up.
The public demo runs on synthetic sample data and stores nothing.
Your real numbers belong in your private Space or on your own
machine — never in this repo.
