/* Retirement Portfolio — Local Web UI renderer.
 * All money math, lot/cash rules, and drift baseline rules live in portfolio_calc.py.
 * This script only renders server JSON, sorts display rows, and posts user inputs.
 */
(function () {
  "use strict";

  var tokenMeta = document.querySelector('meta[name="portfolio-token"]');
  var TOKEN = tokenMeta ? tokenMeta.getAttribute("content") : "";
  var state = {
    dashboard: null,
    sortKey: "value",
    sortDir: -1,
    expandedAssets: {},
    expandedBanks: {},
    showStandard: true
  };

  function el(id) { return document.getElementById(id); }

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showMessage(text, isError) {
    var box = el("message-banner");
    var pre = el("message-text");
    if (!box || !pre) return;
    pre.textContent = text || "";
    box.classList.toggle("error", !!isError);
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

  // ---------------- Theme (Auto / Light / Dark) ----------------
  function applyTheme(pref) {
    if (pref !== "light" && pref !== "dark" && pref !== "auto") pref = "auto";
    var dark = pref === "dark" || (
      pref === "auto" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
    );
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    document.documentElement.setAttribute("data-theme-pref", pref);
    try { localStorage.setItem("rp_local_theme", pref); } catch (e) {}
    var sel = el("theme-select");
    if (sel && sel.value !== pref) sel.value = pref;
    if (state.dashboard) {
      renderAllocationChart(state.dashboard.allocation);
      renderDriftChart(state.dashboard.drift);
    }
  }

  function initTheme() {
    var sel = el("theme-select");
    var pref = document.documentElement.getAttribute("data-theme-pref") || "auto";
    if (sel) {
      sel.value = pref;
      sel.addEventListener("change", function () { applyTheme(sel.value); });
    }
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
  function renderOverview(d) {
    var ov = d.overview;
    el("ov-tnw").textContent = ov.tnw_fmt;
    el("ov-split").textContent = "Liquid " + ov.liquid_fmt + " · Home " + ov.home_value_fmt;
    el("nav-asof").textContent = d.as_of ? ("Quotes: " + d.as_of) : "Quotes: cached";

    var notices = [];
    (d.startup_notices || []).forEach(function (n) { notices.push(n); });
    if (ov.baseline_notice) notices.push(ov.baseline_notice);
    el("ov-notices").innerHTML = notices.map(function (n) {
      return '<div class="notice-item" role="alert">' + esc(n) + "</div>";
    }).join("");

    var cardsHtml = [
      '<div class="card"><div class="card-title">Liquid</div><div class="card-value">' + esc(ov.liquid_fmt) + "</div></div>",
      '<div class="card"><div class="card-title">Home</div><div class="card-value">' + esc(ov.home_value_fmt) + "</div></div>"
    ];
    (ov.cards || []).forEach(function (c) {
      cardsHtml.push(
        '<div class="card"><div class="card-title">' + esc(c.title) + "</div>" +
        '<div class="card-value">' + esc(c.value) + "</div>" +
        '<div class="card-detail">' + esc(c.detail || "") + "</div></div>"
      );
    });
    el("ov-cards").innerHTML = cardsHtml.join("");
  }

  function kvRow(label, val, cls) {
    return '<div class="kv-row"><span class="kv-label">' + esc(label) +
      '</span><span class="kv-val ' + (cls || "") + '">' + esc(val) + "</span></div>";
  }

  function renderSpending(d) {
    var sp = d.spending;
    el("sp-capacity").innerHTML = [
      kvRow("Before 65 (annual)", sp.before65_fmt + (sp.div_years ? " (" + sp.div_years + " yrs)" : "")),
      kvRow("Before 65 (monthly)", sp.before65_mo_fmt),
      kvRow("Realizable now (cash + cap)", sp.realizable_fmt),
      kvRow("After 65 base (IRAs / 20)", sp.after65_base_fmt),
      kvRow("After 65 all-in (+ SS)", sp.after65_allin_fmt),
      kvRow("Turns 65", sp.turns65 || "--")
    ].join("");

    var statusCls = sp.magi_status === "over" ? "neg" : (sp.magi_status === "within" ? "pos" : "");
    var statusLabel = (sp.magi_status || "unknown").toUpperCase();
    el("sp-magi").innerHTML = [
      kvRow("Gains headroom", sp.headroom_fmt),
      kvRow("Annual gains cap" + (sp.cap_note ? " (" + sp.cap_note + ")" : ""), sp.cap_fmt),
      kvRow("Realized gains YTD", sp.realized_fmt),
      kvRow("MAGI vs ceiling", sp.magi_fmt + " / " + sp.ceiling_fmt),
      kvRow("MAGI status", statusLabel, statusCls),
      kvRow("After-65 AGI vs threshold", sp.agi_total_fmt + " / " + sp.agi_threshold_fmt)
    ].join("");
  }

  function renderLiquidity(d) {
    var liq = d.liquidity;
    el("liq-summary").textContent =
      "Available now " + liq.available_total_fmt + " · Unlocks 59½ " + liq.unlocks_59half_total_fmt;
    var rows = [];
    (liq.banks || []).forEach(function (b) {
      var expanded = !!state.expandedBanks[b.bank];
      var arrow = expanded ? "▾ " : "▸ ";
      rows.push(
        '<tr class="bank-row" data-bank="' + esc(b.bank) + '">' +
        '<td><button type="button" class="sort-btn bank-toggle" data-bank="' + esc(b.bank) + '">' +
        arrow + esc(b.bank) + "</button></td>" +
        "<td>" + esc(b.available_fmt) + "</td>" +
        "<td>" + esc(b.unlocks_59half_fmt) + "</td>" +
        "<td><strong>" + esc(b.total_fmt) + "</strong></td></tr>"
      );
      if (expanded) {
        (b.accounts || []).forEach(function (a) {
          rows.push(
            '<tr class="sub-row"><td>' + esc(a.account) + "</td>" +
            "<td>" + esc(a.available_fmt) + "</td>" +
            "<td>" + esc(a.unlocks_59half_fmt) + "</td>" +
            "<td>" + esc(a.total_fmt) + "</td></tr>"
          );
        });
      }
    });
    rows.push(
      '<tr class="total-row"><td>Total</td><td>' + esc(liq.available_total_fmt) +
      "</td><td>" + esc(liq.unlocks_59half_total_fmt) +
      "</td><td>" + esc(liq.grand_total_fmt) + "</td></tr>"
    );
    el("liq-body").innerHTML = rows.join("");
    Array.prototype.forEach.call(document.querySelectorAll(".bank-toggle"), function (btn) {
      btn.addEventListener("click", function () {
        var name = btn.getAttribute("data-bank");
        state.expandedBanks[name] = !state.expandedBanks[name];
        renderLiquidity(state.dashboard);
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
    el("hold-total").textContent = "Total " + h.total_fmt;
    var dl = el("acct-datalist");
    if (dl) {
      dl.innerHTML = (h.accounts || []).map(function (a) {
        return '<option value="' + esc(a.account) + '">';
      }).join("");
    }
    var homeAddr = el("home-addr-input");
    var homeVal = el("home-val-input");
    if (homeAddr) homeAddr.value = h.home.address || "";
    if (homeVal) homeVal.value = h.home.applied_value || 0;

    var rowsHtml = [];
    sortedHoldingRows(h.rows).forEach(function (r) {
      var expanded = !!state.expandedAssets[r.asset];
      var hasLots = (r.lots || []).length > 0;
      var arrow = hasLots ? (expanded ? "▾ " : "▸ ") : "";
      var dpCls = r.day_pct == null ? "" : (r.day_pct < 0 ? "neg" : "pos");
      var sharesTxt = r.is_home ? "1" : (Number(r.shares || 0).toLocaleString("en-US", { maximumFractionDigits: 4 }));
      rowsHtml.push(
        "<tr>" +
        "<td>" + (hasLots
          ? '<button type="button" class="sort-btn asset-toggle" data-asset="' + esc(r.asset) + '">' + arrow + esc(r.asset) + "</button>"
          : esc(r.asset)) + "</td>" +
        "<td>" + esc(sharesTxt) + "</td>" +
        "<td>" + esc(r.price_fmt) + "</td>" +
        '<td class="' + dpCls + '">' + esc(r.day_pct_fmt) + "</td>" +
        "<td>" + esc(r.avg_cost_fmt) + "</td>" +
        "<td><strong>" + esc(r.value_fmt) + "</strong></td>" +
        "<td>" + (hasLots
          ? '<button type="button" class="btn secondary sm asset-toggle" data-asset="' + esc(r.asset) + '">' + (expanded ? "Hide" : "Expand") + "</button>"
          : "—") + "</td>" +
        "</tr>"
      );
      if (expanded && hasLots) {
        r.lots.forEach(function (lot) {
          rowsHtml.push(
            '<tr class="sub-row"><td colspan="7">' +
            '<form class="lot-edit-form" data-idx="' + esc(lot.idx) + '" data-cash="' + (r.is_cash ? "1" : "0") + '">' +
            "<strong>" + esc(lot.bank ? lot.bank + " · " : "") + esc(lot.account) + "</strong>" +
            ' <span class="sub">(' + esc(lot.account_type || "") + ")</span>" +
            ' <label>Qty <input type="number" step="any" name="shares" value="' + esc(lot.shares) + '" required></label>' +
            (r.is_cash ? "" :
              ' <label>Cost <input type="number" step="any" name="cost_per_share" value="' + esc(lot.cost == null ? "" : lot.cost) + '" placeholder="?"></label>' +
              ' <label>Acq <input type="text" name="acquired_date" value="' + esc(lot.acquired || "") + '" placeholder="YYYY-MM-DD"></label>') +
            ' <span class="sub">' + esc(lot.value_fmt) + "</span>" +
            ' <button type="submit" class="btn primary sm">Save</button>' +
            ' <button type="button" class="btn danger sm lot-del-btn" data-idx="' + esc(lot.idx) + '">Delete</button>' +
            "</form></td></tr>"
          );
        });
      }
    });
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
    el("alloc-total").textContent = "Total " + a.total_fmt;
    el("alloc-body").innerHTML = (a.rows || []).map(function (r) {
      var devCls = r.dev_pp == null ? "" : (r.dev_pp < 0 ? "neg" : "pos");
      var rebCls = r.rebal == null ? "" : (r.rebal < 0 ? "neg" : "pos");
      return "<tr><td>" + esc(r.bucket) + "</td>" +
        "<td>" + esc(r.actual_fmt) + "</td>" +
        "<td>" + esc(r.actual_pct_fmt) + "</td>" +
        "<td>" + esc(r.target_pct_fmt) + "</td>" +
        '<td class="' + devCls + '">' + esc(r.dev_pp_fmt) + "</td>" +
        '<td class="' + rebCls + '">' + esc(r.rebal_fmt) + "</td></tr>";
    }).join("");
    renderAllocationChart(a);
  }

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function renderAllocationChart(alloc) {
    var box = el("alloc-chart-box");
    if (!box || !alloc || !alloc.rows || !alloc.rows.length) return;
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

    var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Allocation vs STANDARD chart">'];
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
      parts.push('<rect x="' + (cx - bw - 2).toFixed(1) + '" y="' + (padT + plotH - hAct).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + hAct.toFixed(1) + '" fill="' + cAct + '" rx="3"/>');
      parts.push('<rect x="' + (cx + 2).toFixed(1) + '" y="' + (padT + plotH - hStd).toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + hStd.toFixed(1) + '" fill="' + cStd + '" rx="3" opacity="0.8"/>');
      var shortName = String(r.bucket).split(" ")[0];
      parts.push('<text x="' + cx.toFixed(1) + '" y="' + (H - 16) + '" text-anchor="middle" font-size="11" fill="' + cLbl + '">' + esc(shortName) + "</text>");
    });
    parts.push("</svg>");
    box.innerHTML = parts.join("");
  }

  function renderDrift(d) {
    var dr = d.drift;
    var ppCls = dr.drift_pp == null ? "" : (dr.drift_pp < 0 ? "neg" : "pos");
    el("drift-summary").innerHTML =
      "Baseline (" + esc(dr.baseline_date || "missing") + "): <strong>" + esc(dr.baseline_total_fmt) + "</strong>" +
      " · Actual YTD " + esc(dr.actual_ytd_fmt) +
      " vs Standard YTD " + esc(dr.standard_ytd_fmt) +
      ' · Drift <strong class="' + ppCls + '">' + esc(dr.drift_pp_fmt) + "</strong>" +
      " (" + esc(dr.drift_dollar_fmt) + ")";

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
    var capEl = el("drift-chart-caption");
    if (!ch || (!hasAct && !bp)) {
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
    var legendHtml = '<div class="chart-legend">' + legendParts.join("") + "</div>";

    var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Actual vs Standard drift chart">'];
    for (var g = 0; g <= 3; g++) {
      var v = minV + (maxV - minV) * (g / 3);
      var y = sy(v);
      parts.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="' + cGrid + '"/>');
      parts.push('<text x="' + (padL - 6) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">$' + (v / 1e6).toFixed(2) + "M</text>");
    }
    // Faint dotted connectors across an unlogged gap (solid interpolation banned)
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
    // Standard polyline: logged standard_total per close (dashed red, real wiggles),
    // or straight fallback segment only when no logged standard totals exist
    if (state.showStandard && ch.standard_dates && ch.standard_dates.length >= 2) {
      parts.push('<polyline class="series-standard" fill="none" stroke="' + cStd + '" stroke-width="2.2" stroke-dasharray="7 5" points="' + poly(ch.standard_dates, ch.standard) + '"/>');
    } else if (state.showStandard && ch.standard_dates && ch.standard_dates.length === 1) {
      parts.push('<circle cx="' + sx(ch.standard_dates[0]).toFixed(1) + '" cy="' + sy(ch.standard[0]).toFixed(1) + '" r="4" fill="' + cStd + '"/>');
    }
    // Actual polyline: logged closes only
    if (ch.actual_dates && ch.actual_dates.length >= 2) {
      parts.push('<polyline class="series-actual" fill="none" stroke="' + cAct + '" stroke-width="2.5" points="' + poly(ch.actual_dates, ch.actual) + '"/>');
    } else if (ch.actual_dates && ch.actual_dates.length === 1) {
      parts.push('<circle cx="' + sx(ch.actual_dates[0]).toFixed(1) + '" cy="' + sy(ch.actual[0]).toFixed(1) + '" r="4.5" fill="' + cAct + '"/>');
    }
    // Baseline dot: distinct marker at baseline date/total
    if (bp) {
      parts.push(
        '<circle class="baseline-dot" cx="' + sx(bp.date).toFixed(1) + '" cy="' + sy(bp.value).toFixed(1) + '" r="5" fill="' + cAct + '" stroke="' + cLbl + '" stroke-width="1.5">' +
        "<title>Baseline (" + esc(bp.date) + "): $" + Math.round(bp.value).toLocaleString() + "</title></circle>"
      );
    }
    // Gap caption derived from data
    if (ch.gap && ch.gap.note) {
      var midX = (sx(ch.gap.start_date) + sx(ch.gap.end_date)) / 2;
      parts.push(
        '<text class="gap-note" x="' + midX.toFixed(1) + '" y="' + (padT + 14) + '" text-anchor="middle" font-size="11" fill="' + cLbl + '" opacity="0.85">' +
        esc(ch.gap.note) + "</text>"
      );
    }
    var firstD = allDates.slice().sort()[0];
    var lastD = allDates.slice().sort().slice(-1)[0];
    parts.push('<text x="' + padL + '" y="' + (H - 8) + '" font-size="11" fill="' + cLbl + '">' + esc(firstD) + "</text>");
    parts.push('<text x="' + (W - padR) + '" y="' + (H - 8) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">' + esc(lastD) + "</text>");
    parts.push("</svg>");
    box.innerHTML = legendHtml + parts.join("");

    if (capEl) {
      if (isFallback && ch.standard_caption) {
        capEl.textContent = ch.standard_caption;
      } else {
        capEl.textContent =
          "Actual = logged closes; Standard = logged standard totals (dashed). " +
          "Baseline dot at Jan-1; faint dotted connectors across unlogged gap only. " +
          "Straight segment only if no logged standard totals exist.";
      }
    }
  }

  function renderBackup(d) {
    var b = d.backup;
    el("backup-folder-input").value = b.backup_folder || "";
    el("backup-last").textContent = "Last backup: " + (b.last_backup_time || "never");
    var sel = el("backup-set-select");
    if (b.sets && b.sets.length) {
      sel.innerHTML = b.sets.map(function (s) {
        return '<option value="' + esc(s) + '">' + esc(s) + "</option>";
      }).join("");
    } else {
      sel.innerHTML = '<option value="">(no backup sets in folder)</option>';
    }
    el("btn-download-csv").setAttribute("href", "/api/export.csv?token=" + encodeURIComponent(TOKEN));
  }

  function renderSetup(d) {
    var s = d.setup;
    el("setup-family-size").value = s.family_size === "" ? "" : s.family_size;
    el("setup-magi-ceiling").value = s.magi_ceiling_annual === "" ? "" : s.magi_ceiling_annual;
    el("setup-other-income").value = s.other_annual_income || 0;
    el("setup-other-gains").value = s.other_realized_gains_current_year || 0;
    el("setup-dob").value = s.date_of_birth || "";
    el("setup-ss-owner").value = s.ss_owner_monthly || 0;
    el("setup-ss-spouse").value = s.ss_spouse_monthly || 0;
    el("setup-agi-thresh").value = s.after65_agi_threshold || 63000;
    el("setup-home-addr").value = s.home_address || "";
    el("setup-home-val").value = s.home_applied_value === "" ? "" : s.home_applied_value;
    el("setup-home-cost").value = s.home_purchase_price === "" ? "" : s.home_purchase_price;
    el("setup-cap-note").value = s.cap_note || "";
    el("setup-emp-cover").checked = !!s.employer_medical_cover;
  }

  function applyDashboard(dash) {
    state.dashboard = dash;
    renderOverview(dash);
    renderSpending(dash);
    renderLiquidity(dash);
    renderHoldings(dash);
    renderAllocation(dash);
    renderDrift(dash);
    renderBackup(dash);
    renderSetup(dash);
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

    el("btn-refresh").addEventListener("click", async function () {
      var btn = el("btn-refresh");
      btn.disabled = true;
      btn.textContent = "Refreshing…";
      try {
        var res = await apiPost("/api/refresh-quotes", {});
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        showMessage(err.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Refresh quotes";
      }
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
      var fd = new FormData(ev.target);
      try {
        var res = await apiPost("/api/holding/add", Object.fromEntries(fd.entries()));
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-home").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      var fd = new FormData(ev.target);
      try {
        var res = await apiPost("/api/home", Object.fromEntries(fd.entries()));
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-add-account").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      var fd = new FormData(ev.target);
      try {
        var res = await apiPost("/api/account/add", Object.fromEntries(fd.entries()));
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-upload-csv").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      var inp = el("csv-file-input");
      var out = el("backup-csv-result");
      var file = inp && inp.files && inp.files[0];
      if (!file) { showMessage("Choose a CSV file first.", true); return; }
      try {
        var text = await file.text();
        var res = await apiPost("/api/upload-csv", { csv_text: text, filename: file.name });
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        if (out) { out.textContent = res.message; out.classList.remove("hidden"); }
        inp.value = "";
      } catch (err) {
        showMessage(err.message, true);
        if (out) { out.textContent = err.message; out.classList.remove("hidden"); }
      }
    });

    el("form-seed-drift").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      var fd = new FormData(ev.target);
      try {
        var res = await apiPost("/api/drift/seed", Object.fromEntries(fd.entries()));
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-backup-folder").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      try {
        var res = await apiPost("/api/backup/folder", { folder: el("backup-folder-input").value });
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-backup-run").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      var fd = new FormData(ev.target);
      try {
        var res = await apiPost("/api/backup/run", Object.fromEntries(fd.entries()));
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-backup-restore").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      var fd = new FormData(ev.target);
      try {
        var res = await apiPost("/api/backup/restore", Object.fromEntries(fd.entries()));
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
        ev.target.reset();
      } catch (err) {
        showMessage(err.message, true);
      }
    });

    el("form-setup").addEventListener("submit", async function (ev) {
      ev.preventDefault();
      var fd = new FormData(ev.target);
      var payload = Object.fromEntries(fd.entries());
      payload.derive_magi_ceiling = !!el("setup-derive-magi").checked;
      payload.employer_medical_cover = !!el("setup-emp-cover").checked;
      try {
        var res = await apiPost("/api/setup", payload);
        applyDashboard(res.dashboard);
        showMessage(res.message, false);
      } catch (err) {
        showMessage(err.message, true);
      }
    });
  }

  async function boot() {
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
