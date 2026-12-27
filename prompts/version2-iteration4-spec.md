# Version 2 iteration 4 spec

Standing: save at prompts/version2-iteration4-spec.md; append
build summary before commit/push. Demo parity + deploy.
Do not tag/release.

Evidence: owner screenshots 2026-12-27 (app equivalence
33/0 passed; demo How duplication). Space mortgage built
first; Space How restructured first.

1. Mortgage fifth expense category (Space parity): balance,
   rate %, term options 30/20/15/10 fixed with live monthly
   P&I preview, ARM note 5/7/10 adjusts not modeled,
   amortization, payoff year, total interest, payment fixed
   nominal never inflated, Capacity net worth nets remaining
   balance, MC included, settings JSON round-trip, default
   $0 figures unchanged. Sample persona may carry a mortgage
   so demo shows it; samples reproduce demo.
2. STRC yield in Cash bucket (Space parity): editable 10%
   ROC yield on STRC portion, idle cash at cash rate,
   effective cash growth labeled. Acceptance capacity
   matches Space $5,274,714 at owner inputs.
3. Status messages: persistent, copyable, visible wherever
   user is (sticky banner until dismissed), never hidden
   at top after nav click. App + demo.
4. Sample templates link exact GitHub folder URL:
   https://github.com/ashutoshmjain/portfolio-app/tree/main/sample-data
   Verify live, no broken relative link. App + demo + README.
5. How This Works parity: app gains Space's full guide text.
   Demo: ONE How section (remove duplicate / Live guide
   quests — owner: pretty useless), subheadings Install
   (GitHub Release), Guide (full text), Opinionated
   framework: standardized allocation hunting most
   diversified; no bonds, bonds are dead; major expense
   brackets; sweat the IRA to 75; taxable-first; 0% LTCG
   band; Medi-Cal opportunistic.
6. Drift gap labels never overlap (stagger/clamp).
7. Erase panel text wraps cleanly, one line instruction.

Acceptance: equivalence still 33/0; capacity/MC match Space
at same inputs/seed; mortgage test $400K 6.5% 30yr =
$2,528.27/mo payoff 2056; links verified live; suite green
no silent skips; demo deployed.
Out of scope: ARM adjustment modeling, Roth conversions,
signing/Store, macOS/Linux, security/login lock (Nostr
sign-in design parked for version 3, owner 2026-12-27).
