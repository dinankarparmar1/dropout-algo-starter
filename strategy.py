"""
=====================================================================
  ⭐ AAPKI STRATEGY YAHAN ⭐
=====================================================================
Ye file aapki hai. Neeche ek SIMPLE EXAMPLE hai (EMA 9/21 crossover +
volume), sirf ye samjhane ke liye ki rules kaise likhte hain.
Ye koi recommendation nahi hai - ise as-it-is mat chalao.

Apne rules daalne ke liye PROMPTS.md ka Prompt #1 Claude ko do.

Do functions hain jo system call karta hai:

  check(symbol, candles)  -> True/False
      Chartink ne stock bheja. Kya ye sach mein aapke rules pe fit hai?
      candles = daily candles ka DataFrame (open, high, low, close, volume)
      ya None (agar use_kite_candles: false hai).

  levels(symbol, trigger_price, candles, cfg) -> {"entry": .., "sl": ..}
      Entry kahan aur stop-loss kahan. Target risk.py khud nikalta hai.
=====================================================================
"""

STRATEGY_NAME = "Example: EMA 9/21 crossover + volume (sirf demo)"


def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()


def check(symbol, candles):
    # Candle data nahi hai -> Chartink ke scan pe bharosa karo
    if candles is None or len(candles) < 30:
        return True

    close = candles["close"]
    fast, slow = ema(close, 9), ema(close, 21)

    # Rule 1: aaj fast EMA ne slow EMA ko neeche se upar cross kiya
    crossed_up = fast.iloc[-2] <= slow.iloc[-2] and fast.iloc[-1] > slow.iloc[-1]

    # Rule 2: aaj ka volume pichle 20 din ke average se 1.5x zyada
    avg_vol = candles["volume"].iloc[-21:-1].mean()
    volume_ok = candles["volume"].iloc[-1] > 1.5 * avg_vol

    # Yahan aur rules jodo (candle pattern, RSI, support/resistance ...)
    return bool(crossed_up and volume_ok)


def levels(symbol, trigger_price, candles, cfg):
    buffer = cfg["entry_buffer_pct"] / 100

    if candles is not None and len(candles) > 0:
        last = candles.iloc[-1]
        entry = last["high"] * (1 + buffer)   # signal candle ke high ke upar
        sl = last["low"]                       # signal candle ka low
    else:
        entry = trigger_price * (1 + buffer)
        sl = entry * (1 - cfg["fallback_sl_pct"] / 100)

    return {"entry": float(entry), "sl": float(sl)}
