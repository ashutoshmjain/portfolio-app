# Retirement Portfolio — a Muse app

A personal retirement-portfolio Space you build with your own Muse,
from this open-source repo. It shows net worth, allocation against
your target standard, drift over time, spending capacity, gains
headroom, and liquidity by account — computed from your holdings,
not typed in as answers.

**Sample:** https://portfolio-demo-91672859639.us-east1.run.app/ —
the app running on synthetic sample data, with a live guide that
teaches it like a game. Look at that first; it holds nobody's real
data.

## Install — three steps

1. **Fork and clone** this repo in Muse.
2. **Ask Muse to render it** as a Space for you, matching the
   sample demo's layout —
   https://portfolio-demo-91672859639.us-east1.run.app/ — same
   sections, same drift graph, same cards. Without that reference,
   Muse builds whatever layout it deems fit; with it, your Space
   looks like the demo.
3. **Answer Muse's questions** to figure out your portfolio —
   accounts, holdings, home, spending, target allocation — and ask
   Muse to explain how the app works as a Space as you go.

Your real portfolio belongs in your own private Space, never in
this repo and never on a public page. This repo is code only: no
holdings, no account data, no API keys.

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
  Show-standard toggle.
- **Spending capacity** — computed from the portfolio, before and
  after 65.
- **Gains headroom & MAGI status** — how much more gain fits this
  year under your income ceiling.
- **Liquidity** — every account grouped by when you can touch it;
  IRAs unlock at 59½.
- **Holdings** — editable quantities, quote refresh with as-of
  times, home value.

Data model: one row per lot (bank, account, account type, asset,
shares, cost, dates). Account types drive tax treatment. The demo's
sample data shows the exact shape.

## Windows desktop app

The original app is still in this repo — same computation core,
same data model, everything local on your PC. The Muse Space is
now the front door.

```
git clone https://github.com/ashutoshmjain/portfolio-app
cd portfolio-app
pip install -r requirements.txt
python portfolio_app.py
```

Your data lives beside the app in `portfolio.csv` and
`profile.json` (both gitignored). Encrypted backup to a folder you
choose; restore needs your passphrase.

## Safety

Open source, no warranty. No account, no telemetry, no sign-up.
The public demo runs on synthetic sample data and stores nothing.
Your real numbers belong in your private Space or on your own
machine — never in this repo.
