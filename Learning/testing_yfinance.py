import yfinance as yf

# Get data for a ticker
ticker = yf.Ticker("aapl")
info = ticker.info

# Get current price
price = ticker.info.get('currentPrice')
print(f"Current Price: {price}")

data = print(info)
peg = info.get("trailingPegRatio") or 0.0

# Get historical data (last 1 month)
history = ticker.history(period="1mo")
print(history)
print(peg)