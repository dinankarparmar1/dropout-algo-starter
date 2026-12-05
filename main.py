"""
Dropout Algo Starter - sab kuch yahan se chalta hai.

    python main.py                    -> system start (roz apne aap scan + Telegram)
    python main.py scan               -> abhi turant ek scan chalao
    python main.py test SBIN 812.5    -> ek nakli signal bhej ke test karo

Flow:  Scanner / Chartink signal -> strategy.check -> strategy.levels -> risk.plan_trade
       -> Guard limits -> Telegram pe ✅ Confirm -> order (paper ya live)
"""
import sys
import threading
import time
import uuid
from datetime import date, datetime, timedelta

import strategy
from paper_trade import PaperBroker
from risk import Guard, plan_trade
from settings import load_config
from store import journal, read_json, write_json
from telegram_bot import Telegram

PENDING_FILE = "pending.json"


class Engine:
    def __init__(self, cfg):
        self.cfg = cfg
        self.rules = strategy.load_rules()
        self.tg = Telegram()
        self.guard = Guard(cfg)
        self.kite = None
        self._lock = threading.Lock()

        if cfg["mode"] == "live" or cfg["use_kite_candles"]:
            from kite_login import get_kite
            self.kite = get_kite()

        if cfg["mode"] == "live":
            from orders import LiveBroker
            self.broker = LiveBroker(self.kite, cfg, self.guard, self.tg.send)
            print("⚠️  LIVE MODE: confirm karne par ASLI order jaayega.")
        else:
            self.broker = PaperBroker(cfg, self.guard, self.tg.send)
            print("🧪 PAPER MODE: koi asli order nahi jaayega.")
        self._tokens = None

    # ---------- candle data (optional, paid Kite Connect) ----------
    def candles(self, symbol):
        if not (self.kite and self.cfg["use_kite_candles"]):
            return None
        import pandas as pd
        if self._tokens is None:
            self._tokens = {i["tradingsymbol"]: i["instrument_token"]
                            for i in self.kite.instruments(self.cfg["exchange"])}
        token = self._tokens.get(symbol)
        if not token:
            return None
        rows = self.kite.historical_data(token, date.today() - timedelta(days=120), date.today(), "day")
        return pd.DataFrame(rows) if rows else None

    # ---------- 1. signal aaya ----------
    def on_signal(self, symbol, price, source="manual", candles=None):
        if candles is None:
            try:
                candles = self.candles(symbol)
            except Exception as e:
                print(f"{symbol}: candle data nahi mila ({e}), fallback use hoga")

        if price is None and candles is None:
            return self._skip(symbol, "na price mila na candle data")
        if price is None:
            price = float(candles["close"].iloc[-1])

        if not strategy.check(symbol, candles, self.rules):
            return self._skip(symbol, "strategy rules pe fit nahi")

        lv = strategy.levels(symbol, price, candles, self.cfg)
        plan, why = plan_trade(lv["entry"], lv["sl"], self.cfg)
        if not plan:
            return self._skip(symbol, why)

        ok, why = self.guard.can_trade(self.broker.open_count())
        if not ok:
            return self._skip(symbol, why)

        trade = {"id": uuid.uuid4().hex[:6], "symbol": symbol, "ref_price": price, "source": source,
                 "created": datetime.now().isoformat(timespec="seconds"), **plan}
        with self._lock:
            pending = read_json(PENDING_FILE, {})
            pending[trade["id"]] = trade
            write_json(PENDING_FILE, pending)
        journal(self.cfg["mode"], "SIGNAL", trade, source)

        tag = "🧪 PAPER" if self.cfg["mode"] == "paper" else "⚠️ LIVE"
        self.tg.ask_confirm(trade["id"], (
            f"{tag} | {strategy.STRATEGY_NAME}\n\n"
            f"📈 {symbol}\n"
            f"Buy GTT above: Rs {plan['entry']}\n"
            f"Qty: {plan['qty']}  (lagega ~Rs {plan['value_rs']:,.0f})\n"
            f"Stop-loss: Rs {plan['sl']}\n"
            f"Target: Rs {plan['target']}\n"
            f"Max risk: Rs {plan['risk_rs']:,.0f}\n\n"
            f"{self.cfg['confirm_timeout_min']} min mein confirm karo. ID: {trade['id']}"
        ))
        return {"symbol": symbol, "status": "waiting_confirm", "id": trade["id"]}

    def _skip(self, symbol, why):
        journal(self.cfg["mode"], "SKIPPED", {"symbol": symbol}, why)
        return {"symbol": symbol, "status": "skipped", "reason": why}

    # ---------- 2. aapne button dabaya ----------
    def on_answer(self, trade_id, yes):
        with self._lock:
            pending = read_json(PENDING_FILE, {})
            trade = pending.pop(trade_id, None)
            write_json(PENDING_FILE, pending)
        if not trade:
            self.tg.send(f"ID {trade_id}: ye trade ab pending nahi hai.")
            return
        age = datetime.now() - datetime.fromisoformat(trade["created"])
        if age > timedelta(minutes=self.cfg["confirm_timeout_min"]):
            journal(self.cfg["mode"], "CONFIRM_EXPIRED", trade)
            self.tg.send(f"⏰ {trade['symbol']}: confirm ka time nikal gaya, skip.")
            return
        if not yes:
            journal(self.cfg["mode"], "USER_SKIPPED", trade)
            self.tg.send(f"❌ {trade['symbol']} skip kar diya.")
            return
        ok, why = self.guard.can_trade(self.broker.open_count())
        if not ok:
            self.tg.send(f"🚫 {trade['symbol']}: {why}")
            return
        try:
            self.broker.place_entry(trade)
            self.guard.record_trade()
            self.tg.send(f"✅ {trade['symbol']}: entry order laga diya ({self.cfg['mode']}).")
        except Exception as e:
            journal(self.cfg["mode"], "ORDER_ERROR", trade, str(e))
            self.tg.send(f"🔴 {trade['symbol']}: order fail - {e}")

    # ---------- 3. background check ----------
    def sync_loop(self, every_sec=60):
        while True:
            try:
                self.broker.sync()
            except Exception as e:
                print("sync error:", e)
            time.sleep(every_sec)


def scheduler_loop(engine):
    """Har weekday scan_time pe ek baar built-in scan."""
    from scanner import run_scan
    hh, mm = map(int, str(engine.cfg["scan_time"]).split(":"))
    last = read_json("last_scan.json", {}).get("day")
    while True:
        now = datetime.now()
        if now.weekday() < 5 and (now.hour, now.minute) >= (hh, mm) and last != date.today().isoformat():
            last = date.today().isoformat()
            write_json("last_scan.json", {"day": last})
            try:
                run_scan(engine, strategy.load_rules(), today_only=True)
            except Exception as e:
                engine.tg.send(f"🔴 Scan fail: {e}")
        time.sleep(30)


def run_server(engine):
    threading.Thread(target=engine.tg.listen, args=(engine.on_answer,), daemon=True).start()
    threading.Thread(target=engine.sync_loop, daemon=True).start()
    src = engine.cfg["signal_source"]
    engine.tg.send(f"🤖 System ON ({engine.cfg['mode']}). Signals: "
                   + ("roz " + str(engine.cfg["scan_time"]) + " baje scan" if src == "scanner" else "Chartink webhook"))
    if src == "chartink":
        from webhook import create_app
        create_app(engine).run(host=engine.cfg["host"], port=engine.cfg["port"])
    else:
        print(f"Roz {engine.cfg['scan_time']} baje (Mon-Fri) scan hoga. Band karne ke liye Ctrl+C.")
        scheduler_loop(engine)


def run_test(engine, symbol, price):
    res = engine.on_signal(symbol.upper(), price, source="test")
    print(res)
    if res["status"] == "waiting_confirm":
        if engine.tg.enabled:
            print("Telegram pe button dabao... (Ctrl+C se band)")
            engine.tg.listen(engine.on_answer)
        else:
            yes = input("Confirm karein? (y/n): ").strip().lower() == "y"
            engine.on_answer(res["id"], yes)


if __name__ == "__main__":
    engine = Engine(load_config())
    if len(sys.argv) == 4 and sys.argv[1] == "test":
        run_test(engine, sys.argv[2], float(sys.argv[3]))
    elif len(sys.argv) == 2 and sys.argv[1] == "scan":
        from scanner import run_scan
        threading.Thread(target=engine.tg.listen, args=(engine.on_answer,), daemon=True).start()
        res = run_scan(engine, engine.rules)
        waiting = [r for r in res if r["status"] == "waiting_confirm"]
        if waiting and engine.tg.enabled:
            print(f"{len(waiting)} signal Telegram pe bheje. Confirm karne tak ise chalne do (Ctrl+C se band).")
            while True:
                time.sleep(60)
        for r in waiting:
            yes = input(f"{r['symbol']} confirm karein? (y/n): ").strip().lower() == "y"
            engine.on_answer(r["id"], yes)
    else:
        run_server(engine)
