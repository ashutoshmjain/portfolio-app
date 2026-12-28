"use strict";

/**
 * Navigation and external-link policy for the Electron desktop shell:
 * - The app window stays strictly locked to the local 127.0.0.1 loopback origin.
 * - Any external https:// link (clicked directly or via target="_blank") opens
 *   in the user's default system browser via shell.openExternal.
 * - Non-https external schemes (http:, file:, javascript:, etc.) are denied.
 */

function parseUrlSafe(raw) {
  if (!raw || typeof raw !== "string") return null;
  try {
    return new URL(raw);
  } catch (_e) {
    return null;
  }
}

function isAllowedLocalOrigin(targetUrl, allowedOrigin) {
  const parsed = parseUrlSafe(targetUrl);
  if (!parsed || !allowedOrigin) return false;
  return parsed.origin === allowedOrigin;
}

function isExternalHttps(targetUrl) {
  const parsed = parseUrlSafe(targetUrl);
  return !!(parsed && parsed.protocol === "https:");
}

function handleWillNavigate(ev, targetUrl, allowedOrigin, openExternalFn) {
  if (isAllowedLocalOrigin(targetUrl, allowedOrigin)) {
    return { action: "allow-local" };
  }
  if (ev && typeof ev.preventDefault === "function") {
    ev.preventDefault();
  }
  if (isExternalHttps(targetUrl) && typeof openExternalFn === "function") {
    openExternalFn(targetUrl);
    return { action: "open-external", url: targetUrl };
  }
  return { action: "deny" };
}

function handleWindowOpen(details, openExternalFn) {
  const url = details && details.url ? details.url : "";
  if (isExternalHttps(url) && typeof openExternalFn === "function") {
    openExternalFn(url);
  }
  return { action: "deny" };
}

module.exports = {
  isAllowedLocalOrigin,
  isExternalHttps,
  handleWillNavigate,
  handleWindowOpen,
};
