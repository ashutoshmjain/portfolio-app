# Version 2 iteration 3: lot identity + equivalence quirks

## Standing instructions
Spec at `prompts/version2-iteration3-spec.md`; append build
summary BEFORE commit/push. Evidence: owner screenshots
2026-12-26 16:56-17:01 PT, FI Math 2.0.0 vs Space.

## Defects
1. Lot identity (critical): Space CSV import 28 updated,
   5 inserted duplicates (VTI/GLD/NVDA/ANT/BTC doubled).
   Lot key includes cost/date; blank cost/date must match same
   account+ticker lot. Cost is attribute, not identity.
   Identity: account + ticker + acquired date when both known;
   blank fields match and fill, never duplicate. Ambiguous
   multi-lot same ticker: match by shares, else warn persistently
   and skip, never silently insert duplicate.
   Acceptance: Space CSV import 33 updated, 0 inserted.
2. Overview cards align with Space: MAGI box on top; post-65
   guardrail moves to Rough Cut (Space layout wins).
3. Expenses tax 2027: app $2,394 vs Space $2,491 — reconcile
   tax model to Space exactly on identical inputs.
4. Monte Carlo: app 99.4%/$5.08M median vs Space 98.4%/$4.21M
   same seed/inputs — align RNG/model; report both.
5. Drift chart: actual solid straight decline after last logged
   close still drawn; logged closes only, dotted gap connector,
   gap label never clipped at chart edge.
6. Settings JSON import blanked home purchase price again
   despite iter2 never-blank — find path, fix, test.
7. Allocation deviation/rebalance colors: one consistent
   meaning (over = trim, under = add), no green/red flips.
8. norm_id strip all whitespace ("Cash App" = "cashApp").
9. Address typo is stored data ("Mountain Hose") — no code
   change; owner edits. Do not hardcode.
10. Wipe/reset data (owner 2026-12-26): no way to clear app
    and re-upload CSV+JSON clean. Add Backup-panel
    "Erase all data" with typed confirmation, persistent
    result; fresh state = Get Started empty dashboard.
    Encrypted backups in folder untouched.
11. Upload and Backup are separate sections/panels (owner
    2026-12-26). Upload section explains CSV + settings JSON
    templates (columns/fields, sample files link) and hints:
    easiest path is an AI chatbot — show screenshots of bank/
    brokerage accounts (hide account numbers if privacy
    maximalist), ask AI to cast CSV + settings in template.
    Backup section: encrypted .rpb + restore only.
12. Withdrawal plan (owner 2026-12-26): IRA withdrawals pushed
    to 75+ RMD only, taxable-first. Medi-Cal opportunistic,
    never constrains living. Minimize federal tax: other
    income ~$30K + LTCG up to 0% federal threshold (~$98K
    taxable MFJ indexed); cap yearly gains realization at
    0% band as long as possible. AGI-guardrail IRA drawdown
    variant evaluated in Space (+$48K today's dollars at 80)
    and rejected as unnecessary complexity — do not build.

## Acceptance
Owner: restore, import Space CSV+JSON, 33/0, totals unchanged,
Overview/Expenses/Capacity/MC match Space, drift honest.
Full suite green no silent skips. Demo parity + deploy.
Do not tag/release.
