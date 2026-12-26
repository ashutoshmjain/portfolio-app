# Local app UI polish: collapsible nav, Backup alignment, folder picker, plain wording

## Standing instructions
1. Save this spec into the repo at `prompts/local-ui-polish-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Owner findings (2026-12-25, installed Electron app screenshot)
1. Left pane must collapse for split-screen use.
2. Upload template CSV card misaligned vs Download card in Backup.
3. "Local only · 127.0.0.1" top-left reads like a block/error.
4. Backup folder needs a dropdown/picker to choose the folder
   (typing a path + placeholder confusion: restore showed
   "(no backup sets in folder)" because folder was never saved).

## Fix requirements
1. **Collapsible left nav:** toggle button (explicit label/icon +
   tooltip), collapsed = narrow icon rail or fully hidden with
   floating reopen button (builder's call, document); state persists
   (localStorage); works at split-screen ~960px and full width;
   keyboard accessible; scrollspy keeps working; Refresh/theme
   reachable in both states.
2. **Backup cards alignment:** Download and Upload cards same grid
   row, equal height, aligned tops/buttons at desktop; stack cleanly
   narrow. Audit whole Backup panel grid.
3. **Plain wording:** replace "Local only · 127.0.0.1" with
   "Private — data stays on this computer" (or equivalent plain
   line); IP only in How This Works technical note if anywhere.
4. **Folder picker:** native folder chooser — Electron dialog
   (`dialog.showOpenDialog` via preload IPC, contextIsolation kept)
   in installed app; browser mode fallback: detected cloud folders
   dropdown (Google Drive/OneDrive/Dropbox common paths) + manual
   path entry. Choosing/saving folder immediately lists backup sets
   for restore; placeholder never masquerades as a set folder;
   unset state says "Choose your backup folder" plainly.
5. Surfaces: local web UI + Electron; demo parity for 1–3 where
   applicable (demo Backup stays honest sample-only). FOR-MUSE.md
   updated. Tests: nav toggle/persist, grid alignment classes,
   wording, folder-picker IPC contract + fallback, full suite green.
   Owner GUI check is acceptance.

## Out of scope
- Data model, backup format, Microsoft Store packaging.

## Screenshot audit additions (owner screenshots, 2026-12-25 20:01 PT)
6. **Empty/first-run state:** Overview shows "— -", placeholder
   $25,000 gains cap, "UNDER by $63,000", green WITHIN with zero
   data — misleading verdicts. Empty state must guide: restore
   backup / upload CSV / add holdings; suppress MAGI verdicts,
   headroom, guardrail until setup+data exist. Inconsistent
   "-"/"--" placeholders unified.
7. **Drift warning duplicated** on Overview and Drift, and says
   "Danger Zone → Drift baseline" — no Danger Zone in this UI;
   wording points to Drift panel seed form; show once (Drift) with
   Overview linking to it.
8. **Content column:** panels cap ~1050px leaving right third empty
   on wide windows — center the capped column (do NOT widen;
   cap is deliberate for split-screen/mobile readability).
9. **Allocation chart empty state:** red STANDARD bars render with
   no holdings, deviation -15/-35pp red — chart must label
   Actual vs Standard and show no bars/deviation verdicts when empty.
10. **Holdings forms:** placeholders (Schwab/Trust/VTI or CASH_USD,
    123 Main St) read as entered values — style placeholders
    distinctly; Register-new-account card half-width with dead space
    beside it; Home value card large empty bottom — grid audit.
11. **Backup overflow:** Upload card extends beyond panel right
    edge; Download card huge empty bottom; native "Please fill out
    this field" tooltip on restore passphrase — custom persistent
    validation messages instead.
12. **Setup defaults:** MAGI ceiling prefilled 25000, family size
    blank, derive unchecked, DOB placeholder — first-run setup
    prompts explicitly; no silent placeholder economics.
13. **Quotes status:** "Quotes: cached" with no date — show as-of
    date/time or "no quotes yet — Refresh".


## Design vision (owner, 2026-12-25)
One layout, three widths: single capped content column +
collapsible left nav serves full desktop, split-screen (~960px),
and mobile with no separate mobile design to maintain. Every UI
change is checked at all three widths; capped column stays capped,
centered on wide windows. This is the layout that ships to the
Microsoft Store (Windows-first) and later to other OSes unchanged.

---

## Build summary (2026-12-25)

### Implemented
1. **Collapsible persisted left nav + centered capped column (Items 1, 8, Design Vision):**
   - `local_web/index.html`, `local_web/style.css`, `local_web/app.js`: added collapse toggle (`#btn-nav-toggle`, `«` with tooltip & `aria-expanded`) and sticky collapsed utility bar (`#collapsed-bar`) with reopen button (`#btn-nav-reopen`, `☰ Menu`), active scrollspy section label, synced Theme selector (`#theme-select-collapsed`), Refresh quotes button (`#btn-refresh-collapsed`), and quotes as-of stamp. State persists in `localStorage` (`rp_local_nav`) with pre-paint `<head>` restoration (no flash).
   - Capped `.main` at `max-width: 1050px` centered inside `.main-wrap` (`margin: 0 auto`) so wide desktop windows center cleanly without widening; split-screen (~960px) and mobile (≤700px) share the exact same layout with zero horizontal overflow.
   - **Demo parity (Item 5):** applied collapsible persisted left nav (`portfolio_demo_nav`) + centered 1050px capped column to `main.py`, `web_demo/static/style.css`, and `web_demo/static/app.js`; updated `FOR-MUSE.md`.
2. **Backup alignment, overflow fix, and custom persistent validation (Items 2, 11):**
   - Switched `.two-col` and `.action-grid` to `repeat(2, minmax(0, 1fr))` with `min-width: 0` on cards/inputs so `<input type="file">` never overflows past the Backup panel right edge.
   - Unified Download CSV and Upload CSV cards (and Run/Restore backup cards) with `.equal-cards` + `.backup-card` flex column layout so tops and bottom buttons align cleanly at desktop and stack cleanly narrow.
   - Added `novalidate` on all forms with persistent, copyable inline validation messages (`.form-msg[role="alert"]`), replacing transient native browser tooltips.
3. **Plain privacy wording (Item 3):**
   - Replaced `"Local only · 127.0.0.1"` in the sidebar with `"Private — data stays on this computer"`. Loopback `127.0.0.1` + token note remains only in **How This Works**.
4. **Native Electron folder picker + browser cloud-folder dropdown fallback (Item 4):**
   - `electron/preload.js` & `electron/main.js`: exposed narrow `window.portfolioDesktop.chooseBackupFolder()` via `contextBridge` (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`) backed by `ipcMain.handle("portfolio:choose-backup-folder")` + `dialog.showOpenDialog`.
   - `local_app.py`: added `_detect_cloud_folders()` (Google Drive / OneDrive / Dropbox / iCloud Drive / Documents) in `dashboard.backup.suggested_folders`.
   - `local_web/`: shows native **Choose folder…** button in Electron, detected cloud-folders dropdown + manual path in browser mode; choosing/saving immediately refreshes restore sets; unset state clearly displays `"Choose your backup folder"` and `"Choose your backup folder first"`.
5. **Empty/first-run state, setup defaults, drift dedupe, allocation chart, placeholders, quotes as-of (Items 6, 7, 9, 10, 12, 13):**
   - `local_app.py` & `local_web/app.js`: added `empty_state` (`is_empty`, `setup_configured`) detection. Empty first-run state shows a Get Started guide (Restore backup / Upload CSV / Add holding / Complete setup), suppresses misleading MAGI `WITHIN` / `UNDER by $63,000` / `$25,000` verdicts, unifies unknown placeholders to `—` (with `$0` totals when empty), and leaves first-run Setup fields blank with an explicit prompt instead of silently prefilling `25000` / `63000`.
   - Drift baseline notice rewritten in `local_app.py` to point to `Drift → Seed / edit Jan-1 drift baseline` (never `"Danger Zone"`), rendered once in the Drift panel while Overview's Drift card links directly to `#drift`.
   - Allocation panel suppresses `-15.0pp` / `-35.0pp` red deviations and red STANDARD bars when empty, and renders an explicit **Actual** vs **Standard** legend when populated.
   - Holdings forms: distinct muted italic `input::placeholder` styling; `Add holding` full-width; `Home value` and `Register new account` paired in an equal-height 2-column grid with no dead space.
   - Quotes status: uses `price_meta.as_of` (falling back to `prices_cache.json` mtime `YYYY-MM-DD HH:MM` if cached without `as_of`), or displays `"Quotes: no quotes yet — Refresh"` when empty.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py local_app.py`: pass.
- `node --check electron/main.js electron/preload.js electron/data_migration.js electron/engine_spawn.js electron/build_win.js local_web/app.js web_demo/static/app.js`: pass.
- Full test suite (`tests/test_local_ui_polish.py` + all 8 existing suites): **68 tests ran, all OK**.
- Playwright 3-width verification passed at **1440×900** (desktop), **960×800** (split-screen), and **390×844** (mobile) in both expanded and collapsed nav states: zero horizontal overflow, centered ≤1050px content column, aligned equal-height Backup cards inside panel bounds, persisted nav collapse across reload, empty-state verdict suppression, drift notice dedupe, and custom persistent validation.

