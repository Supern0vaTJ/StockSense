"""Pure-Python technical indicators (no TA-Lib dependency to keep deployment simple)."""
import pandas as pd
import numpy as np

def sma(series: pd.Series, n: int) -> pd.Series:
    return series.rolling(window=n, min_periods=1).mean()

def ema(series: pd.Series, n: int) -> pd.Series:
    return series.ewm(span=n, adjust=False).mean()

def rsi(series: pd.Series, n: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/n, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/n, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return macd_line, signal_line, hist

def bollinger(series: pd.Series, n: int = 20, k: float = 2.0):
    mid = sma(series, n)
    std = series.rolling(window=n, min_periods=1).std()
    upper = mid + k * std
    lower = mid - k * std
    return upper, mid, lower

def atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def support_resistance(highs, lows, lookback_pct: float = 0.4):
    """Simple swing-based support and resistance from recent N% of bars."""
    n = max(5, int(len(highs) * lookback_pct))
    return float(min(lows[-n:])), float(max(highs[-n:]))

def trend_strength(closes: pd.Series, n: int = 20) -> str:
    """Classify trend as 'strong_up', 'up', 'sideways', 'down', 'strong_down'."""
    if len(closes) < n:
        return "sideways"
    pct_change = (closes.iloc[-1] - closes.iloc[-n]) / closes.iloc[-n] * 100
    if pct_change > 8:    return "strong_up"
    if pct_change > 2:    return "up"
    if pct_change < -8:   return "strong_down"
    if pct_change < -2:   return "down"
    return "sideways"
