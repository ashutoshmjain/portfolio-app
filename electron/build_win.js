"use strict";

// Cross-platform unsigned Windows NSIS builder wrapper (PowerShell 5.1 / cmd / POSIX).
// Sets CSC_IDENTITY_AUTO_DISCOVERY=false so electron-builder never downloads/extracts
// winCodeSign (which fails without symlink privileges on standard Windows accounts).
const { spawnSync } = require("child_process");
const path = require("path");

const binName = process.platform === "win32" ? "electron-builder.cmd" : "electron-builder";
const binPath = path.join(__dirname, "node_modules", ".bin", binName);
const env = Object.assign({}, process.env, {
  CSC_IDENTITY_AUTO_DISCOVERY: "false",
});

const res = spawnSync(binPath, ["--win", "nsis"], {
  cwd: __dirname,
  env,
  stdio: "inherit",
  shell: process.platform === "win32",
});

if (res.error) {
  console.error(res.error.message);
  process.exit(1);
}
process.exit(res.status == null ? 1 : res.status);
