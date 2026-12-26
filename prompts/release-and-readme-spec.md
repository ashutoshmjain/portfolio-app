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
