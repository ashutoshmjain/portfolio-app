/* Retirement Portfolio — Version 2 client-side Monte Carlo simulator.
 * 1,000 seeded paths, independent normal draws around editable bucket growth
 * means & volatilities + inflation SD, yearly rebalance to STANDARD liquid
 * weights (15:15:35:15), same expense/tax/taxable-first/RMD-at-75 model as
 * portfolio_calc.py.
 */
(function (root) {
  "use strict";

  var RMD_DIVISORS = {
    75: 24.6, 76: 23.7, 77: 22.9, 78: 22.0, 79: 21.1, 80: 20.2,
    81: 19.4, 82: 18.5, 83: 17.7, 84: 16.8, 85: 16.0, 86: 15.2,
    87: 14.4, 88: 13.7, 89: 12.9, 90: 12.2, 91: 11.5, 92: 10.8,
    93: 10.1, 94: 9.5, 95: 8.9, 96: 8.4, 97: 7.8, 98: 7.3,
    99: 6.8, 100: 6.4, 101: 6.0, 102: 5.6, 103: 5.2, 104: 4.9,
    105: 4.6, 106: 4.3, 107: 4.1, 108: 3.9, 109: 3.7, 110: 3.5,
    111: 3.4, 112: 3.3, 113: 3.1, 114: 3.0, 115: 2.9, 116: 2.8,
    117: 2.7, 118: 2.5, 119: 2.3, 120: 2.0
  };

  function mulberry32(seed) {
    var a = (seed >>> 0) || 1;
    return function () {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function makeNormal(rand) {
    var spare = null;
    return function () {
      if (spare !== null) {
        var v = spare;
        spare = null;
        return v;
      }
      var u = 0, w = 0;
      while (u <= 1e-12) u = rand();
      w = rand();
      var mag = Math.sqrt(-2.0 * Math.log(u));
      spare = mag * Math.sin(2.0 * Math.PI * w);
      return mag * Math.cos(2.0 * Math.PI * w);
    };
  }

  function progressiveTax(income, brackets) {
    if (income <= 0) return 0;
    var tax = 0;
    var prev = 0;
    for (var i = 0; i < brackets.length; i++) {
      var cap = brackets[i][0];
      var rate = brackets[i][1];
      if (income <= prev) break;
      var slice = Math.min(income, cap) - prev;
      if (slice > 0) tax += slice * rate;
      prev = cap;
    }
    return tax;
  }

  function computeYearTax(ordInc, cgInc, married, f) {
    var o = Math.max(0, ordInc || 0);
    var c = Math.max(0, cgInc || 0);
    if (o + c <= 0) return 0;
    var s = Math.max(1, f || 1);
    var fedStd = (married ? 30000 : 15000) * s;
    var ordTaxable = Math.max(0, o - fedStd);
    var remDed = Math.max(0, fedStd - o);
    var cgTaxable = Math.max(0, c - remDed);

    var fedOrd = married
      ? [[23850 * s, 0.10], [96950 * s, 0.12], [206700 * s, 0.22], [394600 * s, 0.24], [501050 * s, 0.32], [751600 * s, 0.35], [Infinity, 0.37]]
      : [[11925 * s, 0.10], [48475 * s, 0.12], [103350 * s, 0.22], [197300 * s, 0.24], [250525 * s, 0.32], [626350 * s, 0.35], [Infinity, 0.37]];
    var ltcg0 = (married ? 98900 : 49450) * s;
    var ltcg15 = (married ? 600050 : 533400) * s;
    var caStd = (married ? 11080 : 5540) * s;
    var caBr = married
      ? [[20824 * s, 0.01], [49368 * s, 0.02], [77918 * s, 0.04], [108162 * s, 0.06], [136700 * s, 0.08], [698274 * s, 0.093], [837922 * s, 0.103], [1396542 * s, 0.113], [Infinity, 0.123]]
      : [[10412 * s, 0.01], [24684 * s, 0.02], [38959 * s, 0.04], [54081 * s, 0.06], [68350 * s, 0.08], [349137 * s, 0.093], [418961 * s, 0.103], [698271 * s, 0.113], [Infinity, 0.123]];

    var fedTax = progressiveTax(ordTaxable, fedOrd);
    if (cgTaxable > 0) {
      var st = ordTaxable;
      var en = ordTaxable + cgTaxable;
      var p15 = Math.max(0, Math.min(en, ltcg15) - Math.max(st, ltcg0));
      var p20 = Math.max(0, en - Math.max(st, ltcg15));
      fedTax += p15 * 0.15 + p20 * 0.20;
    }
    var caTax = progressiveTax(Math.max(0, (o + c) - caStd), caBr);
    return fedTax + caTax;
  }

  function percentile(sortedArr, p) {
    if (!sortedArr.length) return 0;
    var idx = (sortedArr.length - 1) * p;
    var lo = Math.floor(idx);
    var hi = Math.ceil(idx);
    if (lo === hi) return sortedArr[lo];
    return sortedArr[lo] + (sortedArr[hi] - sortedArr[lo]) * (idx - lo);
  }

  function parseBirthYear(s) {
    var m = String(s || "").trim().match(/^(\d{4})/);
    return m ? Number(m[1]) : null;
  }

  function sampleBucketReturn(mu, sigma, randn) {
    if (!sigma || sigma <= 0) return mu;
    return Math.exp((mu - 0.5 * sigma * sigma) + sigma * randn()) - 1.0;
  }

  function runMonteCarlo(params) {
    var startTaxable = Math.max(0, Number(params.startTaxable || 0));
    var startIra = Math.max(0, Number(params.startIra || 0));
    var startYear = Number(params.startYear || (new Date().getFullYear() + 1));
    var startAge = Number(params.startAge || 50);
    var defaultEnd = Math.max(75, startAge + 20);
    var endAge = Math.max(startAge, Number(params.endAge != null ? params.endAge : defaultEnd));
    var married = params.filingMarried !== false;

    var exp = params.expenseInputs || {};
    var taxIn = params.taxInputs || {};
    var gr = params.growthPct || {};
    var vol = params.volatilityPct || {};
    var mc = params.monteCarlo || {};

    var paths = Math.max(100, Math.min(5000, Math.round(Number(mc.paths || 1000))));
    var seed = Math.round(Number(mc.seed != null ? mc.seed : 42));
    var infMean = Number(exp.inflation_pct != null ? exp.inflation_pct : 6) / 100;
    var infSd = Math.max(0, Number(mc.inflation_sd_pct != null ? mc.inflation_sd_pct : 2)) / 100;

    var livingBase = Number(exp.living_annual != null ? exp.living_annual : 50000);
    var travelBase = Number(exp.travel_annual != null ? exp.travel_annual : 0);
    var eduBase = Number(exp.education_annual_per_child != null ? exp.education_annual_per_child : 100000);
    var medMo = Number(exp.medical_per_person_monthly != null ? exp.medical_per_person_monthly : 1000);
    var medPersons = Number(exp.medical_persons != null ? exp.medical_persons : 2);
    var propMo = Number(exp.property_tax_monthly != null ? exp.property_tax_monthly : 1000);
    var childYears = (exp.child_dobs || []).map(parseBirthYear).filter(function (y) { return y !== null; });

    var pensionBase = Number(taxIn.pension_annual || 0);
    var pensionCola = Number(taxIn.pension_cola_pct != null ? taxIn.pension_cola_pct : 3) / 100;
    var divBase = Number(taxIn.dividends_annual || 0);
    var wagesBase = Number(taxIn.wages_annual || 0);
    var wagesEnd = Number(taxIn.wages_through_year || 0);
    var ssBase = Number(taxIn.social_security_owner_annual || 0) + Number(taxIn.social_security_spouse_annual || 0);
    var ssCola = Number(taxIn.ss_cola_pct != null ? taxIn.ss_cola_pct : 3) / 100;
    var gainShare = Math.max(0, Math.min(1, Number(taxIn.gain_share_pct != null ? taxIn.gain_share_pct : 100) / 100));
    var taxIndexRate = Math.max(0, Number(taxIn.tax_index_pct != null ? taxIn.tax_index_pct : 3)) / 100;

    var mBtc = Number(gr.bitcoin != null ? gr.bitcoin : 8) / 100;
    var mGold = Number(gr.gold != null ? gr.gold : 2) / 100;
    var mEq = Number(gr.equities != null ? gr.equities : 6) / 100;
    var mCash = Number(
      params.effectiveCashGrowthPct != null
        ? params.effectiveCashGrowthPct
        : (gr.cash != null ? gr.cash : 0)
    ) / 100;

    // Fixed nominal mortgage payment (never inflated)
    var mortAnnual = 0;
    var mortStart = 0;
    var mortPayoff = 0;
    var ms = params.mortgageSummary;
    if (ms && Number(ms.balance || 0) > 0 && Number(ms.annual_payment || 0) > 0) {
      mortAnnual = Number(ms.annual_payment);
      mortStart = Number(ms.start_year || startYear);
      mortPayoff = Number(ms.payoff_year || (mortStart + Number(ms.term_years || 30) - 1));
    } else if (Number(exp.mortgage_balance || 0) > 0) {
      var mBal = Number(exp.mortgage_balance);
      var mRate = Math.max(0, Number(exp.mortgage_rate_pct != null ? exp.mortgage_rate_pct : 6.5)) / 100 / 12;
      var mTerm = Math.max(1, Math.round(Number(exp.mortgage_term_years != null ? exp.mortgage_term_years : 30)));
      var mN = mTerm * 12;
      var mMo = mRate === 0 ? (mBal / mN) : (mBal * (mRate * Math.pow(1 + mRate, mN)) / (Math.pow(1 + mRate, mN) - 1));
      mortAnnual = mMo * 12;
      mortStart = Number(exp.mortgage_start_year || startYear);
      mortPayoff = mortStart + mTerm - 1;
    }

    var sBtc = Math.max(0, Number(vol.bitcoin != null ? vol.bitcoin : 50)) / 100;
    var sGold = Math.max(0, Number(vol.gold != null ? vol.gold : 15)) / 100;
    var sEq = Math.max(0, Number(vol.equities != null ? vol.equities : 16)) / 100;
    var sCash = Math.max(0, Number(vol.cash != null ? vol.cash : 0)) / 100;

    // STANDARD liquid weights (15:15:35:15 over 80% liquid)
    var wBtc = 15 / 80, wGold = 15 / 80, wEq = 35 / 80, wCash = 15 / 80;

    var steps = endAge - startAge + 1;
    var years = [];
    var ages = [];
    var byStep = [];
    for (var sIdx = 0; sIdx < steps; sIdx++) {
      years.push(startYear + sIdx);
      ages.push(startAge + sIdx);
      byStep.push(new Float64Array(paths));
    }

    var finalNom = new Float64Array(paths);
    var finalReal = new Float64Array(paths);
    var rand = mulberry32(seed);
    var randn = makeNormal(rand);
    var successes = 0;

    for (var p = 0; p < paths; p++) {
      var taxable = startTaxable;
      var ira = startIra;
      var priorYearEndIra = startIra;
      var cumInf = 1.0;

      for (var t = 0; t < steps; t++) {
        var year = startYear + t;
        var age = startAge + t;
        var taxInf = Math.pow(1 + taxIndexRate, t);

        if (t > 0) {
          var drawInf = infMean + infSd * randn();
          if (drawInf < -0.05) drawInf = -0.05;
          cumInf *= (1 + drawInf);
        }

        // Log-normal independent draws per liquid bucket (geometric compounding), rebalanced yearly to STANDARD
        var rBtc = sampleBucketReturn(mBtc, sBtc, randn);
        var rGold = sampleBucketReturn(mGold, sGold, randn);
        var rEq = sampleBucketReturn(mEq, sEq, randn);
        var rCash = sampleBucketReturn(mCash, sCash, randn);
        var liqRet = wBtc * rBtc + wGold * rGold + wEq * rEq + wCash * rCash;

        var rmdBasisIra = priorYearEndIra;
        taxable = Math.max(0, taxable * (1 + liqRet));
        ira = Math.max(0, ira * (1 + liqRet));

        // 5 inflated expense buckets + 6th fixed nominal mortgage bucket (never inflated)
        var eduKids = 0;
        for (var k = 0; k < childYears.length; k++) {
          var ca = year - childYears[k];
          if (ca >= 18 && ca <= 21) eduKids++;
        }
        var mortPay = (mortAnnual > 0 && year >= mortStart && year <= mortPayoff) ? mortAnnual : 0;
        var buckets = (
          livingBase +
          travelBase +
          eduKids * eduBase +
          (age >= 65 ? 0 : medMo * 12 * medPersons) +
          propMo * 12
        ) * cumInf + mortPay;

        // Other income
        var pension = pensionBase * Math.pow(1 + pensionCola, t);
        var wages = (wagesBase > 0 && age < 65 && (!wagesEnd || year <= wagesEnd)) ? wagesBase : 0;
        var ss = age >= 65 ? ssBase * Math.pow(1 + ssCola, age - 65) : 0;
        var otherInc = pension + divBase + wages + ss;
        var ordBase = pension + wages + ss * 0.85;
        var ltcgBase = divBase;

        // RMD at 75+ on prior year-end IRA balance (IRS basis), capped at current IRA balance
        var rmd = 0;
        if (age >= 75 && rmdBasisIra > 0 && ira > 0) {
          var div = RMD_DIVISORS[age] || 2.0;
          rmd = Math.min(ira, rmdBasisIra / div);
        }

        // Solve tax + taxable-first draw (4 fixed-point iterations for speed + accuracy)
        var fromTaxable = 0;
        var fromIra = rmd;
        var tax = 0;
        for (var it = 0; it < 4; it++) {
          var need = (buckets + tax) - otherInc;
          if (need <= rmd) {
            fromIra = rmd;
            fromTaxable = 0;
          } else {
            var rem = need - rmd;
            fromTaxable = Math.min(taxable, rem);
            var shortf = rem - fromTaxable;
            var extraIra = Math.min(Math.max(0, ira - rmd), shortf);
            fromIra = rmd + extraIra;
          }
          var newTax = computeYearTax(ordBase + fromIra, ltcgBase + fromTaxable * gainShare, married, taxInf);
          if (Math.abs(newTax - tax) < 2) { tax = newTax; break; }
          tax = newTax;
        }

        taxable = Math.max(0, taxable - fromTaxable);
        ira = Math.max(0, ira - fromIra);
        priorYearEndIra = ira;
        var surplus = (otherInc + fromIra + fromTaxable) - (buckets + tax);
        if (surplus > 0) taxable += surplus;

        var liq = taxable + ira;
        byStep[t][p] = liq;
      }

      var endLiq = byStep[steps - 1][p];
      finalNom[p] = endLiq;
      finalReal[p] = cumInf > 0 ? (endLiq / cumInf) : endLiq;
      if (endLiq > 0) successes++;
    }

    var p10Series = [];
    var p50Series = [];
    var p90Series = [];
    for (var j = 0; j < steps; j++) {
      var arr = Array.prototype.slice.call(byStep[j]).sort(function (a, b) { return a - b; });
      p10Series.push(Math.round(percentile(arr, 0.10)));
      p50Series.push(Math.round(percentile(arr, 0.50)));
      p90Series.push(Math.round(percentile(arr, 0.90)));
    }
    var nomSorted = Array.prototype.slice.call(finalNom).sort(function (a, b) { return a - b; });
    var realSorted = Array.prototype.slice.call(finalReal).sort(function (a, b) { return a - b; });

    return {
      paths: paths,
      seed: seed,
      endAge: endAge,
      endYear: startYear + (endAge - startAge),
      successPct: Math.round((successes / paths) * 1000) / 10,
      medianNom: Math.round(percentile(nomSorted, 0.50)),
      p10Nom: Math.round(percentile(nomSorted, 0.10)),
      p90Nom: Math.round(percentile(nomSorted, 0.90)),
      medianReal: Math.round(percentile(realSorted, 0.50)),
      p10Real: Math.round(percentile(realSorted, 0.10)),
      p90Real: Math.round(percentile(realSorted, 0.90)),
      years: years,
      ages: ages,
      p10: p10Series,
      p50: p50Series,
      p90: p90Series
    };
  }

  function renderFanChartSvg(mc, colors) {
    if (!mc || !mc.years || !mc.years.length) return "";
    var W = 680, H = 220, padL = 62, padR = 18, padT = 18, padB = 34;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var n = mc.years.length;
    var maxV = Math.max(100000, Math.max.apply(null, mc.p90) * 1.08);
    var cLine = (colors && colors.line) || "#4285f4";
    var cBand = (colors && colors.band) || "rgba(66,133,244,0.22)";
    var cP10 = (colors && colors.p10) || "#ea4335";
    var cGrid = (colors && colors.grid) || "rgba(255,255,255,0.14)";
    var cLbl = (colors && colors.label) || "#cbd5e1";

    function sx(i) { return padL + (n <= 1 ? 0 : (plotW * i) / (n - 1)); }
    function sy(v) { return padT + plotH * (1 - Math.max(0, v) / maxV); }
    function fmtM(v) {
      if (v >= 1e6) return "$" + (v / 1e6).toFixed(1) + "M";
      if (v >= 1e3) return "$" + Math.round(v / 1e3) + "K";
      return "$" + Math.round(v);
    }

    var topPts = [];
    var botPts = [];
    var medPts = [];
    var p10Pts = [];
    var p90Pts = [];
    for (var i = 0; i < n; i++) {
      var x = sx(i).toFixed(1);
      var y90 = sy(mc.p90[i]).toFixed(1);
      var y50 = sy(mc.p50[i]).toFixed(1);
      var y10 = sy(mc.p10[i]).toFixed(1);
      topPts.push(x + "," + y90);
      botPts.unshift(x + "," + y10);
      medPts.push(x + "," + y50);
      p10Pts.push(x + "," + y10);
      p90Pts.push(x + "," + y90);
    }

    var legend =
      '<div class="chart-legend">' +
      '<span style="color:' + cLine + '">━ Median (50th)</span>' +
      '<span style="color:' + cLbl + '">■ 10th–90th percentile band</span>' +
      '<span style="color:' + cP10 + '">┄ 10th percentile</span>' +
      "</div>";

    var parts = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Monte Carlo liquid portfolio fan chart">'];
    for (var g = 0; g <= 3; g++) {
      var v = maxV * (g / 3);
      var y = sy(v);
      parts.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="' + cGrid + '"/>');
      parts.push('<text x="' + (padL - 6) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">' + fmtM(v) + "</text>");
    }
    parts.push('<polygon fill="' + cBand + '" points="' + topPts.concat(botPts).join(" ") + '"/>');
    parts.push('<polyline fill="none" stroke="' + cLine + '" stroke-width="1.4" stroke-dasharray="4 4" opacity="0.7" points="' + p90Pts.join(" ") + '"/>');
    parts.push('<polyline fill="none" stroke="' + cP10 + '" stroke-width="1.6" stroke-dasharray="5 4" points="' + p10Pts.join(" ") + '"/>');
    parts.push('<polyline fill="none" stroke="' + cLine + '" stroke-width="2.6" points="' + medPts.join(" ") + '"/>');
    var sliceW = n > 1 ? plotW / (n - 1) : plotW;
    for (var hi = 0; hi < n; hi++) {
      var hx = sx(hi);
      var tip = mc.years[hi] + " (Age " + mc.ages[hi] + ") · 90th " + fmtM(mc.p90[hi]) + " · Median " + fmtM(mc.p50[hi]) + " · 10th " + fmtM(mc.p10[hi]);
      parts.push(
        '<circle class="chart-hit" cx="' + hx.toFixed(1) + '" cy="' + sy(mc.p50[hi]).toFixed(1) + '" r="3.5" fill="' + cLine + '" opacity="0.01" data-tip="' + tip + '"><title>' + tip + "</title></circle>" +
        '<rect class="chart-hit" x="' + Math.max(padL, hx - sliceW / 2).toFixed(1) + '" y="' + padT + '" width="' + Math.max(8, sliceW).toFixed(1) + '" height="' + plotH + '" fill="transparent" data-tip="' + tip + '"><title>' + tip + "</title></rect>"
      );
    }
    parts.push('<text x="' + padL + '" y="' + (H - 8) + '" font-size="11" fill="' + cLbl + '">Age ' + mc.ages[0] + " (" + mc.years[0] + ")</text>");
    parts.push('<text x="' + (W - padR) + '" y="' + (H - 8) + '" text-anchor="end" font-size="11" fill="' + cLbl + '">Age ' + mc.ages[n - 1] + " (" + mc.years[n - 1] + ")</text>");
    parts.push("</svg>");
    return legend + parts.join("");
  }

  var api = {
    runMonteCarlo: runMonteCarlo,
    renderFanChartSvg: renderFanChartSvg
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.PortfolioMC = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
