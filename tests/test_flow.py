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


# ---------------- strategy example ----------------
def test_example_strategy_detects_cross():
    import strategy
    close = [100 - i * 0.5 for i in range(40)] + [90, 99]   # neeche jaake achanak upar
    vol = [1000] * 41 + [5000]
    df = pd.DataFrame({"open": close, "high": [c + 1 for c in close], "low": [c - 1 for c in close],
                       "close": close, "volume": vol})
    assert strategy.check("TEST", df) is True


# ---------------- paper flow ----------------
def test_paper_signal_confirm_close(cfg):
    from main import Engine
    import paper_trade
    e = Engine(cfg)
    res = e.on_signal("SBIN", 800.0)
    assert res["status"] == "waiting_confirm"
    e.on_answer(res["id"], True)
    trades = store.read_json("paper_trades.json", [])
    assert len(trades) == 1 and trades[0]["state"] == "OPEN"
    t = paper_trade.close(res["id"], trades[0]["target"])
    assert t["pnl"] > 0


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
