# Version 2 Iteration 12 Spec — v2 close: drift sign, allocation tooltips, Net Draw, review defects

Standing: save prompts/version2-iteration12-spec.md; mock prompts/version2-iteration12-mock.html sample-only; append summary before push same commit; demo parity+deploy; Space parity by Brownie after build for shared items (Net Draw heading both); do not tag/release — owner Windows test, backup, then tag v2.0.0 closes v2. Security/login v3 untouched.

## Evidence (owner Dec 30, 2026)
App vs Space FI gap was stale app data/settings, fixed by Space CSV+settings import; app score 94.8, net $4,126,146, ARKB duplicate deleted, address fixed 485 W Bonaventure Ave, Mountain House, CA.

## Confirmed bugs
1. Drift YTD sign: Actual -8.8% vs Standard -8.6% displayed wrong sign/header, double parens. Fix signs everywhere, single parens negative, header matches panel. Test negative/positive.
2. Allocation chart tooltips $0/0.0pp. Fix real $ and pp values, rendered hover test.
3. Capacity/Expenses heading: simply "Net Draw" on BOTH app and Space, headings legible; gross column labeled clearly; reconcile $75,668 vs $75,667 rounding (one rounding rule, totals foot).

## Review defects
4. Missing Liquidity/Allocation explainers — add small-font logic like FI Score lines.
5. Define true cash in FI Score why text.
6. Terminology: STANDARD vs Standard vs Target one term; Medi-Cal casing consistent.
7. Setup buried in How This Works — surface Setup nav/section.
8. Sticky banner covering headings — offset scroll margin.
9. Explainer contrast — readable both themes, render check.
10. Stale Last backup label vs restore list — derive from actual backups.
11. Expenses hard-coded $1,000/person/mo text — live input value; chart gross vs net tooltip labeled; zero legend entries hidden.
12. Drift gap labels overlap — stagger/clamp rendered proof; no-interpolation line across gaps.
13. After-65 AGI $119,771 vs $63,000 threshold: label purpose (IRMAA/tax guardrail, not tax-free), warning state when above; threshold editable, his call keep/change value — do not change default.
14. Cash+gains cap derivation shown (cash + remaining cap math).
15. Price precision consistent; BTC quantity comma/format.
16. Wording full-time / till consistent.
17. Destructive buttons styled/warned consistently (Erase/Delete).
18. Account casing display preserved canonical.

## His-call, do not decide
- Tax PV app $54,566 vs Space $121,441 model diff — report cause in build summary, no model change without owner word.
- Dividends panel $7,173 vs tax input $6,744 — flag, no auto-sync.

## Acceptance
Owner data: drift signs correct, allocation tooltips real, Net Draw both surfaces, score/net unchanged 94.8/$4,126,146 quote timing aside. Suite green explicit skip only, rendered desktop+390px, demo deployed.

## 19. Duplicate inputs (owner Dec 30, 2026)
"Why do we have same input in two places?" Home address + home value editable in Setup (How) and Home value form (Holdings). One source of truth, one editable place, other display-only/removed. Audit all duplicated inputs (address, home value, SS monthly vs yearly, etc.) dedupe, list in build summary.

## 20. Dividend backup clarity (owner Dec 30, 2026)
Verified: fetched yields stored in prices_cache.json (backed up with prices); overrides+character in profile/settings (backed up); amounts computed, not stored. Backup explainer+banner must state this explicitly with counts. Dividends panel fetched-vs-override badge per ticker; blank yield unambiguous (? = unavailable, fetch on Refresh).

## 21. Only latest backup (owner Dec 30, 2026)
"We dont care for the older backups .. keep only last backup - this is not a version control system - less confusion is better." New backup prunes older .rpb, restore list shows one, no backward-compat for old formats. Audit other version-like lists same principle.

## Investigation history (full, Dec 30, 2026)
- App FI 89 vs Space 95.3 gap: root cause stale app data/settings, not model. Fixed by Space CSV+settings import; app score 94.8, net $4,126,146.
- ARKB duplicate lot deleted (TBIT canonical), address fixed 485 W Bonaventure Ave, Mountain House, CA.
- Backup backup-20261230-1120 taken before iteration.
- Owner decisions: drift sign + allocation tooltips real bugs fix; Net Draw heading app+Space; dedupe duplicate inputs; dividend backup verified in code (yields prices_cache, overrides settings, amounts computed) explainer+badge; keep only last backup, prune backup-*.rpb after new backup verifies.
- Open his-call: tax PV app $54,566 vs Space $121,441; dividends $7,173 vs tax input $6,744; $63K after-65 AGI threshold keep/change.
- Input tokens cheap, output expensive: this spec is deliberately complete to minimize iterations. Builder: read all, implement all numbered items in one pass, report concisely.
