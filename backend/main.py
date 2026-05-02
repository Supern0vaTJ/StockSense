"""StockSense AI — FastAPI backend
Multi-agent stock analysis system. Streams agent progress via SSE.
"""
import asyncio
import json
import logging
import time
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from sse_starlette.sse import EventSourceResponse
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from PIL import Image
import io

from config import config
from agents import data_agent, pattern_agent, backtest_agent, strategy_agent, orchestrator_agent, image_pattern_agent
from utils.cache import cache_get, cache_set

logging.basicConfig(level=getattr(logging, config.LOG_LEVEL))
log = logging.getLogger("stocksense")

# ── App & middleware ──
app = FastAPI(title="StockSense AI", version="1.0.0")

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS + ["*"] if config.APP_ENV == "development" else config.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# ── Schemas ──
class AnalyzeRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    exchange: str = Field("NSE", pattern="^(NSE|BSE)$")
    time_period: str = Field("1M", pattern="^(1D|5D|1W|1M|1Y|3Y|5Y)$")

class ChatRequest(BaseModel):
    analysis_id: str
    message: str = Field(..., min_length=1, max_length=500)
    history: list[dict] = []

class ImageAnalysisRequest(BaseModel):
    image_base64: str = Field(..., description="Base64 encoded image")
    image_name: str = Field(default="chart.png")

# ── SSE helper ──
def sse_event(event_type: str, data: dict) -> dict:
    return {"event": event_type, "data": json.dumps(data)}

# ── Health ──
@app.get("/api/health")
def health():
    return {"status": "ok", "env": config.APP_ENV, "model": config.CLAUDE_MODEL}

# ── Quick non-streaming analyze (for clients that can't do SSE) ──
@app.post("/api/analyze")
@limiter.limit(f"{config.RATE_LIMIT_PER_MINUTE}/minute")
def analyze(request: Request, body: AnalyzeRequest):
    if not config.ANTHROPIC_API_KEY:
        raise HTTPException(500, "Server misconfigured: ANTHROPIC_API_KEY missing")
    try:
        stock = data_agent.fetch_stock_data(body.symbol, body.exchange, body.time_period)
        patterns = pattern_agent.detect_patterns(stock)
        backtest = backtest_agent.run_backtest(stock, patterns)
        strategies = strategy_agent.synthesize_strategies(stock, patterns, backtest)
        narrative = orchestrator_agent.write_narrative(stock, patterns, backtest, strategies)

        analysis_id = f"{body.symbol}:{body.exchange}:{body.time_period}:{int(time.time())}"
        result = {
            "analysis_id": analysis_id,
            "stock": stock,
            "patterns": patterns,
            "backtest": backtest,
            "strategies": strategies,
            "narrative": narrative,
        }
        # Cache the full analysis for chat follow-ups
        cache_set(f"analysis:{analysis_id}", result, ttl=3600)
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        log.exception("analyze failed")
        raise HTTPException(500, f"Analysis failed: {str(e)}")

# ── Streaming analyze endpoint (preferred — drives the live agent UI) ──
@app.get("/api/analyze/stream")
async def analyze_stream(symbol: str, exchange: str = "NSE", time_period: str = "1M"):
    if not config.ANTHROPIC_API_KEY:
        raise HTTPException(500, "Server misconfigured: ANTHROPIC_API_KEY missing")

    async def event_generator():
        try:
            yield sse_event("agent", {"agent": 1, "status": "running", "msg": "Fetching market data..."})
            stock = await asyncio.to_thread(data_agent.fetch_stock_data, symbol, exchange, time_period)
            yield sse_event("agent", {"agent": 1, "status": "done", "msg": f"{stock['bars_count']} bars loaded"})
            yield sse_event("stock", stock)

            yield sse_event("agent", {"agent": 2, "status": "running", "msg": "Reading chart with Claude..."})
            patterns = await asyncio.to_thread(pattern_agent.detect_patterns, stock)
            yield sse_event("agent", {"agent": 2, "status": "done", "msg": f"{len(patterns)} patterns identified"})
            yield sse_event("patterns", patterns)

            yield sse_event("agent", {"agent": 3, "status": "running", "msg": "Running backtest..."})
            backtest = await asyncio.to_thread(backtest_agent.run_backtest, stock, patterns)
            yield sse_event("agent", {"agent": 3, "status": "done", "msg": f"{backtest['total_trades']} trades simulated"})
            yield sse_event("backtest", backtest)

            yield sse_event("agent", {"agent": 4, "status": "running", "msg": "Building strategies..."})
            strategies = await asyncio.to_thread(strategy_agent.synthesize_strategies, stock, patterns, backtest)
            yield sse_event("agent", {"agent": 4, "status": "done", "msg": f"{len(strategies)} strategies ready"})
            yield sse_event("strategies", strategies)

            yield sse_event("agent", {"agent": 5, "status": "running", "msg": "Composing analysis..."})
            narrative = await asyncio.to_thread(orchestrator_agent.write_narrative,
                                                 stock, patterns, backtest, strategies)
            yield sse_event("agent", {"agent": 5, "status": "done", "msg": "Complete"})
            yield sse_event("narrative", {"text": narrative})

            # Save for chat follow-up
            analysis_id = f"{symbol}:{exchange}:{time_period}:{int(time.time())}"
            cache_set(f"analysis:{analysis_id}", {
                "stock": stock, "patterns": patterns,
                "backtest": backtest, "strategies": strategies,
                "narrative": narrative,
            }, ttl=3600)
            yield sse_event("done", {"analysis_id": analysis_id})

        except ValueError as e:
            yield sse_event("error", {"message": str(e)})
        except Exception as e:
            log.exception("stream failed")
            yield sse_event("error", {"message": f"Analysis failed: {str(e)}"})

    return EventSourceResponse(event_generator())

# ── Image Chart Analysis ──
@app.post("/api/analyze-chart")
@limiter.limit(f"{config.RATE_LIMIT_PER_MINUTE}/minute")
async def analyze_chart(request: Request, body: ImageAnalysisRequest):
    """Analyze uploaded chart image and detect patterns."""
    try:
        # Decode base64 image
        image = image_pattern_agent.decode_base64_to_image(body.image_base64)
        
        # Analyze chart patterns using YOLOv8
        image_analysis = await asyncio.to_thread(
            image_pattern_agent.analyze_chart_image, image
        )
        
        patterns = image_analysis["patterns"]
        
        # Run backtest on detected patterns (without stock data, use generic metrics)
        # Create a minimal mock stock object for backtest
        mock_stock = {
            "symbol": "CHART_UPLOAD",
            "name": body.image_name,
            "exchange": "UPLOAD",
            "last_close": 0,
            "bars_count": 0,
            "bars": []
        }
        
        # Run backtest (will be limited due to no actual price data)
        backtest = await asyncio.to_thread(
            backtest_agent.run_backtest, mock_stock, patterns
        )
        
        # Generate strategies based on detected patterns
        strategies = await asyncio.to_thread(
            strategy_agent.synthesize_strategies, mock_stock, patterns, backtest
        )
        
        # Create narrative
        narrative = await asyncio.to_thread(
            orchestrator_agent.write_narrative, mock_stock, patterns, backtest, strategies
        )
        
        # Save for chat follow-up
        analysis_id = f"image:{int(time.time())}"
        cache_set(f"analysis:{analysis_id}", {
            "stock": mock_stock,
            "patterns": patterns,
            "backtest": backtest,
            "strategies": strategies,
            "narrative": narrative,
            "source": "image_upload"
        }, ttl=3600)
        
        return {
            "analysis_id": analysis_id,
            "patterns": patterns,
            "backtest": backtest,
            "strategies": strategies,
            "narrative": narrative,
            "source": "image_upload"
        }
    except Exception as e:
        log.exception("chart analysis failed")
        raise HTTPException(500, f"Chart analysis failed: {str(e)}")

# ── Chat follow-up ──
@app.post("/api/chat")
@limiter.limit(f"{config.RATE_LIMIT_PER_MINUTE}/minute")
def chat(request: Request, body: ChatRequest):
    cached = cache_get(f"analysis:{body.analysis_id}")
    if not cached:
        raise HTTPException(404, "Analysis context expired. Please run a new analysis.")

    stock = cached["stock"]
    patterns = cached["patterns"]
    strategies = cached["strategies"]
    backtest = cached["backtest"]

    ctx = f"""Stock: {stock['symbol']} ({stock['name']}) on {stock['exchange']}
Period: {stock['time_period']} | Price: ₹{stock['last_close']} ({stock['pct_change']}%)
Patterns: {', '.join(p['name'] + ' (' + p['type'] + ')' for p in patterns)}
Strategies: {', '.join(s.get('name','') for s in strategies)}
Backtest: {backtest.get('win_rate',0)}% win rate, Sharpe {backtest.get('sharpe',0)}"""

    try:
        reply = orchestrator_agent.chat_followup(ctx, body.history, body.message)
        return {"reply": reply}
    except Exception as e:
        log.exception("chat failed")
        raise HTTPException(500, f"Chat failed: {str(e)}")

# ── Frontend mount ──
import os
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.isdir(os.path.join(FRONTEND_DIR, "static")):
    app.mount("/static", StaticFiles(directory=os.path.join(FRONTEND_DIR, "static")), name="static")

@app.get("/")
def index():
    index_path = os.path.join(FRONTEND_DIR, "templates", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return HTMLResponse("<h1>StockSense AI</h1><p>Frontend not built. See /api/health</p>")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
