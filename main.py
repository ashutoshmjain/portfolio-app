#!/usr/bin/env python3
"""Interactive web demo v2 + Muse app install page for Retirement Portfolio.

Stdlib-only HTTP server importing ``portfolio_calc`` only (never
``portfolio_app`` or ``plugins/medical``). Bundled synthetic John Doe sample
data is loaded once at startup into memory. Visitor edits live strictly in the
browser session and are computed statelessly via ``POST /api/compute``. No disk
writes, no database, no accounts, and no upload endpoint exist.
"""

from __future__ import annotations

from collections import deque
import copy
import csv
import datetime
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import os
from pathlib import Path
import re
import threading
import time
from typing import Any, Callable
from urllib.parse import parse_qs, quote as url_quote, urlsplit
import urllib.request

import portfolio_calc as pc

BASE_DIR = Path(__file__).resolve().parent
SAMPLE_DIR = BASE_DIR / "web_demo" / "sample_data"
STATIC_DIR = BASE_DIR / "web_demo" / "static"

REPO_URL = "https://github.com/ashutoshmjain/portfolio-app"
DEMO_URL = "https://retirement-portfolio.cloud.run/"
BUCKET_DISPLAY = {"Real Estate (home, Zillow)": "Real Estate (home)"}
DEFAULT_PORT = 8080
SNAPSHOT_DATE = datetime.date(2026, 12, 17)
SNAPSHOT_YEAR = SNAPSHOT_DATE.year
SAMPLE_LABEL = "Sample Personas"

DEFAULT_PERSONA_ID = "43"
PERSONA_ORDER = ("32", "43", "58")

# Self-contained cartoon SVG avatars (no external assets, crisp at any DPI):
# 32 = backpack + laptop (Building), 43 = house + family (Near FI),
# 58 = garden + coffee + dog (FI Achieved).
_AVATAR_SVG_32 = (
    '<svg viewBox="0 0 80 80" width="52" height="52" role="img" '
    'aria-label="Cartoon avatar: backpack and laptop">'
    '<circle cx="40" cy="40" r="38" fill="#dbeafe" stroke="#3b82f6" stroke-width="2.5"/>'
    # Backpack behind shoulder
    '<rect x="14" y="34" width="18" height="24" rx="6" fill="#f97316" stroke="#9a3412" stroke-width="1.8"/>'
    '<path d="M18 34 C18 27 28 27 28 34" fill="none" stroke="#9a3412" stroke-width="2"/>'
    '<rect x="17" y="44" width="12" height="8" rx="2" fill="#fed7aa"/>'
    # Person head + hair + smile
    '<circle cx="41" cy="28" r="11" fill="#fde68a" stroke="#92400e" stroke-width="1.6"/>'
    '<path d="M30 26 C31 15 51 15 52 26 C48 21 34 21 30 26 Z" fill="#1e293b"/>'
    '<circle cx="37.5" cy="27.5" r="1.4" fill="#1e293b"/>'
    '<circle cx="44.5" cy="27.5" r="1.4" fill="#1e293b"/>'
    '<path d="M37 32 Q41 35 45 32" fill="none" stroke="#92400e" stroke-width="1.6" stroke-linecap="round"/>'
    # Torso
    '<path d="M27 58 C27 44 55 44 55 58 Z" fill="#2563eb"/>'
    # Open laptop in front
    '<rect x="38" y="46" width="26" height="16" rx="2.5" fill="#1e293b" stroke="#64748b" stroke-width="1.5"/>'
    '<rect x="41" y="49" width="20" height="10" rx="1" fill="#38bdf8"/>'
    '<path d="M35 62 L67 62 L64 65 L38 65 Z" fill="#94a3b8"/>'
    '</svg>'
)

_AVATAR_SVG_43 = (
    '<svg viewBox="0 0 80 80" width="52" height="52" role="img" '
    'aria-label="Cartoon avatar: house and family">'
    '<circle cx="40" cy="40" r="38" fill="#fef3c7" stroke="#d97706" stroke-width="2.5"/>'
    # Cozy house in background
    '<polygon points="40,12 16,32 64,32" fill="#dc2626" stroke="#7f1d1d" stroke-width="1.6" stroke-linejoin="round"/>'
    '<rect x="21" y="32" width="38" height="26" rx="2" fill="#fffbeb" stroke="#b45309" stroke-width="1.6"/>'
    '<rect x="35" y="42" width="10" height="16" rx="1.5" fill="#92400e"/>'
    '<rect x="25" y="36" width="7" height="7" rx="1" fill="#93c5fd" stroke="#1d4ed8" stroke-width="1"/>'
    '<rect x="48" y="36" width="7" height="7" rx="1" fill="#93c5fd" stroke="#1d4ed8" stroke-width="1"/>'
    # Family silhouettes in front (two parents + two kids)
    '<circle cx="24" cy="54" r="5" fill="#f59e0b"/>'
    '<path d="M17 66 C17 59 31 59 31 66 Z" fill="#0f766e"/>'
    '<circle cx="56" cy="54" r="5" fill="#f59e0b"/>'
    '<path d="M49 66 C49 59 63 59 63 66 Z" fill="#0369a1"/>'
    '<circle cx="35" cy="57" r="3.8" fill="#fbbf24"/>'
    '<path d="M30 66 C30 61 40 61 40 66 Z" fill="#7c3aed"/>'
    '<circle cx="45" cy="57" r="3.8" fill="#fbbf24"/>'
    '<path d="M40 66 C40 61 50 61 50 66 Z" fill="#db2777"/>'
    '</svg>'
)

_AVATAR_SVG_58 = (
    '<svg viewBox="0 0 80 80" width="52" height="52" role="img" '
    'aria-label="Cartoon avatar: garden, coffee cup, and dog">'
    '<circle cx="40" cy="40" r="38" fill="#dcfce7" stroke="#16a34a" stroke-width="2.5"/>'
    # Sun + garden hills
    '<circle cx="60" cy="20" r="6" fill="#facc15"/>'
    '<path d="M6 54 Q26 42 46 54 T74 52 L74 70 L6 70 Z" fill="#4ade80"/>'
    # Garden flower
    '<line x1="18" y1="56" x2="18" y2="42" stroke="#15803d" stroke-width="2"/>'
    '<circle cx="18" cy="40" r="4.5" fill="#f43f5e"/>'
    '<circle cx="18" cy="40" r="1.8" fill="#fde047"/>'
    # Steaming coffee mug (left-center)
    '<rect x="27" y="42" width="16" height="16" rx="3" fill="#ffffff" stroke="#78350f" stroke-width="1.8"/>'
    '<path d="M43 45 C48 45 48 54 43 54" fill="none" stroke="#78350f" stroke-width="2"/>'
    '<path d="M31 38 Q30 34 32 31 M36 38 Q35 34 37 31 M40 38 Q39 34 41 31" '
    'fill="none" stroke="#64748b" stroke-width="1.4" stroke-linecap="round"/>'
    # Friendly cartoon dog (right-center)
    '<ellipse cx="57" cy="54" rx="9" ry="7" fill="#d97706" stroke="#78350f" stroke-width="1.5"/>'
    '<circle cx="57" cy="43" r="7.5" fill="#f59e0b" stroke="#78350f" stroke-width="1.5"/>'
    '<ellipse cx="50" cy="43" rx="2.8" ry="5" fill="#92400e"/>'
    '<ellipse cx="64" cy="43" rx="2.8" ry="5" fill="#92400e"/>'
    '<circle cx="54.5" cy="42" r="1.3" fill="#1e293b"/>'
    '<circle cx="59.5" cy="42" r="1.3" fill="#1e293b"/>'
    '<ellipse cx="57" cy="45.5" rx="2" ry="1.4" fill="#1e293b"/>'
    '</svg>'
)

PERSONA_SPECS: dict[str, dict[str, Any]] = {
    "32": {
        "id": "32",
        "name": "Maya Chen",
        "age": 32,
        "stage": "Building",
        "subtitle": "Salary & big mortgage, young kids ahead — building toward FI",
        "avatar_alt": "Maya Chen (age 32, Building): backpack and laptop",
        "avatar_svg": _AVATAR_SVG_32,
    },
    "43": {
        "id": "43",
        "name": "Jordan Rivera",
        "age": 43,
        "stage": "Near FI",
        "subtitle": "Mortgage mostly funded, college near — on track for FI",
        "avatar_alt": "Jordan Rivera (age 43, Near FI): house and family",
        "avatar_svg": _AVATAR_SVG_43,
    },
    "58": {
        "id": "58",
        "name": "Alex Patel",
        "age": 58,
        "stage": "FI Achieved",
        "subtitle": "Mortgage-free, ample true cash — financial independence achieved",
        "avatar_alt": "Alex Patel (age 58, FI Achieved): garden, coffee, and dog",
        "avatar_svg": _AVATAR_SVG_58,
    },
}

MAX_BODY_BYTES = 128 * 1024  # 128 KiB JSON request cap
MAX_LOTS = 100
MAX_HOME_VALUE = 100_000_000_000.0
MAX_TICKER_LEN = 12
TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9._-]{0,11}$")

QUOTE_CACHE_TTL_SECONDS = 15 * 60  # 15 minutes
QUOTE_RATE_LIMIT_MAX = 6
QUOTE_RATE_LIMIT_WINDOW_SECONDS = 5 * 60  # 6 refreshes / 5 min / IP
QUOTE_RATE_LIMIT_MAX_IPS = 500
QUOTE_FETCH_TIMEOUT_SECONDS = 6
MAX_REFRESH_TICKERS = 12

YAHOO_CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range=1d&interval=1d"
)

ALLOWED_ACCOUNT_TYPES = frozenset(
    {"Taxable", "Traditional IRA", "Roth IRA", "HSA", "Cash"}
)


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


def _sample_accounts_from_lots(lots: list[dict[str, Any]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    accounts: list[dict[str, str]] = []
    for lot in lots:
        bank = (lot.get("bank") or "").strip()
        account = (lot.get("account") or "").strip()
        atype = (lot.get("account_type") or "Taxable").strip()
        if account and (bank, account) not in seen:
            seen.add((bank, account))
            accounts.append(
                {"bank": bank, "account": account, "account_type": atype}
            )
    return accounts


def _fmt_drift_pp(pp: float | None) -> str:
    if pp is None:
        return "--"
    if abs(pp) < 1e-9:
        return "+0.00pp"
    if pp < 0:
        return f"-{abs(pp) * 100:.2f}pp"
    return f"+{pp * 100:.2f}pp"


def resolve_persona_id(raw: Any) -> str:
    """Normalize a persona query/body value to '32', '43', or '58' (default '43')."""
    if isinstance(raw, list) and raw:
        raw = raw[0]
    val = str(raw or "").strip()
    return val if val in PERSONA_SPECS else DEFAULT_PERSONA_ID


def load_sample_bundle(
    sample_dir: Path = SAMPLE_DIR,
    persona_id: str | None = None,
) -> dict[str, Any]:
    """Load bundled fictional persona sample files once at startup (read-only)."""
    if persona_id is None:
        pid = DEFAULT_PERSONA_ID
        data_dir = sample_dir
    else:
        pid = resolve_persona_id(persona_id)
        pdir = sample_dir / f"persona-{pid}"
        data_dir = pdir if pdir.is_dir() else sample_dir

    lots_path = data_dir / "portfolio.csv"
    profile_path = data_dir / "profile.json"
    prices_path = sample_dir / "prices_cache.json"
    drift_path = data_dir / "drift_log.csv"

    lots = pc.load_portfolio(str(lots_path))
    profile = pc.load_profile(str(profile_path))
    prices = pc.load_price_cache(str(prices_path))
    price_meta = pc.load_price_cache_meta(str(prices_path))
    drift_start = pc.cached_year_start(str(prices_path), SNAPSHOT_YEAR)
    drift_rows = pc.load_drift_log(str(drift_path))
    drift_baseline = pc.year_baseline(drift_rows, SNAPSHOT_YEAR)
    home_value = _home_value_from_profile(profile)
    as_of = _price_as_of(prices_path)
    accounts = _sample_accounts_from_lots(lots)

    allowed_tickers = frozenset(
        str(k).upper()
        for k in prices.keys()
        if str(k).upper() != "CASH_USD"
    )

    sample_property = ""
    props = profile.get("properties") or []
    if props and isinstance(props[0], dict):
        sample_property = str(props[0].get("address") or "")

    return {
        "persona": dict(PERSONA_SPECS[pid]),
        "lots": lots,
        "profile": profile,
        "prices": prices,
        "yields": price_meta.get("yields") or {},
        "as_of": as_of,
        "price_as_of": {k: as_of for k in prices.keys()},
        "home_value": home_value,
        "home_address": sample_property,
        "drift_rows": drift_rows,
        "drift_start": drift_start,
        "drift_baseline": drift_baseline,
        "accounts": accounts,
        "allowed_tickers": allowed_tickers,
    }


def load_all_personas(sample_dir: Path = SAMPLE_DIR) -> dict[str, dict[str, Any]]:
    """Load all bundled demo personas ('32', '43', '58') into memory."""
    return {pid: load_sample_bundle(sample_dir, pid) for pid in PERSONA_ORDER}


def _finite_number(val: Any, name: str, *, allow_none: bool = False, min_val: float = 0.0) -> float | None:
    if val is None or val == "":
        if allow_none:
            return None
        raise ValueError(f"{name} is required.")
    if isinstance(val, bool):
        raise ValueError(f"{name} must be a number.")
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a valid number.") from exc
    if not math.isfinite(num):
        raise ValueError(f"{name} must be a finite number.")
    if num < min_val:
        raise ValueError(f"{name} cannot be less than {min_val:g}.")
    return num


def validate_and_normalize_state(
    payload: Any, bundle: dict[str, Any]
) -> dict[str, Any]:
    """Validate visitor-supplied sample state JSON for ``/api/compute``."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    raw_lots = payload.get("lots")
    if not isinstance(raw_lots, list):
        raise ValueError("'lots' must be a list.")
    if len(raw_lots) > MAX_LOTS:
        raise ValueError(f"Too many lots (maximum {MAX_LOTS}).")

    sample_accounts = {
        a["account"]: a for a in bundle["accounts"]
    }
    lots: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_lots):
        if not isinstance(item, dict):
            raise ValueError(f"Lot #{idx + 1} must be an object.")
        asset = str(item.get("asset") or "").strip().upper()
        if not asset or not TICKER_RE.match(asset):
            raise ValueError(
                f"Lot #{idx + 1}: invalid ticker {asset!r} "
                f"(use 1–{MAX_TICKER_LEN} letters, digits, '.', '-', or '_')."
            )
        account = str(item.get("account") or "").strip()
        if not account or len(account) > 80:
            raise ValueError(f"Lot #{idx + 1}: account name is required.")
        if account in sample_accounts:
            bank = sample_accounts[account]["bank"]
            default_atype = sample_accounts[account]["account_type"]
        else:
            bank = str(item.get("bank") or "Sample Bank").strip()[:80]
            default_atype = "Cash" if asset == "CASH_USD" else "Taxable"
        atype = pc.normalize_account_type(item.get("account_type") or default_atype)
        if atype not in ALLOWED_ACCOUNT_TYPES:
            raise ValueError(
                f"Lot #{idx + 1}: unsupported account_type {atype!r}."
            )
        shares = _finite_number(
            item.get("shares"), f"Lot #{idx + 1} ({asset}) shares", min_val=0.0
        )
        assert shares is not None
        cost = _finite_number(
            item.get("cost"),
            f"Lot #{idx + 1} ({asset}) cost",
            allow_none=True,
            min_val=0.0,
        )
        sold_date = str(item.get("sold_date") or "").strip()[:10]
        sale_price = _finite_number(
            item.get("sale_price"),
            f"Lot #{idx + 1} ({asset}) sale price",
            allow_none=True,
            min_val=0.0,
        )
        if bool(sold_date) != (sale_price is not None):
            raise ValueError(
                f"Lot #{idx + 1} ({asset}): closed lots require both sold_date and sale_price."
            )
        acquired = str(item.get("acquired") or "").strip()[:10]
        lots.append(
            {
                "bank": bank,
                "account": account,
                "account_type": atype,
                "asset": asset,
                "shares": shares,
                "cost": 1.0 if asset == "CASH_USD" else cost,
                "acquired": acquired,
                "sold_date": sold_date,
                "sale_price": sale_price,
            }
        )

    home_value = _finite_number(
        payload.get("home_value", bundle["home_value"]),
        "Home value",
        min_val=0.0,
    )
    assert home_value is not None
    if home_value > MAX_HOME_VALUE:
        raise ValueError("Home value is unrealistically large.")

    prices = dict(bundle["prices"])
    raw_prices = payload.get("prices")
    if raw_prices is not None:
        if not isinstance(raw_prices, dict):
            raise ValueError("'prices' must be an object when provided.")
        for k, v in raw_prices.items():
            tk = str(k or "").strip().upper()
            if not tk or not TICKER_RE.match(tk) or tk == "CASH_USD":
                continue
            if v is None:
                continue
            pv = _finite_number(v, f"Price for {tk}", min_val=0.0)
            if pv is not None and pv > 0:
                prices[tk] = pv
    prices["CASH_USD"] = 1.0

    price_as_of = dict(bundle["price_as_of"])
    raw_as_of = payload.get("price_as_of")
    if isinstance(raw_as_of, dict):
        for k, v in raw_as_of.items():
            tk = str(k or "").strip().upper()
            if tk and isinstance(v, str):
                price_as_of[tk] = v.strip()[:40]

    return {
        "lots": lots,
        "home_value": home_value,
        "prices": prices,
        "price_as_of": price_as_of,
    }


def compute_view_payload(
    lots: list[dict[str, Any]],
    prices: dict[str, float],
    home_value: float,
    bundle: dict[str, Any],
    price_as_of: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute all demo views via ``portfolio_calc`` and return JSON-safe dict."""
    profile = bundle["profile"]
    # Copy lots so portfolio_calc never mutates caller's objects.
    lots_copy = copy.deepcopy(lots)
    positions = pc.positions_from_lots(lots_copy)
    cost_basis = pc.cost_map_from_lots(lots_copy)
    computed = pc.compute(
        positions,
        prices,
        home_value,
        cost_basis=cost_basis,
        drift_start=bundle["drift_start"],
        drift_baseline=bundle["drift_baseline"],
    )
    spending = pc.spending_capacity(
        profile, lots=lots_copy, prices=prices, today=SNAPSHOT_DATE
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
    liquidity = pc.liquidity_by_bank(lots_copy, prices)
    unlock_59_half = pc.fifty_nine_half(profile.get("date_of_birth", ""))

    # Build drift series with live "today" point from edited state.
    drift = computed["drift"]
    series = [dict(r) for r in bundle["drift_rows"]]
    live_std = (
        drift["standard_total"]
        if drift.get("standard_total") is not None
        else (series[-1]["standard_total"] if series else computed["tnw"])
    )
    live_date = SNAPSHOT_DATE.isoformat()
    live_point = {
        "date": live_date,
        "liquid": computed["liquid"],
        "home": home_value,
        "actual_total": computed["tnw"],
        "standard_total": round(float(live_std), 2),
        "live": True,
    }
    if series and series[-1]["date"] == live_date:
        series[-1] = live_point
    else:
        series.append(live_point)

    ss_monthly = (
        float(profile.get("ss_owner_monthly") or 0)
        + float(profile.get("ss_spouse_monthly") or 0)
    )
    ss_annual = ss_monthly * 12

    as_of_map = dict(bundle["price_as_of"])
    if price_as_of:
        as_of_map.update(price_as_of)

    # Annotated open & closed lots for UI rendering (preserving indices).
    ui_lots: list[dict[str, Any]] = []
    for idx, lot in enumerate(lots_copy):
        asset = lot["asset"]
        is_open = pc.lot_status(lot) == "Open"
        p = 1.0 if asset == "CASH_USD" else prices.get(asset)
        val = None if (not is_open or p is None) else lot["shares"] * p
        raw_bucket = pc.TICKER_BUCKET.get(asset, "Equities")
        bucket = BUCKET_DISPLAY.get(raw_bucket, raw_bucket)
        ui_lots.append(
            {
                "index": idx,
                "bank": lot["bank"],
                "account": lot["account"],
                "account_type": lot["account_type"],
                "asset": asset,
                "bucket": bucket,
                "shares": lot["shares"],
                "cost": lot["cost"],
                "acquired": lot["acquired"],
                "sold_date": lot["sold_date"],
                "sale_price": lot["sale_price"],
                "status": "Open" if is_open else "Closed",
                "price": p,
                "price_fmt": pc.fmt_usd(p) if asset == "CASH_USD" else _fmt_price(p),
                "price_as_of": "static ($1)" if asset == "CASH_USD" else as_of_map.get(asset, "--"),
                "value": val,
                "value_fmt": pc.fmt_usd(val) if is_open else "--",
            }
        )

    bucket_ytd = pc.bucket_ytd_performance(
        lots_copy,
        prices,
        bundle.get("drift_start") or {},
        home_value,
        baseline_home=(bundle.get("drift_baseline") or {}).get("home"),
    )
    view3_fmt = [
        {
            **r,
            "bucket": BUCKET_DISPLAY.get(r["bucket"], r["bucket"]),
            "actual_fmt": pc.fmt_usd(r["actual"]),
            "actual_pct_fmt": pc.fmt_pct(r["actual_pct"]),
            "target_pct_fmt": pc.fmt_pct(r["target_pct"]),
            "target_dollar_fmt": pc.fmt_usd(r["target_dollar"]),
            "deviation_pp_fmt": pc.fmt_pp(r["deviation_pp"]),
            "rebalance_fmt": pc.fmt_usd(r["rebalance"]),
            "deviation_neg": pc.is_negative_figure(pc.fmt_pp(r["deviation_pp"])),
            "rebalance_neg": pc.is_negative_figure(pc.fmt_usd(r["rebalance"])),
            **(bucket_ytd.get(BUCKET_DISPLAY.get(r["bucket"], r["bucket"])) or {
                "ytd_dollar": None, "ytd_dollar_fmt": "—", "ytd_pct": None, "ytd_pct_fmt": "—", "ytd_neg": False
            }),
        }
        for r in computed["view3"]
    ]

    liq_rows: list[dict[str, Any]] = []
    tot_under = 0.0
    tot_over = 0.0
    for key in sorted(liquidity.keys()):
        bank = liquidity[key]
        tot_under += bank["under65"]
        tot_over += bank["over65"]
        accts = []
        for aname in sorted(bank["accounts"].keys()):
            a = bank["accounts"][aname]
            at = a["under"] + a["over"]
            acct_lots = [
                {
                    "asset": lrow["asset"],
                    "label": lrow["label"],
                    "is_cash": lrow["is_cash"],
                    "shares": lrow["shares"],
                    "price": lrow["price"],
                    "price_fmt": "$1" if lrow["is_cash"] else _fmt_price(lrow["price"]),
                    "value": lrow["value"],
                    "value_fmt": pc.fmt_usd(lrow["value"]),
                }
                for lrow in (a.get("lots") or [])
            ]
            accts.append(
                {
                    "account": aname,
                    "under": a["under"],
                    "over": a["over"],
                    "total": at,
                    "under_fmt": pc.fmt_usd(a["under"]),
                    "over_fmt": pc.fmt_usd(a["over"]),
                    "total_fmt": pc.fmt_usd(at),
                    "lots": acct_lots,
                }
            )
        liq_rows.append(
            {
                "display": bank["display"],
                "under65": bank["under65"],
                "over65": bank["over65"],
                "total": bank["total"],
                "under65_fmt": pc.fmt_usd(bank["under65"]),
                "over65_fmt": pc.fmt_usd(bank["over65"]),
                "total_fmt": pc.fmt_usd(bank["total"]),
                "accounts": accts,
            }
        )

    div_summary = pc.dividends_summary(
        lots_copy, prices, profile, fetched_yields=bundle.get("yields")
    )
    _sim = pc._simulate_projection_years(
        profile,
        lots=lots_copy,
        prices=prices,
        home_value=home_value,
        today=SNAPSHOT_DATE,
        live_dividends=div_summary["magi_countable_total"],
    )
    exp_proj = pc.expense_projection(profile, today=SNAPSHOT_DATE, _sim=_sim)
    cap_proj = pc.capacity_projection(lots_copy, prices, home_value, profile, today=SNAPSHOT_DATE, _sim=_sim)
    strc_row = next((r for r in div_summary.get("rows", []) if r.get("ticker") == "STRC"), None)
    if strc_row and strc_row.get("yield_pct") is not None:
        cap_proj["strc_fetched_yield_pct"] = strc_row["yield_pct"]
        cap_proj["strc_fetched_yield_source"] = strc_row.get("yield_source", "fetched")

    # Item 10: One denominator for Liquidity years covered (next-year Net Draw, matching FISCO Liquidity)
    next_yr_net = float(exp_proj["rows"][0]["net_draw"]) if exp_proj.get("rows") else 0.0
    if next_yr_net > 0:
        years_covered = f"{tot_under / next_yr_net:.1f} yrs"
    elif tot_under > 0:
        years_covered = "Full coverage"
    else:
        years_covered = "--"

    _d_pp_raw = drift.get("drift_pp")
    fi_score_obj = pc.fi_score(
        exp_proj,
        cap_proj,
        liquidity_lt=computed["view2"]["lt"],
        drift_pp=(_d_pp_raw * 100.0 if _d_pp_raw is not None else None),
        lots=lots_copy,
        profile=profile,
    )

    # Item 5: Verdict gate — if deterministic liquid depletes before horizon age,
    # never display "On Track" or "FI Achieved"; cap at Building (>=60) or At Risk (<60).
    dep_age = cap_proj.get("depleted_age")
    end_age = cap_proj.get("end_age")
    verdict_gated = False
    verdict_note = ""
    if dep_age is not None and end_age is not None and dep_age < end_age:
        orig_verdict = fi_score_obj["verdict"]
        if orig_verdict in ("On Track", "FI Achieved"):
            fi_score_obj["verdict"] = "Building" if fi_score_obj["score"] >= 60.0 else "At Risk"
            verdict_gated = True
            verdict_note = (
                f"Capped from {orig_verdict} to {fi_score_obj['verdict']}: "
                f"projected liquid savings deplete at age {dep_age}, before horizon age {end_age}."
            )
        else:
            verdict_note = (
                f"Projected liquid savings deplete at age {dep_age} (horizon age {end_age})."
            )
    fi_score_obj["verdict_gated"] = verdict_gated
    fi_score_obj["verdict_note"] = verdict_note
    fi_score_obj["reconciliation_note"] = (
        "FISCO (Financial Independence Score) measures deterministic funding ratios at expected returns; "
        "Monte Carlo stress-tests 1,000 volatile return sequences. A strong FISCO with early depletion "
        "or lower Monte Carlo success highlights sequence-of-returns risk."
    )

    # Item 4: Net worth = Liquid + Home - Mortgage
    exp_in = (profile.get("expense_inputs") or {})
    mortgage_balance = max(0.0, float(exp_in.get("mortgage_balance") or 0.0))
    net_worth = computed["liquid"] + home_value - mortgage_balance
    home_equity = max(0.0, home_value - mortgage_balance)

    # Item 6: Accumulation / Maya assumptions note (flat salary, $0 new savings, $0 post-65 medical)
    tax_in_eff = exp_proj.get("tax_inputs") or {}
    wages_yr = float(tax_in_eff.get("wages_annual") or 0.0)
    wages_end = int(tax_in_eff.get("wages_through_year") or 0)
    accum_assumptions = ""
    if wages_yr > 0:
        accum_assumptions = (
            f"Demo assumptions: flat nominal salary ({pc.fmt_usd(wages_yr)}/yr through {wages_end}, "
            "no raises or bonuses), $0 ongoing savings contributions modeled, and $0 post-65 medical "
            "(Medicare assumed). Real-world salary growth and ongoing savings improve the trajectory."
        )
    else:
        accum_assumptions = (
            "Demo assumptions: retired / no wage income, $0 new savings contributions, "
            "and $0 post-65 medical (Medicare assumed)."
        )

    # Item 7: Liquid-only allocation (4 sleeves over 100% liquid) + Home context
    liq_total = float(computed["liquid"] or 0.0)
    liq_targets = {
        "BTC & related": 15.0 / 80.0,
        "Gold & silver": 15.0 / 80.0,
        "Equities": 35.0 / 80.0,
        "Cash & cash-like": 15.0 / 80.0,
    }
    liquid_allocation = []
    for r in view3_fmt:
        bname = r["bucket"]
        if bname in liq_targets:
            act_v = float(r.get("actual") or 0.0)
            act_p = (act_v / liq_total) if liq_total > 0 else 0.0
            tgt_p = liq_targets[bname]
            dev_pp = (act_p - tgt_p) * 100.0
            liquid_allocation.append({
                "bucket": bname,
                "actual": act_v,
                "actual_fmt": pc.fmt_usd(act_v),
                "actual_pct": act_p,
                "actual_pct_fmt": f"{act_p * 100:.1f}%",
                "target_pct": tgt_p,
                "target_pct_fmt": f"{tgt_p * 100:.1f}%",
                "deviation_pp": dev_pp,
                "deviation_pp_fmt": pc.fmt_pp(dev_pp),
                "deviation_neg": dev_pp < 0,
            })
    home_context = {
        "home_value": home_value,
        "home_value_fmt": pc.fmt_usd(home_value),
        "mortgage_balance": mortgage_balance,
        "mortgage_balance_fmt": pc.fmt_usd(mortgage_balance),
        "home_equity": home_equity,
        "home_equity_fmt": pc.fmt_usd(home_equity),
        "home_equity_pct_nw_fmt": (
            f"{(home_equity / net_worth) * 100:.1f}%" if net_worth > 0 else "--"
        ),
        "note": (
            f"Home value {pc.fmt_usd(home_value)} minus mortgage {pc.fmt_usd(mortgage_balance)} "
            f"= {pc.fmt_usd(home_equity)} home equity (kept separate from spendable liquid allocation)."
        ),
    }

    # Item 8: MAGI arithmetic with MAGI-countable dividends subtracted
    magi_div = float(div_summary.get("magi_countable_total") or 0.0)
    base_other = float(spending.get("other") or 0.0)
    other_incl_div = base_other + magi_div
    ceiling_val = spending.get("ceiling")
    if ceiling_val is not None:
        cap_adj = max(0.0, float(ceiling_val) - other_incl_div)
        realized_val = float(spending.get("realized") or 0.0)
        headroom_adj = cap_adj - realized_val
        magi_total_adj = other_incl_div + realized_val
        realizable_adj = float(spending.get("real_cash") or 0.0) + max(0.0, headroom_adj)
        cap_formula = (
            f"{pc.fmt_usd(ceiling_val)} ceiling − {pc.fmt_usd(base_other)} other income "
            f"− {pc.fmt_usd(magi_div)} MAGI-countable dividends = {pc.fmt_usd(cap_adj)} annual gains cap"
        )
    else:
        cap_adj = cap
        headroom_adj = spending.get("headroom")
        magi_total_adj = spending.get("magi")
        realizable_adj = spending.get("realizable")
        cap_formula = ""

    persona_meta = dict(bundle.get("persona") or PERSONA_SPECS[DEFAULT_PERSONA_ID])
    return {
        "persona": persona_meta,
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "snapshot_year": SNAPSHOT_YEAR,
        "home_value": home_value,
        "home_value_fmt": pc.fmt_usd(home_value),
        "mortgage_balance": mortgage_balance,
        "mortgage_balance_fmt": pc.fmt_usd(mortgage_balance),
        "home_equity": home_equity,
        "home_equity_fmt": pc.fmt_usd(home_equity),
        "home_address": bundle["home_address"],
        "liquid": computed["liquid"],
        "liquid_fmt": pc.fmt_usd(computed["liquid"]),
        "tnw": computed["tnw"],
        "tnw_fmt": pc.fmt_usd(computed["tnw"]),
        "net_worth": net_worth,
        "net_worth_fmt": pc.fmt_usd(net_worth),
        "assumptions_note": accum_assumptions,
        "cards": [
            {**c, "neg": pc.is_negative_figure(c["value"])}
            for c in cards
        ],
        "fi_score": fi_score_obj,
        "fisco_share": pc.fisco_share_payload(
            fi_score_obj,
            display_name=persona_meta.get("name") or "",
            as_of=SNAPSHOT_DATE,
            demo_url=DEMO_URL,
        ),
        "view3": view3_fmt,
        "liquid_allocation": liquid_allocation,
        "home_context": home_context,
        "drift": {
            **drift,
            "baseline_date": (bundle["drift_baseline"] or {}).get("date", "--"),
            "baseline_total_fmt": pc.fmt_usd(drift["baseline_total"]),
            "today_total_fmt": pc.fmt_usd(drift["today_total"]),
            "standard_total_fmt": pc.fmt_usd(drift["standard_total"]),
            "actual_ytd_fmt": pc.fmt_pct(drift["actual_ytd"]),
            "standard_ytd_fmt": pc.fmt_pct(drift["standard_ytd"]),
            "drift_pp_fmt": _fmt_drift_pp(drift["drift_pp"]),
            "drift_pp_neg": pc.is_negative_figure(_fmt_drift_pp(drift["drift_pp"])),
            "drift_dollar_fmt": pc.fmt_usd(drift["drift_dollar"]),
        },
        "drift_series": series,
        "drift_chart": pc.drift_chart_series(
            bundle["drift_rows"],
            year=SNAPSHOT_YEAR,
            today_standard_total=drift.get("standard_total"),
            today_date=live_date,
            today_actual_total=computed["tnw"],
        ),
        "spending": {
            **spending,
            "ss_annual": ss_annual,
            "ss_annual_fmt": pc.fmt_usd(ss_annual),
            "before65_fmt": pc.fmt_usd(spending["before65"]),
            "under65_fmt": pc.fmt_usd(spending["under65"]),
            "after65_base_fmt": pc.fmt_usd(spending["after65_base"]),
            "ira_fmt": pc.fmt_usd(spending["ira"]),
            "after65_allin_fmt": pc.fmt_usd(spending["after65_allin"]),
            "realizable": realizable_adj,
            "realizable_fmt": pc.fmt_usd(realizable_adj),
            "real_cash_fmt": pc.fmt_usd(spending["real_cash"]),
            "cap": cap_adj,
            "cap_fmt": pc.fmt_usd(cap_adj),
            "cap_formula": cap_formula,
            "cap_note": profile.get("cap_note") or "",
            "ceiling_fmt": pc.fmt_usd(spending["ceiling"]),
            "other": base_other,
            "other_fmt": pc.fmt_usd(base_other),
            "magi_dividends": magi_div,
            "magi_dividends_fmt": pc.fmt_usd(magi_div),
            "other_incl_div": other_incl_div,
            "other_incl_div_fmt": pc.fmt_usd(other_incl_div),
            "realized_fmt": pc.fmt_usd(spending["realized"]),
            "headroom": headroom_adj,
            "headroom_fmt": pc.fmt_usd(headroom_adj),
            "headroom_neg": pc.is_negative_figure(pc.fmt_usd(headroom_adj)),
            "magi": magi_total_adj,
            "magi_fmt": pc.fmt_usd(magi_total_adj),
            "agi_total_fmt": pc.fmt_usd(spending["agi_total"]),
            "agi_threshold_fmt": pc.fmt_usd(spending["agi_threshold"]),
        },
        "liquidity": {
            "unlock_59_half": unlock_59_half,
            "banks": liq_rows,
            "total_under_fmt": pc.fmt_usd(tot_under),
            "total_over_fmt": pc.fmt_usd(tot_over),
            "total_liquid_fmt": pc.fmt_usd(tot_under + tot_over),
            "years_covered": years_covered,
            "denominator_fmt": pc.fmt_usd(next_yr_net),
            "denominator_label": "next-year Net Draw",
        },
        "lots": ui_lots,
        "dividends": div_summary,
        "prices": {k: v for k, v in prices.items() if k != "CASH_USD"},
        "price_as_of": as_of_map,
        "accounts": bundle["accounts"],
        "allowed_tickers": sorted(bundle["allowed_tickers"]),
        "expenses": exp_proj,
        "capacity": cap_proj,
        "settings_v2": pc.export_settings_v2(profile),
    }


def _fmt_price(val: float | None) -> str:
    if val is None:
        return "--"
    if val >= 1000:
        return f"${val:,.0f}"
    return f"${val:,.2f}"


# ---------------- Quote fetching, caching & rate limiting ----------------

QuoteFetcher = Callable[[str], tuple[float, str]]


def fetch_yahoo_quote(
    ticker: str, timeout: int = QUOTE_FETCH_TIMEOUT_SECONDS
) -> tuple[float, str]:
    """Fetch a single quote via Yahoo Finance v8 chart API (stdlib urllib)."""
    symbol = pc.YAHOO.get(ticker, ticker)
    url = YAHOO_CHART_URL.format(symbol=url_quote(symbol, safe=""))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; PortfolioDemo/2.0)",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.load(resp)
    result = (payload or {}).get("chart", {}).get("result") or []
    if not result:
        raise ValueError(f"No chart result for {symbol}")
    meta = result[0].get("meta") or {}
    price = meta.get("regularMarketPrice")
    if not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0:
        raise ValueError(f"Missing regularMarketPrice for {symbol}")
    ts = meta.get("regularMarketTime")
    if isinstance(ts, (int, float)) and ts > 0:
        as_of = datetime.datetime.fromtimestamp(
            ts, tz=datetime.timezone.utc
        ).strftime("%Y-%m-%d %H:%M UTC")
    else:
        as_of = datetime.datetime.now(tz=datetime.timezone.utc).strftime(
            "%Y-%m-%d %H:%M UTC"
        )
    return round(float(price), 4), as_of


class QuoteService:
    """In-memory TTL cache + per-IP rate limiter for allowed sample tickers."""

    def __init__(
        self,
        allowed_tickers: frozenset[str],
        fetcher: QuoteFetcher = fetch_yahoo_quote,
        ttl_seconds: int = QUOTE_CACHE_TTL_SECONDS,
        rate_max: int = QUOTE_RATE_LIMIT_MAX,
        rate_window_seconds: int = QUOTE_RATE_LIMIT_WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.allowed_tickers = allowed_tickers
        self.fetcher = fetcher
        self.ttl_seconds = ttl_seconds
        self.rate_max = rate_max
        self.rate_window_seconds = rate_window_seconds
        self.clock = clock
        self._lock = threading.Lock()
        # ticker -> (price, as_of, monotonic_ts)
        self._cache: dict[str, tuple[float, str, float]] = {}
        # client_ip -> deque[monotonic_ts]
        self._hits: dict[str, deque[float]] = {}

    def check_rate_limit(self, client_ip: str) -> tuple[bool, int]:
        now = self.clock()
        cutoff = now - self.rate_window_seconds
        with self._lock:
            if (
                client_ip not in self._hits
                and len(self._hits) >= QUOTE_RATE_LIMIT_MAX_IPS
            ):
                # Evict stale entries first.
                stale = [
                    ip for ip, dq in self._hits.items() if not dq or dq[-1] < cutoff
                ]
                for ip in stale:
                    del self._hits[ip]
                if len(self._hits) >= QUOTE_RATE_LIMIT_MAX_IPS:
                    oldest = next(iter(self._hits))
                    del self._hits[oldest]
            dq = self._hits.setdefault(client_ip, deque())
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.rate_max:
                retry = max(1, int(math.ceil(dq[0] + self.rate_window_seconds - now)))
                return False, retry
            dq.append(now)
            return True, 0

    def refresh(
        self,
        requested_tickers: list[str] | None,
        fallback_prices: dict[str, float],
        fallback_as_of: dict[str, str],
        client_ip: str,
    ) -> tuple[HTTPStatus, dict[str, Any]]:
        allowed_ok, retry_after = self.check_rate_limit(client_ip)
        if not allowed_ok:
            return HTTPStatus.TOO_MANY_REQUESTS, {
                "status": "rate_limited",
                "source": "Yahoo Finance chart API",
                "error": (
                    f"Refresh rate limit reached ({self.rate_max} per "
                    f"{self.rate_window_seconds // 60} min). "
                    f"Try again in {retry_after}s. Last prices kept."
                ),
                "retry_after": retry_after,
            }

        if requested_tickers is None:
            candidates = sorted(self.allowed_tickers)
        else:
            seen: set[str] = set()
            candidates = []
            for t in requested_tickers:
                tk = str(t or "").strip().upper()
                if tk and tk != "CASH_USD" and tk not in seen:
                    seen.add(tk)
                    candidates.append(tk)

        skipped = sorted(t for t in candidates if t not in self.allowed_tickers)
        to_fetch = [t for t in candidates if t in self.allowed_tickers][
            :MAX_REFRESH_TICKERS
        ]
        if not to_fetch:
            to_fetch = sorted(self.allowed_tickers)[:MAX_REFRESH_TICKERS]

        now = self.clock()
        prices = dict(fallback_prices)
        as_of = dict(fallback_as_of)
        updated: list[str] = []
        cached: list[str] = []
        errors: list[str] = []

        for tk in to_fetch:
            with self._lock:
                entry = self._cache.get(tk)
            if entry is not None and (now - entry[2]) < self.ttl_seconds:
                prices[tk] = entry[0]
                as_of[tk] = entry[1]
                cached.append(tk)
                continue
            try:
                p, ts_str = self.fetcher(tk)
                with self._lock:
                    self._cache[tk] = (p, ts_str, now)
                prices[tk] = p
                as_of[tk] = ts_str
                updated.append(tk)
            except Exception as exc:  # noqa: BLE001 - honest failure reporting
                errors.append(f"{tk}: {type(exc).__name__}")

        if updated and not errors:
            status = "ok"
            msg = (
                f"Refreshed {len(updated)} quote(s) from Yahoo Finance chart API "
                f"({', '.join(updated)})."
            )
            if cached:
                msg += f" {len(cached)} served from 15-min cache ({', '.join(cached)})."
        elif cached and not updated and not errors:
            status = "cached"
            msg = (
                f"Quotes served from 15-min server cache ({', '.join(cached)}). "
                "Each row shows its exact as-of time."
            )
        elif (updated or cached) and errors:
            status = "partial"
            msg = (
                f"Partial refresh: updated/cached {len(updated) + len(cached)}, "
                f"failed {len(errors)} ({'; '.join(errors)}). "
                "Failed tickers kept their last-known prices."
            )
        else:
            status = "error"
            msg = (
                f"Quote refresh failed ({'; '.join(errors)}). "
                "Keeping last-known prices — check each ticker's as-of time. "
                "No prices were fabricated."
            )

        if skipped:
            msg += (
                f" Skipped non-sample ticker(s): {', '.join(skipped)} "
                "(live quotes are restricted to the bundled sample tickers)."
            )

        return HTTPStatus.OK, {
            "status": status,
            "source": "Yahoo Finance chart API",
            "message": msg,
            "prices": {k: v for k, v in prices.items() if k != "CASH_USD"},
            "price_as_of": as_of,
            "updated": updated,
            "cached": cached,
            "skipped": skipped,
            "errors": errors,
        }


def home_estimate_response(bundle: dict[str, Any]) -> dict[str, Any]:
    """Return honest unavailable response: no public no-key AVM exists."""
    return {
        "available": False,
        "status": "unavailable",
        "source": "None (no public no-key AVM)",
        "address": bundle["home_address"],
        "price": None,
        "message": (
            "No public, no-key home estimate API is available (Zillow and Redfin "
            "are not scraped, RentCast requires an API key, and the sample address "
            f"'{bundle['home_address']}' is fictional). No estimate was fabricated — "
            "edit the Home Value field in the Holdings section directly to test "
            "different values, or configure your own source in your private Muse Space."
        ),
    }


# ---------------- HTML rendering ----------------


def _esc(text: Any) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def _safe_json_for_script(obj: Any) -> str:
    return json.dumps(obj).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _guide_note_html(text: str, section_id: str) -> str:
    """Collapsible plain-language guide paragraph (open on desktop, collapsible on phone)."""
    return (
        f'<details class="guide-note" data-guide="{_esc(section_id)}" open>'
        '<summary class="guide-summary">Guide: how to read this</summary>'
        f"<p>{text}</p>"
        "</details>"
    )


def _render_guide_panel() -> str:
    """Render the left-panel Live Guide quest checklist (client-side only)."""
    quests = (
        (
            "q-qty",
            "#sec-holdings",
            "Change a share quantity",
            "watch net worth, allocation, and spending move together.",
        ),
        (
            "q-break",
            "#sec-allocation",
            "Break the allocation on purpose",
            "make one bucket heavy, read deviation and rebalance dollars.",
        ),
        (
            "q-drift",
            "#sec-drift",
            "Toggle Show standard",
            "beat the plan or ride the market?",
        ),
        (
            "q-refresh",
            "#btn-refresh",
            "Refresh quotes",
            "real prices, as-of times, today&rsquo;s drift point moves.",
        ),
        (
            "q-home",
            "#input-home-value",
            "Edit the home value",
            "net worth moves, liquid total does not. That difference is the lesson.",
        ),
        (
            "q-home-est",
            "#btn-home-est",
            "Fetch home estimate",
            "see the honest unavailable message; no fake numbers, ever.",
        ),
        (
            "q-reset",
            "#btn-reset",
            "Reset to sample",
            "the sandbox forgives everything.",
        ),
    )
    items_html = []
    for idx, (qid, target, title, obs) in enumerate(quests, start=1):
        items_html.append(
            f'<li class="quest-item" id="{qid}" data-quest="{qid}">'
            f'<a href="{target}" class="quest-link" data-target="{target}">'
            f'<span class="quest-check" aria-hidden="true">&#9744;</span>'
            f'<span class="quest-body"><strong>{idx}. {title}</strong> &mdash; {obs}</span>'
            "</a>"
            "</li>"
        )
    return f"""
      <section class="guide-panel" id="guide-panel" aria-label="Live guide quests">
        <div class="guide-head">
          <div>
            <div class="guide-title">Live guide</div>
            <div class="guide-progress" id="guide-progress">0 / 7 done</div>
          </div>
          <button type="button" class="btn btn-sm btn-ghost" id="btn-dismiss-guide"
                  aria-label="Dismiss live guide">Dismiss</button>
        </div>
        <p class="guide-intro">Learn by trying. Skip any step &mdash; no score, no timer, session only.</p>
        <ol class="quest-list" id="quest-list">
          {''.join(items_html)}
        </ol>
        <div class="quest-final" id="quest-final">
          <div class="quest-final-title">Final quest: Now make it yours</div>
          <p class="quest-final-desc">
            Paste one prompt into your Meta Muse main chat to build a private Space matching this
            demo&rsquo;s layout
            (<a href="{_esc(DEMO_URL)}" target="_blank" rel="noopener noreferrer">reference</a>).
          </p>
          <a class="btn btn-primary btn-sm quest-final-cta" href="/install#paste-prompt">Open Meta Muse paste prompt</a>
        </div>
      </section>
      <button type="button" class="btn btn-sm btn-reopen-guide hidden" id="btn-reopen-guide"
              aria-expanded="false" aria-controls="guide-panel">
        Live guide (0 / 7)
      </button>
    """


def _render_shell(
    title: str,
    active: str,
    body_html: str,
    extra_nav: str = "",
    sidebar_extra: str = "",
    include_js: bool = False,
) -> str:
    demo_cls = ' class="active"' if active == "demo" else ""
    install_cls = ' class="active"' if active == "install" else ""
    script_tag = (
        '\n  <script src="/static/mc.js" defer></script>'
        '\n  <script src="/static/app.js" defer></script>'
        if include_js else ""
    )
    theme_init = (
        "<script>(function(){try{"
        "var p=localStorage.getItem('portfolio_demo_theme')||'auto';"
        "if(p!=='light'&&p!=='dark'&&p!=='auto')p='auto';"
        "var t=(p==='auto')"
        "?(window.matchMedia&&window.matchMedia('(prefers-color-scheme: light)').matches?'light':'dark')"
        ":p;"
        "document.documentElement.setAttribute('data-theme',t);"
        "document.documentElement.setAttribute('data-theme-pref',p);"
        "var n=localStorage.getItem('portfolio_demo_nav')||'expanded';"
        "if(n!=='collapsed'&&n!=='expanded')n='expanded';"
        "document.documentElement.setAttribute('data-nav',n);"
        "}catch(e){document.documentElement.setAttribute('data-theme','dark');}})();</script>"
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)} — FI Math (FIMA)</title>
  {theme_init}
  <link rel="stylesheet" href="/static/style.css">{script_tag}
</head>
<body>
  <div class="shell">
    <aside class="sidebar" id="sidebar-nav" aria-label="Primary navigation">
      <div class="brand-row">
        <div class="brand-text">
          <div class="brand">FI Math (FIMA)</div>
          <div class="brand-sub">FI Math rolling calculator &middot; live demo</div>
        </div>
        <div class="theme-control">
          <label class="sr-only" for="theme-select">Color theme</label>
          <select id="theme-select" class="theme-select" aria-label="Color theme">
            <option value="auto" selected>Theme: Auto</option>
            <option value="light">Theme: Light</option>
            <option value="dark">Theme: Dark</option>
          </select>
          <button type="button" id="btn-nav-toggle" class="btn-icon" aria-expanded="true" aria-controls="sidebar-nav" title="Collapse navigation" aria-label="Collapse navigation">&laquo;</button>
        </div>
      </div>
      <nav class="nav">
        <a href="/"{demo_cls}>Overview</a>
        {extra_nav}
        <a href="/install"{install_cls}>Install FI Math</a>
      </nav>
      {sidebar_extra}
      <div class="sidebar-foot">
        Interactive sandbox on synthetic <strong>{_esc(SAMPLE_LABEL)}</strong>.<br>
        Edits stay in this browser tab only &mdash; no accounts, uploads, or database.<br>
        <a href="{_esc(REPO_URL)}" target="_blank" rel="noopener noreferrer">GitHub repository</a>
      </div>
    </aside>
    <div class="content-wrap">
      <div class="collapsed-bar" id="collapsed-bar" aria-label="Collapsed navigation bar">
        <button type="button" id="btn-nav-reopen" class="btn btn-sm" aria-expanded="false" aria-controls="sidebar-nav" title="Show navigation">&#9776; Menu</button>
        <span class="collapsed-brand">FI Math rolling calculator &middot; live demo</span>
        <select id="theme-select-collapsed" class="theme-select" aria-label="Color theme">
          <option value="auto" selected>Theme: Auto</option>
          <option value="light">Theme: Light</option>
          <option value="dark">Theme: Dark</option>
        </select>
      </div>
      <main class="content">
        <div class="demo-banner" role="note">
          <strong>SANDBOX SAMPLE DATA &mdash; {_esc(SAMPLE_LABEL).upper()}:</strong>
          Fictional sample portfolios (snapshot {_esc(SNAPSHOT_DATE.isoformat())}). Edits stay in this browser tab only and reset on reload; Refresh quotes fetches live Yahoo prices for sample tickers without saving anything. Want the private desktop app? See <a href="/install">Install FI Math</a>.
        </div>
        <div id="status-stack" class="status-stack" aria-live="polite"></div>
        {body_html}
      </main>
    </div>
  </div>
</body>
</html>
"""


def _render_persona_switcher(
    active_id: str, persona_summaries: list[dict[str, Any]]
) -> str:
    cards_html = []
    for p in persona_summaries:
        pid = p["id"]
        is_active = pid == active_id
        cls = "persona-card active" if is_active else "persona-card"
        verdict = p.get("verdict") or p.get("stage") or ""
        score = p.get("score")
        score_txt = f"{score:.1f}" if isinstance(score, (int, float)) else ""
        pill_cls = (
            "fi-pill-ok"
            if isinstance(score, (int, float)) and score >= 90
            else "fi-pill-track"
            if isinstance(score, (int, float)) and score >= 75
            else "fi-pill-warn"
        )
        cards_html.append(
            f'<button type="button" class="{cls}" data-persona="{_esc(pid)}" '
            f'aria-pressed="{"true" if is_active else "false"}">'
            f'<span class="persona-avatar">{p["avatar_svg"]}</span>'
            f'<span class="persona-meta">'
            f'<span class="persona-name">{_esc(p["name"])} &middot; Age {_esc(str(p["age"]))}</span>'
            f'<span class="persona-stage">{_esc(p["stage"])}</span>'
            f'<span class="persona-verdict {pill_cls}">{_esc(verdict)}'
            f'{(" &middot; " + _esc(score_txt)) if score_txt else ""}</span>'
            f"</span>"
            f"</button>"
        )
    return (
        '<section class="persona-switcher" id="persona-switcher" '
        'aria-label="Demo personas">'
        '<div class="persona-switcher-label">Choose a sample persona</div>'
        f'<div class="persona-switcher-grid">{"".join(cards_html)}</div>'
        "</section>"
    )


def render_demo_page(
    bundle: dict[str, Any],
    persona_summaries: list[dict[str, Any]] | None = None,
) -> str:
    """Render interactive v2 demo page with initial server-computed payload."""
    initial = compute_view_payload(
        bundle["lots"],
        bundle["prices"],
        bundle["home_value"],
        bundle,
        bundle["price_as_of"],
    )
    active_persona = initial["persona"]
    active_pid = active_persona["id"]
    if persona_summaries is None:
        persona_summaries = [
            {
                **PERSONA_SPECS[pid],
                "score": initial["fi_score"]["score"] if pid == active_pid else None,
                "verdict": (
                    initial["fi_score"]["verdict"]
                    if pid == active_pid
                    else PERSONA_SPECS[pid]["stage"]
                ),
            }
            for pid in PERSONA_ORDER
        ]
    payload_json = _safe_json_for_script(initial)

    extra_nav = """
        <a class="nav-sub" href="#sec-fi-score">FISCO</a>
        <a class="nav-sub" href="#sec-expenses">Expenses</a>
        <a class="nav-sub" href="#sec-capacity">Capacity</a>
        <a class="nav-sub" href="#sec-liquidity">Liquidity</a>
        <a class="nav-sub" href="#sec-holdings">Holdings</a>
        <a class="nav-sub" href="#sec-dividends">Dividends</a>
        <a class="nav-sub" href="#sec-allocation">Allocation</a>
        <a class="nav-sub" href="#sec-drift">Drift</a>
        <a class="nav-sub" href="#sec-magi">MAGI</a>
        <a class="nav-sub" href="#sec-upload">Upload</a>
        <a class="nav-sub" href="#sec-backup">Backup</a>
        <a class="nav-sub" href="#sec-how">How This Works</a>
    """

    acct_options = "".join(
        f'<option value="{_esc(a["account"])}">'
        f'{_esc(a["bank"])} &mdash; {_esc(a["account"])} ({_esc(a["account_type"])})'
        "</option>"
        for a in bundle["accounts"]
    )
    ticker_hints = ", ".join(sorted(bundle["allowed_tickers"]) + ["Cash (USD)"])
    switcher_html = _render_persona_switcher(active_pid, persona_summaries)
    horizon_age = initial["capacity"]["end_age"]
    fam_size = bundle["profile"].get("family_size") or 2

    # Build 3-persona comparison rows (Item 13)
    compare_rows_list = []
    for p in persona_summaries:
        sc = p.get("score")
        sc_str = f"{sc:.1f}" if isinstance(sc, (int, float)) else "--"
        compare_rows_list.append(
            "<tr>"
            f"<td><strong>{_esc(p['name'])}</strong> (age {_esc(str(p['age']))})</td>"
            f'<td class="num">{_esc(str(p.get("horizon") or 75))}</td>'
            f'<td class="num">{_esc(p.get("net_worth_fmt") or "--")}</td>'
            f'<td class="num">{_esc(p.get("liquid_fmt") or "--")}</td>'
            f'<td class="num">{_esc(p.get("mortgage_balance_fmt") or "$0")}</td>'
            f'<td class="num"><strong>{_esc(sc_str)}</strong> &middot; {_esc(p.get("verdict") or p.get("stage") or "")}</td>'
            f'<td>{_esc(p.get("subtitle") or "")}</td>'
            "</tr>"
        )
    compare_rows_html = "".join(compare_rows_list)

    verdict_note_html = (
        f'<div class="demo-banner" id="demo-fisco-verdict-note" role="note">{_esc(initial["fi_score"]["verdict_note"])}</div>'
        if initial["fi_score"].get("verdict_note")
        else '<div class="demo-banner hidden" id="demo-fisco-verdict-note" role="note"></div>'
    )

    # Exact app panel order:
    # Overview -> FISCO -> Expenses -> Capacity -> Liquidity -> Holdings ->
    # Dividends -> Allocation -> Drift -> MAGI -> Upload -> Backup -> How This Works.
    body = f"""
      {switcher_html}
      <div class="page-header" id="sec-overview" data-panel="overview">
        <div class="page-header-left">
          <div class="ov-persona-row">
            <span class="ov-persona-avatar" id="ov-persona-avatar">{active_persona['avatar_svg']}</span>
            <div>
              <h1>Net worth &mdash; <span id="hdr-tnw">{_esc(initial['net_worth_fmt'])}</span></h1>
              <div class="ov-persona-tag" id="ov-persona-tag">{_esc(active_persona['name'])} (age {_esc(str(active_persona['age']))}) &middot; {_esc(active_persona['stage'])} &middot; horizon age {_esc(str(horizon_age))} &middot; Liquid + Home &minus; Mortgage</div>
            </div>
          </div>
        </div>
        <div class="action-bar">
          <button type="button" class="btn btn-primary" id="btn-refresh">Refresh quotes</button>
          <button type="button" class="btn" id="btn-home-est">Fetch home estimate</button>
          <button type="button" class="btn btn-ghost" id="btn-reset">Reset to sample</button>
        </div>
      </div>
      <p class="header-sub" id="hdr-sub">
        Sample persona: {_esc(active_persona['name'])} (age {_esc(str(active_persona['age']))}, family of {_esc(str(fam_size))}, horizon age {_esc(str(horizon_age))}) &middot;
        {_esc(active_persona['subtitle'])} &middot;
        Sample snapshot {_esc(SNAPSHOT_DATE.isoformat())} &middot;
        Sandbox only (never executes trades or saves edits).
      </p>
      <div class="rolling-banner" id="demo-rolling-banner" role="note">
        <strong>A rolling tracker, not a lifetime forecast</strong> &mdash; FI Math &mdash; rolling calculator. Horizon: minimum age 75, then rolls two decades ahead (age + 20): 30 &rarr; 75, 59 &rarr; 79, 70 &rarr; 90, 79 &rarr; 99.
      </div>
      {_guide_note_html("One number first: Net worth = Liquid + Home &minus; Mortgage. The home is real wealth but it does not pay grocery bills, so the app never lets it hide inside Liquid. Every figure is computed live from sample holdings &mdash; edit a quantity and watch this page move.", "overview")}

      <section class="cards" id="cards-grid" aria-label="Key figures">
        <div class="card">
          <div class="card-title">Liquid</div>
          <div class="card-value">{_esc(initial['liquid_fmt'])}</div>
          <div class="card-detail">spendable + IRA liquid holdings</div>
        </div>
        <div class="card">
          <div class="card-title">Home</div>
          <div class="card-value">{_esc(initial['home_value_fmt'])}</div>
          <div class="card-detail">{_esc(bundle['home_address'])}</div>
        </div>
        <div class="card">
          <div class="card-title">Mortgage</div>
          <div class="card-value">{_esc(initial['mortgage_balance_fmt'])}</div>
          <div class="card-detail">netted from Net worth (Home equity {_esc(initial['home_equity_fmt'])})</div>
        </div>
        <div class="card">
          <div class="card-title">Medi-Cal gains headroom</div>
          <div class="card-value">{_esc(initial['spending']['headroom_fmt'])}</div>
          <div class="card-detail">of the {_esc(initial['spending']['cap_fmt'])} annual gains cap (dividends subtracted)</div>
        </div>
        <div class="card">
          <div class="card-title">Drift YTD</div>
          <div class="card-value">{_esc(initial['drift']['drift_pp_fmt'])}</div>
          <div class="card-detail">actual {_esc(initial['drift']['actual_ytd_fmt'])} vs STANDARD {_esc(initial['drift']['standard_ytd_fmt'])} (+ ahead, &minus; behind)</div>
        </div>
      </section>

      <div id="demo-ov-fi-score" class="fi-score-summary" aria-label="FISCO (Financial Independence Score) summary">
        <div class="fi-score-big">{_esc(str(initial['fi_score']['score']))}<span class="fi-score-denom">/100</span></div>
        <div class="fi-score-meta">
          <div class="fi-score-verdict">FISCO (Financial Independence Score) &mdash; {_esc(initial['fi_score']['verdict'])}</div>
          <div class="fi-definition" style="margin:0">{_esc(initial['fi_score']['definition'])}</div>
          <span class="fi-mc-badge" id="demo-ov-mc-badge">Monte Carlo confidence badge</span>
          <a href="#sec-fi-score">See FISCO breakdown &rarr;</a> &middot; <a href="#fisco-explained">FISCO Explained</a>
        </div>
      </div>

      <section class="panel" id="sec-fi-score" data-panel="fi_score" aria-label="FISCO">
        <h2>FISCO</h2>
        <p class="fi-definition">{_esc(initial['fi_score']['definition'])}</p>
        <p class="panel-note" id="demo-fi-score-sub">
          10 weighted items totaling 100 &mdash; deterministic funding score over rolling horizon max(75, age + 20).
        </p>
        {verdict_note_html}
        <p class="footer-note" id="demo-fisco-reconcile">{_esc(initial['fi_score']['reconciliation_note'])}</p>
        <div id="demo-fi-score-list" class="fi-score-list"></div>
        <div id="fisco-share-wrap" class="fisco-share-wrap" aria-label="Shareable FISCO score card" style="margin-top:14px">
          <div id="fisco-share-card" class="fisco-share-card"></div>
          <div class="action-bar" style="margin-top:8px">
            <button type="button" class="btn btn-primary btn-sm" id="btn-fisco-download-png">Download PNG</button>
            <button type="button" class="btn btn-sm" id="btn-fisco-copy-png">Copy image</button>
            <span class="muted small-text" id="fisco-share-msg">Score-only card &mdash; never includes dollar amounts, holdings, income, or spending.</span>
          </div>
        </div>
        <div class="demo-banner" id="demo-not-advice" role="note" style="margin-top:12px">
          <strong>Planning estimates only &mdash; not financial, tax, legal, or investment advice.</strong>
          All figures below use fictional sample personas with fixed growth, inflation, and tax assumptions.
          <a href="#fisco-explained">Read FISCO Explained &rarr;</a>
        </div>
        <details class="guide-note" id="persona-compare-details" open style="margin-top:10px">
          <summary>Compare all three sample personas &amp; assumptions</summary>
          <div class="table-wrap" style="margin-top:8px">
            <table id="persona-compare-table">
              <thead>
                <tr>
                  <th>Persona</th>
                  <th class="num">Horizon age</th>
                  <th class="num">Net worth</th>
                  <th class="num">Liquid</th>
                  <th class="num">Mortgage</th>
                  <th class="num">FISCO &amp; Verdict</th>
                  <th>Key assumptions</th>
                </tr>
              </thead>
              <tbody>{compare_rows_html}</tbody>
            </table>
          </div>
        </details>
      </section>

      <section class="panel" id="sec-expenses" data-panel="expenses" aria-label="Expense projection">
        <h2>Expenses</h2>
        <p class="panel-note" id="demo-exp-summary">
          Expense Projection &middot; Six categories (Living, Travel, Education for sample children ages 18&ndash;21, Medical until 65/Medicare, Property tax &mdash; all inflated 6%/yr &mdash; plus optional fixed-nominal Mortgage P&amp;I, never inflated) + grossed-up federal &amp; California Tax (tax brackets indexed 3%/yr, separate from expense inflation) over rolling horizon max(75, age + 20). Age-65 row highlighted.
        </p>
        <p class="footer-note" id="demo-exp-assumptions">{_esc(initial['assumptions_note'])}</p>
        <p class="footer-note" id="demo-mort-summary"></p>
        <div class="chart-wrap" id="demo-exp-chart"></div>
        <div class="table-wrap" style="max-height:340px;overflow-y:auto">
          <table>
            <thead>
              <tr>
                <th>Year</th>
                <th class="num">Age</th>
                <th class="num">Living</th>
                <th class="num">Travel</th>
                <th class="num">Education</th>
                <th class="num">Medical</th>
                <th class="num">Property tax</th>
                <th class="num">Mortgage</th>
                <th class="num">Other income</th>
                <th class="num">Tax</th>
                <th class="num">Gross incl. tax</th>
                <th class="num">Net Draw</th>
              </tr>
            </thead>
            <tbody id="demo-exp-body"></tbody>
          </table>
        </div>
      </section>

      <section class="panel" id="sec-capacity" data-panel="capacity" aria-label="Capacity and Monte Carlo">
        <h2>Capacity</h2>
        <p class="panel-note">
          Capacity &amp; Monte Carlo &middot; Five buckets grow (BTC 8% &middot; Gold 2% &middot; Equities 6% &middot; Cash 0% idle + STRC 10% ROC assumption &middot; Home 2%, home never drawn; remaining mortgage balance netted from Net worth), yearly rebalance to STANDARD, taxable first, RMD on prior year-end IRA balance (IRS basis) starting at age 75.
        </p>
        <p class="footer-note" id="demo-cap-assumptions">{_esc(initial['assumptions_note'])}</p>
        <p class="footer-note" id="demo-strc-note"></p>
        <div class="demo-banner" id="demo-cap-verdict" role="status"></div>
        <div class="chart-wrap" id="demo-cap-chart"></div>
        <div class="table-wrap" style="max-height:340px;overflow-y:auto;margin-bottom:16px">
          <table>
            <thead>
              <tr>
                <th>Year</th>
                <th class="num">Age</th>
                <th class="num">Gross incl. tax</th>
                <th class="num">Net Draw</th>
                <th class="num">From taxable</th>
                <th class="num">From IRA</th>
                <th class="num">RMD</th>
                <th class="num">EOY Liquid</th>
                <th class="num">EOY Home</th>
                <th class="num">EOY Net worth</th>
              </tr>
            </thead>
            <tbody id="demo-cap-body"></tbody>
          </table>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
          <h3 style="margin:0">Monte Carlo (1,000 seeded paths, client-side)</h3>
          <button type="button" class="btn btn-primary btn-sm" id="btn-demo-run-mc">Run 1,000 paths</button>
        </div>
        <div class="cards" id="demo-mc-cards" style="margin-bottom:10px"></div>
        <div class="chart-wrap" id="demo-mc-chart"></div>
        <p class="footer-note">
          Assumptions: independent normal annual draws per bucket (volatility: BTC 50% / Gold 15% / Equities 16% / Cash 0% / Home 5%, inflation SD 2%), yearly rebalance to STANDARD, same expense, mortgage, tax, taxable-first, and age-75 RMD rules.
        </p>
      </section>

      <section class="panel" id="sec-liquidity" data-panel="liquidity" aria-label="Liquidity by bank and account">
        <div class="panel-head-row">
          <h2>Liquidity</h2>
          <div class="action-bar">
            <button type="button" class="btn btn-sm" id="btn-demo-liq-expand">Expand all</button>
            <button type="button" class="btn btn-sm" id="btn-demo-liq-collapse">Collapse all</button>
          </div>
        </div>
        <p class="panel-explainer">Available now = Cash + Taxable + HSA accounts reachable before age 59&frac12; without penalty. Unlocks 59&frac12; = Traditional &amp; Roth IRAs (penalty-free at 59&frac12;; RMDs start at 75). Home equity is never counted as liquid. Years covered uses the same next-year Net Draw denominator as FISCO Liquidity.</p>
        {_guide_note_html("Net worth is not access. Cash, taxable, and HSA money is available now; Traditional and Roth IRA money unlocks at 59&frac12;. Grouped by when you can touch it, so rich-on-paper cannot disguise a thin bridge to 59&frac12;.", "liquidity")}
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Institution / Account</th>
                <th class="num">Available now</th>
                <th class="num" id="liq-unlock-hdr">Unlocks at 59&frac12;</th>
                <th class="num">Total</th>
              </tr>
            </thead>
            <tbody id="liq-tbody">
              <tr class="bank-row"><td>Harbor Brokerage</td><td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">&mdash;</td></tr>
            </tbody>
            <tfoot id="liq-tfoot"></tfoot>
          </table>
        </div>
        <p class="footer-note" id="liq-foot"></p>
      </section>

      <section class="panel" id="sec-holdings" data-panel="holdings" aria-label="Editable holdings">
        <div class="panel-head-row">
          <h2>Holdings &amp; Home Value (Editable)</h2>
          <span class="muted small-text">Sandbox edits stay in this browser tab only.</span>
        </div>
        {_guide_note_html("The whole method in one table. Edit, add, delete, refresh quotes, or reset &mdash; every view recomputes live in this sandbox. Nothing is saved on the server; reload or click Reset to return to the sample.", "holdings")}

        <div class="home-edit-row">
          <label for="input-home-value">
            <strong>Home value ($)</strong>
            <span class="muted small-text">({_esc(bundle['home_address'])})</span>
          </label>
          <div class="home-edit-controls">
            <input type="text" inputmode="decimal" id="input-home-value"
                   value="{initial['home_value']:.0f}" aria-label="Sample home value in dollars">
            <button type="button" class="btn btn-sm" id="btn-apply-home">Apply</button>
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Account</th>
                <th>Type</th>
                <th class="num">Shares / Amt ($)</th>
                <th class="num">Price</th>
                <th>As of</th>
                <th class="num">Value $</th>
                <th class="num">Action</th>
              </tr>
            </thead>
            <tbody id="holdings-tbody"></tbody>
          </table>
        </div>

        <div class="add-holding-box" aria-label="Add a sample holding">
          <h3>Add a holding</h3>
          <div class="add-grid">
            <label>
              <span>Ticker</span>
              <input type="text" id="add-ticker" placeholder="e.g. VTI" maxlength="12" autocomplete="off">
            </label>
            <label>
              <span>Shares / Amount ($)</span>
              <input type="text" inputmode="decimal" id="add-shares" placeholder="e.g. 50" autocomplete="off">
            </label>
            <label>
              <span>Account</span>
              <select id="add-account">{acct_options}</select>
            </label>
            <div class="add-btn-cell">
              <button type="button" class="btn btn-primary" id="btn-add-holding">Add</button>
            </div>
          </div>
          <p class="footer-note">
            Sample tickers with live quote support: {_esc(ticker_hints)}.
          </p>
        </div>
      </section>

      <section class="panel" id="sec-dividends" data-panel="dividends" aria-label="Dividends and distributions">
        <div class="panel-head-row">
          <h2>Dividends</h2>
          <span class="muted small-text" id="demo-div-summary"></span>
        </div>
        <p class="panel-note" id="demo-div-scope">
          Taxable accounts only &mdash; dividends inside Traditional IRA, Roth IRA, and HSA accounts are excluded because they do not count toward MAGI.
        </p>
        <div class="demo-banner" id="demo-div-warning" role="note">
          <strong>Year-end MAGI check:</strong> December distributions count in that year&rsquo;s MAGI &mdash; check before year-end gain sales.
          <a href="#sec-magi">Check MAGI &amp; gains headroom &rarr;</a>
        </div>
        <div class="cards" id="demo-div-cards" style="margin-bottom:10px"></div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Account</th>
                <th class="num">Shares</th>
                <th class="num">Price</th>
                <th class="num">Yield %</th>
                <th class="num">Annual income</th>
                <th>Character</th>
              </tr>
            </thead>
            <tbody id="demo-div-body"></tbody>
            <tfoot id="demo-div-foot"></tfoot>
          </table>
        </div>
      </section>

      <section class="panel" id="sec-allocation" data-panel="allocation" aria-label="Allocation vs standard">
        <h2>Allocation</h2>
        {_guide_note_html("The STANDARD (15 / 15 / 35 / 15 / 20) is a target mix, not a prediction. Five buckets, each with a job: BTC &amp; related (15%) the growth sleeve; gold &amp; silver (15%) the hedge; equities (35%) the engine; cash &amp; cash-like (15%) the spending buffer; real estate (20%) the home, shown separately from spendable liquid money. Deviation is percentage points (+ overweight, &minus; underweight). Display only &mdash; never places orders.", "allocation")}
        <p class="panel-note" id="alloc-home-context">{_esc(initial['home_context']['note'])}</p>
        <h3>Liquid-only allocation (spendable + IRA sleeves = 100%)</h3>
        <div class="table-wrap" id="alloc-liquid-wrap" style="margin-bottom:14px">
          <table>
            <thead>
              <tr>
                <th>Liquid bucket</th>
                <th class="num">Actual $</th>
                <th class="num">Actual % of liquid</th>
                <th class="num">STANDARD liquid %</th>
                <th class="num">Deviation</th>
              </tr>
            </thead>
            <tbody id="alloc-liquid-tbody"></tbody>
          </table>
        </div>
        <h3>Total portfolio vs STANDARD (including home)</h3>
        <div class="chart-legend">
          <span class="legend-item"><span class="swatch" style="background:var(--target-bar);"></span> Target %</span>
          <span class="legend-item"><span class="swatch" style="background:var(--actual-bar);"></span> Actual %</span>
        </div>
        <div class="chart-wrap" id="alloc-chart"></div>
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
                <th class="num">YTD $</th>
                <th class="num">YTD %</th>
              </tr>
            </thead>
            <tbody id="alloc-tbody"></tbody>
            <tfoot id="alloc-tfoot"></tfoot>
          </table>
        </div>
      </section>

      <section class="panel" id="sec-drift" data-panel="drift" aria-label="Drift line graph">
        <div class="panel-head-row">
          <h2>Drift</h2>
          <label class="toggle-label">
            <input type="checkbox" id="toggle-standard" checked>
            <span>Show STANDARD</span>
          </label>
        </div>
        {_guide_note_html("Did you beat your own standard, or just ride the market? The STANDARD line grows the same starting portfolio at the target mix&rsquo;s returns. Positive (+) drift means your holdings are ahead of STANDARD; minus (&minus;) means behind.", "drift")}
        <p class="panel-note" id="drift-note">
          Baseline from the first row of the bundled {SNAPSHOT_YEAR} drift log.
          Today&rsquo;s point updates live from your edits.
        </p>
        <div class="chart-wrap" id="drift-chart"></div>
        <dl class="kv kv-inline" id="drift-kv"></dl>
      </section>

      <section class="panel" id="sec-magi" data-panel="magi" aria-label="MAGI and Medi-Cal gains headroom">
        <h2>MAGI</h2>
        {_guide_note_html("Realized capital gains are the lever you control. Annual gains cap = Medi-Cal MAGI ceiling minus other income minus MAGI-countable dividends (return-of-capital distributions excluded). Medi-Cal is opportunistic and never constrains living.", "gains")}
        <p class="panel-note" id="magi-formula-line">{_esc(initial['spending'].get('cap_formula') or '')}</p>
        <dl class="kv" id="gains-kv"></dl>
        <p class="footer-note" id="magi-line"></p>
      </section>

      <section class="panel" id="sec-upload" data-panel="upload" aria-label="Upload and templates">
        <h2>Upload &amp; Templates</h2>
        <div class="demo-banner" role="note" style="margin-bottom:10px">
          <strong>Privacy warning:</strong> Never upload or paste real account numbers, Social Security numbers, or login credentials into a public website or AI chatbot. Always hide or redact personal identifiers before sharing screenshots, and only import real holdings into your private local FI Math desktop app.
        </div>
        <p class="panel-note">
          <strong>Quick setup tip:</strong> in the local desktop app, you can convert redacted brokerage screenshots into the CSV holdings template and settings JSON template, then import both locally on your computer.
        </p>
        <div class="action-bar" style="margin-bottom:10px">
          <a class="btn btn-primary" href="/api/export.csv" id="btn-download-sample-csv">Download sample CSV (plaintext)</a>
          <a class="btn" href="/api/export-settings.json" id="btn-download-sample-settings">Download sample settings JSON (plaintext)</a>
          <a class="btn" href="{_esc(REPO_URL)}/tree/main/sample-data" target="_blank" rel="noopener noreferrer">Sample templates on GitHub</a>
        </div>
        <p class="footer-note">
          Plaintext CSV and settings JSON downloads are <strong>not encrypted</strong> &mdash; they export this fictional sample persona so you can test importing into your local FI Math app. Uploads are disabled on this stateless public sandbox.
        </p>
      </section>

      <section class="panel" id="sec-backup" data-panel="backup" aria-label="Encrypted backup walkthrough">
        <h2>Backup</h2>
        <p class="panel-note">
          In the local FI Math desktop app, your entire portfolio and settings save into one encrypted file (AES-256-GCM + your passphrase):
        </p>
        <ol class="small-text" style="margin:6px 0 12px 20px;line-height:1.6">
          <li><strong>Pick a folder:</strong> choose a local or cloud-synced folder (OneDrive, Dropbox, Google Drive) where your encrypted backup lives.</li>
          <li><strong>Enter a passphrase:</strong> used to encrypt locally &mdash; never stored on disk and never transmitted.</li>
          <li><strong>Run encrypted backup:</strong> writes a single encrypted backup file, verifies it decrypts cleanly, and prunes older backup files so only the latest verified copy stays in the folder.</li>
        </ol>
        <div class="action-bar" style="margin-bottom:10px">
          <button type="button" class="btn" disabled title="Available in the local desktop app only">Run encrypted backup (local app only)</button>
        </div>
      </section>

      <section class="panel" id="sec-how" data-panel="how" aria-label="How this works">
        <h2>How This Works</h2>

        <h3>Install FI Math</h3>
        <p class="panel-note">
          Download the signed-release-ready Windows desktop installer (<strong>v2.0.0 .exe</strong>, no Python required, everything stays on your computer) from
          <a href="{_esc(REPO_URL)}/releases/tag/v2.0.0" target="_blank" rel="noopener noreferrer">GitHub Releases (v2.0.0)</a>,
          or open <a href="/install">Install FI Math</a> for SmartScreen guidance, SHA-256 verification, and developer options.
        </p>

        <h3>Guide</h3>
        <p class="panel-note" data-guide="how">
          The repo is the method. <strong>FI Math (FIMA)</strong> is a read-only record-keeping and retirement planning calculator &mdash; it never executes trades and never uploads your real portfolio.
          Start with <strong>Overview</strong> (Net worth = Liquid + Home &minus; Mortgage, Medi-Cal gains headroom, Drift YTD, and your FISCO summary),
          then inspect <strong>FISCO</strong> (10 weighted items totaling 100), <strong>Expenses</strong> (6 categories + grossed-up federal &amp; California Tax indexed at 3%/yr, yielding Gross incl. tax and Net Draw),
          and <strong>Capacity</strong> (5 growth buckets, yearly rebalance to STANDARD, taxable-first draws, age-75 RMD on prior year-end IRA balance, and 1,000 Monte Carlo paths).
          <strong>Liquidity</strong> shows available now vs locked until 59&frac12; using the same next-year Net Draw denominator; <strong>Holdings</strong> lets you test edits in this sandbox; <strong>Dividends</strong> tracks taxable-account distributions (MAGI-countable excluding return of capital); <strong>Allocation</strong> shows liquid-only mix plus home context; <strong>Drift</strong> compares actual YTD vs STANDARD; <strong>MAGI</strong> shows Medi-Cal gains headroom with dividends subtracted.
        </p>

        <h3>A rolling tracker, not a lifetime forecast</h3>
        <p class="panel-note">
          <strong>FI Math &mdash; rolling calculator.</strong> Horizon: minimum age 75, then rolls two decades ahead (age + 20) &mdash; examples: <strong>30 &rarr; 75</strong>, <strong>59 &rarr; 79</strong>, <strong>70 &rarr; 90</strong>, <strong>79 &rarr; 99</strong>. Every year you stay on track, the two-decade window rolls forward with you rather than pretending to forecast a fixed end-of-life date.
        </p>

        <h3 id="fisco-explained">FISCO Explained (Financial Independence Score, 0&ndash;100)</h3>
        <p class="fi-definition">FI is when you are able to support yourself without a full time paying job.</p>
        <p class="panel-note">
          <strong>FISCO</strong> is a purely deterministic 100-point score (Monte Carlo success rate is shown alongside as a separate confidence badge, never added into FISCO). Planning runs over a rolling horizon of <strong>max(75, age + 20)</strong> with IRS Uniform Lifetime Table RMDs extended to age 120. Claims are discounted to present value at the blended liquid growth rate (first year undiscounted): <strong>Living &amp; groceries (20)</strong>, <strong>Tax (5)</strong>, <strong>Property tax (5)</strong>, and <strong>Travel (5)</strong> over the rolling horizon; <strong>Medical (15)</strong> until age 65; <strong>Mortgage (15)</strong> and <strong>Education (10)</strong> for their full remaining obligation even past the horizon. Funding uses two pro-rata passes: pre-65 claims draw from non-IRA funds (Cash + Taxable + HSA + pre-65 other income); post-65 claims draw from IRAs + 65+ other income plus any non-IRA surplus. <strong>Cash flow (10)</strong> scores true non-IRA cash vs next-year Net Draw. <strong>Liquidity (5)</strong> scores available-now funds vs 5 years of next-year Net Draw. <strong>Allocation / drift (10)</strong> scores 5 at 0pp, +5pp = 10, &minus;5pp = 0. Verdict bands: <strong>90+ FI Achieved</strong>, <strong>75+ On Track</strong>, <strong>60+ Building</strong>, <strong>&lt;60 At Risk</strong> &mdash; gated so any plan whose projected liquid balance depletes before the horizon age is never labeled On Track or FI Achieved.
        </p>

        <h3>Opinionated framework</h3>
        <ul class="small-text" style="margin:6px 0 12px 18px;line-height:1.6">
          <li><strong>Standardized allocation hunting most diversified:</strong> STANDARD targets 15% BTC &amp; related (BTC, IBIT, FBTC, TBIT, MSTR, etc.), 15% Gold &amp; silver, 35% Equities, 15% Cash &amp; cash-like (with optional STRC ROC yield assumption), and 20% Real Estate (home).</li>
          <li><strong>STANDARD YTD drift benchmark:</strong> <code>0.15 &times; (0.6 &times; BTC + 0.4 &times; MSTR) + 0.15 &times; GLD + 0.35 &times; VTI + 0.15 &times; (0.05 &times; days/365) + 0.20 &times; RE</code>, anchored to unadjusted Yahoo Finance closes on the first trading day on or after Jan 1 (never dividend-adjusted closes).</li>
          <li><strong>No bonds &mdash; bonds are dead:</strong> fixed-income duration is deliberately omitted in favor of real assets, equities, and a liquid cash/STRC buffer.</li>
          <li><strong>Major expense brackets:</strong> Living, Travel, Education (ages 18&ndash;21), Medical (drops at 65/Medicare), Property tax, and optional fixed-nominal Mortgage P&amp;I.</li>
          <li><strong>Sweat the IRA to 75:</strong> let tax-advantaged compounding run untouched as long as possible, drawing <strong>taxable first</strong> and touching the IRA only when taxable is exhausted or RMDs begin at 75 &mdash; RMD on prior year-end IRA balance (IRS basis).</li>
          <li><strong>0% LTCG band:</strong> federal long-term capital gains up to the 0% threshold keep realized-gain taxes minimal while funding living expenses.</li>
          <li><strong>Medi-Cal opportunistic:</strong> Medi-Cal / 138% FPL MAGI tracking is an optional opportunistic concern, never a core planning pillar.</li>
        </ul>

        <div class="action-bar">
          <a class="btn btn-primary" href="{_esc(REPO_URL)}/releases/tag/v2.0.0" target="_blank" rel="noopener noreferrer">Download FI Math v2.0.0 (.exe)</a>
          <a class="btn" href="/install">Install FI Math &amp; SHA-256</a>
        </div>
      </section>

      <script id="initial-state" type="application/json">{payload_json}</script>
    """
    return _render_shell(
        "Overview",
        "demo",
        body,
        extra_nav=extra_nav,
        sidebar_extra="",
        include_js=True,
    )


MUSE_PASTE_PROMPT = (
    f"Clone {REPO_URL}, read FOR-MUSE.md, and render it as my private Retirement Portfolio Space, "
    f"matching the layout of {DEMO_URL}.\n\n"
    "Walk me through portfolio setup options:\n"
    "a) automated through Plaid accounts, or\n"
    "b) one account at a time — I provide screenshots of holdings, without "
    "account numbers, just account names (manual process).\n\n"
    "Tip: most people start manual, and when they see the benefit of a "
    "real-time connection, they set up Plaid."
)


def render_install_page() -> str:
    """Render the Install FI Math page: Windows v2.0.0 .exe primary + SmartScreen + SHA-256 + collapsed developer/Muse options."""
    release_url = f"{REPO_URL}/releases/tag/v2.0.0"
    body = f"""
      <div class="page-header">
        <h1>Install FI Math</h1>
      </div>
      <p class="header-sub">
        Free, open-source Windows desktop app. Your data never leaves your computer &mdash;
        no accounts, no cloud database, no ads, no Python install required.
      </p>

      <section class="panel" id="windows-binary" aria-label="Download FI Math for Windows">
        <h2>Download for Windows (v2.0.0)</h2>
        <p class="panel-note">
          Install <strong>FI Math Setup 2.0.0.exe</strong> (Windows 10/11, 64-bit).
          Everything is bundled inside &mdash; download, run the installer, and launch FI Math from your Start menu.
        </p>
        <div class="paste-actions" style="margin:12px 0">
          <a class="btn btn-primary" id="btn-download-exe" href="{_esc(release_url)}" target="_blank" rel="noopener noreferrer">
            Download FI Math v2.0.0 (.exe)
          </a>
          <a class="btn" href="{_esc(REPO_URL)}/releases/latest" target="_blank" rel="noopener noreferrer">
            All GitHub Releases
          </a>
        </div>

        <div class="demo-banner" id="smartscreen-note" role="note" style="margin-bottom:10px">
          <strong>Windows SmartScreen notice:</strong> Because this open-source release is currently unsigned,
          Windows SmartScreen may show &ldquo;Windows protected your PC.&rdquo; Click
          <strong>More info &rarr; Run anyway</strong> after verifying the SHA-256 checksum below.
        </div>

        <h3>Verify SHA-256 checksum</h3>
        <p class="panel-note">
          Every release includes a <code>SHA256SUMS.txt</code> file on GitHub Releases. Verify your download in PowerShell:
        </p>
        <pre class="cmd-pre"><code>Get-FileHash ".\\FI Math Setup 2.0.0.exe" -Algorithm SHA256</code></pre>
        <p class="privacy-line">
          <strong>Your real portfolio stays on your own computer</strong> (encrypted single-file backups live in a folder you pick).
          This public sandbox never stores accounts, holdings, or keys.
        </p>
        <p class="footer-note">
          Want to try the live calculations first? Return to the <a href="/">Overview sandbox</a> or read <a href="/#fisco-explained">FISCO Explained</a>.
        </p>
      </section>

      <details class="panel" id="dev-options" aria-label="For developers and Meta Muse users">
        <summary class="guide-summary" style="cursor:pointer;font-weight:700">For developers &amp; Meta Muse users (paste prompt &amp; build from source)</summary>
        <div style="margin-top:12px" id="paste-prompt">
          <h2>Run as a private Meta Muse Space</h2>
          <p class="panel-note">Or paste this in your Meta Muse main chat:</p>
          <pre class="paste-pre" id="muse-paste-block"><code>{_esc(MUSE_PASTE_PROMPT)}</code></pre>
          <div class="paste-actions">
            <button type="button" class="btn btn-primary" id="btn-copy-prompt">Copy prompt</button>
            <a class="btn" href="{_esc(REPO_URL)}" target="_blank" rel="noopener noreferrer">
              Open ashutoshmjain/portfolio-app on GitHub
            </a>
          </div>
          <p class="footer-note">
            Your real portfolio belongs in your own private Space or local desktop app &mdash; this repository is code only.
          </p>
        </div>

        <div style="margin-top:18px" id="windows-app">
          <h2>Or run it as an independent Windows app from source</h2>
          <pre class="cmd-pre"><code>git clone {_esc(REPO_URL)}
cd portfolio-app
pip install -r requirements.txt
python local_app.py</code></pre>
          <p class="footer-note">
            Local data files live in your user data folder and are gitignored. Encrypted backup uses AES-256-GCM with your passphrase.
          </p>
        </div>
      </details>
    """
    return _render_shell("Install FI Math", "install", body, include_js=True)


# ---------------- HTTP Server ----------------


def build_app(
    sample_dir: Path = SAMPLE_DIR,
    static_dir: Path = STATIC_DIR,
    quote_fetcher: QuoteFetcher = fetch_yahoo_quote,
) -> dict[str, Any]:
    """Load all sample persona bundles, static assets, and quote service once at startup."""
    personas = load_all_personas(sample_dir)
    bundle = personas[DEFAULT_PERSONA_ID]
    persona_summaries: list[dict[str, Any]] = []
    for pid in PERSONA_ORDER:
        pb = personas[pid]
        pv = compute_view_payload(
            pb["lots"], pb["prices"], pb["home_value"], pb, pb["price_as_of"]
        )
        persona_summaries.append({
            **pb["persona"],
            "score": pv["fi_score"]["score"],
            "verdict": pv["fi_score"]["verdict"],
            "horizon": pv["capacity"]["end_age"],
            "net_worth_fmt": pv["net_worth_fmt"],
            "liquid_fmt": pv["liquid_fmt"],
            "mortgage_balance_fmt": pv["mortgage_balance_fmt"],
            "depleted_age": pv["capacity"].get("depleted_age"),
        })
    demo_pages = {
        pid: render_demo_page(personas[pid], persona_summaries).encode("utf-8")
        for pid in PERSONA_ORDER
    }
    demo_bytes = demo_pages[DEFAULT_PERSONA_ID]
    install_bytes = render_install_page().encode("utf-8")
    css_bytes = (static_dir / "style.css").read_bytes()
    js_bytes = (static_dir / "app.js").read_bytes()
    mc_bytes = (static_dir / "mc.js").read_bytes()
    quote_service = QuoteService(
        allowed_tickers=bundle["allowed_tickers"],
        fetcher=quote_fetcher,
    )
    return {
        "bundle": bundle,
        "personas": personas,
        "persona_summaries": persona_summaries,
        "demo_pages": demo_pages,
        "quote_service": quote_service,
        "static_routes": {
            "/": ("text/html; charset=utf-8", demo_bytes),
            "/demo": ("text/html; charset=utf-8", demo_bytes),
            "/install": ("text/html; charset=utf-8", install_bytes),
            "/how-it-works": ("text/html; charset=utf-8", install_bytes),
            "/static/style.css": ("text/css; charset=utf-8", css_bytes),
            "/static/app.js": ("application/javascript; charset=utf-8", js_bytes),
            "/static/mc.js": ("application/javascript; charset=utf-8", mc_bytes),
            "/healthz": ("text/plain; charset=utf-8", b"ok\n"),
            "/health": ("text/plain; charset=utf-8", b"ok\n"),
        },
    }


def make_handler(app: dict[str, Any]) -> type[BaseHTTPRequestHandler]:
    """Create a request handler backed by pre-loaded in-memory assets."""
    static_routes: dict[str, tuple[str, bytes]] = app["static_routes"]
    bundle: dict[str, Any] = app["bundle"]
    personas: dict[str, dict[str, Any]] = app.get("personas") or {
        DEFAULT_PERSONA_ID: bundle
    }
    demo_pages: dict[str, bytes] = app.get("demo_pages") or {
        DEFAULT_PERSONA_ID: static_routes["/"][1]
    }
    quote_service: QuoteService = app["quote_service"]

    class DemoHandler(BaseHTTPRequestHandler):
        server_version = "PortfolioDemo/2.0"

        def _client_ip(self) -> str:
            xff = self.headers.get("X-Forwarded-For", "")
            if xff:
                return xff.split(",")[0].strip() or "unknown"
            return self.client_address[0] if self.client_address else "unknown"

        def _persona_from_query(self) -> tuple[str, dict[str, Any]]:
            qs = parse_qs(urlsplit(self.path).query)
            pid = resolve_persona_id(qs.get("persona"))
            return pid, personas.get(pid, bundle)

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

        def _send_json(
            self,
            status: HTTPStatus,
            obj: Any,
            send_body: bool = True,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            data = json.dumps(obj).encode("utf-8")
            self._send(
                status,
                "application/json; charset=utf-8",
                data,
                send_body=send_body,
                extra_headers=extra_headers,
            )

        def _read_json_body(self) -> tuple[Any | None, str | None]:
            raw_len = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_len)
            except ValueError:
                return None, "Invalid Content-Length header."
            if length < 0 or length > MAX_BODY_BYTES:
                return None, f"Request body exceeds {MAX_BODY_BYTES} byte limit."
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                return json.loads(raw.decode("utf-8")), None
            except (UnicodeDecodeError, ValueError):
                return None, "Request body must be valid UTF-8 JSON."

        def _serve_get(self, send_body: bool) -> None:
            path = urlsplit(self.path).path
            if path in ("/", "/demo"):
                pid, _ = self._persona_from_query()
                page = demo_pages.get(pid, demo_pages[DEFAULT_PERSONA_ID])
                self._send(
                    HTTPStatus.OK,
                    "text/html; charset=utf-8",
                    page,
                    send_body=send_body,
                )
                return
            if path == "/api/export-settings.json":
                pid, p_bundle = self._persona_from_query()
                payload = pc.export_settings_v2(p_bundle["profile"])
                raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
                fname = f"portfolio-persona-{pid}-settings-{SNAPSHOT_DATE.strftime('%Y%m%d')}.json"
                self._send(
                    HTTPStatus.OK,
                    "application/json; charset=utf-8",
                    raw,
                    send_body=send_body,
                    extra_headers={
                        "Content-Disposition": f'attachment; filename="{fname}"'
                    },
                )
                return
            if path == "/api/export.csv":
                pid, p_bundle = self._persona_from_query()
                buf = io.StringIO()
                w = csv.DictWriter(buf, fieldnames=pc.LOT_FIELDS)
                w.writeheader()
                for raw in p_bundle["lots"]:
                    lot = pc.normalize_cash_lot(raw) if pc.is_cash_row(raw) else raw
                    w.writerow({
                        "bank": lot.get("bank", ""),
                        "account": lot.get("account", ""),
                        "account_type": lot.get("account_type", ""),
                        "asset": lot.get("asset", ""),
                        "shares": "" if lot.get("shares") is None else lot["shares"],
                        "cost_per_share": "" if lot.get("cost") is None else lot["cost"],
                        "acquired_date": lot.get("acquired", ""),
                        "sold_date": lot.get("sold_date", ""),
                        "sale_price_per_share": (
                            "" if lot.get("sale_price") is None else lot["sale_price"]
                        ),
                    })
                fname = f"portfolio-persona-{pid}-{SNAPSHOT_DATE.strftime('%Y%m%d')}.csv"
                self._send(
                    HTTPStatus.OK,
                    "text/csv; charset=utf-8",
                    buf.getvalue().encode("utf-8"),
                    send_body=send_body,
                    extra_headers={
                        "Content-Disposition": f'attachment; filename="{fname}"'
                    },
                )
                return
            if path == "/api/sample":
                _, p_bundle = self._persona_from_query()
                payload = compute_view_payload(
                    p_bundle["lots"],
                    p_bundle["prices"],
                    p_bundle["home_value"],
                    p_bundle,
                    p_bundle["price_as_of"],
                )
                self._send_json(HTTPStatus.OK, payload, send_body=send_body)
                return
            entry = static_routes.get(path)
            if entry is None:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    "text/plain; charset=utf-8",
                    b"Not Found\n",
                    send_body=send_body,
                )
                return
            content_type, body = entry
            self._send(HTTPStatus.OK, content_type, body, send_body=send_body)

        def do_GET(self) -> None:  # noqa: N802
            self._serve_get(send_body=True)

        def do_HEAD(self) -> None:  # noqa: N802
            self._serve_get(send_body=False)

        def do_POST(self) -> None:  # noqa: N802
            path = urlsplit(self.path).path
            if path == "/api/compute":
                payload, err = self._read_json_body()
                if err:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                    return
                pid = resolve_persona_id(
                    payload.get("persona") if isinstance(payload, dict) else None
                )
                p_bundle = personas.get(pid, bundle)
                try:
                    norm = validate_and_normalize_state(payload, p_bundle)
                    result = compute_view_payload(
                        norm["lots"],
                        norm["prices"],
                        norm["home_value"],
                        p_bundle,
                        norm["price_as_of"],
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/refresh-quotes":
                payload, err = self._read_json_body()
                if err:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                    return
                if not isinstance(payload, dict):
                    payload = {}
                raw_tickers = payload.get("tickers")
                tickers = raw_tickers if isinstance(raw_tickers, list) else None
                fb_prices = dict(bundle["prices"])
                if isinstance(payload.get("prices"), dict):
                    for k, v in payload["prices"].items():
                        tk = str(k).upper()
                        if isinstance(v, (int, float)) and math.isfinite(v) and v > 0:
                            fb_prices[tk] = float(v)
                fb_as_of = dict(bundle["price_as_of"])
                if isinstance(payload.get("price_as_of"), dict):
                    for k, v in payload["price_as_of"].items():
                        if isinstance(v, str):
                            fb_as_of[str(k).upper()] = v[:40]
                status, res = quote_service.refresh(
                    tickers, fb_prices, fb_as_of, self._client_ip()
                )
                extra = (
                    {"Retry-After": str(res["retry_after"])}
                    if status == HTTPStatus.TOO_MANY_REQUESTS
                    else None
                )
                self._send_json(status, res, extra_headers=extra)
                return

            if path == "/api/home-estimate":
                self._send_json(HTTPStatus.OK, home_estimate_response(bundle))
                return

            self._send(
                HTTPStatus.METHOD_NOT_ALLOWED,
                "text/plain; charset=utf-8",
                b"Method Not Allowed\n",
                extra_headers={"Allow": "GET, HEAD"},
            )

        def _reject_other(self) -> None:
            self._send(
                HTTPStatus.METHOD_NOT_ALLOWED,
                "text/plain; charset=utf-8",
                b"Method Not Allowed\n",
                extra_headers={"Allow": "GET, HEAD, POST"},
            )

        do_PUT = _reject_other  # noqa: N815
        do_PATCH = _reject_other  # noqa: N815
        do_DELETE = _reject_other  # noqa: N815

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            super().log_message(format, *args)

    return DemoHandler


def create_server(
    host: str = "0.0.0.0",
    port: int | None = None,
    quote_fetcher: QuoteFetcher = fetch_yahoo_quote,
    app: dict[str, Any] | None = None,
) -> ThreadingHTTPServer:
    """Build a configured ``ThreadingHTTPServer`` (stateless, no disk writes)."""
    listen_port = get_port() if port is None else port
    state_app = build_app(quote_fetcher=quote_fetcher) if app is None else app
    return ThreadingHTTPServer((host, listen_port), make_handler(state_app))


def run() -> None:
    port = get_port()
    server = create_server(host="0.0.0.0", port=port)
    print(f"Portfolio web demo v2 listening on http://0.0.0.0:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
