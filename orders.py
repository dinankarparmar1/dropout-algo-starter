"""
Zerodha pe asli orders (sirf mode: live mein use hota hai).

Flow:
  1. Confirm ke baad -> GTT BUY (signal candle high ke upar). Price wahan pahunchega tabhi buy.
  2. Buy fill hua -> GTT OCO (stop-loss + target ek saath).
  3. SL ya target hit -> trade closed, journal mein P&L.
  4. Entry N din tak nahi lagi -> GTT apne aap delete.

Trade states: WAITING_ENTRY -> PROTECTED -> CLOSED   (ya CANCELLED)
"""
from datetime import datetime, timedelta

from risk import tick
from store import journal, read_json, write_json

TRADES_FILE = "open_trades.json"


class LiveBroker:
    mode = "live"

    def __init__(self, kite, cfg, guard, notify):
        self.kite, self.cfg, self.guard, self.notify = kite, cfg, guard, notify

    # ---------- helpers ----------
    def _trades(self):
        return read_json(TRADES_FILE, [])

    def _save(self, trades):
        write_json(TRADES_FILE, trades)

    def open_count(self):
        return sum(1 for t in self._trades() if t["state"] in ("WAITING_ENTRY", "PROTECTED"))

    def _leg(self, side, qty, price):
        k = self.kite
        return {
            "transaction_type": k.TRANSACTION_TYPE_BUY if side == "BUY" else k.TRANSACTION_TYPE_SELL,
            "quantity": qty,
            "order_type": k.ORDER_TYPE_LIMIT,
            "product": self.cfg["product"],
            "price": price,
        }

    # ---------- step 1: entry ----------
    def place_entry(self, t):
        k = self.kite
        res = k.place_gtt(
            trigger_type=k.GTT_TYPE_SINGLE,
            tradingsymbol=t["symbol"],
            exchange=self.cfg["exchange"],
            trigger_values=[t["entry"]],
            last_price=t["ref_price"],
            # limit price thoda upar taaki gap-up pe bhi fill ho jaaye
            orders=[self._leg("BUY", t["qty"], tick(t["entry"] * 1.005))],
        )
        t.update(state="WAITING_ENTRY", entry_gtt=res["trigger_id"],
                 placed_at=datetime.now().isoformat(timespec="seconds"))
        trades = self._trades()
        trades.append(t)
        self._save(trades)
        journal(self.mode, "ENTRY_GTT_PLACED", t, f"gtt={res['trigger_id']}")

    # ---------- step 2-4: roz/har minute check ----------
    def sync(self):
        trades = self._trades()
        changed = False
        for t in trades:
            try:
                if t["state"] == "WAITING_ENTRY":
                    changed |= self._check_entry(t)
                elif t["state"] == "PROTECTED":
                    changed |= self._check_exit(t)
            except Exception as e:  # ek trade ki galti baaki ko na roke
                journal(self.mode, "SYNC_ERROR", t, str(e))
        if changed:
            self._save(trades)

    def _filled_order(self, gtt):
        """GTT ke andar se order nikaal ke dekho fill hua ya nahi."""
        for leg in gtt.get("orders", []):
            res = (leg.get("result") or {}).get("order_result") or {}
            oid = res.get("order_id")
            if oid:
                last = self.kite.order_history(oid)[-1]
                if last.get("status") == "COMPLETE":
                    return last
        return None

    def _check_entry(self, t):
        gtt = self.kite.get_gtt(t["entry_gtt"])
        if gtt.get("status") == "triggered":
            order = self._filled_order(gtt)
            if not order:
                return False
            t["entry_fill"] = float(order.get("average_price") or t["entry"])
            t["qty"] = int(order.get("filled_quantity") or t["qty"])
            k = self.kite
            res = k.place_gtt(
                trigger_type=k.GTT_TYPE_OCO,
                tradingsymbol=t["symbol"],
                exchange=self.cfg["exchange"],
                trigger_values=[t["sl"], t["target"]],
                last_price=t["entry_fill"],
                orders=[
                    self._leg("SELL", t["qty"], tick(t["sl"] * 0.99)),  # SL leg
                    self._leg("SELL", t["qty"], t["target"]),           # target leg
                ],
            )
            t.update(state="PROTECTED", exit_gtt=res["trigger_id"])
            journal(self.mode, "FILLED_SL_TARGET_SET", t, f"fill={t['entry_fill']}")
            self.notify(f"🟢 {t['symbol']} BUY fill @ {t['entry_fill']}\nSL {t['sl']} | Target {t['target']} laga diya")
            return True

        placed = datetime.fromisoformat(t["placed_at"])
        if datetime.now() - placed > timedelta(days=self.cfg["entry_valid_days"]):
            self.kite.delete_gtt(t["entry_gtt"])
            t["state"] = "CANCELLED"
            journal(self.mode, "ENTRY_EXPIRED", t)
            self.notify(f"⚪ {t['symbol']} entry {self.cfg['entry_valid_days']} din mein nahi lagi, cancel kar di")
            return True
        return False

    def _check_exit(self, t):
        gtt = self.kite.get_gtt(t["exit_gtt"])
        if gtt.get("status") != "triggered":
            return False
        order = self._filled_order(gtt)
        if not order:
            return False
        exit_price = float(order.get("average_price") or 0)
        pnl = round((exit_price - t["entry_fill"]) * t["qty"], 2)
        t.update(state="CLOSED", exit_price=exit_price, pnl=pnl)
        if pnl < 0:
            self.guard.record_loss(-pnl)
        journal(self.mode, "CLOSED", t, f"exit={exit_price} pnl={pnl}")
        self.notify(f"{'✅' if pnl >= 0 else '🔴'} {t['symbol']} closed @ {exit_price} | P&L Rs {pnl}")
        return True
