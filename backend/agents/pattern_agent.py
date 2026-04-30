"""Agent 2: Pattern Recognition
Uses Claude Sonnet 4.5 to identify chart patterns based on real OHLCV + indicator data.
"""
import json
import re
import pandas as pd
from anthropic import Anthropic
from config import config
from utils import indicators

_client = None
def _get_client():
    global _client
    if _client is None:
        _client = Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _client

def _build_context(stock_data: dict) -> str:
    """Compress price history into something Claude can reason over."""
    bars = stock_data["bars"]
    closes = pd.Series([b["c"] for b in bars])
    highs  = pd.Series([b["h"] for b in bars])
    lows   = pd.Series([b["l"] for b in bars])
    vols   = pd.Series([b["v"] for b in bars])

    rsi_val = indicators.rsi(closes).iloc[-1]
    macd_line, macd_sig, macd_hist = indicators.macd(closes)
    sma20 = indicators.sma(closes, 20).iloc[-1]
    sma50 = indicators.sma(closes, 50).iloc[-1] if len(closes) >= 50 else None
    bb_u, bb_m, bb_l = indicators.bollinger(closes)
    trend = indicators.trend_strength(closes)
    support, resistance = indicators.support_resistance(highs.tolist(), lows.tolist())

    # Sample a manageable subset of bars
    sample_size = min(40, len(bars))
    step = max(1, len(bars) // sample_size)
    sampled = bars[::step][-sample_size:]
    bars_summary = "\n".join(
        f"  {b['t']}: O={b['o']} H={b['h']} L={b['l']} C={b['c']} V={b['v']}"
        for b in sampled
    )

    avg_vol = vols.mean()
    recent_vol = vols.tail(5).mean()
    vol_signal = "increasing" if recent_vol > avg_vol * 1.2 else ("decreasing" if recent_vol < avg_vol * 0.8 else "stable")

    return f"""STOCK: {stock_data['symbol']} ({stock_data['name']}) on {stock_data['exchange']}
PERIOD: {stock_data['time_period']} | BARS: {stock_data['bars_count']}
PRICE: ₹{stock_data['last_close']} | CHANGE: {stock_data['pct_change']}%
RANGE: ₹{stock_data['period_low']} - ₹{stock_data['period_high']}

INDICATORS:
- RSI(14): {rsi_val:.1f}
- MACD: line={macd_line.iloc[-1]:.2f}, signal={macd_sig.iloc[-1]:.2f}, hist={macd_hist.iloc[-1]:.2f}
- SMA(20): ₹{sma20:.2f} | SMA(50): {f'₹{sma50:.2f}' if sma50 else 'N/A'}
- Bollinger: upper=₹{bb_u.iloc[-1]:.2f}, lower=₹{bb_l.iloc[-1]:.2f}
- Trend: {trend} | Volume: {vol_signal}
- Support: ₹{support:.2f} | Resistance: ₹{resistance:.2f}

PRICE HISTORY (sampled):
{bars_summary}
"""

PATTERN_SYSTEM = """You are an expert technical analyst specialising in Indian equity markets (NSE/BSE).
Identify 2-4 chart patterns visible in the supplied OHLCV data and indicators. Be honest — if a pattern is weak, lower the confidence. Do not invent patterns that aren't supported by the data.

Respond with ONLY a JSON array. No prose, no markdown fences. Schema:
[
  {
    "name": "Pattern Name (e.g. Bullish Flag, Head and Shoulders)",
    "type": "bullish" | "bearish" | "neutral",
    "confidence": <integer 40-92, calibrated honestly>,
    "signal": "bull" | "bear" | "neut",
    "description": "One sentence explaining what is visible in the data.",
    "implication": "One sentence on what this typically means for price action.",
    "key_level": <float, the price level that confirms or invalidates the pattern>
  }
]
"""

def _extract_json(text: str):
    """Extract JSON array from Claude's response, even if wrapped in fences."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    return json.loads(text)

def detect_patterns(stock_data: dict) -> list[dict]:
    context = _build_context(stock_data)
    msg = _get_client().messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=1500,
        system=PATTERN_SYSTEM,
        messages=[{"role": "user", "content": f"Analyse this data and identify chart patterns:\n\n{context}"}],
    )
    raw = "".join(b.text for b in msg.content if hasattr(b, "text"))
    try:
        patterns = _extract_json(raw)
        # validate
        for p in patterns:
            p["confidence"] = max(40, min(92, int(p.get("confidence", 60))))
        return patterns
    except Exception as e:
        return [{
            "name": "Analysis Error",
            "type": "neutral",
            "confidence": 50,
            "signal": "neut",
            "description": f"Pattern engine could not parse output: {str(e)[:80]}",
            "implication": "Retry analysis or check the data.",
            "key_level": stock_data["last_close"],
        }]
