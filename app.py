import os
import json
import math
import requests
from datetime import datetime
from flask import Flask, render_template, request, jsonify
import yfinance as yf

app = Flask(__name__)

OLLAMA_BASE_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")

def calculate_rsi(prices, period=14):
    if len(prices) < period + 1:
        return None
    deltas = [prices[i] - prices[i - 1] for i in range(1, len(prices))]
    gains = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)

def calculate_macd(prices, fast=12, slow=26, signal=9):
    def ema(data, span):
        k = 2 / (span + 1)
        result = [data[0]]
        for p in data[1:]:
            result.append(p * k + result[-1] * (1 - k))
        return result
    if len(prices) < slow + signal:
        return None, None, None
    ema_fast = ema(prices, fast)
    ema_slow = ema(prices, slow)
    macd_line = [f - s for f, s in zip(ema_fast, ema_slow)]
    signal_line = ema(macd_line[slow - fast:], signal)
    histogram = macd_line[-(len(signal_line)):][0] - signal_line[0]
    return round(macd_line[-1], 4), round(signal_line[-1], 4), round(histogram, 4)

def get_stock_data(ticker):
    stock = yf.Ticker(ticker)
    info = stock.info

    hist_3mo = stock.history(period="3mo")
    hist_1y = stock.history(period="1y")

    if hist_3mo.empty:
        return None, "Ticker not found or no data available."

    closes_3mo = hist_3mo["Close"].tolist()
    closes_1y = hist_1y["Close"].tolist() if not hist_1y.empty else closes_3mo
    volumes = hist_3mo["Volume"].tolist()

    current_price = closes_3mo[-1]
    prev_price = closes_3mo[-2] if len(closes_3mo) > 1 else current_price
    price_change = current_price - prev_price
    price_change_pct = (price_change / prev_price) * 100 if prev_price else 0

    rsi = calculate_rsi(closes_3mo)
    macd, macd_signal, macd_hist = calculate_macd(closes_1y)

    week_52_high = info.get("fiftyTwoWeekHigh", max(closes_1y))
    week_52_low = info.get("fiftyTwoWeekLow", min(closes_1y))
    pct_from_52h = ((current_price - week_52_high) / week_52_high) * 100
    pct_from_52l = ((current_price - week_52_low) / week_52_low) * 100

    avg_volume_20d = sum(volumes[-20:]) / min(len(volumes), 20) if volumes else 0
    current_volume = volumes[-1] if volumes else 0
    volume_ratio = current_volume / avg_volume_20d if avg_volume_20d else 1.0

    dates = [d.strftime("%Y-%m-%d") for d in hist_3mo.index.tolist()]

    data = {
        "ticker": ticker.upper(),
        "name": info.get("longName", info.get("shortName", ticker.upper())),
        "sector": info.get("sector", "N/A"),
        "industry": info.get("industry", "N/A"),
        "current_price": round(current_price, 2),
        "price_change": round(price_change, 2),
        "price_change_pct": round(price_change_pct, 2),
        "market_cap": info.get("marketCap"),
        "trailing_pe": info.get("trailingPE"),
        "forward_pe": info.get("forwardPE"),
        "eps": info.get("trailingEps"),
        "dividend_yield": info.get("dividendYield"),
        "beta": info.get("beta"),
        "week_52_high": round(week_52_high, 2),
        "week_52_low": round(week_52_low, 2),
        "pct_from_52h": round(pct_from_52h, 2),
        "pct_from_52l": round(pct_from_52l, 2),
        "rsi": rsi,
        "macd": macd,
        "macd_signal": macd_signal,
        "macd_histogram": macd_hist,
        "avg_volume_20d": round(avg_volume_20d),
        "current_volume": round(current_volume),
        "volume_ratio": round(volume_ratio, 2),
        "chart_dates": dates,
        "chart_closes": [round(c, 2) for c in closes_3mo],
        "price_target_high": info.get("targetHighPrice"),
        "price_target_low": info.get("targetLowPrice"),
        "price_target_mean": info.get("targetMeanPrice"),
        "recommendation_key": info.get("recommendationKey", "N/A"),
        "analyst_count": info.get("numberOfAnalystOpinions"),
        "profit_margins": info.get("profitMargins"),
        "revenue_growth": info.get("revenueGrowth"),
        "earnings_growth": info.get("earningsGrowth"),
        "debt_to_equity": info.get("debtToEquity"),
        "current_ratio": info.get("currentRatio"),
        "free_cashflow": info.get("freeCashflow"),
        "return_on_equity": info.get("returnOnEquity"),
    }
    return data, None

def build_analysis_prompt(data):
    def fmt(val, prefix="", suffix="", decimals=2):
        if val is None:
            return "N/A"
        return f"{prefix}{round(val, decimals)}{suffix}"

    rsi_context = ""
    if data["rsi"] is not None:
        r = data["rsi"]
        if r > 70:
            rsi_context = f"RSI is {r} — overbought territory."
        elif r < 30:
            rsi_context = f"RSI is {r} — oversold territory."
        else:
            rsi_context = f"RSI is {r} — neutral range."

    macd_context = ""
    if data["macd"] is not None:
        if data["macd_histogram"] > 0:
            macd_context = f"MACD ({data['macd']}) is above signal ({data['macd_signal']}), bullish momentum."
        else:
            macd_context = f"MACD ({data['macd']}) is below signal ({data['macd_signal']}), bearish momentum."

    return f"""You are a professional equity analyst. Analyze the following stock data for {data['name']} ({data['ticker']}) and provide a clear BUY, SELL, or HOLD recommendation with concise reasoning.

=== FUNDAMENTAL DATA ===
Current Price: ${data['current_price']} ({'+' if data['price_change_pct'] >= 0 else ''}{data['price_change_pct']}% today)
Market Cap: {fmt(data['market_cap'], prefix='$')}
Trailing P/E: {fmt(data['trailing_pe'])}
Forward P/E: {fmt(data['forward_pe'])}
EPS (TTM): {fmt(data['eps'], prefix='$')}
Dividend Yield: {fmt(data['dividend_yield'], suffix='%') if data['dividend_yield'] else 'N/A'}
Beta: {fmt(data['beta'])}
Profit Margin: {fmt(data['profit_margins'], suffix='%') if data['profit_margins'] else 'N/A'}
Revenue Growth (YoY): {fmt(data['revenue_growth'], suffix='%') if data['revenue_growth'] else 'N/A'}
Earnings Growth (YoY): {fmt(data['earnings_growth'], suffix='%') if data['earnings_growth'] else 'N/A'}
Debt-to-Equity: {fmt(data['debt_to_equity'])}
Return on Equity: {fmt(data['return_on_equity'], suffix='%') if data['return_on_equity'] else 'N/A'}
Free Cash Flow: {fmt(data['free_cashflow'], prefix='$') if data['free_cashflow'] else 'N/A'}

=== TECHNICAL INDICATORS ===
52-Week High: ${data['week_52_high']} ({data['pct_from_52h']}% from current price)
52-Week Low: ${data['week_52_low']} (+{data['pct_from_52l']}% from current price)
{rsi_context}
{macd_context}
Volume Ratio vs 20-day avg: {data['volume_ratio']}x

=== ANALYST CONSENSUS ===
Analyst Recommendation: {data['recommendation_key'].upper() if data['recommendation_key'] != 'N/A' else 'N/A'}
Mean Price Target: {fmt(data['price_target_mean'], prefix='$')}
High Target: {fmt(data['price_target_high'], prefix='$')}
Low Target: {fmt(data['price_target_low'], prefix='$')}
Number of Analysts: {data['analyst_count'] or 'N/A'}

=== YOUR TASK ===
Based on this data, provide:
1. A single-word verdict on the first line: BUY, SELL, or HOLD
2. A confidence level: HIGH, MEDIUM, or LOW
3. 3-5 sentences of analysis covering the key reasons for your recommendation, mixing fundamental and technical factors.
4. 1-2 key risks to watch.

Format your response EXACTLY like this:
VERDICT: [BUY/SELL/HOLD]
CONFIDENCE: [HIGH/MEDIUM/LOW]
ANALYSIS: [your analysis here]
RISKS: [key risks here]"""

def call_ollama(prompt, model):
    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={"model": model, "prompt": prompt, "stream": False},
            timeout=120,
        )
        response.raise_for_status()
        return response.json().get("response", ""), None
    except requests.exceptions.ConnectionError:
        return None, "Cannot connect to Ollama. Make sure Ollama is running."
    except requests.exceptions.Timeout:
        return None, "Ollama request timed out. Try a smaller model."
    except Exception as e:
        return None, str(e)

def parse_ollama_response(text):
    result = {"verdict": "HOLD", "confidence": "LOW", "analysis": text, "risks": ""}
    lines = text.strip().split("\n")
    for line in lines:
        if line.startswith("VERDICT:"):
            v = line.replace("VERDICT:", "").strip().upper()
            if v in ["BUY", "SELL", "HOLD"]:
                result["verdict"] = v
        elif line.startswith("CONFIDENCE:"):
            c = line.replace("CONFIDENCE:", "").strip().upper()
            if c in ["HIGH", "MEDIUM", "LOW"]:
                result["confidence"] = c
        elif line.startswith("ANALYSIS:"):
            result["analysis"] = line.replace("ANALYSIS:", "").strip()
        elif line.startswith("RISKS:"):
            result["risks"] = line.replace("RISKS:", "").strip()
    return result

def get_ollama_models():
    try:
        resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=5)
        resp.raise_for_status()
        models = [m["name"] for m in resp.json().get("models", [])]
        return models
    except Exception:
        return []

@app.route("/")
def index():
    models = get_ollama_models()
    return render_template("index.html", models=models)

@app.route("/api/quick")
def quick_ticker():
    ticker = request.args.get("ticker", "").strip()
    if not ticker:
        return jsonify({"error": "No ticker"}), 400
    try:
        stock = yf.Ticker(ticker)
        hist = stock.history(period="2d")
        if hist.empty:
            return jsonify({"error": "No data"}), 404
        closes = hist["Close"].tolist()
        current = closes[-1]
        prev = closes[-2] if len(closes) > 1 else current
        change = current - prev
        change_pct = (change / prev) * 100 if prev else 0
        return jsonify({"price": round(current, 2), "change": round(change, 2), "change_pct": round(change_pct, 2)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/models")
def api_models():
    return jsonify(get_ollama_models())

@app.route("/api/analyze", methods=["POST"])
def analyze():
    body = request.get_json()
    ticker = body.get("ticker", "").strip().upper()
    model = body.get("model", "").strip()

    if not ticker:
        return jsonify({"error": "No ticker provided."}), 400
    if not model:
        return jsonify({"error": "No model selected."}), 400

    stock_data, err = get_stock_data(ticker)
    if err:
        return jsonify({"error": err}), 400

    prompt = build_analysis_prompt(stock_data)
    raw_response, err = call_ollama(prompt, model)
    if err:
        return jsonify({"error": err}), 500

    ai = parse_ollama_response(raw_response)
    return jsonify({"stock": stock_data, "ai": ai, "raw": raw_response})

if __name__ == "__main__":
    # 0.0.0.0 binds all interfaces — accessible at http://192.168.68.61:5000
    app.run(host="0.0.0.0", port=5000, debug=False)
