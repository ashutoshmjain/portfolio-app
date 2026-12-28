"use strict";

const { app, BrowserWindow, clipboard, dialog, ipcMain, shell } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { migrateFirstRunData, resolveActiveDataDir } = require("./data_migration");
const {
  resolveEngineSpawn,
  engineLogPath,
  appendEngineLog,
  tailLogLines,
  formatStartupError,
} = require("./engine_spawn");
const { handleWillNavigate, handleWindowOpen } = require("./external_links");

const APP_TITLE = "FI Math (FIMA)";
const STARTUP_TIMEOUT_MS = 20000;
let serverProc = null;
let mainWindow = null;

ipcMain.handle("portfolio:choose-backup-folder", async () => {
  const res = await dialog.showOpenDialog(mainWindow || undefined, {
    title: "Choose your backup folder",
    properties: ["openDirectory", "createDirectory"],
  });
  if (res.canceled || !res.filePaths || !res.filePaths.length) {
    return { canceled: true, path: "" };
  }
  return { canceled: false, path: res.filePaths[0] };
});

function startLocalServer(spawnCfg, logPath) {
  return new Promise((resolve, reject) => {
    const fail = (reason) => {
      appendEngineLog(logPath, "launcher", `ERROR (${spawnCfg.mode}): ${reason}`);
      const detail = formatStartupError({
        command: spawnCfg.command,
        mode: spawnCfg.mode,
        reason,
        logPath,
        tail: tailLogLines(logPath, 10),
      });
      reject(new Error(detail));
    };

    if (spawnCfg.mode === "bundled" && !fs.existsSync(spawnCfg.command)) {
      fail(`Bundled engine executable not found at ${spawnCfg.command}`);
      return;
    }
    if (spawnCfg.mode === "dev-python" && !fs.existsSync(spawnCfg.args[0])) {
      fail(`Missing backend script: ${spawnCfg.args[0]}`);
      return;
    }

    appendEngineLog(
      logPath,
      "launcher",
      `Spawning (${spawnCfg.mode}): ${spawnCfg.command} ${spawnCfg.args.join(" ")}`
    );

    const proc = spawn(spawnCfg.command, spawnCfg.args, {
      cwd: spawnCfg.cwd,
      env: Object.assign({}, process.env, { PYTHONUNBUFFERED: "1" }),
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    });
    serverProc = proc;

    let stdoutBuf = "";
    let settled = false;

    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        fail(
          `Timed out after ${STARTUP_TIMEOUT_MS / 1000}s waiting for local server from ${spawnCfg.command}.`
        );
      }
    }, STARTUP_TIMEOUT_MS);

    proc.stdout.on("data", (chunk) => {
      const text = chunk.toString("utf-8");
      appendEngineLog(logPath, "stdout", text);
      stdoutBuf += text;
      const match = stdoutBuf.match(
        /Open:\s+(http:\/\/127\.0\.0\.1:\d+\/\?token=[A-Za-z0-9_\-]+)/
      );
      if (match && !settled) {
        settled = true;
        clearTimeout(timer);
        resolve(match[1]);
      }
    });

    proc.stderr.on("data", (chunk) => {
      const text = chunk.toString("utf-8");
      appendEngineLog(logPath, "stderr", text);
    });

    proc.on("error", (err) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        fail(`Failed to spawn ${spawnCfg.command}: ${err.message}`);
      }
    });

    proc.on("exit", (code, signal) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        fail(
          `Local engine exited early (code ${code}, signal ${signal || "none"}).`
        );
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

  // Lock navigation strictly to our local loopback origin; open external https:// links in system browser.
  mainWindow.webContents.on("will-navigate", (ev, targetUrl) => {
    handleWillNavigate(ev, targetUrl, allowedOrigin, (url) => {
      shell.openExternal(url);
    });
  });

  mainWindow.webContents.setWindowOpenHandler((details) =>
    handleWindowOpen(details, (url) => {
      shell.openExternal(url);
    })
  );

  mainWindow.loadURL(launchUrl);
  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

function showStartupFailureDialog(diagnosticText) {
  const choice = dialog.showMessageBoxSync({
    type: "error",
    title: APP_TITLE,
    message: "Could not start local portfolio engine",
    detail: diagnosticText,
    buttons: ["Copy diagnostics", "Close"],
    defaultId: 0,
    cancelId: 1,
    noLink: true,
  });
  if (choice === 0) {
    try {
      clipboard.writeText(diagnosticText);
    } catch (_e) {
      // ignore clipboard write errors
    }
    dialog.showMessageBoxSync({
      type: "info",
      title: APP_TITLE,
      message: "Diagnostics copied to clipboard",
      detail: diagnosticText,
      buttons: ["Close"],
      defaultId: 0,
      cancelId: 0,
      noLink: true,
    });
  }
}

app.whenReady().then(async () => {
  try {
    const userDataDir = resolveActiveDataDir(
      app.getPath("appData"),
      app.getPath("userData")
    );
    const logPath = engineLogPath(userDataDir);
    const repoDir = path.resolve(__dirname, "..");
    const legacySourceDir = app.isPackaged
      ? path.dirname(app.getPath("exe"))
      : repoDir;
    migrateFirstRunData(legacySourceDir, userDataDir);
    const spawnCfg = resolveEngineSpawn({
      isPackaged: app.isPackaged,
      resourcesPath: process.resourcesPath,
      repoDir,
      dataDir: userDataDir,
      platform: process.platform,
      env: process.env,
    });
    const launchUrl = await startLocalServer(spawnCfg, logPath);
    createWindow(launchUrl);
  } catch (err) {
    showStartupFailureDialog(err && err.message ? err.message : String(err));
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
