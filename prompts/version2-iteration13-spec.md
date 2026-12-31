# Version 2 Iteration 13 Spec — parity causes found Dec 30, 2026

Standing: save prompts/version2-iteration13-spec.md; summary before push; demo parity+deploy; Space parity Brownie after; do not tag — owner test/backup/tag v2.0.0 after.

## Evidence 18:41 PT match
Net/liquid/home/dividends/MAGI/Net Draw/liquidity match Space vs app. Space net $4,123,791 score 94.8.

## Causes diagnosed by Brownie in code
1. Allocation: app TICKER_BUCKET lacks TBIT (ARKB present) → TBIT $35,955 falls to Equities. BTC app 3.8% vs Space 4.71%, Equities 52.7 vs 51.85. Fix TBIT→BTC bucket everywhere incl demo/sample/Guide; regression test.
2. Drift: app standard YTD formula cash sleeve 0.15*(0.05*days/365) and year-start prices source differ Space logged standard. App drift −0.5pp standard implied $4,147,660 vs Space −0.21pp $4,133,187. Align standard formula/inputs exactly Space: state formula in Guide, same year-start prices, same cash term. Acceptance drift −0.21pp allocation 4.8 score 94.8 at same prices.
3. Capacity liquid79 app $5,052,775 vs Space $5,025,574: trace bucket classification (TBIT growth equities 6% vs BTC 8% is wrong direction — find real cause: STRC share/effective cash, tax/RMD timing). Report year-by-year first divergence, align model Space.
4. MAGI cash+cap app $93,820 wrong: app realizable = cash + headroom*pool_value/pool_gain; Space cash+remaining cap = $91,557+$1,073=$92,631. Rename/redefine to Space derivation exactly, label math.
5. Backup prune: old backup still listed after iteration12 — prune on new backup and list only latest .rpb, rendered proof.
6. Sign format: parentheses vs minus one convention everywhere.
7. Tax PV basis split his-call from iteration12: align FI Tax claim to Capacity tax (incl IRA/RMD) or label basis — owner call in spec review, default align Capacity.

Acceptance same-price parity score/net/drift/allocation/capacity within $1 rounding; suite green explicit skip; demo deployed.
