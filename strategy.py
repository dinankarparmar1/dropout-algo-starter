"""
=====================================================================
  STRATEGY
=====================================================================
Do tareeke:

  1) BINA CODING: rules.yaml mein rules on/off karo (setup_wizard.py
     ye aapse pooch ke bhar deta hai). Kuch aur karne ki zaroorat nahi.

  2) APNA CUSTOM RULE: neeche custom_check() mein Claude se code
     likhwao (PROMPTS.md ka Prompt #1). Ye rules.yaml ke rules ke
     SAATH chalta hai.

Koi bhi rule on nahi hai to system koi signal nahi dega (jaan-boojh ke).
Rules aapko khud chunne hain - ye koi recommendation nahi hai.
=====================================================================
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
STRATEGY_NAME = "Mere rules (rules.yaml)"

RULE_KEYS = ("ema_cross", "volume_spike", "price_above_ema", "rsi")


def load_rules(path=None):
    with open(path or ROOT / "rules.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def any_rule_on(rules):
    return any(rules.get(k, {}).get("enabled") for k in RULE_KEYS) or bool(rules.get("candle_patterns"))


# ---------------------------------------------------------------
#  2) APNA CUSTOM RULE (optional) - Claude se likhwao
# ---------------------------------------------------------------
def custom_check(symbol, candles):
    """True = pass. Default: kuch extra check nahi."""
    return True


# ---------------------------------------------------------------
#  Indicators + candle patterns
# ---------------------------------------------------------------
def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()


def rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, 1e-9)
    return 100 - 100 / (1 + rs)


def _parts(c):
    body = abs(c["close"] - c["open"])
    rng = max(c["high"] - c["low"], 1e-9)
    upper = c["high"] - max(c["open"], c["close"])
    lower = min(c["open"], c["close"]) - c["low"]
    return body, rng, upper, lower


def is_hammer(c):
    body, rng, upper, lower = _parts(c)
    return body <= 0.35 * rng and lower >= 2 * max(body, 0.01 * rng) and upper <= 0.25 * rng


def is_inverted_hammer(c):
    body, rng, upper, lower = _parts(c)
    return body <= 0.35 * rng and upper >= 2 * max(body, 0.01 * rng) and lower <= 0.25 * rng


def is_bullish_engulfing(prev, c):
    return (prev["close"] < prev["open"] and c["close"] > c["open"]
            and c["open"] <= prev["close"] and c["close"] >= prev["open"])


PATTERNS = {
    "hammer": lambda df: is_hammer(df.iloc[-1]),
    "inverted_hammer": lambda df: is_inverted_hammer(df.iloc[-1]),
    "bullish_engulfing": lambda df: is_bullish_engulfing(df.iloc[-2], df.iloc[-1]),
}


# ---------------------------------------------------------------
#  System yahi do functions call karta hai
# ---------------------------------------------------------------
def check(symbol, candles, rules=None):
    rules = rules if rules is not None else load_rules()

    # Candle data nahi (Chartink mode) -> Chartink scan pe bharosa
    if candles is None:
        return True
    if not any_rule_on(rules) or len(candles) < 30:
        return False

    close, vol, last = candles["close"], candles["volume"], candles.iloc[-1]
    avg_vol = vol.iloc[-21:-1].mean()

    if last["close"] < rules.get("min_price", 0) or avg_vol < rules.get("min_avg_volume", 0):
        return False

    r = rules.get("ema_cross", {})
    if r.get("enabled"):
        f, s = ema(close, r["fast"]), ema(close, r["slow"])
        if not (f.iloc[-2] <= s.iloc[-2] and f.iloc[-1] > s.iloc[-1]):
            return False

    r = rules.get("volume_spike", {})
    if r.get("enabled") and not vol.iloc[-1] > r["multiple"] * avg_vol:
        return False

    r = rules.get("price_above_ema", {})
    if r.get("enabled"):
        if len(close) < r["period"] or not last["close"] > ema(close, r["period"]).iloc[-1]:
            return False

    r = rules.get("rsi", {})
    if r.get("enabled"):
        v = rsi(close, r["period"]).iloc[-1]
        if not (r["min"] <= v <= r["max"]):
            return False

    pats = rules.get("candle_patterns") or []
    if pats and not any(PATTERNS[p](candles) for p in pats if p in PATTERNS):
        return False

    return bool(custom_check(symbol, candles))


def levels(symbol, trigger_price, candles, cfg):
    """Entry = signal candle high ke upar, SL = signal candle low."""
    buffer = cfg["entry_buffer_pct"] / 100
    if candles is not None and len(candles) > 0:
        last = candles.iloc[-1]
        entry = last["high"] * (1 + buffer)
        sl = last["low"]
        # Bahut lamba SL ho to fallback % pe cap
        if (entry - sl) / entry > cfg["fallback_sl_pct"] / 100 * 2:
            sl = entry * (1 - cfg["fallback_sl_pct"] / 100)
    else:
        entry = trigger_price * (1 + buffer)
        sl = entry * (1 - cfg["fallback_sl_pct"] / 100)
    return {"entry": float(entry), "sl": float(sl)}
