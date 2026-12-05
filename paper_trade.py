"""
Paper trading = bina asli paise ke practice. mode: paper mein yahi chalta hai.
Koi bhi order Zerodha ko NAHI jaata. Sab kuch data/paper_trades.json + logs/trades.csv mein.

Paper trade ka result update karne ke liye (jab SL ya target hit ho):
    python paper_trade.py close <ID> <exit_price>

Report dekhne ke liye:
    python paper_trade.py report
"""
import sys

from store import journal, read_json, write_json

FILE = "paper_trades.json"


class PaperBroker:
    mode = "paper"

    def __init__(self, cfg, guard, notify):
        self.cfg, self.guard, self.notify = cfg, guard, notify

    def open_count(self):
        return sum(1 for t in read_json(FILE, []) if t["state"] == "OPEN")

    def place_entry(self, t):
        trades = read_json(FILE, [])
        t["state"] = "OPEN"
        trades.append(t)
        write_json(FILE, trades)
        journal(self.mode, "PAPER_ENTRY", t, "koi asli order nahi gaya")

    def sync(self):
        pass  # paper mode mein exit manually: python paper_trade.py close <ID> <price>


def close(trade_id, exit_price):
    trades = read_json(FILE, [])
    for t in trades:
        if t["id"] == trade_id and t["state"] == "OPEN":
            t["state"] = "CLOSED"
            t["exit_price"] = exit_price
            t["pnl"] = round((exit_price - t["entry"]) * t["qty"], 2)
            write_json(FILE, trades)
            journal("paper", "PAPER_CLOSED", t, f"exit={exit_price} pnl={t['pnl']}")
            return t
    raise SystemExit(f"Open paper trade '{trade_id}' nahi mila")


def report():
    trades = read_json(FILE, [])
    closed = [t for t in trades if t["state"] == "CLOSED"]
    open_ = [t for t in trades if t["state"] == "OPEN"]
    print(f"\nOpen trades: {len(open_)}")
    for t in open_:
        print(f"  {t['id']}  {t['symbol']:<12} qty {t['qty']:<5} entry {t['entry']}  SL {t['sl']}  T {t['target']}")
    if not closed:
        print("\nAbhi koi closed trade nahi.\n")
        return
    wins = [t for t in closed if t["pnl"] > 0]
    total = sum(t["pnl"] for t in closed)
    print(f"\nClosed trades: {len(closed)} | Win rate: {100 * len(wins) / len(closed):.0f}% | Total P&L: Rs {total:,.2f}")
    print("(Yaad rakho: paper result = asli result nahi. Slippage, brokerage, taxes alag se.)\n")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "report":
        report()
    elif len(sys.argv) == 4 and sys.argv[1] == "close":
        close(sys.argv[2], float(sys.argv[3]))
    else:
        print(__doc__)
