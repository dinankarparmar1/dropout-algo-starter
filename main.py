"""
Dropout Algo Starter - sab kuch yahan se chalta hai (START.bat ise khud chalata hai).

    python main.py                    -> system start (sab kuch apne aap)
    python main.py scan               -> abhi turant ek scan
    python main.py test SBIN 812.5    -> ek nakli signal bhej ke test

Roz apne aap (Mon-Fri):
    08:30        live mode: Telegram pe Zerodha login link (login aap karte ho)
    scan_time    paper trades ka hisaab (entry/SL/target) -> naya scan -> signals
    Friday       weekly report

Telegram commands: /status /report /scan /timemachine /pause /resume /login /help
"""
import sys
import threading
import time
import uuid
from datetime import date, datetime, timedelta

import strategy
from paper_trade import ACTIVE, PaperBroker, report_text, status_text
from risk import Guard, plan_trade
from settings import load_config
from store import journal, read_json, write_json
from telegram_bot import Telegram

PENDING_FILE = "pending.json"
STATE_FILE = "engine_state.json"

HELP = ("🤖 Commands:\n"
        "/status - open trades\n"
        "/report - ab tak ka result\n"
        "/scan - abhi scan karo\n"
        "/timemachine - rules ko pichle 2 saal pe test karo\n"
        "/pause - naye signals band\n"
        "/resume - signals chalu\n"
        "/login - Zerodha login link (live mode)\n"
        "/help - ye list")


class Engine:
    def __init__(self, cfg):
        self.cfg = cfg
        self.rules = strategy.load_rules()
        self.tg = Telegram()
        self.guard = Guard(cfg)
        self.kite = None
        self.broker = None
        self._lock = threading.Lock()
        self._tokens = None

        if cfg["mode"] == "live":
            print("⚠️  LIVE MODE: confirm karne par ASLI order jaayega.")
            self.connect_kite()
        else:
            self.broker = PaperBroker(cfg, self.guard, self.tg.send)
            print("🧪 PAPER MODE: koi asli order nahi jaayega.")
            if cfg["use_kite_candles"]:
                self.connect_kite()

    # ---------- Zerodha ----------
    def connect_kite(self):
        """Aaj login hua hai to Kite + LiveBroker ready karo. Nahi to False."""
        from kite_login import get_kite, logged_in_today
        if not logged_in_today():
            return False
        self.kite = get_kite()
        if self.cfg["mode"] == "live":
            from orders import LiveBroker
            self.broker = LiveBroker(self.kite, self.cfg, self.guard, self.tg.send)
        return True

    def ask_login(self):
        from kite_login import login_url
        if not self.tg.enabled:
            from kite_login import login
            login()
            return self.connect_kite()
        self.tg.send("🔑 Zerodha login karo (aaj ke liye):\n" + login_url() +
                     "\n\nLogin ke baad jo page khulega (wo 'site can't be reached' dikha sakta hai, normal hai), "
                     "uske address bar ka POORA link copy karke yahan bhej do.")
        return False

    # ---------- state ----------
    def _state(self):
        return read_json(STATE_FILE, {})

    def _set(self, **kw):
        s = self._state()
        s.update(kw)
        write_json(STATE_FILE, s)

    @property
    def paused(self):
        return self._state().get("paused", False)

    def open_count(self):
        return self.broker.open_count() if self.broker else 0

    def all_trades(self):
        if isinstance(self.broker, PaperBroker):
            return self.broker.trades()
        return [dict(t, state="OPEN" if t["state"] in ("WAITING_ENTRY", "PROTECTED") else t["state"],
                     entry_fill=t.get("entry_fill", t["entry"]))
                for t in read_json("open_trades.json", [])]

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
        if self.paused:
            return self._skip(symbol, "system paused (/resume se chalu karo)")
        if self.broker is None:
            return self._skip(symbol, "Zerodha login nahi hua (/login)")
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

        ok, why = self.guard.can_trade(self.open_count())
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
        if self.broker is None:
            self.tg.send(f"🚫 {trade['symbol']}: pehle Zerodha login karo (/login)")
            return
        ok, why = self.guard.can_trade(self.open_count())
        if not ok:
            self.tg.send(f"🚫 {trade['symbol']}: {why}")
            return
        try:
            self.broker.place_entry(trade)
            self.guard.record_trade()
            self.tg.send(f"✅ {trade['symbol']}: entry order laga diya ({self.cfg['mode']}). "
                         f"Buy tab hoga jab price {trade['entry']} cross kare. Baaki sab system dekhega.")
        except Exception as e:
            journal(self.cfg["mode"], "ORDER_ERROR", trade, str(e))
            self.tg.send(f"🔴 {trade['symbol']}: order fail - {e}")

    # ---------- 3. Telegram commands ----------
    def on_text(self, text):
        cmd = text.split()[0].lower().split("@")[0]
        if "request_token=" in text:
            try:
                from kite_login import finish_login
                name = finish_login(text)
                self.connect_kite()
                self.tg.send(f"✅ Zerodha login ho gaya ({name}). Aaj ke signals ready.")
            except Exception as e:
                self.tg.send(f"🔴 Login fail: {e}\n/login se naya link lo.")
        elif cmd in ("/start", "/help"):
            self.tg.send(HELP)
        elif cmd == "/status":
            self.tg.send(("⏸ PAUSED\n" if self.paused else "") + status_text(self.all_trades()))
        elif cmd == "/report":
            self.tg.send(report_text(self.all_trades()))
        elif cmd == "/pause":
            self._set(paused=True)
            self.tg.send("⏸ Naye signals band. Open trades ka SL/target chalta rahega. /resume se chalu.")
        elif cmd == "/resume":
            self._set(paused=False)
            self.tg.send("▶️ Signals chalu.")
        elif cmd == "/scan":
            self.tg.send("🔍 Scan shuru...")
            threading.Thread(target=self.daily_job, kwargs={"today_only": False}, daemon=True).start()
        elif cmd == "/timemachine":
            threading.Thread(target=self.time_machine, daemon=True).start()
        elif cmd == "/login":
            if self.cfg["mode"] != "live":
                self.tg.send("Paper mode mein login ki zaroorat nahi.")
            else:
                self.ask_login()
        else:
            self.tg.send("Samjha nahi. " + HELP)

    def time_machine(self, years=2, fetch=None):
        import time_machine as tm
        try:
            trades, text = tm.run(rules=strategy.load_rules(), cfg=self.cfg, years=years,
                                  fetch=fetch, progress=self.tg.send)
            self.tg.send(text)
            self.tg.send_photo(tm.equity_chart(trades, years), "Equity curve")
        except Exception as e:
            self.tg.send(f"🔴 Time Machine fail: {e}")

    # ---------- 4. roz ka kaam ----------
    def daily_job(self, today_only=True, fetch=None):
        """Paper trades update -> scan -> summary. Ye hi roz scan_time pe chalta hai."""
        from scanner import run_scan, yahoo_candles
        fetch = fetch or yahoo_candles
        if isinstance(self.broker, PaperBroker):
            for ev in self.broker.daily_update(fetch):
                self.tg.send(ev)
        results = run_scan(self, strategy.load_rules(), fetch=fetch, today_only=today_only)
        n = sum(1 for r in results if r["status"] == "waiting_confirm")
        if n:
            self.tg.send(f"🔔 Aaj {n} signal mile. Upar wale messages mein Confirm/Skip karo.")
        if date.today().weekday() == 4:  # Friday
            monday = (date.today() - timedelta(days=4)).isoformat()
            self.tg.send(report_text(self.all_trades(), since=monday))
        return results

    def sync_loop(self, every_sec=60):
        while True:
            try:
                if self.broker and self.cfg["mode"] == "live":
                    self.broker.sync()
            except Exception as e:
                print("sync error:", e)
            time.sleep(every_sec)


def scheduler_loop(engine):
    hh, mm = map(int, str(engine.cfg["scan_time"]).split(":"))
    while True:
        now, today = datetime.now(), date.today().isoformat()
        st = engine._state()
        if now.weekday() < 5:
            # Live: subah login reminder
            if engine.cfg["mode"] == "live" and engine.broker is None and (now.hour, now.minute) >= (8, 30) \
                    and st.get("login_asked") != today:
                engine._set(login_asked=today)
                if not engine.connect_kite():
                    engine.ask_login()
            # Live: kal ka token aaj kaam nahi karta
            if engine.cfg["mode"] == "live" and engine.broker is not None:
                from kite_login import logged_in_today
                if not logged_in_today():
                    engine.broker = None
            # Roz ka scan
            if (now.hour, now.minute) >= (hh, mm) and st.get("last_scan") != today:
                engine._set(last_scan=today)
                try:
                    engine.daily_job(today_only=True)
                except Exception as e:
                    engine.tg.send(f"🔴 Scan fail: {e}")
        time.sleep(30)


def run_server(engine):
    threading.Thread(target=engine.tg.listen, args=(engine.on_answer, engine.on_text), daemon=True).start()
    threading.Thread(target=engine.sync_loop, daemon=True).start()
    src = engine.cfg["signal_source"]
    engine.tg.send(f"🤖 System ON ({engine.cfg['mode']}). "
                   + (f"Roz {engine.cfg['scan_time']} baje scan." if src == "scanner" else "Chartink webhook.")
                   + "\n/help se commands dekho.")
    if engine.cfg["mode"] == "live" and engine.broker is None:
        engine.ask_login()
    if src == "chartink":
        from webhook import create_app
        threading.Thread(target=scheduler_loop, args=(engine,), daemon=True).start()
        create_app(engine).run(host=engine.cfg["host"], port=engine.cfg["port"])
    else:
        print(f"Roz {engine.cfg['scan_time']} baje (Mon-Fri) scan hoga. Ye window khuli rehne do.")
        scheduler_loop(engine)


def run_test(engine, symbol, price):
    res = engine.on_signal(symbol.upper(), price, source="test")
    print(res)
    if res["status"] == "waiting_confirm":
        if engine.tg.enabled:
            print("Telegram pe button dabao... (Ctrl+C se band)")
            engine.tg.listen(engine.on_answer, engine.on_text)
        else:
            yes = input("Confirm karein? (y/n): ").strip().lower() == "y"
            engine.on_answer(res["id"], yes)


if __name__ == "__main__":
    engine = Engine(load_config())
    if len(sys.argv) == 4 and sys.argv[1] == "test":
        run_test(engine, sys.argv[2], float(sys.argv[3]))
    elif len(sys.argv) == 2 and sys.argv[1] == "scan":
        threading.Thread(target=engine.tg.listen, args=(engine.on_answer, engine.on_text), daemon=True).start()
        res = engine.daily_job(today_only=False)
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
