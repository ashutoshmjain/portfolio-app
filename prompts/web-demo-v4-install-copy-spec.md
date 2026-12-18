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
