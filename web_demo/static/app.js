/* Interactive web demo v2 client script (vanilla ES2020, zero deps).
 * State lives strictly in memory for the current browser session.
 * Every edit calls POST /api/compute (stateless portfolio_calc on server).
 */
(() => {
  "use strict";

  // Shared Light/Dark/Auto theme selector (works on / and /install).
  const THEME_KEY = "portfolio_demo_theme";
  const LIGHT_MQ = window.matchMedia
    ? window.matchMedia("(prefers-color-scheme: light)")
    : null;
  let themePref = "auto";

  function resolveTheme(pref) {
    if (pref === "light" || pref === "dark") return pref;
    return LIGHT_MQ && LIGHT_MQ.matches ? "light" : "dark";
  }

  function applyTheme(pref, persist = true) {
    const clean = pref === "light" || pref === "dark" || pref === "auto" ? pref : "auto";
    themePref = clean;
    const resolved = resolveTheme(clean);
    document.documentElement.setAttribute("data-theme", resolved);
    document.documentElement.setAttribute("data-theme-pref", clean);
    ["theme-select", "theme-select-collapsed"].forEach((id) => {
      const sel = document.getElementById(id);
      if (sel && sel.value !== clean) sel.value = clean;
    });
    if (persist) {
      try {
        window.localStorage.setItem(THEME_KEY, clean);
      } catch {
        // Ignore storage errors in restricted contexts.
      }
    }
  }

  (function initTheme() {
    let saved = "auto";
    try {
      const raw = window.localStorage.getItem(THEME_KEY);
      if (raw === "light" || raw === "dark" || raw === "auto") saved = raw;
    } catch {
      // Ignore storage errors.
    }
    applyTheme(saved, false);
    ["theme-select", "theme-select-collapsed"].forEach((id) => {
      const sel = document.getElementById(id);
      if (sel) {
        sel.addEventListener("change", () => applyTheme(sel.value, true));
      }
    });
    if (LIGHT_MQ && typeof LIGHT_MQ.addEventListener === "function") {
      LIGHT_MQ.addEventListener("change", () => {
        if (themePref === "auto") applyTheme("auto", false);
      });
    }
  })();

  // Collapsible persisted left nav (desktop & split-screen parity with local app).
  (function initDemoNavCollapse() {
    const NAV_KEY = "portfolio_demo_nav";
    const toggleBtn = document.getElementById("btn-nav-toggle");
    const reopenBtn = document.getElementById("btn-nav-reopen");
    function setNav(navState, persist) {
      const collapsed = navState === "collapsed";
      document.documentElement.setAttribute("data-nav", collapsed ? "collapsed" : "expanded");
      if (toggleBtn) toggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      if (reopenBtn) reopenBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      if (persist) {
        try { window.localStorage.setItem(NAV_KEY, collapsed ? "collapsed" : "expanded"); } catch {}
      }
    }
    setNav(document.documentElement.getAttribute("data-nav") || "expanded", false);
    if (toggleBtn) {
      toggleBtn.addEventListener("click", () => {
        setNav("collapsed", true);
        if (reopenBtn) reopenBtn.focus();
      });
    }
    if (reopenBtn) {
      reopenBtn.addEventListener("click", () => {
        setNav("expanded", true);
        if (toggleBtn) toggleBtn.focus();
      });
    }
  })();

  async function copyText(str) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(str);
      return;
    }
    const ta = document.createElement("textarea");
    ta.value = str;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
  }

  function pushStatus(message, kind = "info") {
    const stack = document.getElementById("status-stack");
    if (!stack) return;
    // Keep at most 4 stacked messages so the viewport doesn't fill up.
    while (stack.children.length >= 4) {
      stack.removeChild(stack.lastElementChild);
    }
    const row = document.createElement("div");
    row.className = `status-msg ${kind}`;
    row.setAttribute("role", kind === "error" ? "alert" : "status");

    const text = document.createElement("div");
    text.className = "status-text";
    text.textContent = message;

    const actions = document.createElement("div");
    actions.className = "status-actions";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "btn btn-sm";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      try {
        await copyText(message);
        copyBtn.textContent = "Copied";
        setTimeout(() => {
          copyBtn.textContent = "Copy";
        }, 1800);
      } catch {
        copyBtn.textContent = "Select text";
      }
    });

    const dismissBtn = document.createElement("button");
    dismissBtn.type = "button";
    dismissBtn.className = "btn btn-sm";
    dismissBtn.textContent = "Dismiss";
    dismissBtn.addEventListener("click", () => row.remove());

    actions.append(copyBtn, dismissBtn);
    row.append(text, actions);
    stack.prepend(row);
  }

  function clearStatuses() {
    const stack = document.getElementById("status-stack");
    if (stack) stack.innerHTML = "";
  }

  // Shared copy button for the /install Meta Muse paste block.
  const btnCopyPrompt = document.getElementById("btn-copy-prompt");
  const pasteBlock = document.getElementById("muse-paste-block");
  if (btnCopyPrompt && pasteBlock) {
    btnCopyPrompt.addEventListener("click", async () => {
      const promptText = (pasteBlock.textContent || "").trim();
      try {
        await copyText(promptText);
        btnCopyPrompt.textContent = "Copied";
        setTimeout(() => {
          btnCopyPrompt.textContent = "Copy prompt";
        }, 1800);
        pushStatus("Copied the Meta Muse prompt to your clipboard.", "ok");
      } catch {
        pushStatus(
          "Could not access clipboard automatically — select the text inside the prompt box and press Ctrl+C / Cmd+C.",
          "warn"
        );
      }
    });
  }

  const initialEl = document.getElementById("initial-state");
  if (!initialEl) return;

  let currentData = JSON.parse(initialEl.textContent || "{}");
  let editableLots = cloneLotsForRequest(currentData.lots || []);
  let editableHome = Number(currentData.home_value || 0);
  let currentPrices = { ...(currentData.prices || {}) };
  let currentAsOf = { ...(currentData.price_as_of || {}) };
  let showStandard = true;

  const SHORT_BUCKETS = {
    "BTC & related": "BTC & rel.",
    "Gold & silver": "Gold & silver",
    Equities: "Equities",
    "Cash & cash-like": "Cash",
    "Real Estate (home)": "Real Estate",
    "Real Estate (home, Zillow)": "Real Estate",
  };

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function cloneLotsForRequest(uiLots) {
    return uiLots.map((l) => ({
      bank: l.bank,
      account: l.account,
      account_type: l.account_type,
      asset: l.asset,
      shares: l.shares,
      cost: l.cost,
      acquired: l.acquired || "",
      sold_date: l.sold_date || "",
      sale_price: l.sale_price,
    }));
  }

  const MOBILE_MQ = window.matchMedia
    ? window.matchMedia("(max-width: 700px)")
    : null;

  function isMobileView() {
    return Boolean(MOBILE_MQ && MOBILE_MQ.matches);
  }

  const COMPACT_BUCKETS = {
    "BTC & related": "BTC",
    "Gold & silver": "Gold",
    Equities: "Eq.",
    "Cash & cash-like": "Cash",
    "Real Estate (home)": "Home",
    "Real Estate (home, Zillow)": "Home",
  };

  function renderAllocationSvg(view3) {
    const mobile = isMobileView();
    const width = mobile ? 330 : 680;
    const height = mobile ? 215 : 235;
    const padL = mobile ? 36 : 46;
    const padR = mobile ? 8 : 16;
    const padT = mobile ? 14 : 16;
    const padB = mobile ? 44 : 46;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;
    const axisFont = 11;
    const subFont = 10;

    const maxPct = view3.reduce(
      (acc, r) => Math.max(acc, r.target_pct || 0, r.actual_pct || 0),
      0.5
    );
    const yMax = Math.max(0.5, (Math.floor((maxPct * 100) / 10) + 1) * 0.1);

    const parts = [
      `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Target versus actual allocation percentage by bucket">`,
      `<rect x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" fill="var(--chart-bg)" rx="4"/>`,
    ];

    const ySteps = mobile ? 4 : 5;
    for (let i = 0; i <= ySteps; i++) {
      const frac = i / ySteps;
      const val = yMax * frac;
      const y = padT + plotH - frac * plotH;
      parts.push(
        `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="var(--chart-grid)" stroke-width="1"/>`
      );
      parts.push(
        `<text x="${padL - 6}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--text-muted)" font-size="${axisFont}">${(val * 100).toFixed(0)}%</text>`
      );
    }

    const n = Math.max(view3.length, 1);
    const groupW = plotW / n;
    const barW = mobile ? Math.min(20, groupW * 0.34) : Math.min(34, groupW * 0.3);
    const gap = mobile ? 4 : 6;

    view3.forEach((row, idx) => {
      const cx = padL + (idx + 0.5) * groupW;
      const tH = Math.max(0, ((row.target_pct || 0) / yMax) * plotH);
      const aH = Math.max(0, ((row.actual_pct || 0) / yMax) * plotH);
      const tX = cx - barW - gap / 2;
      const aX = cx + gap / 2;
      const tY = padT + plotH - tH;
      const aY = padT + plotH - aH;

      const allocTip = esc(
        `${row.bucket}: Actual ${row.actual_pct_fmt} (${row.actual_fmt}) vs STANDARD ${row.target_pct_fmt} · ${row.deviation_pp_fmt}`
      );
      parts.push(
        `<rect class="chart-hit" x="${tX.toFixed(1)}" y="${tY.toFixed(1)}" width="${barW.toFixed(1)}" height="${tH.toFixed(1)}" fill="var(--target-bar)" rx="2" data-tip="${allocTip}">` +
          `<title>${allocTip}</title></rect>`
      );
      parts.push(
        `<rect class="chart-hit" x="${aX.toFixed(1)}" y="${aY.toFixed(1)}" width="${barW.toFixed(1)}" height="${aH.toFixed(1)}" fill="var(--actual-bar)" rx="2" data-tip="${allocTip}">` +
          `<title>${allocTip}</title></rect>`
      );
      parts.push(
        `<rect class="chart-hit" x="${(padL + idx * groupW).toFixed(1)}" y="${padT}" width="${groupW.toFixed(1)}" height="${plotH}" fill="transparent" data-tip="${allocTip}"><title>${allocTip}</title></rect>`
      );
      const label = mobile
        ? COMPACT_BUCKETS[row.bucket] || row.bucket
        : SHORT_BUCKETS[row.bucket] || row.bucket;
      parts.push(
        `<text x="${cx.toFixed(1)}" y="${padT + plotH + 17}" text-anchor="middle" fill="var(--text)" font-size="${axisFont}">${esc(label)}</text>`
      );
      const subText = mobile
        ? `${Math.round((row.actual_pct || 0) * 100)}%`
        : `${row.actual_pct_fmt} vs ${row.target_pct_fmt}`;
      parts.push(
        `<text x="${cx.toFixed(1)}" y="${padT + plotH + 32}" text-anchor="middle" fill="var(--text-muted)" font-size="${subFont}">${esc(subText)}</text>`
      );
    });

    parts.push("</svg>");
    return parts.join("");
  }

  function bindDemoChartTooltips(box) {
    if (!box) return;
    box.style.position = "relative";
    let tip = box.querySelector(".chart-tooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "chart-tooltip";
      tip.setAttribute("role", "status");
      tip.setAttribute("aria-live", "polite");
      tip.hidden = true;
      box.appendChild(tip);
    }
    const showTip = (ev) => {
      const target = ev.target && ev.target.closest ? ev.target.closest("[data-tip]") : null;
      if (!target) {
        tip.hidden = true;
        return;
      }
      const text = target.getAttribute("data-tip");
      if (!text) {
        tip.hidden = true;
        return;
      }
      tip.textContent = text;
      tip.hidden = false;
      const rect = box.getBoundingClientRect();
      const cx = (ev.touches && ev.touches[0] ? ev.touches[0].clientX : ev.clientX) - rect.left;
      const cy = (ev.touches && ev.touches[0] ? ev.touches[0].clientY : ev.clientY) - rect.top;
      const left = Math.max(8, Math.min(rect.width - tip.offsetWidth - 8, cx - tip.offsetWidth / 2));
      const top = Math.max(4, cy - tip.offsetHeight - 12);
      tip.style.left = `${left}px`;
      tip.style.top = `${top}px`;
    };
    box.onmousemove = showTip;
    box.onclick = showTip;
    box.ontouchstart = showTip;
    box.onmouseleave = () => { tip.hidden = true; };
  }

  function formatAxisDollars(v) {
    if (v >= 1_000_000) return `$${(v / 1_000_000).toFixed(2)}M`;
    if (v >= 1_000) return `$${Math.round(v / 1_000)}K`;
    return `$${Math.round(v)}`;
  }

  function formatShortMonth(iso) {
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const parts = String(iso || "").split("-");
    const m = Number(parts[1]);
    if (m >= 1 && m <= 12) return months[m - 1];
    return String(iso || "").slice(0, 7);
  }

  function renderDriftSvg(series, chart) {
    const useChart = chart && (
      (chart.actual_dates && chart.actual_dates.length) || chart.baseline_point || chart.today_point
    );
    if (!useChart && (!series || series.length < 2)) {
      return '<p class="muted">No drift data yet.</p>';
    }
    const mobile = isMobileView();
    const width = mobile ? 330 : 680;
    const height = mobile ? 205 : 220;
    const padL = mobile ? 56 : 66;
    const padR = mobile ? 14 : 18;
    const padT = mobile ? 14 : 16;
    const padB = mobile ? 32 : 34;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;
    const axisFont = 11;

    const actDates = useChart ? (chart.actual_dates || []) : series.map((r) => r.date);
    const actVals = useChart ? (chart.actual || []) : series.map((r) => r.actual_total);
    const stdDates = useChart ? (chart.standard_dates || []) : series.map((r) => r.date);
    const stdVals = useChart ? (chart.standard || []) : series.map((r) => r.standard_total);
    const bp = useChart ? chart.baseline_point : null;
    const tp = useChart ? chart.today_point : null;
    const gap = useChart ? chart.gap : null;
    const tGap = useChart ? chart.trailing_gap : null;

    const allDates = actDates.slice();
    const vals = actVals.filter((v) => Number.isFinite(v));
    if (bp) {
      allDates.push(bp.date);
      if (Number.isFinite(bp.value)) vals.push(bp.value);
    }
    if (tp) {
      allDates.push(tp.date);
      if (Number.isFinite(tp.actual)) vals.push(tp.actual);
      if (showStandard && Number.isFinite(tp.standard)) vals.push(tp.standard);
    }
    if (showStandard && stdDates.length) {
      stdDates.forEach((d) => allDates.push(d));
      stdVals.forEach((v) => { if (Number.isFinite(v)) vals.push(v); });
    }
    const times = allDates.map((s) => Date.parse(`${s}T00:00:00Z`));
    const minT = Math.min(...times);
    const maxT = Math.max(...times) === minT ? minT + 86400000 : Math.max(...times);
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const span = Math.max(hi - lo, 25000);
    const yMin = Math.max(0, lo - span * 0.15);
    const yMax = hi + span * 0.15;
    const ySpan = Math.max(yMax - yMin, 1);

    const ptXDate = (d) => padL + ((Date.parse(`${d}T00:00:00Z`) - minT) / (maxT - minT)) * plotW;
    const ptY = (v) => padT + plotH - ((v - yMin) / ySpan) * plotH;

    const actualPts = actDates
      .map((d, i) => `${ptXDate(d).toFixed(1)},${ptY(actVals[i]).toFixed(1)}`)
      .join(" ");
    const stdPts = stdDates
      .map((d, i) => `${ptXDate(d).toFixed(1)},${ptY(stdVals[i]).toFixed(1)}`)
      .join(" ");

    const parts = [
      `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Actual versus standard total net worth">`,
      `<rect x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" fill="var(--chart-bg)" rx="4"/>`,
    ];

    const ySteps = mobile ? 3 : 4;
    for (let i = 0; i <= ySteps; i++) {
      const frac = i / ySteps;
      const val = yMin + ySpan * frac;
      const y = padT + plotH - frac * plotH;
      parts.push(
        `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(1)}" stroke="var(--chart-grid)" stroke-width="1"/>`
      );
      parts.push(
        `<text x="${padL - 6}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--text-muted)" font-size="${axisFont}">${esc(formatAxisDollars(val))}</text>`
      );
    }

    const isFallback = useChart && chart.standard_source === "segment-fallback";
    const stdLegend = isFallback
      ? "┄ Standard (baseline → today fallback, dashed)"
      : "┄ Standard (logged closes, dashed)";
    const legendItems = [
      '<span style="color:var(--series-actual);margin-right:14px">━ Actual (logged closes)</span>',
    ];
    if (showStandard && stdDates.length) {
      legendItems.push(
        `<span style="color:var(--series-standard);margin-right:14px">${esc(stdLegend)}</span>`
      );
    }
    if (bp) {
      legendItems.push(
        `<span style="color:var(--text-muted);margin-right:10px">● Jan-1 baseline (${esc(bp.date)})</span>`
      );
    }
    if (tp) {
      legendItems.push(
        `<span style="color:var(--text-muted)">○ Live (${esc(tp.date)})</span>`
      );
    }
    const legendHtml = `<div style="font-size:12px;margin-bottom:6px;display:flex;flex-wrap:wrap;gap:4px">${legendItems.join("")}</div>`;

    if (bp && gap) {
      if (actDates.length) {
        parts.push(
          `<polyline fill="none" stroke="var(--series-actual)" stroke-width="1.6" stroke-dasharray="2,6" opacity="0.5" points="${ptXDate(bp.date).toFixed(1)},${ptY(bp.value).toFixed(1)} ${ptXDate(actDates[0]).toFixed(1)},${ptY(actVals[0]).toFixed(1)}"/>`
        );
      }
      if (showStandard && chart.standard_source === "logged" && stdDates.length) {
        parts.push(
          `<polyline fill="none" stroke="var(--series-standard)" stroke-width="1.6" stroke-dasharray="2,6" opacity="0.5" points="${ptXDate(bp.date).toFixed(1)},${ptY(bp.value).toFixed(1)} ${ptXDate(stdDates[0]).toFixed(1)},${ptY(stdVals[0]).toFixed(1)}"/>`
        );
      }
    }
    if (tp && tGap) {
      if (actDates.length) {
        const li = actDates.length - 1;
        parts.push(
          `<polyline class="trailing-gap-actual" fill="none" stroke="var(--series-actual)" stroke-width="1.6" stroke-dasharray="2,6" opacity="0.5" points="${ptXDate(actDates[li]).toFixed(1)},${ptY(actVals[li]).toFixed(1)} ${ptXDate(tp.date).toFixed(1)},${ptY(tp.actual).toFixed(1)}"/>`
        );
      }
      if (showStandard && Number.isFinite(tp.standard) && chart.standard_source === "logged" && stdDates.length) {
        const lsi = stdDates.length - 1;
        parts.push(
          `<polyline class="trailing-gap-standard" fill="none" stroke="var(--series-standard)" stroke-width="1.6" stroke-dasharray="2,6" opacity="0.5" points="${ptXDate(stdDates[lsi]).toFixed(1)},${ptY(stdVals[lsi]).toFixed(1)} ${ptXDate(tp.date).toFixed(1)},${ptY(tp.standard).toFixed(1)}"/>`
        );
      }
    }

    // Internal gaps between logged closes (>45 days): faint dotted connector
    (useChart && chart.internal_gaps ? chart.internal_gaps : []).forEach((ig) => {
      parts.push(
        `<polyline class="internal-gap-actual" fill="none" stroke="var(--series-actual)" stroke-width="1.6" stroke-dasharray="2,6" opacity="0.5" points="${ptXDate(ig.start_date).toFixed(1)},${ptY(ig.start_val).toFixed(1)} ${ptXDate(ig.end_date).toFixed(1)},${ptY(ig.end_val).toFixed(1)}"/>`
      );
    });
    if (showStandard && useChart && chart.standard_internal_gaps) {
      chart.standard_internal_gaps.forEach((ig) => {
        parts.push(
          `<polyline class="internal-gap-standard" fill="none" stroke="var(--series-standard)" stroke-width="1.6" stroke-dasharray="2,6" opacity="0.5" points="${ptXDate(ig.start_date).toFixed(1)},${ptY(ig.start_val).toFixed(1)} ${ptXDate(ig.end_date).toFixed(1)},${ptY(ig.end_val).toFixed(1)}"/>`
        );
      });
    }

    const stdSegs = (useChart && chart.standard_segments && chart.standard_segments.length)
      ? chart.standard_segments
      : (stdDates.length ? [{ dates: stdDates, values: stdVals }] : []);
    if (showStandard) {
      stdSegs.forEach((seg) => {
        if (seg.dates.length >= 2) {
          const pts = seg.dates.map((d, i) => `${ptXDate(d).toFixed(1)},${ptY(seg.values[i]).toFixed(1)}`).join(" ");
          parts.push(`<polyline fill="none" stroke="var(--series-standard)" stroke-width="2" stroke-dasharray="7,5" points="${pts}"/>`);
        }
      });
    }
    const actSegs = (useChart && chart.actual_segments && chart.actual_segments.length)
      ? chart.actual_segments
      : (actDates.length ? [{ dates: actDates, values: actVals }] : []);
    actSegs.forEach((seg) => {
      if (seg.dates.length >= 2) {
        const pts = seg.dates.map((d, i) => `${ptXDate(d).toFixed(1)},${ptY(seg.values[i]).toFixed(1)}`).join(" ");
        parts.push(`<polyline fill="none" stroke="var(--series-actual)" stroke-width="2.5" points="${pts}"/>`);
      }
    });
    const stdMap = {};
    stdDates.forEach((d, idx) => { stdMap[d] = stdVals[idx]; });
    actDates.forEach((d, idx) => {
      const sv = stdMap[d];
      const tip = esc(`${d} · Actual ${demoFmtUsd(actVals[idx])}${sv != null ? ` · Standard ${demoFmtUsd(sv)}` : ""}`);
      parts.push(
        `<circle class="chart-hit" cx="${ptXDate(d).toFixed(1)}" cy="${ptY(actVals[idx]).toFixed(1)}" r="5" fill="var(--series-actual)" opacity="0.01" data-tip="${tip}"><title>${tip}</title></circle>`
      );
    });
    if (bp) {
      const bpTip = esc(`Baseline (${bp.date}): ${demoFmtUsd(bp.value)}`);
      parts.push(
        `<circle class="baseline-dot chart-hit" cx="${ptXDate(bp.date).toFixed(1)}" cy="${ptY(bp.value).toFixed(1)}" r="4.5" fill="var(--series-actual)" stroke="var(--text-muted)" stroke-width="1.2" data-tip="${bpTip}">` +
          `<title>${bpTip}</title></circle>`
      );
    }
    if (tp) {
      const tpTip = esc(`Live (${tp.date}) · Actual ${demoFmtUsd(tp.actual)}${tp.standard != null ? ` · Standard ${demoFmtUsd(tp.standard)}` : ""}`);
      parts.push(
        `<circle class="today-dot chart-hit" cx="${ptXDate(tp.date).toFixed(1)}" cy="${ptY(tp.actual).toFixed(1)}" r="4.5" fill="none" stroke="var(--series-actual)" stroke-width="2" data-tip="${tpTip}">` +
          `<title>${tpTip}</title></circle>`
      );
    }
    const shortenGapNote = (note) => String(note || "").replace(/^No closes logged\s+/i, "No closes ");
    const gapSpecs = [];
    if (gap && gap.note) {
      gapSpecs.push({ rawX: (ptXDate(gap.start_date) + ptXDate(gap.end_date)) / 2, cls: "gap-note", text: shortenGapNote(gap.note), fs: Math.max(9.5, axisFont - 0.5) });
    }
    (useChart && chart.internal_gaps ? chart.internal_gaps : []).forEach((ig) => {
      if (ig.note) {
        gapSpecs.push({ rawX: (ptXDate(ig.start_date) + ptXDate(ig.end_date)) / 2, cls: "internal-gap-note", text: shortenGapNote(ig.note), fs: Math.max(9.5, axisFont - 1) });
      }
    });
    if (tGap && tGap.note) {
      gapSpecs.push({ rawX: (ptXDate(tGap.start_date) + ptXDate(tGap.end_date)) / 2, cls: "trailing-gap-note", text: shortenGapNote(tGap.note), fs: Math.max(9.5, axisFont - 1) });
    }
    gapSpecs.forEach((gs, idx) => {
      parts.push(
        `<text class="${gs.cls} drift-gap-lbl" data-raw-x="${gs.rawX.toFixed(1)}" data-pad-l="${padL}" data-pad-r="${padR}" data-pad-t="${padT}" data-plot-h="${plotH}" data-w="${width}" x="${gs.rawX.toFixed(1)}" y="${padT + 14 + idx * 20}" text-anchor="middle" fill="var(--text-muted)" font-size="${gs.fs}">${esc(gs.text)}</text>`
      );
    });

    if (actDates.length && !tp) {
      const lastIdx = actDates.length - 1;
      const lastTip = esc(`Close (${actDates[lastIdx]}): ${demoFmtUsd(actVals[lastIdx])}`);
      parts.push(
        `<circle class="chart-hit" cx="${ptXDate(actDates[lastIdx]).toFixed(1)}" cy="${ptY(actVals[lastIdx]).toFixed(1)}" r="4" fill="var(--series-actual)" data-tip="${lastTip}">` +
          `<title>${lastTip}</title></circle>`
      );
    }

    const sortedDates = [...new Set(allDates)].sort();
    const lastDIdx = sortedDates.length - 1;
    if (mobile) {
      const midIdx = Math.floor(lastDIdx / 2);
      const tickIndices = [...new Set([0, midIdx, lastDIdx])];
      tickIndices.forEach((i) => {
        const d = sortedDates[i];
        const label = i === lastDIdx ? (tp ? "Live" : formatShortMonth(d)) : formatShortMonth(d);
        const anchor = i === 0 ? "start" : i === lastDIdx ? "end" : "middle";
        parts.push(
          `<text x="${ptXDate(d).toFixed(1)}" y="${padT + plotH + 18}" text-anchor="${anchor}" fill="var(--text-muted)" font-size="${axisFont}">${esc(label)}</text>`
        );
      });
    } else {
      const step = Math.max(1, Math.floor(sortedDates.length / 6));
      sortedDates.forEach((d, i) => {
        if (i % step === 0 || i === lastDIdx) {
          const label = i === lastDIdx ? (tp ? "Live" : String(d || "").slice(0, 7)) : String(d || "").slice(0, 7);
          parts.push(
            `<text x="${ptXDate(d).toFixed(1)}" y="${padT + plotH + 18}" text-anchor="middle" fill="var(--text-muted)" font-size="${axisFont}">${esc(label)}</text>`
          );
        }
      });
    }

    parts.push("</svg>");
    return legendHtml + parts.join("");
  }

  function layoutDemoDriftGapLabels(container) {
    if (!container) return;
    const svgEl = container.querySelector("svg");
    if (!svgEl) return;
    const obstacles = [];
    svgEl.querySelectorAll("circle.baseline-dot, circle.today-dot").forEach((c) => {
      const cx = parseFloat(c.getAttribute("cx"));
      const cy = parseFloat(c.getAttribute("cy"));
      if (Number.isFinite(cx) && Number.isFinite(cy)) {
        obstacles.push({ x1: cx - 10, y1: cy - 10, x2: cx + 10, y2: cy + 10 });
      }
    });
    const placedBoxes = [];
    const overlaps = (a, b) => !(a.x2 < b.x1 || a.x1 > b.x2 || a.y2 < b.y1 || a.y1 > b.y2);
    svgEl.querySelectorAll("text.drift-gap-lbl").forEach((node) => {
      const padL = parseFloat(node.getAttribute("data-pad-l")) || 54;
      const padR = parseFloat(node.getAttribute("data-pad-r")) || 16;
      const padT = parseFloat(node.getAttribute("data-pad-t")) || 14;
      const plotH = parseFloat(node.getAttribute("data-plot-h")) || 180;
      const W = parseFloat(node.getAttribute("data-w")) || 680;
      const rawX = parseFloat(node.getAttribute("data-raw-x")) || (W / 2);
      let wEst = (node.textContent || "").length * 6.8 + 10;
      let hEst = 13;
      try {
        const bb = node.getBBox();
        if (bb && bb.width > 0) wEst = bb.width;
        if (bb && bb.height > 0) hEst = bb.height;
      } catch (_e) {}
      const halfW = wEst / 2 + 4;
      const cx = Math.max(padL + halfW, Math.min(W - padR - halfW, rawX));
      const rowStep = Math.max(18, Math.ceil(hEst) + 6);
      let y = padT + Math.ceil(hEst) + 2;
      const maxY = padT + plotH - 6;
      const boxAt = (tx, ty) => ({ x1: tx - halfW, y1: ty - hEst - 2, x2: tx + halfW, y2: ty + 4 });
      for (let guard = 0; guard < 16; guard++) {
        const cand = boxAt(cx, y);
        const hit = placedBoxes.some((b) => overlaps(cand, b)) || obstacles.some((b) => overlaps(cand, b));
        if (!hit) break;
        y += rowStep;
        if (y > maxY) {
          y = maxY;
          break;
        }
      }
      node.setAttribute("x", cx.toFixed(1));
      node.setAttribute("y", y.toFixed(1));
      placedBoxes.push(boxAt(cx, y));
    });
  }

  function demoFmtUsd(n) {
    if (n == null || Number.isNaN(Number(n))) return "—";
    const v = Math.round(Number(n));
    return (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US");
  }

  function demoFmtCompact(n) {
    if (n == null || Number.isNaN(Number(n))) return "—";
    const v = Number(n);
    const sign = v < 0 ? "-" : "";
    const a = Math.abs(v);
    if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(2)}M`;
    if (a >= 1e3) return `${sign}$${Math.round(a / 1e3)}K`;
    return `${sign}$${Math.round(a)}`;
  }

  function demoNiceAxis(rawMax, steps = 3) {
    const val = Math.max(1, Number(rawMax) || 1);
    const rawStep = val / steps;
    const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
    const norm = rawStep / mag;
    const niceStep = norm <= 1 ? 1 * mag : norm <= 2 ? 2 * mag : norm <= 2.5 ? 2.5 * mag : norm <= 5 ? 5 * mag : 10 * mag;
    const ticks = [];
    for (let i = 0; i <= steps; i++) ticks.push(niceStep * i);
    return { max: niceStep * steps, ticks };
  }

  function demoFmtSignedDrift(rawVal) {
    const s = String(rawVal == null ? "" : rawVal).trim();
    if (!s || s === "--" || s === "—") return "—";
    if (s === "-") return "+0.00pp";
    if (s.startsWith("(") && s.endsWith(")")) {
      const inner = s.slice(1, -1).replace(/^\((.*)\)$/, "$1").replace(/^-/, "");
      return `-${inner}`;
    }
    if (s.startsWith("-")) return s;
    if (!s.startsWith("+") && s.includes("pp")) return `+${s}`;
    return s;
  }

  let lastDemoMc = null;

  function renderDemoFiScore(data) {
    const fs = data && data.fi_score;
    const ovBox = document.getElementById("demo-ov-fi-score");
    if (ovBox && fs) {
      const rawScore = Number(fs.score != null ? fs.score : 0);
      const scoreTxt = Math.abs(rawScore - Math.round(rawScore)) < 0.05
        ? String(Math.round(rawScore))
        : rawScore.toFixed(1);
      const defTxt = fs.definition || "FI is when you are able to support yourself without a full-time paying job.";
      const mcHtml = lastDemoMc && typeof lastDemoMc.successPct === "number"
        ? `<span class="fi-mc-badge${lastDemoMc.successPct < 75 ? " warn" : ""}" id="demo-ov-mc-badge">Monte Carlo ${lastDemoMc.successPct.toFixed(1)}% success</span>`
        : `<span class="fi-mc-badge" id="demo-ov-mc-badge">Monte Carlo confidence badge</span>`;
      ovBox.innerHTML =
        `<div class="fi-score-big">${esc(scoreTxt)}<span class="fi-score-denom">/100</span></div>` +
        `<div class="fi-score-meta">` +
        `<div class="fi-score-verdict">FISCO (Financial Independence Score) &mdash; ${esc(fs.verdict || "")}</div>` +
        `<div class="fi-definition" style="margin:0">${esc(defTxt)}</div>` +
        mcHtml +
        `<a href="#sec-fi-score">See FISCO breakdown &rarr;</a> &middot; <a href="#fisco-explained">FISCO Explained</a>` +
        `</div>`;
    }
    const subEl = document.getElementById("demo-fi-score-sub");
    if (subEl && fs) {
      const hAge = fs.horizon_age || (data.expenses && data.expenses.end_age) || 75;
      subEl.textContent = `FISCO ${fs.score} / 100 (${fs.verdict}) · rolling horizon to age ${hAge} · discounted at ${fs.discount_rate_pct}%/yr`;
    }
    const vNoteEl = document.getElementById("demo-fisco-verdict-note");
    if (vNoteEl && fs) {
      if (fs.verdict_note) {
        vNoteEl.textContent = fs.verdict_note;
        vNoteEl.classList.remove("hidden");
      } else {
        vNoteEl.textContent = "";
        vNoteEl.classList.add("hidden");
      }
    }
    const recEl = document.getElementById("demo-fisco-reconcile");
    if (recEl && fs && fs.reconciliation_note) {
      recEl.textContent = fs.reconciliation_note;
    }
    const listEl = document.getElementById("demo-fi-score-list");
    if (listEl && fs) {
      listEl.innerHTML = (fs.items || [])
        .map((it) => {
          const pct = Math.max(0, Math.min(100, Number(it.pct || 0)));
          const ptsStr = Math.abs(it.points - Math.round(it.points)) < 0.05
            ? String(Math.round(it.points))
            : Number(it.points).toFixed(1);
          return `<div class="fi-row" data-fi-item="${esc(it.name)}">` +
            `<div class="fi-row-name">${esc(it.name)}</div>` +
            `<div class="fi-bar"><div class="fi-bar-fill" style="width:${pct.toFixed(1)}%"></div></div>` +
            `<div class="fi-row-pts">${esc(ptsStr)} / ${esc(it.weight)}</div>` +
            `<div class="fi-row-why">${esc(it.why || "")}</div>` +
            `</div>`;
        })
        .join("");
    }
    renderDemoFiscoShareCard(data);
  }

  // ISO/IEC 18004 QR Version 3-M (29x29) encoding "https://retirement-portfolio.cloud.run/"
  const FISCO_QR_ROWS = [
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
    "11111110101111001101111011011",
  ];

  function renderFiscoQrSvg() {
    const n = FISCO_QR_ROWS.length;
    const quiet = 2;
    const size = n + quiet * 2;
    const rects = [];
    for (let r = 0; r < n; r++) {
      const row = FISCO_QR_ROWS[r];
      for (let c = 0; c < n; c++) {
        if (row[c] === "1") {
          rects.push(`<rect x="${c + quiet}" y="${r + quiet}" width="1" height="1" fill="#111827"/>`);
        }
      }
    }
    return (
      `<svg viewBox="0 0 ${size} ${size}" role="img" aria-label="QR code for retirement-portfolio.cloud.run">` +
      `<rect width="${size}" height="${size}" fill="#ffffff"/>` +
      rects.join("") +
      `</svg>`
    );
  }

  function renderDemoFiscoShareCard(data) {
    const cardEl = document.getElementById("fisco-share-card");
    if (!cardEl || !data || !data.fisco_share) return;
    const s = data.fisco_share;
    const pct = Math.max(0, Math.min(100, Number(s.score_pct != null ? s.score_pct : s.score || 0)));
    const nameHtml = s.display_name ? `<div class="fisco-card-name">${esc(s.display_name)}</div>` : "";
    cardEl.innerHTML =
      `<div class="fisco-card-top">` +
        `<div>` +
          `<div class="fisco-card-brand">${esc(s.brand || "FI Math · FIMA")}</div>` +
          `<div class="fisco-card-title">${esc(s.card_title || "FISCO (FI Score)")}</div>` +
          nameHtml +
        `</div>` +
        `<div class="fisco-card-qr">` +
          renderFiscoQrSvg() +
          `<span class="fisco-card-url">${esc(s.demo_url_short || "retirement-portfolio.cloud.run")}</span>` +
        `</div>` +
      `</div>` +
      `<div class="fisco-card-score-row">` +
        `<div class="fisco-card-score">${esc(s.score_fmt)}<span> / 100</span></div>` +
        `<div class="fisco-card-verdict">${esc(s.verdict || "")}</div>` +
      `</div>` +
      `<div class="fisco-card-bar-wrap">` +
        `<div class="fisco-card-bar" role="progressbar" aria-valuenow="${pct.toFixed(1)}" aria-valuemin="0" aria-valuemax="100">` +
          `<div class="fisco-card-bar-fill" style="width:${pct.toFixed(1)}%"></div>` +
        `</div>` +
        `<div class="fisco-card-bar-scale"><span>0</span><span>${pct.toFixed(1)}%</span><span>100</span></div>` +
      `</div>` +
      `<div class="fisco-card-meta">` +
        `<span>Horizon: age ${esc(s.horizon_age)}</span>` +
        `<span>Date: ${esc(s.date)}</span>` +
      `</div>` +
      `<div class="fisco-card-tagline">${esc(s.tagline || "FI is not only how rich. It is also how little you need.")}</div>`;
  }

  function buildDemoFiscoCanvas(s) {
    const canvas = document.createElement("canvas");
    canvas.width = 960;
    canvas.height = 540;
    const ctx = canvas.getContext("2d");
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    const bg = isLight ? "#f8fafc" : "#0f172a";
    const panel = isLight ? "#ffffff" : "#1e293b";
    const border = isLight ? "#cbd5e1" : "#334155";
    const text = isLight ? "#0f172a" : "#f1f5f9";
    const muted = isLight ? "#475569" : "#94a3b8";
    const accent = isLight ? "#2563eb" : "#60a5fa";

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

    // QR top-right
    const n = FISCO_QR_ROWS.length;
    const cell = 4;
    const pad = 10;
    const qrBox = n * cell + pad * 2;
    const qrX = 960 - 64 - qrBox;
    const qrY = 58;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(qrX, qrY, qrBox, qrBox);
    ctx.fillStyle = "#111827";
    for (let r = 0; r < n; r++) {
      const row = FISCO_QR_ROWS[r];
      for (let c = 0; c < n; c++) {
        if (row[c] === "1") {
          ctx.fillRect(qrX + pad + c * cell, qrY + pad + r * cell, cell, cell);
        }
      }
    }
    ctx.fillStyle = muted;
    ctx.font = "500 13px system-ui, -apple-system, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(s.demo_url_short || "retirement-portfolio.cloud.run", qrX + qrBox / 2, qrY + qrBox + 18);
    ctx.textAlign = "left";

    // Score & verdict
    const pct = Math.max(0, Math.min(100, Number(s.score_pct != null ? s.score_pct : s.score || 0)));
    ctx.fillStyle = text;
    ctx.font = "800 88px system-ui, -apple-system, sans-serif";
    ctx.fillText(String(s.score_fmt || "0"), 64, 276);
    const wScore = ctx.measureText(String(s.score_fmt || "0")).width;
    ctx.fillStyle = muted;
    ctx.font = "600 32px system-ui, -apple-system, sans-serif";
    ctx.fillText(" / 100", 64 + wScore, 276);

    ctx.fillStyle = accent;
    ctx.font = "700 26px system-ui, -apple-system, sans-serif";
    ctx.fillText(String(s.verdict || ""), 64, 322);

    // 0-100 bar
    const barX = 64, barY = 350, barW = 832, barH = 22;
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

    // Meta & tagline
    ctx.fillStyle = muted;
    ctx.font = "500 18px system-ui, -apple-system, sans-serif";
    ctx.fillText(`Horizon: age ${s.horizon_age}   ·   Date: ${s.date}`, 64, 434);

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

  function renderDemoMonteCarlo(data) {
    const cardsEl = document.getElementById("demo-mc-cards");
    const chartEl = document.getElementById("demo-mc-chart");
    if (!data || !data.capacity || !data.expenses || !window.PortfolioMC) return;
    const cap = data.capacity;
    const exp = data.expenses;
    const mc = window.PortfolioMC.runMonteCarlo({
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
      monteCarlo: cap.monte_carlo,
    });
    lastDemoMc = mc;
    renderDemoFiScore(data);
    if (cardsEl) {
      const mcAge = mc.endAge || cap.end_age || exp.end_age || 75;
      cardsEl.innerHTML = [
        `<div class="card"><div class="card-title">Success rate (liquid &gt; $0 at ${mcAge})</div><div class="card-value">${mc.successPct.toFixed(1)}%</div><div class="card-detail">${mc.paths} seeded paths (seed ${mc.seed})</div></div>`,
        `<div class="card"><div class="card-title">Median liquid at ${mcAge}</div><div class="card-value">${demoFmtCompact(mc.medianNom)}</div><div class="card-detail">${demoFmtCompact(mc.medianReal)} in today's dollars</div></div>`,
        `<div class="card"><div class="card-title">10th percentile at ${mcAge}</div><div class="card-value">${demoFmtCompact(mc.p10Nom)}</div><div class="card-detail">${demoFmtCompact(mc.p10Real)} in today's dollars</div></div>`,
        `<div class="card"><div class="card-title">90th percentile at ${mcAge}</div><div class="card-value">${demoFmtCompact(mc.p90Nom)}</div><div class="card-detail">${demoFmtCompact(mc.p90Real)} in today's dollars</div></div>`,
      ].join("");
    }
    if (chartEl) {
      const cs = getComputedStyle(document.documentElement);
      chartEl.innerHTML = window.PortfolioMC.renderFanChartSvg(mc, {
        line: cs.getPropertyValue("--series-actual").trim() || "#4a9eff",
        band: "rgba(74, 158, 255, 0.22)",
        p10: cs.getPropertyValue("--series-standard").trim() || "#ef5350",
        grid: cs.getPropertyValue("--chart-grid").trim() || "#3a3a3a",
        label: cs.getPropertyValue("--text-muted").trim() || "#a6a6a6",
      });
      bindDemoChartTooltips(chartEl);
    }
  }

  function renderDemoV2Panels(data) {
    renderDemoFiScore(data);
    const exp = data && data.expenses;
    if (exp && exp.rows && exp.rows.length) {
      const mortSum = document.getElementById("demo-mort-summary");
      const ms = exp.mortgage_summary || {};
      if (mortSum) {
        mortSum.textContent = ms.balance > 0
          ? `Mortgage: ${demoFmtUsd(ms.balance)} at ${ms.rate_pct}% (${ms.term_years}yr fixed) → $${Number(ms.monthly_payment || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}/mo (fixed nominal, never inflated) · Payoff ${ms.payoff_year} · Total interest ${demoFmtUsd(ms.total_interest)}.`
          : "";
      }
      const expBody = document.getElementById("demo-exp-body");
      if (expBody) {
        expBody.innerHTML = exp.rows
          .map((r) => {
            const style = r.is_65 ? ' style="background:var(--warn-bg);color:var(--warn-text);font-weight:700"' : "";
            const grossVal = r.gross_total != null ? r.gross_total : ((r.buckets_total || 0) + (r.tax || 0));
            return `<tr${style}><td>${r.year}</td><td class="num">${r.is_65 ? `${r.age} ★` : r.age}</td><td class="num">${demoFmtUsd(r.living)}</td><td class="num">${r.travel ? demoFmtUsd(r.travel) : "$0"}</td><td class="num">${r.education ? demoFmtUsd(r.education) : "—"}</td><td class="num">${r.medical ? demoFmtUsd(r.medical) : "$0"}</td><td class="num">${demoFmtUsd(r.property_tax)}</td><td class="num">${r.mortgage ? demoFmtUsd(r.mortgage) : "—"}</td><td class="num">${r.other_income ? `−${demoFmtUsd(r.other_income)}` : "—"}</td><td class="num">${demoFmtUsd(r.tax)}</td><td class="num">${demoFmtUsd(grossVal)}</td><td class="num"><strong>${demoFmtUsd(r.net_total)}</strong></td></tr>`;
          })
          .join("");
      }
      const expChart = document.getElementById("demo-exp-chart");
      if (expChart) {
        const W = 680, H = 224, padL = 62, padR = 16, padT = 22, padB = 34;
        const plotW = W - padL - padR, plotH = H - padT - padB;
        const rawMax = Math.max(50000, ...exp.rows.map((r) => r.gross_total || ((r.buckets_total || 0) + (r.tax || 0)) || r.net_total || 0)) * 1.06;
        const axis = demoNiceAxis(rawMax, 3);
        const maxV = axis.max;
        const cs = getComputedStyle(document.documentElement);
        const cGrid = cs.getPropertyValue("--chart-grid").trim() || "#3a3a3a";
        const cLbl = cs.getPropertyValue("--text-muted").trim() || "#a6a6a6";
        const cols = { living: "#60a5fa", travel: "#38bdf8", education: "#f59e0b", medical: "#f87171", property_tax: "#34d399", mortgage: "#fb923c", tax: "#a78bfa" };
        const step = plotW / exp.rows.length;
        const bw = Math.max(4, step * 0.72);
        const parts = [`<div class="chart-legend" style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px;margin-bottom:6px"><span style="color:${cols.living}">■ Living</span><span style="color:${cols.travel}">■ Travel</span><span style="color:${cols.education}">■ Education</span><span style="color:${cols.medical}">■ Medical</span><span style="color:${cols.property_tax}">■ Property tax</span><span style="color:${cols.mortgage}">■ Mortgage</span><span style="color:${cols.tax}">■ Tax</span></div>`];
        parts.push(`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block" role="img" aria-label="Expense projection stacked bar chart">`);
        axis.ticks.forEach((v) => {
          const y = padT + plotH * (1 - v / maxV);
          parts.push(`<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="${cGrid}"/>`);
          parts.push(`<text x="${padL - 6}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="${cLbl}">${demoFmtCompact(v)}</text>`);
        });
        exp.rows.forEach((r, idx) => {
          const x = padL + idx * step + (step - bw) / 2;
          let curY = padT + plotH;
          const tip = esc(
            `${r.year} (Age ${r.age}) · Net draw ${demoFmtUsd(r.net_total)} (Living ${demoFmtUsd(r.living)}${r.travel ? `, Travel ${demoFmtUsd(r.travel)}` : ""}${r.education ? `, Edu ${demoFmtUsd(r.education)}` : ""}${r.medical ? `, Med ${demoFmtUsd(r.medical)}` : ""}, Prop ${demoFmtUsd(r.property_tax)}${r.mortgage ? `, Mortgage ${demoFmtUsd(r.mortgage)}` : ""}, Tax ${demoFmtUsd(r.tax)}${r.other_income ? `, −Income ${demoFmtUsd(r.other_income)}` : ""})`
          );
          ["living", "travel", "education", "medical", "property_tax", "mortgage", "tax"].forEach((k) => {
            const h = plotH * (Math.max(0, r[k] || 0) / maxV);
            if (h > 0.3) {
              curY -= h;
              parts.push(`<rect class="chart-hit" x="${x.toFixed(1)}" y="${curY.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="${cols[k]}" data-tip="${tip}"><title>${tip}</title></rect>`);
            }
          });
          parts.push(`<rect class="chart-hit" x="${(padL + idx * step).toFixed(1)}" y="${padT}" width="${step.toFixed(1)}" height="${plotH}" fill="transparent" data-tip="${tip}"><title>${tip}</title></rect>`);
          if (r.is_65) {
            parts.push(`<line x1="${(x + bw / 2).toFixed(1)}" y1="${padT}" x2="${(x + bw / 2).toFixed(1)}" y2="${padT + plotH}" stroke="${cLbl}" stroke-dasharray="3 3" opacity="0.55"/>`);
            parts.push(`<text x="${(x + bw / 2).toFixed(1)}" y="${padT - 6}" text-anchor="middle" font-size="10" font-weight="700" fill="${cLbl}">Age 65</text>`);
          }
        });
        parts.push(`<text x="${padL}" y="${H - 8}" font-size="11" fill="${cLbl}">Age ${exp.rows[0].age} (${exp.rows[0].year})</text>`);
        parts.push(`<text x="${W - padR}" y="${H - 8}" text-anchor="end" font-size="11" fill="${cLbl}">Age ${exp.rows[exp.rows.length - 1].age} (${exp.rows[exp.rows.length - 1].year})</text>`);
        parts.push("</svg>");
        expChart.innerHTML = parts.join("");
        bindDemoChartTooltips(expChart);
      }
    }

    const cap = data && data.capacity;
    if (cap && cap.rows && cap.rows.length) {
      const strcEl = document.getElementById("demo-strc-note");
      if (strcEl) {
        const cashIdle = cap.growth_pct && cap.growth_pct.cash != null ? cap.growth_pct.cash : 0;
        const fetchedNote = cap.strc_fetched_yield_pct != null
          ? ` · Fetched trailing yield: ${cap.strc_fetched_yield_pct}% (Dividends)`
          : "";
        strcEl.textContent =
          `Effective Cash bucket growth: ${cap.effective_cash_growth_pct}%/yr (${cap.strc_share_pct}% STRC at ${cap.strc_yield_pct}% ROC Assumption + idle cash at ${cashIdle}%${fetchedNote}).`;
      }
      const verd = document.getElementById("demo-cap-verdict");
      if (verd) {
        const hAge = cap.end_age || cap.horizon_age || (exp && exp.end_age) || 75;
        const liqNom = cap.liquid_at_horizon_nominal != null ? cap.liquid_at_horizon_nominal : cap.liquid_at_80_nominal;
        const liqReal = cap.liquid_at_horizon_real != null ? cap.liquid_at_horizon_real : cap.liquid_at_80_real;
        const nwNom = cap.net_worth_at_horizon_nominal != null ? cap.net_worth_at_horizon_nominal : cap.net_worth_at_80_nominal;
        verd.innerHTML =
          `<strong>Liquid at ${hAge}: ${demoFmtUsd(liqNom)} nominal = ${demoFmtUsd(liqReal)} in today's dollars</strong> ` +
          `(blended liquid growth ${cap.blended_liquid_growth_pct}%/yr · home grows to ${demoFmtUsd(nwNom - liqNom)}, never drawn)` +
          (cap.depleted_age != null ? ` · Depleted at age ${cap.depleted_age}` : "");
      }
      const capBody = document.getElementById("demo-cap-body");
      if (capBody) {
        capBody.innerHTML = cap.rows
          .map((r) => {
            const style = r.is_65 ? ' style="background:var(--warn-bg);color:var(--warn-text);font-weight:700"' : "";
            const netDraw = r.net_draw != null ? r.net_draw : Math.max(0, (r.expenses_incl_tax || 0) - (r.other_income || 0));
            return `<tr${style}><td>${r.year}</td><td class="num">${r.is_65 ? `${r.age} ★` : r.age}</td><td class="num">${demoFmtUsd(r.expenses_incl_tax)}</td><td class="num"><strong>${demoFmtUsd(netDraw)}</strong></td><td class="num">${demoFmtUsd(r.from_taxable)}</td><td class="num">${demoFmtUsd(r.from_ira)}</td><td class="num">${r.rmd != null ? demoFmtUsd(r.rmd) : "—"}</td><td class="num"><strong>${demoFmtUsd(r.liquid)}</strong></td><td class="num">${demoFmtUsd(r.home)}</td><td class="num">${demoFmtUsd(r.net_worth)}</td></tr>`;
          })
          .join("");
      }
      const capChart = document.getElementById("demo-cap-chart");
      if (capChart) {
        const W = 680, H = 224, padL = 62, padR = 18, padT = 22, padB = 34;
        const plotW = W - padL - padR, plotH = H - padT - padB;
        const n = cap.rows.length;
        const rawMax = Math.max(100000, ...cap.rows.map((r) => r.net_worth || 0)) * 1.06;
        const axis = demoNiceAxis(rawMax, 3);
        const maxV = axis.max;
        const cs = getComputedStyle(document.documentElement);
        const cAct = cs.getPropertyValue("--series-actual").trim() || "#4a9eff";
        const cNw = cs.getPropertyValue("--ok-text").trim() || "#4ade80";
        const cGrid = cs.getPropertyValue("--chart-grid").trim() || "#3a3a3a";
        const cLbl = cs.getPropertyValue("--text-muted").trim() || "#a6a6a6";
        const sx = (i) => padL + (n <= 1 ? 0 : (plotW * i) / (n - 1));
        const sy = (v) => padT + plotH * (1 - Math.max(0, v) / maxV);
        const liqPts = cap.rows.map((r, i) => `${sx(i).toFixed(1)},${sy(r.liquid).toFixed(1)}`).join(" ");
        const nwPts = cap.rows.map((r, i) => `${sx(i).toFixed(1)},${sy(r.net_worth).toFixed(1)}`).join(" ");
        const parts = [`<div class="chart-legend" style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px;margin-bottom:6px"><span style="color:${cAct}">━ Liquid</span><span style="color:${cNw}">┄ Net worth (Liquid + Home − Mortgage)</span></div>`];
        parts.push(`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block" role="img" aria-label="Capacity projection chart">`);
        axis.ticks.forEach((v) => {
          const y = sy(v);
          parts.push(`<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="${cGrid}"/>`);
          parts.push(`<text x="${padL - 6}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="${cLbl}">${demoFmtCompact(v)}</text>`);
        });
        parts.push(`<polyline fill="none" stroke="${cNw}" stroke-width="2" stroke-dasharray="6 4" points="${nwPts}"/>`);
        parts.push(`<polyline fill="none" stroke="${cAct}" stroke-width="2.6" points="${liqPts}"/>`);
        const sliceW = n > 1 ? plotW / (n - 1) : plotW;
        cap.rows.forEach((r, i) => {
          const hx = sx(i);
          if (r.is_65) {
            parts.push(`<line x1="${hx.toFixed(1)}" y1="${padT}" x2="${hx.toFixed(1)}" y2="${padT + plotH}" stroke="${cLbl}" stroke-dasharray="3 3" opacity="0.55"/>`);
            parts.push(`<text x="${hx.toFixed(1)}" y="${padT - 6}" text-anchor="middle" font-size="10" font-weight="700" fill="${cLbl}">Age 65</text>`);
          }
          if (cap.depleted_age != null && r.age === cap.depleted_age) {
            const cWarn = cs.getPropertyValue("--neg").trim() || "#f87171";
            parts.push(`<line x1="${hx.toFixed(1)}" y1="${padT}" x2="${hx.toFixed(1)}" y2="${padT + plotH}" stroke="${cWarn}" stroke-dasharray="4 3" opacity="0.85"/>`);
            parts.push(`<text x="${Math.min(W - padR - 46, Math.max(padL + 46, hx)).toFixed(1)}" y="${(padT + 14).toFixed(1)}" text-anchor="middle" font-size="10" font-weight="700" fill="${cWarn}">Liquid $0 (Age ${r.age})</text>`);
          }
          const draw = (r.from_taxable || 0) + (r.from_ira || 0);
          const tip = esc(`${r.year} (Age ${r.age}) · EOY Liquid ${demoFmtCompact(r.liquid)} · EOY Home ${demoFmtCompact(r.home)}${r.mortgage_balance ? ` · Mortgage ${demoFmtCompact(r.mortgage_balance)}` : ""} · EOY Net worth ${demoFmtCompact(r.net_worth)} · Draw ${demoFmtUsd(draw)}`);
          parts.push(`<rect class="chart-hit" x="${Math.max(padL, hx - sliceW / 2).toFixed(1)}" y="${padT}" width="${Math.max(8, sliceW).toFixed(1)}" height="${plotH}" fill="transparent" data-tip="${tip}"><title>${tip}</title></rect>`);
        });
        parts.push(`<text x="${padL}" y="${H - 8}" font-size="11" fill="${cLbl}">Age ${cap.rows[0].age} (${cap.rows[0].year})</text>`);
        parts.push(`<text x="${W - padR}" y="${H - 8}" text-anchor="end" font-size="11" fill="${cLbl}">Age ${cap.rows[n - 1].age} (${cap.rows[n - 1].year})</text>`);
        parts.push("</svg>");
        capChart.innerHTML = parts.join("");
        bindDemoChartTooltips(capChart);
      }
      renderDemoMonteCarlo(data);
    }
    const expAssump = document.getElementById("demo-exp-assumptions");
    if (expAssump && data.assumptions_note) expAssump.textContent = data.assumptions_note;
    const capAssump = document.getElementById("demo-cap-assumptions");
    if (capAssump && data.assumptions_note) capAssump.textContent = data.assumptions_note;
  }

  let activePersona = (currentData && currentData.persona && currentData.persona.id) || "43";

  function syncPersonaUi(data) {
    const p = (data && data.persona) || null;
    if (!p || !p.id) return;
    activePersona = String(p.id);
    const av = document.getElementById("ov-persona-avatar");
    if (av && p.avatar_svg) av.innerHTML = p.avatar_svg;
    const capEnd = (data.capacity && data.capacity.end_age) || 75;
    const tag = document.getElementById("ov-persona-tag");
    if (tag) {
      tag.textContent = `${p.name} (age ${p.age}) · ${p.stage} · horizon age ${capEnd}`;
    }
    document.querySelectorAll("#persona-switcher .persona-card").forEach((btn) => {
      const isAct = btn.dataset.persona === activePersona;
      btn.classList.toggle("active", isAct);
      btn.setAttribute("aria-pressed", isAct ? "true" : "false");
    });
    const csvLink = document.getElementById("btn-download-sample-csv");
    if (csvLink) csvLink.setAttribute("href", `/api/export.csv?persona=${encodeURIComponent(activePersona)}`);
    const setLink = document.getElementById("btn-download-sample-settings");
    if (setLink) setLink.setAttribute("href", `/api/export-settings.json?persona=${encodeURIComponent(activePersona)}`);
  }

  function renderAll(data) {
    currentData = data;
    editableLots = cloneLotsForRequest(data.lots || []);
    editableHome = Number(data.home_value || 0);
    currentPrices = { ...(data.prices || {}) };
    currentAsOf = { ...(data.price_as_of || {}) };
    syncPersonaUi(data);
    renderDemoV2Panels(data);

    // Header
    const hdrTnw = document.getElementById("hdr-tnw");
    if (hdrTnw) hdrTnw.textContent = data.net_worth_fmt || data.tnw_fmt;
    const hdrSub = document.getElementById("hdr-sub");
    if (hdrSub) {
      const p = data.persona || { name: "Sample Persona", age: 43, subtitle: "" };
      const fam = (data.settings_v2 && data.settings_v2.profile && data.settings_v2.profile.family_size) || 2;
      const horizon = (data.capacity && data.capacity.end_age) || 75;
      hdrSub.textContent =
        `Sample persona: ${p.name} (age ${p.age}, family of ${fam}, horizon age ${horizon}) · ` +
        `${p.subtitle ? p.subtitle + " · " : ""}` +
        `Sample snapshot ${data.snapshot_date} · ` +
        `Sandbox only (never executes trades or saves edits).`;
    }

    // Top 5 cards: Liquid, Home, Mortgage, Medi-Cal gains headroom, Drift YTD
    const cardsGrid = document.getElementById("cards-grid");
    if (cardsGrid) {
      const sp0 = data.spending || {};
      const dr0 = data.drift || {};
      const cards = [
        {
          title: "Liquid",
          value: data.liquid_fmt,
          detail: "spendable + IRA liquid holdings",
          neg: false,
        },
        {
          title: "Home",
          value: data.home_value_fmt,
          detail: data.home_address || "Sample property",
          neg: false,
        },
        {
          title: "Mortgage",
          value: data.mortgage_balance_fmt || "$0",
          detail: `netted from Net worth (Home equity ${data.home_equity_fmt || data.home_value_fmt})`,
          neg: false,
        },
        {
          title: "Medi-Cal gains headroom",
          value: sp0.headroom_fmt || "—",
          detail: `of the ${sp0.cap_fmt || "—"} annual gains cap (dividends subtracted)`,
          neg: !!sp0.headroom_neg,
        },
        {
          title: "Drift YTD",
          value: demoFmtSignedDrift(dr0.drift_pp_fmt),
          detail: `actual ${dr0.actual_ytd_fmt || "—"} vs STANDARD ${dr0.standard_ytd_fmt || "—"} (+ ahead, − behind)`,
          neg: !!dr0.drift_pp_neg,
        },
      ];
      cardsGrid.innerHTML = cards
        .map(
          (c) =>
            `<div class="card">` +
            `<div class="card-title">${esc(c.title)}</div>` +
            `<div class="card-value${c.neg ? " neg" : ""}">${esc(c.value)}</div>` +
            `<div class="card-detail">${esc(c.detail)}</div>` +
            `</div>`
        )
        .join("");
    }

    // Allocation chart & tables (Liquid-only + Total portfolio with Home context)
    const allocHomeCtx = document.getElementById("alloc-home-context");
    if (allocHomeCtx && data.home_context) {
      allocHomeCtx.textContent = data.home_context.note || "";
    }
    const allocLiqBody = document.getElementById("alloc-liquid-tbody");
    if (allocLiqBody) {
      allocLiqBody.innerHTML = (data.liquid_allocation || [])
        .map((r) => {
          const isOver = typeof r.deviation_pp === "number" && r.deviation_pp > 0;
          const isUnder = typeof r.deviation_pp === "number" && r.deviation_pp < 0;
          const cls = isOver ? " neg" : isUnder ? " pos" : "";
          return (
            `<tr>` +
            `<td>${esc(r.bucket)}</td>` +
            `<td class="num">${esc(r.actual_fmt)}</td>` +
            `<td class="num">${esc(r.actual_pct_fmt)}</td>` +
            `<td class="num">${esc(r.target_pct_fmt)}</td>` +
            `<td class="num${cls}">${esc(r.deviation_pp_fmt)}</td>` +
            `</tr>`
          );
        })
        .join("");
    }
    const allocChart = document.getElementById("alloc-chart");
    if (allocChart) {
      allocChart.innerHTML = renderAllocationSvg(data.view3 || []);
      bindDemoChartTooltips(allocChart);
    }
    const allocBody = document.getElementById("alloc-tbody");
    if (allocBody) {
      allocBody.innerHTML = (data.view3 || [])
        .map((r) => {
          const isOver = typeof r.deviation_pp === "number" && r.deviation_pp > 0;
          const isUnder = typeof r.deviation_pp === "number" && r.deviation_pp < 0;
          const cls = isOver ? " neg" : isUnder ? " pos" : "";
          const ytdCls = r.ytd_neg ? " neg" : (r.ytd_dollar != null && r.ytd_dollar > 0 ? " pos" : "");
          return (
            `<tr>` +
            `<td>${esc(r.bucket)}</td>` +
            `<td class="num">${esc(r.actual_fmt)}</td>` +
            `<td class="num">${esc(r.actual_pct_fmt)}</td>` +
            `<td class="num">${esc(r.target_pct_fmt)}</td>` +
            `<td class="num">${esc(r.target_dollar_fmt)}</td>` +
            `<td class="num${cls}">${esc(r.deviation_pp_fmt)}</td>` +
            `<td class="num${cls}">${esc(r.rebalance_fmt)}</td>` +
            `<td class="num${ytdCls}">${esc(r.ytd_dollar_fmt || "—")}</td>` +
            `<td class="num${ytdCls}">${esc(r.ytd_pct_fmt || "—")}</td>` +
            `</tr>`
          );
        })
        .join("");
    }
    const allocFoot = document.getElementById("alloc-tfoot");
    if (allocFoot) {
      allocFoot.innerHTML =
        `<tr><td>TOTAL</td><td class="num">${esc(data.tnw_fmt)}</td>` +
        `<td class="num">100.0%</td><td class="num">100.0%</td>` +
        `<td class="num">${esc(data.tnw_fmt)}</td><td class="num">-</td><td class="num">-</td>` +
        `<td class="num">-</td><td class="num">-</td></tr>`;
    }

    // Drift chart & summary
    const driftChart = document.getElementById("drift-chart");
    if (driftChart) {
      driftChart.innerHTML = renderDriftSvg(data.drift_series || [], data.drift_chart);
      layoutDemoDriftGapLabels(driftChart);
      bindDemoChartTooltips(driftChart);
    }
    const driftNote = document.getElementById("drift-note");
    if (driftNote && data.drift) {
      driftNote.textContent =
        `Baseline from the first row of the bundled ${data.snapshot_year} drift log ` +
        `(${data.drift.baseline_date}). Today's point updates live from your edits.`;
    }
    const driftKv = document.getElementById("drift-kv");
    if (driftKv && data.drift) {
      const d = data.drift;
      const items = [
        ["Year-start baseline", d.baseline_total_fmt, false],
        ["Current actual total", d.today_total_fmt, false],
        ["Current STANDARD total", d.standard_total_fmt, false],
        ["Actual / STANDARD YTD", `${d.actual_ytd_fmt} / ${d.standard_ytd_fmt}`, false],
        ["Drift (pp / $)", `${demoFmtSignedDrift(d.drift_pp_fmt)} · ${d.drift_dollar_fmt}`, d.drift_pp_neg],
      ];
      driftKv.innerHTML = items
        .map(
          ([k, v, neg]) =>
            `<div class="kv-inline-item"><span>${esc(k)}</span><span${neg ? ' class="neg"' : ""}>${esc(v)}</span></div>`
        )
        .join("");
    }

    // MAGI (below Drift) — dividends explicitly subtracted from ceiling
    const sp = data.spending || {};
    const magiFormula = document.getElementById("magi-formula-line");
    if (magiFormula) magiFormula.textContent = sp.cap_formula || "";
    const gainsKv = document.getElementById("gains-kv");
    if (gainsKv) {
      const cashDeriv = sp.real_cash_fmt && sp.headroom_fmt
        ? `${sp.realizable_fmt} (= True cash ${sp.real_cash_fmt} + remaining cap ${sp.headroom_fmt})`
        : sp.realizable_fmt;
      const agiOver = typeof sp.agi_total === "number" && typeof sp.agi_threshold === "number" && sp.agi_threshold > 0 && sp.agi_total > sp.agi_threshold;
      const agiTxt = `${sp.agi_total_fmt || "—"} / ${sp.agi_threshold_fmt || "—"}${agiOver ? " — above guardrail (IRMAA / tax planning)" : ""}`;
      gainsKv.innerHTML =
        `<dt>Medi-Cal gains headroom</dt><dd class="${sp.headroom_neg ? "neg" : ""}">${esc(sp.headroom_fmt)}</dd>` +
        `<dt>Annual gains cap (Medi-Cal)</dt><dd>${esc(sp.cap_fmt)}</dd>` +
        `<dt>MAGI-countable dividends subtracted (ROC excluded)</dt><dd>${esc(sp.magi_dividends_fmt || "$0")}</dd>` +
        `<dt>Realized gains (${esc(data.snapshot_year)} YTD)</dt><dd>${esc(sp.realized_fmt)}</dd>` +
        `<dt>Cash + remaining gains cap</dt><dd>${esc(cashDeriv)}</dd>` +
        `<dt>MAGI vs ceiling</dt><dd>${esc(sp.magi_fmt)} / ${esc(sp.ceiling_fmt)}</dd>` +
        `<dt>After-65 AGI vs threshold (IRMAA / tax guardrail, not tax-free)</dt><dd class="${agiOver ? "neg" : ""}">${esc(agiTxt)}</dd>`;
    }
    const magiLine = document.getElementById("magi-line");
    if (magiLine) {
      const st = String(sp.magi_status || "unknown");
      const badgeCls = st === "within" ? "ok-badge" : st === "over" ? "neg-badge" : "muted";
      magiLine.innerHTML =
        `MAGI status: <span class="${badgeCls}">${esc(st.toUpperCase())}</span> &mdash; ` +
        `Medi-Cal is opportunistic and never constrains living.`;
    }

    // Liquidity (bank -> accounts -> lots/cash, persisted)
    const liq = data.liquidity || {};
    const liqHdr = document.getElementById("liq-unlock-hdr");
    if (liqHdr) liqHdr.innerHTML = `Unlocks at 59&frac12; (${esc(liq.unlock_59_half)})`;
    const DEMO_LIQ_KEY = "demo_liq_expand_v1";
    const loadDemoLiqState = () => {
      try {
        const parsed = JSON.parse(window.localStorage.getItem(DEMO_LIQ_KEY) || "{}");
        return {
          banks: parsed && typeof parsed.banks === "object" ? parsed.banks : {},
          accounts: parsed && typeof parsed.accounts === "object" ? parsed.accounts : {},
        };
      } catch (_e) {
        return { banks: {}, accounts: {} };
      }
    };
    const saveDemoLiqState = (st) => {
      try { window.localStorage.setItem(DEMO_LIQ_KEY, JSON.stringify(st)); } catch (_e) {}
    };
    const renderDemoLiqTable = () => {
      const liqBody = document.getElementById("liq-tbody");
      if (!liqBody) return;
      const st = loadDemoLiqState();
      const rows = [];
      (liq.banks || []).forEach((b) => {
        const bExp = st.banks[b.display] !== false; // default expanded for banks in demo
        const bArrow = bExp ? "▾ " : "▸ ";
        rows.push(
          `<tr class="bank-row"><td><button type="button" class="btn btn-sm btn-ghost demo-bank-toggle" data-bank="${esc(b.display)}" style="padding:2px 4px;font-weight:700">${bArrow}${esc(b.display)}</button></td>` +
            `<td class="num">${esc(b.under65_fmt)}</td>` +
            `<td class="num">${esc(b.over65_fmt)}</td>` +
            `<td class="num">${esc(b.total_fmt)}</td></tr>`
        );
        if (bExp) {
          (b.accounts || []).forEach((a) => {
            const aKey = `${b.display}::${a.account}`;
            const lots = a.lots || [];
            const aExp = !!st.accounts[aKey];
            const aArrow = lots.length ? (aExp ? "▾ " : "▸ ") : "";
            rows.push(
              `<tr class="acct-row"><td style="padding-left:18px">${lots.length ? `<button type="button" class="btn btn-sm btn-ghost demo-acct-toggle" data-acct-key="${esc(aKey)}" style="padding:2px 4px">${aArrow}${esc(a.account)}</button>` : esc(a.account)}</td>` +
                `<td class="num">${esc(a.under_fmt)}</td>` +
                `<td class="num">${esc(a.over_fmt)}</td>` +
                `<td class="num">${esc(a.total_fmt)}</td></tr>`
            );
            if (aExp && lots.length) {
              lots.forEach((lot) => {
                const qtyTxt = lot.is_cash
                  ? "Cash balance"
                  : `${Number(lot.shares || 0).toLocaleString("en-US", { maximumFractionDigits: 4 })} sh @ ${lot.price_fmt}`;
                rows.push(
                  `<tr class="lot-sub-row" data-acct-key="${esc(aKey)}" style="font-size:12px;color:var(--text-muted)"><td style="padding-left:34px">${esc(lot.label)}</td>` +
                    `<td colspan="2">${esc(qtyTxt)}</td>` +
                    `<td class="num">${esc(lot.value_fmt)}</td></tr>`
                );
              });
            }
          });
        }
      });
      liqBody.innerHTML = rows.join("");
      liqBody.querySelectorAll(".demo-bank-toggle").forEach((btn) => {
        btn.addEventListener("click", () => {
          const cur = loadDemoLiqState();
          const k = btn.getAttribute("data-bank");
          cur.banks[k] = cur.banks[k] === false ? true : false;
          saveDemoLiqState(cur);
          renderDemoLiqTable();
        });
      });
      liqBody.querySelectorAll(".demo-acct-toggle").forEach((btn) => {
        btn.addEventListener("click", () => {
          const cur = loadDemoLiqState();
          const k = btn.getAttribute("data-acct-key");
          cur.accounts[k] = !cur.accounts[k];
          saveDemoLiqState(cur);
          renderDemoLiqTable();
        });
      });
    };
    renderDemoLiqTable();
    const btnDemoExp = document.getElementById("btn-demo-liq-expand");
    if (btnDemoExp && !btnDemoExp._bound) {
      btnDemoExp._bound = true;
      btnDemoExp.addEventListener("click", () => {
        const cur = { banks: {}, accounts: {} };
        ((currentData && currentData.liquidity && currentData.liquidity.banks) || []).forEach((b) => {
          cur.banks[b.display] = true;
          (b.accounts || []).forEach((a) => { cur.accounts[`${b.display}::${a.account}`] = true; });
        });
        saveDemoLiqState(cur);
        renderDemoLiqTable();
      });
    }
    const btnDemoCol = document.getElementById("btn-demo-liq-collapse");
    if (btnDemoCol && !btnDemoCol._bound) {
      btnDemoCol._bound = true;
      btnDemoCol.addEventListener("click", () => {
        const cur = { banks: {}, accounts: {} };
        ((currentData && currentData.liquidity && currentData.liquidity.banks) || []).forEach((b) => {
          cur.banks[b.display] = false;
        });
        saveDemoLiqState(cur);
        renderDemoLiqTable();
      });
    }
    const liqFoot = document.getElementById("liq-tfoot");
    if (liqFoot) {
      liqFoot.innerHTML =
        `<tr><td>TOTAL LIQUID</td><td class="num">${esc(liq.total_under_fmt)}</td>` +
        `<td class="num">${esc(liq.total_over_fmt)}</td>` +
        `<td class="num">${esc(liq.total_liquid_fmt)}</td></tr>`;
    }
    const liqFootNote = document.getElementById("liq-foot");
    if (liqFootNote) {
      liqFootNote.textContent =
        `Liquid ${data.liquid_fmt} + Home ${data.home_value_fmt} − Mortgage ${data.mortgage_balance_fmt || "$0"} = Net worth ${data.net_worth_fmt || data.tnw_fmt}. ` +
        `Available-now pool covers ${liq.years_covered}` +
        (liq.denominator_fmt ? ` (at ${liq.denominator_fmt}/yr ${liq.denominator_label || "next-year Net Draw"} — same denominator as FISCO Liquidity).` : ".");
    }

    // Dividends panel (taxable accounts only)
    const dv = data.dividends || {};
    const divSum = document.getElementById("demo-div-summary");
    if (divSum) {
      divSum.textContent = `Annual ${dv.annual_total_fmt || "$0"} · MAGI-countable ${dv.magi_countable_total_fmt || "$0"} (ROC excluded)`;
    }
    const divCards = document.getElementById("demo-div-cards");
    if (divCards) {
      divCards.innerHTML = [
        `<div class="card"><div class="card-title">Annual distributions</div><div class="card-value">${esc(dv.annual_total_fmt || "$0")}</div><div class="card-detail">Taxable accounts only</div></div>`,
        `<div class="card"><div class="card-title">MAGI-countable</div><div class="card-value">${esc(dv.magi_countable_total_fmt || "$0")}</div><div class="card-detail">Qualified + Ordinary (ROC excluded)</div></div>`,
        `<div class="card"><div class="card-title">Qualified</div><div class="card-value">${esc(dv.qualified_total_fmt || "$0")}</div><div class="card-detail">LTCG rates</div></div>`,
        `<div class="card"><div class="card-title">Ordinary</div><div class="card-value">${esc(dv.ordinary_total_fmt || "$0")}</div><div class="card-detail">Ordinary income</div></div>`,
        `<div class="card"><div class="card-title">Return of capital (ROC)</div><div class="card-value">${esc(dv.roc_total_fmt || "$0")}</div><div class="card-detail">Excluded from MAGI</div></div>`,
      ].join("");
    }
    const divBody = document.getElementById("demo-div-body");
    const divFoot = document.getElementById("demo-div-foot");
    if (divBody) {
      const drows = dv.rows || [];
      divBody.innerHTML = drows.length
        ? drows.map((r) => {
            const shTxt = Number(r.shares || 0).toLocaleString("en-US", { maximumFractionDigits: 4 });
            const charLbl = r.character === "ROC" ? "Return of capital (ROC)" : r.character;
            return `<tr><td><strong>${esc(r.ticker)}</strong></td><td>${esc(r.account)}</td><td class="num">${esc(shTxt)}</td><td class="num">${esc(r.price_fmt)}</td><td class="num">${esc(r.yield_fmt)}</td><td class="num"><strong>${esc(r.annual_income_fmt)}</strong></td><td>${esc(charLbl)}</td></tr>`;
          }).join("")
        : '<tr><td colspan="7" class="muted">No taxable holdings.</td></tr>';
    }
    if (divFoot && (dv.rows || []).length) {
      divFoot.innerHTML =
        `<tr><td colspan="5">Total · Qualified ${esc(dv.qualified_total_fmt)} · Ordinary ${esc(dv.ordinary_total_fmt)} · ROC ${esc(dv.roc_total_fmt)} · <strong>MAGI-countable ${esc(dv.magi_countable_total_fmt)}</strong> (ROC excluded)</td>` +
        `<td class="num"><strong>${esc(dv.annual_total_fmt)}</strong></td><td></td></tr>`;
    }

    // Home input
    const homeInput = document.getElementById("input-home-value");
    if (homeInput && document.activeElement !== homeInput) {
      homeInput.value = String(Math.round(editableHome));
    }

    // Holdings table
    const hBody = document.getElementById("holdings-tbody");
    if (hBody) {
      hBody.innerHTML = (data.lots || [])
        .map((lot) => {
          const closed = lot.status !== "Open";
          const qtyCell = closed
            ? `<span class="muted">${esc(lot.shares)} (closed ${esc(lot.sold_date)})</span>`
            : `<input type="text" inputmode="decimal" class="qty-input" data-index="${lot.index}" ` +
              `value="${esc(lot.shares)}" aria-label="Shares for ${esc(lot.asset)} in ${esc(lot.account)}">`;
          const delBtn = closed
            ? `<span class="muted small-text">realized</span>`
            : `<button type="button" class="btn btn-sm btn-danger btn-del-lot" data-index="${lot.index}">Delete</button>`;
          return (
            `<tr class="${closed ? "closed-row" : ""}">` +
            `<td class="cell-asset" data-label="Ticker"><strong>${esc(lot.asset)}</strong></td>` +
            `<td class="cell-account" data-label="Account">${esc(lot.account)}</td>` +
            `<td class="cell-type muted" data-label="Type">${esc(lot.account_type)}</td>` +
            `<td class="cell-qty num" data-label="Shares / Amt ($)">${qtyCell}</td>` +
            `<td class="cell-price num" data-label="Price">${esc(lot.price_fmt)}</td>` +
            `<td class="cell-asof muted small-text" data-label="As of">${esc(lot.price_as_of)}</td>` +
            `<td class="cell-value num" data-label="Value $">${esc(lot.value_fmt)}</td>` +
            `<td class="cell-action num" data-label="Action">${delBtn}</td>` +
            `</tr>`
          );
        })
        .join("");

      hBody.querySelectorAll(".qty-input").forEach((inp) => {
        inp.addEventListener("change", () => {
          const idx = Number(inp.dataset.index);
          const raw = inp.value.trim().replace(/,/g, "");
          const num = Number(raw);
          if (raw === "" || !Number.isFinite(num) || num < 0) {
            pushStatus(
              `Invalid quantity ${JSON.stringify(inp.value)} — enter a non-negative number. Last good figures kept.`,
              "error"
            );
            inp.value = String(editableLots[idx].shares);
            return;
          }
          const nextLots = editableLots.map((l, i) =>
            i === idx ? { ...l, shares: num } : l
          );
          recompute(nextLots, editableHome, currentPrices, currentAsOf).then((ok) => {
            if (ok) {
              completeQuest("q-qty");
              checkAllocationBreak(currentData);
            }
          });
        });
      });

      hBody.querySelectorAll(".btn-del-lot").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.dataset.index);
          const target = editableLots[idx];
          const nextLots = editableLots.filter((_, i) => i !== idx);
          recompute(nextLots, editableHome, currentPrices, currentAsOf).then((ok) => {
            if (ok && target) {
              pushStatus(
                `Removed ${target.asset} (${target.account}) from this browser session.`,
                "info"
              );
              completeQuest("q-qty");
              checkAllocationBreak(currentData);
            }
          });
        });
      });
    }
  }

  async function recompute(lots, homeValue, prices, priceAsOf) {
    try {
      const resp = await fetch("/api/compute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          persona: activePersona,
          lots,
          home_value: homeValue,
          prices,
          price_as_of: priceAsOf,
        }),
      });
      const body = await resp.json();
      if (!resp.ok) {
        pushStatus(body.error || "Could not recompute portfolio.", "error");
        return false;
      }
      renderAll(body);
      return true;
    } catch (err) {
      pushStatus(
        `Network error calling /api/compute (${err}). Last good figures kept.`,
        "error"
      );
      return false;
    }
  }

  function applyHomeInput() {
    const inp = document.getElementById("input-home-value");
    if (!inp) return;
    const raw = inp.value.trim().replace(/[$,]/g, "");
    const num = Number(raw);
    if (raw === "" || !Number.isFinite(num) || num < 0) {
      pushStatus(
        `Invalid home value ${JSON.stringify(inp.value)} — enter a non-negative number. Last good figures kept.`,
        "error"
      );
      inp.value = String(Math.round(editableHome));
      return;
    }
    const changed = Math.abs(num - editableHome) > 0.005;
    recompute(editableLots, num, currentPrices, currentAsOf).then((ok) => {
      if (ok && changed) {
        completeQuest("q-home");
        checkAllocationBreak(currentData);
      }
    });
  }

  // Wire controls
  const toggleStd = document.getElementById("toggle-standard");
  if (toggleStd) {
    toggleStd.addEventListener("change", () => {
      showStandard = toggleStd.checked;
      const driftChart = document.getElementById("drift-chart");
      if (driftChart) {
        driftChart.innerHTML = renderDriftSvg(currentData.drift_series || [], currentData.drift_chart);
        layoutDemoDriftGapLabels(driftChart);
        bindDemoChartTooltips(driftChart);
      }
      completeQuest("q-drift");
    });
  }

  const btnApplyHome = document.getElementById("btn-apply-home");
  if (btnApplyHome) btnApplyHome.addEventListener("click", applyHomeInput);
  const inputHome = document.getElementById("input-home-value");
  if (inputHome) {
    inputHome.addEventListener("keydown", (e) => {
      if (e.key === "Enter") applyHomeInput();
    });
  }

  const btnAdd = document.getElementById("btn-add-holding");
  if (btnAdd) {
    btnAdd.addEventListener("click", () => {
      const tInp = document.getElementById("add-ticker");
      const sInp = document.getElementById("add-shares");
      const aSel = document.getElementById("add-account");
      const ticker = (tInp.value || "").trim().toUpperCase();
      const rawShares = (sInp.value || "").trim().replace(/,/g, "");
      const shares = Number(rawShares);
      if (!ticker) {
        pushStatus("Enter a ticker symbol (e.g. VTI or CASH_USD).", "error");
        return;
      }
      if (rawShares === "" || !Number.isFinite(shares) || shares < 0) {
        pushStatus("Enter a valid non-negative share count or dollar amount.", "error");
        return;
      }
      const acctName = aSel.value;
      const acct = (currentData.accounts || []).find((a) => a.account === acctName) || {
        bank: "Sample Bank",
        account: acctName,
        account_type: ticker === "CASH_USD" ? "Cash" : "Taxable",
      };
      const nextLots = [
        ...editableLots,
        {
          bank: acct.bank,
          account: acct.account,
          account_type: acct.account_type,
          asset: ticker,
          shares,
          cost: ticker === "CASH_USD" ? 1.0 : null,
          acquired: "",
          sold_date: "",
          sale_price: null,
        },
      ];
      recompute(nextLots, editableHome, currentPrices, currentAsOf).then((ok) => {
        if (ok) {
          tInp.value = "";
          sInp.value = "";
          const unpriced =
            ticker !== "CASH_USD" && currentPrices[ticker] == null;
          pushStatus(
            unpriced
              ? `Added ${shares} ${ticker} to ${acct.account}. No bundled price for ${ticker} — value displays as -- (live quotes are restricted to the bundled sample tickers).`
              : `Added ${shares} ${ticker} to ${acct.account} (browser session only).`,
            "info"
          );
          completeQuest("q-qty");
          checkAllocationBreak(currentData);
        }
      });
    });
  }

  const btnRefresh = document.getElementById("btn-refresh");
  if (btnRefresh) {
    btnRefresh.addEventListener("click", async () => {
      btnRefresh.disabled = true;
      btnRefresh.textContent = "Refreshing...";
      try {
        const tickers = [...new Set(editableLots.map((l) => l.asset))];
        const resp = await fetch("/api/refresh-quotes", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            tickers,
            prices: currentPrices,
            price_as_of: currentAsOf,
          }),
        });
        const body = await resp.json();
        if (resp.status === 429) {
          pushStatus(body.error || "Rate limit reached.", "warn");
          return;
        }
        if (!resp.ok) {
          pushStatus(body.error || "Quote refresh failed. Last prices kept.", "error");
          return;
        }
        const kind =
          body.status === "ok"
            ? "ok"
            : body.status === "cached"
              ? "info"
              : body.status === "partial"
                ? "warn"
                : "error";
        if (body.prices) {
          await recompute(
            editableLots,
            editableHome,
            body.prices,
            body.price_as_of || currentAsOf
          );
        }
        pushStatus(body.message || "Quote refresh complete.", kind);
        completeQuest("q-refresh");
        checkAllocationBreak(currentData);
      } catch (err) {
        pushStatus(
          `Quote refresh failed (${err}). Keeping last-known prices.`,
          "error"
        );
      } finally {
        btnRefresh.disabled = false;
        btnRefresh.textContent = "Refresh quotes";
      }
    });
  }

  const btnHomeEst = document.getElementById("btn-home-est");
  if (btnHomeEst) {
    btnHomeEst.addEventListener("click", async () => {
      btnHomeEst.disabled = true;
      try {
        const resp = await fetch("/api/home-estimate", { method: "POST" });
        const body = await resp.json();
        pushStatus(
          body.message || "Home estimate unavailable — edit Home value manually.",
          body.available ? "ok" : "warn"
        );
        completeQuest("q-home-est");
      } catch (err) {
        pushStatus(`Could not check home estimate (${err}).`, "error");
      } finally {
        btnHomeEst.disabled = false;
      }
    });
  }

  async function switchPersona(pid, updateUrl = true) {
    const clean = String(pid || "43");
    const buttons = document.querySelectorAll("#persona-switcher .persona-card");
    buttons.forEach((b) => { b.disabled = true; });
    try {
      const resp = await fetch(`/api/sample?persona=${encodeURIComponent(clean)}`);
      const body = await resp.json();
      if (!resp.ok) {
        pushStatus("Could not load persona sample data.", "error");
        return;
      }
      clearStatuses();
      renderAll(body);
      if (updateUrl && window.history && typeof window.history.replaceState === "function") {
        const url = new URL(window.location.href);
        url.searchParams.set("persona", clean);
        window.history.replaceState(null, "", url.toString());
      }
    } catch (err) {
      pushStatus(`Could not switch persona (${err}).`, "error");
    } finally {
      buttons.forEach((b) => { b.disabled = false; });
    }
  }

  document.querySelectorAll("#persona-switcher .persona-card").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pid = btn.dataset.persona;
      if (pid) switchPersona(pid, true);
    });
  });

  const btnReset = document.getElementById("btn-reset");
  if (btnReset) {
    btnReset.addEventListener("click", async () => {
      btnReset.disabled = true;
      try {
        const resp = await fetch(`/api/sample?persona=${encodeURIComponent(activePersona)}`);
        const body = await resp.json();
        if (!resp.ok) {
          pushStatus("Could not reset sample data.", "error");
          return;
        }
        clearStatuses();
        renderAll(body);
        const pname = (body.persona && body.persona.name) || "sample";
        pushStatus(`Restored the bundled ${pname} sample portfolio.`, "info");
        completeQuest("q-reset");
      } catch (err) {
        pushStatus(`Reset failed (${err}).`, "error");
      } finally {
        btnReset.disabled = false;
      }
    });
  }

  // ---------------- v3 Live Guide (client-side only, sessionStorage) ----------------

  const QUEST_IDS = [
    "q-qty",
    "q-break",
    "q-drift",
    "q-refresh",
    "q-home",
    "q-home-est",
    "q-reset",
  ];

  const QUEST_HINTS = {
    "q-qty":
      "Every figure is computed from holdings — edit one quantity and net worth, allocation, and spending move together.",
    "q-break":
      "Deviation is percentage points; rebalance dollars show what brings a heavy bucket back to the STANDARD target.",
    "q-drift":
      "Actual above standard means your holdings beat the plan; below means the plan was the better portfolio.",
    "q-refresh":
      "Every quote carries its as-of time; on a feed failure, last-known prices stay — nothing is fabricated.",
    "q-home":
      "The home is real wealth, but it does not pay grocery bills — the app never lets it hide inside the liquid total.",
    "q-home-est":
      "No public, no-key home estimate API exists here, so the app says so plainly instead of inventing a number.",
    "q-reset":
      "Edits live in your browser session only; nothing is stored on this server, so reset restores a clean sandbox.",
  };

  const STORE_QUESTS = "portfolio_demo_v3_quests";
  const STORE_HIDDEN = "portfolio_demo_v3_guide_hidden";
  const completedQuests = new Set();

  function loadQuestState() {
    let savedHidden = null;
    try {
      const raw = window.sessionStorage.getItem(STORE_QUESTS);
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr)) {
          arr.forEach((id) => {
            if (QUEST_IDS.includes(id)) completedQuests.add(id);
          });
        }
      }
      savedHidden = window.sessionStorage.getItem(STORE_HIDDEN);
    } catch {
      // sessionStorage may be unavailable in restricted contexts; stay in-memory.
    }
    const defaultHidden = isMobileView();
    const hidden = savedHidden === null ? defaultHidden : savedHidden === "1";
    setGuideVisible(!hidden, false);
  }

  function saveQuestState() {
    try {
      window.sessionStorage.setItem(
        STORE_QUESTS,
        JSON.stringify([...completedQuests])
      );
    } catch {
      // Ignore storage errors; session remains in-memory.
    }
  }

  function setGuideVisible(visible, persist = true) {
    const panel = document.getElementById("guide-panel");
    const reopen = document.getElementById("btn-reopen-guide");
    if (!panel || !reopen) return;
    panel.classList.toggle("hidden", !visible);
    reopen.classList.toggle("hidden", visible);
    reopen.setAttribute("aria-expanded", visible ? "true" : "false");
    if (persist) {
      try {
        window.sessionStorage.setItem(STORE_HIDDEN, visible ? "0" : "1");
      } catch {
        // Ignore storage errors.
      }
    }
  }

  function renderQuestPanel() {
    QUEST_IDS.forEach((id) => {
      const li = document.getElementById(id);
      if (!li) return;
      const done = completedQuests.has(id);
      li.classList.toggle("done", done);
      const check = li.querySelector(".quest-check");
      if (check) check.innerHTML = done ? "&#9745;" : "&#9744;";
    });
    const prog = document.getElementById("guide-progress");
    if (prog) prog.textContent = `${completedQuests.size} / ${QUEST_IDS.length} done`;
    const reopen = document.getElementById("btn-reopen-guide");
    if (reopen) {
      reopen.textContent = `Live guide (${completedQuests.size} / ${QUEST_IDS.length})`;
    }
    const finalBox = document.getElementById("quest-final");
    if (finalBox) {
      finalBox.classList.toggle("ready", completedQuests.size === QUEST_IDS.length);
    }
  }

  function completeQuest(id) {
    if (!QUEST_IDS.includes(id) || completedQuests.has(id)) return;
    completedQuests.add(id);
    saveQuestState();
    renderQuestPanel();
    const hint = QUEST_HINTS[id];
    if (hint) {
      pushStatus(`Guide hint (${completedQuests.size}/${QUEST_IDS.length}): ${hint}`, "ok");
    }
  }

  function checkAllocationBreak(data) {
    if (!data || !Array.isArray(data.view3)) return;
    const heavy = data.view3.some(
      (r) => typeof r.deviation_pp === "number" && Math.abs(r.deviation_pp) >= 15.0
    );
    if (heavy) completeQuest("q-break");
  }

  const btnDismissGuide = document.getElementById("btn-dismiss-guide");
  if (btnDismissGuide) {
    btnDismissGuide.addEventListener("click", () => setGuideVisible(false));
  }
  const btnReopenGuide = document.getElementById("btn-reopen-guide");
  if (btnReopenGuide) {
    btnReopenGuide.addEventListener("click", () => setGuideVisible(true));
  }

  document.querySelectorAll(".quest-link").forEach((link) => {
    link.addEventListener("click", (e) => {
      const sel = link.dataset.target;
      if (!sel) return;
      const target = document.querySelector(sel);
      if (!target) return;
      e.preventDefault();
      target.scrollIntoView({ behavior: "smooth", block: "center" });
      if (typeof target.focus === "function" && target.matches("input, button, select")) {
        target.focus({ preventScroll: true });
      }
    });
  });

  // Collapse inline guide copy on phone width so numbers stay visible first.
  if (window.matchMedia && window.matchMedia("(max-width: 700px)").matches) {
    document.querySelectorAll("details.guide-note").forEach((el) => {
      el.removeAttribute("open");
    });
  }

  if (MOBILE_MQ && typeof MOBILE_MQ.addEventListener === "function") {
    MOBILE_MQ.addEventListener("change", () => {
      const allocChart = document.getElementById("alloc-chart");
      if (allocChart) allocChart.innerHTML = renderAllocationSvg(currentData.view3 || []);
      const driftChart = document.getElementById("drift-chart");
      if (driftChart) {
        driftChart.innerHTML = renderDriftSvg(currentData.drift_series || [], currentData.drift_chart);
        layoutDemoDriftGapLabels(driftChart);
        bindDemoChartTooltips(driftChart);
      }
    });
  }

  const btnDemoMc = document.getElementById("btn-demo-run-mc");
  if (btnDemoMc) {
    btnDemoMc.addEventListener("click", () => renderDemoMonteCarlo(currentData));
  }

  const btnFiscoDl = document.getElementById("btn-fisco-download-png");
  if (btnFiscoDl) {
    btnFiscoDl.addEventListener("click", () => {
      if (!currentData || !currentData.fisco_share) return;
      const canvas = buildDemoFiscoCanvas(currentData.fisco_share);
      const a = document.createElement("a");
      a.download = `fisco-score-${currentData.fisco_share.date || "card"}.png`;
      a.href = canvas.toDataURL("image/png");
      a.click();
      const msg = document.getElementById("fisco-share-msg");
      if (msg) msg.textContent = "Downloaded score-only PNG (zero dollar amounts included).";
    });
  }
  const btnFiscoCopy = document.getElementById("btn-fisco-copy-png");
  if (btnFiscoCopy) {
    btnFiscoCopy.addEventListener("click", async () => {
      if (!currentData || !currentData.fisco_share) return;
      const msg = document.getElementById("fisco-share-msg");
      try {
        const canvas = buildDemoFiscoCanvas(currentData.fisco_share);
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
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

  // Initial paint
  loadQuestState();
  renderQuestPanel();
  renderAll(currentData);
})();
