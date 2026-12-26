"use strict";

// Validates that a release git tag (e.g. "v1.0.0") matches electron/package.json version.
// Used by .github/workflows/release-windows.yml and tested headlessly in unittest.
// Usage:
//   node electron/check_release_version.js v1.0.0
//   node electron/check_release_version.js --check-pkg

const fs = require("fs");
const path = require("path");

const SEMVER_RE = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/;

function checkReleaseVersion(tag, pkgPath) {
  const targetPkg = pkgPath || path.join(__dirname, "package.json");
  const pkg = JSON.parse(fs.readFileSync(targetPkg, "utf-8"));
  const pkgVersion = String(pkg.version || "").trim();
  if (!SEMVER_RE.test(pkgVersion)) {
    return {
      ok: false,
      pkgVersion,
      tag: tag || "",
      error: `Invalid version in electron/package.json: '${pkgVersion}' (expected X.Y.Z).`,
    };
  }
  if (tag === "--check-pkg") {
    return { ok: true, pkgVersion, tag: "" };
  }
  const rawTag = String(tag || "").trim();
  if (!rawTag.startsWith("v")) {
    return {
      ok: false,
      pkgVersion,
      tag: rawTag,
      error: `Release tag '${rawTag}' must start with 'v' (for example 'v${pkgVersion}').`,
    };
  }
  const tagVersion = rawTag.slice(1);
  if (tagVersion !== pkgVersion) {
    return {
      ok: false,
      pkgVersion,
      tag: rawTag,
      error:
        `Tag/version mismatch: git tag '${rawTag}' (${tagVersion}) does not match ` +
        `electron/package.json version '${pkgVersion}'. Update electron/package.json ` +
        `or tag 'v${pkgVersion}' before releasing.`,
    };
  }
  return { ok: true, pkgVersion, tag: rawTag };
}

if (require.main === module) {
  const arg = process.argv[2];
  const res = checkReleaseVersion(arg);
  if (!res.ok) {
    console.error(`ERROR: ${res.error}`);
    process.exit(1);
  }
  if (arg === "--check-pkg") {
    console.log(`Dry-run version check OK: electron/package.json version is ${res.pkgVersion}`);
  } else {
    console.log(`Version check OK: tag ${res.tag} matches electron/package.json (${res.pkgVersion})`);
  }
}

module.exports = { checkReleaseVersion };
