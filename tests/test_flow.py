"""
Bina Zerodha/Telegram ke poora flow test:  python -m pytest -q
Ek nakli (fake) Kite use hota hai, koi asli order nahi jaata.
"""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(WEBHOOK_KEY="testkey", TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")

import settings  # noqa: E402
import store  # noqa: E402


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    monkeypatch.setattr(store, "LOGS", tmp_path)


@pytest.fixture
def cfg():
    c = settings.load_config()
    c["mode"] = "paper"
    c["use_kite_candles"] = False
    return c


# ---------------- risk ----------------
def test_plan_trade_sizes_by_risk(cfg):
    from risk import plan_trade
    plan, _ = plan_trade(100, 95, cfg)          # risk Rs 5/share, max loss Rs 1000
    assert plan["qty"] == 200                  # min(1000/5, 25000/100)
    assert plan["risk_rs"] <= 1000
    assert plan["target"] == 110.0              # 1:2


def test_plan_trade_rejects_bad_sl(cfg):
    from risk import plan_trade
    plan, why = plan_trade(100, 101, cfg)
    assert plan is None and why


def test_guard_limits(cfg):
    from risk import Guard
    g = Guard(cfg)
    for _ in range(cfg["max_trades_per_day"]):
        assert g.can_trade(0)[0]
        g.record_trade()
    assert not g.can_trade(0)[0]


# ---------------- strategy (rules.yaml) ----------------
def make_df(close, vol=None, spread=1.0):
    vol = vol or [200000] * len(close)
    return pd.DataFrame({"open": close, "high": [c + spread for c in close],
                         "low": [c - spread for c in close], "close": close, "volume": vol})


def base_rules(**on):
    import strategy
    r = strategy.load_rules()
    for k in strategy.RULE_KEYS:
        r[k]["enabled"] = False
    r["candle_patterns"] = []
    for k, v in on.items():
        if k == "candle_patterns":
            r[k] = v
        else:
            r[k].update(v)
    return r


def test_no_rules_no_signal():
    import strategy
    df = make_df([100 + i for i in range(60)])
    assert strategy.check("X", df, base_rules()) is False


def test_ema_cross_and_volume():
    import strategy
    close = [100 - 0.1 * i for i in range(40)] + [96, 104]   # dheere neeche, phir achanak upar
    vol = [200000] * 41 + [900000]
    rules = base_rules(ema_cross={"enabled": True, "fast": 9, "slow": 21},
                       volume_spike={"enabled": True, "multiple": 1.5})
    assert strategy.check("X", make_df(close, vol), rules) is True
    vol_low = [200000] * 42
    assert strategy.check("X", make_df(close, vol_low), rules) is False


def test_candle_patterns():
    import strategy
    hammer = pd.Series({"open": 100, "close": 101, "high": 101.2, "low": 95})
    assert strategy.is_hammer(hammer) and not strategy.is_inverted_hammer(hammer)
    prev = pd.Series({"open": 105, "close": 100, "high": 106, "low": 99})
    cur = pd.Series({"open": 99.5, "close": 106, "high": 107, "low": 99})
    assert strategy.is_bullish_engulfing(prev, cur)


def test_min_price_filter():
    import strategy
    df = make_df([20 + i * 0.01 for i in range(60)])
    rules = base_rules(rsi={"enabled": True, "period": 14, "min": 0, "max": 100})
    assert strategy.check("X", df, rules) is False          # price < 50


# ---------------- scanner ----------------
def test_scanner_sends_only_matches(cfg, monkeypatch):
    import scanner
    import strategy
    from main import Engine
    rules = base_rules(rsi={"enabled": True, "period": 14, "min": 60, "max": 100})
    up = make_df([100 + i for i in range(60)])                # strong up -> RSI high
    down = make_df([200 - i for i in range(60)])              # down -> RSI low
    monkeypatch.setattr(scanner, "load_universe", lambda u: ["UPCO", "DOWNCO"])
    e = Engine(cfg)
    res = scanner.run_scan(e, rules, fetch=lambda syms: {"UPCO": up, "DOWNCO": down})
    assert [r["symbol"] for r in res] == ["UPCO"]
    assert res[0]["status"] == "waiting_confirm"


def test_universe_list():
    import scanner
    assert scanner.load_universe(["sbin", " tcs "]) == ["SBIN", "TCS"]


# ---------------- setup wizard helpers ----------------
def test_wizard_edits_keep_comments():
    import setup_wizard as w
    cfg = (ROOT / "config.yaml").read_text()
    out = w.set_top(cfg, "capital", 50000)
    assert "capital: 50000" in out and "# Kitne paise" in out
    rules = (ROOT / "rules.yaml").read_text()
    out = w.set_nested(rules, "ema_cross", "enabled", "true")
    out = w.set_nested(out, "rsi", "min", 55)
    import yaml
    y = yaml.safe_load(out)
    assert y["ema_cross"]["enabled"] is True and y["rsi"]["min"] == 55
    assert y["volume_spike"]["enabled"] is False            # baaki section nahi chhede


# ---------------- paper flow ----------------
def test_paper_signal_confirm_close(cfg):
    from main import Engine
    import paper_trade
    e = Engine(cfg)
    res = e.on_signal("SBIN", 800.0)
    assert res["status"] == "waiting_confirm"
    e.on_answer(res["id"], True)
    trades = store.read_json("paper_trades.json", [])
    assert len(trades) == 1 and trades[0]["state"] == "WAITING_ENTRY"
    t = paper_trade.close(res["id"], trades[0]["target"])
    assert t["pnl"] > 0


# ---------------- paper auto-tracking ----------------
def bars(rows, start="2026-12-07"):
    idx = pd.bdate_range(start, periods=len(rows))
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx).assign(volume=1)


def paper_with_trade(cfg, entry=100, sl=95, target=110):
    from paper_trade import PaperBroker
    from risk import Guard
    b = PaperBroker(cfg, Guard(cfg), lambda m: None)
    b.place_entry({"id": "p1", "symbol": "ABC", "qty": 10, "entry": entry, "sl": sl, "target": target,
                   "created": "2026-12-04T15:45:00"})
    return b


def test_paper_entry_then_target(cfg):
    b = paper_with_trade(cfg)
    ev = b.daily_update(lambda s: {"ABC": bars([[98, 99, 97, 98],        # entry nahi
                                                [99, 101, 98, 100.5],    # entry @100
                                                [101, 111, 100, 109]])})  # target
    t = b.trades()[0]
    assert t["state"] == "CLOSED" and t["entry_fill"] == 100 and t["exit_price"] == 110 and t["pnl"] == 100
    assert len(ev) == 2


def test_paper_gap_down_sl(cfg):
    b = paper_with_trade(cfg)
    b.daily_update(lambda s: {"ABC": bars([[99, 101, 98, 100], [93, 94, 90, 91]])})
    t = b.trades()[0]
    assert t["exit_price"] == 93 and t["pnl"] == -70 and t["exit_reason"].startswith("SL")


def test_paper_entry_expires(cfg):
    b = paper_with_trade(cfg)
    b.daily_update(lambda s: {"ABC": bars([[98, 99, 97, 98], [97, 98, 96, 97], [97, 98, 96, 97]])})
    assert b.trades()[0]["state"] == "CANCELLED"


def test_paper_update_is_incremental(cfg):
    b = paper_with_trade(cfg)
    first = bars([[99, 101, 98, 100]])
    b.daily_update(lambda s: {"ABC": first})
    assert b.trades()[0]["state"] == "OPEN"
    both = bars([[99, 101, 98, 100], [100, 105, 99, 104]])   # same pehli candle dobara aayi
    b.daily_update(lambda s: {"ABC": both})
    t = b.trades()[0]
    assert t["state"] == "OPEN" and t["last_checked"] == "2026-12-08"


# ---------------- Telegram commands ----------------
def test_commands(cfg):
    from main import Engine
    e = Engine(cfg)
    sent = []
    e.tg.send = lambda m, buttons=None: sent.append(m)
    e.on_text("/pause")
    assert e.paused and e.on_signal("SBIN", 800)["status"] == "skipped"
    e.on_text("/resume")
    assert not e.paused and e.on_signal("SBIN", 800)["status"] == "waiting_confirm"
    e.on_text("/status")
    e.on_text("/report")
    e.on_text("kuch bhi")
    assert any("Commands" in m for m in sent)


def test_daily_job_runs_paper_update_then_scan(cfg, monkeypatch):
    import scanner
    from main import Engine
    e = Engine(cfg)
    e.tg.send = lambda m, buttons=None: None
    monkeypatch.setattr(scanner, "load_universe", lambda u: ["UPCO"])
    rules = base_rules(rsi={"enabled": True, "period": 14, "min": 60, "max": 100})
    monkeypatch.setattr("strategy.load_rules", lambda path=None: rules)
    up = make_df([100 + i for i in range(60)])
    res = e.daily_job(today_only=False, fetch=lambda syms: {"UPCO": up})
    assert res[0]["status"] == "waiting_confirm"


def test_live_login_via_telegram(cfg, monkeypatch):
    import kite_login
    from main import Engine
    cfg = dict(cfg, mode="live")
    e = Engine(cfg)
    assert e.broker is None
    assert e.on_signal("SBIN", 800)["status"] == "skipped"
    sent = []
    e.tg.send = lambda m, buttons=None: sent.append(m)

    def fake_finish(text):
        assert "request_token=abc" in text
        store.write_json("access_token.json", {"day": __import__("datetime").date.today().isoformat(),
                                               "access_token": "x"})
        return "Test User"
    monkeypatch.setattr(kite_login, "finish_login", fake_finish)
    monkeypatch.setattr(kite_login, "get_kite", lambda: FakeKite())
    e.on_text("http://127.0.0.1:5000/?action=login&request_token=abc&status=success")
    assert e.broker is not None and "login ho gaya" in sent[-1]


def test_skip_button(cfg):
    from main import Engine
    e = Engine(cfg)
    res = e.on_signal("TCS", 3900.0)
    e.on_answer(res["id"], False)
    assert store.read_json("paper_trades.json", []) == []


def test_webhook_needs_key(cfg):
    from main import Engine
    from webhook import create_app
    app = create_app(Engine(cfg)).test_client()
    assert app.post("/chartink?key=wrong", json={"stocks": "SBIN"}).status_code == 403
    r = app.post("/chartink?key=testkey", json={"stocks": "SBIN,INFY", "trigger_prices": "800,1500"})
    assert r.status_code == 200 and len(r.get_json()) == 2


# ---------------- live flow with FAKE kite ----------------
class FakeKite:
    TRANSACTION_TYPE_BUY, TRANSACTION_TYPE_SELL = "BUY", "SELL"
    ORDER_TYPE_LIMIT = "LIMIT"
    GTT_TYPE_SINGLE, GTT_TYPE_OCO = "single", "two-leg"

    def __init__(self):
        self.gtts, self.n = {}, 0

    def place_gtt(self, **kw):
        self.n += 1
        self.gtts[self.n] = {"status": "active", "kw": kw, "orders": [{"result": None}] * len(kw["orders"])}
        return {"trigger_id": self.n}

    def get_gtt(self, i):
        return self.gtts[i]

    def delete_gtt(self, i):
        self.gtts[i]["status"] = "deleted"

    def trigger(self, i, leg, price, qty):
        g = self.gtts[i]
        g["status"] = "triggered"
        g["orders"] = [{"result": None}] * len(g["orders"])
        g["orders"][leg] = {"result": {"order_result": {"order_id": f"o{i}"}}}
        self.fill = {"status": "COMPLETE", "average_price": price, "filled_quantity": qty}

    def order_history(self, oid):
        return [self.fill]


def test_live_flow_entry_then_sl(cfg):
    from orders import LiveBroker
    from risk import Guard, plan_trade
    kite, msgs = FakeKite(), []
    b = LiveBroker(kite, cfg, Guard(cfg), msgs.append)
    plan, _ = plan_trade(500, 480, cfg)
    t = {"id": "abc", "symbol": "XYZ", "ref_price": 498, **plan}
    b.place_entry(t)
    assert kite.gtts[1]["kw"]["trigger_type"] == "single"

    kite.trigger(1, 0, 500.5, plan["qty"])
    b.sync()
    assert kite.gtts[2]["kw"]["trigger_type"] == "two-leg"
    assert kite.gtts[2]["kw"]["trigger_values"] == [plan["sl"], plan["target"]]

    kite.trigger(2, 0, 479.0, plan["qty"])       # SL hit
    b.sync()
    closed = store.read_json("open_trades.json", [])[0]
    assert closed["state"] == "CLOSED" and closed["pnl"] < 0
    assert b.open_count() == 0


def test_live_entry_expires(cfg):
    from orders import LiveBroker
    from risk import Guard, plan_trade
    kite = FakeKite()
    b = LiveBroker(kite, cfg, Guard(cfg), lambda m: None)
    plan, _ = plan_trade(500, 480, cfg)
    b.place_entry({"id": "e1", "symbol": "XYZ", "ref_price": 498, **plan})
    trades = store.read_json("open_trades.json", [])
    trades[0]["placed_at"] = (datetime.now() - timedelta(days=5)).isoformat()
    store.write_json("open_trades.json", trades)
    b.sync()
    assert kite.gtts[1]["status"] == "deleted"
    assert store.read_json("open_trades.json", [])[0]["state"] == "CANCELLED"


# ---------------- Time Machine ----------------
def tm_cfg(cfg):
    return dict(cfg, entry_valid_days=2)


def test_tm_walk_target_and_costs(cfg):
    import time_machine as tm
    df = bars([[100, 101, 99, 100],     # signal day (i=0)
               [100, 103, 99, 102],     # entry @102 (entry=102)
               [102, 112, 101, 111]])   # target 110
    plan = {"entry": 102, "sl": 98, "target": 110, "qty": 10}
    t, end = tm.walk(plan, df, 0, tm_cfg(cfg))
    assert t["fill"] == 102 and t["exit"] == 110 and t["why"] == "Target" and end == 2
    assert t["pnl"] == round(80 - (102 + 110) * 10 * tm.COST_PCT / 100, 2)
    assert t["r"] == 2.0


def test_tm_walk_no_entry_and_sl_first(cfg):
    import time_machine as tm
    plan = {"entry": 102, "sl": 98, "target": 110, "qty": 10}
    df = bars([[100, 101, 99, 100], [100, 101, 99, 100], [100, 101, 99, 100], [100, 120, 90, 100]])
    t, end = tm.walk(plan, df, 0, tm_cfg(cfg))
    assert t is None and end == 2                       # 2 din mein entry nahi
    df2 = bars([[100, 101, 99, 100], [101, 103, 100, 102], [102, 115, 95, 100]])
    t2, _ = tm.walk(plan, df2, 0, tm_cfg(cfg))
    assert t2["why"] == "SL" and t2["exit"] == 98       # ek hi candle mein dono -> SL pehle


def test_tm_no_lookahead(cfg, monkeypatch):
    """check() ko kabhi bhi signal day ke baad ki candle nahi milni chahiye."""
    import strategy
    import time_machine as tm
    df = make_df([100 + i * 0.5 for i in range(120)])
    seen = []

    def spy(symbol, window, rules=None):
        seen.append(window.index[-1])
        return False
    monkeypatch.setattr(strategy, "check", spy)
    tm.run_symbol("X", df, {}, cfg, 30)
    assert seen and all(a < b for a, b in zip(seen, seen[1:]))   # har din ek baar, aage badhte hue
    assert seen[-1] == df.index[-2]


def test_tm_run_report(cfg, monkeypatch, tmp_path):
    import scanner
    import time_machine as tm
    monkeypatch.setattr(tm, "LOGS", tmp_path)
    monkeypatch.setattr(scanner, "load_universe", lambda u: ["UPCO"])
    rules = base_rules(rsi={"enabled": True, "period": 14, "min": 55, "max": 100})
    close = []
    p = 100.0
    for i in range(400):                      # upar-neeche wala bazaar
        p *= 1.012 if (i // 15) % 2 == 0 else 0.99
        close.append(p)
    df = make_df(close, spread=1.5)
    df.index = __import__("pandas").bdate_range("2024-01-01", periods=len(df))
    trades, text = tm.run(rules=rules, cfg=cfg, years=1, fetch=lambda s: {"UPCO": df}, progress=lambda m: None)
    assert trades and "TIME MACHINE" in text and "Win rate" in text
    assert (tmp_path / "time_machine_trades.csv").exists()
    assert tm.equity_chart(trades, 1).exists()
