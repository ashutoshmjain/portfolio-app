"use strict";

const { app, BrowserWindow, dialog } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { migrateFirstRunData } = require("./data_migration");

const APP_TITLE = "Retirement Portfolio";
let serverProc = null;
let mainWindow = null;

function resolveBackendDir() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "app_backend");
  }
  return path.resolve(__dirname, "..");
}

function resolvePythonExecutable() {
  if (process.env.PORTFOLIO_PYTHON) return process.env.PORTFOLIO_PYTHON;
  return process.platform === "win32" ? "python" : "python3";
}

function startLocalServer(backendDir, dataDir) {
  return new Promise((resolve, reject) => {
    const script = path.join(backendDir, "local_app.py");
    if (!fs.existsSync(script)) {
      reject(new Error(`Missing backend script: ${script}`));
      return;
    }
    const py = resolvePythonExecutable();
    const proc = spawn(
      py,
      [script, "--no-open", "--port", "0", "--data-dir", dataDir],
      {
        cwd: backendDir,
        stdio: ["ignore", "pipe", "pipe"],
        windowsHide: true,
      }
    );
    serverProc = proc;

    let stdoutBuf = "";
    let stderrBuf = "";
    let settled = false;

    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        reject(new Error(`Timed out waiting for local server.\n${stderrBuf}`));
      }
    }, 15000);

    proc.stdout.on("data", (chunk) => {
      stdoutBuf += chunk.toString("utf-8");
      const match = stdoutBuf.match(/Open:\s+(http:\/\/127\.0\.0\.1:\d+\/\?token=[A-Za-z0-9_\-]+)/);
      if (match && !settled) {
        settled = true;
        clearTimeout(timer);
        resolve(match[1]);
      }
    });

    proc.stderr.on("data", (chunk) => {
      stderrBuf += chunk.toString("utf-8");
    });

    proc.on("error", (err) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        reject(err);
      }
    });

    proc.on("exit", (code) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        reject(new Error(`Local server exited early (code ${code}).\n${stderrBuf}`));
      }
    });
  });
}

function stopLocalServer() {
  if (serverProc && !serverProc.killed) {
    try {
      serverProc.kill();
    } catch (_e) {
      // ignore teardown errors
    }
  }
  serverProc = null;
}

function createWindow(launchUrl) {
  const allowedOrigin = new URL(launchUrl).origin;
  const iconPath = path.join(__dirname, "assets", "icon.png");

  mainWindow = new BrowserWindow({
    width: 1280,
    height: 880,
    minWidth: 390,
    minHeight: 600,
    title: APP_TITLE,
    icon: fs.existsSync(iconPath) ? iconPath : undefined,
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
    },
  });

  // Never leak the launch token into the window title.
  mainWindow.on("page-title-updated", (ev) => {
    ev.preventDefault();
    if (mainWindow) mainWindow.setTitle(APP_TITLE);
  });

  // Lock navigation strictly to our local loopback origin (no remote content).
  mainWindow.webContents.on("will-navigate", (ev, targetUrl) => {
    try {
      const targetOrigin = new URL(targetUrl).origin;
      if (targetOrigin !== allowedOrigin) {
        ev.preventDefault();
      }
    } catch (_e) {
      ev.preventDefault();
    }
  });

  mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));

  mainWindow.loadURL(launchUrl);
  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

app.whenReady().then(async () => {
  try {
    const backendDir = resolveBackendDir();
    const userDataDir = app.getPath("userData");
    const legacySourceDir = app.isPackaged
      ? path.dirname(app.getPath("exe"))
      : path.resolve(__dirname, "..");
    migrateFirstRunData(legacySourceDir, userDataDir);
    const launchUrl = await startLocalServer(backendDir, userDataDir);
    createWindow(launchUrl);
  } catch (err) {
    dialog.showErrorBox(
      APP_TITLE,
      `Could not start local portfolio engine.\n\nEnsure Python 3 is installed on PATH.\n\n${err.message}`
    );
    stopLocalServer();
    app.quit();
  }
});

app.on("before-quit", () => {
  stopLocalServer();
});

app.on("window-all-closed", () => {
  stopLocalServer();
  app.quit();
});
