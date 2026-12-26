# Electron Windows build fix: no symlink privilege needed

## Standing instructions
1. Save this spec into the repo at `prompts/electron-win-build-fix-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Defect (owner live test, 2026-12-25, Windows PowerShell)
`npm run dist:win` fails extracting winCodeSign:
"Cannot create symbolic link : A required privilege is not held by
the client" for darwin libcrypto/libssl dylibs. electron-builder
25.1.8 / Electron 33.4.11. App itself packaged fine
(dist\win-unpacked created) — failure is code-sign tooling for an
unsigned build.

## Fix requirements
1. `electron/package.json` build config: unsigned by design —
   `win.signAndEditExecutable: false` and/or
   `CSC_IDENTITY_AUTO_DISCOVERY=false` baked into `dist:win` script
   (cross-platform env setting, e.g. cross-env or builder config —
   no manual env var for the user).
2. `author` field added (builder warned it is missing).
3. README build instructions: PowerShell-safe commands (separate
   lines, no `&&` — Windows PowerShell 5.1 rejects it), expected
   output `electron/dist/Retirement Portfolio Setup *.exe`,
   unsigned SmartScreen note stays.
4. Verify config by inspecting builder-effective-config in tests;
   full suite green. Builder cannot run Windows NSIS — owner
   rebuild is the acceptance test: `npm run dist:win` completes
   without admin/Developer Mode, installer installs, app launches,
   data first-run copy works, no token visible.

## Out of scope
- Code signing certificate, auto-update, macOS/Linux targets.
