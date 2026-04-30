"""Agent 4: Strategy Synthesiser
Generates concrete trading strategies (entry, stop, target, R:R) using Claude,
grounded in the actual price levels and detected patterns.
"""
import json
import re
from anthropic import Anthropic
from config import config
from utils import indicators
import pandas as pd

_client = None
def _get_client():
    global _client
    if _client is None:
        _client = Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _client

STRATEGY_SYSTEM = """You are a senior trading strategist for Indian equity markets (NSE/BSE).
Generate 2-3 actionable trading strategies grounded in the SPECIFIC price levels provided.
Use real prices in entry/stop/target — not vague language like "above resistance".

Respond with ONLY a JSON array. No markdown. Schema:
[
  {
    "type": "MOMENTUM LONG" | "BREAKOUT TRADE" | "SHORT TRADE" | "SWING TRADE" | "OPTIONS PLAY" | "RANGE TRADE",
    "name": "Strategy name",
    "entry": "₹<specific price> (with condition)",
    "stop": "₹<specific price>",
    "target": "₹<specific price>",
    "risk_reward": "1:<ratio>",
    "position_sizing": "1 line guideline e.g. '2% portfolio risk = X shares'",
    "rationale": "Why this strategy fits the patterns and current price action",
    "timeframe": "Days|Weeks|Months — expected hold duration"
  }
]
"""

def _extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    return json.loads(text)

def synthesize_strategies(stock_data: dict, patterns: list[dict],
                          backtest: dict) -> list[dict]:
    bars = stock_data["bars"]
    closes = pd.Series([b["c"] for b in bars])
    highs  = pd.Series([b["h"] for b in bars])
    lows   = pd.Series([b["l"] for b in bars])
    last = stock_data["last_close"]
    support, resistance = indicators.support_resistance(highs.tolist(), lows.tolist())
    atr = indicators.atr(highs, lows, closes).iloc[-1]
    if pd.isna(atr): atr = last * 0.02

    pattern_summary = "\n".join(
        f"- {p['name']} ({p['type']}, {p['confidence']}% confidence): {p.get('description','')}"
        for p in patterns
    )

    user_msg = f"""STOCK: {stock_data['symbol']} @ ₹{last}
PERIOD: {stock_data['time_period']}

KEY LEVELS:
- Support: ₹{support:.2f}
- Resistance: ₹{resistance:.2f}
- ATR(14): ₹{atr:.2f}
- Period high: ₹{stock_data['period_high']}
- Period low: ₹{stock_data['period_low']}

DETECTED PATTERNS:
{pattern_summary}

BACKTEST: {backtest.get('win_rate',0)}% win rate over {backtest.get('total_trades',0)} signals.

Generate concrete strategies with real price levels."""

    msg = _get_client().messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=1500,
        system=STRATEGY_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )
    raw = "".join(b.text for b in msg.content if hasattr(b, "text"))
    try:
        return _extract_json(raw)
    except Exception:
        # Fallback strategy
        return [{
            "type": "SWING TRADE",
            "name": "Pattern-Based Entry",
            "entry": f"₹{round(last * 1.005, 2)} on confirmation",
            "stop": f"₹{round(last - 2 * atr, 2)}",
            "target": f"₹{round(last + 3 * atr, 2)}",
            "risk_reward": "1:1.5",
            "position_sizing": "2% portfolio risk per trade",
            "rationale": "Default conservative setup based on ATR.",
            "timeframe": "Days to weeks",
        }]
