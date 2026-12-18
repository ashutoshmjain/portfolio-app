# Web demo v4 — install copy: paste-in-Muse + Windows door

Status: OWNER-APPROVED 2026-12-18 — posted for Antigravity web.
Build only; deploy waits for the owner's word. Builder pulls
first, appends build summary before commit/push, one at a time.

## Why

The three-step install instructions read like things we are
telling the visitor. Replace with one paste block for the Meta
Muse main chat, setup options (Plaid automated vs manual
screenshots), the start-manual tip, and an independent Windows
app door. README already carries this copy; demo must match.

## Items

### Item 1 — How-it-works / install page copy

Replace the 3-step setup with:

- Heading: "Install — paste this in your Meta Muse main chat"
- Paste block (copyable, with copy button):
  "Clone https://github.com/ashutoshmjain/portfolio-app and
  render it as my private Retirement Portfolio Space, matching
  the layout of https://portfolio-demo-91672859639.us-east1.run.app/.
  Walk me through portfolio setup options: a) automated through
  Plaid accounts, or b) one account at a time — I provide
  screenshots of holdings, without account numbers, just account
  names (manual process). Tip: most people start manual, and
  when they see the benefit of a real-time connection, they set
  up Plaid."
- Privacy line: real portfolio belongs in your private Space,
  never in the repo or on a public page; repo is code only.
- "Or run it as an independent Windows app" section: same core,
  local on your PC, clone + pip install + python
  portfolio_app.py commands, data files gitignored, encrypted
  backup note.
- Final guide quest "Now make it yours" points at this paste
  block instead of the old 3 steps.

### Item 2 — Tests

Install page contains paste block, Plaid/manual options, tip,
Windows door; old 3-step wording gone; existing tests green;
sample safety and fence unchanged.

### Item 3 — Deploy (separate, owner word only)

Same Starter app/URL, free tier only, verify /, /install,
/healthz, compute, refresh, quests live. Report URL, shipped
files, quote outcome.

## Guardrails

Additive web copy only; desktop, portfolio_calc, README
untouched. No real data or keys anywhere. Persistent copyable
status messages.

## Build summary (2026-12-18)

**Scope built:** Items 1–2 (base commit `cc7e240`). Item 3 (deploy) is intentionally not executed — awaits owner word. `README.md`, `portfolio_app.py`, `portfolio_calc.py`, `plugins/`, `requirements.txt`, `.gitignore`, `.gcloudignore`, and `web_demo/sample_data/*` are untouched.

**Files modified:**

- `main.py` — Added `MUSE_PASTE_PROMPT` matching `README.md` and the spec verbatim. Replaced `render_install_page()`'s 3-step setup with the heading `"Install — paste this in your Meta Muse main chat"` (`#paste-prompt`), copyable `#muse-paste-block` with `#btn-copy-prompt` button, privacy line (`code only`, private Space), and the `"Or run it as an independent Windows app"` section (clone + `pip install -r requirements.txt` + `python portfolio_app.py`, gitignored `portfolio.csv`/`profile.json`, encrypted backup note). Enabled `include_js=True` on `/install` for the copy button. Updated the final quest `"Now make it yours"` and the `How This Works` CTA on `/` to point at `/install#paste-prompt` (removing all old 3-step wording).
- `web_demo/static/app.js` — Hoisted `copyText`, `pushStatus`, and `clearStatuses` above the `#initial-state` guard and wired `#btn-copy-prompt` to copy `#muse-paste-block` (Clipboard API with `execCommand` fallback) and show a persistent, copyable confirmation status message on `/install`.
- `web_demo/static/style.css` — Added `.paste-pre`, `.cmd-pre`, `.paste-actions`, and `.privacy-line` styles for the Meta Muse paste block and Windows command block.
- `tests/test_web_demo.py` — Updated `/install` and final-quest assertions to verify the paste block, copy button, Plaid/manual screenshot options, start-manual tip, privacy line, independent Windows app door, `/install#paste-prompt` final quest link, and removal of old 3-step wording (`three steps`, `3-step`, `Fork and clone`, `Ask Muse to render it`).

**Per-item status:**

- **Item 1 (How-it-works / install page copy):** Done — paste-in-Meta-Muse block with copy button, Plaid vs manual screenshot options, start-manual tip, privacy line, independent Windows app door, and final quest pointing at `/install#paste-prompt`.
- **Item 2 (Tests):** Done — 15/15 in `tests/test_web_demo.py`.
- **Item 3 (Deploy):** Not started — build only; awaits owner's word.

**Verification (Python 3.12.16, `DISPLAY` unset, no `customtkinter`/`matplotlib`/`yfinance` installed):**

- `node --check web_demo/static/app.js`: **OK**.
- `env -u DISPLAY python3 -m unittest tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v`: **27/27 passed** (15 web demo, 9 rebalance account, 3 refresh progress).
- `tests/test_plugin_loader.py`: **4/6 passed**; 1 failure + 1 error solely because `plugins/medical.py` imports `customtkinter` at top level (unchanged from baseline).
- `tests/test_medical.py` and `tests/test_prompt11.py`–`test_prompt14.py` (96 tests): untouched; require `customtkinter` to import.
- `gcloud meta list-files-for-upload --quiet`: **8 files, 208,168 bytes** (~203 KiB uncompressed, well under the 1 MiB target and 250 MiB Starter compressed cap): `portfolio_calc.py` (98,063 B), `main.py` (57,989 B), `web_demo/static/app.js` (33,211 B), `web_demo/static/style.css` (16,328 B), `web_demo/sample_data/portfolio.csv` (1,001 B), `web_demo/sample_data/profile.json` (785 B), `web_demo/sample_data/drift_log.csv` (549 B), `web_demo/sample_data/prices_cache.json` (242 B).
