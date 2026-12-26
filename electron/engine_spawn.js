"use strict";

// Pure Node helpers for resolving the local Python engine executable (bundled
// PyInstaller exe when packaged, python local_app.py in dev mode) and writing
// timestamped, token-redacted startup diagnostics to userData/engine.log.

const fs = require("fs");
const path = require("path");

function resolveEngineSpawn(opts) {
  const {
    isPackaged,
    resourcesPath,
    repoDir,
    dataDir,
    platform = process.platform,
    env = process.env,
  } = opts;

  if (isPackaged) {
    const exeName = platform === "win32" ? "portfolio-engine.exe" : "portfolio-engine";
    const engineDir = path.join(resourcesPath, "engine");
    return {
      mode: "bundled",
      command: path.join(engineDir, exeName),
      args: ["--no-open", "--port", "0", "--data-dir", dataDir],
      cwd: engineDir,
    };
  }

  const py = (env && env.PORTFOLIO_PYTHON) || (platform === "win32" ? "python" : "python3");
  const script = path.join(repoDir, "local_app.py");
  return {
    mode: "dev-python",
    command: py,
    args: [script, "--no-open", "--port", "0", "--data-dir", dataDir],
    cwd: repoDir,
  };
}

function engineLogPath(userDataDir) {
  return path.join(userDataDir, "engine.log");
}

function redactTokens(text) {
  return String(text == null ? "" : text).replace(
    /token=[A-Za-z0-9_\-]+/g,
    "token=<redacted>"
  );
}

function appendEngineLog(logPath, tag, text) {
  try {
    fs.mkdirSync(path.dirname(logPath), { recursive: true });
    const stamp = new Date().toISOString();
    const lines = String(text == null ? "" : text)
      .split(/\r?\n/)
      .filter((line) => line.length > 0);
    if (lines.length === 0) return;
    const body = lines
      .map((line) => `[${stamp}] [${tag}] ${redactTokens(line)}\n`)
      .join("");
    fs.appendFileSync(logPath, body, "utf-8");
  } catch (_e) {
    // Never let diagnostic logging crash the launcher.
  }
}

function tailLogLines(logPath, maxLines = 10) {
  try {
    if (!fs.existsSync(logPath)) return [];
    const raw = fs.readFileSync(logPath, "utf-8");
    const lines = raw.split(/\r?\n/).filter((line) => line.trim().length > 0);
    return lines.slice(-maxLines);
  } catch (_e) {
    return [];
  }
}

function formatStartupError({ command, mode, reason, logPath, tail }) {
  const lines = [
    `Mode: ${mode}`,
    `Spawned: ${command}`,
    `Reason: ${reason}`,
    `Log file: ${logPath}`,
  ];
  const tailArr = Array.isArray(tail) ? tail : [];
  if (tailArr.length > 0) {
    lines.push("", `Last ${tailArr.length} log line(s):`, ...tailArr);
  } else {
    lines.push("", "(engine.log has no output yet)");
  }
  return lines.join("\n");
}

module.exports = {
  resolveEngineSpawn,
  engineLogPath,
  redactTokens,
  appendEngineLog,
  tailLogLines,
  formatStartupError,
};
