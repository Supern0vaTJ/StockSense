# StockSense AI

A multi-agent stock analysis platform for Indian markets (NSE/BSE), powered by Claude Sonnet 4.5. Five specialized AI agents work in coordination to fetch real market data, identify chart patterns, run actual backtests, and synthesize trading strategies — all delivered to the browser via live SSE streaming.

## What It Actually Does

- Fetches **real OHLCV price data** from Yahoo Finance for any NSE/BSE stock
- Uses **Claude Sonnet 4.5** to identify chart patterns from real indicator values (RSI, MACD, Bollinger Bands, support/resistance)
- Runs **deterministic rule-based backtests** over historical bars — calculates real win rates, Sharpe ratios, drawdowns, and profit factors
- Generates **specific trading strategies** with concrete entry/stop/target prices grounded in current market levels
- Streams **live agent progress** to the frontend via Server-Sent Events
- Lets users **chat with their analysis** for follow-up questions

## Architecture

```
┌───────────────────────────────────────────────────────┐
│  Browser (Chart.js + vanilla JS + SSE EventSource)    │
└────────────────────────┬──────────────────────────────┘
                         │ HTTPS / SSE
┌────────────────────────▼──────────────────────────────┐
│  FastAPI Backend                                       │
│  ┌────────────┬─────────────┬───────────┬──────────┐ │
│  │ Data Agent │ Pattern AI  │ Backtest  │ Strategy │ │
│  │ yfinance   │ Claude 4.5  │ pandas    │ Claude   │ │
│  └────────────┴─────────────┴───────────┴──────────┘ │
│  ┌─────────────────────────────────────────────────┐ │
│  │  Orchestrator — final narrative + chat handler  │ │
│  └─────────────────────────────────────────────────┘ │
│  Cache: Redis (or in-memory fallback) · Rate limit   │
└──────────────────────┬────────────────────────────────┘
                       │
┌──────────────────────▼────────────────────────────────┐
│ External: Yahoo Finance · Anthropic API · NSE / BSE   │
└───────────────────────────────────────────────────────┘
```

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

## Local Development

### 1. Clone and configure

```bash
git clone <your-repo>
cd stocksense
cp backend/.env.example backend/.env
# Edit backend/.env and set your ANTHROPIC_API_KEY
```

Get your Anthropic API key from https://console.anthropic.com/

### 2. Run with Python (no Docker)

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000` in your browser.

### 3. Run with Docker Compose (includes Redis)

```bash
export ANTHROPIC_API_KEY=sk-ant-...
docker-compose up --build
```

## Deployment Options

### Render.com (recommended for solo deployments)

The included `render.yaml` blueprint deploys both the web service and a Redis instance in one click:

1. Push your code to GitHub
2. Connect the repo to Render (Blueprints > New from repo)
3. Render reads `render.yaml` and provisions everything
4. Set the `ANTHROPIC_API_KEY` env var in the Render dashboard
5. Done

### Railway.app

```bash
railway login
railway init
railway add  # add a Redis plugin
railway up
railway variables set ANTHROPIC_API_KEY=sk-ant-...
```

### Fly.io / Docker-based hosts

```bash
fly launch                # uses the included Dockerfile
fly secrets set ANTHROPIC_API_KEY=sk-ant-...
fly deploy
```

### AWS / GCP / Azure

The Dockerfile is platform-agnostic. For production scale:
- Run multiple Uvicorn workers behind an ALB/CloudFront
- Use AWS ElastiCache or GCP Memorystore for Redis
- Add Cloudflare in front for DDoS protection
- Use AWS Secrets Manager or GCP Secret Manager for API keys

## API Reference

### `GET /api/health`
Returns `{"status": "ok", "env": "...", "model": "claude-sonnet-4-5"}`.

### `GET /api/analyze/stream?symbol=RELIANCE&exchange=NSE&time_period=1M`
Server-Sent Events stream. Events emitted in order:
- `agent` — agent status updates (running, done, error)
- `stock` — OHLCV bars and metadata
- `patterns` — array of detected patterns
- `backtest` — backtest stats and equity curve
- `strategies` — array of trading strategies
- `narrative` — final orchestrator analysis
- `done` — `{analysis_id}` — use this for chat

### `POST /api/analyze` (non-streaming alternative)
Body: `{"symbol": "RELIANCE", "exchange": "NSE", "time_period": "1M"}`
Returns the full analysis as JSON.

### `POST /api/chat`
Body: `{"analysis_id": "...", "message": "...", "history": [...]}`
Returns `{"reply": "..."}`.

## Scaling Considerations

| Concern | Solution |
|---------|----------|
| yfinance rate limits | Redis cache with 15min TTL on stock data |
| Anthropic API costs | Cache analyses by `symbol:exchange:time_period` |
| Concurrent users | Multiple uvicorn workers; SSE works fine |
| Real-time data | Currently 15min delayed (yfinance). For real-time, integrate a paid feed like Zerodha Kite, Upstox, or Fyers |
| User accounts | Add auth (e.g. Clerk, Auth0) and a Postgres DB for saved analyses |
| Mobile | The UI is responsive; could be wrapped in Capacitor for a native app |

## Roadmap

- [ ] Replace yfinance with NSE Bhavcopy (official, no rate limits) for daily data
- [ ] Integrate Zerodha Kite Connect for real-time intraday data
- [ ] Add user accounts + saved watchlists (Postgres + Clerk)
- [ ] Add news sentiment agent (scrapes Moneycontrol/Economic Times)
- [ ] Add fundamentals agent (P/E, PEG, debt-to-equity from screener.in)
- [ ] WebSocket streaming for live price updates
- [ ] Mobile app via Capacitor

## Disclaimer

For educational and research purposes only. Not investment advice. Past performance does not guarantee future results. Always consult a SEBI-registered investment advisor before trading.

## License

MIT
