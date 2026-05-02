"""Agent 1: Data Fetcher
Fetches real OHLCV data from Yahoo Finance for NSE/BSE stocks.
"""
import yfinance as yf
import pandas as pd
import time
from datetime import datetime
from utils.cache import cache_get, cache_set

PERIOD_MAP = {
    "1D":  {"period": "1d",  "interval": "5m"},
    "5D":  {"period": "5d",  "interval": "15m"},
    "1W":  {"period": "1mo", "interval": "1d"},
    "1M":  {"period": "1mo", "interval": "1d"},
    "1Y":  {"period": "1y",  "interval": "1d"},
    "3Y":  {"period": "3y",  "interval": "1wk"},
    "5Y":  {"period": "5y",  "interval": "1wk"},
}

def to_yahoo_symbol(symbol: str, exchange: str) -> str:
    """Convert NSE/BSE symbol to Yahoo Finance ticker."""
    symbol = symbol.upper().strip()
    suffix = ".NS" if exchange.upper() == "NSE" else ".BO"
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return symbol
    return f"{symbol}{suffix}"

def fetch_stock_data(symbol: str, exchange: str, time_period: str) -> dict:
    """Fetch OHLCV data and basic stock info. Returns dict with bars and metadata."""
    cache_key = f"data:{exchange}:{symbol}:{time_period}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    yahoo_sym = to_yahoo_symbol(symbol, exchange)
    period_args = PERIOD_MAP.get(time_period, PERIOD_MAP["1M"])

    ticker = yf.Ticker(yahoo_sym)
    
    # Retry logic for yfinance
    hist = pd.DataFrame()
    for attempt in range(3):
        try:
            hist = ticker.history(period=period_args["period"], interval=period_args["interval"])
            if not hist.empty:
                break
        except Exception:
            pass
        if attempt < 2:
            time.sleep(2 ** attempt)

    if hist.empty:
        raise ValueError(f"No data found for {symbol} on {exchange}. Try the other exchange, check spelling, or try again later.")

    # Try to fetch metadata; gracefully degrade if Yahoo blocks
    try:
        info = ticker.info or {}
    except Exception:
        info = {}

    bars = []
    for idx, row in hist.iterrows():
        bars.append({
            "t": idx.strftime("%Y-%m-%d %H:%M") if time_period in ["1D", "5D"] else idx.strftime("%Y-%m-%d"),
            "o": round(float(row["Open"]), 2),
            "h": round(float(row["High"]), 2),
            "l": round(float(row["Low"]), 2),
            "c": round(float(row["Close"]), 2),
            "v": int(row["Volume"]) if not pd.isna(row["Volume"]) else 0,
        })

    last_close = bars[-1]["c"]
    first_open = bars[0]["o"]
    pct_change = round((last_close - first_open) / first_open * 100, 2) if first_open else 0

    result = {
        "symbol": symbol.upper(),
        "exchange": exchange.upper(),
        "yahoo_symbol": yahoo_sym,
        "name": info.get("longName") or info.get("shortName") or symbol.upper(),
        "sector": info.get("sector") or "—",
        "industry": info.get("industry") or "—",
        "market_cap": info.get("marketCap"),
        "currency": info.get("currency", "INR"),
        "time_period": time_period,
        "interval": period_args["interval"],
        "bars_count": len(bars),
        "last_close": last_close,
        "pct_change": pct_change,
        "period_high": round(max(b["h"] for b in bars), 2),
        "period_low": round(min(b["l"] for b in bars), 2),
        "avg_volume": int(sum(b["v"] for b in bars) / len(bars)),
        "bars": bars,
        "fetched_at": datetime.utcnow().isoformat() + "Z",
    }
    cache_set(cache_key, result)
    return result
