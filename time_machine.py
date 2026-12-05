"""
⏳ TIME MACHINE - aapke rules ko pichle saalon ke asli data pe chala ke dekho.

    python time_machine.py            -> pichle 2 saal
    python time_machine.py 3          -> pichle 3 saal
    Telegram pe:  /timemachine

Kaise chalta hai (bilkul live jaisa, bina future dekhe):
  - Har din sirf us din tak ki candles dekh ke rules.yaml check hota hai
  - Signal mila to entry AGLE din se (price "buy above" tode tabhi), max entry_valid_days din
  - Phir har din: pehle stop-loss check (safe side), phir target
  - Har trade ka size risk.py jaisa (capital, risk %), aur brokerage/slippage cost minus

Yaad rakho: purana result = future ki guarantee NAHI. Aaj ki Nifty list pe test hota hai,
to jo stocks beech mein index se bahar ho gaye wo isme nahi hain (survivorship bias).
"""
import csv
import sys

import strategy
from risk import plan_trade
from settings import LOGS, load_config

WINDOW = 260          # har din kitni purani candles dekhni hain (200 EMA ke liye kaafi)
COST_PCT = 0.1        # har side (buy + sell) pe brokerage + slippage ka andaaza, %


def walk(plan, df, i, cfg):
    """Signal day i ke baad trade chalao. Return (trade dict ya None, aakhri index)."""
    n = len(df)
    entry, sl, target, qty = plan["entry"], plan["sl"], plan["target"], plan["qty"]
    j, fill, fill_i = i + 1, None, None

    # 1) Entry ka wait
    while j < n and j <= i + cfg["entry_valid_days"]:
        bar = df.iloc[j]
        if bar["high"] >= entry:
            fill, fill_i = max(float(bar["open"]), entry), j
            break
        j += 1
    if fill is None:
        return None, min(i + cfg["entry_valid_days"], n - 1)

    def done(exit_price, k, why):
        gross = (exit_price - fill) * qty
        cost = (fill + exit_price) * qty * COST_PCT / 100
        return {
            "entry_date": str(df.index[fill_i])[:10], "exit_date": str(df.index[k])[:10],
            "fill": round(fill, 2), "sl": sl, "target": target, "qty": qty,
            "exit": round(exit_price, 2), "why": why,
            "pnl": round(gross - cost, 2),
            "r": round((exit_price - fill) / (fill - sl), 2) if fill > sl else 0.0,
            "days": k - fill_i,
        }, k

    # Usi din SL bhi toota? (safe side: haan)
    if df.iloc[fill_i]["low"] <= sl:
        return done(sl, fill_i, "SL")

    # 2) Exit ka wait
    for k in range(fill_i + 1, n):
        o, h, l = (float(df.iloc[k][c]) for c in ("open", "high", "low"))
        if o <= sl:
            return done(o, k, "SL gap")
        if l <= sl:
            return done(sl, k, "SL")
        if o >= target:
            return done(o, k, "Target gap")
        if h >= target:
            return done(target, k, "Target")
    return done(float(df.iloc[n - 1]["close"]), n - 1, "Abhi open")


def run_symbol(symbol, df, rules, cfg, start):
    trades, i, n = [], max(start, 30), len(df)
    while i < n - 1:
        window = df.iloc[max(0, i - WINDOW + 1): i + 1]
        if strategy.check(symbol, window, rules):
            lv = strategy.levels(symbol, float(window["close"].iloc[-1]), window, cfg)
            plan, _ = plan_trade(lv["entry"], lv["sl"], cfg)
            if plan:
                t, end = walk(plan, df, i, cfg)
                if t:
                    t.update(symbol=symbol, signal_date=str(df.index[i])[:10])
                    trades.append(t)
                i = end + 1      # ek stock mein ek time pe ek hi trade
                continue
        i += 1
    return trades


def run(rules=None, cfg=None, years=2, fetch=None, progress=print):
    from scanner import load_universe, yahoo_candles
    rules = rules or strategy.load_rules()
    cfg = cfg or load_config()
    if not strategy.any_rule_on(rules):
        return [], "⚠️ rules.yaml mein koi rule ON nahi hai. Pehle setup_wizard.py chalao."
    fetch = fetch or (lambda syms: yahoo_candles(syms, period=f"{years + 1}y"))
    symbols = load_universe(rules.get("universe", "nifty50"))
    progress(f"⏳ Time Machine: {len(symbols)} stocks, pichle {years} saal... (2-10 min lag sakte hain)")
    data = fetch(symbols)
    trades = []
    for sym, df in data.items():
        start = max(0, len(df) - years * 250)
        trades += run_symbol(sym, df, rules, cfg, start)
    trades.sort(key=lambda t: t["exit_date"])
    save_csv(trades)
    return trades, report(trades, years, len(data))


def report(trades, years, n_stocks):
    if not trades:
        return (f"⏳ TIME MACHINE ({years} saal, {n_stocks} stocks)\n\n"
                "Is period mein aapke rules pe ek bhi trade nahi bana. Rules bahut tight ho sakte hain.")
    closed = [t for t in trades if t["why"] != "Abhi open"]
    wins = [t for t in closed if t["pnl"] > 0]
    total = sum(t["pnl"] for t in trades)
    eq, peak, dd = 0.0, 0.0, 0.0
    for t in trades:
        eq += t["pnl"]
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    avg_w = sum(t["r"] for t in wins) / len(wins) if wins else 0
    losses = [t for t in closed if t["pnl"] <= 0]
    avg_l = sum(t["r"] for t in losses) / len(losses) if losses else 0
    best = max(trades, key=lambda t: t["pnl"])
    worst = min(trades, key=lambda t: t["pnl"])
    wr = 100 * len(wins) / len(closed) if closed else 0
    return (
        f"⏳ TIME MACHINE ({years} saal, {n_stocks} stocks)\n\n"
        f"Trades: {len(trades)}  (jeete {len(wins)}, hare {len(losses)}"
        + (f", abhi open {len(trades) - len(closed)}" if len(trades) > len(closed) else "") + ")\n"
        f"Win rate: {wr:.0f}%\n"
        f"Avg jeet: {avg_w:+.2f}R  |  Avg haar: {avg_l:+.2f}R\n"
        f"Total P&L: Rs {total:,.0f}  (costs ke baad)\n"
        f"Sabse bada girawat (max drawdown): Rs {dd:,.0f}\n"
        f"Best: {best['symbol']} Rs {best['pnl']:,.0f}  |  Worst: {worst['symbol']} Rs {worst['pnl']:,.0f}\n\n"
        "R = risk ka guna (1R = jitna SL pe jaata).\n"
        "⚠️ Purana result = future ki guarantee nahi. Har trade alag se size kiya gaya hai, "
        "ek saath kitne khule ho sakte the ye limit isme nahi lagi."
    )


def save_csv(trades):
    path = LOGS / "time_machine_trades.csv"
    cols = ["symbol", "signal_date", "entry_date", "exit_date", "fill", "sl", "target", "qty",
            "exit", "why", "r", "pnl", "days"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for t in trades:
            w.writerow({c: t.get(c, "") for c in cols})
    return path


def equity_chart(trades, years):
    """Equity curve PNG (Telegram pe bhejne ke liye). matplotlib na ho to None."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    if not trades:
        return None
    eq, xs, ys = 0.0, [], []
    for t in trades:
        eq += t["pnl"]
        xs.append(t["exit_date"])
        ys.append(eq)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=120)
    fig.patch.set_facecolor("#0E1015")
    ax.set_facecolor("#0E1015")
    ax.plot(range(len(ys)), ys, color="#F26B1D", linewidth=2)
    ax.fill_between(range(len(ys)), ys, 0, color="#F26B1D", alpha=0.15)
    ax.axhline(0, color="#5B6170", linewidth=0.8)
    ax.set_title(f"Time Machine: pichle {years} saal (paper, costs ke baad)", color="white", fontsize=12)
    ax.set_ylabel("Total P&L (Rs)", color="#B9BDC7")
    step = max(1, len(xs) // 6)
    ax.set_xticks(range(0, len(xs), step))
    ax.set_xticklabels([xs[i][:7] for i in range(0, len(xs), step)], color="#B9BDC7", fontsize=8)
    ax.tick_params(colors="#B9BDC7")
    for s in ax.spines.values():
        s.set_color("#2A2E37")
    fig.tight_layout()
    path = LOGS / "time_machine.png"
    fig.savefig(path, facecolor=fig.get_facecolor())
    plt.close(fig)
    return path


if __name__ == "__main__":
    yrs = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 2
    tr, text = run(years=yrs)
    print("\n" + text)
    if tr:
        png = equity_chart(tr, yrs)
        print(f"\nSaare trades: {LOGS / 'time_machine_trades.csv'}" + (f"\nChart: {png}" if png else ""))
