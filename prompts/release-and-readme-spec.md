# GitHub Release installer (Actions) + README doors

## Standing instructions
1. Save this spec into the repo at `prompts/release-and-readme-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Owner direction (2026-12-25)
"can we have the exe file downloadable on github?" — recommended way:
GitHub Actions builds installer on tag, attaches to Release.
"and then write the readme" — README rewritten for a normal user
landing from GitHub, not only developers/Muse users.
Pitch (owner words): data local, no crappy ads, no in-app purchase.
Windows-first, rock-solid where owner tests daily; Microsoft Store
is the ultimate goal — release pipeline should be reusable for MSIX.

## A. Release workflow (.github/workflows/release-windows.yml)
- Trigger: tag `v*` (and workflow_dispatch for dry runs without
  publishing a release).
- Runner: windows-latest. Steps: checkout, Python 3.11+, Node LTS,
  `pip install -r requirements.txt pyinstaller`, `cd electron`,
  `npm ci` (or install), `npm run dist:win`.
- Verify installer exists in electron/dist; compute SHA256, include
  in release notes + as `.sha256` asset.
- Create GitHub Release for the tag with installer exe + sha256
  attached; notes: what it is, SmartScreen unsigned note
  (More info → Run anyway), data-stays-local line, system needs.
- Version in electron/package.json must match tag (fail loudly on
  mismatch). No secrets beyond GITHUB_TOKEN. Unsigned by design
  until Microsoft Store signing.
- Tests: workflow YAML validity + version-match logic where
  testable headless; full suite green. First real tag run is owner
  acceptance (builder cannot run Actions).

## B. README rewrite (user-first doors)
Order and content:
1. Title + one-line pitch: retirement portfolio on your own
   computer — data never leaves it, no ads, no in-app purchases,
   no account.
2. **Download for Windows** (door 1): Releases link, install steps,
   SmartScreen note, first-run Get Started (restore backup / upload
   CSV / add holdings), where data lives, encrypted backup.
3. **Sample demo** link (synthetic data, live guide).
4. **Muse Space** (door 2): existing paste prompt + FOR-MUSE.md,
   Plaid/manual options — unchanged in meaning.
5. **Build from source** (door 3, developers): PowerShell-safe
   commands, prerequisites, browser/Tkinter dev modes.
6. How it works / method / STANDARD / drift (fix stale
   "Danger Zone → Drift baseline" → Drift panel seed form),
   one-layout-three-widths design note, privacy/safety, license/
   no-warranty. Repo-is-method story retained.
- No owner figures, no screenshots with real data; sample/demo
  imagery only if any.

## Acceptance
- Workflow file valid; dry-run path documented.
- README doors in order, links correct (Releases, demo, FOR-MUSE),
  no stale Danger Zone, pitch up top.
- Full suite green. Owner tags v1.0.0 → Actions builds → exe
  downloadable from Releases → fresh install works: acceptance.

## Out of scope
- Code signing certificate, Microsoft Store submission/MSIX
  (later spec), macOS/Linux releases, auto-update.

---

## Build summary (2026-12-25)

### Implemented
1. **Part A — Windows Release Workflow (`.github/workflows/release-windows.yml`, `electron/check_release_version.js`):**
   - Triggers on `push` tags matching `v*` (publishes GitHub Release) and `workflow_dispatch` (dry run — builds, verifies installer + SHA256, and uploads workflow artifacts without publishing a release).
   - Runs on `windows-latest` (`pwsh`) with `permissions: { contents: write }` using built-in `GITHUB_TOKEN` only (no signing or extra secrets).
   - Steps: checkout, Python 3.12, Node.js 22, tag vs `electron/package.json` version check via `electron/check_release_version.js` (fails loudly on mismatch or missing `v` prefix), `pip install -r requirements.txt pyinstaller`, `npm ci` (or `npm install` when no lockfile), `npm run dist:win`.
   - Verifies exactly one `Retirement Portfolio Setup *.exe` exists in `electron/dist`, computes SHA256, writes `<installer>.sha256`, generates `RELEASE_NOTES.md` (what it is, SHA256 checksum, SmartScreen *"More info → Run anyway"* unsigned note, data-stays-local privacy line, Windows 10/11 x64 system needs), and publishes via `gh release create` on `refs/tags/v*`.
2. **Part B — User-first README rewrite (`README.md`):**
   - Rewritten in exact door order:
     1. Title + pitch up top (**data never leaves your computer, no ads, no in-app purchases, no account**).
     2. **Download for Windows** (Door 1): GitHub Releases link, install steps, bundled-engine no-Python note, SmartScreen note, first-run Get Started paths, `%APPDATA%\Retirement Portfolio` + `engine.log`, encrypted backup & CSV.
     3. **Live sample demo** (`https://retirement-portfolio.cloud.run/`, synthetic data + live guide).
     4. **Use with Meta Muse** (Door 2): paste prompt unchanged in meaning (Plaid vs manual options, `FOR-MUSE.md`).
     5. **Build from source** (Door 3): PowerShell-safe commands (no `&&`), prerequisites, `workflow_dispatch` dry-run + tag release docs, browser/Tkinter dev modes.
     6. **How it works / method / STANDARD / drift**: fixed stale `"Danger Zone → Drift baseline"` → `Drift → Seed / edit Jan-1 drift baseline`, retained data model (`CASH_USD` single-balance rule), added **One layout, three widths** design note, and privacy/no-warranty section. Zero owner figures or real screenshots.
3. **Tests (`tests/test_release_and_readme.py`, `tests/test_drift_baseline.py`):**
   - Added `test_workflow_yaml_valid_and_complete` (YAML parse + PowerShell here-string column-0 check + triggers/permissions/SHA256/SmartScreen/GITHUB_TOKEN-only assertions).
   - Added `test_check_release_version_script` (Node execution: exact tag match passes, mismatched tag fails loudly, missing `v` prefix fails loudly, `--check-pkg` dry run passes).
   - Added `test_readme_doors_order_links_and_pitch` and updated `tests/test_drift_baseline.py` to assert the fixed Drift panel seed wording and absence of `"Danger Zone"`.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py local_app.py`: pass.
- `node --check electron/main.js electron/preload.js electron/data_migration.js electron/engine_spawn.js electron/build_win.js electron/check_release_version.js local_web/app.js web_demo/static/app.js`: pass.
- Full test suite (10 test modules, including Playwright 3-width checks): **71 tests ran, all OK**.
- Ready for owner to tag `v1.0.0` (no tag or release created by builder).

