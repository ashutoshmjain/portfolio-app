# Retirement Portfolio — a Muse app

This is a Muse app: a personal retirement-portfolio Space you build
with your own Muse, from this open-source repo. It shows net worth,
allocation against your target standard, drift over time, spending
capacity, gains headroom, and liquidity by account — computed from
your holdings, not typed in as answers.

**Sample:** https://portfolio-demo-91672859639.us-east1.run.app/ —
the app running on synthetic sample data. Look at that first; it
holds nobody's real data.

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

Your real portfolio belongs in your own private Space, never in this
repo and never on a public page. This repo is code only: no holdings,
no account data, no API keys.

The original Windows desktop app is still in this repo, documented
below — same computation core, same data model. The Muse Space is
now the front door.

## How it works on Muse — the repo is the method

This repo is not just code; it encodes a specific way to look at a
retirement portfolio. The computation core (`portfolio_calc.py`)
carries the method: a target allocation STANDARD across five
buckets (BTC, gold, equities, cash, real estate), drift measured
against that standard over time, spending capacity computed from
the portfolio rather than guessed, capital-gains headroom against
an income ceiling, and liquidity split by when money unlocks.

When your Muse clones this repo, it reads that method, writes its
own Space code around your holdings, and from then on deterministic
code renders your page — intelligence is sprinkled once, at build
time; daily use is ordinary software. The demo doubles as the
guide: it explains the allocation rationale and each view while
you play with sample data. Your numbers never enter this repo;
they live in your private Space.

## What it shows

Sidebar pages, in order: **Overview, Accounts, Holdings, Liquidity, Tax, Diversification, Inputs, Template, Danger Zone, Utilities.** Refresh stocks lives in the sidebar bottom (below the appearance + scaling menus, above Settings) so every page can reach it — it also logs closes to the drift log; the Overview header shows the progress bar while a refresh runs. The sidebar collapses with « (» in the header brings it back).

- **Overview** (landing page: Total net worth in the header beside the
  title; COMPUTED
  spending radar — before-65 pool ÷ whole years to 65, IRAs ÷ 20, Social
  Security all-in, realizable figure, Medi-Cal MAGI status + headroom and
  the after-65 AGI guardrail, all as of today at last-refresh prices —
  four value cards (drift, Medi-Cal when active, gains headroom, after-65 AGI guardrail), then the compact Actual-vs-Standard
  daily-close LINE chart — blue Actual total $, red Standard total $,
  $2M–$5M / $100K steps, same shared implementation and values as
  Diversification — with a controls panel beside it (Show standard
  toggle, Save chart as PNG); then the watchlist — standard asset classes
  (Octonions: the 8 mega-caps; Bitcoin: BTC + MSTR/IBIT/ARKB proxies;
  Gold: GLD) plus your own named watchlist classes, each with its class
  total; BTC's cap is COMPUTED as mined supply × price (BTC-USD carries no
  cap — never "--" when priced; supply accrues from a stored anchor at
  ~450 BTC/day), and Gold's class total is the COMPUTED above-ground stock
  × live gold price (GLD price × 10) — a different number from GLD's net
  assets in its row; fund caps without a market cap (IBIT, ARKB, VTI, any
  user-class ETF) fall back to net assets, so no fund row reads "--" when
  priced; your classes persist in profile.json and clear on delete-all
  while the standard classes always reappear; standard classes show no
  edit controls (a "standard" note only) while each user class owns its
  Add ticker row (named for the class), per-ticker Remove buttons, its own
  Delete class (confirmed) and Copy buttons, plus an Add class row below;
  unknown symbols and offline/no-data failures report differently on Add;
  Add accepts a company name too — it resolves via the price feed's symbol
  search, shows the matches for picking, and the row keeps the resolved
  name ("SQ — Block Inc.");
  columns Ticker | Price | Week | Month | Quarter | Market cap ($T) | PEG, prices and backdated prices updating only on Refresh stocks; the bottom area is reserved for the future upcoming-events
  calendar),
  **Accounts** (bank → account → position
  quantities, prices, values — data-driven from lots + the account
  registry, never a hardcoded list; rebuilds on every Save and refresh; $0
  totals show `--`, not 100%), **Holdings** (ONE expanding table filling
  the window, one scroll region: one row per asset aggregated across
  accounts; Avg purchase price and gains show ONLY when every open lot has
  cost — otherwise Avg reads `upload` with a missing-count tooltip and
  gains read `--`, per account in the ▶/▼ expansion too; home is one row
  per property labeled RE 1, RE 2 (never the full address — the row's
  numbers stay aligned; the legend below the table maps RE N to the
  address); a TOTAL row (total value + total gains, positions + cash + home; gains total shows only when every row is computable) closes the table and ties to Overview net worth; cash is a row like any other ticker and its dropdown groups by institution),
  **Liquidity** (the sheet's Liquidity Plan tab, framed by TRUE access age:
  ONE row per institution — Chase/chase unified case-insensitively — with
  Available now / Unlocks at 59½ (date from the Settings date of birth) /
  Total; Cash + Taxable + HSA count as Available now, Traditional + Roth
  IRA unlock at 59½; rows sum and expand to accounts; footer has liquid
  total, home, net worth, and years of pre-65 spending covered by
  available-now money; 65 appears nowhere on this tab — it stays a
  spending/SS milestone on Overview only),
  Every view that lists money shows a total: Holdings and Diversification
  bucket tables carry TOTAL rows tying to net worth, the Tax Harvest losers
  table totals Value $ / Unrealized P&L $ (unknown columns read `--`, never
  a partial sum), and Liquidity shows its totals as a table row instead of
  note text (the note keeps only home, net worth, and years-of-spending).
- **Empty state** — with ZERO positions, Overview shows no numbers, no
  chart, no alerts: only "No data yet — add your first bank / account, or
  upload a filled template" with those two actions as buttons. A fresh copy
  ships blank defaults (no personal values in the code) — fill in
  Settings (sidebar bottom, including Properties for the home address); home value is typed in manually.
- **Diversification** — the 15:15:35:15:20 standard + rationale, current
  position vs standard, the Target-vs-actual allocation bar chart (this tab
  only), rebalance plan (display only — NEVER executes trades), and the
  same Actual-vs-Standard drift line chart as Overview (one shared
  implementation — values tie exactly; Y-axis $2M–$5M, $100K steps — the
  chart Google Sheets flattened).
- **Tax** — the account-type tax facts and your account→type mapping sit above the Tax Loss Harvesting content: per-lot unrealized
  P&L with Long/Short holding term, realized gains from closed lots, and a
  DERIVED annual net-gains cap (Medi-Cal MAGI ceiling minus other annual
  income — blank ceiling = no cap) with leeway math; the ceiling, the
  other income, and the cap note live in Settings.
- **Inputs / Template / Danger Zone** (Data Entry pages, see below). Profile moved to Settings at the sidebar bottom.
- **Utilities** (always present) — a Plugins tab listing every discovered plugin with its enable control, plus one sub-tab per enabled plugin. **Medi-Cal** (base
  version): project expected annual W-2 / pension / interest / dividends /
  capital gains; answers "Do you qualify for Medi-Cal?" with a verdict
  from the projection against the MAGI ceiling setting. While enabled,
  the projected "other" plugs into the Overview's headroom (labeled
  "(projected)") and the Overview shows a Medi-Cal value card (only
  when the plugin is activated, never by default); disabling restores the
  manual lump value. Projected gains are display-only — the actual realized
  gains (Tax page) stay the source of truth. A utility is one file
  under `plugins/` plus the loader contract — no core rewrite; a broken
  plugin is skipped with a console note, never a startup crash.

Deferred: an Overview news feed (earnings, Fed meetings) waits for the
AI-embedding phase — raw feeds are noisy and curation is the value. No
placeholder UI. (The Overview bottom area is separately reserved for the
future upcoming-events calendar for portfolio holdings.)

## Copying out of the app (Ctrl+C, tables, AI)

- Click any text, then press **Ctrl+C** — entries keep native selection
  copy; readout labels copy their text (the click focuses the label even
  when it lands on a wrapper); anything inside a table copies the
  whole table. The top bar confirms each copy.
- Every dialog, popup, and status message is mouse-selectable too — drag
  to select, Ctrl+C to copy: Refresh results, confirmations, Settings and
  Template messages, watchlist messages, Inputs progress/warnings, the
  status bar. No message in the app is copy-proof (native file dialogs
  aside).
- Overview summary lines are selectable text (drag to select, Ctrl+C) — no one-click button, by the user’s call for elegance.
  Holdings, Liquidity, and the Inputs grid each have a **Copy table** /
  **Copy grid** button: TSV to the clipboard, pasting straight into Excel,
  Sheets, or any AI chat.
- Instruction blocks (Inputs guide, Template guide, Diversification
  standard) and the key readout notes are real selectable text: drag to
  select, Ctrl+C to copy.
- Counts use plain plurals ("1 row", "11 positions") — no "(s)" anywhere.
- New UI text and new UI code both go through the standing rules before any new file: the rules live in `prompts/app-style-guide.md`.

## Readability (older eyes, split screen)

- Type scale lives in one place (`FS_BODY` / `FS_HEAD` / `FS_TITLE` /
  `FS_TABLE_HEAD` in `portfolio_app.py`): body 14px everywhere, headings 18px, card values 18px, bold table headers 12px (the tutorial's Medium sizes). Every widget
  without an explicit font inherits body size from the theme default, so
  buttons, table cells, and entries grow with no per-widget edits. (CTk sizes are
  pixels but tkinter renders points — the values are chosen to land
  exactly; don't pick odd sizes.)
- Dark theme kept; body text is always light, secondary rows use a readable
  light grey (`CLR_SECONDARY`) — never tiny + dim. Tables use generous row
  padding; charts are dark-dressed with scaled-up titles/labels/legends.
  The drift chart labels every $500K with $100K minor gridlines (31 labels
  crowded the edge and stole a third of the plot).
- Split-screen safe: every tab is verified at 960px window width — no
  clipped text, no unreachable buttons, no horizontal overflow. Every
  edit-triggered rebuild preserves scroll position (snapshot fractions,
  rebuild, restore on the new widgets) — no view jumps back to the top
  after an add, remove, delete, or edit. Charts
  track the container width and shrink to fit; Overview and
  Diversification scroll vertically as one region each, so tall figures
  are never cropped by a short window (that clipping once ate x-labels,
  legends, and whole bar groups). Long labels wrap at 860px; crowded
  button rows consolidate secondary actions into a More ▾ menu instead of
  scrolling or stacking. One scroll region per view: tables render at
  full height inside the view's single scrollable — no nested scrollbars
  (they fought over mouse-wheel events). Both charts use the constrained
  layout engine (solved on every draw at the figure's real size) — never a
  manual tight_layout pass, and the first layout waits for a real canvas
  size instead of a transient near-zero startup width (each warned on cold
  start before this — first the tight-layout warning, then the
  constrained-collapse warning).
- Money/percent style (shared formatters, every view inherits): exactly
  zero renders as a bare `-` (known-and-zero — `$0` / `0.0%` never appear);
  negatives render red and in parentheses with the $ inside — `($5,000)`,
  `(2.3%)` — never a minus sign; `--` still means unknown / not computable
  (gains without cost, % of a $0 total) and `upload` still prompts for
  cost awaiting entry — never collapse `--` into `-` or vice versa.
  Positive values, thousands separators, and share quantities are
  unchanged.

## Data model — one row per lot

All positions live in **`portfolio.csv`** (gitignored, never pushed):

```
bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share
```

- **Open lot:** `sold_date` and `sale_price_per_share` blank. **Closed lot:**
  both filled. Status is DERIVED from the dates — there is no status column.
- **Partial sale = two rows** (closed sold quantity + open remainder); the
  Sold action splits automatically, never by hand.
- **Lot key = account + asset + acquired_date + cost_per_share.** Uploads
  upsert on that key (match → update, no match → insert) and NEVER delete
  rows. Two open rows sharing a key are rejected as duplicates. New dated
  lots draw down the dateless (unattributed) balance for that asset,
  keeping a residual row; dated shares beyond the balance are rejected —
  nothing is ever silently dropped or double-counted. Correct a lot's date
  in the grid (net-change, no false draw); uploads only add or update.
- **Upload transparency** — every successful upload/paste/import pops up
  a copyable result dialog with the full detail (file, "N rows: X updated
  (already existed), Y inserted (new)"). A duplicate upload reads e.g.
  "Nothing new — all 31 rows already exist.", so the dedup is visible
  instead of wondered-about. The message lines keep only the short counts
  (the full path truncates the top status row). A successful ingest also
  starts the same Refresh stocks worker automatically, so values appear
  without a manual step (skipped silently when a refresh is already
  running). Uploads need NOT be complete — they merge. Complete
  replacement = delete all data first (Danger Zone), then upload.
- `account_type`: `Traditional IRA`, `Roth IRA`, `Taxable`, `HSA`, `Cash`.
  Cash rows (`CASH_USD`, savings) need no cost or dates.
- **Share edits are count CORRECTIONS, not sales** — no tax event. A sale
  always records date and price.
- Settings live in **`profile.json`** (gitignored): date of birth, monthly
  Social Security (owner + spouse), other realized gains this year + source
  note, Medi-Cal MAGI ceiling + other annual income + employer cover +
  private-insurance $/person/mo + after-65 AGI threshold (the policy inputs
  the spending radar computes from — the cap itself is derived, never
  entered), the cap note, the remembered backup folder, and the last
  backup stamp, user-defined
  watchlist classes, and plugin utilities state (`plugins`, namespaced per
  plugin id — enabled flags plus each plugin's own inputs). A fresh copy
  ships NEUTRAL blanks — no personal values
  are seeded in the code; the user fills these in Settings (☰ menu).

## Data Entry pages

Inputs / Template / Danger Zone are sidebar pages — the sidebar is the
only navigation.

- **Inputs** — OPENS on the guided one-account view by default (first
  account with required gaps, taxable first; the guided panel's "Show all"
  leaves for the full grid, "Guided" returns; completion state when all
  required accounts are fed — one
  account bounds the widget count, which keeps scrolling fast; the guided
  picker follows lots holding positions needing cost/dates, never
  account names without lots). Bank →
  Account → lot grid with an overall progress line. Taxable = REQUIRED,
  IRA/Roth/HSA = OPTIONAL, Cash = complete. No Bank/Account grid columns
  (shown in the section header); unlocked rows stay single-line — a per-row
  **↗ Move** button expands ONLY that row's bank/account line (collapses on
  Lock/Save; never duplicates). Cash rows (`CASH_USD`, Cash-type accounts)
  render as a single **Amount ($)** field — no shares/cost/date prompts,
  never flagged invalid, no Sold/Mark-closed (stored as shares=amount,
  cost=1).
  Closed lots listed per account, per-account type dropdown, per-account
  **Download template**, per-account live value (check vs broker),
  **+ Add row** inheriting the section, **+ Add account** (existing bank
  from dropdown or new bank as free text; first lot OPTIONAL — bank + name
  + type alone stages an empty shell that registers on Save; doubles as the
  empty-state "Add your first bank / account" prompt, landing on Inputs
  with the staged account visible). Rows are locked by default; Edit
  unlocks to a white row with dark text (dirty marker if relocked with
  unsaved edits). Typing stages only — Tab/Enter/arrows move, Save
  validates and commits with one recompute ("Save (N unsaved change(s))",
  plain "Save" at 0); **Discard changes** sits immediately right of Save,
  stays greyed out at 0 staged changes, and confirms before discarding
  ("Saved data is not affected"). An empty shell row reads "register
  the account on Save"; shares-present-but-costless rows hint "need cost". Dates are
  typeable (YYYY-MM-DD) with a picker button; the picker header reads
  "< November 2026 >" (arrows flank at top), year/month labels open
  one-action pickers, and the popup anchors by the field without covering
  the edited row. Bad cells get a red outline, duplicates a warning, each
  row shows live cost/proceeds/gain/term arithmetic. Typing fewer shares is
  a count correction, never a sale. Edit/Lock/Save update rows in place
  (scroll preserved; only Add scrolls). Mouse wheel scrolls 5 units/notch
  app-wide, over entries and buttons too — as fast as scrollbar drag. Grid
  columns budget to 798px so the full grid fits a 960px split-screen window
  with no horizontal overflow; long gain strings wrap instead of clipping.
- **Template** — row reads **Download Template | Download Data |
  Upload | More ▾**. **Download Template** (header only),
  **Download Data** (your current data, filled into the template — a plain
  lots-only CSV for uploading into another copy of the app; defaults to your
  Downloads folder as `filled-template-YYYYMMDD-HHMM.csv`, never the repo
  folder; exports the last saved state, so unsaved Inputs edits ask Save &
  Download / Download saved state / Cancel), **Upload** (pops up the
  copyable result incl. "Nothing new" on duplicates, then auto-starts
  Refresh stocks so values appear), and a
  **More ▾** menu holding the secondary
  actions **Paste rows** (clipboard TSV/CSV) and **Copy AI prompt**
  (ready-made screenshot-to-CSV prompt for any AI) — no Import broker CSV:
  it duplicated Upload (both accepted only template-shaped files), so it was
  deleted and the template is the one way in. Download = save-dialog each
  time, anywhere. Upload stays CSV (the human exchange format). Backups
  live in the Danger Zone tab, not here.
  The tab
  also carries a per-field broker guide (Schwab + Vanguard paths,
  CSV-export pointers, 1099-B note) plus a "Which broker export to start
  from" block with the exact Schwab (Positions → Cost Basis $ / Lot Details
  → export) and Vanguard (Cost basis → Unrealized/Realized → Show lot
  details → Export, top-right) steps, the template-only rule, the
  combine-ALL-accounts-into-one-file encouragement, and the standing
  caveats (Vanguard IRA blank cost is expected; 1099-B is the authority).
- **True-up test** — verify a fresh copy of the app reproduces your data:
  Save, then Template → Download Data (note open/closed counts,
  per-account values, liquid total, net worth). Fresh clone (no data files
  carried over) → install → run → confirm the empty state → upload the
  file via Upload. Press Refresh stocks in BOTH apps back-to-back, apply
  the same home value in the clone (Settings → Properties, or ☰ → Refresh
  home estimates), then compare: lots/shares/cost/counts must match exactly,
  liquid total and net worth must match. The template carries positions,
  not prices (the clone fetches its own) and not home value (set it
  identically in the clone).
- **Settings** (sidebar-bottom dialog, formerly the Profile sub-tab) — date of
  birth, SS amounts, Medi-Cal MAGI ceiling $/yr (blank = no cap derived),
  other annual income $/yr (W-2/pension), employer medical cover yes/no
  (MAGI section N/A when on), private insurance $/person/mo, after-65
  federal-tax-free AGI threshold $/yr, other gains + note, optional home
  purchase price, cap context note (shown next to the budget),
  RentCast API key (free Developer tier, pasted in by the user — an
  address-like value is refused, keys have no spaces or commas) and the
  Properties list (one address row present by default; blank-address rows
  never save; address + applied value + last estimate/source/date per
  property, Add/Remove; Redfin and Zillow enter through the manual applied
  value — check in the browser, type the number; no scrapers; the no-key
  Refresh popup offers an Open Settings button)
  (all blank by default — the user fills them in). Shows the computed
  spending radar (as of today): before-65 pool ÷ yrs, after-65 IRAs ÷ 20 +
  SS = all-in, realizable figure, age, turn-65 date. Plugin activation moved to the always-present Utilities page: its Plugins tab lists each discovered plugin (title, one-line description, checkbox) — checked = enabled; Save applies the change and the new sub-tabs appear, with each plugin’s write-back landing in the same save + recompute. Save/Cancel
  live in a fixed footer that never scrolls away; the dialog never exceeds
  the viewport height; **Export settings** / **Import settings** in the
  footer move the whole settings file (`settings-YYYYMMDD-HHMM.json`,
  profile.json format) to a clone — Import confirms first, validates the
  file, and applies nothing on error; lots and drift log are never
  touched.
- **Danger Zone** — red-styled data-management tab. Delete all data (with
  a backup-first warning, an inline Download Data button, and a
  type-DELETE confirmation) wipes portfolio.csv, profile.json (settings,
  cap, watchlist classes, RentCast key, properties), drift_log.csv,
  prices_cache.json, and accounts.json, returning the app to
  the fresh-install empty state; re-uploading restores the numbers. Needed
  because uploads upsert, never replace — delete-then-upload is the only
  clean dataset replacement. The tab also holds ALL backup controls in
  three rows, each with its status in front: **Set up backup folder**
  (folder path, or "not set"), **Run Backup** (last backup time, or
  "never" — one-click ENCRYPTED backup of the whole data set as a
  timestamped `backup-YYYYMMDD-HHMM/` JSON set into the remembered cloud
  folder; sets accumulate; passphrase asked every time, never stored),
  **Restore Backup** (lists the sets — pick one, retype the passphrase,
  confirm; everything decrypted and validated first, so a corrupt set or
  wrong passphrase errors plainly with current data untouched; offers to
  back up current data first when no set exists from today). Backup
  instructions sit in the same section. The top status row wraps instead
  of clipping, so long confirmations (e.g. the full backup folder path)
  always show in full, at any window width.
- **Feed one account** — the default Inputs view (see above): one taxable
  account at a time with its broker guidance and a "N required positions to
  go" countdown, then the next incomplete account. The full grid stays
  available via the guided panel's "Show all" (the single path — the header
  row carries no duplicate).

## Position lifecycle (Accounts page buttons + Coverage grid)

Record-keeping language throughout: this app places no orders and connects
to no brokerage — every action records something that already happened at
the brokerage.

- **Add position** — bank, account (existing or new + type), asset, shares,
  optional cost + acquired date.
- **Sold / Reduce** — records a sale: FIFO by default (oldest lots first,
  dateless last, one closed row per lot consumed), specific-lot override
  available.
- **Mark closed** — records a full sale; the row leaves holdings, enters
  realized gains. **Reopen** clears the sold fields (also possible inline).
- **Delete lot** — per-row, with confirmation; the only way rows disappear
  (uploads never delete).
- Recording a sale without a cost on file records the gain as **unknown** —
  the app never invents basis.

## Windows setup

1. Install Python 3.11+ from python.org (tick "Add python.exe to PATH").
   Check what you have first:
   ```
   python --version
   ```
   If it prints 3.11 or newer, continue. If it prints an older version
   (e.g. 3.9) but 3.11+ is also installed, use the launcher form:
   ```
   py -3.11 -m pip install -r requirements.txt
   py -3.11 portfolio_app.py
   ```
   If you have no Python, install 3.11+ from python.org first.
   Optional one-line variant for users with other Python tools — a venv
   still uses the base interpreter's version, so it does NOT fix an old
   Python (see the version check above):
   ```
   python -m venv .venv && .venv\Scripts\pip install -r requirements.txt
   ```
2. Open Command Prompt in this folder and run:
   ```
   pip install -r requirements.txt
   python portfolio_app.py
   ```
3. Open the ☰ menu (top right) and press **Refresh stocks**
   (Yahoo Finance). If the network fails, the app shows last-known
   prices from `prices_cache.json` and never crashes.

## Daily use

- **Record buys/sells**: use the Accounts page buttons (Add / Sold / Mark
  closed), edit the Inputs grid, or fill a template and upload it. Then
  press Refresh stocks on the Overview page (it also logs closes to
  the drift log).
- **Home value**: Settings → Properties (address + applied value per
  property; the applied value flows into Holdings, net worth and drift;
  Holdings shows one row per property). Check Zillow/Redfin in the
  browser and type the number — nothing is silently replaced. The
  RentCast key stays stored in Settings for a future fetch path. A stored key
  that looks like an address (typed into the wrong field before validation
  existed — the usual cause of a 401) is healed on load: moved to
  Properties as the home address when none exists, else cleared, with a
  status note; the fetcher itself never burns a call on an address-like
  key.
- **Drift log**: every Refresh stocks automatically appends today's close to `drift_log.csv` (upsert by date; skips weekends, like the old daily cron). No menu entry — refresh autos.
- **Cost basis**: fill cost + acquired date per lot (Inputs grid or
  template) to activate P&L, holding terms, and harvest rankings. Never
  invent basis — leave blank until you pull it from the broker.
- **Migration note (2026-11-02)**: `holdings.yaml` + `cost_basis.csv` were
  replaced by `portfolio.csv` + `profile.json`. The old files sit in a
  dated backup folder next to the app folder
  (`portfolio-app-backup-20261102`); delete it after a few confident runs.
- **Drift baseline**: derived, never hardcoded. The baseline is the drift
  log's year-start row (first row of the current year, else last row of
  the prior December) — the display renders that row's totals. Year-start
  prices for the standard YTD come from Yahoo history (first trading day
  of the year), cached per-year in `prices_cache.json` on Refresh. Both
  roll every January with no code edits; a fresh/empty log shows unknown
  drift, never a previous owner's numbers. With no logged closes yet, both
  chart copies (Overview + Diversification) show a plain "No drift data
  yet" note in the chart's place instead of epoch-zero dates.
- **Data files** (all gitignored, never committed): `portfolio.csv`
  (lots), `profile.json` (settings + policy inputs + user watchlist
  classes + RentCast key + properties),
  `accounts.json` (account registry — accounts exist independent of lots),
  `drift_log.csv`, `prices_cache.json` (prices + cached watchlist quotes +
  cached year-start prices), downloaded CSVs and settings exports.
  Encrypted backup sets live in the remembered CLOUD folder (not the repo).
  Delete-all wipes all five
  store files (the custom watchlist classes clear with the profile; the
  standard classes are fixed content in code and reappear regardless).

## Maintaining with Muse Code (Windows)

This is plain Python — open the folder in VS Code with Muse Code and ask
it to change views, add a tab, or adjust the standard. The logic lives in
`portfolio_calc.py` (no GUI code, testable headless); the window lives in
`portfolio_app.py` (CustomTkinter + embedded matplotlib).

## Safety

- NEVER executes trades. NEVER writes to Google Sheets. NEVER sends
  anything outward. The ONLY secret it ever asks for is the backup
  passphrase (typed at Backup, retyped at Restore — never stored, never
  logged, never in the repo; without it a set cannot be restored).
