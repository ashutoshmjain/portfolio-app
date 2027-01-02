#!/usr/bin/env python3
"""Local web UI server for Retirement Portfolio (route 2 — replaces Tkinter).

Architecture (prompts/local-web-ui-spec.md):
- Python stdlib only (ThreadingHTTPServer, urllib, json, csv, secrets, hmac).
- Binds 127.0.0.1 ONLY — never 0.0.0.0.
- Per-launch random token gates every page load and every /api/* call, plus
  strict Host/Origin loopback checks against DNS rebinding and cross-origin calls.
- Zero data migration: reads/writes the exact same files beside the app
  (portfolio.csv, profile.json, drift_log.csv, prices_cache.json, accounts.json)
  and the exact same encrypted backup set format (keyparams.json + *.json.enc).
- Single source of truth: all money math, lot/cash rules, and drift baseline
  rules run in portfolio_calc.py; the browser renders JSON only.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime
import hmac
import io
import json
import os
import secrets
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import portfolio_calc as pc

HERE = Path(__file__).resolve().parent
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    STATIC_DIR = Path(sys._MEIPASS) / "local_web"
else:
    STATIC_DIR = HERE / "local_web"
BIND_HOST = "127.0.0.1"
MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB cap for CSV uploads / JSON payloads
YAHOO_CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=5d"
)
YAHOO_YEAR_START_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?period1={p1}&period2={p2}&interval=1d"
)
YAHOO_TIMEOUT_S = 5
YIELD_PER_TICKER_TIMEOUT_S = 2.5
YIELD_TOTAL_BUDGET_S = 8.0
YAHOO_USER_AGENT = "Mozilla/5.0 (compatible; RetirementPortfolioLocal/1.0)"


def _read_json(path: Path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (ValueError, OSError):
        return default


def _template_row_dicts(lots: list[dict]) -> list[dict]:
    out = []
    for raw in lots:
        lot = pc.normalize_cash_lot(raw) if pc.is_cash_row(raw) else raw
        out.append({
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
    return out


def _sync_home_from_profile(profile: dict) -> tuple[float, list[tuple[str, float]] | None]:
    props = profile.get("properties")
    if isinstance(props, list) and props:
        homes = []
        total = 0.0
        for i, p in enumerate(props):
            if not isinstance(p, dict):
                continue
            val = pc._fnum(p.get("applied_value"))
            if val is not None and val > 0:
                label = str(p.get("address") or "").strip() or (
                    "Home (real estate)" if len(props) == 1 else f"Property {i + 1}"
                )
                homes.append((label, float(val)))
                total += float(val)
        if homes:
            return total, homes
    return float(pc.HOME_DEFAULT), None


def _fmt_drift_pp(pp: float | None) -> str:
    """Format YTD drift percentage points: minus sign for negative, + for positive."""
    if pp is None:
        return "—"
    val = float(pp) * 100.0
    if abs(val) < 0.005:
        return "+0.00pp"
    if val < 0:
        return f"-{abs(val):.2f}pp"
    return f"+{val:.2f}pp"


def _all_rpb_files(folder: str) -> list[str]:
    """Return all backup-*.rpb files in folder, newest first."""
    sets = []
    if not folder or not os.path.isdir(folder):
        return sets
    try:
        names = sorted(os.listdir(folder), reverse=True)
    except OSError:
        return sets
    for name in names:
        full = os.path.join(folder, name)
        if name.startswith("backup-") and name.endswith(".rpb") and os.path.isfile(full):
            sets.append(name)
    return sets


def _backup_sets(folder: str) -> list[str]:
    """Return ONLY the single latest .rpb backup in folder (no legacy sets, no older list)."""
    return _all_rpb_files(folder)[:1]


def _derive_last_backup_label(folder: str, sets: list[str]) -> tuple[str, str]:
    """Derive (last_backup_time, last_backup_path) from actual .rpb files in folder."""
    if not folder or not sets:
        return "", ""
    newest = sets[0]
    full = os.path.join(folder, newest)
    # Parse backup-YYYYMMDD-HHMM[SS].rpb -> YYYY-MM-DD HH:MM
    stem = newest[len("backup-"):-len(".rpb")]
    if len(stem) >= 13 and stem[:8].isdigit() and stem[8] == "-" and stem[9:13].isdigit():
        ts = f"{stem[:4]}-{stem[4:6]}-{stem[6:8]} {stem[9:11]}:{stem[11:13]}"
        return f"{ts} ({newest})", full
    try:
        mtime = datetime.datetime.fromtimestamp(os.path.getmtime(full))
        return f"{mtime.strftime('%Y-%m-%d %H:%M')} ({newest})", full
    except OSError:
        return newest, full


def _detect_cloud_folders(home_dir: Path | None = None) -> list[dict[str, str]]:
    """Detect existing common cloud-synced folders for the browser-mode dropdown."""
    home = Path(home_dir) if home_dir is not None else Path.home()
    candidates = [
        ("Google Drive", home / "Google Drive"),
        ("Google Drive (My Drive)", home / "My Drive"),
        ("OneDrive", home / "OneDrive"),
        ("OneDrive — Personal", home / "OneDrive - Personal"),
        ("Dropbox", home / "Dropbox"),
        ("iCloud Drive", home / "iCloudDrive"),
        ("Documents", home / "Documents"),
    ]
    # Also check common Windows env vars when present
    for env_key, label in (
        ("OneDrive", "OneDrive"),
        ("OneDriveConsumer", "OneDrive — Personal"),
        ("OneDriveCommercial", "OneDrive — Work"),
    ):
        val = os.environ.get(env_key)
        if val:
            candidates.insert(0, (label, Path(val)))
    seen: set[str] = set()
    found: list[dict[str, str]] = []
    for label, p in candidates:
        try:
            if p.is_dir():
                resolved = str(p)
                key = os.path.normcase(resolved)
                if key not in seen:
                    seen.add(key)
                    found.append({"label": label, "path": resolved})
        except OSError:
            continue
    return found


def _local_baseline_notice(notice: str) -> str:
    """Adapt drift baseline notice wording to point at the local UI's Drift panel."""
    if not notice:
        return ""
    return notice.replace(
        "Danger Zone → Drift baseline",
        "Drift → Seed / edit Jan-1 drift baseline",
    )


def fetch_yahoo_quote(ticker: str) -> tuple[float | None, float | None, str | None]:
    """Fetch latest close and day_pct via Yahoo v8 chart JSON (stdlib only).
    Returns (price, day_pct, error_or_None)."""
    symbol = pc.YAHOO.get(ticker, ticker)
    url = YAHOO_CHART_URL.format(symbol=urllib.parse.quote(symbol, safe=""))
    req = urllib.request.Request(url, headers={"User-Agent": YAHOO_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=YAHOO_TIMEOUT_S) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not result:
            return None, None, f"{ticker}: empty quote response"
        meta = result.get("meta") or {}
        price = meta.get("regularMarketPrice")
        if price is None:
            closes = (
                ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close")
                or []
            )
            valid = [c for c in closes if isinstance(c, (int, float))]
            price = valid[-1] if valid else None
        if not isinstance(price, (int, float)):
            return None, None, f"{ticker}: no numeric price"
        prev = meta.get("chartPreviousClose") or meta.get("previousClose")
        day_pct = None
        if isinstance(prev, (int, float)) and prev > 0:
            day_pct = (float(price) - float(prev)) / float(prev)
        return round(float(price), 4), day_pct, None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        return None, None, f"{ticker}: {exc}"


def fetch_yahoo_year_start(ticker: str, year: int) -> float | None:
    """Fetch first close on/after Jan 1 of `year` via Yahoo v8 chart JSON."""
    symbol = pc.YAHOO.get(ticker, ticker)
    p1 = int(datetime.datetime(year, 1, 1, tzinfo=datetime.timezone.utc).timestamp())
    p2 = int(datetime.datetime(year, 1, 10, tzinfo=datetime.timezone.utc).timestamp())
    url = YAHOO_YEAR_START_URL.format(
        symbol=urllib.parse.quote(symbol, safe=""), p1=p1, p2=p2
    )
    req = urllib.request.Request(url, headers={"User-Agent": YAHOO_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=YAHOO_TIMEOUT_S) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not result:
            return None
        closes = (
            ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close")
            or []
        )
        valid = [c for c in closes if isinstance(c, (int, float))]
        return float(valid[0]) if valid else None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


class LocalStore:
    """Thread-safe local file store over the exact desktop data directory."""

    def __init__(self, data_dir: Path, quote_fetcher=None, year_start_fetcher=None):
        self.data_dir = Path(data_dir).resolve()
        self.portfolio_csv = self.data_dir / "portfolio.csv"
        self.profile_json = self.data_dir / "profile.json"
        self.drift_log = self.data_dir / "drift_log.csv"
        self.prices_cache = self.data_dir / "prices_cache.json"
        self.accounts_json = self.data_dir / "accounts.json"
        self.lock = threading.RLock()
        self.quote_fetcher = quote_fetcher or fetch_yahoo_quote
        self.year_start_fetcher = year_start_fetcher or fetch_yahoo_year_start
        self.yield_budget_sec = YIELD_TOTAL_BUDGET_S
        self.yield_ticker_timeout_sec = YIELD_PER_TICKER_TIMEOUT_S
        self.startup_notices: list[str] = []
        self._check_startup_migration()

    def _check_startup_migration(self):
        with self.lock:
            lots, collapses = pc.load_portfolio_with_notices(str(self.portfolio_csv))
            if collapses:
                pc.save_portfolio(str(self.portfolio_csv), lots)
                self.startup_notices.append(
                    pc.format_cash_collapse_notice(collapses, mode="load")
                )

    def _load_state(self):
        lots, collapses = pc.load_portfolio_with_notices(str(self.portfolio_csv))
        if collapses:
            pc.save_portfolio(str(self.portfolio_csv), lots)
            notice = pc.format_cash_collapse_notice(collapses, mode="load")
            if notice not in self.startup_notices:
                self.startup_notices.append(notice)
        profile = pc.load_profile(str(self.profile_json))
        accounts = pc.load_accounts(str(self.accounts_json))
        prices = pc.load_price_cache(str(self.prices_cache))
        price_meta = pc.load_price_cache_meta(str(self.prices_cache))
        drift_rows = pc.load_drift_log(str(self.drift_log))
        return lots, profile, accounts, prices, price_meta, drift_rows

    def _account_registry(self, lots: list[dict], accounts: list[dict]) -> list[dict]:
        seen = {}
        order = []
        for a in accounts or []:
            name = pc._s(a.get("account"))
            if not name:
                continue
            k = pc.norm_id(name)
            entry = {
                "bank": pc._s(a.get("bank")),
                "account": name,
                "account_type": pc.normalize_account_type(a.get("account_type")),
            }
            if k not in seen:
                seen[k] = entry
                order.append(k)
        for lot in lots or []:
            name = pc._s(lot.get("account"))
            if not name:
                continue
            k = pc.norm_id(name)
            if k not in seen:
                seen[k] = {
                    "bank": pc._s(lot.get("bank")),
                    "account": name,
                    "account_type": pc.normalize_account_type(lot.get("account_type")),
                }
                order.append(k)
            else:
                if not seen[k]["bank"] and lot.get("bank"):
                    seen[k]["bank"] = pc._s(lot["bank"])
                if not seen[k]["account_type"] and lot.get("account_type"):
                    seen[k]["account_type"] = pc.normalize_account_type(lot["account_type"])
        return [seen[k] for k in order]

    def _sync_accounts(self, lots: list[dict], accounts: list[dict]) -> list[dict]:
        merged = self._account_registry(lots, accounts)
        pc.save_accounts(str(self.accounts_json), merged)
        return merged

    def build_dashboard(self, as_of: datetime.date | None = None) -> dict:
        with self.lock:
            today = as_of or datetime.date.today()
            rollover = pc.auto_rollover_year(
                str(self.drift_log),
                str(self.profile_json),
                str(self.prices_cache),
                today=today,
            )
            lots, profile, accounts, prices, price_meta, drift_rows = self._load_state()
            reg = self._account_registry(lots, accounts)
            acct_args = [
                (a.get("bank") or "", a.get("account") or "", a.get("account_type") or "")
                for a in reg
            ]
            home_value, homes = _sync_home_from_profile(profile)
            positions = pc.positions_from_lots(lots)
            cost_basis = pc.cost_map_from_lots(lots)
            year = today.year
            base = pc.year_baseline(drift_rows, year)
            start = pc.cached_year_start(str(self.prices_cache), year)

            comp = pc.compute(
                positions,
                prices,
                home_value,
                cost_basis=cost_basis,
                accounts=acct_args,
                drift_start=start,
                drift_baseline=base,
                as_of=today,
            )
            sp = pc.spending_capacity(profile, lots=lots, prices=prices, today=today)
            liq_raw = pc.liquidity_by_bank(lots, prices)

            home_cost = pc._fnum(profile.get("home_purchase_price"))
            hold_rows, hold_total = pc.holdings_by_asset(
                lots, prices, home_value, home_cost=home_cost, homes=homes
            )

            cap_note = str(profile.get("cap_note") or "").strip()
            cards = pc.overview_cards(
                comp["drift"], sp, sp.get("cap"), cap_note, "", None
            )

            # Build lot index map so UI edits target exact lots
            lot_idx_map = {id(l): i for i, l in enumerate(lots)}
            day_pct_map = price_meta.get("day_pct") or {}
            holdings_out = []
            for r in hold_rows:
                asset = r["asset"]
                is_cash = asset == pc.CASH_ASSET
                is_home = not r.get("by_acct") and not is_cash
                lot_items = []
                for acct, acct_lots in (r.get("by_acct") or {}).items():
                    for l in acct_lots:
                        sh = l.get("shares") or 0.0
                        pr = 1.0 if is_cash else prices.get(asset)
                        val = None if pr is None else sh * pr
                        lot_items.append({
                            "idx": lot_idx_map.get(id(l)),
                            "bank": l.get("bank") or "",
                            "account": l.get("account") or "",
                            "account_type": l.get("account_type") or "",
                            "asset": l.get("asset") or "",
                            "shares": sh,
                            "cost": l.get("cost"),
                            "cost_fmt": (
                                "—" if is_cash
                                else ("?" if l.get("cost") is None else pc.fmt_usd(l["cost"]))
                            ),
                            "acquired": l.get("acquired") or "",
                            "value": val,
                            "value_fmt": pc.fmt_usd(val),
                        })
                dp = None if (is_cash or is_home) else day_pct_map.get(asset)
                if is_cash:
                    avg_fmt = "—"
                elif is_home:
                    avg_fmt = pc.fmt_usd(r["avg_cost"]) if r["avg_cost"] is not None else "—"
                elif not r["complete"] or r["avg_cost"] is None:
                    avg_fmt = "?"
                else:
                    avg_fmt = pc.fmt_usd(r["avg_cost"])
                holdings_out.append({
                    "asset": asset,
                    "shares": r["shares"],
                    "price": r["price"],
                    "price_fmt": pc.fmt_usd(r["price"]),
                    "day_pct": dp,
                    "day_pct_fmt": (
                        "—" if dp is None else ("%+.1f%%" % (dp * 100.0))
                    ),
                    "avg_cost": r["avg_cost"],
                    "avg_cost_fmt": avg_fmt,
                    "complete": r["complete"],
                    "value": r["value"],
                    "value_fmt": pc.fmt_usd(r["value"]),
                    "gain": r["gain"],
                    "gain_fmt": "—" if is_cash else pc.fmt_usd(r["gain"]),
                    "gain_pct": r["gain_pct"],
                    "gain_pct_fmt": "—" if is_cash else pc.fmt_pct(r["gain_pct"]),
                    "is_cash": is_cash,
                    "is_home": is_home,
                    "lots": lot_items,
                })

            # Liquidity grouped by bank -> accounts
            banks_out = []
            tot_avail = 0.0
            tot_59 = 0.0
            for bank in sorted(
                liq_raw.values(), key=lambda b: b["total"], reverse=True
            ):
                tot_avail += bank["under65"]
                tot_59 += bank["over65"]
                accts_out = []
                for aname, aval in sorted(
                    bank["accounts"].items(),
                    key=lambda kv: kv[1]["under"] + kv[1]["over"],
                    reverse=True,
                ):
                    acct_lots = []
                    for lrow in aval.get("lots") or []:
                        acct_lots.append({
                            "asset": lrow["asset"],
                            "label": lrow["label"],
                            "is_cash": lrow["is_cash"],
                            "shares": lrow["shares"],
                            "price": lrow["price"],
                            "price_fmt": "$1" if lrow["is_cash"] else ("$%.2f" % lrow["price"]),
                            "value": lrow["value"],
                            "value_fmt": pc.fmt_usd(lrow["value"]),
                        })
                    accts_out.append({
                        "account": aname,
                        "available": aval["under"],
                        "available_fmt": pc.fmt_usd(aval["under"]) if aval["under"] else "—",
                        "unlocks_59half": aval["over"],
                        "unlocks_59half_fmt": pc.fmt_usd(aval["over"]) if aval["over"] else "—",
                        "total": aval["under"] + aval["over"],
                        "total_fmt": pc.fmt_usd(aval["under"] + aval["over"]),
                        "lots": acct_lots,
                    })
                banks_out.append({
                    "bank": bank["display"],
                    "available": bank["under65"],
                    "available_fmt": pc.fmt_usd(bank["under65"]) if bank["under65"] else "—",
                    "unlocks_59half": bank["over65"],
                    "unlocks_59half_fmt": pc.fmt_usd(bank["over65"]) if bank["over65"] else "—",
                    "total": bank["total"],
                    "total_fmt": pc.fmt_usd(bank["total"]),
                    "accounts": accts_out,
                })

            # Allocation rows from compute()["view3"] + per-bucket YTD $/% (v2.1 Item 5)
            bucket_ytd = pc.bucket_ytd_performance(
                lots, prices, start, home_value, baseline_home=(base or {}).get("home")
            )
            alloc_out = []
            for row in comp["view3"]:
                bname = str(row["bucket"]).replace(" (home, Zillow)", " (home)")
                dev_pp = row.get("deviation_pp")
                bytd = bucket_ytd.get(bname) or {
                    "ytd_dollar": None, "ytd_dollar_fmt": "—",
                    "ytd_pct": None, "ytd_pct_fmt": "—", "ytd_neg": False,
                }
                alloc_out.append({
                    "bucket": bname,
                    "actual": row["actual"],
                    "actual_fmt": pc.fmt_usd(row["actual"]),
                    "actual_pct": row["actual_pct"],
                    "actual_pct_fmt": pc.fmt_pct(row["actual_pct"]),
                    "target_pct": row["target_pct"],
                    "target_pct_fmt": pc.fmt_pct(row["target_pct"]),
                    "dev_pp": dev_pp,
                    "dev_pp_fmt": (
                        "--" if dev_pp is None
                        else ("%+.1fpp" % float(dev_pp))
                    ),
                    "rebal": row["rebalance"],
                    "rebal_fmt": pc.fmt_usd(row["rebalance"]),
                    **bytd,
                })

            # Drift chart series: actual = logged closes + today (gap-honest);
            # baseline = distinct dot; standard = ONE dashed segment (Jan-1 -> today).
            drift = comp["drift"]
            chart = pc.drift_chart_series(
                drift_rows,
                year=year,
                today_standard_total=drift.get("standard_total"),
                today_date=today.isoformat(),
                today_actual_total=comp["tnw"],
            )
            if chart is None:
                chart = {
                    "actual_dates": [],
                    "actual": [],
                    "baseline_point": None,
                    "gap": None,
                    "standard_dates": [],
                    "standard": [],
                    "baseline": base,
                }

            props = profile.get("properties") if isinstance(profile.get("properties"), list) else []
            primary_prop = props[0] if props and isinstance(props[0], dict) else {}
            home_address = str(primary_prop.get("address") or "")
            home_applied = primary_prop.get("applied_value")
            if home_applied in (None, ""):
                home_applied = home_value if home_value else ""

            fam_size = profile.get("family_size", "")
            derived_magi = pc.magi_ceiling_for_family_size(fam_size)
            backup_folder = str(profile.get("backup_folder") or "")

            has_holdings = bool(lots) or bool(home_value and home_value > 0)
            raw_prof = _read_json(self.profile_json, {}) if self.profile_json.is_file() else {}
            if not isinstance(raw_prof, dict):
                raw_prof = {}
            setup_configured = bool(
                raw_prof.get("setup_saved")
                or raw_prof.get("date_of_birth")
                or raw_prof.get("family_size") not in (None, "")
                or raw_prof.get("cap_note")
                or raw_prof.get("employer_medical_cover")
                or raw_prof.get("ss_owner_monthly")
                or raw_prof.get("ss_spouse_monthly")
                or raw_prof.get("other_annual_income")
                or raw_prof.get("other_realized_gains_current_year")
                or raw_prof.get("properties")
                or (
                    "magi_ceiling_annual" in raw_prof
                    and raw_prof.get("magi_ceiling_annual") not in (None, "")
                )
            )
            local_notice = _local_baseline_notice(drift.get("baseline_notice") or "")

            quotes_as_of = str(price_meta.get("as_of") or "").strip()
            if not quotes_as_of and prices and self.prices_cache.is_file():
                try:
                    mtime = datetime.datetime.fromtimestamp(self.prices_cache.stat().st_mtime)
                    quotes_as_of = mtime.strftime("%Y-%m-%d %H:%M")
                except OSError:
                    quotes_as_of = ""

            div_summary = pc.dividends_summary(
                lots, prices, profile, fetched_yields=price_meta.get("yields")
            )
            _sim = pc._simulate_projection_years(
                profile,
                lots=lots,
                prices=prices,
                home_value=home_value,
                today=today,
                live_dividends=div_summary["magi_countable_total"],
            )
            exp_proj = pc.expense_projection(profile, today=today, _sim=_sim)
            cap_proj = pc.capacity_projection(lots, prices, home_value, profile, today=today, _sim=_sim)
            strc_row = next((r for r in div_summary.get("rows", []) if r.get("ticker") == "STRC"), None)
            if strc_row and strc_row.get("yield_pct") is not None:
                cap_proj["strc_fetched_yield_pct"] = strc_row["yield_pct"]
                cap_proj["strc_fetched_yield_source"] = strc_row.get("yield_source", "fetched")
            _d_pp_raw = drift.get("drift_pp")
            fi_score_obj = pc.fi_score(
                exp_proj,
                cap_proj,
                liquidity_lt=comp["view2"]["lt"],
                drift_pp=(_d_pp_raw * 100.0 if _d_pp_raw is not None else None),
                lots=lots,
                profile=profile,
            )
            settings_v2 = pc.export_settings_v2(profile)
            all_notices = list(self.startup_notices)
            for rn in rollover.get("notices") or []:
                if rn not in all_notices:
                    all_notices.append(rn)
            t_notice = str(exp_proj.get("travel_migration_notice") or "").strip()
            if t_notice and t_notice not in all_notices:
                all_notices.append(t_notice)

            spending_obj = {
                "before65": sp["before65"],
                "before65_fmt": pc.fmt_usd(sp["before65"]),
                "before65_mo_fmt": (
                    pc.fmt_usd(sp["before65"] / 12.0)
                    if sp["before65"] is not None else "—"
                ),
                "after65_base": sp["after65_base"],
                "after65_base_fmt": pc.fmt_usd(sp["after65_base"]),
                "after65_allin": sp["after65_allin"],
                "after65_allin_fmt": pc.fmt_usd(sp["after65_allin"]),
                "turns65": sp["turns65"],
                "div_years": sp["div_years"],
                "under65_fmt": pc.fmt_usd(sp["under65"]),
                "ira_fmt": pc.fmt_usd(sp["ira"]),
                "realizable": sp["realizable"],
                "realizable_fmt": pc.fmt_usd(sp["realizable"]),
                "real_cash": sp["real_cash"],
                "real_cash_fmt": pc.fmt_usd(sp["real_cash"]),
                "cap": sp["cap"],
                "cap_fmt": pc.fmt_usd(sp["cap"]),
                "cap_note": cap_note,
                "realized": sp["realized"],
                "realized_fmt": pc.fmt_usd(sp["realized"]),
                "headroom": sp["headroom"],
                "headroom_fmt": pc.fmt_usd(sp["headroom"]),
                "magi": sp["magi"],
                "magi_fmt": pc.fmt_usd(sp["magi"]),
                "ceiling": sp["ceiling"],
                "ceiling_fmt": pc.fmt_usd(sp["ceiling"]),
                "other_fmt": pc.fmt_usd(sp["other"]),
                "magi_status": sp["magi_status"],
                "agi_total": sp["agi_total"],
                "agi_total_fmt": pc.fmt_usd(sp["agi_total"]),
                "agi_threshold": sp["agi_threshold"],
                "agi_threshold_fmt": pc.fmt_usd(sp["agi_threshold"]),
            }

            return {
                "data_dir": str(self.data_dir),
                "as_of": quotes_as_of,
                "has_quotes": bool(prices),
                "empty_state": {
                    "is_empty": not has_holdings,
                    "has_holdings": has_holdings,
                    "setup_configured": setup_configured,
                },
                "startup_notices": all_notices,
                "overview": {
                    "tnw": comp["tnw"],
                    "tnw_fmt": "$0" if not has_holdings else pc.fmt_usd(comp["tnw"]),
                    "liquid": comp["liquid"],
                    "liquid_fmt": "$0" if not has_holdings else pc.fmt_usd(comp["liquid"]),
                    "home_value": home_value,
                    "home_value_fmt": "$0" if not home_value else pc.fmt_usd(home_value),
                    "cards": cards,
                    "baseline_notice": local_notice,
                    "travel_migration_notice": t_notice,
                },
                "fi_score": fi_score_obj,
                "fisco_share": pc.fisco_share_payload(
                    fi_score_obj,
                    display_name=profile.get("share_display_name", ""),
                    as_of=today,
                ),
                "expenses": exp_proj,
                "capacity": cap_proj,
                "settings_v2": settings_v2,
                "magi": spending_obj,
                "spending": spending_obj,
                "liquidity": {
                    "banks": banks_out,
                    "available_total": tot_avail,
                    "available_total_fmt": "$0" if not has_holdings else pc.fmt_usd(tot_avail),
                    "unlocks_59half_total": tot_59,
                    "unlocks_59half_total_fmt": "$0" if not has_holdings else pc.fmt_usd(tot_59),
                    "grand_total": tot_avail + tot_59,
                    "grand_total_fmt": "$0" if not has_holdings else pc.fmt_usd(tot_avail + tot_59),
                },
                "holdings": {
                    "rows": holdings_out,
                    "total": hold_total,
                    "total_fmt": "$0" if not has_holdings else pc.fmt_usd(hold_total),
                    "accounts": reg,
                    "account_types": list(pc.ACCOUNT_TYPES),
                    "home": {
                        "address": home_address,
                        "applied_value": home_value,
                        "applied_value_fmt": "$0" if not home_value else pc.fmt_usd(home_value),
                        "last_estimate": primary_prop.get("last_estimate"),
                        "last_source": primary_prop.get("last_source") or "",
                        "last_asof": primary_prop.get("last_asof") or "",
                    },
                },
                "dividends": div_summary,
                "allocation": {
                    "rows": alloc_out,
                    "total": comp["tnw"],
                    "total_fmt": "$0" if not has_holdings else pc.fmt_usd(comp["tnw"]),
                },
                "drift": {
                    "year": year,
                    "baseline_date": drift.get("baseline_date") or "",
                    "baseline_total": drift.get("baseline_total"),
                    "baseline_total_fmt": pc.fmt_usd(drift.get("baseline_total")),
                    "baseline_liquid": drift.get("baseline_liquid"),
                    "baseline_liquid_fmt": pc.fmt_usd(drift.get("baseline_liquid")),
                    "baseline_home": drift.get("baseline_home"),
                    "baseline_home_fmt": pc.fmt_usd(drift.get("baseline_home")),
                    "today_total": drift.get("today_total"),
                    "today_total_fmt": pc.fmt_usd(drift.get("today_total")),
                    "actual_ytd": drift.get("actual_ytd"),
                    "actual_ytd_fmt": pc.fmt_pct(drift.get("actual_ytd")),
                    "standard_ytd": drift.get("standard_ytd"),
                    "standard_ytd_fmt": pc.fmt_pct(drift.get("standard_ytd")),
                    "drift_pp": drift.get("drift_pp"),
                    "drift_pp_fmt": _fmt_drift_pp(drift.get("drift_pp")),
                    "drift_dollar": drift.get("drift_dollar"),
                    "drift_dollar_fmt": pc.fmt_usd(drift.get("drift_dollar")),
                    "standard_total": drift.get("standard_total"),
                    "standard_total_fmt": pc.fmt_usd(drift.get("standard_total")),
                    "baseline_notice": local_notice,
                    "chart": chart,
                    "log_count": len(drift_rows),
                },
                "backup": (lambda _sets: {
                    "backup_folder": backup_folder,
                    "last_backup_time": _derive_last_backup_label(backup_folder, _sets)[0],
                    "last_backup_path": _derive_last_backup_label(backup_folder, _sets)[1],
                    "sets": _sets,
                    "suggested_folders": _detect_cloud_folders(),
                    "fetched_yield_count": len(price_meta.get("yields") or {}),
                    "dividend_override_count": len(
                        pc.normalize_dividend_overrides(profile.get("dividend_overrides"))
                    ),
                })(_backup_sets(backup_folder)),
                "setup": {
                    "setup_configured": setup_configured,
                    "family_size": fam_size,
                    "magi_ceiling_annual": (
                        profile.get("magi_ceiling_annual", "") if setup_configured else ""
                    ),
                    "derived_magi_ceiling": derived_magi,
                    "other_annual_income": (
                        profile.get("other_annual_income", 0.0) if setup_configured else ""
                    ),
                    "other_realized_gains_current_year": (
                        profile.get("other_realized_gains_current_year", 0.0)
                        if setup_configured else ""
                    ),
                    "date_of_birth": profile.get("date_of_birth", ""),
                    "ss_owner_monthly": (
                        profile.get("ss_owner_monthly", 0) if setup_configured else ""
                    ),
                    "ss_spouse_monthly": (
                        profile.get("ss_spouse_monthly", 0) if setup_configured else ""
                    ),
                    "after65_agi_threshold": (
                        profile.get("after65_agi_threshold", 63000) if setup_configured else ""
                    ),
                    "employer_medical_cover": bool(profile.get("employer_medical_cover")),
                    "cap_note": cap_note,
                    "home_address": home_address,
                    "home_applied_value": home_applied,
                    "home_purchase_price": profile.get("home_purchase_price", ""),
                    "share_display_name": profile.get("share_display_name", ""),
                },
            }

    # ---------------- mutations ----------------
    def add_holding(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            lots, _prof, accounts, _pr, _pm, _dr = self._load_state()
            bank = pc._s(payload.get("bank"))
            acct = pc._s(payload.get("account"))
            atype = pc._s(payload.get("account_type")) or "Taxable"
            asset = pc._s(payload.get("asset")).upper()
            shares = pc._fnum(payload.get("shares"))
            if not acct or not asset:
                return None, "Account and asset (ticker or CASH_USD) are required."
            if shares is None or shares <= 0:
                return None, "Shares / amount must be a positive number."
            if atype not in pc.ACCOUNT_TYPES:
                return None, "Account type must be one of: %s." % ", ".join(pc.ACCOUNT_TYPES)
            # Infer bank/account_type from existing account if omitted
            for a in self._account_registry(lots, accounts):
                if a.get("account") == acct:
                    if not bank and a.get("bank"):
                        bank = a["bank"]
                    if not payload.get("account_type") and a.get("account_type"):
                        atype = a["account_type"]
                    break
            raw = {
                "bank": bank,
                "account": acct,
                "account_type": atype,
                "asset": asset,
                "shares": str(shares),
                "cost_per_share": pc._s(payload.get("cost_per_share")),
                "acquired_date": pc._s(payload.get("acquired_date")),
                "sold_date": "",
                "sale_price_per_share": "",
            }
            errs = pc.validate_lot_rows([raw], existing=lots)
            if errs:
                return None, "Rejected: " + "; ".join(errs)
            new_lot = pc.row_to_lot(raw)
            if pc.is_cash_row(new_lot):
                # Enforce cash-balance rule: one CASH_USD row per account.
                existing_cash = [
                    l for l in lots
                    if pc.lot_status(l) == "Open"
                    and pc.is_cash_row(l)
                    and l.get("account") == acct
                ]
                if existing_cash:
                    if not payload.get("overwrite_cash"):
                        return None, (
                            f"{acct} already has a cash balance ({pc.fmt_usd(existing_cash[0].get('shares'))}). "
                            "Cash is one balance per account — edit the existing cash row instead of adding a second one."
                        )
                    keep = existing_cash[0]
                    if bank:
                        keep["bank"] = bank
                    if atype:
                        keep["account_type"] = atype
                    keep["asset"] = pc.CASH_ASSET
                    keep["shares"] = new_lot["shares"]
                    keep["cost"] = None
                    keep["acquired"] = ""
                    keep["sold_date"] = ""
                    keep["sale_price"] = None
                    msg = f"Updated {acct} cash balance to {pc.fmt_usd(new_lot['shares'])}."
                else:
                    lots.append(new_lot)
                    msg = f"Added {acct} cash balance {pc.fmt_usd(new_lot['shares'])}."
            else:
                lots.append(new_lot)
                msg = f"Added {pc._fmt_shares(new_lot['shares'])} {asset} to {acct}."
            pc.save_portfolio(str(self.portfolio_csv), lots)
            self._sync_accounts(lots, accounts)
            return self.build_dashboard(), msg

    def update_holding(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            lots, _prof, accounts, _pr, _pm, _dr = self._load_state()
            try:
                idx = int(payload.get("idx"))
            except (TypeError, ValueError):
                return None, "Missing or invalid lot index."
            if idx < 0 or idx >= len(lots):
                return None, "Lot not found (reload the page and try again)."
            cur = dict(lots[idx])
            shares = pc._fnum(payload.get("shares"))
            if shares is None or shares <= 0:
                return None, "Shares / amount must be a positive number."
            cur["shares"] = shares
            if "bank" in payload and pc._s(payload.get("bank")):
                cur["bank"] = pc._s(payload.get("bank"))
            if "account" in payload and pc._s(payload.get("account")):
                cur["account"] = pc._s(payload.get("account"))
            if "account_type" in payload and pc._s(payload.get("account_type")):
                atype = pc._s(payload.get("account_type"))
                if atype not in pc.ACCOUNT_TYPES:
                    return None, "Invalid account type."
                cur["account_type"] = atype
            if pc.is_cash_row(cur):
                cur = pc.normalize_cash_lot(cur)
                # Ensure no duplicate cash row in target account
                dup = [
                    j for j, l in enumerate(lots)
                    if j != idx and pc.lot_status(l) == "Open"
                    and pc.is_cash_row(l) and l.get("account") == cur["account"]
                ]
                if dup:
                    return None, (
                        f"{cur['account']} already has a cash row — cash is one balance per account."
                    )
            else:
                if "cost_per_share" in payload:
                    raw_cost = pc._s(payload.get("cost_per_share"))
                    if raw_cost == "":
                        cur["cost"] = None
                    else:
                        cval = pc._fnum(raw_cost)
                        if cval is None or cval < 0:
                            return None, "Cost per share must be numeric or blank."
                        cur["cost"] = cval
                if "acquired_date" in payload:
                    raw_acq = pc._s(payload.get("acquired_date"))
                    if raw_acq:
                        try:
                            datetime.date.fromisoformat(raw_acq)
                        except ValueError:
                            return None, "Acquired date must be YYYY-MM-DD or blank."
                    cur["acquired"] = raw_acq
            lots[idx] = cur
            pc.save_portfolio(str(self.portfolio_csv), lots)
            self._sync_accounts(lots, accounts)
            if pc.is_cash_row(cur):
                msg = f"Updated {cur['account']} cash balance to {pc.fmt_usd(cur['shares'])}."
            else:
                msg = f"Updated {cur['asset']} in {cur['account']} to {pc._fmt_shares(cur['shares'])} shares."
            return self.build_dashboard(), msg

    def delete_holding(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            lots, _prof, accounts, _pr, _pm, _dr = self._load_state()
            try:
                idx = int(payload.get("idx"))
            except (TypeError, ValueError):
                return None, "Missing or invalid lot index."
            if idx < 0 or idx >= len(lots):
                return None, "Lot not found."
            removed = lots.pop(idx)
            pc.save_portfolio(str(self.portfolio_csv), lots)
            self._sync_accounts(lots, accounts)
            if pc.is_cash_row(removed):
                msg = f"Removed {removed['account']} cash row (balance $0)."
            else:
                msg = f"Deleted {removed['asset']} lot from {removed['account']}."
            return self.build_dashboard(), msg

    def add_account(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            lots, _prof, accounts, _pr, _pm, _dr = self._load_state()
            bank = pc._s(payload.get("bank"))
            acct = pc._s(payload.get("account"))
            atype = pc._s(payload.get("account_type"))
            if not bank or not acct or atype not in pc.ACCOUNT_TYPES:
                return None, (
                    "Bank, account name, and valid account type (%s) are required."
                    % ", ".join(pc.ACCOUNT_TYPES)
                )
            reg = self._account_registry(lots, accounts)
            if any(a.get("account") == acct for a in reg):
                return None, f"Account {acct!r} already exists."
            reg.append({"bank": bank, "account": acct, "account_type": atype})
            pc.save_accounts(str(self.accounts_json), reg)
            return self.build_dashboard(), f"Added account {acct} ({bank}, {atype})."

    def update_home(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            profile = pc.load_profile(str(self.profile_json))
            props = profile.get("properties")
            if not isinstance(props, list) or not props:
                props = [{"address": "", "applied_value": 0, "last_estimate": None,
                          "last_source": "", "last_asof": ""}]
            primary = dict(props[0]) if isinstance(props[0], dict) else {}
            if "address" in payload:
                primary["address"] = pc._s(payload.get("address"))
            if "applied_value" in payload:
                val = pc._fnum(payload.get("applied_value"))
                if val is None or val < 0:
                    return None, "Applied home value must be a non-negative number."
                primary["applied_value"] = round(float(val))
            props[0] = primary
            profile["properties"] = props
            pc.save_profile(str(self.profile_json), profile)
            return (
                self.build_dashboard(),
                f"Saved home value: {pc.fmt_usd(primary.get('applied_value'))}.",
            )

    def update_setup(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            profile = pc.load_profile(str(self.profile_json))
            if "family_size" in payload:
                raw_fs = pc._s(payload.get("family_size"))
                if raw_fs == "":
                    profile["family_size"] = ""
                else:
                    derived = pc.magi_ceiling_for_family_size(raw_fs)
                    if derived is None:
                        return None, "Family size must be a positive whole number."
                    profile["family_size"] = int(raw_fs)
                    if payload.get("derive_magi_ceiling"):
                        profile["magi_ceiling_annual"] = derived
            if "magi_ceiling_annual" in payload and not payload.get("derive_magi_ceiling"):
                raw_mc = pc._s(payload.get("magi_ceiling_annual"))
                if raw_mc == "":
                    profile["magi_ceiling_annual"] = ""
                else:
                    mc = pc._fnum(raw_mc)
                    if mc is None or mc < 0:
                        return None, "MAGI ceiling must be a non-negative number."
                    profile["magi_ceiling_annual"] = round(float(mc))
            for num_field in (
                "other_annual_income",
                "other_realized_gains_current_year",
                "ss_owner_monthly",
                "ss_spouse_monthly",
                "after65_agi_threshold",
            ):
                if num_field in payload:
                    raw = pc._s(payload.get(num_field))
                    if raw == "":
                        profile[num_field] = "" if num_field == "after65_agi_threshold" else 0
                    else:
                        v = pc._fnum(raw)
                        if v is None or v < 0:
                            return None, f"{num_field} must be a non-negative number."
                        profile[num_field] = float(v)
            if "date_of_birth" in payload:
                raw_dob = payload.get("date_of_birth")
                if raw_dob in (None, ""):
                    profile["date_of_birth"] = ""
                else:
                    dob = pc.normalize_dob(raw_dob)
                    if not dob:
                        return None, "Date of birth must be YYYY-MM or YYYY-MM-DD."
                    profile["date_of_birth"] = dob
            if "employer_medical_cover" in payload:
                profile["employer_medical_cover"] = bool(payload.get("employer_medical_cover"))
            if "cap_note" in payload:
                profile["cap_note"] = pc._s(payload.get("cap_note"))
            if "share_display_name" in payload:
                profile["share_display_name"] = pc._s(payload.get("share_display_name"))[:48]
            if "home_purchase_price" in payload:
                hpp = pc._s(payload.get("home_purchase_price"))
                if hpp == "":
                    profile["home_purchase_price"] = ""
                else:
                    v = pc._fnum(hpp)
                    if v is None or v < 0:
                        return None, "Home purchase price must be numeric or blank."
                    profile["home_purchase_price"] = round(float(v))
            if "home_address" in payload or "home_applied_value" in payload:
                props = profile.get("properties")
                if not isinstance(props, list) or not props:
                    props = [{"address": "", "applied_value": 0, "last_estimate": None,
                              "last_source": "", "last_asof": ""}]
                primary = dict(props[0]) if isinstance(props[0], dict) else {}
                if "home_address" in payload:
                    primary["address"] = pc._s(payload.get("home_address"))
                if "home_applied_value" in payload:
                    raw_hv = pc._s(payload.get("home_applied_value"))
                    if raw_hv != "":
                        hv = pc._fnum(raw_hv)
                        if hv is None or hv < 0:
                            return None, "Applied home value must be a non-negative number."
                        primary["applied_value"] = round(float(hv))
                props[0] = primary
                profile["properties"] = props
            profile["setup_saved"] = True
            pc.save_profile(str(self.profile_json), profile)
            return self.build_dashboard(), "Setup saved to profile.json."

    def upload_csv(self, csv_text: str, filename: str = "upload.csv") -> tuple[dict | None, str, list]:
        with self.lock:
            lots, _prof, accounts, _pr, _pm, _dr = self._load_state()
            lines = [ln for ln in (csv_text or "").splitlines() if ln.strip()]
            if not lines:
                return None, "CSV is empty — nothing changed.", []
            try:
                reader = csv.DictReader(lines)
                rows = list(reader)
            except csv.Error as exc:
                return None, f"Cannot parse CSV: {exc}", []
            if not rows:
                return None, "CSV has header only (0 rows) — nothing changed.", []
            # Normalize known headers case-insensitively (same as desktop paste)
            known = set(pc.LOT_FIELDS)
            fixed = [
                {
                    (k.strip().lower() if k and k.strip().lower() in known else k): v
                    for k, v in r.items()
                }
                for r in rows
            ]
            errs = pc.validate_lot_rows(fixed, existing=lots)
            if errs:
                shown = "\n".join(errs[:12])
                if len(errs) > 12:
                    shown += f"\n… and {len(errs) - 12} more"
                return None, f"REJECTED — nothing changed:\n{shown}", []
            new_accts = pc.new_accounts_in_upload(lots, fixed, registry=accounts)
            skipped_ambiguous: list[str] = []
            merged, ins, derrs, collapses = pc.merge_upload_detailed(
                lots, fixed, registry=accounts, skipped_out=skipped_ambiguous
            )
            if derrs:
                return None, "REJECTED — nothing changed:\n" + "\n".join(derrs), []
            updated = max(0, len(fixed) - len(ins) - len(skipped_ambiguous))
            pc.save_portfolio(str(self.portfolio_csv), merged)
            self._sync_accounts(merged, accounts)
            full, _short = pc.upload_result_text(
                len(fixed), updated, len(ins), filename, collapses=collapses
            )
            if skipped_ambiguous:
                full = (
                    f"{full}\n"
                    f"Skipped {len(skipped_ambiguous)} ambiguous row(s) to avoid duplicates:\n"
                    + "\n".join(f"- {w}" for w in skipped_ambiguous[:10])
                )
            if new_accts:
                full = (
                    f"{full}\n"
                    f"Warning — added new account(s) not previously in registry: "
                    f"{', '.join(new_accts)}. Check spelling if you meant an existing account."
                )
            return self.build_dashboard(), full, collapses

    def export_csv_bytes(self) -> tuple[bytes, str]:
        with self.lock:
            lots, _prof, _accts, _pr, _pm, _dr = self._load_state()
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=pc.LOT_FIELDS)
            w.writeheader()
            w.writerows(_template_row_dicts(lots))
            stamp = datetime.date.today().strftime("%Y%m%d")
            return buf.getvalue().encode("utf-8"), f"portfolio-backup-{stamp}.csv"

    @staticmethod
    def _fetch_yahoo_trailing_yield(
        ticker: str,
        price: float | None,
        timeout: float = YIELD_PER_TICKER_TIMEOUT_S,
    ) -> float | None:
        """Best-effort trailing 12-month dividend yield (%) from Yahoo chart events=div."""
        if not price or price <= 0:
            return None
        sym = pc.YAHOO.get(ticker, ticker)
        url = (
            f"https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{urllib.parse.quote(sym, safe='')}?range=1y&interval=1mo&events=div"
        )
        req = urllib.request.Request(url, headers={"User-Agent": YAHOO_USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            res = (data.get("chart") or {}).get("result") or []
            if not res:
                return None
            divs = ((res[0].get("events") or {}).get("dividends") or {})
            if not isinstance(divs, dict) or not divs:
                return None
            annual_div = sum(
                float(ev.get("amount") or 0.0)
                for ev in divs.values()
                if isinstance(ev, dict) and float(ev.get("amount") or 0.0) > 0
            )
            if annual_div <= 0:
                return None
            return round((annual_div / float(price)) * 100.0, 4)
        except Exception:  # noqa: BLE001 - best-effort yield fetch never breaks quote refresh
            return None

    def refresh_quotes(self) -> tuple[dict, str, dict]:
        with self.lock:
            lots, _prof, _accts, cached_prices, price_meta, _dr = self._load_state()
            tickers = sorted({
                l["asset"] for l in pc.open_lots(lots)
                if l.get("asset") and not pc.is_cash_row(l)
            } | set(pc.STD_START_TICKERS))
            prices = dict(cached_prices)
            day_pct = dict(price_meta.get("day_pct") or {})
            yields = dict(price_meta.get("yields") or {})
            refreshed: list[str] = []
            errors: list[str] = []

            def _safe_quote(tk: str):
                try:
                    return tk, self.quote_fetcher(tk)
                except Exception as exc:  # noqa: BLE001
                    return tk, (None, None, f"{tk}: {exc}")

            if tickers:
                max_w = min(6, max(1, len(tickers)))
                with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as qpool:
                    for tk, (p, dp, err) in qpool.map(_safe_quote, tickers):
                        if p is not None:
                            prices[tk] = p
                            refreshed.append(tk)
                            if dp is not None:
                                day_pct[tk] = dp
                        elif err:
                            errors.append(err)

            # Yield fetch runs in parallel with a strict capped budget so slow/hung
            # Yahoo dividend endpoints can never block or fail quote refresh.
            yield_candidates: list[tuple[str, float]] = []
            y_fetcher = getattr(self, "yield_fetcher", None)
            should_fetch_yields = y_fetcher is not None or self.quote_fetcher is fetch_yahoo_quote
            if should_fetch_yields and refreshed:
                for tk in refreshed:
                    tu = pc._s(tk).upper()
                    if pc.DIVIDEND_DEFAULT_CHARACTER.get(tu) != "None":
                        yield_candidates.append((tu, prices[tk]))

            yields_updated: list[str] = []
            yields_failed: list[str] = []
            if yield_candidates:
                budget = max(0.05, float(getattr(self, "yield_budget_sec", YIELD_TOTAL_BUDGET_S)))
                per_t = max(0.05, float(getattr(self, "yield_ticker_timeout_sec", YIELD_PER_TICKER_TIMEOUT_S)))

                def _safe_yield(item: tuple[str, float]):
                    tu, px = item
                    try:
                        if y_fetcher is not None:
                            return tu, y_fetcher(tu, px), None
                        return tu, self._fetch_yahoo_trailing_yield(tu, px, timeout=per_t), None
                    except Exception as exc:  # noqa: BLE001
                        return tu, None, str(exc)

                ypool = concurrent.futures.ThreadPoolExecutor(
                    max_workers=min(6, len(yield_candidates))
                )
                try:
                    fut_map = {ypool.submit(_safe_yield, item): item[0] for item in yield_candidates}
                    done, not_done = concurrent.futures.wait(fut_map.keys(), timeout=budget)
                    for fut in done:
                        tu_key = fut_map[fut]
                        try:
                            tu, yv, yerr = fut.result(timeout=0)
                            if yerr is not None:
                                yields_failed.append(tu)
                            elif yv is not None and float(yv) >= 0:
                                yields[tu] = round(float(yv), 4)
                                yields_updated.append(tu)
                        except Exception:  # noqa: BLE001
                            yields_failed.append(tu_key)
                    for fut in not_done:
                        fut.cancel()
                        yields_failed.append(fut_map[fut])
                finally:
                    ypool.shutdown(wait=False, cancel_futures=True)

            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            if refreshed:
                pc.save_price_cache(
                    str(self.prices_cache), prices, now_str, day_pct=day_pct, yields=yields
                )
            # Refresh unadjusted year-start closes for all STANDARD tickers so stale
            # auto_adjust=True cached values (e.g. VTI adjclose) heal automatically.
            year = datetime.date.today().year
            have_ys = pc.cached_year_start(str(self.prices_cache), year)
            ys_updated = False
            for t in pc.STD_START_TICKERS:
                try:
                    ys_val = self.year_start_fetcher(t, year)
                except Exception:  # noqa: BLE001
                    ys_val = None
                if ys_val is not None:
                    have_ys[t] = ys_val
                    ys_updated = True
            if ys_updated and have_ys:
                raw_cache = _read_json(self.prices_cache, {})
                if not isinstance(raw_cache, dict):
                    raw_cache = {}
                ys_all = raw_cache.get("year_start")
                if not isinstance(ys_all, dict):
                    ys_all = {}
                    raw_cache["year_start"] = ys_all
                ys_all[str(year)] = have_ys
                with open(self.prices_cache, "w", encoding="utf-8") as fh:
                    json.dump(raw_cache, fh, indent=1, sort_keys=True)
            dash = self.build_dashboard()
            total_q = len(tickers)
            total_y = len(yield_candidates)
            yield_note = ""
            if yields_failed:
                yield_note = (
                    f"; yields {len(yields_updated)}/{total_y} updated, "
                    f"{len(yields_failed)} timed out/unavailable "
                    f"(kept last-known yields)"
                )
            elif yields_updated:
                yield_note = f"; yields {len(yields_updated)}/{total_y} updated"
            if refreshed and not errors:
                msg = f"Refreshed {len(refreshed)}/{total_q} quotes as of {now_str}{yield_note}."
            elif refreshed and errors:
                msg = (
                    f"Refreshed {len(refreshed)}/{total_q} quotes as of {now_str}; "
                    f"{len(errors)}/{total_q} kept last-known ({'; '.join(errors[:3])}){yield_note}."
                )
            else:
                msg = (
                    f"Quote refresh unavailable (0/{total_q}) — kept last-known prices "
                    f"({'; '.join(errors[:3]) or 'no tickers'})."
                )
            return dash, msg, {
                "refreshed": refreshed,
                "errors": errors,
                "yields_updated": yields_updated,
                "yields_kept_last_known": yields_failed,
                "as_of": now_str,
            }

    def update_dividend_override(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            tk = pc._s(payload.get("ticker")).upper()
            if not tk:
                return None, "Ticker is required for dividend override."
            profile = pc.load_profile(str(self.profile_json))
            overrides = pc.normalize_dividend_overrides(profile.get("dividend_overrides"))
            entry = dict(overrides.get(tk) or {})

            if "yield_pct" in payload:
                raw_y = payload.get("yield_pct")
                if raw_y is None or str(raw_y).strip() == "":
                    entry.pop("yield_pct", None)
                else:
                    yv = pc._fnum(raw_y)
                    if yv is None or yv < 0 or yv > 100:
                        return None, f"Invalid yield % for {tk} (must be 0–100 or blank to clear)."
                    entry["yield_pct"] = round(float(yv), 4)

            if "character" in payload:
                raw_c = payload.get("character")
                if raw_c is None or str(raw_c).strip() == "":
                    entry.pop("character", None)
                else:
                    ch = pc.normalize_dividend_character(raw_c)
                    if ch is None:
                        return None, f"Invalid dividend character for {tk}."
                    entry["character"] = ch

            if entry:
                overrides[tk] = entry
            else:
                overrides.pop(tk, None)
            profile["dividend_overrides"] = overrides
            pc.save_profile(str(self.profile_json), profile)
            return self.build_dashboard(), f"Saved dividend override for {tk}."

    def set_backup_folder(self, folder: str) -> tuple[dict | None, str]:
        with self.lock:
            folder = pc._s(folder)
            if not folder:
                return None, "Backup folder path cannot be empty."
            if not os.path.isdir(folder):
                return None, f"Folder does not exist: {folder}"
            profile = pc.load_profile(str(self.profile_json))
            profile["backup_folder"] = folder
            pc.save_profile(str(self.profile_json), profile)
            return self.build_dashboard(), f"Backup folder saved: {folder}"

    def export_settings_json_bytes(self) -> tuple[bytes, str]:
        with self.lock:
            profile = pc.load_profile(str(self.profile_json))
            payload = pc.export_settings_v2(profile)
            raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
            fname = f"portfolio-settings-{datetime.date.today().strftime('%Y%m%d')}.json"
            return raw, fname

    def upload_settings_json(self, json_text: str, filename: str = "settings.json") -> tuple[dict | None, str]:
        with self.lock:
            if not (json_text or "").strip():
                return None, "Settings JSON file is empty — nothing changed."
            try:
                parsed = json.loads(json_text)
            except ValueError as exc:
                return None, f"Invalid JSON in {filename}: {exc}"
            profile = pc.load_profile(str(self.profile_json))
            try:
                new_prof, summary = pc.import_settings_v2(profile, parsed)
            except ValueError as exc:
                return None, f"Settings import rejected: {exc}"
            pc.save_profile(str(self.profile_json), new_prof)
            return (
                self.build_dashboard(),
                f"Imported settings ({filename}, format v{summary['format_version']}, "
                f"DOB {summary['dob'] or 'unset'}, family {summary['family_size'] or 'unset'}, "
                f"{summary['child_count']} child DOB(s)).",
            )

    def update_v2_inputs(self, payload: dict) -> tuple[dict | None, str]:
        with self.lock:
            profile = pc.load_profile(str(self.profile_json))
            try:
                merged_data = pc.export_settings_v2(profile)
                for key in ("expense_inputs", "tax_inputs", "growth_pct", "volatility_pct", "monte_carlo"):
                    if isinstance(payload.get(key), dict):
                        cur = dict(merged_data.get(key) or {})
                        cur.update(payload[key])
                        merged_data[key] = cur
                if isinstance(payload.get("profile"), dict):
                    pcur = dict(merged_data.get("profile") or {})
                    pcur.update(payload["profile"])
                    merged_data["profile"] = pcur
                new_prof, _summary = pc.import_settings_v2(profile, merged_data)
            except ValueError as exc:
                return None, str(exc)
            pc.save_profile(str(self.profile_json), new_prof)
            return self.build_dashboard(), "Projection assumptions saved to profile.json."

    def run_encrypted_backup(self, passphrase: str, confirm: str) -> tuple[dict | None, str]:
        with self.lock:
            if not passphrase:
                return None, "Passphrase is required (never stored)."
            if confirm != passphrase:
                return None, "Passphrases do not match — retype both."
            lots, profile, _accts, _pr, _pm, _dr = self._load_state()
            folder = str(profile.get("backup_folder") or "").strip()
            if not folder or not os.path.isdir(folder):
                return None, "Set an existing backup folder first."
            drift_rows = []
            try:
                with open(self.drift_log, newline="", encoding="utf-8") as fh:
                    drift_rows = list(csv.DictReader(fh))
            except OSError:
                pass
            datasets = {
                "lots": _template_row_dicts(lots),
                "profile": dict(profile),
                "drift": drift_rows,
                "prices": _read_json(self.prices_cache, {}),
                "accounts": _read_json(self.accounts_json, {"accounts": []}),
            }
            try:
                enc_bytes, manifest = pc.backup_encrypt_single(datasets, passphrase)
            except (ValueError, RuntimeError) as exc:
                return None, f"Backup failed: {exc}"
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M")
            out_name = f"backup-{stamp}.rpb"
            out_path = os.path.join(folder, out_name)
            if os.path.exists(out_path):
                stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                out_name = f"backup-{stamp}.rpb"
                out_path = os.path.join(folder, out_name)
            try:
                with open(out_path, "wb") as fh:
                    fh.write(enc_bytes)
                # Verify newly written .rpb decrypts cleanly BEFORE pruning older backups
                with open(out_path, "rb") as fh:
                    pc.backup_decrypt_single(fh.read(), passphrase)
            except (OSError, ValueError, RuntimeError) as exc:
                try:
                    if os.path.exists(out_path):
                        os.remove(out_path)
                except OSError:
                    pass
                return None, f"Backup verification failed (older backups untouched): {exc}"

            # Keep only the latest .rpb backup — prune older backup-*.rpb files
            pruned = 0
            for old_name in _all_rpb_files(folder):
                if old_name == out_name:
                    continue
                try:
                    os.remove(os.path.join(folder, old_name))
                    pruned += 1
                except OSError:
                    pass

            profile["last_backup_time"] = stamp[:8] + " " + stamp[9:13]
            profile["last_backup_path"] = out_path
            pc.save_profile(str(self.profile_json), profile)
            counts = manifest["counts"]
            yield_cnt = len((datasets["prices"] or {}).get("yields") or {})
            div_ov_cnt = len(pc.normalize_dividend_overrides(profile.get("dividend_overrides")))
            prune_note = f" Pruned {pruned} older .rpb backup(s)." if pruned else ""
            return (
                self.build_dashboard(),
                f"Backed up {counts['lots']} rows + {counts['accounts']} accounts + settings "
                f"({div_ov_cnt} dividend override(s)) + {counts['drift']} drift + "
                f"{counts['prices']} prices ({yield_cnt} fetched dividend yield(s); annual amounts computed) "
                f"to {out_path} (verified AES-256-GCM).{prune_note}",
            )

    def restore_encrypted_backup(self, set_name: str, passphrase: str) -> tuple[dict | None, str]:
        with self.lock:
            if not passphrase:
                return None, "Passphrase is required to restore."
            profile = pc.load_profile(str(self.profile_json))
            folder = str(profile.get("backup_folder") or "").strip()
            if not folder or not os.path.isdir(folder):
                return None, "Set the backup folder first."
            # Prevent path traversal: set_name must be a valid direct child .rpb backup file
            valid_sets = _all_rpb_files(folder)
            if set_name not in valid_sets or not set_name.endswith(".rpb"):
                return None, f"Backup file not found: {set_name}"
            setdir = os.path.join(folder, set_name)
            try:
                with open(setdir, "rb") as fh:
                    raw_bytes = fh.read()
                data, _manifest = pc.backup_decrypt_single(raw_bytes, passphrase)
            except (ValueError, OSError, RuntimeError) as exc:
                return None, f"Restore failed: {exc} Current data untouched."
            problems = pc.validate_lot_rows(data.get("lots") or [])
            if not isinstance(data.get("profile"), dict):
                problems.append("settings set is corrupt")
            if not isinstance(data.get("accounts"), dict) or not isinstance(
                data.get("accounts", {}).get("accounts"), list
            ):
                problems.append("account registry set is corrupt")
            if not isinstance(data.get("drift"), list):
                problems.append("drift-log set is corrupt")
            if not isinstance(data.get("prices"), dict):
                problems.append("price-cache set is corrupt")
            if problems:
                return None, "Restore failed — set invalid, current data untouched:\n" + "\n".join(problems[:8])
            restored_lots, collapses = pc.collapse_cash_rows(
                [pc.row_to_lot(r) for r in (data.get("lots") or [])]
            )
            try:
                pc.save_portfolio(str(self.portfolio_csv), restored_lots)
                prof = dict(pc.PROFILE_DEFAULTS)
                prof.update(data["profile"])
                prof["backup_folder"] = folder
                today_str = datetime.date.today().strftime("%Y-%m-%d")
                prof["last_backup_time"] = f"{today_str} (restored {set_name})"
                prof["last_backup_path"] = setdir
                pc.save_profile(str(self.profile_json), prof)
                with open(self.drift_log, "w", newline="", encoding="utf-8") as fh:
                    w = csv.DictWriter(
                        fh,
                        fieldnames=["date", "liquid", "home", "actual_total", "standard_total"],
                    )
                    w.writeheader()
                    w.writerows(data["drift"])
                with open(self.prices_cache, "w", encoding="utf-8") as fh:
                    json.dump(data["prices"], fh, indent=1, sort_keys=True)
                pc.save_accounts(str(self.accounts_json), data["accounts"]["accounts"])
            except OSError as exc:
                return None, f"Restore failed mid-write: {exc}"
            msg = f"Restored {set_name}: {len(restored_lots)} rows + settings + drift + prices + registry."
            if collapses:
                msg += "\n" + pc.format_cash_collapse_notice(collapses, mode="load")
            return self.build_dashboard(), msg

    def erase_all_data(self, confirm: str) -> tuple[dict | None, str]:
        """Wipe local app data files (portfolio, profile, drift log, prices
        cache, accounts registry) so the user returns to a fresh empty Get
        Started dashboard. Encrypted backups in the backup folder are NEVER
        touched."""
        with self.lock:
            if pc._s(confirm).upper() != "ERASE":
                return None, "Type ERASE in the confirmation box to erase all local app data."
            removed = []
            for p in (
                self.portfolio_csv,
                self.profile_json,
                self.drift_log,
                self.prices_cache,
                self.accounts_json,
            ):
                if p.exists():
                    try:
                        p.unlink()
                        removed.append(p.name)
                    except OSError as exc:
                        return None, f"Could not remove {p.name}: {exc}"
            return (
                self.build_dashboard(),
                f"Erased local app data ({', '.join(removed) or 'already empty'}). "
                "Your encrypted backups in the backup folder were NOT touched. "
                "You can now upload a clean CSV + settings JSON or restore a backup.",
            )

    def seed_drift(self, date_str: str, liquid, home) -> tuple[dict | None, str]:
        with self.lock:
            row, msg = pc.seed_drift_baseline(str(self.drift_log), date_str, liquid, home)
            if row is None:
                return None, msg
            return self.build_dashboard(), msg

    def log_today_close(self) -> tuple[dict | None, str]:
        with self.lock:
            dash = self.build_dashboard()
            std_total = dash["drift"].get("standard_total")
            if std_total is None:
                return None, (
                    dash["drift"].get("baseline_notice")
                    or "Cannot log close: drift baseline or standard total is missing."
                )
            msg = pc.append_close(
                str(self.drift_log),
                dash["overview"]["liquid"],
                dash["overview"]["home_value"],
                dash["overview"]["tnw"],
                std_total,
            )
            return self.build_dashboard(), msg


def make_handler(store: LocalStore, token: str, static_dir: Path = STATIC_DIR):
    """Build a token-gated, loopback-checked HTTP request handler class."""

    class LocalHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):  # noqa: A002 - stdlib signature
            # Never log tokens, query strings, or request bodies.
            return

        def _valid_host(self) -> bool:
            host = (self.headers.get("Host") or "").strip().lower()
            port = self.server.server_address[1]
            return host in (f"127.0.0.1:{port}", f"localhost:{port}")

        def _valid_origin(self) -> bool:
            origin = (self.headers.get("Origin") or "").strip().lower()
            if not origin:
                return True
            port = self.server.server_address[1]
            return origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

        def _check_token(self, query_params: dict | None = None) -> bool:
            hdr = (self.headers.get("X-Portfolio-Token") or "").strip()
            if hdr and hmac.compare_digest(hdr, token):
                return True
            if query_params:
                qtok = (query_params.get("token") or [""])[0]
                if qtok and hmac.compare_digest(qtok, token):
                    return True
            return False

        def _send_bytes(
            self,
            status: int,
            body: bytes,
            content_type: str,
            extra_headers: dict[str, str] | None = None,
        ):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, data: dict):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, body, "application/json; charset=utf-8")

        def _read_json_body(self) -> tuple[dict | None, str | None]:
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                return None, "Invalid Content-Length."
            if length < 0 or length > MAX_BODY_BYTES:
                return None, "Request payload too large."
            raw = self.rfile.read(length) if length else b"{}"
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except ValueError:
                return None, "Invalid JSON body."
            if not isinstance(parsed, dict):
                return None, "JSON body must be an object."
            return parsed, None

        def do_GET(self):
            if not self._valid_host():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden host."})
                return
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            # Static assets (CSS/JS contain zero portfolio data)
            if path in ("/static/style.css", "/static/app.js", "/static/mc.js"):
                fname = path.split("/")[-1]
                fpath = static_dir / fname
                if not fpath.is_file():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
                    return
                ctype = (
                    "text/css; charset=utf-8"
                    if fname.endswith(".css")
                    else "application/javascript; charset=utf-8"
                )
                self._send_bytes(HTTPStatus.OK, fpath.read_bytes(), ctype)
                return

            if path == "/healthz":
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if path == "/":
                if not self._check_token(qs):
                    html = (
                        "<!doctype html><html><body style='font-family:system-ui;padding:32px'>"
                        "<h2>Launch token required</h2>"
                        "<p>Open the full <code>http://127.0.0.1:&lt;port&gt;/?token=...</code> "
                        "URL printed by <code>python local_app.py</code>.</p>"
                        "</body></html>"
                    ).encode("utf-8")
                    self._send_bytes(HTTPStatus.UNAUTHORIZED, html, "text/html; charset=utf-8")
                    return
                index_path = static_dir / "index.html"
                html_text = index_path.read_text(encoding="utf-8").replace(
                    "__PORTFOLIO_TOKEN__", token
                )
                self._send_bytes(
                    HTTPStatus.OK,
                    html_text.encode("utf-8"),
                    "text/html; charset=utf-8",
                )
                return

            if path.startswith("/api/"):
                if not self._check_token(qs):
                    self._send_json(
                        HTTPStatus.UNAUTHORIZED,
                        {"error": "Unauthorized — missing or invalid launch token."},
                    )
                    return
                if path == "/api/dashboard":
                    self._send_json(HTTPStatus.OK, store.build_dashboard())
                    return
                if path == "/api/export.csv":
                    data, fname = store.export_csv_bytes()
                    self._send_bytes(
                        HTTPStatus.OK,
                        data,
                        "text/csv; charset=utf-8",
                        extra_headers={
                            "Content-Disposition": f'attachment; filename="{fname}"'
                        },
                    )
                    return
                if path == "/api/export-settings.json":
                    data, fname = store.export_settings_json_bytes()
                    self._send_bytes(
                        HTTPStatus.OK,
                        data,
                        "application/json; charset=utf-8",
                        extra_headers={
                            "Content-Disposition": f'attachment; filename="{fname}"'
                        },
                    )
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint."})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

        def do_POST(self):
            if not self._valid_host() or not self._valid_origin():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden host/origin."})
                return
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            if not path.startswith("/api/"):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
                return
            if not self._check_token():
                self._send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {"error": "Unauthorized — missing or invalid launch token."},
                )
                return
            body, err = self._read_json_body()
            if err:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": err})
                return

            if path == "/api/holding/add":
                dash, msg = store.add_holding(body)
            elif path == "/api/holding/update":
                dash, msg = store.update_holding(body)
            elif path == "/api/holding/delete":
                dash, msg = store.delete_holding(body)
            elif path == "/api/account/add":
                dash, msg = store.add_account(body)
            elif path == "/api/home":
                dash, msg = store.update_home(body)
            elif path == "/api/setup":
                dash, msg = store.update_setup(body)
            elif path == "/api/v2-inputs":
                dash, msg = store.update_v2_inputs(body)
            elif path == "/api/dividend-override":
                dash, msg = store.update_dividend_override(body)
            elif path == "/api/upload-settings":
                dash, msg = store.upload_settings_json(
                    body.get("json_text") or "",
                    filename=pc._s(body.get("filename")) or "settings.json",
                )
            elif path == "/api/upload-csv":
                dash, msg, collapses = store.upload_csv(
                    body.get("csv_text") or "",
                    filename=pc._s(body.get("filename")) or "upload.csv",
                )
                if dash is None:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": msg})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {"dashboard": dash, "message": msg, "collapses": collapses},
                )
                return
            elif path == "/api/refresh-quotes":
                dash, msg, meta = store.refresh_quotes()
                self._send_json(
                    HTTPStatus.OK,
                    {"dashboard": dash, "message": msg, "meta": meta},
                )
                return
            elif path == "/api/backup/folder":
                dash, msg = store.set_backup_folder(body.get("folder") or "")
            elif path == "/api/backup/run":
                dash, msg = store.run_encrypted_backup(
                    str(body.get("passphrase") or ""),
                    str(body.get("confirm_passphrase") or ""),
                )
            elif path == "/api/backup/restore":
                dash, msg = store.restore_encrypted_backup(
                    str(body.get("set_name") or ""),
                    str(body.get("passphrase") or ""),
                )
            elif path == "/api/erase-all":
                dash, msg = store.erase_all_data(str(body.get("confirm") or ""))
            elif path == "/api/drift/seed":
                dash, msg = store.seed_drift(
                    body.get("date"), body.get("liquid"), body.get("home")
                )
            elif path == "/api/drift/log-close":
                dash, msg = store.log_today_close()
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint."})
                return

            if dash is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": msg})
                return
            self._send_json(HTTPStatus.OK, {"dashboard": dash, "message": msg})

    return LocalHandler


def create_server(
    data_dir: Path = HERE,
    port: int = 0,
    token: str | None = None,
    quote_fetcher=None,
    year_start_fetcher=None,
) -> tuple[ThreadingHTTPServer, str, LocalStore]:
    """Create a loopback-only (127.0.0.1) token-gated local server."""
    tok = token or secrets.token_urlsafe(32)
    store = LocalStore(
        data_dir=data_dir,
        quote_fetcher=quote_fetcher,
        year_start_fetcher=year_start_fetcher,
    )
    handler_cls = make_handler(store, tok)
    server = ThreadingHTTPServer((BIND_HOST, int(port)), handler_cls)
    return server, tok, store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Retirement Portfolio — local web UI (127.0.0.1 only, token-gated)."
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Local TCP port on 127.0.0.1 (default: 0 = OS-assigned free port).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=HERE,
        help="Directory holding portfolio.csv, profile.json, drift_log.csv, prices_cache.json, accounts.json.",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Do not automatically open the browser.",
    )
    args = parser.parse_args(argv)
    server, tok, _store = create_server(data_dir=args.data_dir, port=args.port)
    bound_port = server.server_address[1]
    url = f"http://{BIND_HOST}:{bound_port}/?token={tok}"
    print(f"Retirement Portfolio (local only, {BIND_HOST})", flush=True)
    print(f"Data dir: {args.data_dir.resolve()}", flush=True)
    print(f"Open: {url}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    if not args.no_open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping local server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
