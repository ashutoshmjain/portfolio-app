"use strict";

// Context-isolated preload bridge (contextIsolation: true, nodeIntegration: false).
// Exposes ONLY the narrow native backup-folder picker IPC channel; all portfolio
// data continues to flow over the per-launch token-gated 127.0.0.1 API.
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("portfolioDesktop", {
  isElectron: true,
  chooseBackupFolder: () => ipcRenderer.invoke("portfolio:choose-backup-folder"),
});
