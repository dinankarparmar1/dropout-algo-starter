"""
Built-in scanner: Chartink ki zaroorat nahi.
Roz market band hone ke baad (config: scan_time) aapke rules.yaml ke hisaab
se saare stocks check karta hai. Data free Yahoo Finance se (yfinance).

Abhi turant scan chalana ho:   python main.py scan
"""
import io
from datetime import date

import pandas as pd
import requests

from settings import DATA

NSE_LISTS = {
    "nifty50": "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
    "nifty500": "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
}

# NSE se list download na ho to ye backup (lagbhag Nifty 50; NSE pe latest list check karte raho)
FALLBACK = """ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE BAJAJFINSV BEL
BHARTIARTL CIPLA COALINDIA DRREDDY EICHERMOT ETERNAL GRASIM HCLTECH HDFCBANK HDFCLIFE HINDALCO
HINDUNILVR ICICIBANK INDIGO INFY ITC JIOFIN JSWSTEEL KOTAKBANK LT M&M MARUTI MAXHEALTH NESTLEIND
NTPC ONGC POWERGRID RELIANCE SBILIFE SBIN SHRIRAMFIN SUNPHARMA TATACONSUM TATASTEEL TCS TECHM
TITAN TRENT ULTRACEMCO WIPRO""".split()


def load_universe(universe):
    if isinstance(universe, list):
        return [s.strip().upper() for s in universe if str(s).strip()]
    name = str(universe).lower()
    cache = DATA / f"universe_{name}.csv"
    if cache.exists() and date.fromtimestamp(cache.stat().st_mtime) == date.today():
        return pd.read_csv(cache)["Symbol"].tolist()
    try:
        r = requests.get(NSE_LISTS[name], headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df[["Symbol"]].to_csv(cache, index=False)
        return df["Symbol"].tolist()
    except Exception as e:
        print(f"NSE list download nahi hui ({e}). Backup Nifty 50 list use ho rahi hai.")
        return FALLBACK


def yahoo_candles(symbols, period="1y"):
    """{symbol: DataFrame(open, high, low, close, volume)} - Yahoo Finance se (free)."""
    try:
        import yfinance as yf
    except ImportError:
        raise SystemExit("yfinance install nahi hai: pip install -r requirements.txt")
    out = {}
    for i in range(0, len(symbols), 100):
        chunk = symbols[i:i + 100]
        raw = yf.download([f"{s}.NS" for s in chunk], period=period, interval="1d",
                          group_by="ticker", auto_adjust=False, progress=False, threads=True)
        for s in chunk:
            try:
                t = f"{s}.NS"
                if isinstance(raw.columns, pd.MultiIndex) and t in raw.columns.get_level_values(0):
                    df = raw[t]
                else:
                    df = raw
                df =df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna()
                if len(df):
                    out[s] = df
            except Exception:
                continue
    return out


def run_scan(engine, rules, fetch=yahoo_candles, today_only=False):
    import strategy
    engine.rules = rules
    if not strategy.any_rule_on(rules):
        engine.tg.send("⚠️ rules.yaml mein koi rule ON nahi hai. Pehle setup_wizard.py chalao.")
        return []
    symbols = load_universe(rules.get("universe", "nifty50"))
    print(f"Scan shuru: {len(symbols)} stocks...")
    data = fetch(symbols)
    if today_only:  # holiday pe purani candle dobara signal na de
        data = {s: df for s, df in data.items() if hasattr(df.index[-1], "date") and df.index[-1].date() == date.today()}
        if not data:
            print("Aaj ki candle nahi mili (holiday?). Scan skip.")
            return []
    hits = [s for s, df in data.items() if strategy.check(s, df, rules)]
    print(f"Scan khatam: {len(data)} stocks ka data mila, {len(hits)} match.")
    if not hits:
        engine.tg.send(f"🔍 Aaj ka scan: {len(data)} stocks check kiye, koi match nahi.")
    results = [engine.on_signal(s, float(data[s]["close"].iloc[-1]), source="scanner", candles=data[s])
               for s in hits]
    return results
