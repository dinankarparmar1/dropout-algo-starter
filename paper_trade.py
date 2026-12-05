"""
Paper trading = bina asli paise ke practice. mode: paper mein yahi chalta hai.
Koi bhi order Zerodha ko NAHI jaata.

Sab APNE AAP hota hai: roz scan se pehle system daily candles dekh ke
  - entry lagi ya nahi (price "Buy above" level tak gaya?)
  - stop-loss ya target hit hua ya nahi
check karta hai, aur Telegram pe bata deta hai.

Haath se kuch karna ho to (optional):
    python paper_trade.py report             -> result dekho
    python paper_trade.py close <ID> <price> -> kisi trade ko khud band karo
"""
import sys
from datetime import date, datetime

from store import journal, read_json, write_json

FILE = "paper_trades.json"
ACTIVE = ("WAITING_ENTRY", "OPEN")


def _day(x):
    return x.date() if hasattr(x, "date") else date.fromisoformat(str(x)[:10])


class PaperBroker:
    mode = "paper"

    def __init__(self, cfg, guard, notify):
        self.cfg, self.guard, self.notify = cfg, guard, notify

    def trades(self):
        return read_json(FILE, [])

    def open_count(self):
        return sum(1 for t in self.trades() if t["state"] in ACTIVE)

    def place_entry(self, t):
        trades = self.trades()
        t["state"] = "WAITING_ENTRY"
        t["signal_day"] = t["created"][:10]
        trades.append(t)
        write_json(FILE, trades)
        journal(self.mode, "PAPER_ENTRY_WAITING", t, f"buy above {t['entry']}")

    def sync(self):
        pass  # paper ka hisaab daily_update() roz ek baar karta hai

    # ---------------- roz ka automatic hisaab ----------------
    def daily_update(self, fetch):
        trades = self.trades()
        active = [t for t in trades if t["state"] in ACTIVE]
        if not active:
            return []
        data = fetch(sorted({t["symbol"] for t in active}))
        events = []
        for t in active:
            df = data.get(t["symbol"])
            if df is None or not len(df):
                continue
            events += self._walk(t, df)
        write_json(FILE, trades)
        return events

    def _walk(self, t, df):
        """Signal ke baad ki har daily candle pe entry / SL / target check."""
        events = []
        start = date.fromisoformat(t.get("last_checked") or t["signal_day"])
        bars = [(_day(i), r) for i, r in df.iterrows() if _day(i) > start]
        for day, bar in bars:
            if t["state"] == "WAITING_ENTRY":
                t["bars_waited"] = t.get("bars_waited", 0) + 1
                if bar["high"] >= t["entry"]:
                    t["entry_fill"] = round(max(float(bar["open"]), t["entry"]), 2)  # gap-up = open pe
                    t["state"], t["fill_day"] = "OPEN", day.isoformat()
                    journal(self.mode, "PAPER_FILLED", t, f"fill={t['entry_fill']}")
                    events.append(f"🟢 {t['symbol']} paper BUY @ {t['entry_fill']} (SL {t['sl']} | T {t['target']})")
                    # usi din SL bhi toot gaya? (conservative: haan maan lo)
                    if bar["low"] <= t["sl"]:
                        events.append(self._close(t, t["sl"], day, "SL (same day)"))
                        break
                elif t["bars_waited"] >= self.cfg["entry_valid_days"]:
                    t["state"] = "CANCELLED"
                    journal(self.mode, "PAPER_ENTRY_EXPIRED", t)
                    events.append(f"⚪ {t['symbol']} entry {self.cfg['entry_valid_days']} din mein nahi lagi, cancel")
                    break
            elif t["state"] == "OPEN":
                o, h, l = float(bar["open"]), float(bar["high"]), float(bar["low"])
                if o <= t["sl"]:
                    events.append(self._close(t, o, day, "SL (gap down)"))
                elif l <= t["sl"]:                          # SL pehle maano (safe side)
                    events.append(self._close(t, t["sl"], day, "SL"))
                elif o >= t["target"]:
                    events.append(self._close(t, o, day, "Target (gap up)"))
                elif h >= t["target"]:
                    events.append(self._close(t, t["target"], day, "Target"))
                if t["state"] == "CLOSED":
                    break
            t["last_checked"] = day.isoformat()
        if bars and t["state"] != "CLOSED":
            t["last_checked"] = bars[-1][0].isoformat()
        return events

    def _close(self, t, price, day, why):
        price = round(float(price), 2)
        pnl = round((price - t["entry_fill"]) * t["qty"], 2)
        t.update(state="CLOSED", exit_price=price, pnl=pnl, exit_day=day.isoformat(), exit_reason=why,
                 last_checked=day.isoformat())
        if pnl < 0:
            self.guard.record_loss(-pnl)
        journal(self.mode, "PAPER_CLOSED", t, f"{why} exit={price} pnl={pnl}")
        return f"{'✅' if pnl >= 0 else '🔴'} {t['symbol']} {why} @ {price} | P&L Rs {pnl:,.0f}"


# ---------------- report (Telegram + terminal dono) ----------------
def status_text(trades):
    active = [t for t in trades if t["state"] in ACTIVE]
    if not active:
        return "Abhi koi open trade nahi."
    lines = [f"Open trades: {len(active)}"]
    for t in active:
        st = "entry ka wait" if t["state"] == "WAITING_ENTRY" else f"bought @ {t.get('entry_fill', t['entry'])}"
        lines.append(f"• {t['symbol']} ({t['id']}) qty {t['qty']} | {st} | SL {t['sl']} | T {t['target']}")
    return "\n".join(lines)


def report_text(trades, since=None):
    closed = [t for t in trades if t["state"] == "CLOSED" and "pnl" in t
              and (since is None or t.get("exit_day", "9999") >= since)]
    head = "Is hafte" if since else "Ab tak"
    if not closed:
        return f"📊 {head}: koi closed trade nahi.\n\n" + status_text(trades)
    wins = [t for t in closed if t["pnl"] > 0]
    total = sum(t["pnl"] for t in closed)
    return (f"📊 {head} ka result\n"
            f"Closed trades: {len(closed)} | Jeete: {len(wins)} | Win rate: {100 * len(wins) / len(closed):.0f}%\n"
            f"Total P&L: Rs {total:,.0f}\n\n" + status_text(trades) +
            "\n\n(Paper result = asli result nahi. Brokerage, slippage, tax alag.)")


def close(trade_id, exit_price):
    trades = read_json(FILE, [])
    for t in trades:
        if t["id"] == trade_id and t["state"] in ACTIVE:
            t.setdefault("entry_fill", t["entry"])
            pnl = round((exit_price - t["entry_fill"]) * t["qty"], 2)
            t.update(state="CLOSED", exit_price=exit_price, pnl=pnl,
                     exit_day=datetime.now().date().isoformat(), exit_reason="manual")
            write_json(FILE, trades)
            journal("paper", "PAPER_CLOSED", t, f"manual exit={exit_price} pnl={pnl}")
            return t
    raise SystemExit(f"Open paper trade '{trade_id}' nahi mila")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "report":
        print(report_text(read_json(FILE, [])))
    elif len(sys.argv) == 4 and sys.argv[1] == "close":
        print(close(sys.argv[2], float(sys.argv[3])))
    else:
        print(__doc__)
