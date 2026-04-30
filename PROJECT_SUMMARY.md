# StockSense AI — Project Summary

A multi-agent stock analysis platform for Indian markets (NSE/BSE) powered by Claude Sonnet 4.5. Five specialized AI agents work in coordination to fetch real market data, identify chart patterns, run actual backtests, and synthesize trading strategies — all delivered to the browser via live SSE streaming.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────┐
│  Browser (Chart.js + SSE EventSource)               │
└────────────────────────┬────────────────────────────┘
                         │ SSE Streaming
┌────────────────────────▼────────────────────────────┐
│  FastAPI Backend (Port 8000)                        │
│  ┌──────────┬───────────┬─────────┬──────────┬──────┐ │
│  │  Data   │  Pattern │Backtest │ Strategy │Orch. │ │
│  │ Agent 1 │  Agent 2 │ Agent 3 │  Agent 4 │Agt 5 │ │
│  └──────────┴───────────┴─────────┴──────────┴──────┘ │
│  Cache: Redis (or in-memory) · Rate Limiting        │
└─────────────────────────────────────────────────────┘
```

---

## What It Actually Does

- Fetches **real OHLCV price data** from Yahoo Finance for any NSE/BSE stock
- Uses **Claude Sonnet 4.5** to identify chart patterns from real indicator values (RSI, MACD, Bollinger Bands, support/resistance)
- Runs **deterministic rule-based backtests** over historical bars — calculates real win rates, Sharpe ratios, drawdowns, and profit factors
- Generates **specific trading strategies** with concrete entry/stop/target prices grounded in current market levels
- Streams **live agent progress** to the frontend via Server-Sent Events
- Lets users **chat with their analysis** for follow-up questions

---

## Project Structure

```
stocksense/
├── backend/
│   ├── agents/
│   │   ├── data_agent.py          # Fetches OHLCV from yfinance
│   │   ├── pattern_agent.py       # Claude pattern recognition
│   │   ├── backtest_agent.py      # Real rule-based backtests
│   │   ├── strategy_agent.py      # Claude strategy synthesis
│   │   └── orchestrator_agent.py  # Final narrative + chat
│   ├── utils/
│   │   ├── indicators.py          # SMA, RSI, MACD, BB, ATR, etc.
│   │   └── cache.py               # Redis with in-memory fallback
│   ├── config.py                  # Env config loader
│   ├── main.py                    # FastAPI app + SSE streaming
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── templates/index.html
│   └── static/
│       ├── styles.css
│       └── app.js                 # SSE client + chart rendering
├── Dockerfile
├── docker-compose.yml
├── Procfile                       # For Railway/Heroku
├── render.yaml                    # One-click Render deployment
└── README.md
```

---

## Backend Files

### main.py
FastAPI application entry point. Handles:
- CORS middleware configuration
- Rate limiting with SlowAPI
- SSE streaming endpoints for live agent progress
- REST endpoints for analysis and chat
- Frontend static file serving

### config.py
Environment configuration loader using python-dotenv. Loads:
- `ANTHROPIC_API_KEY` - Claude API key for AI features
- `REDIS_URL` - Redis connection string
- `ALLOWED_ORIGINS` - CORS allowed origins
- `APP_ENV` - development/production
- `LOG_LEVEL` - Logging level
- `CACHE_TTL_SECONDS` - Cache time-to-live
- `RATE_LIMIT_PER_MINUTE` - API rate limit

---

## Agent Files (`backend/agents/`)

### 1. data_agent.py — Data Fetcher
**Purpose:** Fetches real OHLCV data from Yahoo Finance for NSE/BSE stocks.

**Key Functions:**
- `to_yahoo_symbol()` - Converts NSE/BSE symbol to Yahoo Finance ticker (e.g., RELIANCE → RELIANCE.NS)
- `fetch_stock_data()` - Main function that:
  - Checks cache first
  - Fetches historical data using yfinance
  - Extracts metadata (name, sector, market cap)
  - Calculates price change, period high/low, average volume
  - Returns structured stock data with bars

**Period Mapping:**
| Time Period | Yahoo Period | Interval |
|-------------|--------------|----------|
| 1D | 1d | 5m |
| 5D | 5d | 15m |
| 1W | 1mo | 1d |
| 1M | 1mo | 1d |
| 1Y | 1y | 1d |
| 3Y | 3y | 1wk |
| 5Y | 5y | 1wk |

---

### 2. pattern_agent.py — Pattern Recognition
**Purpose:** Uses Claude Sonnet 4.5 to identify chart patterns based on real OHLCV + indicator data.

**Key Functions:**
- `_get_client()` - Singleton Anthropic client
- `_build_context()` - Compresses price history into Claude-readable format with:
  - RSI(14), MACD, SMA(20), SMA(50), Bollinger Bands
  - Trend strength, support/resistance levels
  - Sampled price history (40 bars max)
- `detect_patterns()` - Sends context to Claude and parses JSON response

**Output Schema:**
```json
{
  "name": "Pattern Name",
  "type": "bullish|bearish|neutral",
  "confidence": 40-92,
  "signal": "bull|bear|neut",
  "description": "One sentence explanation",
  "implication": "One sentence on price action",
  "key_level": float
}
```

---

### 3. backtest_agent.py — Backtester
**Purpose:** Runs real rule-based backtests on detected patterns over historical price data.

**Key Functions:**
- `_detect_signals()` - Generates entry signals based on pattern type:
  - **Bullish:** RSI crossing up from oversold (<35) OR price crossing above SMA20
  - **Bearish:** RSI crossing down from overbought (>65) OR price losing SMA20
  - **Neutral:** RSI at extremes (<30 or >70)
- `_simulate_trade()` - Simulates trade with:
  - ATR-based stop loss (2× ATR)
  - Target at 4× ATR (1:2 risk:reward)
  - Hold period of 10 bars
  - Tracks exit reason (time, stop, target)
- `run_backtest()` - Orchestrates full backtest and calculates:
  - Win rate, average return
  - Sharpe ratio, max drawdown
  - Profit factor

---

### 4. strategy_agent.py — Strategy Synthesiser
**Purpose:** Generates concrete trading strategies (entry, stop, target, R:R) using Claude, grounded in actual price levels.

**Key Functions:**
- `_extract_json()` - Parses JSON from Claude response (handles markdown fences)
- `synthesize_strategies()` - Builds context with:
  - Key levels (support, resistance, ATR)
  - Detected patterns summary
  - Backtest results
  - Sends to Claude for strategy generation

**Output Schema:**
```json
{
  "type": "MOMENTUM LONG|BREAKOUT TRADE|SHORT TRADE|SWING TRADE|OPTIONS PLAY|RANGE TRADE",
  "name": "Strategy name",
  "entry": "₹<specific price> (with condition)",
  "stop": "₹<specific price>",
  "target": "₹<specific price>",
  "risk_reward": "1:<ratio>",
  "position_sizing": "1 line guideline",
  "rationale": "Why this strategy fits",
  "timeframe": "Days|Weeks|Months"
}
```

---

### 5. orchestrator_agent.py — Orchestrator
**Purpose:** Composes the final analytical narrative across all agent outputs. Handles follow-up chat.

**Key Functions:**
- `write_narrative()` - Synthesizes all agent outputs into 4-6 sentence HTML paragraph with:
  - Key pattern names and confidence levels
  - Backtest metrics
  - Strategy names
  - Risk mention
- `chat_followup()` - Stateless follow-up that:
  - Takes analysis context + conversation history
  - Returns concise 2-4 sentence answer
  - Uses HTML `<strong>` for key terms

---

## Utility Files (`backend/utils/`)

### indicators.py
Pure Python technical indicators (no TA-Lib dependency):

| Function | Description |
|----------|-------------|
| `sma(series, n)` | Simple Moving Average |
| `ema(series, n)` | Exponential Moving Average |
| `rsi(series, n)` | Relative Strength Index (14-period default) |
| `macd(series)` | Returns MACD line, signal line, histogram |
| `bollinger(series)` | Returns upper, middle, lower Bollinger Bands |
| `atr(high, low, close)` | Average True Range |
| `support_resistance(highs, lows)` | Swing-based support/resistance from recent 40% of bars |
| `trend_strength(closes)` | Classifies trend: strong_up, up, sideways, down, strong_down |

### cache.py
Redis cache with in-memory fallback:
- Tries Redis first
- Falls back to in-memory dict if Redis unavailable
- 15-minute default TTL
- Cache key format: `data:{exchange}:{symbol}:{time_period}`

---

## Frontend Files

### templates/index.html
Main HTML page with:
- Stock symbol input with popular stock buttons
- Exchange selector (NSE/BSE)
- Time period grid (1D, 5D, 1W, 1M, 1Y, 3Y, 5Y)
- Agent pipeline status display
- Chart containers (main, RSI, volume, backtest)
- Chat interface

### static/app.js
Frontend logic:
- **State Management:** Tracks symbol, exchange, time period, chart type, indicators
- **SSE Client:** Connects to `/api/analyze/stream` for live agent updates
- **Event Handlers:** Stock input, popular picks, time period, analyze button, chat
- **Chart Rendering:** Uses Chart.js for:
  - Main price chart (line/candle)
  - RSI subplot
  - Volume bars
  - Backtest equity curve
- **Indicator Toggles:** MA20, MA50, Bollinger Bands, RSI

### static/styles.css
Styling for the interface with:
- Dark theme
- Responsive grid layout
- Button states (active, hover)
- Agent status indicators
- Chart containers

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Returns `{"status": "ok", "env": "...", "model": "claude-sonnet-4-5"}` |
| `/api/analyze` | POST | Non-streaming analysis. Body: `{"symbol": "RELIANCE", "exchange": "NSE", "time_period": "1M"}` |
| `/api/analyze/stream` | GET | SSE streaming. Query params: `symbol`, `exchange`, `time_period` |
| `/api/chat` | POST | Follow-up chat. Body: `{"analysis_id": "...", "message": "...", "history": [...]}` |

### SSE Event Types
- `agent` - Agent status updates (running, done, error)
- `stock` - OHLCV bars and metadata
- `patterns` - Detected patterns array
- `backtest` - Backtest stats and equity curve
- `strategies` - Trading strategies array
- `narrative` - Final orchestrator analysis
- `done` - Analysis ID for chat follow-up
- `error` - Error message

---

## How the Pipeline Works

1. **User enters stock symbol** (e.g., RELIANCE, TCS) and time period
2. **Data Agent** fetches OHLCV bars from Yahoo Finance
3. **Pattern Agent** calculates indicators (RSI, MACD, Bollinger Bands) and sends to Claude for pattern recognition
4. **Backtest Agent** runs historical simulation using RSI/SMA crossover rules
5. **Strategy Agent** generates actionable trade setups with concrete price levels
6. **Orchestrator** synthesizes all outputs into a final narrative
7. **Frontend** displays live progress via SSE and renders charts

---

## Running the Project

### 1. Set up API key
```bash
cp backend/.env.example backend/.env
# Edit .env and add: ANTHROPIC_API_KEY=sk-ant-...
```

Get your Anthropic API key from https://console.anthropic.com/

### 2. Run with Python
```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate
# Unix: source venv/bin/activate
pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000
```

### 3. Run with Docker Compose
```bash
export ANTHROPIC_API_KEY=sk-ant-...
docker-compose up --build
```

### 4. Open browser
```
http://localhost:8000
```

---

## Configuration (`.env`)

```bash
ANTHROPIC_API_KEY=sk-ant-api03-...    # Required for AI features
REDIS_URL=redis://localhost:6379     # Optional (falls back to in-memory)
APP_ENV=development                  # or production
LOG_LEVEL=INFO
CACHE_TTL_SECONDS=900
RATE_LIMIT_PER_MINUTE=20
```

---

## Deployment Options

### Render.com (recommended)
1. Push code to GitHub
2. Connect repo to Render (Blueprints > New from repo)
3. Render reads `render.yaml` and provisions everything
4. Set `ANTHROPIC_API_KEY` env var in Render dashboard

### Railway.app
```bash
railway login
railway init
railway add  # add a Redis plugin
railway up
railway variables set ANTHROPIC_API_KEY=sk-ant-...
```

### Fly.io
```bash
fly launch
fly secrets set ANTHROPIC_API_KEY=sk-ant-...
fly deploy
```

---

## Scaling Considerations

| Concern | Solution |
|---------|----------|
| yfinance rate limits | Redis cache with 15min TTL on stock data |
| Anthropic API costs | Cache analyses by `symbol:exchange:time_period` |
| Concurrent users | Multiple uvicorn workers; SSE works fine |
| Real-time data | Currently 15min delayed (yfinance). For real-time, integrate a paid feed like Zerodha Kite, Upstox, or Fyers |
| User accounts | Add auth (e.g. Clerk, Auth0) and a Postgres DB for saved analyses |
| Mobile | The UI is responsive; could be wrapped in Capacitor for a native app |

---

## Roadmap

- [ ] Replace yfinance with NSE Bhavcopy (official, no rate limits) for daily data
- [ ] Integrate Zerodha Kite Connect for real-time intraday data
- [ ] Add user accounts + saved watchlists (Postgres + Clerk)
- [ ] Add news sentiment agent (scrapes Moneycontrol/Economic Times)
- [ ] Add fundamentals agent (P/E, PEG, debt-to-equity from screener.in)
- [ ] WebSocket streaming for live price updates
- [ ] Mobile app via Capacitor

---

## Disclaimer

For educational and research purposes only. Not investment advice. Past performance does not guarantee future results. Always consult a SEBI-registered investment advisor before trading.

---

## License

MIT