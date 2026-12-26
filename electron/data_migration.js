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

module.exports = {
  DATA_FILES,
  migrateFirstRunData,
};
