"use strict";

const fs = require("fs");
const path = require("path");

const DATA_FILES = [
  "portfolio.csv",
  "profile.json",
  "drift_log.csv",
  "prices_cache.json",
  "accounts.json",
];

/**
 * First-run non-destructive copy of existing portfolio data files from
 * `sourceDir` into Electron's `userDataDir`.
 *
 * Rules (prompts/local-app-completion-spec.md):
 * - NEVER moves or deletes files in `sourceDir`.
 * - NEVER overwrites an existing file in `userDataDir`.
 * - Returns { copied: string[], skipped: string[] }.
 */
function migrateFirstRunData(sourceDir, userDataDir) {
  fs.mkdirSync(userDataDir, { recursive: true });
  const copied = [];
  const skipped = [];
  if (!sourceDir || path.resolve(sourceDir) === path.resolve(userDataDir)) {
    return { copied, skipped };
  }
  for (const name of DATA_FILES) {
    const src = path.join(sourceDir, name);
    const dst = path.join(userDataDir, name);
    if (!fs.existsSync(src)) continue;
    if (fs.existsSync(dst)) {
      skipped.push(name);
      continue;
    }
    fs.copyFileSync(src, dst, fs.constants.COPYFILE_EXCL);
    copied.push(name);
  }
  return { copied, skipped };
}

const LEGACY_APP_DIR_NAME = "Retirement Portfolio";

function hasAnyDataFiles(dir) {
  if (!dir || !fs.existsSync(dir)) return false;
  return DATA_FILES.some((name) => fs.existsSync(path.join(dir, name)));
}

/**
 * Resolve the active data directory on startup without ever stranding existing
 * user data from before the FI Math (FIMA) rebrand.
 *
 * Rules:
 * - If `userDataDir` (e.g. %APPDATA%\FI Math) already has portfolio data files,
 *   use `userDataDir`.
 * - Else if the legacy `%APPDATA%\Retirement Portfolio` directory exists and
 *   contains any portfolio data files, keep reading that legacy directory so
 *   existing user data is never stranded or duplicated.
 * - Otherwise (fresh install), use `userDataDir`.
 */
function resolveActiveDataDir(appDataDir, userDataDir) {
  if (hasAnyDataFiles(userDataDir)) {
    return userDataDir;
  }
  if (appDataDir) {
    const legacyDir = path.join(appDataDir, LEGACY_APP_DIR_NAME);
    if (
      path.resolve(legacyDir) !== path.resolve(userDataDir) &&
      hasAnyDataFiles(legacyDir)
    ) {
      return legacyDir;
    }
  }
  return userDataDir;
}

module.exports = {
  DATA_FILES,
  LEGACY_APP_DIR_NAME,
  hasAnyDataFiles,
  resolveActiveDataDir,
  migrateFirstRunData,
};
