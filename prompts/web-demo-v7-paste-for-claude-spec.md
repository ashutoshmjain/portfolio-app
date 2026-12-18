# Web demo v7 — paste prompt reads FOR-MUSE.md (folded work)

Folded from 2026-12-18: README paste prompt now tells Muse to
read `FOR-MUSE.md` before rendering; the demo's own paste block
(`MUSE_PASTE_PROMPT` in `main.py`) still lacks that line. Parity
is otherwise reached — this is the sole divergence.

## Item 1 — paste prompt alignment

Change `MUSE_PASTE_PROMPT` in `main.py` to match README verbatim:

```
Clone https://github.com/ashutoshmjain/portfolio-app, read
FOR-MUSE.md, and render it as my private Retirement Portfolio
Space, matching the layout of https://retirement-portfolio.cloud.run/.

Walk me through portfolio setup options:
a) automated through Plaid accounts, or
b) one account at a time — I provide screenshots of holdings,
without account numbers, just account names (manual process).

Tip: most people start manual, and when they see the benefit of
a real-time connection, they set up Plaid.
```

Keep using `REPO_URL` / `DEMO_URL` constants. Nothing else
changes: layout, theme, mobile, quests, sample data untouched.
README, FOR-MUSE.md, portfolio_app.py, portfolio_calc.py
untouched.

## Item 2 — tests + verification

- Update/add test asserting `/install` paste block contains
  "read FOR-MUSE.md" and the canonical demo URL, and no stale
  wording.
- Headless tests green; node --check app.js.
- Append build summary to this spec in the same commit; commit,
  push.
- Deploy in the same pass (owner approved 2026-12-18): existing
  Antigravity Starter app, canonical URL
  https://retirement-portfolio.cloud.run/ (default .run.app stays
  active), free Starter tier only — stop and report if billing or
  upgrade is requested. Ship only the .gcloudignore fence.
- Verify live after deploy: /, /install (paste block says "read
  FOR-MUSE.md" and names retirement-portfolio.cloud.run),
  /healthz, one /api/compute round-trip. Report commit SHA, test
  results, deployed URL, shipped files.

## Build summary (2026-12-18)

**Scope built:** Items 1–2 (base commit `954dbbf`).

**Files modified:**

- `main.py` — Updated `MUSE_PASTE_PROMPT` line 1 to match `README.md` verbatim (`Clone {REPO_URL}, read FOR-MUSE.md, and render it as my private Retirement Portfolio Space, ...`), keeping `REPO_URL` and `DEMO_URL` (`https://retirement-portfolio.cloud.run/`) constants.
- `tests/test_web_demo.py` — Added assertions in `test_pages_and_muse_install_framing` confirming `/install` contains `"read FOR-MUSE.md"` and does not contain the stale `"portfolio-app and render it"` wording (alongside existing canonical `DEMO_URL` and paste-block assertions).
- `prompts/web-demo-v7-paste-for-claude-spec.md` — Appended this build summary.

**Untouched:** Layout, theme, mobile CSS/JS (`web_demo/static/*`), quests, `web_demo/sample_data/*`, `README.md`, `FOR-MUSE.md`, `portfolio_app.py`, `portfolio_calc.py`, `plugins/`, `requirements.txt`, `.gitignore`, and `.gcloudignore`.

**Verification (Python 3.12.16, `DISPLAY` unset, no `customtkinter`/`matplotlib`/`yfinance` installed):**

- `node --check web_demo/static/app.js`: **OK**.
- `env -u DISPLAY python3 -m unittest tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v`: **32/32 passed** (20 web demo, 9 rebalance account, 3 refresh progress).
- `tests/test_plugin_loader.py`: **4/6 passed** (1 failure + 1 error from `plugins/medical.py` importing `customtkinter` — unchanged baseline).
- `gcloud meta list-files-for-upload --quiet`: **8 files, 223,624 bytes** (~218 KiB uncompressed; `FOR-MUSE.md` excluded by default-deny `.gcloudignore` fence): `portfolio_calc.py` (98,063 B), `main.py` (59,160 B), `web_demo/static/app.js` (38,083 B), `web_demo/static/style.css` (25,741 B), `web_demo/sample_data/portfolio.csv` (1,001 B), `web_demo/sample_data/profile.json` (785 B), `web_demo/sample_data/drift_log.csv` (549 B), `web_demo/sample_data/prices_cache.json` (242 B).
