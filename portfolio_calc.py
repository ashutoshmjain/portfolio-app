#!/usr/bin/env python3
"""Portfolio computation core — no GUI imports, headless-testable.

Ports the math from ~/workspace/portfolio/build_dashboard.py (Google Sheets
version) to local Python. Reads portfolio.csv lots (via positions_from_lots),
fetches prices via yfinance (with a last-known cache fallback), and computes
all views + drift. Legacy holdings.yaml / cost_basis.csv readers are kept
for migration reference only.

NEVER executes trades, NEVER touches Google Sheets, NEVER asks for passwords.
"""
import csv
import datetime
import json
import os
import threading
import time

# Yahoo Finance client. Imported ONCE here, on the main thread, at startup:
# a first import inside the refresh worker is fatal — the import burst can
# trigger garbage collection of tkinter objects in that thread, and their
# finalizers call into Tk, deadlocking against the main thread's Tcl loop.
try:
    import yfinance as yf
except ImportError:
    yf = None

# ---- Constants (mirroring the sheet) ----
# Account access buckets by TYPE — never by name. A fresh copy of the app
# must not know its first owner's account names, and new accounts must
# appear without a code change. Traditional/Roth IRA unlock at 59½;
# Cash/Taxable/HSA (and untyped accounts) are available now.
LOCKED_TYPES = {"Traditional IRA", "Roth IRA"}

BUCKETS = ["BTC & related", "Gold & silver", "Equities", "Cash & cash-like",
           "Real Estate (home, Zillow)"]
TARGETS = [0.15, 0.15, 0.35, 0.15, 0.20]

# Ticker -> bucket. Anything not listed here is Equities (sheet's "E" code).
TICKER_BUCKET = {
    "BTC": "BTC & related", "ETH": "BTC & related", "ARKB": "BTC & related",
    "IBIT": "BTC & related", "TBIT": "BTC & related", "MSTR": "BTC & related",
    "BMNR": "BTC & related",
    "GLD": "Gold & silver", "SLV": "Gold & silver",
    "STRC": "Cash & cash-like", "CASH_USD": "Cash & cash-like",
}
# Ticker -> Yahoo symbol (everything else maps to itself).
YAHOO = {"BTC": "BTC-USD", "ETH": "ETH-USD"}

# Calendar-year drift baseline (Dec 30, 2025 snapshot; rolls each January —
# update these two numbers from the new Dec snapshot tab each year).
# (Drift baselines used to live here as owner constants; they now derive
# from the drift log — see year_baseline. Nothing user-specific in code.)
#
# Standard-portfolio tickers whose year-start prices feed the standard
# YTD. No hardcoded prices or baselines anywhere: year-start prices come
# from Yahoo history (first trading day of the year), cached per-year in
# the price cache file; the drift baseline (total/liquid/home) comes from
# the drift log's year-start row. Both roll every January with no edits.
STD_START_TICKERS = ("BTC", "GLD", "VTI", "MSTR")

HOME_DEFAULT = 0


# ================= holdings =================
def _strip_comment(line):
    """Remove a ' #' comment, respecting double-quoted strings."""
    in_q = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_q = not in_q
        elif ch == "#" and not in_q and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line


def _manual_parse_holdings(path):
    """Minimal parser for this project's holdings.yaml shape only.

    Understands:
        accounts:
          "Name":
            TICKER: qty
        savings:
          "Name": value
    Stops at the notes: section. Ignores comments/blank lines.
    """
    positions = []
    section = None
    account = None
    with open(path) as f:
        for raw in f:
            line = _strip_comment(raw.rstrip("\n"))
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped == "accounts:":
                section, account = "accounts", None
                continue
            if stripped == "savings:":
                section, account = "savings", None
                continue
            if stripped == "notes:":
                break
            indent = len(line) - len(line.lstrip(" "))
            if section == "accounts" and indent == 2 and stripped.endswith(":"):
                account = stripped[:-1].strip().strip('"')
                continue
            if section == "accounts" and indent == 4 and account:
                t, _, q = stripped.partition(":")
                positions.append({"account": account, "ticker": t.strip(),
                                  "qty": float(q.strip())})
                continue
            if section == "savings" and indent == 2:
                name, _, val = stripped.partition(":")
                positions.append({"account": name.strip().strip('"'),
                                  "ticker": "CASH_USD",
                                  "qty": float(val.strip())})
    return positions


def load_holdings(path):
    """Return [{account, ticker, qty, bucket}] in file order."""
    try:
        import yaml  # type: ignore
        with open(path) as f:
            doc = yaml.safe_load(f)
        positions = []
        for acct, tickers in (doc.get("accounts") or {}).items():
            for t, q in tickers.items():
                positions.append({"account": acct, "ticker": t,
                                  "qty": float(q)})
        for acct, val in (doc.get("savings") or {}).items():
            positions.append({"account": acct, "ticker": "CASH_USD",
                              "qty": float(val)})
    except ImportError:
        positions = _manual_parse_holdings(path)
    for p in positions:
        p["bucket"] = TICKER_BUCKET.get(p["ticker"], "Equities")
    return positions


def load_cost_basis(path):
    """Return {(account, ticker): cost_per_share}. Blank/absent = no basis."""
    basis = {}
    if not os.path.exists(path):
        return basis
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            try:
                cost = (row.get("cost_per_share") or "").strip()
                if cost:
                    basis[(row["account"].strip(), row["ticker"].strip())] = float(cost)
            except (KeyError, ValueError):
                continue
    return basis


# ================= prices =================
def load_price_cache(path):
    if os.path.exists(path):
        try:
            with open(path) as f:
                d = json.load(f)
            return {k: v for k, v in d.items()
                    if isinstance(v, (int, float))}
        except (ValueError, OSError):
            pass
    return {}


def load_price_cache_meta(path):
    """Return {as_of, day_pct, yields} from prices_cache.json (empty defaults if absent)."""
    if os.path.exists(path):
        try:
            with open(path) as f:
                d = json.load(f)
            if isinstance(d, dict):
                dp = d.get("day_pct")
                yd = d.get("yields")
                return {
                    "as_of": str(d.get("as_of") or ""),
                    "day_pct": {
                        k: float(v) for k, v in dp.items()
                        if isinstance(v, (int, float))
                    } if isinstance(dp, dict) else {},
                    "yields": {
                        str(k).strip().upper(): float(v) for k, v in yd.items()
                        if isinstance(v, (int, float))
                    } if isinstance(yd, dict) else {},
                }
        except (ValueError, OSError):
            pass
    return {"as_of": "", "day_pct": {}, "yields": {}}


def save_price_cache(path, prices, as_of, day_pct=None, yields=None):
    # Preserve the watchlist, year_start, day_pct, and yields sections — a price
    # refresh must not wipe them.
    d = {}
    try:
        with open(path) as f:
            old = json.load(f)
        if isinstance(old, dict):
            if isinstance(old.get("watchlist"), dict):
                d["watchlist"] = old["watchlist"]
            if isinstance(old.get("year_start"), dict):
                d["year_start"] = old["year_start"]
            if isinstance(old.get("day_pct"), dict):
                d["day_pct"] = dict(old["day_pct"])
            if isinstance(old.get("yields"), dict):
                d["yields"] = dict(old["yields"])
    except (ValueError, OSError):
        pass
    if isinstance(day_pct, dict):
        merged_dp = dict(d.get("day_pct") or {})
        for k, v in day_pct.items():
            if isinstance(v, (int, float)):
                merged_dp[k] = round(float(v), 6)
        d["day_pct"] = merged_dp
    if isinstance(yields, dict):
        merged_yd = dict(d.get("yields") or {})
        for k, v in yields.items():
            if isinstance(v, (int, float)) and float(v) >= 0:
                merged_yd[str(k).strip().upper()] = round(float(v), 4)
        d["yields"] = merged_yd
    d.update({k: v for k, v in prices.items()
              if isinstance(v, (int, float))})
    d["as_of"] = as_of
    with open(path, "w") as f:
        json.dump(d, f, indent=1, sort_keys=True)


def cached_year_start(cache_path, year):
    """{ticker: year-start price} for the standard YTD, from the price
    cache. {} when nothing cached — drift then shows unknown, never a
    hardcoded constant."""
    try:
        with open(cache_path) as f:
            d = json.load(f)
        ys = (d.get("year_start") or {}).get(str(year)) or {}
        return {t: ys[t] for t in STD_START_TICKERS
                if isinstance(ys.get(t), (int, float))}
    except (ValueError, OSError, AttributeError):
        return {}


def ensure_year_start(cache_path, year):
    """Fill the cache's year-start prices once per year via Yahoo history
    (first trading day on/after Jan 1). Called on Refresh — never in the
    background, never on start. Never raises; a failed fetch just leaves
    drift unknown until the next Refresh."""
    have = cached_year_start(cache_path, year)
    missing = [t for t in STD_START_TICKERS if t not in have]
    if not missing or yf is None:
        return have
    import socket
    prev_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(_FETCH_SOCKET_TIMEOUT)
    try:
        for t in missing:
            try:
                h = yf.Ticker(YAHOO.get(t, t)).history(
                    start="%d-01-01" % year, end="%d-01-09" % year,
                    auto_adjust=False)
                if len(h):
                    have[t] = float(h["Close"].iloc[0])
            except Exception:  # noqa: BLE001 - per-ticker resilience
                pass
    finally:
        socket.setdefaulttimeout(prev_timeout)
    if have:
        try:
            with open(cache_path) as f:
                d = json.load(f)
            if not isinstance(d, dict):
                d = {}
        except (ValueError, OSError):
            d = {}
        ys = d.get("year_start")
        if not isinstance(ys, dict):
            ys = {}
            d["year_start"] = ys
        ys[str(year)] = have
        try:
            with open(cache_path, "w") as f:
                json.dump(d, f, indent=1, sort_keys=True)
        except OSError:
            pass
    return have


def year_baseline(rows, year):
    """Drift baseline for `year` from the drift log — never from code and
    never an arbitrary first-available row:
      (a) the last log row of December (year - 1), else
      (b) the earliest log row dated within Jan 1..Jan 7 of `year`, else
      (c) None (drift unknown)."""
    ordered = sorted(
        (r for r in (rows or []) if r and r.get("date")),
        key=lambda r: str(r["date"]),
    )
    dec_prefix = "%04d-12-" % (year - 1)
    dec_rows = [r for r in ordered if str(r["date"]).startswith(dec_prefix)]
    if dec_rows:
        return dec_rows[-1]
    jan1 = "%04d-01-01" % year
    jan7 = "%04d-01-07" % year
    jan_rows = [r for r in ordered if jan1 <= str(r["date"]) <= jan7]
    if jan_rows:
        return jan_rows[0]
    return None


def drift_baseline_notice(year, baseline, drift_start=None):
    """Persistent, copyable plain-language notice when drift is unknown
    because the Jan-1 baseline or year-start prices are missing."""
    if not baseline:
        return (
            "Drift unknown: missing Jan-1 %d baseline row in drift_log.csv "
            "(expected a Dec %d row or a Jan 1–7, %d row). Seed the Jan-1 "
            "baseline in Danger Zone → Drift baseline."
            % (year, year - 1, year)
        )
    start = drift_start or {}
    missing = [t for t in STD_START_TICKERS if start.get(t) in (None, 0)]
    if missing:
        return (
            "Drift unknown: missing %d year-start prices for %s — press "
            "Refresh stocks to fetch them." % (year, ", ".join(missing))
        )
    return ""


def fetch_prices(tickers, cache_path, on_done=None):
    """Fetch last closes via yfinance, one ticker at a time.

    Batch yf.download is flaky (timeouts); per-ticker history() is reliable.
    Every network call is wall-clock bounded (socket default timeout +
    per-ticker future timeout) so a stalled quote can never wedge Refresh —
    failures fall back to the last-known cache for that ticker; a ticker
    with neither is None.
    Returns (prices, errors, used_cache_any).
    """
    cache = load_price_cache(cache_path)
    prices = {}
    errors = []
    if yf is None:
        errors.append("yfinance not installed — using last-known prices")
    if yf is not None:
        import socket

        def one(t):
            try:
                h = yf.Ticker(YAHOO.get(t, t)).history(period="5d")
                if len(h):
                    return t, round(float(h["Close"].iloc[-1]), 2)
            except Exception as e:  # noqa: BLE001 - per-ticker resilience
                return t, ("ERR:%s" % type(e).__name__)
            return t, None

        prev_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(_FETCH_SOCKET_TIMEOUT)
        try:
            got = _bounded_map(one, tickers, on_done=on_done)
            for t in tickers:
                r = got.get(t)
                v = r[1] if r is not None else "ERR:timeout"
                if isinstance(v, (int, float)):
                    prices[t] = v
                else:
                    if v is not None and v.startswith("ERR"):
                        errors.append("%s: %s" % (t, v[4:]))
                    if t in cache:
                        prices[t] = cache[t]
        finally:
            socket.setdefaulttimeout(prev_timeout)
    else:
        prices = dict(cache)
    # Merge fresh prices into the cache for next time.
    fresh = {t: v for t, v in prices.items() if isinstance(v, (int, float))}
    if fresh:
        merged = dict(cache)
        merged.update(fresh)
        save_price_cache(cache_path, merged,
                         datetime.date.today().isoformat())
    used_cache = any(t not in fresh and t in prices for t in tickers)
    return prices, errors, used_cache


# Wall-clock bounds for network calls (seconds). A stalled quote must
# never wedge Refresh — failures fall back to cache.
_FETCH_SOCKET_TIMEOUT = 20
_FETCH_TICKER_TIMEOUT = 45


def _bounded_map(fn, items, limit=8, timeout=_FETCH_TICKER_TIMEOUT,
                 on_done=None):
    """Run fn over items on daemon threads (limit in flight), each item
    sharing one global deadline. A hung call keeps its (daemon) thread but
    never blocks the caller or interpreter exit. Returns {item: result};
    missing keys timed out. (ThreadPoolExecutor can't be used: its
    shutdown(wait=True) blocks forever on a hung future, and its
    non-daemon threads then wedge app exit too.) on_done, when given, is
    called with each item as its result lands — timeouts included, so a
    progress bar driven by it always reaches its total."""
    results = {}
    completed = set()
    lock = threading.Lock()
    sem = threading.Semaphore(limit)

    def run(t):
        with sem:
            try:
                r = fn(t)
            except Exception as e:  # noqa: BLE001
                r = (t, None, "ERR:worker-%s" % type(e).__name__)
            with lock:
                results[t] = r
                completed.add(t)
        if on_done is not None:
            try:
                on_done(t)
            except Exception:  # noqa: BLE001 - progress must not break work
                pass

    workers = [threading.Thread(target=run, args=(t,), daemon=True)
               for t in items]
    t0 = time.monotonic()
    for th in workers:
        th.start()
    for th in workers:
        th.join(timeout=max(0.0, timeout - (time.monotonic() - t0)))
    if on_done is not None:
        with lock:
            missing = [t for t in items if t not in completed]
        for t in missing:
            try:
                on_done(t)
            except Exception:  # noqa: BLE001
                pass
    return results


# ================= watchlist symbol search =================
# The price feed's own symbol search (same Yahoo family as the quote
# fetches): a company name typed into Add ticker resolves here instead of
# being upper-cased into a fake symbol.
YAHOO_SEARCH_URL = "https://query2.finance.yahoo.com/v1/finance/search"
YAHOO_SEARCH_TIMEOUT = 15


def search_tickers(query, timeout=YAHOO_SEARCH_TIMEOUT, base_url=None,
                   limit=6):
    """Resolve a company name (or partial symbol) to tickers. Returns
    ([(symbol, name, exchange)], error): error is "" on success — even
    with zero matches, since unknown is not a transport failure. Never
    raises: network trouble comes back as a plain error string so the UI
    can tell offline apart from unknown."""
    import json
    import urllib.parse
    import urllib.request
    if not (query or "").strip():
        return [], ""
    url = "%s?q=%s&quotesCount=%d&newsCount=0" % (
        base_url or YAHOO_SEARCH_URL,
        urllib.parse.quote(query.strip()), limit)
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0",
                      "Accept": "application/json"})
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        try:
            payload = json.load(resp)
        finally:
            resp.close()
    except Exception as e:  # noqa: BLE001 - failure text stays internal
        # (the UI shows its own plain message); only empty-vs-set matters.
        code = getattr(e, "code", None)
        if code is not None:
            return [], "search error %s" % code
        return [], "search failed (%s)" % type(e).__name__
    out = []
    try:
        quotes = (payload or {}).get("quotes") or []
        for q in quotes:
            sym = (q.get("symbol") or "").strip().upper()
            if not sym:
                continue
            out.append((sym,
                        (q.get("shortname") or q.get("longname") or ""
                         ).strip(),
                        (q.get("exchange") or "").strip()))
            if len(out) >= limit:
                break
    except (AttributeError, TypeError):
        return [], ""
    return out, ""


# ================= watchlist =================
# Overview watchlist, directly below the drift chart (watchlist first, the
# reserved events calendar goes below it when built). The standard list is
# grouped into asset classes with fixed content — always shown, never
# editable. Seven columns: Ticker | Price | Week | Month | Quarter |
# Market cap ($T) | PEG. Week/Month/Quarter are PRICES (the close that far
# back), not percent changes; PEG is Yahoo's 5-year expected pegRatio.
# Standard class definitions live HERE in code (shipped, committed, not
# user data): a first-time user sees the standard watchlists immediately,
# even with zero positions. User-defined classes are user data: they
# persist in profile.json (gitignored) and clear on delete-all.
WATCH_HEADERS = ["Ticker", "Price", "Week", "Month", "Quarter",
                 "Market cap ($T)", "PEG"]
WATCHLIST_CLASSES = {
    # The 8 mega-caps (Mag 7 + SpaceX). Class total = sum of members' caps.
    "Octonions": ["AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL",
                  "TSLA", "SPCX"],
    # BTC (price from BTC-USD; market cap COMPUTED as mined supply x price
    # — BTC-USD quotes carry no market cap, so never show "--") plus the
    # Bitcoin proxy rows. Class total = the computed Bitcoin market cap.
    "Bitcoin": ["BTC", "MSTR", "IBIT", "ARKB", "TBIT"],
    # GLD (price; market cap = the ETF's net assets — the same fallback
    # every fund without a market cap gets).
    # Class total is COMPUTED: above-ground gold stock x live gold price
    # (live gold price = GLD price x 10) — a different number from GLD's
    # net assets; show both, never conflate them.
    "Gold": ["GLD"],
}
WATCHLIST_CLASS_ORDER = ["Octonions", "Bitcoin", "Gold"]
# Flat standard ticker list (class order), e.g. for the refresh fetch set.
WATCHLIST_STANDARD = [t for c in WATCHLIST_CLASS_ORDER
                      for t in WATCHLIST_CLASSES[c]]
# Yahoo symbols for the non-stock entries (SpaceX trades as SPCX directly).
WATCH_YAHOO = {"BTC": "BTC-USD"}
# Mined-supply anchor: BTC mined by the anchor date, accrued forward at the
# post-halving issuance rate (~450 BTC/day). Update the anchor yearly.
BTC_SUPPLY_ANCHOR_DATE = "2026-01-01"
BTC_SUPPLY_ANCHOR = 19_950_000.0
BTC_SUPPLY_PER_DAY = 450.0
# Above-ground gold stock, tonnes (World Gold Council estimate — update
# yearly). One tonne = 1e6 g / 31.1034768 g per troy ounce.
GOLD_TONNES_ABOVE_GROUND = 218000.0
GOLD_OZ_PER_TONNE = 1_000_000.0 / 31.1034768


def btc_mined_supply(today=None):
    """Estimated BTC mined to date: anchor + 450/day. Never decreases."""
    import datetime
    if today is None:
        today = datetime.date.today()
    try:
        anchor = datetime.date.fromisoformat(BTC_SUPPLY_ANCHOR_DATE)
        days = max(0, (today - anchor).days)
    except ValueError:
        days = 0
    return BTC_SUPPLY_ANCHOR + BTC_SUPPLY_PER_DAY * days


def btc_class_mcap(btc_price, today=None):
    """Computed Bitcoin market cap: mined supply x price. None without a
    price — the BTC row and class total never show "--" when priced."""
    if btc_price is None:
        return None
    return btc_mined_supply(today) * btc_price


def gold_class_mcap(gld_price):
    """Computed above-ground gold value: stock x live gold price
    (GLD price x 10). None without a GLD price."""
    if gld_price is None:
        return None
    return GOLD_TONNES_ABOVE_GROUND * GOLD_OZ_PER_TONNE * gld_price * 10


def watch_class_total(name, quotes, members=None):
    """Approx total market cap for a watchlist class, from {ticker:
    {"price", "mcap"}} quotes. Standard classes resolve their members here;
    user-defined classes pass members explicitly. Octonions/user sum member
    caps; Bitcoin and Gold use their computed totals. None when uncomputable
    (renders "--")."""
    if name == "Bitcoin":
        return btc_class_mcap((quotes.get("BTC") or {}).get("price"))
    if name == "Gold":
        return gold_class_mcap((quotes.get("GLD") or {}).get("price"))
    if members is None:
        members = WATCHLIST_CLASSES.get(name) or []
    caps = [(quotes.get(t) or {}).get("mcap") for t in members]
    caps = [c for c in caps if c is not None]
    return sum(caps) if caps else None


def _fi_get(fi, key):
    try:
        return fi[key]
    except Exception:  # noqa: BLE001 - FastInfo shape varies by version
        try:
            return fi.get(key)
        except Exception:  # noqa: BLE001
            return None


def _shift_months(d, n):
    """Shift a date back n calendar months, clamping the day (e.g. Mar 31
    minus 1 month = Feb 28/29)."""
    import calendar
    total = d.year * 12 + (d.month - 1) - n
    y, m0 = divmod(total, 12)
    m = m0 + 1
    return datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def pick_backdate_closes(bars, today):
    """(week, month, quarter) closes from ONE 3-month history: the close on
    or before each target date (today-7d, today-1mo, today-3mo). bars =
    [(date, close), ...] ascending. None when no bar sits on or before the
    target (no history that far back)."""
    targets = (today - datetime.timedelta(days=7),
               _shift_months(today, 1), _shift_months(today, 3))
    out = []
    for tgt in targets:
        close = None
        for bdate, bclose in bars:
            if bdate <= tgt:
                close = bclose
            else:
                break
        out.append(close)
    return tuple(out)


def load_watchlist_cache(path):
    """Return {ticker: {"price", "mcap", "week", "month", "quarter", "peg"}}
    from the cache file's watchlist section. Price dicts never pollute
    load_price_cache (not numbers)."""
    if os.path.exists(path):
        try:
            with open(path) as f:
                section = json.load(f).get("watchlist") or {}
            return {str(t): {"price": v.get("price"), "mcap": v.get("mcap"),
                             "week": v.get("week"), "month": v.get("month"),
                             "quarter": v.get("quarter"), "peg": v.get("peg")}
                    for t, v in section.items()
                    if isinstance(v, dict)}
        except (ValueError, OSError, AttributeError):
            pass
    return {}


def _watch_hist_bars(tk, today):
    """One 3-month history pull per ticker -> ([(date, close)], last close).
    The single pull serves the price fallback AND the Week/Month/Quarter
    backdate picks — never three separate history calls. ([], None) when
    the pull fails."""
    try:
        h = tk.history(period="3mo")
    except Exception:  # noqa: BLE001 - per-ticker resilience
        return [], None
    try:
        if not len(h):
            return [], None
        bars = [(idx.date(), float(close))
                for idx, close in zip(h.index, h["Close"])]
        last = float(h["Close"].iloc[-1])
    except Exception:  # noqa: BLE001 - odd frame shape
        return [], None
    bars = [(d, c) for d, c in bars if d <= today]
    if not bars:
        return [], None
    return bars, round(bars[-1][1], 2)


def fetch_watchlist(tickers, cache_path, on_done=None):
    """Quotes + market caps + backdated prices + PEG for the Overview
    watchlist. Same cache file, a separate section; failures fall back to
    cached quotes and never crash. Any fund without marketCap (GLD, IBIT,
    ARKB, VTI, user-class ETFs) falls back to total net assets. Returns
    (quotes, errors, live): live = tickers with a fresh quote this run
    (Add uses it to reject unknown symbols)."""
    cached = load_watchlist_cache(cache_path)
    quotes = {t: dict(cached.get(t, {"price": None, "mcap": None,
                                     "week": None, "month": None,
                                     "quarter": None, "peg": None}))
              for t in tickers}
    live = set()
    errors = []
    if yf is None:
        errors.append("yfinance not installed — using cached quotes")
    if yf is not None:
        import datetime as _dt
        import socket

        def one(t):
            try:
                tk = yf.Ticker(WATCH_YAHOO.get(t, t))
                price, mcap, peg = None, None, None
                try:
                    fi = tk.fast_info
                    price = _fi_get(fi, "last_price")
                    mcap = _fi_get(fi, "market_cap")
                except Exception:  # noqa: BLE001 - per-ticker resilience
                    pass
                # ONE history pull: the price fallback and the three
                # backdate picks all come from it.
                week = month = quarter = None
                bars, last = _watch_hist_bars(tk, _dt.date.today())
                if price is None:
                    price = last
                if bars:
                    week, month, quarter = pick_backdate_closes(
                        bars, _dt.date.today())
                # The same tk.info already fetched for the market-cap
                # fallback also carries the PEG (5-year expected) — no
                # new data source, no new fetch. BTC/GLD/funds without
                # one show "-" (never invented).
                if mcap is None and t != "BTC":
                    try:
                        info = tk.info
                        mcap = info.get("totalAssets") or \
                            info.get("netAssets")
                        peg = info.get("pegRatio")
                    except Exception:  # noqa: BLE001 - fund info is flaky
                        pass
                else:
                    try:
                        peg = tk.info.get("pegRatio")
                    except Exception:  # noqa: BLE001
                        pass
                if price is not None:
                    price = round(float(price), 2)
                if mcap is not None:
                    mcap = float(mcap)
                if peg is not None:
                    try:
                        peg = float(peg)
                    except (TypeError, ValueError):
                        peg = None
                fresh = {"price": price, "mcap": mcap, "week": week,
                         "month": month, "quarter": quarter, "peg": peg}
                return t, fresh
            except Exception as e:  # noqa: BLE001
                return t, "ERR:%s" % type(e).__name__

        prev_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(_FETCH_SOCKET_TIMEOUT)
        try:
            got = _bounded_map(one, tickers, on_done=on_done)
            for t in tickers:
                r = got.get(t)
                if r is None:
                    fresh, err = None, "ERR:timeout"
                else:
                    _t, fresh = r
                    err = fresh if isinstance(fresh, str) else None
                if isinstance(err, str) and err.startswith("ERR"):
                    errors.append("%s: %s" % (t, err[4:]))
                    continue
                if fresh.get("price") is not None:
                    # Same fallback as price/mcap for every key: a fresh
                    # miss keeps the cached value, never a blank.
                    for key in ("mcap", "week", "month", "quarter", "peg"):
                        if fresh.get(key) is None:
                            fresh[key] = quotes[t].get(key)
                    quotes[t] = fresh
                    live.add(t)
                elif quotes[t].get("price") is None:
                    errors.append("%s: no quote (offline and "
                                  "uncached)" % t)
        finally:
            socket.setdefaulttimeout(prev_timeout)
    else:
        for t in tickers:
            if quotes[t].get("price") is None:
                errors.append("%s: no quote (offline and uncached)" % t)
    try:
        with open(cache_path) as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except (ValueError, OSError):
        d = {}
    section = d.get("watchlist")
    if not isinstance(section, dict):
        section = {}
    for t in tickers:
        if quotes[t].get("price") is not None or \
                quotes[t].get("mcap") is not None:
            section[t] = quotes[t]
    d["watchlist"] = section
    try:
        with open(cache_path, "w") as f:
            json.dump(d, f, indent=1, sort_keys=True)
    except OSError:
        pass
    return quotes, errors, live


def overview_cards(drift, spending, cap, cap_note, proj, med_figures):
    """Value-card specs for the Overview: [{title, value, detail}]. Pure
    data shaping — the app renders one card per spec (Drift, Medi-Cal when
    activated, Gains headroom, After-65 AGI guardrail). Short single-line
    strings by design (cards never wrap)."""
    # Drift points use the shared zero/negative rule (same as the app's
    # drift_pp_text: "--" unknown, "-" zero, "(x.xpp)" when negative).
    pp = drift.get("drift_pp")
    if pp is None:
        pp_txt = "--"
    elif pp == 0:
        pp_txt = "-"
    else:
        s = "%.2fpp" % abs(pp * 100)
        pp_txt = "-%s" % s if pp < 0 else "+%s" % s
    cards = [{"title": "Drift (year to date)",
              "value": pp_txt,
              "detail": "actual %s vs STANDARD %s" % (
                  fmt_pct(drift.get("actual_ytd")),
                  fmt_pct(drift.get("standard_ytd")))}]
    if med_figures is not None:
        qualified, magi, ceiling = (med_figures.get("qualified"),
                                    med_figures.get("magi"),
                                    med_figures.get("ceiling"))
        if qualified is None:
            value, detail = "-", ("Saved projection is not numeric — "
                                  "open the Medi-Cal tab.")
        else:
            value = "Qualified" if qualified else "Not qualified"
            detail = "MAGI %s vs %s ceiling" % (fmt_usd(magi),
                                                fmt_usd(ceiling))
        cards.append({"title": "Medi-Cal", "value": value, "detail": detail})
    if spending.get("headroom") is None:
        cards.append({"title": "Gains headroom", "value": "-",
                      "detail": "no ceiling set"})
    else:
        cards.append({"title": "Gains headroom",
                      "value": fmt_usd(spending["headroom"]),
                      "detail": "of the %s cap%s%s" % (
                          fmt_usd(cap),
                          " (%s)" % cap_note if cap_note else "", proj)})
    if spending.get("agi_threshold") is None or \
            spending.get("agi_total") is None:
        cards.append({"title": "After-65 AGI guardrail", "value": "-",
                      "detail": "no threshold set"})
    else:
        over = spending["agi_total"] > spending["agi_threshold"]
        cards.append({"title": "After-65 AGI guardrail",
                      "value": "%s by %s" % (
                          "OVER" if over else "UNDER",
                          fmt_usd(abs(spending["agi_threshold"] -
                                      spending["agi_total"]))),
                      "detail": "%s vs %s threshold" % (
                          fmt_usd(spending["agi_total"]),
                          fmt_usd(spending["agi_threshold"]))})
    return cards


# ================= views =================
def fmt_usd(x):
    # House money style: exactly zero renders as a bare "-" (known-and-zero,
    # never "$0"); negatives render with a leading minus sign ("-$8,000") —
    # tables color those cells red. "--" stays reserved for unknown / not
    # computable. Never collapse "--" into "-" or vice versa.
    if x is None:
        return "--"
    if x == 0:
        return "-"
    if x < 0:
        return "-$%s" % f"{abs(x):,.0f}"
    return "$%s" % f"{x:,.0f}"


def fmt_pct(x):
    # Same zero/negative rules as fmt_usd, for percentages ("-8.8%").
    if x is None:
        return "--"
    if x == 0:
        return "-"
    if x < 0:
        return "-%.1f%%" % abs(x * 100)
    return "%.1f%%" % (x * 100)


def fmt_pp(x):
    # Signed percentage-point deviations (Diversification table): positives
    # keep their "+", negatives render with leading minus ("-0.2pp"), zero
    # is "-". None stays "--".
    if x is None:
        return "--"
    if x == 0:
        return "-"
    if x < 0:
        return "-%.1fpp" % abs(x)
    return "+%.1fpp" % x


def is_negative_figure(text):
    """True when a formatted cell holds a negative figure: minus-prefixed
    money/percent/pp like "-$5,000", "-2.3%", "-1.2pp" (or legacy parenthesized)."""
    import re
    t = (text or "").strip()
    if t.startswith("**"):
        t = t[2:]
    return (
        re.match(r"^-\$?[\d,]+(\.\d+)?\s?(%|pp)?$", t) is not None
        or re.match(r"^\(\$?[\d,]+(\.\d+)?\s?(%|pp)?\)$", t) is not None
    )


def rebalance_account(positions, sells, acct_types=None):
    """Data-driven account label for the display-only rebalance plan.

    Returns (label, is_ira): the single account whose holding of every
    planned sell ticker covers the planned sell quantity, plus whether its
    type is an IRA; otherwise ("--", False). sells is {ticker: planned
    sell shares} for the sell legs only — legs with no computable quantity
    are left out by the caller. Zero candidates, several candidates, an
    empty sells, or a None quantity all stay generic: the plan names an
    account only when it provably executes inside one of them. Never a
    hardcoded name — a fresh copy of the app must not know its first
    owner's account names (see the LOCKED_TYPES note)."""
    sells = sells or {}
    if not sells or any(q is None for q in sells.values()):
        return "--", False
    hold = {}
    for p in positions:
        if p.get("ticker") in sells:
            hold.setdefault(p.get("account"), {})[p.get("ticker")] = \
                p.get("qty") or 0.0
    cands = [a for a, qs in hold.items()
             if all(qs.get(t, 0.0) >= q for t, q in sells.items())]
    if len(cands) != 1:
        return "--", False
    label = cands[0]
    return label, (acct_types or {}).get(label) in LOCKED_TYPES


def compute(positions, prices, home_value, cost_basis=None, accounts=None,
            drift_start=None, drift_baseline=None, as_of=None):
    """Compute all views. prices: {ticker: price}; missing -> value None.
    accounts: ordered [(bank, account, type)] union of the registry and the
    lots (built by the caller); None derives names from positions.
    drift_start: {ticker: year-start price} for the standard YTD (from the
    price cache — Yahoo history, fetched once per year on Refresh).
    drift_baseline: the drift log's baseline row (last row of Dec Y-1, else
    a Jan 1-7 row of Y). Missing inputs mean unknown drift ("--") — never
    an arbitrary first-available row or hardcoded constants."""
    cost_basis = cost_basis or {}
    # Position values.
    for p in positions:
        price = prices.get(p["ticker"])
        if p["ticker"] == "CASH_USD":
            price = 1.0
        p["price"] = price
        p["value"] = None if price is None else p["qty"] * price

    def bsum(bucket, account=None):
        return sum(p["value"] for p in positions
                   if p["bucket"] == bucket and p["value"] is not None
                   and (account is None or p["account"] == account))

    liquid = sum(p["value"] for p in positions if p["value"] is not None)
    tnw = liquid + home_value

    # View 1 — Accounts. Data-driven: the caller passes the ordered
    # (bank, account, type) union of the account registry and the lots, so
    # a fresh or wiped app shows no ghost accounts and new accounts appear
    # after Save. NEVER a hardcoded name list here. A 0/0 total is not
    # 100% — pct/mix stay None (rendered "--") when the total is $0.
    if accounts is None:
        seen = []
        for p in positions:
            if p["account"] not in seen:
                seen.append(p["account"])
        accounts = [(None, a, None) for a in seen]
    v1 = []
    for _bank, acct, atype in accounts:
        vals = {b: bsum(b, acct) for b in BUCKETS[:4]}
        total = sum(vals.values())
        v1.append({"account": acct, "type": atype or "",
                   "locked": (atype or "") in LOCKED_TYPES,
                   **vals, "re": 0.0, "total": total,
                   "pct": (total / tnw) if tnw else None})
    v1.append({"account": "Real Estate (home)", "type": "", "locked": True,
               "BTC & related": 0.0,
               "Gold & silver": 0.0, "Equities": 0.0, "Cash & cash-like": 0.0,
               "re": home_value, "total": home_value,
               "pct": (home_value / tnw) if tnw else None})
    totals = {b: sum(r[b] for r in v1[:-1]) for b in BUCKETS[:4]}
    totals["re"] = home_value
    total_all = sum(totals.values())
    v1_total = {"account": "TOTAL", **totals, "total": total_all,
                "pct": 1.0 if tnw else None}
    mix = {b: ((totals[b] / total_all) if total_all else None)
           for b in BUCKETS[:4]}
    mix["re"] = (home_value / total_all) if total_all else None

    # View 2 — Liquidity (type-based, not name-based).
    lt = sum(r["total"] for r in v1
             if not r["locked"] and r["account"] != "Real Estate (home)")
    gt = sum(r["total"] for r in v1
             if r["locked"] and r["account"] != "Real Estate (home)")
    v2 = {"lt": lt, "gt": gt, "re": home_value, "tnw": tnw,
          "lt_pct": lt / tnw if tnw else 0.0,
          "gt_pct": gt / tnw if tnw else 0.0,
          "re_pct": home_value / tnw if tnw else 0.0}

    # View 3 — Diversification vs standard.
    v3 = []
    for b, tgt in zip(BUCKETS, TARGETS):
        actual = bsum(b) if b != BUCKETS[4] else home_value
        actual_pct = actual / tnw if tnw else 0.0
        v3.append({"bucket": b, "target_pct": tgt,
                   "target_dollar": tgt * tnw, "actual": actual,
                   "actual_pct": actual_pct,
                   "deviation_pp": (actual_pct - tgt) * 100,
                   "rebalance": tgt * tnw - actual})

    # View 4 — Rebalance plan (display only; mirrors the sheet's sizing).
    meta = prices.get("META")
    vti = prices.get("VTI")
    gld = prices.get("GLD")
    ibit = prices.get("IBIT")
    strc = prices.get("STRC")

    def shares(anchor, price):
        return None if price is None else round(anchor / price)

    t1_sh = shares(267000, meta)
    t1_proc = None if (t1_sh is None or meta is None) else t1_sh * meta
    t1_buy = None if (t1_proc is None or ibit is None) else round(t1_proc / ibit)
    t2_sh = shares(282000, vti)
    t2_proc = None if (t2_sh is None or vti is None) else t2_sh * vti
    t3_sh = shares(115000, gld)
    t3_proc = None if (t3_sh is None or gld is None) else t3_sh * gld
    cash_before = bsum("Cash & cash-like")
    cash_after = cash_before + (t2_proc or 0) + (t3_proc or 0)
    strc_topup = None
    strc_sh = None
    if strc is not None:
        strc_topup = round(0.2 * cash_after - 270 * strc)
        strc_sh = round(strc_topup / strc)
    btc_b, gold_b, eq_b = bsum("BTC & related"), bsum("Gold & silver"), bsum("Equities")
    after = {
        "BTC & related": btc_b + (t1_proc or 0),
        "Gold & silver": gold_b - (t3_proc or 0),
        "Equities": eq_b - (t1_proc or 0) - (t2_proc or 0),
        "Cash & cash-like": cash_after,
        "Real Estate (home, Zillow)": home_value,
    }
    v4 = {
        "trades": [
            {"n": 1, "sell": "META", "sell_sh": t1_sh, "proceeds": t1_proc,
             "buy": "IBIT", "buy_sh": t1_buy},
            {"n": 2, "sell": "VTI", "sell_sh": t2_sh, "proceeds": t2_proc,
             "buy": "Cash (sweep)", "buy_sh": None},
            {"n": 3, "sell": "GLD", "sell_sh": t3_sh, "proceeds": t3_proc,
             "buy": "Cash (sweep)", "buy_sh": None},
            {"n": 4, "sell": "Cash (from sweeps)", "sell_sh": None,
             "proceeds": strc_topup, "buy": "STRC", "buy_sh": strc_sh},
        ],
        "before": {"BTC & related": btc_b, "Gold & silver": gold_b,
                   "Equities": eq_b, "Cash & cash-like": cash_before,
                   "Real Estate (home, Zillow)": home_value},
        "after": after,
        "after_total": sum(after.values()),
    }

    # View 5 — Tax-loss harvesting.
    v5 = []
    for p in positions:
        cost = cost_basis.get((p["account"], p["ticker"]))
        if cost is not None and p["price"] is not None:
            pnl = p["qty"] * (p["price"] - cost)
        else:
            pnl = None
        v5.append({"ticker": p["ticker"], "account": p["account"],
                   "qty": p["qty"], "cost": cost, "price": p["price"],
                   "value": p["value"], "pnl": pnl, "bucket": p["bucket"]})
    losers = sorted([r for r in v5 if r["pnl"] is not None and r["pnl"] < 0],
                    key=lambda r: r["pnl"])
    for i, r in enumerate(losers, start=1):
        r["rank"] = i
    for r in v5:
        r.setdefault("rank", None)

    # Drift — calendar-year baseline (sheet's drift block).
    today = as_of or datetime.date.today()
    jan1 = datetime.date(today.year, 1, 1)
    days = max((today - jan1).days, 0)

    def ret(now, base):
        return None if (now is None or base in (None, 0)) else (now - base) / base

    # Drift inputs derive, never hardcode: year-start prices from the cache,
    # baseline totals from a valid Jan-1/Dec Y-1 log row. Both actual and
    # standard legs require the same baseline; if either leg lacks its start,
    # drift is unknown ("--") with a persistent notice.
    start = drift_start or {}
    base_date = (drift_baseline or {}).get("date")
    base_total = (drift_baseline or {}).get("actual_total")
    base_liquid = (drift_baseline or {}).get("liquid")
    base_home = (drift_baseline or {}).get("home")
    rets = {
        "BTC": ret(prices.get("BTC"), start.get("BTC")),
        "GLD": ret(prices.get("GLD"), start.get("GLD")),
        "VTI": ret(prices.get("VTI"), start.get("VTI")),
        "MSTR": ret(prices.get("MSTR"), start.get("MSTR")),
        "RE": ret(home_value, base_home),
    }
    if drift_baseline and all(v is not None for v in rets.values()):
        std_ytd = (0.15 * (0.6 * rets["BTC"] + 0.4 * rets["MSTR"])
                   + 0.15 * rets["GLD"] + 0.35 * rets["VTI"]
                   + 0.15 * (0.05 * days / 365) + 0.20 * rets["RE"])
    else:
        std_ytd = None
    actual_ytd = ((tnw - base_total) / base_total
                  if (drift_baseline and tnw and base_total) else None)
    drift_pp = None if (actual_ytd is None or std_ytd is None) \
        else actual_ytd - std_ytd
    drift = {
        "baseline_date": base_date,
        "baseline_notice": drift_baseline_notice(
            today.year, drift_baseline, start),
        "baseline_total": base_total, "today_total": tnw,
        "baseline_liquid": base_liquid, "baseline_home": base_home,
        "actual_ytd": actual_ytd, "standard_ytd": std_ytd,
        "drift_pp": drift_pp,
        "drift_dollar": None if drift_pp is None else drift_pp * base_total,
        "standard_total": None if (std_ytd is None or base_total is None)
        else base_total * (1 + std_ytd),
        "returns": rets, "days": days,
    }
    return {"positions": positions, "liquid": liquid, "tnw": tnw,
            "view1": v1, "view1_total": v1_total, "mix": mix, "view2": v2,
            "view3": v3, "view4": v4, "view5": v5,
            "drift": drift}


# ================= drift log =================
def _valid_drift_date(raw):
    """ISO date that is parseable and plausible (2000-01-01..today).
    A malformed or implausible date (e.g. epoch 1969 from bad clone data)
    silently stretches the chart axis and flattens the real series — or
    raises downstream and kills the tab build. No code path writes such
    dates, so the load is defensive: bad rows are skipped, never crashed
    on. Returns the stripped string, or None."""
    if not raw:
        return None
    try:
        day = datetime.date.fromisoformat(str(raw).strip())
    except ValueError:
        return None
    if day < datetime.date(2000, 1, 1) or \
            day > datetime.date.today():
        return None
    return day.isoformat()


def load_drift_log(path):
    rows = []
    if os.path.exists(path):
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                try:
                    day = _valid_drift_date(row.get("date"))
                    if day is None:
                        continue
                    rows.append({
                        "date": day,
                        "liquid": float(row["liquid"]),
                        "home": float(row["home"]),
                        "actual_total": float(row["actual_total"]),
                        "standard_total": float(row["standard_total"]),
                    })
                except (KeyError, ValueError, AttributeError):
                    continue
    rows.sort(key=lambda r: r["date"])
    return rows


def append_close(path, liquid, home, actual_total, standard_total):
    """Upsert today's row (like the sheet's log_daily_close.py)."""
    today = datetime.date.today()
    if today.weekday() >= 5:
        return "weekend — no market close to log"
    rows = load_drift_log(path)
    iso = today.isoformat()
    new = {"date": iso, "liquid": round(liquid), "home": round(home),
           "actual_total": round(actual_total),
           "standard_total": round(standard_total)}
    rows = [r for r in rows if r["date"] != iso] + [new]
    rows.sort(key=lambda r: r["date"])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "liquid", "home",
                                          "actual_total", "standard_total"])
        w.writeheader()
        w.writerows(rows)
    return "logged %s: liquid %s, total %s" % (iso, fmt_usd(liquid),
                                              fmt_usd(actual_total))


def seed_drift_baseline(path, date_str, liquid, home, as_of=None):
    """Upsert a calendar-year baseline row (date, liquid, home) into
    drift_log.csv so backup/restore carries it. Date must be a December
    date (Dec Y-1) or within Jan 1..Jan 7 (Jan Y). Sets actual_total and
    standard_total both to round(liquid + home).
    Returns (row, message) on success, or (None, error_message) on error."""
    today = as_of or datetime.date.today()
    try:
        day = datetime.date.fromisoformat(str(date_str or "").strip())
    except ValueError:
        return None, "Baseline date must be YYYY-MM-DD (e.g. %d-01-01)." % today.year
    if day < datetime.date(2000, 1, 1) or day > today:
        return None, "Baseline date must be between 2000-01-01 and %s." % today.isoformat()
    if not (day.month == 12 or (day.month == 1 and 1 <= day.day <= 7)):
        return None, (
            "Baseline date must be in December (prior year-end) or Jan 1–7 "
            "(got %s)." % day.isoformat()
        )
    liq = _fnum(liquid)
    hm = _fnum(home)
    if liq is None or liq < 0:
        return None, "Liquid baseline must be a non-negative number."
    if hm is None or hm < 0:
        return None, "Home baseline must be a non-negative number."
    total = round(liq + hm)
    if total <= 0:
        return None, "Baseline total (liquid + home) must be positive."
    iso = day.isoformat()
    row = {
        "date": iso,
        "liquid": round(liq),
        "home": round(hm),
        "actual_total": total,
        "standard_total": total,
    }
    rows = [r for r in load_drift_log(path) if r["date"] != iso] + [row]
    rows.sort(key=lambda r: r["date"])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "liquid", "home",
                                          "actual_total", "standard_total"])
        w.writeheader()
        w.writerows(rows)
    return row, (
        "Saved drift baseline %s: liquid %s + home %s = %s."
        % (iso, fmt_usd(row["liquid"]), fmt_usd(row["home"]),
           fmt_usd(row["actual_total"]))
    )


# ================= charts =================
# Dark-theme chart dressing (one place): the app is dark, so figures use
# the app background with light text. Series colors stay the sheet's blue
# (target/actual) and red (actual/standard) — legible on dark.
CHART_BG = "#242424"
CHART_AXES = "#2B2B2B"
CHART_TEXT = "#EDEDED"
CHART_SPINE = "#8A8A8A"


def dress_chart(fig, ax, light=False, panel_bg=None, text_color=None):
    """Figure/axes dressing per appearance mode + scaled-up text
    (titles, labels, legend, ticks).

    Dark (the default) is exactly the old look. Light mode sits the
    figure and axes on the panel background the caller resolved from
    the theme (the same card bg the panels use) with dark text — the
    palette is passed in from the app side, never hardcoded here.
    """
    bg = panel_bg if (light and panel_bg) else CHART_BG
    axes_bg = panel_bg if (light and panel_bg) else CHART_AXES
    text = text_color if (light and text_color) else CHART_TEXT
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(axes_bg)
    for spine in ax.spines.values():
        spine.set_color(CHART_SPINE)
    ax.tick_params(colors=text, labelsize=10)
    ax.xaxis.label.set_size(11)
    ax.yaxis.label.set_size(11)
    ax.xaxis.label.set_color(text)
    ax.yaxis.label.set_color(text)
    ax.title.set_size(13)
    ax.title.set_color(text)
    leg = ax.get_legend()
    if leg is not None:
        leg.get_frame().set_facecolor(axes_bg)
        leg.get_frame().set_edgecolor(CHART_SPINE)
        for t in leg.get_texts():
            t.set_color(text)
            t.set_size(11)


def _darken_chart(fig, ax):
    """Dark dressing, kept as the default path of dress_chart."""
    dress_chart(fig, ax)


def make_allocation_chart(fig, view3, light=False, panel_bg=None,
                          text_color=None):
    """Target vs Actual column chart across the 5 buckets.

    Caller owns the backend: headless runs set MPLBACKEND=Agg before
    importing pyplot; the GUI uses TkAgg via FigureCanvasTkAgg. The
    mode dressing comes from the app side (same panel bg + dark text
    the panels use in Light mode); Dark is the default look.
    """
    labels = [r["bucket"].replace(" (home, Zillow)", "") for r in view3]
    target = [r["target_pct"] * 100 for r in view3]
    actual = [r["actual_pct"] * 100 for r in view3]
    ax = fig.add_subplot(111)
    x = range(len(labels))
    w = 0.38
    ax.bar([i - w / 2 for i in x], target, w, label="Target %", color="#4285F4")
    ax.bar([i + w / 2 for i in x], actual, w, label="Actual %", color="#EA4335")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=11)
    ax.set_ylabel("% of total net worth")
    ax.set_title("Target vs actual allocation (total net worth)")
    ax.set_ylim(0, 50)
    import matplotlib.ticker as mticker
    ax.yaxis.set_major_formatter(mticker.PercentFormatter())
    ax.legend(loc="upper right")
    ax.grid(axis="y", alpha=0.3)
    dress_chart(fig, ax, light=light, panel_bg=panel_bg,
                text_color=text_color)
    # Constrained layout engine (solved on every draw at the figure's real
    # size), never tight_layout(): the manual pass ran at small transient
    # startup sizes, gave up ("margins cannot be made large enough"), and
    # warned on every cold launch. No warning filter — the layout genuinely
    # succeeds. set_layout_engine is the current API (set_constrained_layout
    # is deprecated).
    fig.set_layout_engine("constrained")
    return ax


def upload_result_text(total, updated, inserted, source, collapses=None):
    """(popup_text, short_summary) for a completed ingest. The popup
    carries the full detail in plain words; the short summary keeps the
    file path out of the top status row, which truncates it."""
    rows = "1 row" if total == 1 else "%d rows" % total
    full = ("Uploaded %s.\nIngested %s: %d updated (already existed), "
            "%d inserted (new)." % (source, rows, updated, inserted))
    if inserted == 0 and total > 0:
        full += "\nNothing new — all %s already exist." % rows
    short = ("Ingested %s: %d updated, %d inserted."
             % (rows, updated, inserted))
    if collapses:
        note = format_cash_collapse_notice(collapses, mode="upload")
        full += "\n" + note
        short += " " + note
    return full, short


DRIFT_GAP_DAYS = 45


def _gap_label(base_date_str, first_close_str):
    """Derive a plain-language 'No closes logged Jan 1 – Oct 13' caption from dates."""
    bday = datetime.date.fromisoformat(base_date_str)
    fday = datetime.date.fromisoformat(first_close_str)
    s_lbl = "%s %d" % (bday.strftime("%b"), bday.day)
    e_lbl = "%s %d" % (fday.strftime("%b"), fday.day)
    return "No closes logged %s – %s" % (s_lbl, e_lbl)


def drift_chart_series(log_rows, year=None, today_standard_total=None,
                       today_date=None, today_actual_total=None,
                       baseline=None):
    """Shape Actual vs Standard series for the drift chart (pure, testable
    without matplotlib).

    Semantics (prompts/drift-chart-logged-standard-spec.md):
    - Actual polyline plots logged `actual_total` per close (plus optional live
      today point).
    - Standard polyline plots logged `standard_total` per close (dashed red,
      real wiggles — same dates as actual). `standard_source` is `"logged"`
      when logged standard totals exist.
    - Straight baseline -> today segment is used ONLY as a fallback when no
      logged standard totals exist (`standard_source == "segment-fallback"`),
      labelled explicitly in `standard_caption`.
    - Baseline is emitted as `baseline_point` (`{"date", "value"}`, dot).
      When an unlogged gap (>45 days) separates baseline from the first
      subsequent logged close, both lines exclude the baseline row from their
      solid/dashed polylines and renderers draw faint dotted connectors from
      the baseline dot to each series' first logged close with `gap["note"]`
      ("No closes logged <start> – <end>"). Solid interpolation is banned.
    - Full-year logs (gap <= 45 days) plot both lines continuously from
      January with `gap = None`.
    - Drift-unknown (no valid baseline): logged actual closes only,
      `baseline_point = None`, `standard = []`, `standard_source = "none"`,
      `gap = None`.
    Returns None when log_rows is empty."""
    if not log_rows:
        return None
    ordered = sorted(log_rows, key=lambda r: str(r["date"]))
    target_year = year if year is not None else int(str(ordered[-1]["date"])[:4])
    base = baseline if baseline is not None else year_baseline(ordered, target_year)

    closes = []
    for r in ordered:
        st_raw = r.get("standard_total")
        st_val = (
            float(st_raw)
            if isinstance(st_raw, (int, float)) and float(st_raw) > 0
            else None
        )
        closes.append({
            "date": str(r["date"]),
            "actual_total": float(r["actual_total"]),
            "standard_total": st_val,
        })

    today_point = None
    trailing_gap = None
    if today_actual_total is not None and today_date:
        td_str = str(today_date)
        td_std = (
            float(today_standard_total)
            if isinstance(today_standard_total, (int, float))
            and float(today_standard_total) > 0
            else None
        )
        if closes[-1]["date"] == td_str:
            closes[-1]["actual_total"] = float(today_actual_total)
            if td_std is not None:
                closes[-1]["standard_total"] = td_std
        elif td_str > closes[-1]["date"]:
            # Never draw a solid straight segment from the last logged close to
            # today — emit today as a separate point + trailing_gap so renderers
            # show a dot and faint dotted connector + label if there is a gap.
            last_logged = closes[-1]["date"]
            try:
                tail_days = (
                    datetime.date.fromisoformat(td_str)
                    - datetime.date.fromisoformat(last_logged)
                ).days
            except ValueError:
                tail_days = 0
            today_point = {
                "date": td_str,
                "actual": float(today_actual_total),
                "standard": td_std,
            }
            if tail_days > 0:
                trailing_gap = {
                    "start_date": last_logged,
                    "end_date": td_str,
                    "days": tail_days,
                    "note": _gap_label(last_logged, td_str),
                }

    baseline_point = None
    gap = None
    std_dates = []
    standard = []
    standard_source = "none"
    standard_caption = ""

    if base is not None:
        base_date = str(base["date"])
        base_total = float(base["actual_total"])
        baseline_point = {"date": base_date, "value": base_total}
        after_strict = [r for r in closes if r["date"] > base_date]

        if after_strict:
            first_close = after_strict[0]["date"]
            gap_days = (
                datetime.date.fromisoformat(first_close)
                - datetime.date.fromisoformat(base_date)
            ).days
            if gap_days > DRIFT_GAP_DAYS:
                # Gap detected: baseline is a dot + dotted connectors only;
                # both series plot over logged closes after the gap.
                series_rows = after_strict
                gap = {
                    "start_date": base_date,
                    "end_date": first_close,
                    "days": gap_days,
                    "note": _gap_label(base_date, first_close),
                }
            else:
                series_rows = [r for r in closes if r["date"] >= base_date]
        else:
            series_rows = []

        actual_dates = [r["date"] for r in series_rows]
        actual = [r["actual_total"] for r in series_rows]

        # Standard line: prefer logged standard_total per close (real wiggles).
        logged_std_rows = [
            r for r in series_rows
            if r["standard_total"] is not None
            and any(
                str(orig["date"]) == r["date"]
                and isinstance(orig.get("standard_total"), (int, float))
                and float(orig["standard_total"]) > 0
                for orig in ordered
            )
        ]
        if logged_std_rows:
            std_rows = [r for r in series_rows if r["standard_total"] is not None]
            std_dates = [r["date"] for r in std_rows]
            standard = [
                base_total if r["date"] == base_date else r["standard_total"]
                for r in std_rows
            ]
            standard_source = "logged"
            standard_caption = "Standard: logged standard totals (dashed)."
        elif today_standard_total is not None and float(today_standard_total) > 0:
            end_date = str(today_date or (series_rows[-1]["date"] if series_rows else base_date))
            if end_date > base_date:
                std_dates = [base_date, end_date]
                standard = [base_total, float(today_standard_total)]
                standard_source = "segment-fallback"
                standard_caption = (
                    "Standard: baseline → today straight-line fallback "
                    "(no logged standard totals in drift_log.csv)."
                )
    else:
        # Drift unknown: logged actual closes only, no baseline dot, no standard.
        actual_dates = [r["date"] for r in closes]
        actual = [r["actual_total"] for r in closes]

    # Split logged closes into contiguous segments wherever consecutive logged
    # closes are separated by > DRIFT_GAP_DAYS so renderers never draw a solid
    # straight line across an unlogged internal gap (e.g. Oct close -> Dec close).
    def _split_segments(dates, vals):
        segs = []
        gaps = []
        if not dates:
            return segs, gaps
        cur_d = [dates[0]]
        cur_v = [vals[0]]
        for idx in range(1, len(dates)):
            prev_d = dates[idx - 1]
            d_i = dates[idx]
            try:
                delta = (
                    datetime.date.fromisoformat(d_i)
                    - datetime.date.fromisoformat(prev_d)
                ).days
            except ValueError:
                delta = 0
            if delta > DRIFT_GAP_DAYS:
                segs.append({"dates": cur_d, "values": cur_v})
                gaps.append({
                    "start_date": prev_d,
                    "end_date": d_i,
                    "start_val": cur_v[-1],
                    "end_val": vals[idx],
                    "days": delta,
                    "note": _gap_label(prev_d, d_i),
                })
                cur_d = [d_i]
                cur_v = [vals[idx]]
            else:
                cur_d.append(d_i)
                cur_v.append(vals[idx])
        segs.append({"dates": cur_d, "values": cur_v})
        return segs, gaps

    actual_segments, internal_gaps = _split_segments(actual_dates, actual)
    if standard_source == "logged":
        standard_segments, standard_internal_gaps = _split_segments(std_dates, standard)
    else:
        standard_segments = (
            [{"dates": std_dates, "values": standard}] if std_dates else []
        )
        standard_internal_gaps = []

    return {
        "actual_dates": actual_dates,
        "actual": actual,
        "actual_segments": actual_segments,
        "internal_gaps": internal_gaps,
        "baseline_point": baseline_point,
        "today_point": today_point,
        "gap": gap,
        "trailing_gap": trailing_gap,
        "standard_dates": std_dates,
        "standard": standard,
        "standard_segments": standard_segments,
        "standard_internal_gaps": standard_internal_gaps,
        "standard_source": standard_source,
        "standard_caption": standard_caption,
        "baseline": base,
    }


def make_drift_chart(fig, log_rows, light=False, panel_bg=None,
                     text_color=None, year=None,
                     today_standard_total=None, today_date=None,
                     today_actual_total=None):
    """Actual vs Standard daily close — Y axis EXACTLY 2M-5M, ticks every 100K.

    Plots logged actual closes (solid blue) and logged standard closes
    (dashed red, real wiggles), with baseline dot and faint dotted gap
    connectors when closes are missing between baseline and first close.
    Falls back to a labelled baseline->today segment only when no logged
    standard totals exist.
    """
    series = drift_chart_series(
        log_rows, year=year,
        today_standard_total=today_standard_total,
        today_date=today_date,
        today_actual_total=today_actual_total,
    )
    if series is None:
        return None
    import matplotlib.dates as mdates
    ax = fig.add_subplot(111)
    bp = series.get("baseline_point")
    gap = series.get("gap")
    if series["actual_dates"]:
        actual_dates = [datetime.date.fromisoformat(d)
                        for d in series["actual_dates"]]
        if len(actual_dates) == 1:
            ax.plot(actual_dates, series["actual"],
                    label="Actual (logged closes)",
                    color="#4285F4", marker="o", markersize=5, linestyle="none")
        else:
            ax.plot(actual_dates, series["actual"],
                    label="Actual (logged closes)",
                    color="#4285F4", linewidth=2)
    if series["standard_dates"]:
        std_dates = [datetime.date.fromisoformat(d)
                     for d in series["standard_dates"]]
        std_lbl = (
            "Standard (baseline→today fallback, dashed)"
            if series.get("standard_source") == "segment-fallback"
            else "Standard (logged closes, dashed)"
        )
        if len(std_dates) == 1:
            ax.plot(std_dates, series["standard"], label=std_lbl,
                    color="#EA4335", marker="o", markersize=5, linestyle="none")
        else:
            ax.plot(std_dates, series["standard"], label=std_lbl,
                    color="#EA4335", linewidth=2, linestyle="--")
    if bp is not None:
        bp_dt = datetime.date.fromisoformat(bp["date"])
        ax.plot([bp_dt], [bp["value"]],
                label="Baseline (%s)" % bp["date"], color="#4285F4",
                marker="o", markersize=6, linestyle="none")
        if gap is not None:
            if series["actual_dates"]:
                ax.plot(
                    [bp_dt, datetime.date.fromisoformat(series["actual_dates"][0])],
                    [bp["value"], series["actual"][0]],
                    color="#4285F4", linestyle=":", linewidth=1.5, alpha=0.5,
                )
            if (
                series.get("standard_source") == "logged"
                and series["standard_dates"]
            ):
                ax.plot(
                    [bp_dt, datetime.date.fromisoformat(series["standard_dates"][0])],
                    [bp["value"], series["standard"][0]],
                    color="#EA4335", linestyle=":", linewidth=1.5, alpha=0.5,
                )
    if gap is not None:
        ax.text(0.5, 0.94, gap["note"], transform=ax.transAxes,
                ha="center", va="top", fontsize=9, alpha=0.8)
    ax.set_ylim(2000000, 5000000)
    # The $100K steps stay on the axis as minor gridlines; labels every
    # $500K — 31 labels crowded the plot edge and stole a third of the
    # chart width at 16px body text.
    ax.set_yticks(range(2000000, 5000001, 500000))
    ax.set_yticks(range(2000000, 5000001, 100000), minor=True)
    ax.set_yticklabels(["$%.1fM" % (v / 1e6)
                        for v in range(2000000, 5000001, 500000)],
                       fontsize=10)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d, %Y"))
    fig.autofmt_xdate(rotation=30)
    ax.set_title("Actual vs Standard -- daily close (total net worth)")
    ax.legend(loc="lower left")
    ax.grid(True, which="major", alpha=0.35)
    ax.grid(True, which="minor", alpha=0.12)
    dress_chart(fig, ax, light=light, panel_bg=panel_bg,
                text_color=text_color)
    # Constrained layout engine — see make_allocation_chart.
    fig.set_layout_engine("constrained")
    return ax


# ================= unified lots model (portfolio.csv) =================
LOT_FIELDS = ["bank", "account", "account_type", "asset", "shares",
              "cost_per_share", "acquired_date", "sold_date",
              "sale_price_per_share"]
ACCOUNT_TYPES = ["Traditional IRA", "Roth IRA", "Taxable", "HSA", "Cash"]
CASH_ASSET = "CASH_USD"

# Friendly / lowercase CSV aliases -> canonical ACCOUNT_TYPES
ACCOUNT_TYPE_ALIASES = {
    "taxable": "Taxable",
    "brokerage": "Taxable",
    "ira": "Traditional IRA",
    "traditional ira": "Traditional IRA",
    "trad ira": "Traditional IRA",
    "roth": "Roth IRA",
    "roth ira": "Roth IRA",
    "hsa": "HSA",
    "cash": "Cash",
    "savings": "Cash",
    "checking": "Cash",
    "money market": "Cash",
}

# Lots needing neither cost nor dates (complete by nature).
RETIREMENT_TYPES = {"Traditional IRA", "Roth IRA", "HSA"}


def normalize_account_type(raw):
    """Map canonical or friendly account_type strings (e.g. 'taxable', 'ira',
    'savings') to canonical ACCOUNT_TYPES. Unknown non-empty strings pass
    through unchanged so validation rejects them clearly."""
    s = _s(raw)
    if not s:
        return ""
    if s in ACCOUNT_TYPES:
        return s
    return ACCOUNT_TYPE_ALIASES.get(s.lower(), s)


def _fnum(x):
    try:
        if x is None:
            return None
        s = str(x).strip().replace(",", "")
        if s.startswith("$"):
            s = s[1:].strip()
        return None if s == "" else float(s)
    except (ValueError, TypeError):
        return None


def _s(x):
    return "" if x is None else str(x).strip()


def norm_id(raw):
    """Case- and whitespace-insensitive identity key (strips all whitespace,
    so 'Cash App' == 'cashApp')."""
    return "".join(_s(raw).split()).casefold()


def normalize_cash_lot(lot):
    """Return a copy of `lot`. Cash is a balance, not a lot: amount lives in
    `shares`, and cost/date/sold fields are always blank/ignored."""
    out = dict(lot)
    if is_cash_row(out):
        if not out.get("asset") or norm_id(out.get("asset")) == norm_id(CASH_ASSET):
            out["asset"] = CASH_ASSET
        out["cost"] = None
        out["acquired"] = ""
        out["sold_date"] = ""
        out["sale_price"] = None
    return out


def collapse_cash_rows(lots):
    """Collapse legacy duplicate open cash rows within each account (matched
    case/space-insensitively) by summing their balances into one row (totals
    unchanged). Normalizes all open cash rows (cost/date/sold blank). Returns
    (collapsed_lots, collapses) where each collapse dict has
    {account, count, parts, total}."""
    first_idx = {}
    parts_by_acct = {}
    display_by_acct = {}
    out = []
    for raw in lots:
        lot = dict(raw)
        if lot_status(lot) == "Open" and is_cash_row(lot):
            lot = normalize_cash_lot(lot)
            acct_disp = _s(lot.get("account"))
            acct_k = norm_id(acct_disp)
            amt = lot.get("shares") or 0.0
            if acct_k not in first_idx:
                first_idx[acct_k] = len(out)
                parts_by_acct[acct_k] = [amt]
                display_by_acct[acct_k] = acct_disp
                out.append(lot)
            else:
                parts_by_acct[acct_k].append(amt)
                target = out[first_idx[acct_k]]
                target["shares"] = (target.get("shares") or 0.0) + amt
                if not target.get("bank") and lot.get("bank"):
                    target["bank"] = lot["bank"]
                if not target.get("account_type") and lot.get("account_type"):
                    target["account_type"] = lot["account_type"]
        else:
            out.append(lot)
    collapses = []
    for acct_k, parts in parts_by_acct.items():
        if len(parts) > 1:
            collapses.append({
                "account": display_by_acct[acct_k],
                "count": len(parts),
                "parts": list(parts),
                "total": sum(parts),
            })
    return out, collapses


def format_cash_collapse_notice(collapses, mode="load"):
    """Plain-language copyable notice for collapsed legacy cash rows."""
    if not collapses:
        return ""
    bits = []
    for c in collapses:
        acct = c.get("account") or "(unnamed account)"
        n = c.get("count", 2)
        if mode == "upload":
            bits.append("%s (%d legacy rows replaced by %s)"
                        % (acct, n, fmt_usd(c.get("replaced_by"))))
        else:
            parts = " + ".join(fmt_usd(p) for p in c.get("parts") or [])
            bits.append("%s (%d rows: %s → %s)"
                        % (acct, n, parts, fmt_usd(c.get("total"))))
    if mode == "upload":
        return ("Collapsed legacy duplicate cash rows on upload: %s."
                % "; ".join(bits))
    return ("Collapsed duplicate cash rows into one balance per account "
            "(totals unchanged): %s." % "; ".join(bits))


def load_portfolio_with_notices(path):
    """Return (lots, collapses) in file order. Legacy duplicate open cash rows
    in the same account are summed into one balance row (totals unchanged) and
    reported in `collapses`."""
    raw_lots = []
    if not os.path.exists(path):
        return raw_lots, []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            raw_lots.append({
                "bank": _s(row.get("bank")),
                "account": _s(row.get("account")),
                "account_type": normalize_account_type(row.get("account_type")),
                "asset": _s(row.get("asset")),
                "shares": _fnum(row.get("shares")),
                "cost": _fnum(row.get("cost_per_share")),
                "acquired": _s(row.get("acquired_date")),
                "sold_date": _s(row.get("sold_date")),
                "sale_price": _fnum(row.get("sale_price_per_share")),
            })
    return collapse_cash_rows(raw_lots)


def load_portfolio(path):
    """Return [lot] in file order. Lot keys: bank, account, account_type,
    asset, shares, cost, acquired, sold_date, sale_price. Missing file
    (fresh clone — data files are gitignored) yields []. Legacy duplicate open
    cash rows in the same account are summed into one balance row."""
    lots, _collapses = load_portfolio_with_notices(path)
    return lots


def save_portfolio(path, lots):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOT_FIELDS)
        w.writeheader()
        for raw in lots:
            lot = normalize_cash_lot(raw) if is_cash_row(raw) else raw
            w.writerow({
                "bank": lot.get("bank", ""),
                "account": lot.get("account", ""),
                "account_type": lot.get("account_type", ""),
                "asset": lot.get("asset", ""),
                "shares": "" if lot.get("shares") is None else lot["shares"],
                "cost_per_share": "" if lot.get("cost") is None else lot["cost"],
                "acquired_date": lot.get("acquired", ""),
                "sold_date": lot.get("sold_date", ""),
                "sale_price_per_share": ""
                if lot.get("sale_price") is None else lot["sale_price"],
            })


def lot_status(lot):
    """DERIVED status — never stored. Open iff sold_date is blank."""
    return "Closed" if lot.get("sold_date") else "Open"


def open_lots(lots):
    return [l for l in lots if lot_status(l) == "Open"]


def closed_lots(lots):
    return [l for l in lots if lot_status(l) == "Closed"]


def is_cash_row(lot):
    return (
        norm_id(lot.get("asset")) == norm_id(CASH_ASSET)
        or normalize_account_type(lot.get("account_type")) == "Cash"
    )


def positions_from_lots(lots):
    """Aggregate OPEN lots by (account, asset) case/space-insensitively into
    the position shape the existing views consume: [{account, ticker, qty, bucket}]."""
    agg = {}
    display = {}
    order = []
    for lot in open_lots(lots):
        acct_disp = _s(lot.get("account"))
        asset_disp = CASH_ASSET if is_cash_row(lot) else _s(lot.get("asset")).upper()
        key = (norm_id(acct_disp), asset_disp)
        if key not in agg:
            agg[key] = 0.0
            display[key] = (acct_disp, asset_disp)
            order.append(key)
        agg[key] += lot["shares"] or 0.0
    positions = []
    for key in order:
        account, asset = display[key]
        positions.append({"account": account, "ticker": asset,
                          "qty": agg[key],
                          "bucket": TICKER_BUCKET.get(asset, "Equities")})
    return positions


def cost_map_from_lots(lots):
    """{(account, asset): share-weighted average cost} over open lots that
    carry a cost. Used for the aggregate views; Tax Harvest uses per-lot
    costs directly."""
    tot_shares = {}
    tot_cost = {}
    display = {}
    for lot in open_lots(lots):
        if lot.get("cost") is None or lot.get("shares") is None:
            continue
        acct_disp = _s(lot.get("account"))
        asset_disp = CASH_ASSET if is_cash_row(lot) else _s(lot.get("asset")).upper()
        key = (norm_id(acct_disp), asset_disp)
        if key not in display:
            display[key] = (acct_disp, asset_disp)
        tot_shares[key] = tot_shares.get(key, 0.0) + lot["shares"]
        tot_cost[key] = tot_cost.get(key, 0.0) + lot["shares"] * lot["cost"]
    return {display[k]: tot_cost[k] / tot_shares[k]
            for k in tot_cost if tot_shares[k]}


def holding_term(acquired, as_of=None, sold=None):
    """Long if held more than a year, Short otherwise, None if no date.
    `sold` (YYYY-MM-DD) is the end of the holding period when given."""
    if not acquired:
        return None
    try:
        start = datetime.date.fromisoformat(acquired)
        end = datetime.date.fromisoformat(sold) if sold \
            else (as_of or datetime.date.today())
    except ValueError:
        return None
    return "Long" if (end - start).days > 365 else "Short"


def realized_gains_year(lots, year, other=0.0):
    """(total, unknown_count, rows) for lots closed in `year`. Rows with a
    missing cost are EXCLUDED from the total and counted as unknown —
    never invented."""
    total = 0.0
    unknown = 0
    rows = []
    for lot in closed_lots(lots):
        if not lot.get("sold_date", "").startswith(str(year)):
            continue
        if lot.get("cost") is None or lot.get("sale_price") is None \
                or lot.get("shares") is None:
            unknown += 1
            gain = None
        else:
            gain = (lot["sale_price"] - lot["cost"]) * lot["shares"]
            total += gain
        rows.append({"account": lot["account"], "asset": lot["asset"],
                     "shares": lot["shares"], "cost": lot["cost"],
                     "sale_price": lot["sale_price"],
                     "sold_date": lot["sold_date"], "gain": gain,
                     "term": holding_term(lot["acquired"],
                                          sold=lot["sold_date"])})
    return total + (other or 0.0), unknown, rows


def coverage(lots):
    """Coverage roll-ups. Cash rows need nothing, so they are excluded
    from the cost/date denominators."""
    banks = {}
    for lot in open_lots(lots):
        cash = is_cash_row(lot)
        needs = not cash
        pos = {"asset": lot["asset"],
               "shares_ok": lot.get("shares") is not None,
               "cost_ok": (not needs) or lot.get("cost") is not None,
               "acq_ok": (not needs) or bool(lot.get("acquired"))}
        bank = banks.setdefault(lot["bank"] or "?", {"accounts": {}})
        acct = bank["accounts"].setdefault(
            lot["account"], {"type": lot.get("account_type", ""),
                             "positions": []})
        acct["positions"].append(pos)
    total = {"holdings_ok": 0, "holdings_n": 0, "cost_ok": 0, "cost_n": 0,
             "acq_ok": 0, "acq_n": 0, "taxable_n": 0, "retire_n": 0}
    for bank in banks.values():
        for name, acct in bank["accounts"].items():
            npos = len(acct["positions"])
            acct["summary"] = {
                "cost": "%d of %d cost" % (
                    sum(p["cost_ok"] for p in acct["positions"]), npos),
                "dates": "%d of %d dates" % (
                    sum(p["acq_ok"] for p in acct["positions"]), npos)}
            if acct["type"] == "Taxable":
                acct["flag"] = "REQUIRED"
            elif acct["type"] in RETIREMENT_TYPES:
                acct["flag"] = "OPTIONAL"
            else:
                acct["flag"] = "COMPLETE"
            for p in acct["positions"]:
                if acct["type"] != "Cash":
                    total["holdings_ok"] += p["shares_ok"]
                    total["holdings_n"] += 1
                if not _is_cash_pos(acct, p):
                    total["cost_n"] += 1
                    total["cost_ok"] += p["cost_ok"]
                    total["acq_n"] += 1
                    total["acq_ok"] += p["acq_ok"]
                    if acct["type"] == "Taxable":
                        total["taxable_n"] += 1
                    elif acct["type"] in RETIREMENT_TYPES:
                        total["retire_n"] += 1
    return {"banks": banks, "total": total}


def _is_cash_pos(acct, pos):
    return pos["asset"] == CASH_ASSET or acct["type"] == "Cash"





def validate_lot_rows(rows, existing=None, today=None):
    """Validate uploaded template rows (raw CSV dicts). Returns [errors];
    empty means safe to merge. Checks `existing` lots for type conflicts
    (case/space-insensitively on account identity) but never mutates anything.
    Cash rows (CASH_USD / Cash account) are balances: cost/date/sold fields are
    ignored and at most one cash row per account may appear in an upload."""
    today = today or datetime.date.today()
    errors = []
    known = set(LOT_FIELDS)
    if rows and set(rows[0].keys()) - known:
        errors.append("unknown columns: %s"
                      % sorted(set(rows[0].keys()) - known))
    types = {}
    acct_display = {}
    for lino, r in enumerate(rows, start=2):
        acct = _s(r.get("account"))
        acct_k = norm_id(acct)
        asset = _s(r.get("asset"))
        atype = normalize_account_type(r.get("account_type"))
        cash_row = (norm_id(asset) == norm_id(CASH_ASSET) or atype == "Cash")
        if not acct or not asset:
            errors.append("line %d: account and asset are required" % lino)
        shares = _fnum(r.get("shares"))
        if shares is None or shares <= 0:
            errors.append("line %d: shares must be a positive number" % lino)
        if not cash_row:
            if _s(r.get("cost_per_share")) and _fnum(r.get("cost_per_share")) is None:
                errors.append("line %d: cost_per_share must be numeric" % lino)
            for field in ("acquired_date", "sold_date"):
                if _s(r.get(field)):
                    try:
                        datetime.date.fromisoformat(_s(r.get(field)))
                    except ValueError:
                        errors.append("line %d: %s must be YYYY-MM-DD" % (lino, field))
            if _s(r.get("sale_price_per_share")) and \
                    _fnum(r.get("sale_price_per_share")) is None:
                errors.append("line %d: sale_price_per_share must be numeric"
                              % lino)
            if bool(_s(r.get("sold_date"))) != bool(_s(r.get("sale_price_per_share"))):
                errors.append("line %d: sold_date and sale_price_per_share go "
                              "together" % lino)
            if _s(r.get("acquired_date")) and _s(r.get("sold_date")) and \
                    _s(r.get("sold_date")) < _s(r.get("acquired_date")):
                errors.append("line %d: sold_date precedes acquired_date" % lino)
            if _s(r.get("acquired_date")) > today.isoformat():
                errors.append("line %d: acquired_date is in the future" % lino)
        if atype and atype not in ACCOUNT_TYPES:
            errors.append("line %d: account_type must be one of %s"
                          % (lino, ", ".join(ACCOUNT_TYPES)))
        if acct_k and atype:
            acct_display.setdefault(acct_k, acct)
            types.setdefault(acct_k, set()).add(atype)
    for acct_k, ts in types.items():
        if len(ts) > 1:
            errors.append("account %r has conflicting types in upload: %s"
                          % (acct_display.get(acct_k, acct_k), sorted(ts)))
    seen = {}
    for lino, r in enumerate(rows, start=2):
        asset = _s(r.get("asset"))
        atype = normalize_account_type(r.get("account_type"))
        cash_row = (norm_id(asset) == norm_id(CASH_ASSET) or atype == "Cash")
        try:
            key = lot_key_of(r.get("account"),
                             CASH_ASSET if cash_row else asset,
                             r.get("acquired_date"), r.get("cost_per_share"))
        except Exception:  # noqa: BLE001 - malformed cells already errored
            continue
        if not cash_row and _s(r.get("sold_date")):
            continue
        if key in seen:
            if cash_row:
                errors.append("line %d duplicates line %d (cash is one "
                              "balance per account — combine them first)"
                              % (lino, seen[key]))
            else:
                errors.append("line %d duplicates line %d (same account, asset, "
                              "acquired date and cost) — combine them first"
                              % (lino, seen[key]))
        else:
            seen[key] = lino
    if existing:
        known_types = {}
        for lot in existing:
            if lot.get("account_type"):
                ak = norm_id(lot.get("account"))
                known_types.setdefault(ak, set()).add(
                    normalize_account_type(lot["account_type"]))
        for acct_k, ts in types.items():
            if acct_k in known_types and not ts <= known_types[acct_k]:
                errors.append("account %r type %s conflicts with stored %s"
                              % (acct_display.get(acct_k, acct_k), sorted(ts),
                                 sorted(known_types[acct_k])))
    return errors


def lot_key_of(account, asset, acquired, cost):
    """Case- and whitespace-insensitive lot identity:
    (norm_id(account), ASSET_UPPER, acquired_date, cost_per_share).
    Cash (CASH_USD) is a balance keyed solely by (norm_id(account), CASH_ASSET, "", None).
    Cost normalizes so 10 and 10.0 are the same key."""
    acct_k = norm_id(account)
    asset_k = norm_id(asset).upper()
    if asset_k == CASH_ASSET:
        return (acct_k, CASH_ASSET, "", None)
    try:
        cost = None if cost is None or str(cost).strip() == "" \
            else float(cost)
    except (ValueError, TypeError):
        cost = str(cost)
    return (acct_k, asset_k, _s(acquired), cost)


def lot_key(lot):
    asset = CASH_ASSET if is_cash_row(lot) else lot.get("asset")
    return lot_key_of(lot.get("account"), asset,
                      lot.get("acquired"), lot.get("cost"))


def row_to_lot(r):
    raw_asset = _s(r.get("asset"))
    atype = normalize_account_type(r.get("account_type"))
    is_cash = (norm_id(raw_asset) == norm_id(CASH_ASSET) or atype == "Cash")
    return normalize_cash_lot({
        "bank": _s(r.get("bank")),
        "account": _s(r.get("account")),
        "account_type": atype,
        "asset": CASH_ASSET if is_cash else raw_asset.upper(),
        "shares": _fnum(r.get("shares")),
        "cost": _fnum(r.get("cost_per_share")),
        "acquired": _s(r.get("acquired_date")),
        "sold_date": _s(r.get("sold_date")),
        "sale_price": _fnum(r.get("sale_price_per_share")),
    })


def _canonical_maps(existing, registry=None):
    """Build case/space-insensitive display-name maps for accounts and banks
    from registry (preferred) and existing lots (first sight)."""
    acct_disp = {}
    bank_disp = {}
    for entry in (registry or []):
        if isinstance(entry, dict):
            aname = _s(entry.get("account") or entry.get("name"))
            bname = _s(entry.get("bank"))
            if aname:
                acct_disp.setdefault(norm_id(aname), aname)
            if bname:
                bank_disp.setdefault(norm_id(bname), bname)
        elif isinstance(entry, str) and entry.strip():
            acct_disp.setdefault(norm_id(entry), entry.strip())
    for l in (existing or []):
        aname = _s(l.get("account"))
        bname = _s(l.get("bank"))
        if aname:
            acct_disp.setdefault(norm_id(aname), aname)
        if bname:
            bank_disp.setdefault(norm_id(bname), bname)
    return acct_disp, bank_disp


def new_accounts_in_upload(existing, uploaded_rows, registry=None):
    """Return ordered list of display names for accounts in `uploaded_rows`
    that do not match (case/space-insensitively) any existing lot or registry
    account."""
    acct_disp, _ = _canonical_maps(existing, registry=registry)
    seen_new = {}
    out = []
    for r in uploaded_rows or []:
        acct = _s(r.get("account"))
        ak = norm_id(acct)
        if ak and ak not in acct_disp and ak not in seen_new:
            seen_new[ak] = acct
            out.append(acct)
    return out


def _apply_lot_update(old, new):
    """Update mutable attributes on `old` from `new`, filling blank cost or
    acquired_date without ever erasing existing values with blanks."""
    if new.get("bank"):
        old["bank"] = new["bank"]
    if new.get("account_type"):
        old["account_type"] = new["account_type"]
    old["shares"] = new["shares"]
    old["sold_date"] = new["sold_date"]
    old["sale_price"] = new["sale_price"]
    if new.get("acquired"):
        old["acquired"] = new["acquired"]
    if new.get("cost") is not None:
        old["cost"] = new["cost"]


def merge_lots_detailed(existing, uploaded_rows, registry=None, skipped_out=None):
    """Case- and whitespace-insensitive lot UPSERT into a new list; inputs
    untouched. Display names are preserved from registry / first sight.

    Equities/securities:
    - Cost is an attribute, NOT identity.
    - Identity is (account, ticker) + acquired_date when both are known.
    - Blank cost/date matches and fills the existing (account, ticker) lot —
      never inserts a duplicate.
    - Ambiguous multi-lot same (account, ticker): matches by shares when
      unique, else records a persistent warning in `skipped_out` and skips
      (never silently inserts a duplicate).
    - NEVER deletes rows.

    Cash (CASH_USD / Cash account): cash is a balance, not a lot. An uploaded
    cash row replaces that account's cash balance (never inserts a second cash
    row, never adds). If the account has >1 legacy cash rows, collapses them
    into one row with the uploaded balance and reports the collapse.

    Returns (merged, inserted_keys, collapses)."""
    merged = [dict(l) for l in existing]
    acct_disp, bank_disp = _canonical_maps(existing, registry=registry)
    inserted = []
    collapses = []
    skipped = skipped_out if isinstance(skipped_out, list) else []

    for r in uploaded_rows:
        new = row_to_lot(r)
        ak = norm_id(new.get("account"))
        bk = norm_id(new.get("bank"))
        # Preserve canonical display names from registry / first sight
        if ak in acct_disp:
            new["account"] = acct_disp[ak]
        elif new.get("account"):
            acct_disp[ak] = new["account"]
        if bk in bank_disp:
            new["bank"] = bank_disp[bk]
        elif new.get("bank"):
            bank_disp[bk] = new["bank"]

        if is_cash_row(new):
            new = normalize_cash_lot(new)
            matches = [l for l in merged
                       if lot_status(l) == "Open" and is_cash_row(l)
                       and norm_id(l.get("account")) == ak]
            if matches:
                keep = matches[0]
                if new.get("bank"):
                    keep["bank"] = bank_disp.get(norm_id(new["bank"]), new["bank"])
                if new.get("account_type"):
                    keep["account_type"] = new["account_type"]
                keep["asset"] = CASH_ASSET
                keep["shares"] = new["shares"]
                keep["cost"] = None
                keep["acquired"] = ""
                keep["sold_date"] = ""
                keep["sale_price"] = None
                if len(matches) > 1:
                    extras = {id(m) for m in matches[1:]}
                    merged = [l for l in merged if id(l) not in extras]
                    collapses.append({
                        "account": keep.get("account") or new["account"],
                        "count": len(matches),
                        "replaced_by": new["shares"],
                    })
            else:
                merged.append(new)
                inserted.append(lot_key(new))
            continue

        tk = norm_id(new.get("asset")).upper()
        acq = _s(new.get("acquired"))
        is_closed = bool(new.get("sold_date"))
        candidates = [
            l for l in merged
            if not is_cash_row(l)
            and norm_id(l.get("account")) == ak
            and norm_id(l.get("asset")).upper() == tk
            and (bool(l.get("sold_date")) == is_closed)
        ]

        if acq:
            dated_matches = [l for l in candidates if _s(l.get("acquired")) == acq]
            if len(dated_matches) == 1:
                _apply_lot_update(dated_matches[0], new)
                continue
            if len(dated_matches) > 1:
                cost_matches = (
                    [l for l in dated_matches
                     if l.get("cost") is not None and new.get("cost") is not None
                     and abs(float(l["cost"]) - float(new["cost"])) <= 1e-6]
                    if new.get("cost") is not None else []
                )
                if len(cost_matches) == 1:
                    _apply_lot_update(cost_matches[0], new)
                    continue
                share_matches = [
                    l for l in dated_matches
                    if abs((l.get("shares") or 0.0) - (new.get("shares") or 0.0)) <= 1e-6
                ]
                if len(share_matches) == 1:
                    _apply_lot_update(share_matches[0], new)
                    continue
                skipped.append(
                    "%s / %s (%s): ambiguous multi-lot match (%d existing lots) — skipped to avoid duplicate."
                    % (new.get("account"), tk, acq, len(dated_matches))
                )
                continue

            # No exact-date match; check dateless existing lot(s) for same (account, ticker)
            dateless = [l for l in candidates if not _s(l.get("acquired"))]
            if len(dateless) == 1:
                dl = dateless[0]
                dl_sh = dl.get("shares") or 0.0
                nw_sh = new.get("shares") or 0.0
                if abs(dl_sh - nw_sh) <= 1e-6 or nw_sh > dl_sh + 1e-6:
                    # Same lot (or updated total) — fill date/cost in place, never duplicate
                    _apply_lot_update(dl, new)
                    continue
                # Partial dated attribution (< dateless balance): insert so drawdown_dated splits cleanly
                merged.append(new)
                inserted.append(lot_key(new))
                continue
            if len(dateless) > 1:
                share_matches = [
                    l for l in dateless
                    if abs((l.get("shares") or 0.0) - (new.get("shares") or 0.0)) <= 1e-6
                ]
                if len(share_matches) == 1:
                    _apply_lot_update(share_matches[0], new)
                    continue
                skipped.append(
                    "%s / %s (%s): ambiguous dateless lots (%d existing) — skipped to avoid duplicate."
                    % (new.get("account"), tk, acq, len(dateless))
                )
                continue

            # All existing candidates have distinct non-empty acquired dates (or none exist) -> genuinely new dated lot
            merged.append(new)
            inserted.append(lot_key(new))
            continue

        # Uploaded acquired_date is blank
        if not candidates:
            merged.append(new)
            inserted.append(lot_key(new))
            continue
        if len(candidates) == 1:
            _apply_lot_update(candidates[0], new)
            continue
        # Multiple existing lots for same (account, ticker) with blank uploaded date:
        dateless = [l for l in candidates if not _s(l.get("acquired"))]
        if len(dateless) == 1:
            _apply_lot_update(dateless[0], new)
            continue
        share_matches = [
            l for l in candidates
            if abs((l.get("shares") or 0.0) - (new.get("shares") or 0.0)) <= 1e-6
        ]
        if len(share_matches) == 1:
            _apply_lot_update(share_matches[0], new)
            continue
        skipped.append(
            "%s / %s (blank date): ambiguous multi-lot match (%d existing lots, shares %s) — skipped to avoid duplicate."
            % (new.get("account"), tk, len(candidates), _fmt_shares(new.get("shares") or 0.0))
        )

    return merged, inserted, collapses


def merge_lots(existing, uploaded_rows, registry=None):
    """Lot-key UPSERT into a new list; inputs untouched. Returns
    (merged, inserted_keys). See merge_lots_detailed for cash collapse info."""
    merged, inserted, _collapses = merge_lots_detailed(
        existing, uploaded_rows, registry=registry)
    return merged, inserted


def drawdown_dated(merged, inserted_keys):
    """Draw newly attributed dated lots out of the dateless (unattributed)
    balance for the same (account, asset): dateless open rows are reduced
    in file order and zeroed ones dropped, keeping a positive residual row.
    Returns [errors] (dated shares exceeding the balance); mutates `merged`
    only on the success path — callers must discard it when errors occur.

    `inserted_keys` are lot keys absent before this upload, so a
    re-uploaded dated lot never draws twice."""
    need = {}
    for key in inserted_keys:
        acct_k, asset_k, acquired, _cost = key
        if not acquired or asset_k == CASH_ASSET:
            continue
        lot = next((l for l in merged if lot_key(l) == key), None)
        if lot is not None and lot_status(lot) == "Open":
            need[(acct_k, asset_k)] = need.get((acct_k, asset_k), 0.0) + \
                (lot["shares"] or 0.0)
    return drawdown_amounts(merged, need, exclude_keys=set(inserted_keys))


def dated_totals(lots):
    """{(norm_id(account), ASSET): dated non-cash shares, open AND closed}.
    Closing/reopening a dated row must not look like attribution growth."""
    totals = {}
    for lot in lots:
        if lot.get("acquired") and not is_cash_row(lot):
            key = (norm_id(lot.get("account")), norm_id(lot.get("asset")).upper())
            totals[key] = totals.get(key, 0.0) + (lot["shares"] or 0.0)
    return totals


def undated_totals(lots):
    """{(norm_id(account), ASSET): dateless non-cash shares, open AND closed} —
    the unattributed balance. The drawdown pool itself stays open-only
    (sold unattributed shares cannot fund new attribution)."""
    totals = {}
    for lot in lots:
        if not lot.get("acquired") and not is_cash_row(lot):
            key = (norm_id(lot.get("account")), norm_id(lot.get("asset")).upper())
            totals[key] = totals.get(key, 0.0) + (lot["shares"] or 0.0)
    return totals


def drawdown_amounts(merged, needs, exclude_keys=()):
    """Draw explicit {(account, asset): shares} needs out of the dateless
    balance, as drawdown_dated. Matches account and asset case/space-insensitively."""
    errors = []
    excluded = set(exclude_keys)
    for (acct, asset), qty in needs.items():
        if qty <= 1e-9:
            continue
        ak = norm_id(acct)
        tk = norm_id(asset).upper()
        pre = [l for l in merged if norm_id(l.get("account")) == ak
               and norm_id(l.get("asset")).upper() == tk
               and lot_key(l) not in excluded]
        if not pre:
            continue  # genuinely new position — no balance to draw from
        pool = [l for l in merged
                if lot_status(l) == "Open" and not l.get("acquired")
                and norm_id(l.get("asset")).upper() == tk
                and norm_id(l.get("account")) == ak
                and not is_cash_row(l)
                and lot_key(l) not in excluded]
        if not pool:
            continue  # no dateless unattributed pool to draw from (e.g. new dated purchase lot)
        balance = sum(l["shares"] or 0.0 for l in pool)
        if qty - balance > 1e-9:
            disp_acct = pre[0].get("account") or acct
            errors.append(
                "%s / %s: dated lots total %s shares but the unattributed "
                "(dateless) balance is only %s — excess shares rejected" % (
                    disp_acct, tk, _fmt_shares(qty), _fmt_shares(balance)))
            continue
        left = qty
        for l in pool:
            if left <= 1e-9:
                break
            take = min(l["shares"] or 0.0, left)
            l["shares"] = (l["shares"] or 0.0) - take
            left -= take
        for l in [l for l in pool if (l["shares"] or 0.0) <= 1e-9]:
            merged.remove(l)
    return errors


def _fmt_shares(x):
    return ("%g" % x)


def merge_upload_detailed(existing, uploaded_rows, registry=None, skipped_out=None):
    """Atomic upload merge: lot-key upsert (with cash balance overwrite and
    legacy duplicate collapse) + dateless drawdown on a copy.
    Returns (merged_or_None, inserted, errors, collapses)."""
    merged, inserted, collapses = merge_lots_detailed(
        existing, uploaded_rows, registry=registry, skipped_out=skipped_out)
    errors = drawdown_dated(merged, inserted)
    if errors:
        return None, [], errors, []
    return merged, inserted, [], collapses


def merge_upload(existing, uploaded_rows, registry=None):
    """Atomic upload merge: lot-key upsert + dateless drawdown on a copy.
    Returns (merged_or_None, inserted, errors) — on errors NOTHING commits,
    so callers assign only when errors is empty."""
    merged, inserted, errors, _collapses = merge_upload_detailed(
        existing, uploaded_rows, registry=registry)
    return merged, inserted, errors


def split_for_sale(lot, qty, sold_date, sale_price, cost=None):
    """Auto-split an open lot for a partial sale: returns (closed_row,
    open_row). Full-quantity sales just fill the dates (see Close)."""
    if cost is not None:
        lot = dict(lot, cost=cost)
    closed = dict(lot, shares=qty, sold_date=sold_date, sale_price=sale_price)
    open_row = dict(lot, shares=(lot["shares"] or 0.0) - qty,
                    sold_date="", sale_price=None)
    return closed, open_row


def account_values(lots, prices):
    """{(bank, account): liquid value} over OPEN lots (CASH_USD at $1).
    Missing prices are skipped (never crash on price failure)."""
    vals = {}
    for lot in open_lots(lots):
        price = 1.0 if lot.get("asset") == CASH_ASSET \
            else prices.get(lot.get("asset"))
        if price is None or lot.get("shares") is None:
            continue
        key = (lot.get("bank") or "?", lot.get("account"))
        vals[key] = vals.get(key, 0.0) + lot["shares"] * price
    return vals


def fifty_nine_half(dob):
    """DOB + 59y6m. '--' when unparseable."""
    try:
        y, m = int(str(dob)[:4]), int(str(dob)[5:7])
    except (ValueError, TypeError):
        return "--"
    m += 6
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    y += 59
    return datetime.date(y, m, 1).strftime("%b %Y")


def liquidity_by_bank(lots, prices):
    """{normkey: {display, under65, over65, at59half, accounts}} — ONE row
    per institution, grouped case-insensitively. Classified by
    account_type: Cash/Taxable/HSA → Available now (key under65);
    Traditional/Roth IRA → Unlocks at 59½ (key over65, == at59half subset).
    Each account also carries `lots` (ticker, label, is_cash, shares, price, value)
    summing to the account total so account rows can expand to holdings + cash."""
    banks = {}
    for lot in open_lots(lots):
        if lot.get("shares") is None:
            continue
        asset = lot.get("asset")
        is_cash = is_cash_row(lot)
        price = 1.0 if is_cash else prices.get(asset)
        if price is None:
            continue
        shares = float(lot["shares"])
        value = shares * float(price)
        norm = (lot.get("bank") or "?").strip().casefold()
        bank = banks.setdefault(norm, {"display": (lot.get("bank") or "?"),
                                       "under65": 0.0, "over65": 0.0,
                                       "at59half": 0.0, "accounts": {}})
        atype = lot.get("account_type")
        acct = bank["accounts"].setdefault(lot.get("account"),
                                           {"under": 0.0, "over": 0.0, "lots": []})
        if atype in RETIREMENT_TYPES_UNLOCK65:
            bank["over65"] += value
            bank["at59half"] += value
            acct["over"] += value
        else:
            bank["under65"] += value
            acct["under"] += value
        acct["lots"].append({
            "asset": CASH_ASSET if is_cash else _s(asset).upper(),
            "label": "Cash balance" if is_cash else _s(asset).upper(),
            "is_cash": is_cash,
            "shares": shares,
            "price": float(price),
            "value": value,
        })
    for bank in banks.values():
        bank["total"] = bank["under65"] + bank["over65"]
        for acct in bank["accounts"].values():
            acct["lots"].sort(key=lambda r: (-r["value"], r["label"]))
    return banks


RETIREMENT_TYPES_UNLOCK65 = ("Traditional IRA", "Roth IRA")


def holdings_by_asset(lots, prices, home_value, home_cost=None,
                      homes=None):
    """One row per asset aggregated across accounts (open lots only) —
    CASH_USD aggregates into a row like any other ticker (the app renders
    its cost/gain as "—": cash has no cost basis to enter and no gain).
    A position's average and gains show ONLY when ALL its open lots have
    cost (`complete`); partial averages misread as whole-position figures,
    so incomplete positions report cost as missing instead. Home is one
    row PER PROPERTY (cost = purchase price if known and a single
    property, else value only, no gain) and is always complete; pass
    homes=[(label, value)] or omit for the legacy single
    "Home (real estate)" row.
    Returns ([rows], total_value) sorted by value desc; each row carries
    per-account lot detail for expansion."""
    agg = {}
    for lot in open_lots(lots):
        a = agg.setdefault(lot["asset"], {"shares": 0.0, "known_sh": 0.0,
                                          "known_cost": 0.0, "by_acct": {}})
        sh = lot.get("shares") or 0.0
        a["shares"] += sh
        if lot.get("cost") is not None:
            a["known_sh"] += sh
            a["known_cost"] += sh * lot["cost"]
        a["by_acct"].setdefault(lot.get("account"), []).append(lot)
    rows = []
    for asset, a in agg.items():
        # Cash is priced at $1.00 wherever a price is needed.
        price = 1.0 if asset == CASH_ASSET else prices.get(asset)
        value = None if price is None else a["shares"] * price
        missing = a["shares"] - a["known_sh"]
        complete = missing <= 1e-9
        avg = a["known_cost"] / a["known_sh"] if complete and a["known_sh"] \
            else None
        if price is not None and avg is not None:
            gain = a["known_sh"] * (price - avg)
            gain_pct = gain / a["known_cost"] if a["known_cost"] else None
        else:
            gain, gain_pct = None, None
        if asset == CASH_ASSET:
            # Cash has no cost basis to enter and no gain: the stored
            # cost=1 is an amount convention (shares=amount), not a basis.
            # The row is always complete and never shows "upload".
            avg, gain, gain_pct = None, None, None
            missing, complete = 0.0, True
        rows.append({"asset": asset, "shares": a["shares"],
                     "missing": missing, "complete": complete,
                     "avg_cost": avg, "price": price, "value": value,
                     "gain": gain, "gain_pct": gain_pct,
                     "by_acct": a["by_acct"]})
    home_rows = ([("Home (real estate)", home_value)]
                 if homes is None else list(homes))
    for label, value in home_rows:
        # Purchase-price gain math only in the single-property case (one
        # cost basis, one value); multi-property rows are value-only.
        cost = home_cost if len(home_rows) == 1 else None
        rows.append({"asset": label, "shares": 1.0, "missing": 0.0,
                     "complete": True,
                     "avg_cost": cost, "price": value,
                     "value": value,
                     "gain": None if cost is None else value - cost,
                     "gain_pct": None if not cost
                     else (value - cost) / cost,
                     "by_acct": {}})
    rows.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0)))
    total = sum(r["value"] for r in rows if r["value"] is not None)
    return rows, total


def fifo_order(lots):
    """Open lots oldest-first by acquired_date; dateless lots sort last
    (stable otherwise)."""
    return sorted(open_lots(lots),
                  key=lambda l: (not l.get("acquired"), l.get("acquired")))


def fifo_sell(lots, account, asset, qty, sold_date, sale_price, cost=None):
    """Sell `qty` shares of one position FIFO: oldest lots first, dateless
    last, auto-spanning via split_for_sale. Creates one closed row per lot
    consumed, each carrying the sale date and price. Lots missing a cost
    take `cost` when given, else stay unknown (never invented).
    Returns (new_lots, error_or_None) — new_lots is a copy; on error the
    caller's list is untouched."""
    if qty is None or qty <= 0:
        return lots, "quantity must be positive"
    cands = [l for l in fifo_order(lots)
             if l.get("account") == account and l.get("asset") == asset
             and not is_cash_row(l)]
    held = sum(l["shares"] or 0.0 for l in cands)
    if qty - held > 1e-9:
        return lots, "only %s shares held, cannot sell %s" % (
            _fmt_shares(held), _fmt_shares(qty))
    new_lots = [dict(l) for l in lots]
    by_id = {id(l): n for l, n in zip(lots, new_lots)}
    left = qty
    for cand in cands:
        if left <= 1e-9:
            break
        mine = by_id[id(cand)]
        take = min(mine["shares"] or 0.0, left)
        if take < (mine["shares"] or 0.0) - 1e-9:
            closed, opened = split_for_sale(mine, take, sold_date,
                                            sale_price, cost)
            at = new_lots.index(mine)
            new_lots[at] = closed
            new_lots.insert(at + 1, opened)
        else:
            mine["sold_date"] = sold_date
            mine["sale_price"] = sale_price
            if cost is not None and mine.get("cost") is None:
                mine["cost"] = cost
        left -= take
    return new_lots, None


# ================= home value (RentCast) =================
# Auto source for home estimates: RentCast API, free Developer tier
# (50 calls/month, no credit card). Endpoint /v1/avm/value takes a full
# address ("Street, City, State, Zip") and returns {"price": ...} plus
# comparables. Auth is the X-Api-Key header. Redfin has NO public API —
# no scraper is built; Redfin enters through the manual applied-value
# override (the user checks redfin.com and types the number). Same
# standing rule as Zillow: never scrape.
RENTCAST_AVM_URL = "https://api.rentcast.io/v1/avm/value"
RENTCAST_TIMEOUT = 20


def fetch_rentcast_estimate(address, api_key, timeout=RENTCAST_TIMEOUT,
                            base_url=None):
    """Fetch one RentCast value estimate. Returns a dict with price (or
    None), source ("RentCast"), asof (fetch date), quota (remaining-calls
    text when the API reports it, else ""), and error ("" on success).
    Quota guard lives at the call site: call ONLY on explicit Refresh —
    never in the background, never on app start. Never raises: every
    failure (no key, no network, bad key, quota out, unknown address)
    comes back as a plain error string for the UI to show."""
    import datetime
    import json
    import urllib.parse
    import urllib.request
    out = {"price": None, "source": "RentCast",
           "asof": datetime.date.today().isoformat(), "quota": "",
           "error": ""}
    if not (api_key or "").strip():
        out["error"] = ("No RentCast key — add your free Developer key in "
                        "Settings, then Refresh.")
        return out
    # Never burn a call on a key that cannot be a key: an address-like
    # stored value (typed into the wrong field before validation existed)
    # is rejected by the server with 401 — flag it instead.
    key = api_key.strip()
    if "," in key or any(ch.isspace() for ch in key):
        out["error"] = ("The saved RentCast key looks like a street "
                        "address, not a key — fix it in Settings "
                        "(Properties), then Refresh.")
        return out
    if not (address or "").strip():
        out["error"] = "Add a property address in Settings first."
        return out
    url = "%s?address=%s" % ((base_url or RENTCAST_AVM_URL),
                             urllib.parse.quote(address.strip()))
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key,
                      "Accept": "application/json"})
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        try:
            payload = json.load(resp)
        finally:
            resp.close()
    except Exception as e:  # noqa: BLE001 - every failure is UI text
        code = getattr(e, "code", None)
        if code == 401:
            out["error"] = ("RentCast rejected the key (401) — check it in "
                            "Settings.")
        elif code == 429:
            out["error"] = ("RentCast quota exhausted (429) — free tier is "
                            "50 calls/month.")
        elif code is not None:
            out["error"] = "RentCast error %s." % code
        else:
            out["error"] = ("Could not reach RentCast (%s) — kept the last "
                            "value." % type(e).__name__)
        return out
    try:
        headers = getattr(resp, "headers", None)
        if headers is not None:
            for key in ("X-RateLimit-Remaining", "X-Rate-Limit-Remaining",
                        "RateLimit-Remaining", "X-Quota-Remaining",
                        "X-Requests-Remaining"):
                if headers.get(key):
                    out["quota"] = ("RentCast quota left: %s calls"
                                    % headers.get(key))
                    break
    except Exception:  # noqa: BLE001 - quota text is best-effort only
        pass
    price = payload.get("price") if isinstance(payload, dict) else None
    try:
        out["price"] = None if price is None else round(float(price))
    except (TypeError, ValueError):
        out["price"] = None
    if out["price"] is None:
        out["error"] = ("RentCast returned no price for that address — "
                        "check the address in Settings.")
    return out


# ================= profile (profile.json) =================
PROFILE_DEFAULTS = {
    # Neutral blanks — a fresh copy of the app knows nothing about its
    # first owner. The user fills these in Settings. NEVER seed
    # personal values here.
    "date_of_birth": "",
    "ss_owner_monthly": 0,
    "ss_spouse_monthly": 0,
    "other_realized_gains_current_year": 0.0,
    "other_realized_gains_note": "",
    # Spending figures are COMPUTED from live values (spending_capacity),
    # never entered. Settings hold only the policy inputs below.
    # Household size (optional one-time setup question used to derive the
    # 138% FPL MAGI ceiling; blank preserves magi_ceiling_annual directly).
    "family_size": "",
    # Medi-Cal MAGI ceiling $/yr (program rule, not personal data).
    "magi_ceiling_annual": 25000,
    # Other annual income $/yr (W-2/pension). Blank/zero for none.
    "other_annual_income": 0.0,
    # Employer medical cover: when on, the Medi-Cal MAGI section is N/A.
    "employer_medical_cover": False,
    # Private insurance $/person/mo if Medi-Cal cover is lost (market
    # fact, shown as context next to an OVER status).
    "private_insurance_per_person_mo": 1000,
    # After-65 federal-tax-free AGI threshold $/yr (tax rule, changes
    # yearly — a setting so it never hardcodes).
    "after65_agi_threshold": 63000,
    # Home purchase price (optional — Holdings shows value-only without it).
    "home_purchase_price": "",
    # The net-gains cap is DERIVED (ceiling minus other income — see
    # gains_cap), never entered. The note stays: the user's own context
    # (e.g. Medi-Cal) lives HERE, not in hardcoded copy.
    "cap_note": "",
    # Custom watchlist tickers (standard list is fixed content in code).
    # Legacy flat list: migrated into watchlist_classes["My watchlist"]
    # on load; new adds go to watchlist_classes directly.
    "watchlist_custom": [],
    # User-defined watchlist classes: {class name: [tickers]}. User data —
    # persists here (gitignored), cleared by delete-all along with the rest
    # of the profile. Standard classes live in WATCHLIST_CLASSES in code.
    "watchlist_classes": {},
    # Resolved company names: {TICKER: name}, filled when a ticker is
    # added via company-name search so the row can show "SQ — Block Inc.".
    "watchlist_names": {},
    # RentCast API key (free Developer tier; user pastes it in Settings).
    # Stored here (gitignored, never in the repo), wiped by delete-all.
    "rentcast_key": "",
    # Properties: [{address, applied_value, last_estimate, last_source,
    # last_asof}]. The applied value is what flows into Holdings, net
    # worth and drift; the last estimate is display-only until accepted.
    "properties": [],
    # Plugin utilities: {"<id>": {"enabled": bool, ...plugin state...}}.
    # Namespaced per plugin, all inside the profile so backup/restore and
    # delete-all treat plugin state like any other setting. Fresh install:
    # empty (core only, no plugin enabled).
    "plugins": {},
}


def load_profile(path):
    prof = dict(PROFILE_DEFAULTS)
    if os.path.exists(path):
        try:
            with open(path) as f:
                prof.update(json.load(f))
        except (ValueError, OSError):
            pass
    return prof


def save_profile(path, prof):
    with open(path, "w") as f:
        json.dump(prof, f, indent=1, sort_keys=True)


FPL_BY_YEAR = {
    2026: (15960, 5680),
    2027: (16360, 5820),
}

FISCO_TAGLINE = "FI is not only how rich. It is also how little you need."
FISCO_DEMO_URL = "https://retirement-portfolio.cloud.run/"
FISCO_DEMO_URL_SHORT = "retirement-portfolio.cloud.run"


def magi_ceiling_for_family_size(family_size, year=None):
    """Derive 138% FPL annual MAGI ceiling (48 contiguous states).
    2026 FPL: $15,960 for 1 + $5,680 per additional person (default when year is None or <= 2026).
    2027 FPL: $16,360 for 1 + $5,820 per additional person (recast on Jan 1 rollover).
    Returns int or None."""
    try:
        n = int(str(family_size).strip())
    except (ValueError, TypeError):
        return None
    if n < 1:
        return None
    import math
    yr = 2026 if year is None else int(year)
    if yr <= 2026:
        base, per_add = FPL_BY_YEAR[2026]
    elif yr in FPL_BY_YEAR:
        base, per_add = FPL_BY_YEAR[yr]
    else:
        b27, p27 = FPL_BY_YEAR[2027]
        factor = 1.025 ** (yr - 2027)
        base, per_add = round(b27 * factor), round(p27 * factor)
    fpl = base + per_add * (n - 1)
    return int(math.ceil(fpl * 1.38))


def auto_rollover_year(drift_path, profile_path, prices_cache_path, today=None):
    """Idempotent Jan-1 calendar-year rollover (v2.1 Section A):
    1. Auto-seed Jan-1 drift baseline row from prior-year December close net worth
       when no Jan 1..Jan 7 baseline row exists yet for `today.year`.
    2. Seed missing STANDARD year-start prices for `today.year` from cached prior
       closes so actual vs STANDARD drift is immediately known (0.00pp at Jan 1,
       Allocation/drift score not stuck at neutral).
    3. Reset MAGI on new year: archive prior-year MAGI figures into
       `profile['magi_archive'][str(prev_year)]`, reset
       `other_realized_gains_current_year` to 0.0, recast `magi_ceiling_annual`
       for `today.year`, and stamp `profile['magi_year'] = today.year`.
    4. Strictly idempotent: re-running in the same year preserves all manual edits."""
    today = today or datetime.date.today()
    year = today.year
    prev_year = year - 1
    jan1_iso = "%04d-01-01" % year
    jan7_iso = "%04d-01-07" % year
    dec_prefix = "%04d-12-" % prev_year

    res = {
        "year": year,
        "baseline_seeded": False,
        "year_start_seeded": False,
        "magi_reset": False,
        "notices": [],
    }

    prof = load_profile(profile_path)
    prof_dirty = False
    drift_rows = load_drift_log(drift_path)

    # 1. Auto-seed Jan-1 drift baseline from latest prior-year December close
    has_jan_row = any(jan1_iso <= str(r.get("date") or "") <= jan7_iso for r in drift_rows)
    dec_rows = sorted(
        (r for r in drift_rows if str(r.get("date") or "").startswith(dec_prefix)),
        key=lambda r: str(r.get("date") or ""),
    )
    if (not has_jan_row) and dec_rows and prof.get("drift_rollover_year") != year:
        prev_close = dec_rows[-1]
        liq = float(prev_close.get("liquid") or 0.0)
        hm = float(prev_close.get("home") or 0.0)
        tot = round(liq + hm)
        if tot > 0:
            new_row = {
                "date": jan1_iso,
                "liquid": round(liq),
                "home": round(hm),
                "actual_total": tot,
                "standard_total": tot,
            }
            drift_rows = [r for r in drift_rows if r.get("date") != jan1_iso] + [new_row]
            drift_rows.sort(key=lambda r: str(r.get("date") or ""))
            with open(drift_path, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(
                    fh, fieldnames=["date", "liquid", "home", "actual_total", "standard_total"]
                )
                w.writeheader()
                w.writerows(drift_rows)
            prof["drift_rollover_year"] = year
            prof_dirty = True
            res["baseline_seeded"] = True
            res["notices"].append(
                "Year rollover (%d): auto-seeded %s drift baseline from %s close (%s)."
                % (year, jan1_iso, prev_close["date"], fmt_usd(tot))
            )

    # 2. Seed missing STANDARD year-start prices for `year` from cached prior closes
    try:
        with open(prices_cache_path, "r", encoding="utf-8") as fh:
            raw_cache = json.load(fh)
        if not isinstance(raw_cache, dict):
            raw_cache = {}
    except (OSError, ValueError):
        raw_cache = {}
    cached_prices = raw_cache.get("prices") if isinstance(raw_cache.get("prices"), dict) else {}
    ys_all = raw_cache.get("year_start") if isinstance(raw_cache.get("year_start"), dict) else {}
    ys_cur = dict(ys_all.get(str(year)) or {}) if isinstance(ys_all.get(str(year)), dict) else {}
    ys_changed = False
    for tk in STD_START_TICKERS:
        if ys_cur.get(tk) in (None, 0):
            px = cached_prices.get(tk)
            if isinstance(px, (int, float)) and float(px) > 0:
                ys_cur[tk] = float(px)
                ys_changed = True
    if ys_changed:
        ys_all[str(year)] = ys_cur
        raw_cache["year_start"] = ys_all
        with open(prices_cache_path, "w", encoding="utf-8") as fh:
            json.dump(raw_cache, fh, indent=1, sort_keys=True)
        res["year_start_seeded"] = True

    # 3. MAGI new-year reset & archive (strictly idempotent; preserves manual edits in `year`)
    stored_magi_year = prof.get("magi_year")
    try:
        stored_magi_year_int = int(stored_magi_year) if stored_magi_year not in (None, "") else None
    except (ValueError, TypeError):
        stored_magi_year_int = None

    should_reset_magi = False
    archive_year = prev_year
    if stored_magi_year_int is not None and stored_magi_year_int < year:
        should_reset_magi = True
        archive_year = stored_magi_year_int
    elif stored_magi_year_int is None and dec_rows:
        # First rollover on a legacy profile with prior-year Dec closes
        should_reset_magi = True
        archive_year = prev_year

    if should_reset_magi:
        archive = prof.get("magi_archive")
        if not isinstance(archive, dict):
            archive = {}
        arch_key = str(archive_year)
        if arch_key not in archive:
            archive[arch_key] = {
                "other_realized_gains_current_year": float(
                    prof.get("other_realized_gains_current_year") or 0.0
                ),
                "magi_ceiling_annual": prof.get("magi_ceiling_annual"),
                "other_annual_income": float(prof.get("other_annual_income") or 0.0),
                "archived_at": today.isoformat(),
            }
        prof["magi_archive"] = archive
        prof["other_realized_gains_current_year"] = 0.0
        recast = magi_ceiling_for_family_size(prof.get("family_size"), year=year)
        if recast is not None:
            prof["magi_ceiling_annual"] = recast
        prof["magi_year"] = year
        prof_dirty = True
        res["magi_reset"] = True
        res["notices"].append(
            "Year rollover (%d): archived %d MAGI figures, reset YTD realized gains to $0%s."
            % (
                year,
                archive_year,
                (", recast MAGI ceiling to %s" % fmt_usd(recast)) if recast is not None else "",
            )
        )

    if prof_dirty:
        save_profile(profile_path, prof)
    return res


def bucket_ytd_performance(lots, prices, year_start_prices, home_value, baseline_home=None):
    """Per-bucket YTD $ and % for Allocation (v2.1 Item 5):
    - BTC & related, Gold & silver, Equities: reprice return only (cash flows
      excluded: sum(shares * (cur_price - ys_price)) and ytd_dollar / start_val).
    - Real Estate (home): home appreciation (home_value - baseline_home).
    - Cash & cash-like: interest only -> None / '—' (never counts deposits/withdrawals)."""
    prices = prices or {}
    ys = year_start_prices or {}
    out = {}
    for b in ("BTC & related", "Gold & silver", "Equities"):
        start_val = 0.0
        end_val = 0.0
        have_any = False
        for lot in open_lots(lots or []):
            sh = float(lot.get("shares") or 0.0)
            if sh <= 0 or is_cash_row(lot):
                continue
            tk = _s(lot.get("asset")).upper()
            if TICKER_BUCKET.get(tk, "Equities") != b:
                continue
            cur_p = prices.get(tk) if tk in prices else prices.get(_s(lot.get("asset")))
            ys_p = ys.get(tk)
            if cur_p is not None and ys_p is not None and float(ys_p) > 0:
                start_val += sh * float(ys_p)
                end_val += sh * float(cur_p)
                have_any = True
        if have_any and start_val > 0:
            diff = end_val - start_val
            pct = diff / start_val
            out[b] = {
                "ytd_dollar": round(diff),
                "ytd_dollar_fmt": ("+" + fmt_usd(diff)) if diff > 0 else fmt_usd(diff),
                "ytd_pct": pct,
                "ytd_pct_fmt": ("+" + fmt_pct(pct)) if pct > 0 else fmt_pct(pct),
                "ytd_neg": diff < 0,
            }
        else:
            out[b] = {
                "ytd_dollar": None,
                "ytd_dollar_fmt": "—",
                "ytd_pct": None,
                "ytd_pct_fmt": "—",
                "ytd_neg": False,
            }

    # Cash & cash-like: interest only -> '—' (flows excluded)
    out["Cash & cash-like"] = {
        "ytd_dollar": None,
        "ytd_dollar_fmt": "—",
        "ytd_pct": None,
        "ytd_pct_fmt": "—",
        "ytd_neg": False,
    }

    # Real Estate (home): appreciation only
    bh = float(baseline_home) if baseline_home not in (None, "") else 0.0
    hv = float(home_value or 0.0)
    if bh > 0 and hv > 0:
        hdiff = hv - bh
        hpct = hdiff / bh
        re_entry = {
            "ytd_dollar": round(hdiff),
            "ytd_dollar_fmt": ("+" + fmt_usd(hdiff)) if hdiff > 0 else fmt_usd(hdiff),
            "ytd_pct": hpct,
            "ytd_pct_fmt": ("+" + fmt_pct(hpct)) if hpct > 0 else fmt_pct(hpct),
            "ytd_neg": hdiff < 0,
        }
    else:
        re_entry = {
            "ytd_dollar": None,
            "ytd_dollar_fmt": "—",
            "ytd_pct": None,
            "ytd_pct_fmt": "—",
            "ytd_neg": False,
        }
    out["Real Estate (home)"] = re_entry
    out["Real Estate (home, Zillow)"] = re_entry
    return out


def fisco_share_payload(fi_score_obj, display_name="", as_of=None, demo_url=FISCO_DEMO_URL):
    """Build a strictly score-only FISCO share card payload (v2.1 Items 7–9).
    Contains ZERO net worth, holdings, income, or spending dollar amounts."""
    fs = fi_score_obj or {}
    raw_score = float(fs.get("score") or 0.0)
    score_clamped = max(0.0, min(100.0, raw_score))
    score_str = ("%.1f" % score_clamped).rstrip("0").rstrip(".") if abs(score_clamped - round(score_clamped)) < 0.05 else ("%.1f" % score_clamped)
    dt = as_of or datetime.date.today()
    date_str = dt.isoformat() if hasattr(dt, "isoformat") else str(dt)
    clean_name = _s(display_name)[:48]
    return {
        "brand": "FI Math · FIMA",
        "card_title": "FISCO (FI Score)",
        "display_name": clean_name,
        "score": round(score_clamped, 1),
        "score_fmt": score_str,
        "score_pct": round(score_clamped, 1),
        "verdict": _s(fs.get("verdict")) or "At Risk",
        "horizon_age": int(fs.get("horizon_age") or 75),
        "date": date_str,
        "tagline": FISCO_TAGLINE,
        "demo_url": demo_url,
        "demo_url_short": FISCO_DEMO_URL_SHORT,
    }


# ================= plugin utilities (framework) =================
# The loader: scan a plugin package directory for *.py (excluding
# __init__.py and _*.py), import each module lazily inside try/except,
# and keep the ones exposing the plugin interface (PLUGIN_ID,
# PLUGIN_TITLE, PLUGIN_DESC, build; optional on_data_changed,
# on_enabled, DEFAULT_STATE). A module that fails to import, or lacks
# the interface, is skipped with a note — never a startup crash.
# Pure function (no GUI): the core calls it at startup, the tests call
# it against fixture packages.
def discover_plugins(package="plugins", path=None):
    """Returns ({plugin_id: module}, [notes]). `path` overrides the
    package directory (used by tests with fixture packages)."""
    import importlib
    if path is None:
        try:
            pkg = importlib.import_module(package)
            dirs = list(getattr(pkg, "__path__", []))
        except Exception as e:  # noqa: BLE001 - import must never crash
            return {}, ["plugin package %s unavailable: %s"
                        % (package, type(e).__name__)]
        if not dirs:
            return {}, ["plugin package %s has no directory" % package]
        directory = dirs[0]
    else:
        directory = path
    try:
        names = sorted(os.listdir(directory))
    except OSError as e:
        return {}, ["plugin directory unreadable: %s" % e]
    mods, notes = {}, []
    for fn in names:
        if not fn.endswith(".py") or fn == "__init__.py" \
                or fn.startswith("_"):
            continue
        stem = fn[:-3]
        try:
            mod = importlib.import_module("%s.%s" % (package, stem))
        except Exception as e:  # noqa: BLE001 - broken plugin skips
            notes.append("%s skipped (%s)" % (stem, type(e).__name__))
            continue
        if not all(hasattr(mod, a) for a in
                   ("PLUGIN_ID", "PLUGIN_TITLE", "PLUGIN_DESC", "build")):
            notes.append("%s skipped (missing interface)" % stem)
            continue
        pid = getattr(mod, "PLUGIN_ID")
        if not isinstance(pid, str) or not pid:
            notes.append("%s skipped (bad PLUGIN_ID)" % stem)
            continue
        if not callable(getattr(mod, "build", None)):
            notes.append("%s skipped (build not callable)" % stem)
            continue
        mods[pid] = mod
    return mods, notes


# ================= account registry (accounts.json) =================
# Accounts exist independent of lots: a staged or lot-less account is a
# registry entry, and the Accounts view renders the registry union lots.
# Uploads never delete, so the registry only grows — except delete-all,
# which removes this file (it is in the delete set, gitignored).
def load_accounts(path):
    """Return [{bank, account, account_type}]. Missing/corrupt -> []."""
    if os.path.exists(path):
        try:
            with open(path) as f:
                d = json.load(f)
            out = []
            for a in (d.get("accounts") if isinstance(d, dict) else d) or []:
                if isinstance(a, dict) and a.get("account"):
                    out.append({"bank": str(a.get("bank") or ""),
                                "account": str(a.get("account") or ""),
                                "account_type": str(a.get("account_type")
                                                   or "")})
            return out
        except (ValueError, OSError):
            pass
    return []


def save_accounts(path, accounts):
    with open(path, "w") as f:
        json.dump({"accounts": accounts}, f, indent=1, sort_keys=True)


# ================= encrypted backup sets =================
# A backup set is ONE timestamped folder: keyparams.json (plaintext salt
# + KDF iterations — salt is not secret) plus one .json.enc file per data
# set (lots, profile, drift, prices, accounts). Plain JSON never touches
# disk; the passphrase is never stored, never logged, never in the repo.
BACKUP_DATASETS = ("lots", "profile", "drift", "prices", "accounts")
BACKUP_KDF_ITERATIONS = 600000


def _backup_fernet(passphrase, salt):
    try:
        from cryptography.fernet import Fernet
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
        import base64
    except ImportError:
        raise RuntimeError(
            "Backup encryption needs the 'cryptography' package — "
            "pip install -r requirements.txt, then back up again.")
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                     iterations=BACKUP_KDF_ITERATIONS)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(
        str(passphrase or "").encode())))


def backup_encrypt(datasets):
    """Encrypt the five data sets (plain JSON-able objects) with a fresh
    random salt. Returns (keyparams, {name: bytes}). Pure function —
    no disk, no state, nothing stored."""
    import os as _os
    passphrase = datasets.pop("_passphrase", "")
    if not passphrase:
        raise ValueError("Backup needs a passphrase — type one in.")
    salt = _os.urandom(16)
    f = _backup_fernet(passphrase, salt)
    enc = {}
    for name in BACKUP_DATASETS:
        raw = json.dumps(datasets.get(name),
                         indent=1, sort_keys=True).encode()
        enc[name] = f.encrypt(raw)
    return ({"salt": salt.hex(),
             "iterations": BACKUP_KDF_ITERATIONS}, enc)


def backup_decrypt(keyparams, payloads, passphrase):
    """Decrypt a set back to plain objects. Wrong passphrase or corrupt
    bytes raise ValueError with a plain message — callers must treat that
    as no-restore, leaving current data untouched."""
    try:
        salt = bytes.fromhex((keyparams or {}).get("salt") or "")
    except ValueError:
        raise ValueError("Backup set is corrupt (bad keyparams).")
    if not salt:
        raise ValueError("Backup set is corrupt (bad keyparams).")
    try:
        f = _backup_fernet(passphrase, salt)
        out = {}
        for name in BACKUP_DATASETS:
            out[name] = json.loads(f.decrypt(payloads[name]).decode())
        return out
    except RuntimeError:
        raise
    except Exception:
        raise ValueError("Wrong passphrase — or the set is corrupt. "
                         "Current data untouched.")


def gains_cap(prof):
    """Derived annual net-gains cap: Medi-Cal MAGI ceiling minus other
    annual income. None when no ceiling is set — never a hardcoded $15K."""
    try:
        ceiling = prof.get("magi_ceiling_annual")
        ceiling = None if ceiling in (None, "") else float(ceiling)
    except (ValueError, TypeError):
        ceiling = None
    try:
        other = float(prof.get("other_annual_income", 0) or 0)
    except (ValueError, TypeError):
        other = 0.0
    return None if ceiling is None else ceiling - other


def spending_capacity(prof, lots=None, prices=None, today=None):
    """Computed spending figures from live values — the radar, not a plan.
    Before 65: non-retirement liquid accounts (savings, checking,
    brokerages — the same under-65 pool as Liquidity) divided by whole
    years to 65 as of Jan 1 of the current year (no IRA encashment until
    65). After 65: retirement accounts (IRAs) divided by (85 - 65) = 20;
    after-65 all-in adds both SS checks monthly. MAGI status and headroom
    derive from the gains cap (ceiling minus other income). The realizable
    figure pairs with before-65 only: cash on hand plus sales within the
    remaining gains headroom (IRA withdrawals face income tax, not the
    gains cap). lots/prices None -> figures None ("--", never invented)."""
    today = today or datetime.date.today()
    dob = str(prof.get("date_of_birth", ""))[:7]
    try:
        y, m = int(dob[:4]), int(dob[5:7])
        turns65 = datetime.date(y + 65, m, 1).strftime("%b %Y")
        age = today.year - y - ((today.month, today.day) < (m, 1))
        div_years = 65 - (today.year - y)
        months_left = max((y + 65 - today.year) * 12 + (m - today.month), 0)
    except (ValueError, TypeError):
        turns65, age, div_years, months_left = "--", None, None, None
    under65 = ira = cash_avail = 0.0
    pool_value = pool_gain = 0.0
    if lots is not None:
        prices = prices or {}
        for lot in lots:
            if lot_status(lot) != "Open":
                continue
            atype = lot.get("account_type") or ""
            price = prices.get(lot.get("asset"))
            if lot.get("asset") == CASH_ASSET:
                price = 1.0
            if price is None:
                continue
            value = (lot.get("shares") or 0.0) * price
            if atype in ("Traditional IRA", "Roth IRA"):
                ira += value
                continue
            under65 += value
            if is_cash_row(lot):
                cash_avail += value
            elif lot.get("cost") is not None:
                pool_value += value
                pool_gain += value - (lot.get("shares") or 0.0) * lot["cost"]
    # No lots, no/invalid DOB, or already 65+: unknown ("--"). A zero
    # pool with a valid divisor is spendable $0 (known-and-zero, "-").
    if lots is None or not div_years or div_years <= 0:
        before = None
    else:
        before = under65 / div_years
    base = (ira / 20.0) if lots is not None else None
    ss = 12 * (float(prof.get("ss_owner_monthly", 0) or 0)
               + float(prof.get("ss_spouse_monthly", 0) or 0))
    cap = gains_cap(prof)
    try:
        other = float(prof.get("other_annual_income", 0) or 0)
    except (ValueError, TypeError):
        other = 0.0
    realized = None
    if lots is not None:
        try:
            realized, _u, _r = realized_gains_year(
                lots, today.year,
                prof.get("other_realized_gains_current_year", 0) or 0.0)
        except Exception:  # noqa: BLE001 - figures stay unknown, not crash
            realized = None
    magi = None if realized is None else other + realized
    try:
        ceiling = prof.get("magi_ceiling_annual")
        ceiling = None if ceiling in (None, "") else float(ceiling)
    except (ValueError, TypeError):
        ceiling = None
    employer_cover = bool(prof.get("employer_medical_cover"))
    if employer_cover:
        magi_status = "na"
    elif magi is None or ceiling is None:
        magi_status = "unknown"
    else:
        magi_status = "over" if magi > ceiling else "within"
    headroom = None if (cap is None or realized is None) else cap - realized
    # Cash + remaining gains cap (exact Space derivation): true cash plus
    # remaining gains headroom (floored at 0 when headroom is exhausted).
    realizable = None
    if lots is not None and headroom is not None:
        realizable = cash_avail + max(0.0, headroom)
    try:
        agi_threshold = prof.get("after65_agi_threshold")
        agi_threshold = None if agi_threshold in (None, "") \
            else float(agi_threshold)
    except (ValueError, TypeError):
        agi_threshold = None
    agi_total = None if base is None else base + other
    return {"before65": before, "after65_base": base,
            "after65_allin": None if base is None else base + ss,
            "turns65": turns65, "age": age, "months_to_65": months_left,
            "div_years": div_years, "under65": under65, "ira": ira,
            "cap": cap, "realized": realized, "headroom": headroom,
            "magi": magi, "magi_status": magi_status, "ceiling": ceiling,
            "other": other, "employer_cover": employer_cover,
            "realizable": realizable, "real_cash": cash_avail,
            "agi_threshold": agi_threshold, "agi_total": agi_total,
            "asof": today.isoformat()}


# ================= Version 2: Expense Projection, Capacity, Settings v2, Single-File Backup =================

V2_EXPENSE_DEFAULTS = {
    "living_annual": 50000.0,
    "travel_annual": 10000.0,
    "child_dobs": [],
    "education_annual_per_child": 100000.0,
    "medical_per_person_monthly": 1000.0,
    "medical_persons": 2,
    "property_tax_monthly": 1000.0,
    "mortgage_balance": 0.0,
    "mortgage_original_balance": 0.0,
    "mortgage_rate_pct": 6.5,
    "mortgage_term_years": 30,
    "mortgage_start_year": 0,
    "inflation_pct": 6.0,
}

V2_TAX_DEFAULTS = {
    "pension_annual": 0.0,
    "pension_cola_pct": 3.0,
    "dividends_annual": 0.0,
    "wages_annual": 0.0,
    "wages_through_year": 0,
    "social_security_owner_annual": 0.0,
    "social_security_spouse_annual": 0.0,
    "ss_cola_pct": 3.0,
    "gain_share_pct": 100.0,
    "tax_index_pct": 3.0,
}

V2_GROWTH_DEFAULTS = {
    "bitcoin": 8.0,
    "gold": 2.0,
    "equities": 6.0,
    "cash": 0.0,
    "strc_yield_pct": 10.0,
    "home": 2.0,
}

V2_VOLATILITY_DEFAULTS = {
    "bitcoin": 50.0,
    "gold": 15.0,
    "equities": 16.0,
    "cash": 0.0,
    "home": 5.0,
}

V2_MC_DEFAULTS = {
    "paths": 1000,
    "inflation_sd_pct": 2.0,
    "seed": 42,
}

# IRS Uniform Lifetime Table (SECURE 2.0: RMDs begin at age 75 for 1960+ cohorts)
RMD_DIVISORS = {
    75: 24.6, 76: 23.7, 77: 22.9, 78: 22.0, 79: 21.1, 80: 20.2,
    81: 19.4, 82: 18.5, 83: 17.7, 84: 16.8, 85: 16.0, 86: 15.2,
    87: 14.4, 88: 13.7, 89: 12.9, 90: 12.2, 91: 11.5, 92: 10.8,
    93: 10.1, 94: 9.5, 95: 8.9, 96: 8.4, 97: 7.8, 98: 7.3,
    99: 6.8, 100: 6.4, 101: 6.0, 102: 5.6, 103: 5.2, 104: 4.9,
    105: 4.6, 106: 4.3, 107: 4.1, 108: 3.9, 109: 3.7, 110: 3.5,
    111: 3.4, 112: 3.3, 113: 3.1, 114: 3.0, 115: 2.9, 116: 2.8,
    117: 2.7, 118: 2.5, 119: 2.3, 120: 2.0,
}


def rolling_horizon_end_age(age):
    """Rolling planning horizon end age: max(75, age + 20).
    Age 30 -> 75, 59 -> 79, 70 -> 90, 79 -> 99."""
    return max(75, int(age) + 20)


def _v2_float(val, default):
    v = _fnum(val)
    return float(default) if v is None else float(v)


def _v2_int(val, default):
    v = _fnum(val)
    return int(default) if v is None else int(round(v))


def normalize_dob(dob_val):
    """Normalize a DOB to 'YYYY-MM-DD' (or 'YYYY-MM') string, never a float."""
    if dob_val is None or isinstance(dob_val, bool):
        return ""
    if isinstance(dob_val, (int, float)):
        return ""
    s = _s(dob_val)
    if not s:
        return ""
    if "T" in s:
        s = s.split("T", 1)[0].strip()
    parts = s.split("-")
    if len(parts) == 3 and len(parts[0]) == 4 and all(p.isdigit() for p in parts):
        y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        if 1900 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
            return "%04d-%02d-%02d" % (y, m, d)
    if len(parts) == 2 and len(parts[0]) == 4 and all(p.isdigit() for p in parts):
        y, m = int(parts[0]), int(parts[1])
        if 1900 <= y <= 2100 and 1 <= m <= 12:
            return "%04d-%02d" % (y, m)
    return ""


def _parse_birth_year(dob_str):
    s = normalize_dob(dob_str) or _s(dob_str)
    if len(s) >= 4 and s[:4].isdigit():
        return int(s[:4])
    return None


def v2_settings_from_profile(prof):
    """Extract normalized Version 2 expense, tax, growth, volatility, and MC
    settings from a profile dict (with safe defaults and Travel migration)."""
    prof = prof or {}
    raw_exp = prof.get("expense_inputs") if isinstance(prof.get("expense_inputs"), dict) else {}
    raw_tax = prof.get("tax_inputs") if isinstance(prof.get("tax_inputs"), dict) else {}
    raw_gr = prof.get("growth_pct") if isinstance(prof.get("growth_pct"), dict) else {}
    raw_vol = prof.get("volatility_pct") if isinstance(prof.get("volatility_pct"), dict) else {}
    raw_mc = prof.get("monte_carlo") if isinstance(prof.get("monte_carlo"), dict) else {}

    fam = _v2_int(prof.get("family_size"), 2)
    if fam < 1:
        fam = 2

    raw_dobs = raw_exp.get("child_dobs")
    if isinstance(raw_dobs, str):
        child_dobs = [s.strip() for s in raw_dobs.split(",") if s.strip()]
    elif isinstance(raw_dobs, list):
        child_dobs = [_s(d) for d in raw_dobs if _s(d)]
    else:
        child_dobs = []

    mort_term = _v2_int(raw_exp.get("mortgage_term_years"), V2_EXPENSE_DEFAULTS["mortgage_term_years"])
    if mort_term not in (10, 15, 20, 30):
        mort_term = max(1, min(40, mort_term))

    # Travel migration rule (Iteration 8):
    # - Stored living == $60,000 with no travel_annual -> split $50,000 Living + $10,000 Travel (totals unchanged).
    # - Stored living != $60,000 with no travel_annual -> keep stored living, Travel $0 (never silently change totals).
    # - Fresh/empty expense_inputs -> Living $50,000 + Travel $10,000.
    has_travel = "travel_annual" in raw_exp and raw_exp.get("travel_annual") not in (None, "")
    has_living = "living_annual" in raw_exp and raw_exp.get("living_annual") not in (None, "")
    travel_migration_notice = ""
    if has_travel:
        living_val = _v2_float(raw_exp.get("living_annual"), V2_EXPENSE_DEFAULTS["living_annual"])
        travel_val = max(0.0, _v2_float(raw_exp.get("travel_annual"), 0.0))
    elif has_living:
        stored_living = _v2_float(raw_exp.get("living_annual"), V2_EXPENSE_DEFAULTS["living_annual"])
        if abs(stored_living - 60000.0) < 0.01:
            living_val = 50000.0
            travel_val = 10000.0
            travel_migration_notice = (
                "Migrated stored $60,000 Living into $50,000 Living + $10,000 Travel (totals unchanged)."
            )
        else:
            living_val = stored_living
            travel_val = 0.0
            travel_migration_notice = (
                "Travel expense category added ($0 default for existing plan — edit Travel in Expenses to set an amount)."
            )
    else:
        living_val = V2_EXPENSE_DEFAULTS["living_annual"]
        travel_val = V2_EXPENSE_DEFAULTS["travel_annual"]

    exp = {
        "living_annual": living_val,
        "travel_annual": travel_val,
        "child_dobs": child_dobs,
        "education_annual_per_child": _v2_float(
            raw_exp.get("education_annual_per_child"),
            V2_EXPENSE_DEFAULTS["education_annual_per_child"],
        ),
        "medical_per_person_monthly": _v2_float(
            raw_exp.get("medical_per_person_monthly"),
            V2_EXPENSE_DEFAULTS["medical_per_person_monthly"],
        ),
        "medical_persons": _v2_int(raw_exp.get("medical_persons"), fam),
        "property_tax_monthly": _v2_float(
            raw_exp.get("property_tax_monthly"),
            V2_EXPENSE_DEFAULTS["property_tax_monthly"],
        ),
        "mortgage_balance": max(
            0.0, _v2_float(raw_exp.get("mortgage_balance"), V2_EXPENSE_DEFAULTS["mortgage_balance"])
        ),
        "mortgage_original_balance": max(
            0.0, _v2_float(raw_exp.get("mortgage_original_balance"), V2_EXPENSE_DEFAULTS["mortgage_original_balance"])
        ),
        "mortgage_rate_pct": max(
            0.0, _v2_float(raw_exp.get("mortgage_rate_pct"), V2_EXPENSE_DEFAULTS["mortgage_rate_pct"])
        ),
        "mortgage_term_years": mort_term,
        "mortgage_start_year": max(
            0, _v2_int(raw_exp.get("mortgage_start_year"), V2_EXPENSE_DEFAULTS["mortgage_start_year"])
        ),
        "inflation_pct": _v2_float(raw_exp.get("inflation_pct"), V2_EXPENSE_DEFAULTS["inflation_pct"]),
    }

    ss_owner_default = _v2_float(prof.get("ss_owner_monthly"), 0.0) * 12.0
    ss_spouse_default = _v2_float(prof.get("ss_spouse_monthly"), 0.0) * 12.0
    raw_div_ov = raw_tax.get("dividends_override")
    div_ov_val = None
    if raw_div_ov not in (None, ""):
        dv = _fnum(raw_div_ov)
        if dv is not None and dv >= 0:
            div_ov_val = float(dv)
    div_annual_val = _v2_float(raw_tax.get("dividends_annual"), V2_TAX_DEFAULTS["dividends_annual"])
    div_source = "override" if div_ov_val is not None else "live"

    tax = {
        "pension_annual": _v2_float(raw_tax.get("pension_annual"), V2_TAX_DEFAULTS["pension_annual"]),
        "pension_cola_pct": _v2_float(raw_tax.get("pension_cola_pct"), V2_TAX_DEFAULTS["pension_cola_pct"]),
        "dividends_annual": div_ov_val if div_ov_val is not None else div_annual_val,
        "dividends_override": div_ov_val,
        "dividends_source": div_source,
        "wages_annual": _v2_float(raw_tax.get("wages_annual"), V2_TAX_DEFAULTS["wages_annual"]),
        "wages_through_year": _v2_int(raw_tax.get("wages_through_year"), V2_TAX_DEFAULTS["wages_through_year"]),
        "social_security_owner_annual": _v2_float(
            raw_tax.get("social_security_owner_annual"), ss_owner_default
        ),
        "social_security_spouse_annual": _v2_float(
            raw_tax.get("social_security_spouse_annual"), ss_spouse_default
        ),
        "ss_cola_pct": _v2_float(raw_tax.get("ss_cola_pct"), V2_TAX_DEFAULTS["ss_cola_pct"]),
        "gain_share_pct": max(
            0.0, min(100.0, _v2_float(raw_tax.get("gain_share_pct"), V2_TAX_DEFAULTS["gain_share_pct"]))
        ),
        "tax_index_pct": max(
            0.0, _v2_float(raw_tax.get("tax_index_pct"), V2_TAX_DEFAULTS["tax_index_pct"])
        ),
    }

    growth = {
        k: _v2_float(raw_gr.get(k), default) for k, default in V2_GROWTH_DEFAULTS.items()
    }
    vol = {
        k: max(0.0, _v2_float(raw_vol.get(k), default))
        for k, default in V2_VOLATILITY_DEFAULTS.items()
    }
    mc = {
        "paths": max(100, min(5000, _v2_int(raw_mc.get("paths"), V2_MC_DEFAULTS["paths"]))),
        "inflation_sd_pct": max(
            0.0, _v2_float(raw_mc.get("inflation_sd_pct"), V2_MC_DEFAULTS["inflation_sd_pct"])
        ),
        "seed": _v2_int(raw_mc.get("seed"), V2_MC_DEFAULTS["seed"]),
    }
    div_ov = normalize_dividend_overrides(prof.get("dividend_overrides"))
    return {
        "expense_inputs": exp,
        "tax_inputs": tax,
        "growth_pct": growth,
        "volatility_pct": vol,
        "monte_carlo": mc,
        "dividend_overrides": div_ov,
        "travel_migration_notice": travel_migration_notice,
    }


NON_DIVIDEND_TICKERS = frozenset({
    "TSLA",
    "GLD",
    "SLV",
    "IBIT",
    "TBIT",
    "BTC",
    "ETH",
})

DIVIDEND_DEFAULT_CHARACTER = {
    "VTI": "Qualified",
    "VTSAX": "Qualified",
    "VPU": "Qualified",
    "TOPT": "Qualified",
    "STRC": "ROC",
    "TSLA": "None",
    "GLD": "None",
    "SLV": "None",
    "IBIT": "None",
    "TBIT": "None",
    "BTC": "None",
    "ETH": "None",
}

DIVIDEND_VALID_CHARACTERS = ("Qualified", "Ordinary", "ROC", "None", "?")

DIVIDEND_EXCLUDED_ACCOUNT_TYPES = ("Traditional IRA", "Roth IRA", "HSA")

DIVIDEND_DECEMBER_WARNING = (
    "December distributions count in that year's MAGI — check before year-end gain sales."
)


def normalize_dividend_character(val):
    s = _s(val)
    if not s:
        return None
    low = s.casefold()
    if low in ("qualified", "qual"):
        return "Qualified"
    if low in ("ordinary", "ord", "non-qualified", "nonqualified"):
        return "Ordinary"
    if low in ("roc", "return of capital", "return_of_capital"):
        return "ROC"
    if low in ("none", "no dividend", "n/a", "—", "-"):
        return "None"
    if low == "?":
        return "?"
    return None


def normalize_dividend_overrides(raw):
    """Normalize {TICKER: {yield_pct, character}} overrides map cleanly."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        tk = _s(k).upper()
        if not tk or not isinstance(v, dict):
            continue
        entry = {}
        if "yield_pct" in v and v["yield_pct"] not in (None, ""):
            yv = _fnum(v["yield_pct"])
            if yv is not None and yv >= 0:
                entry["yield_pct"] = round(float(yv), 4)
        if "character" in v and v["character"] not in (None, ""):
            ch = normalize_dividend_character(v["character"])
            if ch is not None:
                entry["character"] = ch
        if entry:
            out[tk] = entry
    return out


def dividends_summary(lots, prices, prof=None, fetched_yields=None):
    """Compute annual dividend & distribution projection for taxable/non-IRA accounts.
    - Excludes Traditional IRA, Roth IRA, and HSA (dividends inside IRA/HSA are not MAGI).
    - Excludes Cash accounts / CASH_USD except when an explicit interest yield is known (>0).
    - Known non-payers (NON_DIVIDEND_TICKERS: TSLA, GLD, SLV, IBIT, TBIT, BTC, ETH) render
      character 'None', yield '—', annual '$0', yield_source 'none' (no badge, never '?').
    - Yield resolution: override > fetched yield; '?' only when fetch fails for a known/potential payer.
    - MAGI-countable subtotal = Qualified + Ordinary (ROC excluded)."""
    prof = prof or {}
    overrides = normalize_dividend_overrides(prof.get("dividend_overrides"))
    fy = {}
    if isinstance(fetched_yields, dict):
        for k, v in fetched_yields.items():
            if isinstance(v, (int, float)) and float(v) >= 0:
                fy[_s(k).upper()] = float(v)

    # Aggregate open taxable lots by (account, asset) case-insensitively
    agg = {}
    order = []
    excluded_ira_hsa_lots = 0
    for lot in open_lots(lots or []):
        sh = lot.get("shares")
        if sh is None or float(sh) <= 0:
            continue
        atype = normalize_account_type(lot.get("account_type"))
        if atype in DIVIDEND_EXCLUDED_ACCOUNT_TYPES:
            excluded_ira_hsa_lots += 1
            continue
        is_cash = is_cash_row(lot)
        asset_disp = CASH_ASSET if is_cash else _s(lot.get("asset")).upper()
        if is_cash or atype == "Cash":
            ov_c = overrides.get(asset_disp) or {}
            y_known = ov_c.get("yield_pct") if "yield_pct" in ov_c else fy.get(asset_disp)
            if y_known is None or float(y_known) <= 0:
                continue
        acct_disp = _s(lot.get("account")) or "(unnamed)"
        key = (norm_id(acct_disp), asset_disp)
        if key not in agg:
            agg[key] = {
                "ticker": asset_disp,
                "account": acct_disp,
                "bank": _s(lot.get("bank")),
                "account_type": atype,
                "is_cash": is_cash,
                "shares": 0.0,
            }
            order.append(key)
        agg[key]["shares"] += float(sh)

    rows = []
    annual_total = 0.0
    qualified_total = 0.0
    ordinary_total = 0.0
    roc_total = 0.0
    unknown_yield_count = 0

    for key in order:
        item = agg[key]
        tk = item["ticker"]
        sh = item["shares"]
        pr = 1.0 if item["is_cash"] else (
            prices.get(tk) if tk in (prices or {}) else None
        )
        val = (sh * float(pr)) if pr is not None else None

        ov = overrides.get(tk) or {}
        if item["is_cash"]:
            default_char = "Ordinary"
        elif tk in NON_DIVIDEND_TICKERS:
            default_char = "None"
        else:
            default_char = DIVIDEND_DEFAULT_CHARACTER.get(tk, "?")
        char = ov.get("character") or default_char
        char_overridden = "character" in ov

        yield_overridden = "yield_pct" in ov
        if yield_overridden:
            y_pct = float(ov["yield_pct"])
            y_source = "override"
        elif char == "None":
            y_pct = None
            y_source = "none"
        elif tk in fy:
            y_pct = float(fy[tk])
            y_source = "fetched"
        else:
            y_pct = None
            y_source = "missing"

        if char == "None" and not yield_overridden:
            annual_inc = 0.0
            yield_fmt = "—"
            annual_fmt = "$0"
        elif y_pct is None or val is None:
            annual_inc = None
            yield_fmt = "?" if y_pct is None else ("%.2f%%" % y_pct)
            annual_fmt = "?"
            unknown_yield_count += 1
        else:
            annual_inc = val * (y_pct / 100.0)
            yield_fmt = "%.2f%%" % y_pct
            annual_fmt = fmt_usd(annual_inc)
            annual_total += annual_inc
            if char == "Qualified":
                qualified_total += annual_inc
            elif char == "Ordinary":
                ordinary_total += annual_inc
            elif char == "ROC":
                roc_total += annual_inc

        rows.append({
            "ticker": tk,
            "account": item["account"],
            "bank": item["bank"],
            "account_type": item["account_type"],
            "shares": round(sh, 6),
            "price": float(pr) if pr is not None else None,
            "price_fmt": "$1" if item["is_cash"] else (
                ("$%.2f" % float(pr)) if pr is not None else "?"
            ),
            "value": round(val, 2) if val is not None else None,
            "value_fmt": fmt_usd(val) if val is not None else "?",
            "yield_pct": round(y_pct, 4) if y_pct is not None else None,
            "yield_fmt": yield_fmt,
            "yield_source": y_source,
            "yield_overridden": yield_overridden,
            "annual_income": round(annual_inc, 2) if annual_inc is not None else None,
            "annual_income_fmt": annual_fmt,
            "character": char,
            "character_overridden": char_overridden,
        })

    rows.sort(key=lambda r: (
        -(r["annual_income"] if r["annual_income"] is not None else -1.0),
        r["ticker"],
        r["account"],
    ))

    magi_countable = qualified_total + ordinary_total
    return {
        "rows": rows,
        "annual_total": round(annual_total, 2),
        "annual_total_fmt": fmt_usd(annual_total),
        "qualified_total": round(qualified_total, 2),
        "qualified_total_fmt": fmt_usd(qualified_total),
        "ordinary_total": round(ordinary_total, 2),
        "ordinary_total_fmt": fmt_usd(ordinary_total),
        "roc_total": round(roc_total, 2),
        "roc_total_fmt": fmt_usd(roc_total),
        "magi_countable_total": round(magi_countable, 2),
        "magi_countable_total_fmt": fmt_usd(magi_countable),
        "unknown_yield_count": unknown_yield_count,
        "excluded_ira_hsa_lots": excluded_ira_hsa_lots,
        "scope_note": (
            "Taxable accounts only — dividends inside Traditional IRA, Roth IRA, and HSA "
            "accounts are excluded because they do not count toward MAGI."
        ),
        "december_warning": DIVIDEND_DECEMBER_WARNING,
        "overrides": overrides,
    }


def export_settings_v2(prof):
    """Export machine-readable Version 2 settings JSON (exact schema matching
    sample-data/sample-settings.json)."""
    prof = prof or {}
    v2 = v2_settings_from_profile(prof)
    props = prof.get("properties") if isinstance(prof.get("properties"), list) else []
    primary = props[0] if props and isinstance(props[0], dict) else {}
    home_val = _fnum(primary.get("applied_value"))
    home_cost = _fnum(prof.get("home_purchase_price"))
    fam = _fnum(prof.get("family_size"))
    p_out = {
        "dob": normalize_dob(prof.get("date_of_birth")) or _s(prof.get("date_of_birth")),
        "family_size": int(fam) if fam is not None and fam >= 1 else "",
        "home_value": round(home_val) if home_val is not None else 0,
        "home_purchase_price": round(home_cost) if home_cost is not None else "",
    }
    if primary.get("address"):
        p_out["home_address"] = _s(primary.get("address"))
    if prof.get("magi_ceiling_annual") not in (None, ""):
        p_out["magi_ceiling_annual"] = round(float(prof["magi_ceiling_annual"]))
    if prof.get("other_annual_income"):
        p_out["other_annual_income"] = float(prof["other_annual_income"])
    if prof.get("other_realized_gains_current_year"):
        p_out["other_realized_gains_current_year"] = float(prof["other_realized_gains_current_year"])
    if prof.get("after65_agi_threshold") not in (None, ""):
        p_out["after65_agi_threshold"] = round(float(prof["after65_agi_threshold"]))
    if prof.get("cap_note"):
        p_out["cap_note"] = _s(prof.get("cap_note"))
    if prof.get("employer_medical_cover"):
        p_out["employer_medical_cover"] = True
    if prof.get("share_display_name"):
        p_out["share_display_name"] = _s(prof.get("share_display_name"))[:48]
    return {
        "format_version": 2,
        "profile": p_out,
        "expense_inputs": v2["expense_inputs"],
        "tax_inputs": v2["tax_inputs"],
        "growth_pct": v2["growth_pct"],
        "volatility_pct": v2["volatility_pct"],
        "monte_carlo": v2["monte_carlo"],
        "dividend_overrides": v2["dividend_overrides"],
    }


def _is_blank_import(val):
    return val is None or (isinstance(val, str) and val.strip() == "")


def import_settings_v2(existing_prof, data):
    """Validate and merge a Version 2 settings JSON dict into a copy of
    `existing_prof`. Never blanks existing non-empty values when incoming
    fields are null or empty strings. Returns (new_profile, summary_dict).
    Raises ValueError on invalid format_version or non-object payload."""
    if not isinstance(data, dict):
        raise ValueError("Settings JSON must be a JSON object.")
    fv = data.get("format_version")
    if fv != 2:
        raise ValueError("Unsupported settings format_version %r (expected 2)." % (fv,))

    prof = dict(PROFILE_DEFAULTS)
    if isinstance(existing_prof, dict):
        prof.update(existing_prof)

    p_in = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    if "share_display_name" in p_in and not _is_blank_import(p_in.get("share_display_name")):
        prof["share_display_name"] = _s(p_in.get("share_display_name"))[:48]
    if "dob" in p_in or "date_of_birth" in p_in:
        raw_dob = p_in.get("dob") if "dob" in p_in else p_in.get("date_of_birth")
        if not _is_blank_import(raw_dob):
            dob = normalize_dob(raw_dob)
            if not dob:
                raise ValueError("profile.dob must be YYYY-MM or YYYY-MM-DD.")
            prof["date_of_birth"] = dob
    if "family_size" in p_in and not _is_blank_import(p_in.get("family_size")):
        fs = _fnum(p_in.get("family_size"))
        if fs is not None and fs >= 1:
            prof["family_size"] = int(round(fs))
            if _is_blank_import(p_in.get("magi_ceiling_annual")):
                derived = magi_ceiling_for_family_size(prof["family_size"])
                if derived is not None and _is_blank_import(prof.get("magi_ceiling_annual")):
                    prof["magi_ceiling_annual"] = derived
    if "magi_ceiling_annual" in p_in and not _is_blank_import(p_in.get("magi_ceiling_annual")):
        mc = _fnum(p_in.get("magi_ceiling_annual"))
        if mc is not None:
            prof["magi_ceiling_annual"] = round(mc)
    if "other_annual_income" in p_in and not _is_blank_import(p_in.get("other_annual_income")):
        prof["other_annual_income"] = _v2_float(p_in.get("other_annual_income"), 0.0)
    if "other_realized_gains_current_year" in p_in and not _is_blank_import(p_in.get("other_realized_gains_current_year")):
        prof["other_realized_gains_current_year"] = _v2_float(
            p_in.get("other_realized_gains_current_year"), 0.0
        )
    if "after65_agi_threshold" in p_in and not _is_blank_import(p_in.get("after65_agi_threshold")):
        ag = _fnum(p_in.get("after65_agi_threshold"))
        if ag is not None:
            prof["after65_agi_threshold"] = round(ag)
    if "cap_note" in p_in and not _is_blank_import(p_in.get("cap_note")):
        prof["cap_note"] = _s(p_in.get("cap_note"))
    if "employer_medical_cover" in p_in and p_in.get("employer_medical_cover") is not None:
        prof["employer_medical_cover"] = bool(p_in.get("employer_medical_cover"))
    raw_hp = None
    for src_d in (p_in, data):
        if isinstance(src_d, dict):
            for hp_key in ("home_purchase_price", "home_cost", "purchase_price"):
                if hp_key in src_d and not _is_blank_import(src_d.get(hp_key)):
                    raw_hp = src_d.get(hp_key)
                    break
        if raw_hp is not None:
            break
    if raw_hp is not None:
        hp = _fnum(raw_hp)
        existing_hp = _fnum(prof.get("home_purchase_price")) or 0.0
        if hp is not None and hp > 0:
            prof["home_purchase_price"] = round(hp)
        elif existing_hp > 0:
            prof["home_purchase_price"] = round(existing_hp)
    elif _fnum(prof.get("home_purchase_price")) is not None and (_fnum(prof.get("home_purchase_price")) or 0.0) > 0:
        prof["home_purchase_price"] = round(_fnum(prof.get("home_purchase_price")))
    if "home_value" in p_in or "home_address" in p_in:
        props = prof.get("properties")
        if not isinstance(props, list) or not props:
            props = [{"address": "", "applied_value": 0, "last_estimate": None,
                      "last_source": "", "last_asof": ""}]
        primary = dict(props[0]) if isinstance(props[0], dict) else {}
        if "home_address" in p_in and not _is_blank_import(p_in.get("home_address")):
            primary["address"] = _s(p_in.get("home_address"))
        if "home_value" in p_in and not _is_blank_import(p_in.get("home_value")):
            hv = _fnum(p_in.get("home_value"))
            existing_hv = _fnum(primary.get("applied_value")) or 0.0
            if hv is not None and (hv > 0 or existing_hv <= 0):
                primary["applied_value"] = round(max(0.0, hv))
        props[0] = primary
        prof["properties"] = props

    for section_key in ("expense_inputs", "tax_inputs", "growth_pct", "volatility_pct", "monte_carlo"):
        if isinstance(data.get(section_key), dict):
            cur = dict(prof.get(section_key) or {})
            for k, v in data[section_key].items():
                if section_key == "tax_inputs" and k == "dividends_override" and v is None:
                    cur["dividends_override"] = None
                    continue
                if _is_blank_import(v):
                    continue
                cur[k] = v
            if section_key == "tax_inputs" and cur.get("dividends_source") == "live":
                cur["dividends_override"] = None
            prof[section_key] = cur

    if isinstance(data.get("dividend_overrides"), dict):
        cur_div = normalize_dividend_overrides(prof.get("dividend_overrides"))
        inc_div = normalize_dividend_overrides(data.get("dividend_overrides"))
        for tk, ov in inc_div.items():
            merged_ov = dict(cur_div.get(tk) or {})
            merged_ov.update(ov)
            cur_div[tk] = merged_ov
        prof["dividend_overrides"] = cur_div

    # Sync annual SS in tax_inputs <-> monthly SS in legacy profile fields
    tax_in = prof.get("tax_inputs") if isinstance(prof.get("tax_inputs"), dict) else {}
    if "social_security_owner_annual" in tax_in and not _is_blank_import(tax_in.get("social_security_owner_annual")):
        prof["ss_owner_monthly"] = round(_v2_float(tax_in.get("social_security_owner_annual"), 0.0) / 12.0, 2)
    if "social_security_spouse_annual" in tax_in and not _is_blank_import(tax_in.get("social_security_spouse_annual")):
        prof["ss_spouse_monthly"] = round(_v2_float(tax_in.get("social_security_spouse_annual"), 0.0) / 12.0, 2)

    prof["setup_saved"] = True
    normalized = v2_settings_from_profile(prof)
    prof.update(normalized)
    return prof, {
        "format_version": 2,
        "dob": prof.get("date_of_birth", ""),
        "family_size": prof.get("family_size", ""),
        "child_count": len(normalized["expense_inputs"]["child_dobs"]),
    }


def _progressive_tax(taxable_income, brackets):
    if taxable_income <= 0:
        return 0.0
    tax = 0.0
    prev = 0.0
    for cap, rate in brackets:
        if taxable_income <= prev:
            break
        slice_amt = min(taxable_income, cap) - prev
        if slice_amt > 0:
            tax += slice_amt * rate
        prev = cap
    return tax


def compute_year_tax(ordinary_income, ltcg_income, filing_married=True, inf_factor=1.0):
    """Informative-guess annual federal + California tax model (reconciled to Space):
    - Federal: standard deduction, ordinary brackets, and LTCG stacked on top
      (0% up to $98,900 MFJ / $49,450 Single indexed, then 15%, then 20%).
    - California: standard deduction + CA FTB brackets (CA taxes LTCG as ordinary).
    Thresholds scale by `inf_factor` so real brackets remain consistent."""
    ord_inc = max(0.0, float(ordinary_income or 0.0))
    cg_inc = max(0.0, float(ltcg_income or 0.0))
    if ord_inc + cg_inc <= 0:
        return 0.0
    f = max(1.0, float(inf_factor or 1.0))

    # Federal standard deduction
    fed_std = (30000.0 if filing_married else 15000.0) * f
    ord_after_ded = max(0.0, ord_inc - fed_std)
    rem_ded = max(0.0, fed_std - ord_inc)
    cg_taxable = max(0.0, cg_inc - rem_ded)

    if filing_married:
        fed_ord_brackets = [
            (23850.0 * f, 0.10), (96950.0 * f, 0.12), (206700.0 * f, 0.22),
            (394600.0 * f, 0.24), (501050.0 * f, 0.32), (751600.0 * f, 0.35),
            (float("inf"), 0.37),
        ]
        ltcg_0_cap = 98900.0 * f
        ltcg_15_cap = 600050.0 * f
        ca_std = 11080.0 * f
        ca_brackets = [
            (20824.0 * f, 0.01), (49368.0 * f, 0.02), (77918.0 * f, 0.04),
            (108162.0 * f, 0.06), (136700.0 * f, 0.08), (698274.0 * f, 0.093),
            (837922.0 * f, 0.103), (1396542.0 * f, 0.113), (float("inf"), 0.123),
        ]
    else:
        fed_ord_brackets = [
            (11925.0 * f, 0.10), (48475.0 * f, 0.12), (103350.0 * f, 0.22),
            (197300.0 * f, 0.24), (250525.0 * f, 0.32), (626350.0 * f, 0.35),
            (float("inf"), 0.37),
        ]
        ltcg_0_cap = 49450.0 * f
        ltcg_15_cap = 533400.0 * f
        ca_std = 5540.0 * f
        ca_brackets = [
            (10412.0 * f, 0.01), (24684.0 * f, 0.02), (38959.0 * f, 0.04),
            (54081.0 * f, 0.06), (68350.0 * f, 0.08), (349137.0 * f, 0.093),
            (418961.0 * f, 0.103), (698271.0 * f, 0.113), (float("inf"), 0.123),
        ]

    fed_ord_tax = _progressive_tax(ord_after_ded, fed_ord_brackets)

    # Federal LTCG stacked on top of taxable ordinary income
    fed_cg_tax = 0.0
    if cg_taxable > 0:
        stack_start = ord_after_ded
        stack_end = ord_after_ded + cg_taxable
        zero_part = max(0.0, min(stack_end, ltcg_0_cap) - stack_start)
        fifteen_start = max(stack_start, ltcg_0_cap)
        fifteen_part = max(0.0, min(stack_end, ltcg_15_cap) - fifteen_start)
        twenty_start = max(stack_start, ltcg_15_cap)
        twenty_part = max(0.0, stack_end - twenty_start)
        fed_cg_tax = zero_part * 0.0 + fifteen_part * 0.15 + twenty_part * 0.20

    # California taxes both ordinary income and capital gains at ordinary brackets
    ca_taxable = max(0.0, (ord_inc + cg_inc) - ca_std)
    ca_tax = _progressive_tax(ca_taxable, ca_brackets)
    return fed_ord_tax + fed_cg_tax + ca_tax


def _other_income_for_year(tax_in, year, age, t_index):
    """Compute annual other income components (cash credited against expenses)
    and their ordinary vs LTCG tax character."""
    pension = tax_in["pension_annual"] * ((1.0 + tax_in["pension_cola_pct"] / 100.0) ** t_index)
    dividends = tax_in["dividends_annual"]
    wages_end = tax_in["wages_through_year"]
    wages = (
        tax_in["wages_annual"]
        if (tax_in["wages_annual"] > 0 and age < 65 and (not wages_end or year <= wages_end))
        else 0.0
    )
    if age >= 65:
        ss_years = age - 65
        ss_base = tax_in["social_security_owner_annual"] + tax_in["social_security_spouse_annual"]
        ss = ss_base * ((1.0 + tax_in["ss_cola_pct"] / 100.0) ** ss_years)
    else:
        ss = 0.0
    total = pension + dividends + wages + ss
    # Ordinary portion (85% of SS taxable federally is a conservative upper-bound guess)
    ordinary_base = pension + wages + ss * 0.85
    ltcg_base = dividends  # qualified dividends taxed at LTCG rates
    return total, ordinary_base, ltcg_base, {
        "pension": pension, "dividends": dividends, "wages": wages, "ss": ss,
    }


def mortgage_amortization(balance, rate_pct, term_years, start_year):
    """Fixed-rate mortgage amortization schedule (payment fixed nominal, never
    inflated). Returns dict with monthly_payment, annual_payment, payoff_year,
    total_interest, term_previews (30/20/15/10), and by_year schedule."""
    bal = max(0.0, float(balance or 0.0))
    rate = max(0.0, float(rate_pct or 0.0))
    term = max(1, int(round(float(term_years or 30))))
    sy = int(start_year)

    def _monthly_pmt(b, r_pct, yrs):
        if b <= 0:
            return 0.0
        n = yrs * 12
        r = (r_pct / 100.0) / 12.0
        if r <= 0:
            return b / n
        f = (1.0 + r) ** n
        return b * (r * f) / (f - 1.0)

    term_previews = {
        str(t): round(_monthly_pmt(bal, rate, t), 2) for t in (30, 20, 15, 10)
    }
    if bal <= 0:
        return {
            "balance": 0.0,
            "rate_pct": rate,
            "term_years": term,
            "start_year": sy,
            "monthly_payment": 0.0,
            "annual_payment": 0.0,
            "payoff_year": None,
            "total_interest": 0.0,
            "term_previews": term_previews,
            "by_year": {},
        }

    pmt = _monthly_pmt(bal, rate, term)
    r_mo = (rate / 100.0) / 12.0
    rem = bal
    total_int = 0.0
    by_year = {}
    for yr_idx in range(term):
        yr = sy + yr_idx
        yr_pmt = 0.0
        yr_prin = 0.0
        yr_int = 0.0
        for _ in range(12):
            if rem <= 1e-6:
                break
            interest = rem * r_mo
            prin = min(rem, pmt - interest)
            if prin < 0:
                prin = 0.0
            actual_pmt = prin + interest
            rem = max(0.0, rem - prin)
            yr_pmt += actual_pmt
            yr_prin += prin
            yr_int += interest
            total_int += interest
        by_year[yr] = {
            "payment": yr_pmt,
            "principal": yr_prin,
            "interest": yr_int,
            "ending_balance": rem,
        }
    return {
        "balance": round(bal, 2),
        "rate_pct": rate,
        "term_years": term,
        "start_year": sy,
        "monthly_payment": round(pmt, 2),
        "annual_payment": round(pmt * 12.0, 2),
        "payoff_year": sy + term - 1,
        "total_interest": round(total_int),
        "term_previews": term_previews,
        "by_year": by_year,
    }


def _pool_balances(lots, prices):
    """Split live liquid holdings into taxable/non-IRA pool vs IRA pool."""
    taxable = 0.0
    ira = 0.0
    for lot in lots or []:
        if lot.get("sold_date"):
            continue
        sh = lot.get("shares") or 0.0
        if sh <= 0:
            continue
        asset = _s(lot.get("asset"))
        asset_u = norm_id(asset).upper()
        pr = 1.0 if is_cash_row(lot) else (prices.get(asset) if asset in prices else prices.get(asset_u))
        if pr is None:
            continue
        val = float(sh) * float(pr)
        atype = normalize_account_type(lot.get("account_type"))
        if atype in ("Traditional IRA", "Roth IRA"):
            ira += val
        else:
            taxable += val
    return taxable, ira


def _cash_bucket_strc_split(lots, prices):
    """Return (strc_value, cash_bucket_total) over open lots in Cash & cash-like."""
    strc_val = 0.0
    cash_total = 0.0
    for lot in lots or []:
        if lot.get("sold_date"):
            continue
        sh = lot.get("shares") or 0.0
        if sh <= 0:
            continue
        asset = _s(lot.get("asset"))
        asset_u = norm_id(asset).upper()
        is_cash = is_cash_row(lot)
        bucket = "Cash & cash-like" if is_cash else TICKER_BUCKET.get(asset_u, "Equities")
        if bucket != "Cash & cash-like":
            continue
        pr = 1.0 if is_cash else (prices.get(asset) if asset in prices else prices.get(asset_u))
        if pr is None:
            continue
        val = float(sh) * float(pr)
        cash_total += val
        if asset_u == "STRC":
            strc_val += val
    return strc_val, cash_total


def _resolve_effective_dividends(tax_in, live_dividends=None):
    """Single-source dividends resolution:
    - Manual override (tax_in['dividends_override'] is not None) wins -> ('override', val)
    - Else if live_dividends is provided -> ('live', round(float(live_dividends), 2))
    - Else fallback to tax_in['dividends_annual'] ('override' if > 0 else 'live')."""
    ov = tax_in.get("dividends_override")
    if ov is not None:
        return "override", float(ov)
    if live_dividends is not None:
        return "live", round(float(live_dividends), 2)
    legacy = float(tax_in.get("dividends_annual") or 0.0)
    return ("override" if legacy > 0 else "live"), legacy


def _simulate_projection_years(
    prof,
    lots=None,
    prices=None,
    home_value=0.0,
    today=None,
    max_age=None,
    live_dividends=None,
):
    """Single shared year-by-year engine for both Expense Projection and
    Capacity Projection over rolling horizon max(75, age + 20):
    - 6 expense buckets (5 inflated: Living, Travel, Education, Medical till 65,
      Property tax + 1 fixed nominal: Mortgage)
    - Other income (_other_income_for_year, SS 85% taxable, single-source dividends)
    - Prior year-end IRA saved pre-growth (IRS RMD basis); pools grow at blended
      liquid growth before draw
    - Mandatory RMD starting at age 75 (Uniform Lifetime Table to 120)
    - Taxable-first draw order; fixed-point compute_year_tax(ord_base + from_ira,
      ltcg_base + from_taxable * gain_share); surplus reinvested in taxable
    - One Net Draw definition: net_draw = max(0, round(buckets) + round(tax) - round(other_income))
      with gross_total = expenses_incl_tax = round(buckets) + round(tax) footing exact."""
    today = today or datetime.date.today()
    prof = prof or {}
    v2 = v2_settings_from_profile(prof)
    exp_in = v2["expense_inputs"]
    tax_in_raw = v2["tax_inputs"]
    growth = v2["growth_pct"]
    vol = v2["volatility_pct"]
    mc = v2["monte_carlo"]

    div_source, div_effective = _resolve_effective_dividends(tax_in_raw, live_dividends=live_dividends)
    tax_in = dict(tax_in_raw)
    tax_in["dividends_annual"] = div_effective
    tax_in["dividends_source"] = div_source
    if live_dividends is not None:
        tax_in["dividends_live"] = round(float(live_dividends), 2)

    by = _parse_birth_year(prof.get("date_of_birth"))
    dob_assumed = by is None
    start_year = today.year + 1
    start_age = 50 if by is None else max(18, start_year - by)
    if max_age is None:
        max_age = rolling_horizon_end_age(start_age)
    elif start_age > max_age:
        max_age = start_age

    fam = _v2_int(prof.get("family_size"), 2)
    filing_married = fam >= 2
    inf_rate = exp_in["inflation_pct"] / 100.0
    tax_index_rate = tax_in["tax_index_pct"] / 100.0
    gain_share = tax_in["gain_share_pct"] / 100.0
    child_birth_years = [
        y for y in (_parse_birth_year(d) for d in exp_in["child_dobs"]) if y is not None
    ]

    mort_start = exp_in["mortgage_start_year"] or start_year
    mort = mortgage_amortization(
        exp_in["mortgage_balance"],
        exp_in["mortgage_rate_pct"],
        exp_in["mortgage_term_years"],
        mort_start,
    )
    mort_by_year = mort["by_year"]

    has_pools = lots is not None
    if has_pools:
        taxable_pool, ira_pool = _pool_balances(lots, prices or {})
        strc_val, cash_bucket_total = _cash_bucket_strc_split(lots, prices or {})
    else:
        taxable_pool, ira_pool = 0.0, 0.0
        strc_val, cash_bucket_total = 0.0, 0.0
    home = max(0.0, float(home_value or 0.0))

    # Cash bucket effective growth: STRC portion earns editable ROC assumption, idle cash earns cash rate
    strc_share = (strc_val / cash_bucket_total) if cash_bucket_total > 0 else 0.0
    strc_yield = growth.get("strc_yield_pct", 10.0) / 100.0
    idle_cash_rate = growth["cash"] / 100.0
    effective_cash_growth = strc_share * strc_yield + (1.0 - strc_share) * idle_cash_rate

    # STANDARD liquid weights (15:15:35:15 over 80% liquid)
    liq_w = {"bitcoin": 15.0 / 80.0, "gold": 15.0 / 80.0, "equities": 35.0 / 80.0, "cash": 15.0 / 80.0}
    blended_liq_growth = (
        liq_w["bitcoin"] * (growth["bitcoin"] / 100.0)
        + liq_w["gold"] * (growth["gold"] / 100.0)
        + liq_w["equities"] * (growth["equities"] / 100.0)
        + liq_w["cash"] * effective_cash_growth
    )
    home_growth = growth["home"] / 100.0

    start_taxable = taxable_pool
    start_ira = ira_pool
    start_home = home
    prior_year_end_ira = ira_pool
    depleted_age = None

    rows = []
    tot_living = tot_travel = tot_edu = tot_med = tot_mort = tot_prop = tot_other = tot_tax = tot_net = 0

    for t in range(0, max_age - start_age + 1):
        year = start_year + t
        age = start_age + t
        inf = (1.0 + inf_rate) ** t
        tax_inf = (1.0 + tax_index_rate) ** t

        living = exp_in["living_annual"] * inf
        travel = exp_in["travel_annual"] * inf
        edu_kids = sum(1 for cby in child_birth_years if 18 <= (year - cby) <= 21)
        education = edu_kids * exp_in["education_annual_per_child"] * inf
        medical = (
            0.0 if age >= 65
            else exp_in["medical_per_person_monthly"] * 12.0 * exp_in["medical_persons"] * inf
        )
        # Mortgage payment is fixed nominal — NEVER inflated
        m_yr = mort_by_year.get(year)
        mortgage = float(m_yr["payment"]) if m_yr else 0.0
        if m_yr:
            mort_rem_bal = float(m_yr["ending_balance"])
        elif mort["balance"] > 0 and year < mort["start_year"]:
            mort_rem_bal = float(mort["balance"])
        else:
            mort_rem_bal = 0.0

        prop_tax = exp_in["property_tax_monthly"] * 12.0 * inf

        r_living = round(living)
        r_travel = round(travel)
        r_edu = round(education)
        r_med = round(medical)
        r_mort = round(mortgage)
        r_prop = round(prop_tax)
        r_buckets = r_living + r_travel + r_edu + r_med + r_mort + r_prop
        buckets_total = float(r_buckets)

        other_inc, ord_base, ltcg_base, _inc_parts = _other_income_for_year(tax_in, year, age, t)

        # Save prior year-end IRA balance BEFORE current-year growth (IRS RMD basis)
        rmd_basis_ira = prior_year_end_ira

        if has_pools:
            taxable_pool *= (1.0 + blended_liq_growth)
            ira_pool *= (1.0 + blended_liq_growth)
            home *= (1.0 + home_growth)

        # Mandatory RMD from IRA starting at age 75 on prior year-end IRA balance (IRS basis)
        rmd = 0.0
        if has_pools and age >= 75 and rmd_basis_ira > 0 and ira_pool > 0:
            divisor = RMD_DIVISORS.get(age, 2.0)
            rmd = min(ira_pool, rmd_basis_ira / divisor)

        # Single fixed-point solve for tax + draw split (taxable first, IRA only after taxable exhausted or via RMD)
        from_taxable = 0.0
        from_ira = rmd
        tax = 0.0
        for _ in range(10):
            total_outflow = buckets_total + tax
            net_need_after_other = total_outflow - other_inc
            if net_need_after_other <= rmd:
                from_ira = rmd
                from_taxable = 0.0
            else:
                rem = net_need_after_other - rmd
                if has_pools:
                    from_taxable = min(taxable_pool, rem)
                    shortfall = rem - from_taxable
                    extra_ira = min(max(0.0, ira_pool - rmd), shortfall)
                else:
                    from_taxable = rem
                    extra_ira = 0.0
                from_ira = rmd + extra_ira
            new_tax = compute_year_tax(
                ord_base + from_ira,
                ltcg_base + from_taxable * gain_share,
                filing_married=filing_married,
                inf_factor=tax_inf,
            )
            if abs(new_tax - tax) < 0.5:
                tax = new_tax
                break
            tax = new_tax

        if has_pools:
            taxable_pool = max(0.0, taxable_pool - from_taxable)
            ira_pool = max(0.0, ira_pool - from_ira)
            prior_year_end_ira = ira_pool
            surplus = (other_inc + from_ira + from_taxable) - (buckets_total + tax)
            if surplus > 0:
                taxable_pool += surplus

        liquid = taxable_pool + ira_pool
        if has_pools and liquid <= 0.01 and depleted_age is None:
            depleted_age = age

        fed_std_y = (30000.0 if filing_married else 15000.0) * tax_inf
        ltcg_0_y = (98900.0 if filing_married else 49450.0) * tax_inf
        ord_taxable_y = max(0.0, (ord_base + from_ira) - fed_std_y)
        rem_std_y = max(0.0, fed_std_y - (ord_base + from_ira))
        ltcg_0_room = max(0.0, (ltcg_0_y - ord_taxable_y) + rem_std_y - ltcg_base)

        r_other = round(other_inc)
        r_tax = round(tax)
        r_gross = r_buckets + r_tax
        r_net_draw = max(0, r_buckets + r_tax - r_other)

        tot_living += r_living
        tot_travel += r_travel
        tot_edu += r_edu
        tot_med += r_med
        tot_mort += r_mort
        tot_prop += r_prop
        tot_other += r_other
        tot_tax += r_tax
        tot_net += r_net_draw

        rows.append({
            "year": year,
            "age": age,
            "is_65": age == 65,
            "inf_factor": round(inf, 6),
            "tax_inf_factor": round(tax_inf, 6),
            "living": r_living,
            "travel": r_travel,
            "education": r_edu,
            "medical": r_med,
            "mortgage": r_mort,
            "mortgage_balance": round(mort_rem_bal),
            "property_tax": r_prop,
            "buckets_total": r_buckets,
            "other_income": r_other,
            "tax": r_tax,
            "gross_total": r_gross,
            "expenses_incl_tax": r_gross,
            "net_total": r_net_draw,
            "net_draw": r_net_draw,
            "from_taxable": round(from_taxable),
            "from_ira": round(from_ira),
            "rmd": round(rmd) if (has_pools and age >= 75) else None,
            "rmd_basis_ira": round(rmd_basis_ira) if (has_pools and age >= 75) else None,
            "ltcg_0pct_room": round(ltcg_0_room),
            "taxable_end": round(taxable_pool),
            "ira_end": round(ira_pool),
            "liquid": round(liquid),
            "home": round(home),
            "net_worth": round(liquid + home - mort_rem_bal),
        })

    return {
        "v2": v2,
        "exp_in": exp_in,
        "tax_in": tax_in,
        "growth": growth,
        "vol": vol,
        "mc": mc,
        "mort": mort,
        "start_year": start_year,
        "start_age": start_age,
        "end_age": max_age,
        "dob_assumed": dob_assumed,
        "filing_married": filing_married,
        "inf_rate": inf_rate,
        "start_taxable": start_taxable,
        "start_ira": start_ira,
        "start_home": start_home,
        "strc_val": strc_val,
        "cash_bucket_total": cash_bucket_total,
        "strc_share": strc_share,
        "effective_cash_growth": effective_cash_growth,
        "blended_liq_growth": blended_liq_growth,
        "depleted_age": depleted_age,
        "div_source": div_source,
        "div_effective": div_effective,
        "totals": {
            "living": tot_living,
            "travel": tot_travel,
            "education": tot_edu,
            "medical": tot_med,
            "mortgage": tot_mort,
            "property_tax": tot_prop,
            "other_income": tot_other,
            "tax": tot_tax,
            "net_total": tot_net,
        },
        "rows": rows,
    }


def expense_projection(
    prof,
    today=None,
    max_age=None,
    lots=None,
    prices=None,
    home_value=0.0,
    live_dividends=None,
    _sim=None,
):
    """Year-by-year Expense Projection over rolling horizon max(75, age + 20)
    built from the single shared _simulate_projection_years engine."""
    sim = _sim or _simulate_projection_years(
        prof,
        lots=lots,
        prices=prices,
        home_value=home_value,
        today=today,
        max_age=max_age,
        live_dividends=live_dividends,
    )
    rows = sim["rows"]
    exp_in = sim["exp_in"]
    tax_in = sim["tax_in"]
    mort = sim["mort"]
    return {
        "start_year": sim["start_year"],
        "end_year": rows[-1]["year"] if rows else sim["start_year"],
        "start_age": sim["start_age"],
        "end_age": sim["end_age"],
        "dob_assumed": sim["dob_assumed"],
        "filing_status": "Married Filing Jointly" if sim["filing_married"] else "Single",
        "inflation_pct": exp_in["inflation_pct"],
        "tax_index_pct": tax_in["tax_index_pct"],
        "dividends_source": sim["div_source"],
        "dividends_effective": sim["div_effective"],
        "travel_migration_notice": sim["v2"].get("travel_migration_notice", ""),
        "inputs": exp_in,
        "tax_inputs": tax_in,
        "mortgage_summary": {
            "balance": mort["balance"],
            "rate_pct": mort["rate_pct"],
            "term_years": mort["term_years"],
            "start_year": mort["start_year"],
            "monthly_payment": mort["monthly_payment"],
            "annual_payment": mort["annual_payment"],
            "payoff_year": mort["payoff_year"],
            "total_interest": mort["total_interest"],
            "term_previews": mort["term_previews"],
            "arm_note": "ARM (5/7/10 yr fixed then adjusts): rate adjustments are not modeled; fixed-rate P&I shown.",
        },
        "rows": rows,
        "totals": sim["totals"],
        "first_year": rows[0] if rows else None,
        "age_65_row": next((r for r in rows if r["is_65"]), None),
    }


def capacity_projection(
    lots,
    prices,
    home_value,
    prof,
    today=None,
    max_age=None,
    live_dividends=None,
    _sim=None,
):
    """Deterministic Capacity Projection over rolling horizon max(75, age + 20)
    built from the single shared _simulate_projection_years engine."""
    sim = _sim or _simulate_projection_years(
        prof,
        lots=lots if lots is not None else [],
        prices=prices,
        home_value=home_value,
        today=today,
        max_age=max_age,
        live_dividends=live_dividends,
    )
    rows = sim["rows"]
    exp_in = sim["exp_in"]
    tax_in = sim["tax_in"]
    growth = sim["growth"]
    vol = sim["vol"]
    mc = sim["mc"]
    filing_married = sim["filing_married"]
    inf_rate = sim["inf_rate"]

    years_span = max(0, len(rows) - 1)
    discount = (1.0 + inf_rate) ** years_span
    final = rows[-1] if rows else {"liquid": 0, "home": round(sim["start_home"]), "net_worth": round(sim["start_home"])}
    liq_nom = float(final["liquid"])
    liq_real = liq_nom / discount if discount > 0 else liq_nom
    nw_nom = float(final["net_worth"])
    nw_real = nw_nom / discount if discount > 0 else nw_nom

    return {
        "start_liquid": round(sim["start_taxable"] + sim["start_ira"]),
        "start_taxable": round(sim["start_taxable"]),
        "start_ira": round(sim["start_ira"]),
        "start_home": round(sim["start_home"]),
        "strc_value": round(sim["strc_val"]),
        "cash_bucket_total": round(sim["cash_bucket_total"]),
        "strc_share_pct": round(sim["strc_share"] * 100.0, 1),
        "strc_yield_pct": growth.get("strc_yield_pct", 10.0),
        "strc_yield_label": "Assumption",
        "effective_cash_growth_pct": round(sim["effective_cash_growth"] * 100.0, 2),
        "blended_liquid_growth_pct": round(sim["blended_liq_growth"] * 100.0, 2),
        "dividends_source": sim["div_source"],
        "dividends_effective": sim["div_effective"],
        "growth_pct": growth,
        "volatility_pct": vol,
        "monte_carlo": mc,
        "inflation_pct": exp_in["inflation_pct"],
        "tax_index_pct": tax_in["tax_index_pct"],
        "rmd_basis": "RMD on prior year-end IRA balance (IRS basis)",
        "start_age": sim["start_age"],
        "end_age": sim["end_age"],
        "horizon_age": sim["end_age"],
        "end_year": rows[-1]["year"] if rows else sim["start_year"],
        "liquid_at_horizon_nominal": round(liq_nom),
        "liquid_at_horizon_real": round(liq_real),
        "net_worth_at_horizon_nominal": round(nw_nom),
        "net_worth_at_horizon_real": round(nw_real),
        "liquid_at_80_nominal": round(liq_nom),
        "liquid_at_80_real": round(liq_real),
        "net_worth_at_80_nominal": round(nw_nom),
        "net_worth_at_80_real": round(nw_real),
        "depleted_age": sim["depleted_age"],
        "withdrawal_plan": {
            "order": "Taxable first; IRA pushed to age 75+ RMD only",
            "rmd_basis": "RMD on prior year-end IRA balance (IRS basis)",
            "tax_index_pct": tax_in["tax_index_pct"],
            "fed_0pct_ltcg_threshold_base": 98900 if filing_married else 49450,
            "fed_std_deduction_base": 30000 if filing_married else 15000,
            "medical_policy": "Medi-Cal is opportunistic — never constrains living.",
            "summary": (
                "Taxable-first; IRA pushed to age 75+ RMD only — RMD on prior year-end IRA balance (IRS basis). "
                "Cap yearly realized LTCG at the 0% federal band (~$98,900 taxable MFJ, "
                "indexed at tax_index_pct, above ~$30,000 standard deduction) as long as possible. "
                "Medi-Cal is opportunistic and never constrains living."
            ),
        },
        "rows": rows,
    }


FI_DEFINITION = "FI is when you are able to support yourself without a full-time paying job."


def true_cash_non_ira(lots):
    """True cash balance: CASH_USD held in non-IRA accounts (bank/Cash/Taxable/HSA).
    Equities, STRC, and IRA cash are excluded."""
    total = 0.0
    for lot in lots or []:
        if lot.get("sold_date"):
            continue
        if not is_cash_row(lot):
            continue
        sh = lot.get("shares") or 0.0
        if sh <= 0:
            continue
        atype = normalize_account_type(lot.get("account_type"))
        if atype in LOCKED_TYPES:
            continue
        total += float(sh)
    return total


def fi_score(
    exp_proj,
    cap_proj,
    liquidity_lt=0.0,
    drift_pp=None,
    true_cash=None,
    lots=None,
    profile=None,
    dividends_magi_countable=0.0,  # kept for signature compatibility; unused in v2 iter10
):
    """Deterministic Financial Independence Score (0–100) matching Space formulas.

    FI definition: "FI is when you are able to support yourself without a full time paying job."

    Order & weights (total 100):
      1. Living & groceries (20) — funded fraction over rolling horizon max(75, age+20)
      2. Medical (15)            — funded fraction till age 65
      3. Mortgage (15)           — full remaining obligation funded (past horizon if needed), not paid fraction
      4. Education (10)          — full remaining college obligation funded (past horizon if needed)
      5. Cash flow (10)          — min(1, true_cash_non_ira / next_year_net) * 10
      6. Liquidity (5)           — min(1, (available_now / next_year_net) / 5) * 5 (incl. travel)
      7. Allocation / drift (10) — 0pp = 5, +5pp = 10, -5pp = 0 (linear clamped)
      8. Tax (5)                 — funded fraction over rolling horizon
      9. Property tax (5)        — funded fraction over rolling horizon
     10. Travel (5)              — funded fraction over rolling horizon

    Two-pass pro-rata pool timing:
      Pass 1 (pre-65): non-IRA pool (Taxable + Cash + HSA + PV other income pre-65) vs pre-65 claims.
      Pass 2 (post-65): IRA pool (Trad + Roth + PV other income 65+) + non-IRA surplus vs post-65 claims.
      Item funded fraction = min(1, (pre65 * r1 + post65 * r2) / (pre65 + post65)); zero need = full.

    Verdict bands: 90+ FI Achieved, 75+ On Track, 60+ Building, <60 At Risk.
    """
    settings = v2_settings_from_profile(profile or {})
    exp_in = settings["expense_inputs"]
    rows = (exp_proj or {}).get("rows") or []
    start_year = int((exp_proj or {}).get("start_year") or (rows[0]["year"] if rows else datetime.date.today().year + 1))
    start_age = int((exp_proj or {}).get("start_age") or (rows[0]["age"] if rows else 50))
    end_age = int((exp_proj or {}).get("end_age") or (rows[-1]["age"] if rows else rolling_horizon_end_age(start_age)))

    blended_pct = float((cap_proj or {}).get("blended_liquid_growth_pct") or 5.0)
    r = max(0.0, blended_pct / 100.0)
    inf_rate = float(exp_in.get("inflation_pct") if exp_in.get("inflation_pct") is not None else 6.0) / 100.0

    # Pool balances: prefer explicit cap_proj pools, fall back to liquidity_lt / start_liquid
    if cap_proj and cap_proj.get("start_taxable") is not None:
        start_non_ira = max(0.0, float(cap_proj.get("start_taxable") or 0.0))
        start_ira = max(0.0, float(cap_proj.get("start_ira") or 0.0))
    else:
        total_liq = max(0.0, float((cap_proj or {}).get("start_liquid") or 0.0))
        start_non_ira = max(0.0, float(liquidity_lt or 0.0)) if liquidity_lt else total_liq
        start_ira = max(0.0, total_liq - start_non_ira)

    # Claims split into pre-65 and post-65 PV (first year undiscounted: t=0 -> disc=1)
    funded_keys = ("living", "medical", "mortgage", "education", "tax", "property_tax", "travel")
    pre65 = {k: 0.0 for k in funded_keys}
    post65 = {k: 0.0 for k in funded_keys}
    pv_other_pre65 = 0.0
    pv_other_post65 = 0.0

    # Horizon-bounded buckets + other income from expense_projection rows.
    # Tax claim aligns to Capacity projection yearly tax (incl. IRA draws & RMDs)
    # when cap_proj rows are available, falling back to expense_projection tax.
    cap_rows = list((cap_proj or {}).get("rows") or [])
    for idx, row in enumerate(rows):
        disc = (1.0 + r) ** idx
        age = int(row.get("age") or (start_age + idx))
        target = pre65 if age < 65 else post65
        for k in ("living", "medical", "property_tax", "travel"):
            target[k] += max(0.0, float(row.get(k) or 0.0)) / disc
        cap_tax = cap_rows[idx].get("tax") if idx < len(cap_rows) and isinstance(cap_rows[idx], dict) else None
        yr_tax = cap_tax if cap_tax is not None else row.get("tax")
        target["tax"] += max(0.0, float(yr_tax or 0.0)) / disc
        other_pv = max(0.0, float(row.get("other_income") or 0.0)) / disc
        if age < 65:
            pv_other_pre65 += other_pv
        else:
            pv_other_post65 += other_pv

    # Mortgage: full remaining obligation (even past horizon)
    mort_bal = max(0.0, float(exp_in.get("mortgage_balance") or 0.0))
    if mort_bal > 0.01:
        mort_start = int(exp_in.get("mortgage_start_year") or start_year)
        mort = mortgage_amortization(
            mort_bal,
            float(exp_in.get("mortgage_rate_pct") if exp_in.get("mortgage_rate_pct") is not None else 6.5),
            int(exp_in.get("mortgage_term_years") or 30),
            mort_start,
        )
        for y, m_yr in sorted((mort.get("by_year") or {}).items()):
            if y < start_year:
                continue
            t = y - start_year
            age = start_age + t
            disc = (1.0 + r) ** t
            pv = max(0.0, float(m_yr.get("payment") or 0.0)) / disc
            if age < 65:
                pre65["mortgage"] += pv
            else:
                post65["mortgage"] += pv
    else:
        # Fallback if synthetic rows carry mortgage without profile expense_inputs
        for idx, row in enumerate(rows):
            m_val = max(0.0, float(row.get("mortgage") or 0.0))
            if m_val > 0:
                disc = (1.0 + r) ** idx
                age = int(row.get("age") or (start_age + idx))
                (pre65 if age < 65 else post65)["mortgage"] += m_val / disc

    # Education: full remaining college obligation (even past horizon)
    child_birth_years = [
        y for y in (_parse_birth_year(d) for d in (exp_in.get("child_dobs") or [])) if y is not None
    ]
    edu_per_child = max(0.0, float(exp_in.get("education_annual_per_child") or 0.0))
    if child_birth_years and edu_per_child > 0:
        for cby in child_birth_years:
            for college_age in (18, 19, 20, 21):
                y = cby + college_age
                if y < start_year:
                    continue
                t = y - start_year
                age = start_age + t
                cost = edu_per_child * ((1.0 + inf_rate) ** t)
                disc = (1.0 + r) ** t
                pv = cost / disc
                if age < 65:
                    pre65["education"] += pv
                else:
                    post65["education"] += pv
    else:
        # Fallback if synthetic rows carry education without child_dobs
        for idx, row in enumerate(rows):
            e_val = max(0.0, float(row.get("education") or 0.0))
            if e_val > 0:
                disc = (1.0 + r) ** idx
                age = int(row.get("age") or (start_age + idx))
                (pre65 if age < 65 else post65)["education"] += e_val / disc

    # Two-pass pro-rata pool allocation
    pre65_need = sum(pre65.values())
    non_ira_pool = start_non_ira + pv_other_pre65
    r1 = 1.0 if pre65_need <= 0.01 else max(0.0, min(1.0, non_ira_pool / pre65_need))
    non_ira_surplus = max(0.0, non_ira_pool - pre65_need)

    post65_need = sum(post65.values())
    post65_pool = start_ira + pv_other_post65 + non_ira_surplus
    r2 = 1.0 if post65_need <= 0.01 else max(0.0, min(1.0, post65_pool / post65_need))

    def _funded_item(name, key, weight, basis_label, zero_why):
        p_pre = pre65[key]
        p_post = post65[key]
        total_pv = p_pre + p_post
        if total_pv <= 0.01:
            return {
                "name": name,
                "weight": weight,
                "points": float(weight),
                "pct": 100.0,
                "pv": 0,
                "why": zero_why,
            }
        frac = max(0.0, min(1.0, (p_pre * r1 + p_post * r2) / total_pv))
        pct = round(frac * 100.0, 1)
        pts = float(weight) if frac >= 0.9999 else round(frac * weight, 1)
        if frac >= 0.9999:
            pct = 100.0
        why = "%s — PV %s, funded %.0f%%" % (basis_label, fmt_usd(total_pv), pct)
        return {
            "name": name,
            "weight": weight,
            "points": pts,
            "pct": pct,
            "pv": round(total_pv),
            "why": why,
        }

    # Next year's net funding need: read net_total (fallback net_draw), never net_from_portfolio
    first_row = rows[0] if rows else {}
    next_year_net = float(
        first_row.get("net_total")
        if first_row.get("net_total") is not None
        else (first_row.get("net_draw") or 0.0)
    )

    # 1. Living & groceries (20)
    item_living = _funded_item(
        "Living & groceries",
        "living",
        20,
        "Funded to age %d" % end_age,
        "No living expense remaining — funded 100%",
    )
    # 2. Medical (15)
    item_medical = _funded_item(
        "Medical",
        "medical",
        15,
        "Funded until 65",
        "No pre-65 medical remaining — funded 100%",
    )
    # 3. Mortgage (15) — full remaining obligation funded (not paid fraction)
    item_mortgage = _funded_item(
        "Mortgage",
        "mortgage",
        15,
        "Fully funded (not paid fraction)",
        "No mortgage — fully funded",
    )
    # 4. Education (10) — full remaining college obligation funded
    item_education = _funded_item(
        "Education",
        "education",
        10,
        "Fully funded remaining college",
        "No college cost remaining — fully funded",
    )

    # 5. Cash flow (10) — true cash (CASH_USD bank/non-IRA only) vs next year's net funding
    if true_cash is None:
        tc_val = true_cash_non_ira(lots) if lots is not None else 0.0
    else:
        tc_val = max(0.0, float(true_cash))
    if next_year_net <= 0.01:
        cf_pts, cf_pct = 10.0, 100.0
        cf_why = (
            "Other income covers next year — true cash %s "
            "(bank + non-IRA CASH_USD only; equities/STRC excluded)" % fmt_usd(tc_val)
        )
    else:
        cf_ratio = tc_val / next_year_net
        cf_frac = max(0.0, min(1.0, cf_ratio))
        cf_pts = 10.0 if cf_frac >= 0.9999 else round(cf_frac * 10.0, 1)
        cf_pct = 100.0 if cf_frac >= 0.9999 else round(cf_frac * 100.0, 1)
        cf_why = (
            "True cash %s (bank + non-IRA CASH_USD only; equities/STRC excluded) "
            "covers %.0f%% of next year %s" % (
                fmt_usd(tc_val), cf_ratio * 100.0, fmt_usd(next_year_net)
            )
        )
    item_cashflow = {"name": "Cash flow", "weight": 10, "points": cf_pts, "pct": cf_pct, "why": cf_why}

    # 6. Liquidity (5) — next 5 years incl. travel in Available-now pool
    avail_now = max(0.0, float(liquidity_lt or 0.0))
    if next_year_net <= 0.01:
        liq_pts, liq_pct = 5.0, 100.0
        liq_why = "5+ years available (incl. travel), 5+ = full"
    else:
        yrs = avail_now / next_year_net
        liq_frac = max(0.0, min(1.0, yrs / 5.0))
        liq_pts = 5.0 if yrs >= 5.0 else round(liq_frac * 5.0, 1)
        liq_pct = 100.0 if yrs >= 5.0 else round(liq_frac * 100.0, 1)
        liq_why = "%.1f years available (incl. travel), 5+ = full" % yrs
    item_liquidity = {"name": "Liquidity", "weight": 5, "points": liq_pts, "pct": liq_pct, "why": liq_why}

    # 7. Allocation / drift (10) — 0pp = 5, +5pp = 10, -5pp = 0
    if drift_pp is None:
        dr_pts, dr_pct = 5.0, 50.0
        dr_why = "Drift unknown (no Jan-1 baseline) — neutral 5/10"
    else:
        d_val = float(drift_pp)
        dr_pts = round(max(0.0, min(10.0, 5.0 + d_val)), 1)
        dr_pct = round(dr_pts * 10.0, 1)
        sign_str = "+%.2fpp" % d_val if d_val >= 0 else "-%.2fpp" % abs(d_val)
        dr_why = "Drift %s; 0=5, +5pp=10 rewarded outperformance" % sign_str
    item_drift = {"name": "Allocation / drift", "weight": 10, "points": dr_pts, "pct": dr_pct, "why": dr_why}

    # 8. Tax (5)
    item_tax = _funded_item(
        "Tax",
        "tax",
        5,
        "Funded to age %d (incl. IRA/RMD tax)" % end_age,
        "No tax provision needed — funded 100%",
    )
    # 9. Property tax (5)
    item_prop = _funded_item(
        "Property tax",
        "property_tax",
        5,
        "Funded to age %d" % end_age,
        "No property tax remaining — funded 100%",
    )
    # 10. Travel (5)
    item_travel = _funded_item(
        "Travel",
        "travel",
        5,
        "Funded to age %d" % end_age,
        "No travel budget set — funded 100%",
    )

    items = [
        item_living,
        item_medical,
        item_mortgage,
        item_education,
        item_cashflow,
        item_liquidity,
        item_drift,
        item_tax,
        item_prop,
        item_travel,
    ]
    total_score = round(sum(it["points"] for it in items), 1)
    if total_score >= 90.0:
        verdict = "FI Achieved"
    elif total_score >= 75.0:
        verdict = "On Track"
    elif total_score >= 60.0:
        verdict = "Building"
    else:
        verdict = "At Risk"

    return {
        "definition": FI_DEFINITION,
        "score": total_score,
        "score_int": int(round(total_score)),
        "max_score": 100,
        "verdict": verdict,
        "horizon_age": end_age,
        "discount_rate_pct": round(blended_pct, 2),
        "pre65_funded_pct": round(r1 * 100.0, 1),
        "post65_funded_pct": round(r2 * 100.0, 1),
        "true_cash": round(tc_val),
        "next_year_net": round(next_year_net),
        "items": items,
    }


# ================= Single-file encrypted backup (.rpb, AES-256-GCM + scrypt) =================
SINGLE_BACKUP_FORMAT = "rpb-v2"
SINGLE_BACKUP_VERSION = 2


def backup_encrypt_single(datasets, passphrase):
    """Encrypt all portfolio datasets into a single UTF-8 JSON `.rpb` bytes
    payload using scrypt + AES-256-GCM. Includes a plaintext manifest (format
    version, created date, row counts) and verifies SHA-256 integrity inside
    the authenticated ciphertext. Passphrase is never stored or logged."""
    import base64
    import hashlib
    import os as _os
    if not passphrase:
        raise ValueError("Backup needs a passphrase — type one in.")
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError:
        raise RuntimeError(
            "Backup encryption needs the 'cryptography' package — "
            "pip install -r requirements.txt, then back up again."
        )

    created_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    clean_payload = {
        "lots": datasets.get("lots") or [],
        "accounts": datasets.get("accounts") or {"accounts": []},
        "profile": datasets.get("profile") or {},
        "drift": datasets.get("drift") or [],
        "prices": datasets.get("prices") or {},
    }
    inner_bytes = json.dumps(clean_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(inner_bytes).hexdigest()

    acct_list = clean_payload["accounts"]
    if isinstance(acct_list, dict):
        acct_count = len(acct_list.get("accounts") or [])
    elif isinstance(acct_list, list):
        acct_count = len(acct_list)
    else:
        acct_count = 0

    manifest = {
        "format": SINGLE_BACKUP_FORMAT,
        "format_version": SINGLE_BACKUP_VERSION,
        "created_at": created_at,
        "counts": {
            "lots": len(clean_payload["lots"]),
            "accounts": acct_count,
            "drift": len(clean_payload["drift"]),
            "prices": len([k for k in clean_payload["prices"].keys() if k not in ("as_of", "year_start", "day_pct")]),
        },
        "sha256": digest,
    }

    salt = _os.urandom(16)
    nonce = _os.urandom(12)
    n_param, r_param, p_param = 2 ** 15, 8, 1
    kdf = Scrypt(salt=salt, length=32, n=n_param, r=r_param, p=p_param)
    key = kdf.derive(str(passphrase).encode("utf-8"))
    aad = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, inner_bytes, aad)

    envelope = {
        "format": SINGLE_BACKUP_FORMAT,
        "format_version": SINGLE_BACKUP_VERSION,
        "created_at": created_at,
        "kdf": {
            "name": "scrypt",
            "n": n_param,
            "r": r_param,
            "p": p_param,
            "salt": base64.b64encode(salt).decode("ascii"),
        },
        "cipher": "AES-256-GCM",
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "manifest": manifest,
        "ciphertext": base64.b64encode(ct).decode("ascii"),
    }
    return json.dumps(envelope, indent=1, sort_keys=True).encode("utf-8"), manifest


def backup_decrypt_single(raw_bytes, passphrase):
    """Decrypt and validate a single-file `.rpb` backup. Validates format
    version, AES-256-GCM authentication tag (with manifest AAD), and inner
    SHA-256 checksum. Raises ValueError on wrong passphrase or corrupt file."""
    import base64
    import hashlib
    if not passphrase:
        raise ValueError("Passphrase is required to restore.")
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError:
        raise RuntimeError(
            "Backup decryption needs the 'cryptography' package — "
            "pip install -r requirements.txt."
        )
    try:
        envelope = json.loads(raw_bytes.decode("utf-8"))
    except Exception:
        raise ValueError("Backup file is corrupt (invalid JSON envelope). Current data untouched.")
    if not isinstance(envelope, dict) or envelope.get("format") != SINGLE_BACKUP_FORMAT:
        raise ValueError("Unsupported backup file format. Current data untouched.")
    if envelope.get("format_version") != SINGLE_BACKUP_VERSION:
        raise ValueError(
            "Unsupported backup format_version %r. Current data untouched."
            % (envelope.get("format_version"),)
        )
    manifest = envelope.get("manifest")
    kdf_cfg = envelope.get("kdf") or {}
    if not isinstance(manifest, dict) or kdf_cfg.get("name") != "scrypt":
        raise ValueError("Backup file is corrupt (missing manifest/kdf). Current data untouched.")
    try:
        salt = base64.b64decode(kdf_cfg["salt"])
        nonce = base64.b64decode(envelope["nonce"])
        ct = base64.b64decode(envelope["ciphertext"])
        kdf = Scrypt(
            salt=salt,
            length=32,
            n=int(kdf_cfg["n"]),
            r=int(kdf_cfg["r"]),
            p=int(kdf_cfg["p"]),
        )
        key = kdf.derive(str(passphrase).encode("utf-8"))
        aad = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
        plain = AESGCM(key).decrypt(nonce, ct, aad)
    except Exception:
        raise ValueError("Wrong passphrase — or the backup file is corrupt. Current data untouched.")

    actual_sha = hashlib.sha256(plain).hexdigest()
    expected_sha = manifest.get("sha256")
    if expected_sha and actual_sha != expected_sha:
        raise ValueError("Backup checksum mismatch — file is corrupt. Current data untouched.")
    try:
        data = json.loads(plain.decode("utf-8"))
    except Exception:
        raise ValueError("Backup payload is corrupt. Current data untouched.")
    return data, manifest

