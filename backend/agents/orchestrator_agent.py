"""Agent 5: Orchestrator
Composes the final analytical narrative across all agent outputs.
Also handles follow-up chat questions about a completed analysis.
"""
from anthropic import Anthropic
from config import config

_client = None
def _get_client():
    global _client
    if _client is None:
        _client = Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _client

NARRATIVE_SYSTEM = """You are the lead analyst orchestrator of a multi-agent stock analysis system for Indian equities.
Synthesise the agent outputs into a concise, professional analysis (4-6 sentences).
Use HTML <strong> tags for key terms (price levels, pattern names, percentages).
Be specific and confident, but never overpromise. Mention the key risk.
Return ONLY the HTML paragraph — no fences, no preamble.
"""

def write_narrative(stock_data: dict, patterns: list[dict],
                    backtest: dict, strategies: list[dict]) -> str:
    pat_summary = "; ".join(
        f"{p['name']} ({p['confidence']}% conf, {p['type']})" for p in patterns
    )
    strat_summary = "; ".join(s.get("name", "") for s in strategies)

    user_msg = f"""STOCK: {stock_data['symbol']} ({stock_data['name']}) on {stock_data['exchange']}
PRICE: ₹{stock_data['last_close']} ({stock_data['pct_change']}% over {stock_data['time_period']})
SECTOR: {stock_data.get('sector', 'N/A')}

PATTERNS: {pat_summary}

BACKTEST: {backtest.get('win_rate', 0)}% win rate, {backtest.get('avg_return', 0)}% avg return,
Sharpe {backtest.get('sharpe', 0)}, max drawdown {backtest.get('max_dd', 0)}% across {backtest.get('total_trades', 0)} historical signals.

STRATEGIES: {strat_summary}"""

    msg = _get_client().messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=600,
        system=NARRATIVE_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )
    return "".join(b.text for b in msg.content if hasattr(b, "text"))


CHAT_SYSTEM = """You are an expert stock analyst assistant for Indian equity markets, embedded in a chart analysis tool.
You have access to the analysis context below. Answer the user's question concisely (2-4 sentences max).
Use HTML <strong> for key terms. Be specific to the stock and patterns identified.
If the user asks something outside the analysis context, gently steer them back or be honest that you'd need fresh analysis."""

def chat_followup(analysis_context: str, history: list[dict], user_msg: str) -> str:
    """Stateless follow-up — frontend sends its own short history."""
    sys = f"{CHAT_SYSTEM}\n\nANALYSIS CONTEXT:\n{analysis_context}"
    messages = list(history) + [{"role": "user", "content": user_msg}]
    msg = _get_client().messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=500,
        system=sys,
        messages=messages,
    )
    return "".join(b.text for b in msg.content if hasattr(b, "text"))
