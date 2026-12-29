# Version 2 Iteration 8 Spec — Travel category, MAGI section, label parity, quote-refresh resilience

Standing instructions: save at `prompts/version2-iteration8-spec.md`; append build summary BEFORE commit/push, same commit; demo parity + deploy; Space parity by Brownie after build; do not tag/release; security/login v3 do not build.

## Evidence (owner Dec 29, 2026)
- Overview headline circled: should read "Net worth"; left-pane "Overview" fine.
- Finer-details review: label drift app/Space/demo, no data defect.
- New Travel expense category $10,000 default, inflates; Living default $50,000; total $60,000 unchanged.
- Drop Rough Cut; keep MAGI detailed section below Drift in left panel; Overview headroom card stays as snapshot.
- App Refresh quotes: "Failed to fetch" banner Dec 29 (screenshot), quotes stuck Dec 28 18:43. Iteration 7 added sequential per-ticker Yahoo yield fetch inside refresh.

## 1. Travel expense category
- Sixth bucket: Living, Travel, Education, Medical, Property tax, Mortgage (+ Tax line).
- Defaults: Living $50,000/yr, Travel $10,000/yr, both inflate at expense inflation.
- Migration: stored living $60,000 with no travel field → Living $50,000 + Travel $10,000 (split, total unchanged, persistent notice). Other stored living values: keep living, Travel default $10,000 only for fresh/sample; never silently change totals for non-60K stored data — if living != 60000 and no travel field, travel $0 with notice to set it. Sample data Living 50K + Travel 10K.
- Chart stack + legend, table column, edit form field, settings JSON `travel_annual`, old settings import clean, Capacity/MC unchanged totals for owner data (2027 net $75,668).

## 2. Drop Rough Cut, MAGI section below Drift
- Remove Rough Cut nav + panel (capacity rows gone; Capacity panel is the detailed view).
- New nav order: Overview, Expenses, Capacity, Liquidity, Holdings, Dividends, Allocation, Drift, MAGI, Upload, Backup, How This Works.
- MAGI panel: Gains Headroom & MAGI detail (headroom, annual cap, realized YTD, MAGI vs ceiling, status, after-65 AGI line labeled with purpose or removed if unexplained), Medi-Cal opportunistic note.
- Overview Gains headroom card stays, qualified label "Medi-Cal gains headroom", "of the $5,092 cap (Medi-Cal)".
- Guide/How updated: no Rough Cut references; MAGI section described.

## 3. Label parity (app + demo; Space mirrored by Brownie)
- Headline "Net worth — $X"; nav Overview unchanged; delete duplicated Liquid·Home right-note.
- Never bare "Gains headroom": Medi-Cal vs 0% federal qualified everywhere.
- Nav = panel titles: Expenses panel "Expenses" (subtitle Expense Projection allowed), Capacity, Liquidity, Holdings, Dividends, Allocation, Drift, MAGI.
- Casing: Medi-Cal; Tax (drop "(guess)" or keep both surfaces same — pick "Tax"); Drift signed pp (+0.0pp); Liquid one term.
- Chart y-ticks round ($100K/$200K/$300K), age-65 marker labeled.
- "Realizable now" renamed plainly in MAGI panel (e.g. "Cash + remaining gains cap").

## 4. Quote-refresh resilience
- Diagnose "Failed to fetch": refresh must never die silently. Yield fetch must not block/fail quote refresh: parallel or capped total budget (e.g. 10s), per-ticker timeout ≤3s, failures keep last-known yields.
- Progress on Refresh button (existing long-task rule: live %, async, status reattachable) or at minimum busy state + persistent result message with counts/errors, never bare "Failed to fetch" — message names cause (engine unreachable / Yahoo timeout / partial).
- Test: simulated yield endpoint hang/failure → quotes still refresh, message reports yields kept last-known; simulated quote failure → last-known prices, clear message.

## Acceptance
- Owner data: 2027 Living $50,000 + Travel $10,000, net $75,668 unchanged; Capacity unchanged modulo quotes.
- No Rough Cut anywhere (nav/panel/Guide/demo); MAGI below Drift; Overview headroom card present.
- Headline Net worth; label sweep verified rendered desktop + 390px.
- Refresh quotes succeeds with yields populated or clear partial message; hang simulation test green.
- Suite green, explicit PyYAML skip only; demo deployed live checks.

## Out of scope
Security/login v3, auto-log close, ARM, Roth conversions, signing/Store, macOS/Linux.

## 5. FI Score (gamification, owner Dec 29, 2026)
Mock: prompts/fi-score-mock.html (sample figures only).
- Overview: score summary below top four cards — big score /100, verdict, Monte Carlo success badge (confidence only, not in score), link to FI Score panel.
- Separate FI Score panel (nav after Overview) detailing each category: weight, points granted, bar, one-line why (funded fraction / paid fraction / drift pp / years liquidity / income coverage).
- 10 weighted items total 100, ordered: Living & groceries 20, Medical 15, Mortgage 15, Education 10, Liquidity 10, Allocation/drift 10, Cash flow 5, Tax 5, Property tax 5, Travel 5.
- Provisioned buckets: funded fraction of lifetime bucket cost (Expense Projection cumulative, discounted consistently — document formula in Guide) × weight, capped at weight; no need (education none, no mortgage) = full weight.
- Mortgage: paid fraction × 15 (70K/100K paid = 10.5); inputs original balance + current balance, default no mortgage = 15.
- Liquidity: years of net expenses in Available-now pool, 5+ years = 10, linear below.
- Allocation/drift: exactly STANDARD performance (drift 0pp) = 5/10; above standard 6–10 scaled by pp ahead (cap +5pp = 10); below standard under 5 scaled by pp behind (floor 0 at −5pp).
- Cash flow: (dividends MAGI-countable + pension + SS when applicable) / (living+travel) × 5 capped.
- Verdict bands: 90+ FI Achieved, 75+ On Track, 60+ Building, below At Risk.
- Deterministic, formula in Guide with worked mean example (~60.5 average household). Demo sample score populated. Space parity by Brownie.
