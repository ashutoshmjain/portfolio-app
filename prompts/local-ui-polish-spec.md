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
