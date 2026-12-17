#!/usr/bin/env python3
"""Read-only web demo + Windows install page for Retirement Portfolio.

Stdlib-only HTTP server importing ``portfolio_calc`` only (never
``portfolio_app`` or ``plugins/medical``). Bundled synthetic John Doe sample
data is loaded once at startup and rendered into memory; no disk reads/writes,
no outbound network calls, no persistence, no uploads, and no accounts occur
at request time.
"""

from __future__ import annotations

import datetime
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import portfolio_calc as pc

BASE_DIR = Path(__file__).resolve().parent
SAMPLE_DIR = BASE_DIR / "web_demo" / "sample_data"
STATIC_DIR = BASE_DIR / "web_demo" / "static"

REPO_URL = "https://github.com/ashutoshmjain/portfolio-app"
DEFAULT_PORT = 8080
SNAPSHOT_DATE = datetime.date(2026, 12, 17)
SNAPSHOT_YEAR = SNAPSHOT_DATE.year
SAMPLE_LABEL = "John Doe"


def get_port(env: dict[str, str] | None = None) -> int:
    """Return the listen port from ``$PORT`` (default 8080)."""
    source = os.environ if env is None else env
    raw = source.get("PORT", "")
    if raw == "":
        return DEFAULT_PORT
    try:
        port = int(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid PORT value: {raw!r}") from exc
    if not (1 <= port <= 65535):
        raise ValueError(f"PORT out of range (1-65535): {port}")
    return port


def _home_value_from_profile(profile: dict[str, Any]) -> float:
    total = 0.0
    for prop in profile.get("properties") or []:
        val = prop.get("applied_value")
        if isinstance(val, (int, float)):
            total += float(val)
    return total


def _price_as_of(cache_path: Path) -> str:
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        val = data.get("as_of")
        return str(val) if val else SNAPSHOT_DATE.isoformat()
    except (OSError, ValueError):
        return SNAPSHOT_DATE.isoformat()


def load_sample_state(sample_dir: Path = SAMPLE_DIR) -> dict[str, Any]:
    """Load bundled John Doe sample files and compute all demo views once."""
    lots_path = sample_dir / "portfolio.csv"
    profile_path = sample_dir / "profile.json"
    prices_path = sample_dir / "prices_cache.json"
    drift_path = sample_dir / "drift_log.csv"

    lots = pc.load_portfolio(str(lots_path))
    profile = pc.load_profile(str(profile_path))
    prices = pc.load_price_cache(str(prices_path))
    drift_start = pc.cached_year_start(str(prices_path), SNAPSHOT_YEAR)
    drift_rows = pc.load_drift_log(str(drift_path))
    drift_baseline = pc.year_baseline(drift_rows, SNAPSHOT_YEAR)
    home_value = _home_value_from_profile(profile)
    as_of = _price_as_of(prices_path)

    positions = pc.positions_from_lots(lots)
    cost_basis = pc.cost_map_from_lots(lots)
    computed = pc.compute(
        positions,
        prices,
        home_value,
        cost_basis=cost_basis,
        drift_start=drift_start,
        drift_baseline=drift_baseline,
    )
    spending = pc.spending_capacity(
        profile, lots=lots, prices=prices, today=SNAPSHOT_DATE
    )
    cap = pc.gains_cap(profile)
    cards = pc.overview_cards(
        computed["drift"],
        spending,
        cap,
        profile.get("cap_note") or "",
        "",
        None,
    )
    liquidity = pc.liquidity_by_bank(lots, prices)
    unlock_59_half = pc.fifty_nine_half(profile.get("date_of_birth", ""))

    return {
        "lots": lots,
        "profile": profile,
        "prices": prices,
        "as_of": as_of,
        "home_value": home_value,
        "computed": computed,
        "spending": spending,
        "cap": cap,
        "cards": cards,
        "liquidity": liquidity,
        "unlock_59_half": unlock_59_half,
        "drift_rows": drift_rows,
        "drift_start": drift_start,
        "drift_baseline": drift_baseline,
    }


def _esc(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def _num_class(formatted: str) -> str:
    if pc.is_negative_figure(formatted):
        return "num neg"
    return "num"


def _val_class(formatted: str) -> str:
    if pc.is_negative_figure(formatted):
        return "neg"
    return ""


def _render_allocation_svg(view3: list[dict[str, Any]]) -> str:
    """Render grouped horizontal-free SVG bar chart: Target % vs Actual %."""
    width = 680
    height = 240
    pad_l, pad_r, pad_t, pad_b = 46, 16, 18, 48
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    max_pct = max(
        (max(r["target_pct"], r["actual_pct"]) for r in view3),
        default=0.5,
    )
    y_max = max(0.50, ((int(max_pct * 100) // 10) + 1) * 0.10)

    short_labels = {
        "BTC & related": "BTC & rel.",
        "Gold & silver": "Gold & silver",
        "Equities": "Equities",
        "Cash & cash-like": "Cash",
        "Real Estate (home, Zillow)": "Real Estate",
    }

    lines: list[str] = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Target versus actual allocation percentage by bucket">',
        f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{plot_h}" '
        'fill="#242424" rx="4"/>',
    ]

    steps = 5
    for i in range(steps + 1):
        frac = i / steps
        val = y_max * frac
        y = pad_t + plot_h - frac * plot_h
        lines.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + plot_w}" '
            f'y2="{y:.1f}" stroke="#3a3a3a" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" '
            f'fill="#a6a6a6" font-size="11">{val * 100:.0f}%</text>'
        )

    n = max(len(view3), 1)
    group_w = plot_w / n
    bar_w = min(32.0, group_w * 0.30)
    gap = 6.0

    for idx, row in enumerate(view3):
        cx = pad_l + (idx + 0.5) * group_w
        t_h = (row["target_pct"] / y_max) * plot_h
        a_h = (row["actual_pct"] / y_max) * plot_h
        t_x = cx - bar_w - gap / 2
        a_x = cx + gap / 2
        t_y = pad_t + plot_h - t_h
        a_y = pad_t + plot_h - a_h

        lines.append(
            f'<rect x="{t_x:.1f}" y="{t_y:.1f}" width="{bar_w:.1f}" '
            f'height="{t_h:.1f}" fill="#6b7280" rx="2">'
            f"<title>{_esc(row['bucket'])} target: {pc.fmt_pct(row['target_pct'])}</title>"
            "</rect>"
        )
        lines.append(
            f'<rect x="{a_x:.1f}" y="{a_y:.1f}" width="{bar_w:.1f}" '
            f'height="{a_h:.1f}" fill="#60a5fa" rx="2">'
            f"<title>{_esc(row['bucket'])} actual: {pc.fmt_pct(row['actual_pct'])}</title>"
            "</rect>"
        )
        label = short_labels.get(row["bucket"], row["bucket"])
        lines.append(
            f'<text x="{cx:.1f}" y="{pad_t + plot_h + 18}" '
            f'text-anchor="middle" fill="#ededed" font-size="11">{_esc(label)}</text>'
        )
        lines.append(
            f'<text x="{cx:.1f}" y="{pad_t + plot_h + 33}" '
            f'text-anchor="middle" fill="#a6a6a6" font-size="10">'
            f"{_esc(pc.fmt_pct(row['actual_pct']))} vs {_esc(pc.fmt_pct(row['target_pct']))}"
            "</text>"
        )

    lines.append("</svg>")
    return "\n".join(lines)


def _render_drift_svg(drift_rows: list[dict[str, Any]]) -> str:
    """Render Actual vs Standard total line chart as inline SVG."""
    if len(drift_rows) < 2:
        return '<p class="muted">No drift data yet.</p>'

    width = 680
    height = 220
    pad_l, pad_r, pad_t, pad_b = 62, 18, 18, 34
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    all_vals = [
        v
        for r in drift_rows
        for v in (r["actual_total"], r["standard_total"])
    ]
    lo = min(all_vals)
    hi = max(all_vals)
    span = max(hi - lo, 20000.0)
    y_min = max(0.0, lo - span * 0.15)
    y_max = hi + span * 0.15
    y_span = y_max - y_min

    def pt_x(i: int) -> float:
        return pad_l + (i / (len(drift_rows) - 1)) * plot_w

    def pt_y(v: float) -> float:
        return pad_t + plot_h - ((v - y_min) / y_span) * plot_h

    actual_pts = " ".join(
        f"{pt_x(i):.1f},{pt_y(r['actual_total']):.1f}"
        for i, r in enumerate(drift_rows)
    )
    std_pts = " ".join(
        f"{pt_x(i):.1f},{pt_y(r['standard_total']):.1f}"
        for i, r in enumerate(drift_rows)
    )

    lines: list[str] = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Actual versus standard total net worth over 2026">',
        f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{plot_h}" '
        'fill="#242424" rx="4"/>',
    ]

    for i in range(5):
        frac = i / 4
        val = y_min + y_span * frac
        y = pad_t + plot_h - frac * plot_h
        lines.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + plot_w}" '
            f'y2="{y:.1f}" stroke="#3a3a3a" stroke-width="1"/>'
        )
        lines.append(
            f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" '
            f'fill="#a6a6a6" font-size="11">${val / 1_000_000:.2f}M</text>'
        )

    lines.append(
        f'<polyline fill="none" stroke="#ef5350" stroke-width="2" '
        f'stroke-dasharray="5,4" points="{std_pts}"/>'
    )
    lines.append(
        f'<polyline fill="none" stroke="#4a9eff" stroke-width="2.5" '
        f'points="{actual_pts}"/>'
    )

    # Label every other date to stay crisp at split-screen widths.
    step = max(1, len(drift_rows) // 6)
    for i, row in enumerate(drift_rows):
        if i % step == 0 or i == len(drift_rows) - 1:
            x = pt_x(i)
            short_date = row["date"][:7]
            lines.append(
                f'<text x="{x:.1f}" y="{pad_t + plot_h + 18}" '
                f'text-anchor="middle" fill="#a6a6a6" font-size="11">'
                f"{_esc(short_date)}</text>"
            )

    lines.append("</svg>")
    return "\n".join(lines)


def _render_shell(title: str, active: str, body_html: str) -> str:
    demo_cls = ' class="active"' if active == "demo" else ""
    install_cls = ' class="active"' if active == "install" else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)} — Retirement Portfolio</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <div class="shell">
    <aside class="sidebar" aria-label="Primary navigation">
      <div>
        <div class="brand">Retirement Portfolio</div>
        <div class="brand-sub">Live web demo</div>
      </div>
      <nav class="nav">
        <a href="/"{demo_cls}>Demo Overview</a>
        <a href="/install"{install_cls}>Install on Windows</a>
      </nav>
      <div class="sidebar-foot">
        Read-only sample computed by <code>portfolio_calc.py</code>.<br>
        No accounts, uploads, or cookies.<br>
        <a href="{_esc(REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub repository</a>
      </div>
    </aside>
    <main class="content">
      <div class="demo-banner" role="note">
        <strong>SAMPLE DATA — {_esc(SAMPLE_LABEL).upper()}:</strong>
        All figures below are fictional and computed from static bundled files.
        This v1 demo is read-only (no inputs, uploads, or stored data).
        To track your own portfolio privately on your PC, see
        <a href="/install">Install on Windows</a>.
      </div>
      {body_html}
    </main>
  </div>
</body>
</html>
"""


def render_demo_page(state: dict[str, Any]) -> str:
    """Render the fixed computed Overview demo page."""
    computed = state["computed"]
    spending = state["spending"]
    drift = computed["drift"]
    profile = state["profile"]
    liquidity = state["liquidity"]

    tnw_txt = pc.fmt_usd(computed["tnw"])
    liquid_txt = pc.fmt_usd(computed["liquid"])
    home_txt = pc.fmt_usd(state["home_value"])

    # Value cards: Net worth + Liquid + overview_cards()
    cards_html = [
        _card_html(
            "Liquid total",
            liquid_txt,
            f"home {home_txt} · net worth {tnw_txt}",
        )
    ]
    for card in state["cards"]:
        cards_html.append(
            _card_html(card["title"], card["value"], card["detail"])
        )

    # Spending summary line
    before65 = pc.fmt_usd(spending["before65"])
    under65 = pc.fmt_usd(spending["under65"])
    div_yrs = spending["div_years"] if spending["div_years"] is not None else "--"
    after65_base = pc.fmt_usd(spending["after65_base"])
    ira_txt = pc.fmt_usd(spending["ira"])
    after65_allin = pc.fmt_usd(spending["after65_allin"])
    realizable = pc.fmt_usd(spending["realizable"])
    real_cash = pc.fmt_usd(spending["real_cash"])
    turns65 = spending["turns65"]

    ss_monthly = (
        float(profile.get("ss_owner_monthly") or 0)
        + float(profile.get("ss_spouse_monthly") or 0)
    )
    ss_annual_txt = pc.fmt_usd(ss_monthly * 12)

    magi_txt = pc.fmt_usd(spending["magi"])
    ceiling_txt = pc.fmt_usd(spending["ceiling"])
    magi_status = spending["magi_status"]
    if magi_status == "within":
        magi_badge = '<span class="ok">WITHIN</span>'
    elif magi_status == "over":
        magi_badge = '<span class="neg">OVER</span>'
    else:
        magi_badge = f'<span class="muted">{_esc(magi_status.upper())}</span>'

    # Allocation vs STANDARD table
    alloc_rows: list[str] = []
    for row in computed["view3"]:
        actual_txt = pc.fmt_usd(row["actual"])
        actual_pct = pc.fmt_pct(row["actual_pct"])
        target_pct = pc.fmt_pct(row["target_pct"])
        target_txt = pc.fmt_usd(row["target_dollar"])
        dev_txt = pc.fmt_pp(row["deviation_pp"])
        reb_txt = pc.fmt_usd(row["rebalance"])
        alloc_rows.append(
            "<tr>"
            f"<td>{_esc(row['bucket'])}</td>"
            f'<td class="{_num_class(actual_txt)}">{_esc(actual_txt)}</td>'
            f'<td class="{_num_class(actual_pct)}">{_esc(actual_pct)}</td>'
            f'<td class="{_num_class(target_pct)}">{_esc(target_pct)}</td>'
            f'<td class="{_num_class(target_txt)}">{_esc(target_txt)}</td>'
            f'<td class="{_num_class(dev_txt)}">{_esc(dev_txt)}</td>'
            f'<td class="{_num_class(reb_txt)}">{_esc(reb_txt)}</td>'
            "</tr>"
        )

    # Drift table
    base_total_txt = pc.fmt_usd(drift["baseline_total"])
    std_total_txt = pc.fmt_usd(drift["standard_total"])
    actual_ytd_txt = pc.fmt_pct(drift["actual_ytd"])
    std_ytd_txt = pc.fmt_pct(drift["standard_ytd"])
    drift_dollar_txt = pc.fmt_usd(drift["drift_dollar"])
    drift_pp = drift["drift_pp"]
    if drift_pp is None:
        drift_pp_txt = "--"
    elif drift_pp == 0:
        drift_pp_txt = "-"
    elif drift_pp < 0:
        drift_pp_txt = f"({abs(drift_pp) * 100:.1f}pp)"
    else:
        drift_pp_txt = f"+{drift_pp * 100:.1f}pp"

    # Liquidity by bank/account table
    liq_rows: list[str] = []
    tot_under = 0.0
    tot_over = 0.0
    for key in sorted(liquidity.keys()):
        bank = liquidity[key]
        tot_under += bank["under65"]
        tot_over += bank["over65"]
        u_txt = pc.fmt_usd(bank["under65"])
        o_txt = pc.fmt_usd(bank["over65"])
        t_txt = pc.fmt_usd(bank["total"])
        liq_rows.append(
            '<tr class="bank-row">'
            f"<td>{_esc(bank['display'])}</td>"
            f'<td class="{_num_class(u_txt)}">{_esc(u_txt)}</td>'
            f'<td class="{_num_class(o_txt)}">{_esc(o_txt)}</td>'
            f'<td class="{_num_class(t_txt)}">{_esc(t_txt)}</td>'
            "</tr>"
        )
        for acct_name in sorted(bank["accounts"].keys()):
            acct = bank["accounts"][acct_name]
            au_txt = pc.fmt_usd(acct["under"])
            ao_txt = pc.fmt_usd(acct["over"])
            at_txt = pc.fmt_usd(acct["under"] + acct["over"])
            liq_rows.append(
                '<tr class="acct-row">'
                f"<td>{_esc(acct_name)}</td>"
                f'<td class="{_num_class(au_txt)}">{_esc(au_txt)}</td>'
                f'<td class="{_num_class(ao_txt)}">{_esc(ao_txt)}</td>'
                f'<td class="{_num_class(at_txt)}">{_esc(at_txt)}</td>'
                "</tr>"
            )

    tot_under_txt = pc.fmt_usd(tot_under)
    tot_over_txt = pc.fmt_usd(tot_over)
    tot_liq_txt = pc.fmt_usd(tot_under + tot_over)

    years_covered = (
        f"{tot_under / spending['before65']:.1f} yrs"
        if spending["before65"] and spending["before65"] > 0
        else "--"
    )

    body = f"""
      <div class="page-header">
        <h1>Overview</h1>
        <span class="header-net-worth">Total net worth: {_esc(tnw_txt)}</span>
      </div>
      <p class="header-sub">
        Sample profile: {_esc(SAMPLE_LABEL)} · Snapshot {_esc(SNAPSHOT_DATE.isoformat())} ·
        Static sample prices as of {_esc(state['as_of'])} (no live fetch) ·
        Record-keeping view only (never executes trades).
      </p>

      <section class="cards" aria-label="Key figures">
        {''.join(cards_html)}
      </section>

      <section class="panel" aria-label="Spending radar">
        <h2>Spending Capacity &amp; Gains Headroom</h2>
        <p class="panel-note">
          Computed by <code>portfolio_calc.spending_capacity()</code> as of
          {_esc(SNAPSHOT_DATE.isoformat())}. Before-65 uses non-IRA accounts divided by
          whole years to 65 ({_esc(turns65)}); after-65 divides IRAs by 20 years (65 to 85).
        </p>
        <div class="summary-lines">
          <p>
            <strong>Allowed spending:</strong>
            {_esc(before65)}/yr before 65 (pool {_esc(under65)} &divide; {_esc(div_yrs)} yrs)
            &middot; {_esc(after65_base)}/yr after 65 (IRAs {_esc(ira_txt)} &divide; 20;
            + Social Security {_esc(ss_annual_txt)}/yr = <strong>{_esc(after65_allin)}/yr</strong>).
          </p>
          <p>
            <strong>Realizable this year (within gains headroom):</strong>
            {_esc(realizable)} (cash on hand {_esc(real_cash)} plus sales staying under the derived cap).
          </p>
          <p>
            <strong>MAGI status:</strong>
            {magi_badge} &mdash; {_esc(magi_txt)} vs {_esc(ceiling_txt)} ceiling
            (other income {_esc(pc.fmt_usd(spending['other']))} + realized gains
            {_esc(pc.fmt_usd(spending['realized']))}).
          </p>
        </div>
      </section>

      <div class="two-col">
        <section class="panel" aria-label="Gains headroom breakdown">
          <h2>Gains Headroom</h2>
          <p class="panel-note">
            Annual net-gains cap is derived (MAGI ceiling minus other annual income), never hardcoded.
          </p>
          <dl class="kv">
            <dt>MAGI ceiling (annual)</dt>
            <dd>{_esc(ceiling_txt)}</dd>
            <dt>Other annual income</dt>
            <dd>{_esc(pc.fmt_usd(spending['other']))}</dd>
            <dt>Derived net-gains cap</dt>
            <dd>{_esc(pc.fmt_usd(state['cap']))}</dd>
            <dt>Realized gains ({SNAPSHOT_YEAR} YTD)</dt>
            <dd>{_esc(pc.fmt_usd(spending['realized']))}</dd>
            <dt>Remaining headroom</dt>
            <dd class="{_val_class(pc.fmt_usd(spending['headroom']))}">{_esc(pc.fmt_usd(spending['headroom']))}</dd>
          </dl>
        </section>

        <section class="panel" aria-label="Drift summary">
          <h2>Drift vs STANDARD ({SNAPSHOT_YEAR} YTD)</h2>
          <p class="panel-note">
            Baseline from the first row of the bundled {SNAPSHOT_YEAR} drift log
            ({_esc((state['drift_baseline'] or {}).get('date', '--'))}).
          </p>
          <dl class="kv">
            <dt>Year-start baseline total</dt>
            <dd>{_esc(base_total_txt)}</dd>
            <dt>Current actual total</dt>
            <dd>{_esc(tnw_txt)}</dd>
            <dt>Current STANDARD total</dt>
            <dd>{_esc(std_total_txt)}</dd>
            <dt>Actual YTD / STANDARD YTD</dt>
            <dd>{_esc(actual_ytd_txt)} / {_esc(std_ytd_txt)}</dd>
            <dt>Drift (pp / $)</dt>
            <dd class="{_val_class(drift_pp_txt)}">{_esc(drift_pp_txt)} ({_esc(drift_dollar_txt)})</dd>
          </dl>
        </section>
      </div>

      <section class="panel" aria-label="Drift chart">
        <h2>Actual vs STANDARD ({SNAPSHOT_YEAR} Sample Closes)</h2>
        <div class="chart-legend">
          <span class="legend-item">
            <span class="swatch-line" style="background:#4a9eff;"></span> Actual total
          </span>
          <span class="legend-item">
            <span class="swatch-line" style="background:#ef5350;"></span> STANDARD benchmark (dashed)
          </span>
        </div>
        <div class="chart-wrap">
          {_render_drift_svg(state['drift_rows'])}
        </div>
      </section>

      <section class="panel" aria-label="Allocation vs standard">
        <h2>Allocation vs STANDARD (15 / 15 / 35 / 15 / 20)</h2>
        <p class="panel-note">
          Positive rebalance values are underweight (room to add); parenthesized red values are overweight.
          Display only &mdash; this app never places orders.
        </p>
        <div class="chart-legend">
          <span class="legend-item">
            <span class="swatch" style="background:#6b7280;"></span> Target %
          </span>
          <span class="legend-item">
            <span class="swatch" style="background:#60a5fa;"></span> Actual %
          </span>
        </div>
        <div class="chart-wrap">
          {_render_allocation_svg(computed['view3'])}
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Bucket</th>
                <th class="num">Actual $</th>
                <th class="num">Actual %</th>
                <th class="num">Target %</th>
                <th class="num">Target $</th>
                <th class="num">Deviation</th>
                <th class="num">Rebalance $</th>
              </tr>
            </thead>
            <tbody>
              {''.join(alloc_rows)}
            </tbody>
            <tfoot>
              <tr>
                <td>TOTAL</td>
                <td class="num">{_esc(tnw_txt)}</td>
                <td class="num">100.0%</td>
                <td class="num">100.0%</td>
                <td class="num">{_esc(tnw_txt)}</td>
                <td class="num">-</td>
                <td class="num">-</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </section>

      <section class="panel" aria-label="Liquidity by bank and account">
        <h2>Liquidity by Bank &amp; Account</h2>
        <p class="panel-note">
          Grouped by true access age: Cash, Taxable, and HSA are available now; Traditional and Roth
          IRAs unlock at 59&frac12; ({_esc(state['unlock_59_half'])}).
        </p>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Institution / Account</th>
                <th class="num">Available now</th>
                <th class="num">Unlocks at 59&frac12; ({_esc(state['unlock_59_half'])})</th>
                <th class="num">Total</th>
              </tr>
            </thead>
            <tbody>
              {''.join(liq_rows)}
            </tbody>
            <tfoot>
              <tr>
                <td>TOTAL LIQUID</td>
                <td class="num">{_esc(tot_under_txt)}</td>
                <td class="num">{_esc(tot_over_txt)}</td>
                <td class="num">{_esc(tot_liq_txt)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="footer-note">
          Liquid total {_esc(liquid_txt)} + home {_esc(home_txt)} = net worth {_esc(tnw_txt)}.
          Available-now pool covers {_esc(years_covered)} of before-65 spending.
        </p>
      </section>
    """
    return _render_shell("Overview", "demo", body)


def _card_html(title: str, value: str, detail: str) -> str:
    cls = "card-value neg" if pc.is_negative_figure(value) else "card-value"
    return (
        '<div class="card">'
        f'<div class="card-title">{_esc(title)}</div>'
        f'<div class="{cls}">{_esc(value)}</div>'
        f'<div class="card-detail">{_esc(detail)}</div>'
        "</div>"
    )


def render_install_page() -> str:
    """Render the plain Windows installation walkthrough page."""
    body = f"""
      <div class="page-header">
        <h1>Install on Windows</h1>
      </div>
      <p class="header-sub">
        Run the full Retirement Portfolio desktop app locally on your Windows PC.
      </p>

      <section class="panel" aria-label="Privacy principle">
        <h2>Local-first &amp; private by design</h2>
        <p>
          Retirement Portfolio is open-source desktop software.
          <strong>Your data never leaves your machine</strong> &mdash; there is no account,
          no cloud database, and no telemetry. The app never executes trades and never connects
          to a brokerage.
        </p>
        <ul class="pill-list">
          <li>Open source</li>
          <li>Local-first</li>
          <li>Your data stays on your PC</li>
          <li>No account required</li>
          <li>No telemetry</li>
        </ul>
      </section>

      <section class="panel" aria-label="Windows install steps">
        <h2>Step-by-step walkthrough</h2>
        <ol class="steps">
          <li>
            <strong>Install Python 3.11 or newer</strong> from
            <a href="https://www.python.org/downloads/windows/" target="_blank" rel="noopener noreferrer">python.org</a>.
            During setup, check <em>&ldquo;Add python.exe to PATH&rdquo;</em>.
            Confirm in Command Prompt:
            <pre><code>python --version</code></pre>
            <p class="panel-note" style="margin-top:6px;">
              If an older Python prints but 3.11+ is also installed, substitute
              <code>py -3.11</code> in the commands below.
            </p>
          </li>
          <li>
            <strong>Clone the repository</strong> (or download and unzip it from GitHub):
            <pre><code>git clone {_esc(REPO_URL)}.git
cd portfolio-app</code></pre>
          </li>
          <li>
            <strong>Install the desktop dependencies</strong>:
            <pre><code>pip install -r requirements.txt</code></pre>
          </li>
          <li>
            <strong>Launch the app</strong>:
            <pre><code>python portfolio_app.py</code></pre>
          </li>
          <li>
            <strong>Add your own data</strong>: a fresh clone starts completely empty (all
            personal data files are gitignored). Open the <strong>Template</strong> page to
            download the blank CSV template, fill it with your lots (or enter them directly on
            <strong>Inputs</strong>), and upload it inside your local app. Configure your
            settings in <strong>Settings</strong> (bottom of the sidebar) and click
            <strong>Refresh stocks</strong> to fetch current prices directly from Yahoo Finance.
          </li>
        </ol>
      </section>

      <section class="panel" aria-label="Source repository">
        <h2>Source code &amp; documentation</h2>
        <p>
          View the full source code, CSV template schema, encrypted backup instructions, and
          issue tracker on GitHub:
        </p>
        <a class="cta-link" href="{_esc(REPO_URL)}" target="_blank" rel="noopener noreferrer">
          Open ashutoshmjain/portfolio-app on GitHub
        </a>
        <p class="footer-note">
          Want to inspect the sample calculations first? Return to the
          <a href="/">Demo Overview</a>.
        </p>
      </section>
    """
    return _render_shell("Install on Windows", "install", body)


def build_site(
    sample_dir: Path = SAMPLE_DIR, static_dir: Path = STATIC_DIR
) -> dict[str, tuple[str, bytes]]:
    """Pre-compute and pre-render all served routes into memory at startup."""
    state = load_sample_state(sample_dir)
    demo_bytes = render_demo_page(state).encode("utf-8")
    install_bytes = render_install_page().encode("utf-8")
    css_bytes = (static_dir / "style.css").read_bytes()
    return {
        "/": ("text/html; charset=utf-8", demo_bytes),
        "/demo": ("text/html; charset=utf-8", demo_bytes),
        "/install": ("text/html; charset=utf-8", install_bytes),
        "/static/style.css": ("text/css; charset=utf-8", css_bytes),
        "/healthz": ("text/plain; charset=utf-8", b"ok\n"),
    }


def make_handler(
    routes: dict[str, tuple[str, bytes]],
) -> type[BaseHTTPRequestHandler]:
    """Create a request handler class backed strictly by in-memory bytes."""
    not_found = b"Not Found\n"
    method_not_allowed = b"Method Not Allowed\n"

    class DemoHandler(BaseHTTPRequestHandler):
        server_version = "PortfolioDemo/1.0"

        def _send(
            self,
            status: HTTPStatus,
            content_type: str,
            body: bytes,
            send_body: bool = True,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if send_body:
                self.wfile.write(body)

        def _serve(self, send_body: bool) -> None:
            path = urlsplit(self.path).path
            entry = routes.get(path)
            if entry is None:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    "text/plain; charset=utf-8",
                    not_found,
                    send_body=send_body,
                )
                return
            content_type, body = entry
            self._send(HTTPStatus.OK, content_type, body, send_body=send_body)

        def do_GET(self) -> None:  # noqa: N802
            self._serve(send_body=True)

        def do_HEAD(self) -> None:  # noqa: N802
            self._serve(send_body=False)

        def _reject_write(self) -> None:
            self._send(
                HTTPStatus.METHOD_NOT_ALLOWED,
                "text/plain; charset=utf-8",
                method_not_allowed,
                extra_headers={"Allow": "GET, HEAD"},
            )

        do_POST = _reject_write  # noqa: N815
        do_PUT = _reject_write  # noqa: N815
        do_PATCH = _reject_write  # noqa: N815
        do_DELETE = _reject_write  # noqa: N815

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep default stderr request logging concise and safe.
            super().log_message(format, *args)

    return DemoHandler


def create_server(
    host: str = "0.0.0.0",
    port: int | None = None,
    routes: dict[str, tuple[str, bytes]] | None = None,
) -> ThreadingHTTPServer:
    """Build a configured ``ThreadingHTTPServer`` (no disk I/O per request)."""
    listen_port = get_port() if port is None else port
    table = build_site() if routes is None else routes
    return ThreadingHTTPServer((host, listen_port), make_handler(table))


def run() -> None:
    port = get_port()
    server = create_server(host="0.0.0.0", port=port)
    print(f"Portfolio web demo listening on http://0.0.0.0:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
