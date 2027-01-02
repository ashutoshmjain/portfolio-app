/* Retirement Portfolio — Local Web UI renderer.
 * All money math, lot/cash rules, and drift baseline rules live in portfolio_calc.py.
 * This script only renders server JSON, sorts display rows, and posts user inputs.
 */
(function () {
  "use strict";

  var tokenMeta = document.querySelector('meta[name="portfolio-token"]');
  var TOKEN = tokenMeta ? tokenMeta.getAttribute("content") : "";
  var NAV_STORAGE_KEY = "rp_local_nav";
  var LIQ_EXPAND_KEY = "fima_liq_expand_v1";
  var SECTION_LABELS = {
    overview: "Overview",
    "fi-score": "FISCO",
    expenses: "Expenses",
    capacity: "Capacity",
    liquidity: "Liquidity",
    holdings: "Holdings",
    dividends: "Dividends",
    allocation: "Allocation",
    drift: "Drift",
    magi: "MAGI",
    upload: "Upload",
    backup: "Backup",
    how: "How This Works"
  };

  function niceChartAxis(rawMax, steps) {
    var nSteps = steps || 3;
    var val = Math.max(1, Number(rawMax) || 1);
    var rawStep = val / nSteps;
    var mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
    var norm = rawStep / mag;
    var niceStep = norm <= 1 ? 1 * mag : (norm <= 2 ? 2 * mag : (norm <= 2.5 ? 2.5 * mag : (norm <= 5 ? 5 * mag : 10 * mag)));
    var ticks = [];
    for (var i = 0; i <= nSteps; i++) ticks.push(niceStep * i);
    return { max: niceStep * nSteps, ticks: ticks };
  }

  function loadLiqExpandState() {
    try {
      var raw = window.localStorage.getItem(LIQ_EXPAND_KEY);
      if (raw) {
        var parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") {
          return {
            banks: (parsed.banks && typeof parsed.banks === "object") ? parsed.banks : {},
            accounts: (parsed.accounts && typeof parsed.accounts === "object") ? parsed.accounts : {}
          };
        }
      }
    } catch (_e) {}
    return { banks: {}, accounts: {} };
  }

  function saveLiqExpandState() {
    try {
      window.localStorage.setItem(LIQ_EXPAND_KEY, JSON.stringify({
        banks: state.expandedBanks,
        accounts: state.expandedAccounts
      }));
    } catch (_e) {}
  }

  var initLiq = loadLiqExpandState();
  var state = {
    dashboard: null,
    sortKey: "value",
    sortDir: -1,
    expandedAssets: {},
    expandedBanks: initLiq.banks,
    expandedAccounts: initLiq.accounts,
    showStandard: true,
    lastMc: null
  };

  function el(id) { return document.getElementById(id); }

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function normDash(val) {
    if (val == null || val === "" || val === "-" || val === "--") return "—";
    return String(val);
  }

  function fmtUsd(n) {
    if (n == null || isNaN(Number(n))) return "—";
    var v = Math.round(Number(n));
    return (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US");
  }

  function fmtCompactUsd(n) {
    if (n == null || isNaN(Number(n))) return "—";
    var v = Number(n);
    var sign = v < 0 ? "-" : "";
    var a = Math.abs(v);
    if (a >= 1e6) return sign + "$" + (a / 1e6).toFixed(2) + "M";
    if (a >= 1e3) return sign + "$" + Math.round(a / 1e3) + "K";
    return sign + "$" + Math.round(a);
  }

  function showMessage(text, isError) {
    var box = el("message-banner");
    var pre = el("message-text");
    if (!box || !pre) return;
    pre.textContent = text || "";
    box.classList.toggle("error", !!isError);
    box.classList.toggle("hidden", !text);
  }

  function setFormMsg(id, text) {
    var box = el(id);
    if (!box) return;
    box.textContent = text || "";
    box.classList.toggle("hidden", !text);
  }

  async function apiGet(path) {
    var res = await fetch(path, {
      headers: { "X-Portfolio-Token": TOKEN }
    });
    var data = await res.json();
    if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
    return data;
  }

  async function apiPost(path, payload) {
    var res = await fetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Portfolio-Token": TOKEN
      },
      body: JSON.stringify(payload || {})
    });
    var data = await res.json();
    if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
    return data;
  }

  // ---------------- Collapsible Left Nav ----------------
  function applyNavState(navState, persist) {
    var collapsed = navState === "collapsed";
    document.documentElement.setAttribute("data-nav", collapsed ? "collapsed" : "expanded");
    var toggleBtn = el("btn-nav-toggle");
    var reopenBtn = el("btn-nav-reopen");
    if (toggleBtn) toggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
    if (reopenBtn) reopenBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
    if (persist) {
      try { localStorage.setItem(NAV_STORAGE_KEY, collapsed ? "collapsed" : "expanded"); } catch (e) {}
    }
  }

  function initNavCollapse() {
    var cur = document.documentElement.getAttribute("data-nav") || "expanded";
    applyNavState(cur, false);
    var toggleBtn = el("btn-nav-toggle");
    var reopenBtn = el("btn-nav-reopen");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", function () {
        applyNavState("collapsed", true);
        if (reopenBtn) reopenBtn.focus();
      });
    }
    if (reopenBtn) {
      reopenBtn.addEventListener("click", function () {
        applyNavState("expanded", true);
        if (toggleBtn) toggleBtn.focus();
      });
    }
  }

  // ---------------- Theme (Auto / Light / Dark) ----------------
  function applyTheme(pref) {
    if (pref !== "light" && pref !== "dark" && pref !== "auto") pref = "auto";
    var dark = pref === "dark" || (
      pref === "auto" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
    );
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    document.documentElement.setAttribute("data-theme-pref", pref);
    try { localStorage.setItem("rp_local_theme", pref); } catch (e) {}
    ["theme-select", "theme-select-collapsed"].forEach(function (id) {
      var sel = el(id);
      if (sel && sel.value !== pref) sel.value = pref;
    });
    if (state.dashboard) {
      renderAllocationChart(state.dashboard.allocation);
      renderDriftChart(state.dashboard.drift);
      renderExpensesChart(state.dashboard.expenses);
      renderCapacityChart(state.dashboard.capacity);
      if (state.lastMc) renderMonteCarloOutput(state.lastMc, state.dashboard);
    }
  }

  function initTheme() {
    var pref = document.documentElement.getAttribute("data-theme-pref") || "auto";
    ["theme-select", "theme-select-collapsed"].forEach(function (id) {
      var sel = el(id);
      if (sel) {
        sel.value = pref;
        sel.addEventListener("change", function () { applyTheme(sel.value); });
      }
    });
    if (window.matchMedia) {
      var mq = window.matchMedia("(prefers-color-scheme: dark)");
      if (mq.addEventListener) {
        mq.addEventListener("change", function () {
          var cur = document.documentElement.getAttribute("data-theme-pref") || "auto";
          if (cur === "auto") applyTheme("auto");
        });
      }
    }
  }

  // ---------------- Scrollspy ----------------
  function initScrollspy() {
    var links = Array.prototype.slice.call(document.querySelectorAll("#nav-links a"));
    var panels = Array.prototype.slice.call(document.querySelectorAll("section.panel[id]"));
    function setActive(id) {
      links.forEach(function (a) {
        a.classList.toggle("on", a.getAttribute("data-section") === id);
      });
      var lbl = el("collapsed-section-label");
      if (lbl && SECTION_LABELS[id]) lbl.textContent = SECTION_LABELS[id];
    }
    if ("IntersectionObserver" in window) {
      var obs = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) setActive(entry.target.id);
        });
      }, { rootMargin: "-20% 0px -65% 0px", threshold: 0 });
      panels.forEach(function (p) { obs.observe(p); });
    }
    links.forEach(function (a) {
      a.addEventListener("click", function () {
        setActive(a.getAttribute("data-section"));
      });
    });
  }

  // ---------------- Renderers ----------------
  function isEmptyPortfolio(d) {
    return !!(d && d.empty_state && d.empty_state.is_empty);
  }

  function isSetupConfigured(d) {
    return !!(d && d.empty_state && d.empty_state.setup_configured);
  }

  function renderQuotesStatus(d) {
    var txt = d.as_of
      ? ("Quotes: " + d.as_of)
      : "Quotes: no quotes yet — Refresh";
    ["nav-asof", "nav-asof-collapsed"].forEach(function (id) {
      var node = el(id);
      if (node) node.textContent = txt;
    });
  }

  function fmtSignedDrift(rawVal) {
    var s = String(rawVal == null ? "" : rawVal).trim();
    if (!s || s === "--" || s === "—") return "—";
    if (s === "-") return "+0.00pp";
    if (s.charAt(0) === "(" && s.charAt(s.length - 1) === ")") {
      var inner = s.slice(1, -1).replace(/^\((.*)\)$/, "$1").replace(/^-/, "");
      return "-" + inner;
    }
    if (s.charAt(0) === "-") {
      return s;
    }
    if (s.charAt(0) !== "+" && s.indexOf("pp") !== -1) {
      return "+" + s;
    }
    return s;
  }

  function renderOverviewFiScore(d) {
    var box = el("ov-fi-score");
    if (!box) return;
    if (!d || isEmptyPortfolio(d) || !d.fi_score) {
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    var fs = d.fi_score;
    var rawScore = Number(fs.score != null ? fs.score : 0);
    var scoreTxt = (Math.abs(rawScore - Math.round(rawScore)) < 0.05)
      ? String(Math.round(rawScore))
      : rawScore.toFixed(1);
    var defTxt = fs.definition || "FI is when you are able to support yourself without a full-time paying job.";
    var mcHtml = "";
    if (state.lastMc && typeof state.lastMc.successPct === "number") {
      var mcCls = state.lastMc.successPct < 75 ? "fi-mc-badge warn" : "fi-mc-badge";
      mcHtml = '<span class="' + mcCls + '">Monte Carlo ' + state.lastMc.successPct.toFixed(1) + "% success</span>";
    } else {
      mcHtml = '<span class="fi-mc-badge">Monte Carlo confidence badge</span>';
    }
    box.classList.remove("hidden");
    box.innerHTML =
      '<div class="fi-score-big">' + esc(scoreTxt) + '<span class="fi-score-denom">/100</span></div>' +
      '<div class="fi-score-meta">' +
      '<div class="fi-score-verdict">FISCO (Financial Independence Score) — ' + esc(fs.verdict || "") + "</div>" +
      '<div class="fi-definition" style="margin:0">' + esc(defTxt) + "</div>" +
      mcHtml +
      '<a href="#fi-score">See FISCO detail →</a> · <a href="#fisco-explained">FISCO Explained</a>' +
      "</div>";
  }

  // ISO/IEC 18004 QR Version 3-M (29x29) encoding "https://retirement-portfolio.cloud.run/"
  var FISCO_QR_ROWS = [
    "11111110001100010001001111111",
    "10000010110101110111001000001",
    "10111010000010011011101011101",
    "10111010010100111011101011101",
    "10111010101001110011001011101",
    "10000010001100110011101000001",
    "11111110101010101010101111111",
    "00000000011011001100100000000",
    "10101010011111111101100010010",
    "10000100111100000000101001001",
    "10010010000111001100101110111",
    "11010000000111111111011110010",
    "11001110111000101100011001011",
    "11001101011110001000111001001",
    "11100110101001000000011011011",
    "11101100011110011101100001010",
    "10100111001110000101111101011",
    "00110100011011001000011001101",
    "10010110001010100010110110011",
    "01000100001111101111100001010",
    "10100011111000111100111110000",
    "00000000110100101000100010111",
    "11111110001011001101101011011",
    "10000010010000011110100011001",
    "10111010101010011110111110011",
    "10111010000010001001100110111",
    "10111010100110100101000111001",
    "10000010010110000101100110010",
    "11111110101111001101111011011"
  ];

  function renderFiscoQrSvg() {
    var n = FISCO_QR_ROWS.length;
    var quiet = 2;
    var size = n + quiet * 2;
    var rects = [];
    for (var r = 0; r < n; r++) {
      var row = FISCO_QR_ROWS[r];
      for (var c = 0; c < n; c++) {
        if (row.charAt(c) === "1") {
          rects.push('<rect x="' + (c + quiet) + '" y="' + (r + quiet) + '" width="1" height="1" fill="#111827"/>');
        }
      }
    }
    return '<svg viewBox="0 0 ' + size + " " + size + '" role="img" aria-label="QR code for retirement-portfolio.cloud.run">' +
      '<rect width="' + size + '" height="' + size + '" fill="#ffffff"/>' +
      rects.join("") + "</svg>";
  }

  function renderFiscoShareCard(d) {
    var wrapEl = el("fisco-share-wrap");
    var cardEl = el("fisco-share-card");
    if (!wrapEl || !cardEl) return;
    if (!d || isEmptyPortfolio(d) || !d.fisco_share) {
      wrapEl.classList.add("hidden");
      cardEl.innerHTML = "";
      return;
    }
    var s = d.fisco_share;
    var nameInput = el("fisco-share-name");
    if (nameInput && document.activeElement !== nameInput) {
      nameInput.value = s.display_name || "";
    }
    var pct = Math.max(0, Math.min(100, Number(s.score_pct != null ? s.score_pct : s.score || 0)));
    var nameHtml = s.display_name ? '<div class="fisco-card-name">' + esc(s.display_name) + "</div>" : "";
    wrapEl.classList.remove("hidden");
    cardEl.innerHTML =
      '<div class="fisco-card-top">' +
        "<div>" +
          '<div class="fisco-card-brand">' + esc(s.brand || "FI Math · FIMA") + "</div>" +
          '<div class="fisco-card-title">' + esc(s.card_title || "FISCO (FI Score)") + "</div>" +
          nameHtml +
        "</div>" +
        '<div class="fisco-card-qr">' +
          renderFiscoQrSvg() +
          '<span class="fisco-card-url">' + esc(s.demo_url_short || "retirement-portfolio.cloud.run") + "</span>" +
        "</div>" +
      "</div>" +
      '<div class="fisco-card-score-row">' +
        '<div class="fisco-card-score">' + esc(s.score_fmt) + "<span> / 100</span></div>" +
        '<div class="fisco-card-verdict">' + esc(s.verdict || "") + "</div>" +
      "</div>" +
      '<div class="fisco-card-bar-wrap">' +
        '<div class="fisco-card-bar" role="progressbar" aria-valuenow="' + pct.toFixed(1) + '" aria-valuemin="0" aria-valuemax="100">' +
          '<div class="fisco-card-bar-fill" style="width:' + pct.toFixed(1) + '%"></div>' +
        "</div>" +
        '<div class="fisco-card-bar-scale"><span>0</span><span>' + pct.toFixed(1) + "%</span><span>100</span></div>" +
      "</div>" +
      '<div class="fisco-card-meta">' +
        "<span>Horizon: age " + esc(s.horizon_age) + "</span>" +
        "<span>Date: " + esc(s.date) + "</span>" +
      "</div>" +
      '<div class="fisco-card-tagline">' + esc(s.tagline || "FI is not only how rich. It is also how little you need.") + "</div>";
  }

  function buildFiscoCanvas(s) {
    var canvas = document.createElement("canvas");
    canvas.width = 960;
    canvas.height = 540;
    var ctx = canvas.getContext("2d");
    var isLight = document.documentElement.getAttribute("data-theme") === "light";
    var bg = isLight ? "#f8fafc" : "#0f172a";
    var panel = isLight ? "#ffffff" : "#1e293b";
    var border = isLight ? "#cbd5e1" : "#334155";
    var text = isLight ? "#0f172a" : "#f1f5f9";
    var muted = isLight ? "#475569" : "#94a3b8";
    var accent = isLight ? "#2563eb" : "#60a5fa";

    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, 960, 540);
    ctx.fillStyle = panel;
    ctx.strokeStyle = border;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.roundRect(28, 28, 904, 484, 24);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = accent;
    ctx.font = "700 18px system-ui, -apple-system, sans-serif";
    ctx.fillText((s.brand || "FI Math · FIMA").toUpperCase(), 64, 84);

    ctx.fillStyle = text;
    ctx.font = "700 30px system-ui, -apple-system, sans-serif";
    ctx.fillText(s.card_title || "FISCO (FI Score)", 64, 124);

    if (s.display_name) {
      ctx.fillStyle = muted;
      ctx.font = "600 22px system-ui, -apple-system, sans-serif";
      ctx.fillText(String(s.display_name), 64, 158);
    }

    var n = FISCO_QR_ROWS.length;
    var cell = 4;
    var pad = 10;
    var qrBox = n * cell + pad * 2;
    var qrX = 960 - 64 - qrBox;
    var qrY = 58;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(qrX, qrY, qrBox, qrBox);
    ctx.fillStyle = "#111827";
    for (var r = 0; r < n; r++) {
      var row = FISCO_QR_ROWS[r];
      for (var c = 0; c < n; c++) {
        if (row.charAt(c) === "1") {
          ctx.fillRect(qrX + pad + c * cell, qrY + pad + r * cell, cell, cell);
        }
      }
    }
    ctx.fillStyle = muted;
    ctx.font = "500 13px system-ui, -apple-system, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(s.demo_url_short || "retirement-portfolio.cloud.run", qrX + qrBox / 2, qrY + qrBox + 18);
    ctx.textAlign = "left";

    var pct = Math.max(0, Math.min(100, Number(s.score_pct != null ? s.score_pct : s.score || 0)));
    ctx.fillStyle = text;
    ctx.font = "800 88px system-ui, -apple-system, sans-serif";
    ctx.fillText(String(s.score_fmt || "0"), 64, 276);
    var wScore = ctx.measureText(String(s.score_fmt || "0")).width;
    ctx.fillStyle = muted;
    ctx.font = "600 32px system-ui, -apple-system, sans-serif";
    ctx.fillText(" / 100", 64 + wScore, 276);

    ctx.fillStyle = accent;
    ctx.font = "700 26px system-ui, -apple-system, sans-serif";
    ctx.fillText(String(s.verdict || ""), 64, 322);

    var barX = 64, barY = 350, barW = 832, barH = 22;
    ctx.fillStyle = border;
    ctx.beginPath();
    ctx.roundRect(barX, barY, barW, barH, 11);
    ctx.fill();
    ctx.fillStyle = accent;
    ctx.beginPath();
    ctx.roundRect(barX, barY, Math.max(12, barW * (pct / 100)), barH, 11);
    ctx.fill();

    ctx.fillStyle = muted;
    ctx.font = "600 16px system-ui, -apple-system, sans-serif";
    ctx.fillText("0", barX, barY + 44);
    ctx.textAlign = "center";
    ctx.fillText(pct.toFixed(1) + "%", barX + barW / 2, barY + 44);
    ctx.textAlign = "right";
    ctx.fillText("100", barX + barW, barY + 44);
    ctx.textAlign = "left";

    ctx.fillStyle = muted;
    ctx.font = "500 18px system-ui, -apple-system, sans-serif";
    ctx.fillText("Horizon: age " + s.horizon_age + "   ·   Date: " + s.date, 64, 434);

    ctx.strokeStyle = border;
    ctx.beginPath();
    ctx.moveTo(64, 452);
    ctx.lineTo(896, 452);
    ctx.stroke();

    ctx.fillStyle = text;
    ctx.font = "italic 20px system-ui, -apple-system, sans-serif";
    ctx.fillText(s.tagline || "FI is not only how rich. It is also how little you need.", 64, 486);
    return canvas;
  }

  function renderFiScore(d) {
    var listEl = el("fi-score-list");
    var subEl = el("fi-score-sub");
    if (!listEl) return;
    if (!d || isEmptyPortfolio(d) || !d.fi_score) {
      listEl.innerHTML = '<p class="sub">Add holdings or restore a backup to compute your FISCO (Financial Independence Score).</p>';
      renderFiscoShareCard(d);
      return;
    }
    var fs = d.fi_score;
    var hAge = fs.horizon_age || (d.expenses && d.expenses.end_age) || 75;
    if (subEl) {
      subEl.textContent =
        "FISCO " + fs.score + " / 100 (" + fs.verdict + ") · rolling horizon to age " + hAge +
        " · discounted at " + fs.discount_rate_pct + "%/yr";
    }
    listEl.innerHTML = (fs.items || []).map(function (it) {
      var pct = Math.max(0, Math.min(100, Number(it.pct || 0)));
      var ptsStr = (Math.abs(it.points - Math.round(it.points)) < 0.05)
        ? String(Math.round(it.points))
        : Number(it.points).toFixed(1);
      return '<div class="fi-row" data-fi-item="' + esc(it.name) + '">' +
        '<div class="fi-row-name">' + esc(it.name) + "</div>" +
        '<div class="fi-bar"><div class="fi-bar-fill" style="width:' + pct.toFixed(1) + '%"></div></div>' +
        '<div class="fi-row-pts">' + esc(ptsStr) + " / " + esc(it.weight) + "</div>" +
        '<div class="fi-row-why">' + esc(it.why || "") + "</div>" +
        "</div>";
    }).join("");
    renderFiscoShareCard(d);
  }

  function renderOverview(d) {
    var ov = d.overview;
    var empty = isEmptyPortfolio(d);
    var setupReady = isSetupConfigured(d);

    el("ov-tnw").textContent = normDash(ov.tnw_fmt);
    renderQuotesStatus(d);

    var guide = el("ov-empty-guide");
    if (guide) guide.classList.toggle("hidden", !empty);

    // Show startup notices (e.g. legacy cash collapse, Travel migration)
    var notices = (d.startup_notices || []).slice();
    el("ov-notices").innerHTML = notices.map(function (n) {
      return '<div class="notice-item" role="alert">' + esc(n) + "</div>";
    }).join("");

    if (empty) {
      el("ov-cards").innerHTML = [
        '<div class="card"><div class="card-title">Liquid</div><div class="card-value">$0</div><div class="card-detail">Add holdings or restore a backup</div></div>',
        '<div class="card"><div class="card-title">Home</div><div class="card-value">$0</div><div class="card-detail"><a href="#setup">Set home value in Setup →</a></div></div>',
        '<div class="card"><div class="card-title">Setup</div><div class="card-value">' + (setupReady ? "Saved" : "Needed") + '</div><div class="card-detail"><a href="#setup">' + (setupReady ? "Review setup →" : "Complete one-time setup →") + "</a></div></div>"
      ].join("");
      renderOverviewFiScore(d);
      return;
    }

    var cardsHtml = [
      '<div class="card"><div class="card-title">Liquid</div><div class="card-value">' + esc(normDash(ov.liquid_fmt)) + "</div></div>",
      '<div class="card"><div class="card-title">Home</div><div class="card-value">' + esc(normDash(ov.home_value_fmt)) + "</div></div>"
    ];
    // Top 4 cards: Liquid, Home, Medi-Cal gains headroom, Drift YTD
    var sortedCards = (ov.cards || []).filter(function (c) {
      return String(c.title || "").toLowerCase().indexOf("guardrail") === -1;
    }).sort(function (a, b) {
      var aMagi = String(a.title || "").toLowerCase().indexOf("headroom") !== -1 ? 0 : 1;
      var bMagi = String(b.title || "").toLowerCase().indexOf("headroom") !== -1 ? 0 : 1;
      return aMagi - bMagi;
    });
    sortedCards.forEach(function (c) {
      var rawTitle = String(c.title || "");
      var isDrift = rawTitle.toLowerCase().indexOf("drift") !== -1;
      var isMagi = rawTitle.toLowerCase().indexOf("headroom") !== -1;
      var title = isMagi ? "Medi-Cal gains headroom" : (isDrift ? "Drift YTD" : rawTitle);

      if (isMagi && !setupReady) {
        cardsHtml.push(
          '<div class="card"><div class="card-title">' + esc(title) + "</div>" +
          '<div class="card-value">—</div>' +
          '<div class="card-detail"><a href="#setup">Complete setup in Setup →</a></div></div>'
        );
        return;
      }

      var valTxt = isDrift
        ? fmtSignedDrift(d.drift && d.drift.drift_pp_fmt != null ? d.drift.drift_pp_fmt : c.value)
        : normDash(c.value);
      var valCls = "";
      if (isDrift && d.drift && d.drift.drift_pp != null) {
        valCls = d.drift.drift_pp < 0 ? " neg" : (d.drift.drift_pp > 0 ? " pos" : "");
      }
      var detailStr = String(c.detail || "");
      if (isMagi && detailStr && detailStr.toLowerCase().indexOf("medi-cal") === -1) {
        detailStr = detailStr + " (Medi-Cal)";
      }
      var detailHtml = esc(detailStr);
      if (isDrift && ov.baseline_notice) {
        detailHtml = 'Missing baseline — <a href="#drift">Seed in Drift →</a>';
      } else if (isDrift && d.drift && d.drift.actual_ytd_fmt && d.drift.standard_ytd_fmt) {
        detailHtml = "Actual " + esc(normDash(d.drift.actual_ytd_fmt)) + " vs STANDARD " + esc(normDash(d.drift.standard_ytd_fmt));
      }
      cardsHtml.push(
        '<div class="card"><div class="card-title">' + esc(title) + "</div>" +
        '<div class="card-value' + valCls + '">' + esc(valTxt) + "</div>" +
        '<div class="card-detail">' + detailHtml + "</div></div>"
      );
    });
    el("ov-cards").innerHTML = cardsHtml.join("");
    renderOverviewFiScore(d);
  }

  function kvRow(label, val, cls) {
    return '<div class="kv-row"><span class="kv-label">' + esc(label) +
      '</span><span class="kv-val ' + (cls || "") + '">' + esc(normDash(val)) + "</span></div>";
  }

  function renderMagi(d) {
    var sp = d.magi || d.spending;
    var box = el("sp-magi");
    if (!box || !sp) return;
    var empty = isEmptyPortfolio(d);
    var setupReady = isSetupConfigured(d);

    if (empty) {
      box.innerHTML =
        '<p class="sub">Medi-Cal gains headroom and MAGI details appear once setup and holdings are saved. <a href="#setup">Open Setup →</a></p>';
      return;
    }
    if (!setupReady) {
      box.innerHTML =
        '<p class="sub">Complete setup (family size / MAGI ceiling &amp; DOB) in <a href="#setup">Setup</a> to compute Medi-Cal gains headroom and MAGI status.</p>';
      return;
    }

    var statusCls = sp.magi_status === "over" ? "neg" : (sp.magi_status === "within" ? "pos" : "");
    var statusLabel = sp.magi_status ? sp.magi_status.toUpperCase() : "—";
    var cashGainsDeriv = (sp.real_cash_fmt && sp.headroom_fmt)
      ? (normDash(sp.realizable_fmt) + " (= True cash " + normDash(sp.real_cash_fmt) + " + remaining cap " + normDash(sp.headroom_fmt) + ")")
      : normDash(sp.realizable_fmt);
    var agiOver = (typeof sp.agi_total === "number" && typeof sp.agi_threshold === "number" && sp.agi_threshold > 0 && sp.agi_total > sp.agi_threshold);
    var agiVal = normDash(sp.agi_total_fmt) + " / " + normDash(sp.agi_threshold_fmt) +
      (agiOver ? " — above guardrail (IRMAA / tax planning)" : " — within guardrail");
    box.innerHTML = [
      kvRow("Medi-Cal gains headroom", sp.headroom_fmt),
      kvRow("Annual gains cap (Medi-Cal)" + (sp.cap_note ? " — " + sp.cap_note : ""), sp.cap_fmt),
      kvRow("Realized gains YTD", sp.realized_fmt),
      kvRow("Cash + remaining gains cap", cashGainsDeriv),
      kvRow("MAGI vs ceiling", normDash(sp.magi_fmt) + " / " + normDash(sp.ceiling_fmt)),
      kvRow("MAGI status", statusLabel, statusCls),
      kvRow("After-65 AGI vs threshold (IRMAA / tax guardrail, not tax-free)", agiVal, agiOver ? "warn-text" : "")
    ].join("");
  }

  function renderLiquidity(d) {
    var liq = d.liquidity;
    el("liq-summary").textContent =
      "Available now " + normDash(liq.available_total_fmt) + " · Unlocks 59½ " + normDash(liq.unlocks_59half_total_fmt);
    var rows = [];
    (liq.banks || []).forEach(function (b) {
      var expanded = !!state.expandedBanks[b.bank];
      var arrow = expanded ? "▾ " : "▸ ";
      rows.push(
        '<tr class="bank-row" data-bank="' + esc(b.bank) + '">' +
        '<td><button type="button" class="sort-btn bank-toggle" data-bank="' + esc(b.bank) + '" aria-expanded="' + (expanded ? "true" : "false") + '">' +
        arrow + esc(b.bank) + "</button></td>" +
        "<td>" + esc(normDash(b.available_fmt)) + "</td>" +
        "<td>" + esc(normDash(b.unlocks_59half_fmt)) + "</td>" +
        "<td><strong>" + esc(normDash(b.total_fmt)) + "</strong></td></tr>"
      );
      if (expanded) {
        (b.accounts || []).forEach(function (a) {
          var acctKey = b.bank + "::" + a.account;
          var acctExp = !!state.expandedAccounts[acctKey];
          var lots = a.lots || [];
          var aArrow = lots.length ? (acctExp ? "▾ " : "▸ ") : "";
          rows.push(
            '<tr class="sub-row acct-sub-row" data-acct-key="' + esc(acctKey) + '">' +
            "<td>" + (lots.length
              ? '<button type="button" class="sort-btn acct-toggle" data-acct-key="' + esc(acctKey) + '" aria-expanded="' + (acctExp ? "true" : "false") + '">' + aArrow + esc(a.account) + "</button>"
              : esc(a.account)) + "</td>" +
            "<td>" + esc(normDash(a.available_fmt)) + "</td>" +
            "<td>" + esc(normDash(a.unlocks_59half_fmt)) + "</td>" +
            "<td>" + esc(normDash(a.total_fmt)) + "</td></tr>"
          );
          if (acctExp && lots.length) {
            lots.forEach(function (lot) {
              var qtyTxt = lot.is_cash
                ? "Cash balance"
                : (Number(lot.shares || 0).toLocaleString("en-US", { maximumFractionDigits: 4 }) + " sh @ " + normDash(lot.price_fmt));
              rows.push(
                '<tr class="lot-sub-row" data-acct-key="' + esc(acctKey) + '" data-lot-asset="' + esc(lot.asset) + '">' +
                "<td>" + esc(lot.label) + "</td>" +
                '<td colspan="2">' + esc(qtyTxt) + "</td>" +
                "<td>" + esc(normDash(lot.value_fmt)) + "</td></tr>"
              );
            });
          }
        });
      }
    });
    if (!rows.length) {
      rows.push('<tr><td colspan="4" class="sub">No accounts with holdings yet.</td></tr>');
    } else {
      rows.push(
        '<tr class="total-row"><td>Total</td><td>' + esc(normDash(liq.available_total_fmt)) +
        "</td><td>" + esc(normDash(liq.unlocks_59half_total_fmt)) +
        "</td><td>" + esc(normDash(liq.grand_total_fmt)) + "</td></tr>"
      );
    }
    el("liq-body").innerHTML = rows.join("");
    Array.prototype.forEach.call(document.querySelectorAll(".bank-toggle"), function (btn) {
      btn.addEventListener("click", function () {
        var name = btn.getAttribute("data-bank");
        state.expandedBanks[name] = !state.expandedBanks[name];
        saveLiqExpandState();
        renderLiquidity(state.dashboard);
      });
    });
    Array.prototype.forEach.call(document.querySelectorAll(".acct-toggle"), function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-acct-key");
        state.expandedAccounts[key] = !state.expandedAccounts[key];
        saveLiqExpandState();
        renderLiquidity(state.dashboard);
      });
    });
    var expAllBtn = el("btn-liq-expand-all");
    if (expAllBtn && !expAllBtn._liqBound) {
      expAllBtn._liqBound = true;
      expAllBtn.addEventListener("click", function () {
        if (!state.dashboard || !state.dashboard.liquidity) return;
        (state.dashboard.liquidity.banks || []).forEach(function (b) {
          state.expandedBanks[b.bank] = true;
          (b.accounts || []).forEach(function (a) {
            state.expandedAccounts[b.bank + "::" + a.account] = true;
          });
        });
        saveLiqExpandState();
        renderLiquidity(state.dashboard);
      });
    }
    var colAllBtn = el("btn-liq-collapse-all");
    if (colAllBtn && !colAllBtn._liqBound) {
      colAllBtn._liqBound = true;
      colAllBtn.addEventListener("click", function () {
        state.expandedBanks = {};
        state.expandedAccounts = {};
        saveLiqExpandState();
        renderLiquidity(state.dashboard);
      });
    }
  }

  function renderDividends(d) {
    var dv = d && d.dividends;
    if (!dv) return;
    if (el("div-summary")) {
      el("div-summary").textContent =
        "Annual " + normDash(dv.annual_total_fmt) + " · MAGI-countable " + normDash(dv.magi_countable_total_fmt) +
        (dv.unknown_yield_count ? (" · " + dv.unknown_yield_count + " unknown yield") : "");
    }
    if (el("div-scope-note")) {
      el("div-scope-note").textContent = dv.scope_note || "";
    }
    if (el("div-cards")) {
      el("div-cards").innerHTML = [
        '<div class="card"><div class="card-title">Annual distributions</div><div class="card-value">' + esc(normDash(dv.annual_total_fmt)) + '</div><div class="card-detail">' + (dv.unknown_yield_count ? (dv.unknown_yield_count + ' row(s) missing yield "?"') : "All taxable rows priced") + "</div></div>",
        '<div class="card"><div class="card-title">MAGI-countable</div><div class="card-value">' + esc(normDash(dv.magi_countable_total_fmt)) + '</div><div class="card-detail">Qualified + Ordinary (ROC excluded)</div></div>',
        '<div class="card"><div class="card-title">Qualified</div><div class="card-value">' + esc(normDash(dv.qualified_total_fmt)) + '</div><div class="card-detail">LTCG rates</div></div>',
        '<div class="card"><div class="card-title">Ordinary</div><div class="card-value">' + esc(normDash(dv.ordinary_total_fmt)) + '</div><div class="card-detail">Ordinary income rates</div></div>',
        '<div class="card"><div class="card-title">Return of capital (ROC)</div><div class="card-value">' + esc(normDash(dv.roc_total_fmt)) + '</div><div class="card-detail">Excluded from MAGI</div></div>'
      ].join("");
    }
    var tbody = el("div-body");
    var tfoot = el("div-foot");
    if (!tbody) return;
    var rows = dv.rows || [];
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="sub">No taxable holdings yet.</td></tr>';
      if (tfoot) tfoot.innerHTML = "";
      return;
    }
    var chars = ["Qualified", "Ordinary", "ROC", "None", "?"];
    tbody.innerHTML = rows.map(function (r) {
      var shTxt = Number(r.shares || 0).toLocaleString("en-US", { maximumFractionDigits: 4 });
      var yVal = r.yield_pct != null ? String(r.yield_pct) : "";
      var yPh = r.character === "None" ? "—" : "?";
      var opts = chars.map(function (c) {
        var lbl = c === "ROC" ? "Return of capital (ROC)" : c;
        return '<option value="' + esc(c) + '"' + (r.character === c ? " selected" : "") + ">" + esc(lbl) + "</option>";
      }).join("");
      var src = r.yield_source || (r.yield_overridden ? "override" : (r.yield_pct != null ? "fetched" : (r.character === "None" ? "none" : "missing")));
      var badgeHtml = src === "override"
        ? '<span class="div-badge div-badge-override" title="Manual override (saved in profile.json)">Override</span>'
        : src === "fetched"
        ? '<span class="div-badge div-badge-fetched" title="Fetched via Refresh quotes (saved in prices_cache.json)">Fetched</span>'
        : src === "none"
        ? ""
        : '<span class="div-badge div-badge-unknown" title="Yield unavailable — click Refresh quotes or enter an override">? Fetch on Refresh</span>';
      return '<tr data-div-ticker="' + esc(r.ticker) + '">' +
        "<td><strong>" + esc(r.ticker) + "</strong></td>" +
        "<td>" + esc(r.account) + "</td>" +
        "<td>" + esc(shTxt) + "</td>" +
        "<td>" + esc(normDash(r.price_fmt)) + "</td>" +
        '<td><div class="div-yield-cell"><input type="number" step="any" min="0" max="100" class="div-override-input" data-div-yield="' + esc(r.ticker) + '" value="' + esc(yVal) + '" placeholder="' + esc(yPh) + '" aria-label="Yield % for ' + esc(r.ticker) + '">' + badgeHtml + "</div></td>" +
        "<td><strong>" + esc(r.annual_income_fmt) + "</strong></td>" +
        '<td><div class="inline-controls"><select class="div-char-select" data-div-char="' + esc(r.ticker) + '" aria-label="Character for ' + esc(r.ticker) + '">' + opts + '</select><button type="button" class="btn secondary sm div-save-btn" data-div-save="' + esc(r.ticker) + '">Save</button></div></td>' +
        "</tr>";
    }).join("");

    if (tfoot) {
      tfoot.innerHTML =
        '<tr class="total-row">' +
        '<td colspan="5">Total annual · Qualified ' + esc(normDash(dv.qualified_total_fmt)) +
        " · Ordinary " + esc(normDash(dv.ordinary_total_fmt)) +
        " · ROC " + esc(normDash(dv.roc_total_fmt)) +
        " · <strong>MAGI-countable " + esc(normDash(dv.magi_countable_total_fmt)) + "</strong> (ROC excluded)</td>" +
        "<td><strong>" + esc(normDash(dv.annual_total_fmt)) + "</strong></td>" +
        "<td></td></tr>";
    }

    Array.prototype.forEach.call(tbody.querySelectorAll(".div-save-btn"), function (btn) {
      btn.addEventListener("click", async function () {
        var tk = btn.getAttribute("data-div-save");
        var rowEl = btn.closest("tr");
        var yInp = rowEl ? rowEl.querySelector(".div-override-input") : null;
        var cSel = rowEl ? rowEl.querySelector(".div-char-select") : null;
        try {
          var res = await apiPost("/api/dividend-override", {
            ticker: tk,
            yield_pct: yInp ? yInp.value : "",
            character: cSel ? cSel.value : ""
          });
          applyDashboard(res.dashboard);
          showMessage(res.message, false);
        } catch (err) {
          showMessage(err.message, true);
        }
      });
    });
  }

  function sortedHoldingRows(rows) {
    var copy = (rows || []).slice();
    var k = state.sortKey;
    var dir = state.sortDir;
    copy.sort(function (a, b) {
      if (k === "asset") {
        return dir * String(a.asset).localeCompare(String(b.asset));
      }
      var va = a[k];
      var vb = b[k];
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      return dir * (va - vb);
    });
    return copy;
  }

  function renderHoldings(d) {
    var h = d.holdings;
    el("hold-total").textContent = "Total " + normDash(h.total_fmt);
    var dl = el("acct-datalist");
    if (dl) {
      dl.innerHTML = (h.accounts || []).map(function (a) {
        return '<option value="' + esc(a.account) + '">';
      }).join("");
    }
    var homeAddr = el("home-addr-input");
    var homeVal = el("home-val-input");
    if (homeAddr) homeAddr.value = h.home.address || "";
    if (homeVal) homeVal.value = h.home.applied_value ? h.home.applied_value : "";
    var homeDispAddr = el("home-display-addr");
    var homeDispVal = el("home-display-val");
    if (homeDispAddr) homeDispAddr.textContent = h.home.address || "Not set (edit in Setup)";
    if (homeDispVal) homeDispVal.textContent = h.home.applied_value_fmt || "$0";

    var rowsHtml = [];
    sortedHoldingRows(h.rows).forEach(function (r) {
      var expanded = !!state.expandedAssets[r.asset];
      var hasLots = (r.lots || []).length > 0;
      var arrow = hasLots ? (expanded ? "▾ " : "▸ ") : "";
      var dpCls = r.day_pct == null ? "" : (r.day_pct < 0 ? "neg" : "pos");
      var isBtc = String(r.asset || "").toUpperCase() === "BTC";
      var sharesTxt = r.is_home ? "1" : (Number(r.shares || 0).toLocaleString("en-US", { maximumFractionDigits: isBtc ? 6 : 4 }));
      rowsHtml.push(
        "<tr>" +
        "<td>" + (hasLots
          ? '<button type="button" class="sort-btn asset-toggle" data-asset="' + esc(r.asset) + '">' + arrow + esc(r.asset) + "</button>"
          : esc(r.asset)) + "</td>" +
        "<td>" + esc(sharesTxt) + "</td>" +
        "<td>" + esc(normDash(r.price_fmt)) + "</td>" +
        '<td class="' + dpCls + '">' + esc(normDash(r.day_pct_fmt)) + "</td>" +
        "<td>" + esc(normDash(r.avg_cost_fmt)) + "</td>" +
        "<td><strong>" + esc(normDash(r.value_fmt)) + "</strong></td>" +
        "<td>" + (hasLots
          ? '<button type="button" class="btn secondary sm asset-toggle" data-asset="' + esc(r.asset) + '">' + (expanded ? "Hide" : "Expand") + "</button>"
          : "—") + "</td>" +
        "</tr>"
      );
      if (expanded && hasLots) {
        r.lots.forEach(function (lot) {
          rowsHtml.push(
            '<tr class="sub-row"><td colspan="7">' +
            '<form class="lot-edit-form" data-idx="' + esc(lot.idx) + '" data-cash="' + (r.is_cash ? "1" : "0") + '" novalidate>' +
            "<strong>" + esc(lot.bank ? lot.bank + " · " : "") + esc(lot.account) + "</strong>" +
            ' <span class="sub">(' + esc(lot.account_type || "") + ")</span>" +
            ' <label>Qty <input type="number" step="any" name="shares" value="' + esc(lot.shares) + '"></label>' +
            (r.is_cash ? "" :
              ' <label>Cost <input type="number" step="any" name="cost_per_share" value="' + esc(lot.cost == null ? "" : lot.cost) + '" placeholder="?"></label>' +
              ' <label>Acq <input type="text" name="acquired_date" value="' + esc(lot.acquired || "") + '" placeholder="YYYY-MM-DD"></label>') +
            ' <span class="sub">' + esc(normDash(lot.value_fmt)) + "</span>" +
            ' <button type="submit" class="btn primary sm">Save</button>' +
            ' <button type="button" class="btn danger sm lot-del-btn" data-idx="' + esc(lot.idx) + '">Delete</button>' +
            "</form></td></tr>"
          );
        });
      }
    });
    if (!rowsHtml.length) {
      rowsHtml.push('<tr><td colspan="7" class="sub">No holdings yet — add a row below or upload a template CSV in Backup.</td></tr>');
    }
    el("hold-body").innerHTML = rowsHtml.join("");

    Array.prototype.forEach.call(document.querySelectorAll(".asset-toggle"), function (btn) {
      btn.addEventListener("click", function () {
        var asset = btn.getAttribute("data-asset");
        state.expandedAssets[asset] = !state.expandedAssets[asset];
        renderHoldings(state.dashboard);
      });
    });

    Array.prototype.forEach.call(document.querySelectorAll(".lot-edit-form"), function (form) {
      form.addEventListener("submit", async function (ev) {
        ev.preventDefault();
        var fd = new FormData(form);
        var payload = {
          idx: Number(form.getAttribute("data-idx")),
          shares: fd.get("shares")
        };
        if (form.getAttribute("data-cash") !== "1") {
          payload.cost_per_share = fd.get("cost_per_share");
          payload.acquired_date = fd.get("acquired_date");
        }
        try {
          var res = await apiPost("/api/holding/update", payload);
          applyDashboard(res.dashboard);
          showMessage(res.message, false);
        } catch (err) {
          showMessage(err.message, true);
        }
      });
    });

    Array.prototype.forEach.call(document.querySelectorAll(".lot-del-btn"), function (btn) {
      btn.addEventListener("click", async function () {
        try {
          var res = await apiPost("/api/holding/delete", { idx: Number(btn.getAttribute("data-idx")) });
          applyDashboard(res.dashboard);
          showMessage(res.message, false);
        } catch (err) {
          showMessage(err.message, true);
        }
      });
    });
  }

  function renderAllocation(d) {
    var a = d.allocation;
    var hasValue = a && a.total > 0;
    el("alloc-total").textContent = "Total " + normDash(a.total_fmt);
    el("alloc-body").innerHTML = (a.rows || []).map(function (r) {
      if (!hasValue) {
        return "<tr><td>" + esc(r.bucket) + "</td>" +
          "<td>$0</td>" +
          "<td>—</td>" +
          "<td>" + esc(normDash(r.target_pct_fmt)) + "</td>" +
          "<td>—</td>" +
          "<td>—</td>" +
          "<td>—</td>" +
          "<td>—</td></tr>";
      }
      // Consistent color meaning: over target (trim) = neg, under target (add) = pos — no green/red flips
      var isOver = r.dev_pp != null && r.dev_pp > 0;
      var isUnder = r.dev_pp != null && r.dev_pp < 0;
      var allocCls = isOver ? "neg" : (isUnder ? "pos" : "");
      var ytdCls = r.ytd_neg ? "neg" : (r.ytd_dollar != null && r.ytd_dollar > 0 ? "pos" : "");
      return "<tr><td>" + esc(r.bucket) + "</td>" +
        "<td>" + esc(normDash(r.actual_fmt)) + "</td>" +
        "<td>" + esc(normDash(r.actual_pct_fmt)) + "</td>" +
        "<td>" + esc(normDash(r.target_pct_fmt)) + "</td>" +
        '<td class="' + allocCls + '">' + esc(normDash(r.dev_pp_fmt)) + "</td>" +
        '<td class="' + allocCls + '">' + esc(normDash(r.rebal_fmt)) + "</td>" +
        '<td class="' + ytdCls + '">' + esc(normDash(r.ytd_dollar_fmt || "—")) + "</td>" +
        '<td class="' + ytdCls + '">' + esc(normDash(r.ytd_pct_fmt || "—")) + "</td></tr>";
    }).join("");
    renderAllocationChart(a);
  }

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function bindChartTooltips(box) {
    if (!box) return;
    box.style.position = "relative";
    var tip = box.querySelector(".chart-tooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "chart-tooltip";
      tip.setAttribute("role", "status");
      tip.setAttribute("aria-live", "polite");
      tip.hidden = true;
      box.appendChild(tip);
    }
    var showTip = function (ev) {
      var target = ev.target && ev.target.closest ? ev.target.closest("[data-tip]") : null;
      if (!target) {
        tip.hidden = true;
        return;
      }
      var text = target.getAttribute("data-tip");
      if (!text) {
        tip.hidden = true;
        return;
      }
      tip.textContent = text;
      tip.hidden = false;
      var rect = box.getBoundingClientRect();
      var cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX) - rect.left;
      var cy = (ev.touches && ev.touches[0] ? ev.touches[0].clientY : ev.clientY) - rect.top;
      var left = Math.max(8, Math.min(rect.width - tip.offsetWidth - 8, cx - tip.offsetWidth / 2));
      var top = Math.max(4, cy - tip.offsetHeight - 12);
      tip.style.left = left + "px";
      tip.style.top = top + "px";
    };
    box.onmousemove = showTip;
    box.onclick = showTip;
    box.ontouchstart = showTip;
    box.onmouseleave = function () { tip.hidden = true; };
  }

  function renderAllocationChart(alloc) {
    var box = el("alloc-chart-box");
    if (!box || !alloc || !alloc.rows || !alloc.rows.length) return;
    if (!alloc.total || alloc.total <= 0) {
      box.innerHTML = '<p class="sub">Add holdings or a home value to compare Actual vs STANDARD (15 / 15 / 35 / 15 / 20%).</p>';
      return;
    }
    var W = 680, H = 210, padL = 44, padR = 16, padT = 18, padB = 46;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var maxPct = 0.5;
    alloc.rows.forEach(function (r) {
      if ((r.actual_pct || 0) > maxPct) maxPct = Math.ceil((r.actual_pct || 0) * 10) / 10;
    });
    var cAct = cssVar("--chart-actual") || "#4285f4";
    var cStd = cssVar("--chart-std") || "#ea4335";
    var cGrid = cssVar("--chart-grid") || "#444";
    var cLbl = cssVar("--chart-label") || "#ccc";

    var legendHtml =
      '<div class="chart-legend">' +
      '<span style="color:' + cAct + '">■ Actual</span>' +
      '<span style="color:' + cStd + '">■ STANDARD</span>' +
      "</div>";

    var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Actual vs STANDARD allocation chart">'];
    [0, 0.25, 0.5].forEach(function (tick) {
      if (tick > maxPct) return;
      var y = padT + plotH * (1 - tick / maxPct);
      parts.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="' + cGrid + '"/>');
      parts.push('<text x="' + (padL - 6) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">' + Math.round(tick * 100) + "%</text>");
    });
    var step = plotW / alloc.rows.length;
    var bw = Math.min(28, step * 0.32);
    alloc.rows.forEach(function (r, i) {
      var cx = padL + step * (i + 0.5);
      var hAct = plotH * ((r.actual_pct || 0) / maxPct);
      var hStd = plotH * ((r.target_pct || 0) / maxPct);
      var actUsd = r.actual_fmt && r.actual_fmt !== "--"
        ? r.actual_fmt
        : fmtUsd(r.actual != null ? r.actual : (r.value || 0));
      var devPp = r.deviation_pp != null
        ? Number(r.deviation_pp)
        : (r.diff_pp != null ? Number(r.diff_pp) : ((r.actual_pct || 0) - (r.target_pct || 0)) * 100);
      var devStr = r.deviation_pp_fmt && r.deviation_pp_fmt !== "--"
        ? r.deviation_pp_fmt
        : ((devPp < 0 ? "-" + Math.abs(devPp).toFixed(1) + "pp" : "+" + devPp.toFixed(1) + "pp"));
      var tip = esc(
        r.bucket + ": Actual " + ((r.actual_pct || 0) * 100).toFixed(1) + "% (" + actUsd +
        ") vs STANDARD " + ((r.target_pct || 0) * 100).toFixed(0) + "% · " + devStr
      );
      parts.push('<rect class="chart-hit" x="' + (cx - bw - 2).toFixed(1) + '" y="' + (padT + plotH - hAct).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + hAct.toFixed(1) + '" fill="' + cAct + '" rx="3" data-tip="' + tip + '"><title>' + tip + "</title></rect>");
      parts.push('<rect class="chart-hit" x="' + (cx + 2).toFixed(1) + '" y="' + (padT + plotH - hStd).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + hStd.toFixed(1) + '" fill="' + cStd + '" rx="3" opacity="0.8" data-tip="' + tip + '"><title>' + tip + "</title></rect>");
      parts.push('<rect class="chart-hit" x="' + (padL + i * step).toFixed(1) + '" y="' + padT + '" width="' + step.toFixed(1) + '" height="' + plotH + '" fill="transparent" data-tip="' + tip + '"><title>' + tip + "</title></rect>");
      var shortName = String(r.bucket).split(" ")[0];
      parts.push('<text x="' + cx.toFixed(1) + '" y="' + (H - 16) + '" text-anchor="middle" font-size="11" fill="' + cLbl + '">' + esc(shortName) + "</text>");
    });
    parts.push("</svg>");
    box.innerHTML = legendHtml + parts.join("");
    bindChartTooltips(box);
  }

  function renderDrift(d) {
    var dr = d.drift;
    var actCls = dr.actual_ytd == null ? "" : (dr.actual_ytd < 0 ? "neg" : "pos");
    var stdCls = dr.standard_ytd == null ? "" : (dr.standard_ytd < 0 ? "neg" : "pos");
    var ppCls = dr.drift_pp == null ? "" : (dr.drift_pp < 0 ? "neg" : "pos");
    var dolCls = dr.drift_dollar == null ? "" : (dr.drift_dollar < 0 ? "neg" : "pos");
    var driftPpTxt = fmtSignedDrift(dr.drift_pp_fmt);
    var driftDolTxt = normDash(dr.drift_dollar_fmt);
    el("drift-summary").innerHTML =
      "Baseline (" + esc(dr.baseline_date || "missing") + "): <strong>" + esc(normDash(dr.baseline_total_fmt)) + "</strong>" +
      ' · Actual YTD <span class="' + actCls + '">' + esc(normDash(dr.actual_ytd_fmt)) + "</span>" +
      ' vs STANDARD YTD <span class="' + stdCls + '">' + esc(normDash(dr.standard_ytd_fmt)) + "</span>" +
      ' · Drift <strong class="' + ppCls + '">' + esc(driftPpTxt) + "</strong>" +
      (driftDolTxt && driftDolTxt !== "—" ? (' · <span class="' + dolCls + '">' + esc(driftDolTxt) + "</span>") : "");

    // Show the drift baseline notice once here in Drift (never duplicated on Overview).
    el("drift-notice-box").innerHTML = dr.baseline_notice
      ? '<div class="notice-item" role="alert">' + esc(dr.baseline_notice) + "</div>"
      : "";

    var sd = el("seed-date");
    var sl = el("seed-liquid");
    var sh = el("seed-home");
    if (sd && !sd.value) sd.value = dr.baseline_date || (dr.year + "-01-01");
    if (sl && !sl.value && dr.baseline_liquid != null) sl.value = Math.round(dr.baseline_liquid);
    if (sh && !sh.value && dr.baseline_home != null) sh.value = Math.round(dr.baseline_home);

    renderDriftChart(dr);
  }

  function renderDriftChart(dr) {
    var box = el("drift-chart-box");
    if (!box) return;
    var ch = dr && dr.chart;
    var hasAct = ch && ch.actual_dates && ch.actual_dates.length > 0;
    var bp = ch && ch.baseline_point;
    var tp = ch && ch.today_point;
    var capEl = el("drift-chart-caption");
    if (!ch || (!hasAct && !bp && !tp)) {
      box.innerHTML = '<p class="sub">No drift closes logged yet.</p>';
      return;
    }
    var W = 680, H = 230, padL = 62, padR = 18, padT = 18, padB = 34;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var allDates = (ch.actual_dates || []).slice();
    var allVals = (ch.actual || []).slice();
    if (bp) {
      allDates.push(bp.date);
      allVals.push(bp.value);
    }
    if (tp) {
      allDates.push(tp.date);
      allVals.push(tp.actual);
      if (state.showStandard && tp.standard != null) allVals.push(tp.standard);
    }
    if (state.showStandard && ch.standard_dates && ch.standard_dates.length) {
      allDates = allDates.concat(ch.standard_dates);
      allVals = allVals.concat(ch.standard || []);
    }
    var times = allDates.map(function (s) { return Date.parse(s + "T00:00:00Z"); });
    var minT = Math.min.apply(null, times);
    var maxT = Math.max.apply(null, times);
    if (maxT === minT) maxT = minT + 86400000;
    var minV = Math.min.apply(null, allVals);
    var maxV = Math.max.apply(null, allVals);
    var padV = Math.max((maxV - minV) * 0.12, 25000);
    minV = Math.max(0, minV - padV);
    maxV = maxV + padV;

    function sx(dateStr) {
      var t = Date.parse(dateStr + "T00:00:00Z");
      return padL + plotW * ((t - minT) / (maxT - minT));
    }
    function sy(v) {
      return padT + plotH * (1 - (v - minV) / (maxV - minV));
    }
    function poly(dates, vals) {
      return dates.map(function (dt, i) {
        return sx(dt).toFixed(1) + "," + sy(vals[i]).toFixed(1);
      }).join(" ");
    }

    var cAct = cssVar("--chart-actual") || "#4285f4";
    var cStd = cssVar("--chart-std") || "#ea4335";
    var cGrid = cssVar("--chart-grid") || "#444";
    var cLbl = cssVar("--chart-label") || "#ccc";

    var isFallback = ch.standard_source === "segment-fallback";
    var stdLegend = isFallback
      ? "┄ Standard (baseline → today fallback, dashed)"
      : "┄ Standard (logged closes, dashed)";
    var legendParts = [
      '<span style="color:' + cAct + '">━ Actual (logged closes)</span>'
    ];
    if (state.showStandard && ch.standard_dates && ch.standard_dates.length) {
      legendParts.push('<span style="color:' + cStd + '">' + esc(stdLegend) + "</span>");
    }
    if (bp) {
      legendParts.push("<span>● Jan-1 baseline (" + esc(bp.date) + ")</span>");
    }
    if (tp) {
      legendParts.push("<span>○ Live (" + esc(tp.date) + ")</span>");
    }
    var legendHtml = '<div class="chart-legend">' + legendParts.join("") + "</div>";

    var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Actual vs Standard drift chart">'];
    for (var g = 0; g <= 3; g++) {
      var v = minV + (maxV - minV) * (g / 3);
      var y = sy(v);
      parts.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="' + cGrid + '"/>');
      parts.push('<text x="' + (padL - 6) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">$' + (v / 1e6).toFixed(2) + "M</text>");
    }
    if (bp && ch.gap) {
      if (ch.actual_dates && ch.actual_dates.length) {
        parts.push(
          '<polyline class="gap-connector-actual" fill="none" stroke="' + cAct + '" stroke-width="1.8" stroke-dasharray="2 6" opacity="0.5" points="' +
          sx(bp.date).toFixed(1) + "," + sy(bp.value).toFixed(1) + " " +
          sx(ch.actual_dates[0]).toFixed(1) + "," + sy(ch.actual[0]).toFixed(1) + '"/>'
        );
      }
      if (state.showStandard && ch.standard_source === "logged" && ch.standard_dates && ch.standard_dates.length) {
        parts.push(
          '<polyline class="gap-connector-standard" fill="none" stroke="' + cStd + '" stroke-width="1.8" stroke-dasharray="2 6" opacity="0.5" points="' +
          sx(bp.date).toFixed(1) + "," + sy(bp.value).toFixed(1) + " " +
          sx(ch.standard_dates[0]).toFixed(1) + "," + sy(ch.standard[0]).toFixed(1) + '"/>'
        );
      }
    }
    // Trailing gap from last logged close to live today (faint dotted connector, never solid)
    if (tp && ch.trailing_gap) {
      if (ch.actual_dates && ch.actual_dates.length) {
        var lastIdx = ch.actual_dates.length - 1;
        parts.push(
          '<polyline class="trailing-gap-actual" fill="none" stroke="' + cAct + '" stroke-width="1.6" stroke-dasharray="2 6" opacity="0.5" points="' +
          sx(ch.actual_dates[lastIdx]).toFixed(1) + "," + sy(ch.actual[lastIdx]).toFixed(1) + " " +
          sx(tp.date).toFixed(1) + "," + sy(tp.actual).toFixed(1) + '"/>'
        );
      }
      if (state.showStandard && tp.standard != null && ch.standard_source === "logged" && ch.standard_dates && ch.standard_dates.length) {
        var lastStdIdx = ch.standard_dates.length - 1;
        parts.push(
          '<polyline class="trailing-gap-standard" fill="none" stroke="' + cStd + '" stroke-width="1.6" stroke-dasharray="2 6" opacity="0.5" points="' +
          sx(ch.standard_dates[lastStdIdx]).toFixed(1) + "," + sy(ch.standard[lastStdIdx]).toFixed(1) + " " +
          sx(tp.date).toFixed(1) + "," + sy(tp.standard).toFixed(1) + '"/>'
        );
      }
    }
    // Internal gaps between logged closes (>45 days): faint dotted connector + label
    (ch.internal_gaps || []).forEach(function (ig) {
      parts.push(
        '<polyline class="internal-gap-actual" fill="none" stroke="' + cAct + '" stroke-width="1.6" stroke-dasharray="2 6" opacity="0.5" points="' +
        sx(ig.start_date).toFixed(1) + "," + sy(ig.start_val).toFixed(1) + " " +
        sx(ig.end_date).toFixed(1) + "," + sy(ig.end_val).toFixed(1) + '"/>'
      );
    });
    if (state.showStandard) {
      (ch.standard_internal_gaps || []).forEach(function (ig) {
        parts.push(
          '<polyline class="internal-gap-standard" fill="none" stroke="' + cStd + '" stroke-width="1.6" stroke-dasharray="2 6" opacity="0.5" points="' +
          sx(ig.start_date).toFixed(1) + "," + sy(ig.start_val).toFixed(1) + " " +
          sx(ig.end_date).toFixed(1) + "," + sy(ig.end_val).toFixed(1) + '"/>'
        );
      });
    }
    var stdSegs = (ch.standard_segments && ch.standard_segments.length)
      ? ch.standard_segments
      : ((ch.standard_dates && ch.standard_dates.length) ? [{ dates: ch.standard_dates, values: ch.standard }] : []);
    if (state.showStandard) {
      stdSegs.forEach(function (seg) {
        if (seg.dates.length >= 2) {
          parts.push('<polyline class="series-standard" fill="none" stroke="' + cStd + '" stroke-width="2.2" stroke-dasharray="7 5" points="' + poly(seg.dates, seg.values) + '"/>');
        } else if (seg.dates.length === 1) {
          parts.push('<circle cx="' + sx(seg.dates[0]).toFixed(1) + '" cy="' + sy(seg.values[0]).toFixed(1) + '" r="4" fill="' + cStd + '"/>');
        }
      });
    }
    var actSegs = (ch.actual_segments && ch.actual_segments.length)
      ? ch.actual_segments
      : ((ch.actual_dates && ch.actual_dates.length) ? [{ dates: ch.actual_dates, values: ch.actual }] : []);
    actSegs.forEach(function (seg) {
      if (seg.dates.length >= 2) {
        parts.push('<polyline class="series-actual" fill="none" stroke="' + cAct + '" stroke-width="2.5" points="' + poly(seg.dates, seg.values) + '"/>');
      } else if (seg.dates.length === 1) {
        parts.push('<circle cx="' + sx(seg.dates[0]).toFixed(1) + '" cy="' + sy(seg.values[0]).toFixed(1) + '" r="4.5" fill="' + cAct + '"/>');
      }
    });
    // Interactive hover/tap hit points on every logged close
    var stdByDate = {};
    if (ch.standard_dates && ch.standard) {
      ch.standard_dates.forEach(function (dt, idx) { stdByDate[dt] = ch.standard[idx]; });
    }
    (ch.actual_dates || []).forEach(function (dt, idx) {
      var av = ch.actual[idx];
      var sv = stdByDate[dt];
      var tip = esc(dt + " · Actual " + fmtUsd(av) + (sv != null ? (" · Standard " + fmtUsd(sv)) : ""));
      parts.push(
        '<circle class="chart-hit" cx="' + sx(dt).toFixed(1) + '" cy="' + sy(av).toFixed(1) + '" r="5" fill="' + cAct + '" opacity="0.01" data-tip="' + tip + '"><title>' + tip + "</title></circle>"
      );
    });
    if (bp) {
      var bpTip = esc("Baseline (" + bp.date + "): " + fmtUsd(bp.value));
      parts.push(
        '<circle class="baseline-dot chart-hit" cx="' + sx(bp.date).toFixed(1) + '" cy="' + sy(bp.value).toFixed(1) + '" r="5" fill="' + cAct + '" stroke="' + cLbl + '" stroke-width="1.5" data-tip="' + bpTip + '">' +
        "<title>" + bpTip + "</title></circle>"
      );
    }
    if (tp) {
      var tpTip = esc("Live (" + tp.date + ") · Actual " + fmtUsd(tp.actual) + (tp.standard != null ? (" · Standard " + fmtUsd(tp.standard)) : ""));
      parts.push(
        '<circle class="today-dot chart-hit" cx="' + sx(tp.date).toFixed(1) + '" cy="' + sy(tp.actual).toFixed(1) + '" r="4.5" fill="none" stroke="' + cAct + '" stroke-width="2" data-tip="' + tpTip + '">' +
        "<title>" + tpTip + "</title></circle>"
      );
    }
    function shortenGapNote(note) {
      return String(note || "").replace(/^No closes logged\s+/i, "No closes ");
    }
    var gapSpecs = [];
    if (ch.gap && ch.gap.note) {
      gapSpecs.push({ rawX: (sx(ch.gap.start_date) + sx(ch.gap.end_date)) / 2, cls: "gap-note", text: shortenGapNote(ch.gap.note), fs: "10.5" });
    }
    (ch.internal_gaps || []).forEach(function (ig) {
      if (ig.note) {
        gapSpecs.push({ rawX: (sx(ig.start_date) + sx(ig.end_date)) / 2, cls: "internal-gap-note", text: shortenGapNote(ig.note), fs: "10" });
      }
    });
    if (ch.trailing_gap && ch.trailing_gap.note) {
      gapSpecs.push({ rawX: (sx(ch.trailing_gap.start_date) + sx(ch.trailing_gap.end_date)) / 2, cls: "trailing-gap-note", text: shortenGapNote(ch.trailing_gap.note), fs: "10" });
    }
    gapSpecs.forEach(function (gs, idx) {
      parts.push(
        '<text class="' + gs.cls + ' drift-gap-lbl" data-raw-x="' + gs.rawX.toFixed(1) + '" x="' + gs.rawX.toFixed(1) + '" y="' + (padT + 14 + idx * 20) + '" text-anchor="middle" font-size="' + gs.fs + '" fill="' + cLbl + '" opacity="0.9">' +
        esc(gs.text) + "</text>"
      );
    });
    var firstD = allDates.slice().sort()[0];
    var lastD = allDates.slice().sort().slice(-1)[0];
    parts.push('<text x="' + padL + '" y="' + (H - 8) + '" font-size="11" fill="' + cLbl + '">' + esc(firstD) + "</text>");
    parts.push('<text x="' + (W - padR) + '" y="' + (H - 8) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">' + esc(lastD) + "</text>");
    parts.push("</svg>");
    box.innerHTML = legendHtml + parts.join("");

    // Measured SVG getBBox() layout: clamp inside plot, stagger rows (>=18px), never collide with other labels or baseline/today dots.
    var svgEl = box.querySelector("svg");
    if (svgEl) {
      var obstacles = [];
      if (bp) {
        obstacles.push({ x1: sx(bp.date) - 10, y1: sy(bp.value) - 10, x2: sx(bp.date) + 10, y2: sy(bp.value) + 10 });
      }
      if (tp) {
        obstacles.push({ x1: sx(tp.date) - 10, y1: sy(tp.actual) - 10, x2: sx(tp.date) + 10, y2: sy(tp.actual) + 10 });
      }
      var placedBoxes = [];
      var lblNodes = svgEl.querySelectorAll("text.drift-gap-lbl");
      lblNodes.forEach(function (node) {
        var rawX = parseFloat(node.getAttribute("data-raw-x")) || (padL + plotW / 2);
        var wEst = (node.textContent || "").length * 6.8 + 10;
        var hEst = 13;
        try {
          var bb = node.getBBox();
          if (bb && bb.width > 0) wEst = bb.width;
          if (bb && bb.height > 0) hEst = bb.height;
        } catch (_e) {}
        var halfW = wEst / 2 + 4;
        var cx = Math.max(padL + halfW, Math.min(W - padR - halfW, rawX));
        var rowStep = Math.max(18, Math.ceil(hEst) + 6);
        var y = padT + Math.ceil(hEst) + 2;
        var maxY = padT + plotH - 6;
        function boxAt(tx, ty) {
          return { x1: tx - halfW, y1: ty - hEst - 2, x2: tx + halfW, y2: ty + 4 };
        }
        function overlaps(a, b) {
          return !(a.x2 < b.x1 || a.x1 > b.x2 || a.y2 < b.y1 || a.y1 > b.y2);
        }
        var guard = 0;
        while (guard < 16) {
          var cand = boxAt(cx, y);
          var hit = placedBoxes.some(function (b) { return overlaps(cand, b); }) ||
            obstacles.some(function (b) { return overlaps(cand, b); });
          if (!hit) break;
          y += rowStep;
          if (y > maxY) {
            y = maxY;
            break;
          }
          guard++;
        }
        node.setAttribute("x", cx.toFixed(1));
        node.setAttribute("y", y.toFixed(1));
        placedBoxes.push(boxAt(cx, y));
      });
    }
    bindChartTooltips(box);

    if (capEl) {
      if (isFallback && ch.standard_caption) {
        capEl.textContent = ch.standard_caption;
      } else {
        capEl.textContent =
          "Actual = logged closes only; Standard = logged standard totals (dashed). " +
          "Baseline & live today shown as dots with faint dotted connectors across unlogged gaps.";
      }
    }
  }

  // ---------------- Version 2: Expense Projection, Capacity, Monte Carlo ----------------
  function calcMonthlyPI(balance, ratePct, termYears) {
    var bal = Math.max(0, Number(balance || 0));
    var n = Math.max(1, Math.round(Number(termYears || 30))) * 12;
    if (bal <= 0) return 0;
    var r = Math.max(0, Number(ratePct || 0)) / 100 / 12;
    if (r === 0) return bal / n;
    var f = Math.pow(1 + r, n);
    return bal * (r * f) / (f - 1);
  }

  function updateMortgagePreview() {
    var balEl = el("exp-mort-bal");
    var rateEl = el("exp-mort-rate");
    var termEl = el("exp-mort-term");
    var startEl = el("exp-mort-start");
    var prevEl = el("exp-mort-preview");
    if (!balEl || !rateEl || !termEl) return;
    var bal = Math.max(0, Number(balEl.value || 0));
    var rate = Math.max(0, Number(rateEl.value || 0));
    var term = Number(termEl.value || 30);
    var startYr = Number((startEl && startEl.value) || (new Date().getFullYear() + 1));
    [30, 20, 15, 10].forEach(function (t, i) {
      if (termEl.options[i]) {
        var mo = calcMonthlyPI(bal, rate, t);
        termEl.options[i].textContent = bal > 0
          ? (t + " yr fixed — $" + mo.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "/mo")
          : (t + " yr fixed");
      }
    });
    if (prevEl) {
      if (bal > 0) {
        var moSel = calcMonthlyPI(bal, rate, term);
        var totInt = Math.max(0, Math.round(moSel * term * 12 - bal));
        var payoffYr = startYr + term - 1;
        prevEl.textContent =
          "Fixed P&I: $" + moSel.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) +
          "/mo (" + fmtUsd(moSel * 12) + "/yr, never inflated) · Payoff " + payoffYr +
          " · Total interest " + fmtUsd(totInt) + ". ARM (5/7/10 adjusts) not modeled.";
      } else {
        prevEl.textContent = "Fixed P&I is never inflated. ARM (5/7/10 adjusts) is not modeled.";
      }
    }
  }

  function renderExpensesChart(exp) {
    var box = el("exp-chart-box");
    if (!box || !exp || !exp.rows || !exp.rows.length) return;
    var rows = exp.rows;
    var W = 680, H = 224, padL = 62, padR = 16, padT = 22, padB = 34;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var rawMax = Math.max(
      50000,
      Math.max.apply(null, rows.map(function (r) { return r.gross_total || ((r.buckets_total || 0) + (r.tax || 0)) || r.net_total || 0; })) * 1.06
    );
    var axis = niceChartAxis(rawMax, 3);
    var maxV = axis.max;
    var cGrid = cssVar("--chart-grid") || "#444";
    var cLbl = cssVar("--chart-label") || "#ccc";
    var colors = {
      living: "#60a5fa",
      travel: "#38bdf8",
      education: "#f59e0b",
      medical: "#f87171",
      property_tax: "#34d399",
      mortgage: "#fb923c",
      tax: "#a78bfa"
    };

    var legendItems = [
      { key: "living", label: "Living", color: colors.living },
      { key: "travel", label: "Travel", color: colors.travel },
      { key: "education", label: "Education", color: colors.education },
      { key: "medical", label: "Medical", color: colors.medical },
      { key: "property_tax", label: "Property tax", color: colors.property_tax },
      { key: "mortgage", label: "Mortgage", color: colors.mortgage },
      { key: "tax", label: "Tax", color: colors.tax }
    ].filter(function (it) {
      return rows.some(function (r) { return (r[it.key] || 0) > 0; });
    });
    var legend =
      '<div class="chart-legend">' +
      legendItems.map(function (it) {
        return '<span style="color:' + it.color + '">■ ' + it.label + "</span>";
      }).join("") +
      "</div>";

    var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Expense projection stacked bar chart">'];
    axis.ticks.forEach(function (v) {
      var y = padT + plotH * (1 - v / maxV);
      parts.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="' + cGrid + '"/>');
      parts.push('<text x="' + (padL - 6) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">' + fmtCompactUsd(v) + "</text>");
    });

    var step = plotW / rows.length;
    var bw = Math.max(4, step * 0.72);
    var keys = ["living", "travel", "education", "medical", "property_tax", "mortgage", "tax"];
    rows.forEach(function (r, idx) {
      var x = padL + idx * step + (step - bw) / 2;
      var curY = padT + plotH;
      var grossVal = r.gross_total != null ? r.gross_total : ((r.buckets_total || 0) + (r.tax || 0));
      var netVal = r.net_draw != null ? r.net_draw : r.net_total;
      var tip = esc(
        r.year + " (Age " + r.age + ") · Gross expenses " + fmtUsd(grossVal) +
        (r.other_income ? (" · Other income (" + fmtUsd(r.other_income) + ")") : "") +
        " · Net Draw " + fmtUsd(netVal) +
        " [Living " + fmtUsd(r.living) +
        (r.travel ? (", Travel " + fmtUsd(r.travel)) : "") +
        (r.education ? (", Edu " + fmtUsd(r.education)) : "") +
        (r.medical ? (", Med " + fmtUsd(r.medical)) : "") +
        ", Prop " + fmtUsd(r.property_tax) +
        (r.mortgage ? (", Mortgage " + fmtUsd(r.mortgage)) : "") +
        ", Tax " + fmtUsd(r.tax) + "]"
      );
      keys.forEach(function (k) {
        var val = Math.max(0, r[k] || 0);
        var h = plotH * (val / maxV);
        if (h > 0.3) {
          curY -= h;
          parts.push('<rect class="chart-hit" x="' + x.toFixed(1) + '" y="' + curY.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + h.toFixed(1) + '" fill="' + colors[k] + '" data-tip="' + tip + '"><title>' + tip + "</title></rect>");
        }
      });
      parts.push('<rect class="chart-hit" x="' + (padL + idx * step).toFixed(1) + '" y="' + padT + '" width="' + step.toFixed(1) + '" height="' + plotH + '" fill="transparent" data-tip="' + tip + '"><title>' + tip + "</title></rect>");
      if (r.is_65) {
        parts.push('<line x1="' + (x + bw / 2).toFixed(1) + '" y1="' + padT + '" x2="' + (x + bw / 2).toFixed(1) + '" y2="' + (padT + plotH) + '" stroke="' + cLbl + '" stroke-dasharray="3 3" opacity="0.55"/>');
        parts.push('<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (padT - 6) + '" text-anchor="middle" font-size="10" font-weight="700" fill="' + cLbl + '">Age 65</text>');
      }
    });
    parts.push('<text x="' + padL + '" y="' + (H - 8) + '" font-size="11" fill="' + cLbl + '">Age ' + rows[0].age + " (" + rows[0].year + ")</text>");
    parts.push('<text x="' + (W - padR) + '" y="' + (H - 8) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">Age ' + rows[rows.length - 1].age + " (" + rows[rows.length - 1].year + ")</text>");
    parts.push("</svg>");
    box.innerHTML = legend + parts.join("");
    bindChartTooltips(box);
  }

  function renderExpenses(d) {
    var exp = d.expenses;
    if (!exp) return;
    var sumEl = el("exp-summary");
    if (sumEl) {
      var tidx = exp.tax_index_pct != null ? exp.tax_index_pct : ((exp.tax_inputs && exp.tax_inputs.tax_index_pct != null) ? exp.tax_inputs.tax_index_pct : 3);
      sumEl.textContent =
        "Expense Projection · Inflated " + exp.inflation_pct + "%/yr · Tax brackets indexed " + tidx + "%/yr · Ages " + exp.start_age + "–" + exp.end_age +
        " · " + exp.filing_status + (exp.dob_assumed ? " (DOB assumed age 50)" : "");
    }
    var eiLive = exp.inputs || {};
    var noteEl = el("exp-note");
    if (noteEl) {
      var medMo = eiLive.medical_per_person_monthly != null ? Number(eiLive.medical_per_person_monthly) : 1000;
      var medP = eiLive.medical_persons != null ? Number(eiLive.medical_persons) : 2;
      noteEl.textContent =
        "Expense Projection: Living, Travel, Education, Medical (" + fmtUsd(medMo) + "/person/mo × " + medP +
        " until age 65/Medicare), and Property tax inflate yearly; Mortgage P&I is fixed nominal (never inflated) until payoff. " +
        "Net Draw = gross expenses + tax − other income. Age-65 row is highlighted.";
    }
    var ms = exp.mortgage_summary || {};
    var mortSumEl = el("exp-mort-summary");
    if (mortSumEl) {
      if (ms.balance > 0) {
        mortSumEl.textContent =
          "Mortgage: " + fmtUsd(ms.balance) + " at " + ms.rate_pct + "% (" + ms.term_years + "yr fixed) → $" +
          Number(ms.monthly_payment || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) +
          "/mo (" + fmtUsd(ms.annual_payment) + "/yr fixed nominal, never inflated) · Payoff " + ms.payoff_year +
          " · Total interest " + fmtUsd(ms.total_interest) + ".";
      } else {
        mortSumEl.textContent = "";
      }
    }
    renderExpensesChart(exp);

    var tbody = el("exp-body");
    if (tbody) {
      tbody.innerHTML = (exp.rows || []).map(function (r) {
        var cls = r.is_65 ? ' class="row-age-65"' : "";
        var ageLbl = r.is_65 ? (r.age + " ★") : String(r.age);
        return "<tr" + cls + ">" +
          "<td>" + r.year + "</td>" +
          "<td>" + ageLbl + "</td>" +
          "<td>" + fmtUsd(r.living) + "</td>" +
          "<td>" + (r.travel ? fmtUsd(r.travel) : "$0") + "</td>" +
          "<td>" + (r.education ? fmtUsd(r.education) : "—") + "</td>" +
          "<td>" + (r.medical ? fmtUsd(r.medical) : "$0") + "</td>" +
          "<td>" + fmtUsd(r.property_tax) + "</td>" +
          "<td>" + (r.mortgage ? fmtUsd(r.mortgage) : "—") + "</td>" +
          "<td>" + (r.other_income ? ("−" + fmtUsd(r.other_income)) : "—") + "</td>" +
          "<td>" + fmtUsd(r.tax) + "</td>" +
          "<td>" + fmtUsd(r.gross_total != null ? r.gross_total : ((r.buckets_total || 0) + (r.tax || 0))) + "</td>" +
          "<td><strong>" + fmtUsd(r.net_total) + "</strong></td></tr>";
      }).join("");
    }

    var ei = exp.inputs || {};
    var ti = exp.tax_inputs || {};
    if (el("exp-living")) el("exp-living").value = ei.living_annual != null ? ei.living_annual : 50000;
    if (el("exp-travel")) el("exp-travel").value = ei.travel_annual != null ? ei.travel_annual : 10000;
    if (el("exp-child-dobs")) el("exp-child-dobs").value = (ei.child_dobs || []).join(", ");
    if (el("exp-edu")) el("exp-edu").value = ei.education_annual_per_child != null ? ei.education_annual_per_child : 100000;
    if (el("exp-med-mo")) el("exp-med-mo").value = ei.medical_per_person_monthly != null ? ei.medical_per_person_monthly : 1000;
    if (el("exp-med-persons")) el("exp-med-persons").value = ei.medical_persons != null ? ei.medical_persons : 2;
    if (el("exp-prop-mo")) el("exp-prop-mo").value = ei.property_tax_monthly != null ? ei.property_tax_monthly : 1000;
    if (el("exp-inf")) el("exp-inf").value = ei.inflation_pct != null ? ei.inflation_pct : 6;
    if (el("exp-mort-orig")) el("exp-mort-orig").value = ei.mortgage_original_balance != null ? ei.mortgage_original_balance : 0;
    if (el("exp-mort-bal")) el("exp-mort-bal").value = ei.mortgage_balance != null ? ei.mortgage_balance : 0;
    if (el("exp-mort-rate")) el("exp-mort-rate").value = ei.mortgage_rate_pct != null ? ei.mortgage_rate_pct : 6.5;
    if (el("exp-mort-term")) el("exp-mort-term").value = String(ei.mortgage_term_years != null ? ei.mortgage_term_years : 30);
    if (el("exp-mort-start")) el("exp-mort-start").value = ei.mortgage_start_year || "";
    updateMortgagePreview();
    if (el("tax-pension")) el("tax-pension").value = ti.pension_annual || 0;
    var divSrc = ti.dividends_source || exp.dividends_source || (ti.dividends_override != null ? "override" : "live");
    var divInput = el("tax-dividends");
    if (divInput) {
      divInput.value = (divSrc === "override" && ti.dividends_override != null) ? ti.dividends_override : "";
      var liveVal = ti.dividends_live != null ? ti.dividends_live : (ti.dividends_annual || 0);
      divInput.placeholder = "Live: " + fmtUsd(liveVal) + " (blank = Live)";
    }
    var divBadge = el("tax-div-source-badge");
    if (divBadge) {
      if (divSrc === "override") {
        divBadge.textContent = "Override";
        divBadge.className = "div-badge div-badge-override";
        divBadge.title = "Manual override — clear input and save to use Live MAGI-countable dividends";
      } else {
        divBadge.textContent = "Live";
        divBadge.className = "div-badge div-badge-fetched";
        divBadge.title = "Live MAGI-countable total from Dividends panel";
      }
    }
    if (el("tax-wages")) el("tax-wages").value = ti.wages_annual || 0;
    if (el("tax-wages-end")) el("tax-wages-end").value = ti.wages_through_year || "";
    if (el("tax-ss-owner")) el("tax-ss-owner").value = ti.social_security_owner_annual || 0;
    if (el("tax-ss-spouse")) el("tax-ss-spouse").value = ti.social_security_spouse_annual || 0;
    if (el("tax-gain-share")) el("tax-gain-share").value = ti.gain_share_pct != null ? ti.gain_share_pct : 100;
    if (el("tax-index")) el("tax-index").value = ti.tax_index_pct != null ? ti.tax_index_pct : 3;
  }

  function renderCapacityChart(cap) {
    var box = el("cap-chart-box");
    if (!box || !cap || !cap.rows || !cap.rows.length) return;
    var rows = cap.rows;
    var W = 680, H = 224, padL = 62, padR = 18, padT = 22, padB = 34;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var rawMax = Math.max(100000, Math.max.apply(null, rows.map(function (r) { return r.net_worth || 0; })) * 1.06);
    var axis = niceChartAxis(rawMax, 3);
    var maxV = axis.max;
    var cAct = cssVar("--chart-actual") || "#4285f4";
    var cStd = cssVar("--pos") || "#3fb950";
    var cGrid = cssVar("--chart-grid") || "#444";
    var cLbl = cssVar("--chart-label") || "#ccc";

    var n = rows.length;
    function sx(i) { return padL + (n <= 1 ? 0 : (plotW * i) / (n - 1)); }
    function sy(v) { return padT + plotH * (1 - Math.max(0, v) / maxV); }
    var liqPts = rows.map(function (r, i) { return sx(i).toFixed(1) + "," + sy(r.liquid).toFixed(1); }).join(" ");
    var nwPts = rows.map(function (r, i) { return sx(i).toFixed(1) + "," + sy(r.net_worth).toFixed(1); }).join(" ");

    var legend =
      '<div class="chart-legend">' +
      '<span style="color:' + cAct + '">━ Liquid (spending capacity)</span>' +
      '<span style="color:' + cStd + '">┄ Net worth (Liquid + Home − Mortgage, home never drawn)</span>' +
      "</div>";

    var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Capacity liquid and net worth projection chart">'];
    axis.ticks.forEach(function (v) {
      var y = sy(v);
      parts.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="' + cGrid + '"/>');
      parts.push('<text x="' + (padL - 6) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">' + fmtCompactUsd(v) + "</text>");
    });
    parts.push('<polyline fill="none" stroke="' + cStd + '" stroke-width="2" stroke-dasharray="6 4" points="' + nwPts + '"/>');
    parts.push('<polyline fill="none" stroke="' + cAct + '" stroke-width="2.6" points="' + liqPts + '"/>');
    var sliceW = n > 1 ? plotW / (n - 1) : plotW;
    rows.forEach(function (r, i) {
      var hx = sx(i);
      if (r.is_65) {
        parts.push('<line x1="' + hx.toFixed(1) + '" y1="' + padT + '" x2="' + hx.toFixed(1) + '" y2="' + (padT + plotH) + '" stroke="' + cLbl + '" stroke-dasharray="3 3" opacity="0.55"/>');
        parts.push('<text x="' + hx.toFixed(1) + '" y="' + (padT - 6) + '" text-anchor="middle" font-size="10" font-weight="700" fill="' + cLbl + '">Age 65</text>');
      }
      var draw = (r.from_taxable || 0) + (r.from_ira || 0);
      var tip = esc(
        r.year + " (Age " + r.age + ") · Liquid " + fmtCompactUsd(r.liquid) +
        " · Home " + fmtCompactUsd(r.home) +
        (r.mortgage_balance ? (" · Mortgage " + fmtCompactUsd(r.mortgage_balance)) : "") +
        " · Net worth " + fmtCompactUsd(r.net_worth) +
        " · Draw " + fmtUsd(draw)
      );
      parts.push(
        '<rect class="chart-hit" x="' + Math.max(padL, hx - sliceW / 2).toFixed(1) + '" y="' + padT + '" width="' + Math.max(8, sliceW).toFixed(1) + '" height="' + plotH + '" fill="transparent" data-tip="' + tip + '"><title>' + tip + "</title></rect>"
      );
    });
    parts.push('<text x="' + padL + '" y="' + (H - 8) + '" font-size="11" fill="' + cLbl + '">Age ' + rows[0].age + " (" + rows[0].year + ")</text>");
    parts.push('<text x="' + (W - padR) + '" y="' + (H - 8) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">Age ' + rows[n - 1].age + " (" + rows[n - 1].year + ")</text>");
    parts.push("</svg>");
    box.innerHTML = legend + parts.join("");
    bindChartTooltips(box);
  }

  function renderMonteCarloOutput(mcRes, d) {
    var cardsEl = el("mc-cards");
    var chartEl = el("mc-chart-box");
    var assEl = el("mc-assumptions");
    if (!mcRes) return;
    if (d) renderOverviewFiScore(d);
    if (cardsEl) {
      var mcAge = mcRes.endAge || (d && d.capacity && d.capacity.end_age) || (d && d.expenses && d.expenses.end_age) || 75;
      var sucCls = mcRes.successPct >= 80 ? "pos" : (mcRes.successPct < 50 ? "neg" : "");
      cardsEl.innerHTML = [
        '<div class="card"><div class="card-title">Success rate (liquid &gt; $0 at ' + mcAge + ')</div><div class="card-value ' + sucCls + '">' + mcRes.successPct.toFixed(1) + '%</div><div class="card-detail">' + mcRes.paths + ' seeded paths (seed ' + mcRes.seed + ')</div></div>',
        '<div class="card"><div class="card-title">Median liquid at ' + mcAge + '</div><div class="card-value">' + fmtCompactUsd(mcRes.medianNom) + '</div><div class="card-detail">' + fmtCompactUsd(mcRes.medianReal) + " in today's dollars</div></div>",
        '<div class="card"><div class="card-title">10th percentile at ' + mcAge + '</div><div class="card-value">' + fmtCompactUsd(mcRes.p10Nom) + '</div><div class="card-detail">' + fmtCompactUsd(mcRes.p10Real) + " in today's dollars</div></div>",
        '<div class="card"><div class="card-title">90th percentile at ' + mcAge + '</div><div class="card-value">' + fmtCompactUsd(mcRes.p90Nom) + '</div><div class="card-detail">' + fmtCompactUsd(mcRes.p90Real) + " in today's dollars</div></div>"
      ].join("");
    }
    if (chartEl && window.PortfolioMC) {
      chartEl.innerHTML = window.PortfolioMC.renderFanChartSvg(mcRes, {
        line: cssVar("--chart-actual") || "#4285f4",
        band: "rgba(66, 133, 244, 0.22)",
        p10: cssVar("--chart-std") || "#ea4335",
        grid: cssVar("--chart-grid") || "#444",
        label: cssVar("--chart-label") || "#ccc"
      });
      bindChartTooltips(chartEl);
    }
    if (assEl && d && d.capacity) {
      var v = d.capacity.volatility_pct || {};
      var m = d.capacity.monte_carlo || {};
      assEl.textContent =
        "Assumptions (independent normal draws, yearly rebalance to STANDARD, same expense/mortgage/tax/draw/RMD model): " +
        "vols BTC " + v.bitcoin + "% · Gold " + v.gold + "% · Equities " + v.equities + "% · Cash " + v.cash +
        "% (effective Cash mean " + (d.capacity.effective_cash_growth_pct != null ? d.capacity.effective_cash_growth_pct : 0) +
        "%) · Home " + v.home + "%, inflation SD " + m.inflation_sd_pct + "%.";
    }
  }

  function runAndRenderMonteCarlo(d) {
    if (!d || !d.capacity || !d.expenses || !window.PortfolioMC) return;
    if (isEmptyPortfolio(d)) {
      state.lastMc = null;
      if (el("mc-cards")) el("mc-cards").innerHTML = "";
      if (el("mc-chart-box")) el("mc-chart-box").innerHTML = '<p class="sub">Add holdings or import sample files to run Monte Carlo simulation.</p>';
      return;
    }
    var cap = d.capacity;
    var exp = d.expenses;
    var res = window.PortfolioMC.runMonteCarlo({
      startTaxable: cap.start_taxable,
      startIra: cap.start_ira,
      startHome: cap.start_home,
      startYear: exp.start_year,
      startAge: exp.start_age,
      endAge: exp.end_age,
      filingMarried: exp.filing_status !== "Single",
      expenseInputs: exp.inputs,
      taxInputs: exp.tax_inputs,
      growthPct: cap.growth_pct,
      effectiveCashGrowthPct: cap.effective_cash_growth_pct,
      mortgageSummary: exp.mortgage_summary,
      volatilityPct: cap.volatility_pct,
      monteCarlo: cap.monte_carlo
    });
    state.lastMc = res;
    renderMonteCarloOutput(res, d);
  }

  function renderCapacity(d) {
    var cap = d.capacity;
    if (!cap) return;
    var empty = isEmptyPortfolio(d);
    var vEl = el("cap-verdict");
    if (vEl) {
      var hAge = cap.end_age || cap.horizon_age || (d.expenses && d.expenses.end_age) || 75;
      var liqNom = cap.liquid_at_horizon_nominal != null ? cap.liquid_at_horizon_nominal : cap.liquid_at_80_nominal;
      var liqReal = cap.liquid_at_horizon_real != null ? cap.liquid_at_horizon_real : cap.liquid_at_80_real;
      var nwNom = cap.net_worth_at_horizon_nominal != null ? cap.net_worth_at_horizon_nominal : cap.net_worth_at_80_nominal;
      if (empty) {
        vEl.className = "verdict-banner";
        vEl.innerHTML = "Add holdings or restore a backup to project liquid capacity through horizon age " + hAge + ".";
      } else {
        var warn = cap.depleted_age != null;
        vEl.className = "verdict-banner" + (warn ? " warn" : "");
        vEl.innerHTML =
          "<strong>Liquid at " + hAge + ": " + fmtUsd(liqNom) + " nominal = " +
          fmtUsd(liqReal) + " in today's dollars</strong>" +
          " (blended liquid growth " + cap.blended_liquid_growth_pct + "%/yr · home grows to " +
          fmtUsd(nwNom - liqNom) + ", never drawn)" +
          (warn ? (' · <span class="neg">Liquid depleted at age ' + cap.depleted_age + "</span>") : "");
      }
    }

    var strcEl = el("cap-strc-note");
    if (strcEl) {
      if (empty) {
        strcEl.textContent = "";
      } else {
        var cashIdle = (cap.growth_pct && cap.growth_pct.cash != null) ? cap.growth_pct.cash : 0;
        var fetchedNote = cap.strc_fetched_yield_pct != null
          ? (" · Fetched trailing yield: " + cap.strc_fetched_yield_pct + "% (Dividends)")
          : "";
        strcEl.textContent =
          "Effective Cash bucket growth: " + cap.effective_cash_growth_pct + "%/yr (" +
          cap.strc_share_pct + "% STRC at " + cap.strc_yield_pct + "% ROC Assumption + idle cash at " + cashIdle + "%" + fetchedNote + ").";
      }
    }

    if (empty) {
      if (el("cap-chart-box")) el("cap-chart-box").innerHTML = "";
      if (el("cap-body")) el("cap-body").innerHTML = '<tr><td colspan="10" class="sub">No holdings yet.</td></tr>';
    } else {
      renderCapacityChart(cap);
      if (el("cap-body")) {
        el("cap-body").innerHTML = (cap.rows || []).map(function (r) {
          var cls = r.is_65 ? ' class="row-age-65"' : "";
          var ageLbl = r.is_65 ? (r.age + " ★") : String(r.age);
          var netDraw = r.net_draw != null ? r.net_draw : Math.max(0, (r.expenses_incl_tax || 0) - (r.other_income || 0));
          return "<tr" + cls + ">" +
            "<td>" + r.year + "</td>" +
            "<td>" + ageLbl + "</td>" +
            "<td>" + fmtUsd(r.expenses_incl_tax) + "</td>" +
            "<td><strong>" + fmtUsd(netDraw) + "</strong></td>" +
            "<td>" + fmtUsd(r.from_taxable) + "</td>" +
            "<td>" + fmtUsd(r.from_ira) + "</td>" +
            "<td>" + (r.rmd != null ? fmtUsd(r.rmd) : "—") + "</td>" +
            "<td><strong>" + fmtUsd(r.liquid) + "</strong></td>" +
            "<td>" + fmtUsd(r.home) + "</td>" +
            "<td>" + fmtUsd(r.net_worth) + "</td></tr>";
        }).join("");
      }
    }

    var gr = cap.growth_pct || {};
    var vol = cap.volatility_pct || {};
    var mc = cap.monte_carlo || {};
    if (el("gr-btc")) el("gr-btc").value = gr.bitcoin != null ? gr.bitcoin : 8;
    if (el("gr-gold")) el("gr-gold").value = gr.gold != null ? gr.gold : 2;
    if (el("gr-eq")) el("gr-eq").value = gr.equities != null ? gr.equities : 6;
    if (el("gr-cash")) el("gr-cash").value = gr.cash != null ? gr.cash : 0;
    if (el("gr-strc")) el("gr-strc").value = gr.strc_yield_pct != null ? gr.strc_yield_pct : 10;
    if (el("gr-home")) el("gr-home").value = gr.home != null ? gr.home : 2;
    if (el("vol-btc")) el("vol-btc").value = vol.bitcoin != null ? vol.bitcoin : 50;
    if (el("vol-gold")) el("vol-gold").value = vol.gold != null ? vol.gold : 15;
    if (el("vol-eq")) el("vol-eq").value = vol.equities != null ? vol.equities : 16;
    if (el("vol-cash")) el("vol-cash").value = vol.cash != null ? vol.cash : 0;
    if (el("vol-home")) el("vol-home").value = vol.home != null ? vol.home : 5;
    if (el("mc-inf-sd")) el("mc-inf-sd").value = mc.inflation_sd_pct != null ? mc.inflation_sd_pct : 2;
    if (el("mc-paths")) el("mc-paths").value = mc.paths != null ? mc.paths : 1000;
    if (el("mc-seed")) el("mc-seed").value = mc.seed != null ? mc.seed : 42;
    if (el("btn-run-mc")) el("btn-run-mc").textContent = "Run " + (mc.paths || 1000).toLocaleString("en-US") + " paths";

    runAndRenderMonteCarlo(d);
  }

  function renderBackup(d) {
    var b = d.backup;
    var hasFolder = !!(b.backup_folder && b.backup_folder.trim());
    var hasDesktopPicker = !!(window.portfolioDesktop && typeof window.portfolioDesktop.chooseBackupFolder === "function");

    var statusEl = el("backup-folder-status");
    if (statusEl) {
      statusEl.textContent = hasFolder
        ? ("Backup folder: " + b.backup_folder)
        : "Choose your backup folder";
      statusEl.classList.toggle("unset", !hasFolder);
    }

    var chooseBtn = el("btn-choose-folder");
    if (chooseBtn) chooseBtn.classList.toggle("hidden", !hasDesktopPicker);

    var presetsWrap = el("backup-presets-wrap");
    var presetsSel = el("backup-folder-presets");
    var suggested = b.suggested_folders || [];
    if (presetsWrap && presetsSel) {
      if (!hasDesktopPicker && suggested.length > 0) {
        presetsWrap.classList.remove("hidden");
        var opts = ['<option value="">— Choose a detected folder —</option>'];
        suggested.forEach(function (sf) {
          var selected = sf.path === b.backup_folder ? " selected" : "";
          opts.push('<option value="' + esc(sf.path) + '"' + selected + ">" + esc(sf.label) + " (" + esc(sf.path) + ")</option>");
        });
        presetsSel.innerHTML = opts.join("");
      } else {
        presetsWrap.classList.add("hidden");
      }
    }

    el("backup-folder-input").value = b.backup_folder || "";
    el("backup-last").textContent = "Last backup: " + (b.last_backup_time || "never");
    var expEl = el("backup-run-explainer");
    if (expEl) {
      var yCnt = b.fetched_yield_count != null ? b.fetched_yield_count : 0;
      var oCnt = b.dividend_override_count != null ? b.dividend_override_count : 0;
      expEl.innerHTML =
        "Encrypts lots, accounts, settings (including <strong>" + esc(oCnt) + " dividend override(s)</strong> &amp; character), " +
        "expense/tax/growth/volatility inputs, drift log, and prices (including <strong>" + esc(yCnt) + " fetched dividend yield(s)</strong>; " +
        "annual dividend amounts are computed, not stored) into a <strong>single latest <code>.rpb</code> file</strong> " +
        "(AES-256-GCM + scrypt + manifest checksum). Older <code>.rpb</code> files are pruned automatically after the new backup verifies. " +
        "<strong>No recovery: lost passphrase = lost backup.</strong>";
    }

    var sel = el("backup-set-select");
    if (!hasFolder) {
      sel.innerHTML = '<option value="">Choose your backup folder first</option>';
    } else if (b.sets && b.sets.length) {
      sel.innerHTML = b.sets.map(function (s) {
        return '<option value="' + esc(s) + '">' + esc(s) + "</option>";
      }).join("");
    } else {
      sel.innerHTML = '<option value="">(no .rpb backup in chosen folder)</option>';
    }
    el("btn-download-csv").setAttribute("href", "/api/export.csv?token=" + encodeURIComponent(TOKEN));
    var dlSet = el("btn-download-settings");
    if (dlSet) dlSet.setAttribute("href", "/api/export-settings.json?token=" + encodeURIComponent(TOKEN));
  }

  function renderSetup(d) {
    var s = d.setup;
    var note = el("setup-first-run-note");
    if (note) note.classList.toggle("hidden", !!s.setup_configured);

    el("setup-family-size").value = s.family_size === "" ? "" : s.family_size;
    el("setup-magi-ceiling").value = s.magi_ceiling_annual === "" ? "" : s.magi_ceiling_annual;
    el("setup-other-income").value = s.other_annual_income === "" ? "" : s.other_annual_income;
    el("setup-other-gains").value = s.other_realized_gains_current_year === "" ? "" : s.other_realized_gains_current_year;
    el("setup-dob").value = s.date_of_birth || "";
    if (el("setup-ss-owner")) el("setup-ss-owner").value = s.ss_owner_monthly === "" ? "" : s.ss_owner_monthly;
    if (el("setup-ss-spouse")) el("setup-ss-spouse").value = s.ss_spouse_monthly === "" ? "" : s.ss_spouse_monthly;
    var ssRo = el("setup-ss-readonly");
    if (ssRo) {
      var ti = (d.expenses && d.expenses.tax_inputs) || {};
      var oYr = Number(ti.social_security_owner_annual || 0);
      var sYr = Number(ti.social_security_spouse_annual || 0);
      ssRo.innerHTML =
        "Owner " + esc(fmtUsd(oYr)) + "/yr · Spouse " + esc(fmtUsd(sYr)) + '/yr — <a href="#expenses">Edit in Expenses →</a>';
    }
    el("setup-agi-thresh").value = s.after65_agi_threshold === "" ? "" : s.after65_agi_threshold;
    el("setup-home-addr").value = s.home_address || "";
    el("setup-home-val").value = s.home_applied_value === "" ? "" : s.home_applied_value;
    el("setup-home-cost").value = s.home_purchase_price === "" ? "" : s.home_purchase_price;
    el("setup-cap-note").value = s.cap_note || "";
    el("setup-emp-cover").checked = !!s.employer_medical_cover;
  }

  function applyDashboard(dash) {
    state.dashboard = dash;
    renderOverview(dash);
    renderFiScore(dash);
    renderExpenses(dash);
    renderCapacity(dash);
    renderOverviewFiScore(dash);
    renderLiquidity(dash);
    renderHoldings(dash);
    renderDividends(dash);
    renderAllocation(dash);
    renderDrift(dash);
    renderMagi(dash);
    renderBackup(dash);
    renderSetup(dash);
  }

  async function saveBackupFolderPath(folderPath) {
    setFormMsg("msg-backup-folder", "");
    var trimmed = String(folderPath || "").trim();
    if (!trimmed) {
      setFormMsg("msg-backup-folder", "Choose or enter a backup folder path first.");
      return;
    }
    try {
      var res = await apiPost("/api/backup/folder", { folder: trimmed });
      applyDashboard(res.dashboard);
      showMessage(res.message, false);
    } catch (err) {
      setFormMsg("msg-backup-folder", err.message);
      showMessage(err.message, true);
    }
  }

  async function runRefreshQuotes() {
    var btns = [el("btn-refresh"), el("btn-refresh-collapsed")].filter(Boolean);
    btns.forEach(function (b) { b.disabled = true; b.textContent = "Refreshing…"; });
    var ctrl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, 25000) : null;
    try {
      var res = await fetch("/api/refresh-quotes", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Portfolio-Token": TOKEN
        },
        body: "{}",
        signal: ctrl ? ctrl.signal : undefined
      });
      var data = await res.json();
      if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
      applyDashboard(data.dashboard);
      showMessage(data.message, false);
    } catch (err) {
      var raw = String((err && err.message) || err || "");
      var friendly;
      if (err && err.name === "AbortError") {
        friendly = "Refresh quotes timed out after 25s (Yahoo slow or unreachable) — kept last-known prices.";
      } else if (/failed to fetch|networkerror|load failed|fetch/i.test(raw)) {
        friendly = "Refresh quotes failed — local engine unreachable or request interrupted (kept last-known prices).";
      } else {
        friendly = "Refresh quotes failed: " + raw + " (kept last-known prices).";
      }
      showMessage(friendly, true);
    } finally {
      if (timer) clearTimeout(timer);
      btns.forEach(function (b) { b.disabled = false; b.textContent = "Refresh quotes"; });
    }
  }

  // ---------------- Wire actions ----------------
  function wireEvents() {
    el("btn-dismiss-msg").addEventListener("click", function () { showMessage("", false); });
    el("btn-copy-msg").addEventListener("click", function () {
      var txt = el("message-text").textContent || "";
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).catch(function () {});
      }
    });

    ["btn-refresh", "btn-refresh-collapsed"].forEach(function (id) {
      var b = el(id);
      if (b) b.addEventListener("click", runRefreshQuotes);
    });

    Array.prototype.forEach.call(document.querySelectorAll(".sort-btn[data-sort]"), function (btn) {
      btn.addEventListener("click", function () {
        var k = btn.getAttribute("data-sort");
        if (state.sortKey === k) state.sortDir *= -1;
        else { state.sortKey = k; state.sortDir = k === "asset" ? 1 : -1; }
        if (state.dashboard) renderHoldings(state.dashboard);
      });
    });

    el("chk-show-std").addEventListener("change", function (ev) {
      state.showStandard = !!ev.target.checked;
      if (state.dashboard) renderDriftChart(state.dashboard.drift);
    });

    el("btn-log-close").addEventListener("click", async function () {
      try {
        var res = await apiPost("/api/drift/log-close", {});
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-add-holding").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-add-holding", "");
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      if (!String(payload.account || "").trim() || !String(payload.asset || "").trim()) {
        setFormMsg("msg-add-holding", "Account and asset (ticker or CASH_USD) are required.");
        return;
      }
      if (!String(payload.shares || "").trim()) {
        setFormMsg("msg-add-holding", "Shares / $ amount is required.");
        return;
      }
      try {
        var res = await apiPost("/api/holding/add", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        setFormMsg("msg-add-holding", err.message);
        showMessage(err.message, true);
      }
    });

    if (el("form-home")) el("form-home").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-home", "");
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      if (!String(payload.applied_value || "").trim()) {
        setFormMsg("msg-home", "Enter an applied home value (0 if none).");
        return;
      }
      try {
        var res = await apiPost("/api/home", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        setFormMsg("msg-home", err.message);
        showMessage(err.message, true);
      }
    });

    el("form-add-account").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-add-account", "");
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      if (!String(payload.bank || "").trim() || !String(payload.account || "").trim()) {
        setFormMsg("msg-add-account", "Bank and account name are required.");
        return;
      }
      try {
        var res = await apiPost("/api/account/add", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        setFormMsg("msg-add-account", err.message);
        showMessage(err.message, true);
      }
    });

    el("form-upload-csv").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-upload-csv", "");
      var inp = el("csv-file-input");
      var out = el("backup-csv-result");
      var file = inp && inp.files && inp.files[0];
      if (!file) {
        setFormMsg("msg-upload-csv", "Choose a template CSV file first.");
        showMessage("Choose a template CSV file first.", true);
        return;
      }
      try {
        var text = await file.text();
        var res = await apiPost("/api/upload-csv", { csv_text: text, filename: file.name });
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        if (out) { out.textContent = res.message; out.classList.remove("hidden"); }
        inp.value = "";
      } catch (err) {
        setFormMsg("msg-upload-csv", err.message);
        showMessage(err.message, true);
        if (out) { out.textContent = err.message; out.classList.remove("hidden"); }
      }
    });

    el("form-seed-drift").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-seed-drift", "");
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      if (!String(payload.date || "").trim() || !String(payload.liquid || "").trim() || !String(payload.home || "").trim()) {
        setFormMsg("msg-seed-drift", "Enter a baseline date (Dec Y−1 or Jan 1–7), Liquid ($), and Home ($).");
        return;
      }
      try {
        var res = await apiPost("/api/drift/seed", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        setFormMsg("msg-seed-drift", err.message);
        showMessage(err.message, true);
      }
    });

    var chooseBtn = el("btn-choose-folder");
    if (chooseBtn) {
      chooseBtn.addEventListener("click", async function () {
        if (!window.portfolioDesktop || typeof window.portfolioDesktop.chooseBackupFolder !== "function") {
          return;
        }
        try {
          var picked = await window.portfolioDesktop.chooseBackupFolder();
          if (picked && !picked.canceled && picked.path) {
            el("backup-folder-input").value = picked.path;
            await saveBackupFolderPath(picked.path);
          }
        } catch (err) {
          setFormMsg("msg-backup-folder", err.message || "Could not open folder picker.");
        }
      });
    }

    var presetsSel = el("backup-folder-presets");
    if (presetsSel) {
      presetsSel.addEventListener("change", async function () {
        if (presetsSel.value) {
          el("backup-folder-input").value = presetsSel.value;
          await saveBackupFolderPath(presetsSel.value);
        }
      });
    }

    el("form-backup-folder").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      await saveBackupFolderPath(el("backup-folder-input").value);
    });

    el("form-backup-run").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-backup-run", "");
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      if (!String(payload.passphrase || "")) {
        setFormMsg("msg-backup-run", "Enter a passphrase to encrypt the backup.");
        return;
      }
      if (payload.passphrase !== payload.confirm_passphrase) {
        setFormMsg("msg-backup-run", "Passphrases do not match — retype both.");
        return;
      }
      try {
        var res = await apiPost("/api/backup/run", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        setFormMsg("msg-backup-run", err.message);
        showMessage(err.message, true);
      }
    });

    el("form-backup-restore").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-backup-restore", "");
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      if (!String(payload.set_name || "").trim()) {
        setFormMsg("msg-backup-restore", "Choose a backup folder with an existing backup set first.");
        return;
      }
      if (!String(payload.passphrase || "")) {
        setFormMsg("msg-backup-restore", "Enter the backup passphrase to restore.");
        return;
      }
      try {
        var res = await apiPost("/api/backup/restore", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        setFormMsg("msg-backup-restore", err.message);
        showMessage(err.message, true);
      }
    });

    if (el("form-erase-all")) {
      el("form-erase-all").addEventListener("submit", async function (ev) {
        ev.preventDefault();
        setFormMsg("msg-erase-all", "");
        var inp = el("erase-confirm-input");
        var confirmVal = inp ? inp.value.trim() : "";
        try {
          var res = await apiPost("/api/erase-all", { confirm: confirmVal });
          if (inp) inp.value = "";
          applyDashboard(res.dashboard);
          showMessage(res.message, false);
        } catch (err) {
          setFormMsg("msg-erase-all", err.message);
          showMessage(err.message, true);
        }
      });
    }

    el("form-setup").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      setFormMsg("msg-setup", "");
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      payload.derive_magi_ceiling = !!el("setup-derive-magi").checked;
      payload.employer_medical_cover = !!el("setup-emp-cover").checked;
      try {
        var res = await apiPost("/api/setup", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        setFormMsg("msg-setup", err.message);
        showMessage(err.message, true);
      }
    });

    ["exp-mort-bal", "exp-mort-rate", "exp-mort-term", "exp-mort-start"].forEach(function (id) {
      var fld = el(id);
      if (fld) {
        fld.addEventListener("input", updateMortgagePreview);
        fld.addEventListener("change", updateMortgagePreview);
      }
    });

    if (el("form-exp-inputs")) {
      el("form-exp-inputs").addEventListener("submit", async function (ev) {
        ev.preventDefault();
        setFormMsg("msg-exp-inputs", "");
        var fd = new FormData(ev.target);
        var d = Object.fromEntries(fd.entries());
        var childDobs = String(d.child_dobs || "").split(",").map(function (s) { return s.trim(); }).filter(Boolean);
        var payload = {
          expense_inputs: {
            living_annual: d.living_annual,
            travel_annual: d.travel_annual,
            child_dobs: childDobs,
            education_annual_per_child: d.education_annual_per_child,
            medical_per_person_monthly: d.medical_per_person_monthly,
            medical_persons: d.medical_persons,
            property_tax_monthly: d.property_tax_monthly,
            inflation_pct: d.inflation_pct,
            mortgage_original_balance: d.mortgage_original_balance || 0,
            mortgage_balance: d.mortgage_balance || 0,
            mortgage_rate_pct: d.mortgage_rate_pct || 6.5,
            mortgage_term_years: d.mortgage_term_years || 30,
            mortgage_start_year: d.mortgage_start_year || 0
          },
          tax_inputs: {
            pension_annual: d.pension_annual,
            dividends_override: (d.dividends_override === "" || d.dividends_override == null) ? null : Number(d.dividends_override),
            dividends_source: (d.dividends_override === "" || d.dividends_override == null) ? "live" : "override",
            wages_annual: d.wages_annual,
            wages_through_year: d.wages_through_year || 0,
            social_security_owner_annual: d.social_security_owner_annual,
            social_security_spouse_annual: d.social_security_spouse_annual,
            gain_share_pct: d.gain_share_pct,
            tax_index_pct: d.tax_index_pct != null && d.tax_index_pct !== "" ? d.tax_index_pct : 3
          }
        };
        try {
          var res = await apiPost("/api/v2-inputs", payload);
          applyDashboard(res.dashboard);
          showMessage(res.message, false);
        } catch (err) {
          setFormMsg("msg-exp-inputs", err.message);
          showMessage(err.message, true);
        }
      });
    }

    if (el("form-cap-inputs")) {
      el("form-cap-inputs").addEventListener("submit", async function (ev) {
        ev.preventDefault();
        setFormMsg("msg-cap-inputs", "");
        var fd = new FormData(ev.target);
        var d = Object.fromEntries(fd.entries());
        var payload = {
          growth_pct: {
            bitcoin: d.g_bitcoin,
            gold: d.g_gold,
            equities: d.g_equities,
            cash: d.g_cash,
            strc_yield_pct: d.g_strc_yield_pct,
            home: d.g_home
          },
          volatility_pct: {
            bitcoin: d.v_bitcoin,
            gold: d.v_gold,
            equities: d.v_equities,
            cash: d.v_cash,
            home: d.v_home
          },
          monte_carlo: {
            inflation_sd_pct: d.inflation_sd_pct,
            paths: d.paths,
            seed: d.seed
          }
        };
        try {
          var res = await apiPost("/api/v2-inputs", payload);
          applyDashboard(res.dashboard);
          showMessage(res.message, false);
        } catch (err) {
          setFormMsg("msg-cap-inputs", err.message);
          showMessage(err.message, true);
        }
      });
    }

    if (el("btn-run-mc")) {
      el("btn-run-mc").addEventListener("click", function () {
        if (state.dashboard) runAndRenderMonteCarlo(state.dashboard);
      });
    }

    if (el("btn-fisco-save-name")) {
      el("btn-fisco-save-name").addEventListener("click", async function () {
        var inp = el("fisco-share-name");
        var msg = el("fisco-share-msg");
        var val = inp ? inp.value.trim().slice(0, 48) : "";
        try {
          var res = await apiPost("/api/setup", { share_display_name: val });
          applyDashboard(res.dashboard);
          if (msg) msg.textContent = val ? ("Saved display name '" + val + "' to settings.") : "Cleared display name.";
        } catch (err) {
          showMessage(err.message, true);
        }
      });
    }

    if (el("btn-fisco-download-png")) {
      el("btn-fisco-download-png").addEventListener("click", function () {
        if (!state.dashboard || !state.dashboard.fisco_share) return;
        var s = state.dashboard.fisco_share;
        var canvas = buildFiscoCanvas(s);
        var a = document.createElement("a");
        a.download = "fisco-score-" + (s.date || "card") + ".png";
        a.href = canvas.toDataURL("image/png");
        a.click();
        var msg = el("fisco-share-msg");
        if (msg) msg.textContent = "Downloaded score-only PNG (zero dollar amounts included).";
      });
    }

    if (el("btn-fisco-copy-png")) {
      el("btn-fisco-copy-png").addEventListener("click", async function () {
        if (!state.dashboard || !state.dashboard.fisco_share) return;
        var msg = el("fisco-share-msg");
        try {
          var canvas = buildFiscoCanvas(state.dashboard.fisco_share);
          var blob = await new Promise(function (resolve) { canvas.toBlob(resolve, "image/png"); });
          if (blob && navigator.clipboard && typeof window.ClipboardItem === "function") {
            await navigator.clipboard.write([new window.ClipboardItem({ "image/png": blob })]);
            if (msg) msg.textContent = "Copied score-only PNG image to clipboard.";
          } else {
            if (msg) msg.textContent = "Clipboard image copy not supported here — use Download PNG.";
          }
        } catch (_err) {
          if (msg) msg.textContent = "Clipboard image copy blocked — use Download PNG.";
        }
      });
    }

    if (el("form-upload-settings")) {
      el("form-upload-settings").addEventListener("submit", async function (ev) {
        ev.preventDefault();
        setFormMsg("msg-upload-settings", "");
        var inp = el("settings-file-input");
        var file = inp && inp.files && inp.files[0];
        if (!file) {
          setFormMsg("msg-upload-settings", "Choose a settings JSON file first.");
          showMessage("Choose a settings JSON file first.", true);
          return;
        }
        try {
          var text = await file.text();
          var res = await apiPost("/api/upload-settings", { json_text: text, filename: file.name });
          applyDashboard(res.dashboard);
          showMessage(res.message, false);
          inp.value = "";
        } catch (err) {
          setFormMsg("msg-upload-settings", err.message);
          showMessage(err.message, true);
        }
      });
    }
  }

  async function boot() {
    initNavCollapse();
    initTheme();
    initScrollspy();
    wireEvents();
    try {
      var dash = await apiGet("/api/dashboard");
      applyDashboard(dash);
    } catch (err) {
      showMessage("Failed to load dashboard: " + err.message, true);
    }
  }

  boot();
})();
