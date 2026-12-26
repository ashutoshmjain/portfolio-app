"use strict";

// Cross-platform unsigned Windows NSIS builder wrapper (PowerShell 5.1 / cmd / POSIX).
// 1. Bundles local_app.py + portfolio_calc.py + local_web/ + cryptography into
//    electron/engine_dist/portfolio-engine/portfolio-engine.exe via PyInstaller (--onedir).
// 2. Runs electron-builder --win nsis with CSC_IDENTITY_AUTO_DISCOVERY=false so
//    winCodeSign is never downloaded (avoids symlink privilege errors on Windows).
const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const repoDir = path.resolve(__dirname, "..");
const distDir = path.join(__dirname, "engine_dist");
const workDir = path.join(__dirname, "engine_build");
const localWebDir = path.join(repoDir, "local_web");
const localAppEntry = path.join(repoDir, "local_app.py");
const dataSep = process.platform === "win32" ? ";" : ":";
const pyExe =
  process.env.PORTFOLIO_PYTHON ||
  (process.platform === "win32" ? "python" : "python3");

function runStep(label, command, args, options) {
  console.log(`\n=== ${label} ===`);
  const res = spawnSync(command, args, options);
  if (res.error) {
    console.error(`${label} failed to launch (${command}): ${res.error.message}`);
    process.exit(1);
  }
  if (res.status !== 0) {
    console.error(`${label} exited with code ${res.status}.`);
    process.exit(res.status == null ? 1 : res.status);
  }
}

// Step 1: Build standalone Python engine with PyInstaller (--onedir for fast startup).
const pyInstallerArgs = [
  "-m",
  "PyInstaller",
  "--noconfirm",
  "--clean",
  "--onedir",
  "--console",
  "--name",
  "portfolio-engine",
  "--distpath",
  distDir,
  "--workpath",
  workDir,
  "--specpath",
  workDir,
  "--paths",
  repoDir,
  "--add-data",
  `${localWebDir}${dataSep}local_web`,
  "--hidden-import",
  "cryptography",
  "--collect-all",
  "cryptography",
  localAppEntry,
];

const checkPy = spawnSync(pyExe, ["-m", "PyInstaller", "--version"], {
  cwd: repoDir,
  stdio: "pipe",
  encoding: "utf-8",
});
if (checkPy.error || checkPy.status !== 0) {
  console.error(
    `PyInstaller not found under '${pyExe}'.\n` +
      `Install dev build dependencies first:\n` +
      `  pip install -r requirements.txt pyinstaller\n` +
      `(Set PORTFOLIO_PYTHON to override the Python executable.)`
  );
  process.exit(1);
}

runStep("Building bundled Python engine (PyInstaller --onedir)", pyExe, pyInstallerArgs, {
  cwd: repoDir,
  stdio: "inherit",
});

const engineExeName =
  process.platform === "win32" ? "portfolio-engine.exe" : "portfolio-engine";
const builtExe = path.join(distDir, "portfolio-engine", engineExeName);
if (!fs.existsSync(builtExe)) {
  console.error(`Expected bundled engine executable not found at: ${builtExe}`);
  process.exit(1);
}

if (process.argv.includes("--engine-only")) {
  console.log(`Engine built at: ${builtExe}`);
  process.exit(0);
}

// Step 2: Package unsigned Windows NSIS installer via electron-builder.
const binName =
  process.platform === "win32" ? "electron-builder.cmd" : "electron-builder";
const binPath = path.join(__dirname, "node_modules", ".bin", binName);
const env = Object.assign({}, process.env, {
  CSC_IDENTITY_AUTO_DISCOVERY: "false",
});

runStep("Building unsigned Windows NSIS installer", binPath, ["--win", "nsis"], {
  cwd: __dirname,
  env,
  stdio: "inherit",
  shell: process.platform === "win32",
});
