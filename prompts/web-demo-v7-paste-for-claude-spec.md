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
