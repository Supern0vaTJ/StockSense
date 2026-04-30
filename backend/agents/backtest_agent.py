"""Agent 3: Backtester
Runs real rule-based backtests on detected patterns over the available price data.
This is REAL backtesting, not simulated. It walks the historical bars and applies
simple entry/exit rules derived from each pattern type.
"""
import pandas as pd
import numpy as np
from utils import indicators

def _detect_signals(closes: pd.Series, highs: pd.Series, lows: pd.Series,
                    pattern_type: str) -> list[int]:
    """Generate entry-signal indices based on pattern type using simple rules.
    These are deterministic technical-analysis heuristics — no AI involved here.
    """
    signals = []
    rsi = indicators.rsi(closes)
    sma20 = indicators.sma(closes, 20)
    sma50 = indicators.sma(closes, 50)

    for i in range(20, len(closes) - 5):
        if pattern_type == "bullish":
            # Bullish entries: RSI crossing up from oversold OR price crossing above SMA20
            if (rsi.iloc[i-1] < 35 and rsi.iloc[i] >= 35) or \
               (closes.iloc[i-1] < sma20.iloc[i-1] and closes.iloc[i] > sma20.iloc[i]):
                signals.append(i)
        elif pattern_type == "bearish":
            # Bearish entries: RSI crossing down from overbought OR price losing SMA20
            if (rsi.iloc[i-1] > 65 and rsi.iloc[i] <= 65) or \
               (closes.iloc[i-1] > sma20.iloc[i-1] and closes.iloc[i] < sma20.iloc[i]):
                signals.append(i)
        else:
            # Neutral: take signals at extremes for mean-reversion
            if rsi.iloc[i] < 30 or rsi.iloc[i] > 70:
                signals.append(i)
    return signals

def _simulate_trade(closes: pd.Series, highs: pd.Series, lows: pd.Series,
                    entry_idx: int, pattern_type: str, hold_bars: int = 10) -> dict:
    """Simulate a trade with stop-loss and target rules.
    Returns trade outcome with entry, exit, return%."""
    entry_price = closes.iloc[entry_idx]
    atr_val = indicators.atr(highs, lows, closes).iloc[entry_idx]
    if pd.isna(atr_val) or atr_val == 0:
        atr_val = entry_price * 0.02  # 2% fallback

    if pattern_type == "bullish":
        stop = entry_price - 2 * atr_val
        target = entry_price + 4 * atr_val  # 1:2 R:R
    elif pattern_type == "bearish":
        stop = entry_price + 2 * atr_val
        target = entry_price - 4 * atr_val
    else:
        stop = entry_price - 1.5 * atr_val
        target = entry_price + 3 * atr_val

    end_idx = min(entry_idx + hold_bars, len(closes) - 1)
    exit_price = closes.iloc[end_idx]
    exit_reason = "time"

    for j in range(entry_idx + 1, end_idx + 1):
        if pattern_type == "bullish":
            if lows.iloc[j] <= stop:
                exit_price = stop
                end_idx = j
                exit_reason = "stop"
                break
            if highs.iloc[j] >= target:
                exit_price = target
                end_idx = j
                exit_reason = "target"
                break
        elif pattern_type == "bearish":
            if highs.iloc[j] >= stop:
                exit_price = stop
                end_idx = j
                exit_reason = "stop"
                break
            if lows.iloc[j] <= target:
                exit_price = target
                end_idx = j
                exit_reason = "target"
                break

    if pattern_type == "bullish":
        ret = (exit_price - entry_price) / entry_price * 100
    elif pattern_type == "bearish":
        ret = (entry_price - exit_price) / entry_price * 100
    else:
        ret = (exit_price - entry_price) / entry_price * 100

    return {
        "entry_idx": entry_idx,
        "exit_idx": end_idx,
        "entry_price": round(entry_price, 2),
        "exit_price": round(exit_price, 2),
        "ret_pct": round(ret, 2),
        "exit_reason": exit_reason,
    }

def run_backtest(stock_data: dict, patterns: list[dict]) -> dict:
    """Run a real backtest over the available price history.
    Aggregates results across all detected pattern types."""
    bars = stock_data["bars"]
    if len(bars) < 30:
        return {
            "win_rate": 0, "avg_return": 0, "max_dd": 0,
            "sharpe": 0, "profit_factor": 0, "total_trades": 0,
            "equity_curve": [100], "sample_trades": [],
            "note": "Not enough bars to run a meaningful backtest. Try a longer time period."
        }

    closes = pd.Series([b["c"] for b in bars])
    highs  = pd.Series([b["h"] for b in bars])
    lows   = pd.Series([b["l"] for b in bars])

    # Aggregate signals across all detected pattern types
    all_trades = []
    for p in patterns:
        ptype = p.get("type", "neutral")
        signals = _detect_signals(closes, highs, lows, ptype)
        for sig_idx in signals[:25]:  # cap per pattern
            trade = _simulate_trade(closes, highs, lows, sig_idx, ptype)
            trade["pattern"] = p.get("name", "Pattern")
            trade["entry_date"] = bars[trade["entry_idx"]]["t"]
            trade["exit_date"] = bars[trade["exit_idx"]]["t"]
            all_trades.append(trade)

    if not all_trades:
        return {
            "win_rate": 0, "avg_return": 0, "max_dd": 0,
            "sharpe": 0, "profit_factor": 0, "total_trades": 0,
            "equity_curve": [100], "sample_trades": [],
            "note": "No valid signals found in the available history."
        }

    returns = [t["ret_pct"] for t in all_trades]
    wins = [r for r in returns if r > 0]
    losses = [r for r in returns if r <= 0]
    win_rate = round(len(wins) / len(returns) * 100, 1)
    avg_return = round(np.mean(returns), 2)

    # Equity curve (compounding)
    equity = [100.0]
    for r in returns:
        equity.append(round(equity[-1] * (1 + r / 100), 2))

    # Max drawdown
    peak = equity[0]
    max_dd = 0
    for v in equity:
        peak = max(peak, v)
        dd = (v - peak) / peak * 100
        max_dd = min(max_dd, dd)

    # Sharpe (simple — return / stdev)
    std = np.std(returns) if len(returns) > 1 else 1
    sharpe = round(avg_return / std * np.sqrt(252 / 10), 2) if std else 0

    # Profit factor
    gross_profit = sum(wins) if wins else 0
    gross_loss = abs(sum(losses)) if losses else 1
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss else 0

    # Sample 8 most recent trades
    sample_trades = [
        {
            "date": t["entry_date"],
            "pattern": t["pattern"],
            "entry": t["entry_price"],
            "exit": t["exit_price"],
            "ret": t["ret_pct"],
            "exit_reason": t["exit_reason"],
        }
        for t in all_trades[-8:]
    ]

    return {
        "win_rate": win_rate,
        "avg_return": avg_return,
        "max_dd": round(max_dd, 1),
        "sharpe": sharpe,
        "profit_factor": profit_factor,
        "total_trades": len(returns),
        "equity_curve": equity,
        "sample_trades": sample_trades,
    }
