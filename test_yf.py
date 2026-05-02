import yfinance as yf
from backend.agents.data_agent import fetch_stock_data

try:
    data = fetch_stock_data("RELIANCE", "NSE", "1D")
    print(f"Success! Retrieved {data['bars_count']} bars")
except Exception as e:
    print("Error:", e)
