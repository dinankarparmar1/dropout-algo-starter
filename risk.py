"""
Risk management: quantity, target, aur daily limits.
Yahi file aapko bade nuksaan se bachati hai - isko weak mat karna.
"""
import math
from datetime import date

from store import read_json, write_json


def tick(price, size=0.05):
    """NSE pe price 0.05 ke multiple mein hona chahiye."""
    return round(round(price / size) * size, 2)


def plan_trade(entry, sl, cfg):
    """Entry aur SL se quantity aur target nikaalta hai. Galat ho to None + reason."""
    entry, sl = tick(entry), tick(sl)
    risk_per_share = entry - sl
    if risk_per_share <= 0:
        return None, "SL entry se neeche hona chahiye"

    max_loss = cfg["capital"] * cfg["risk_per_trade_pct"] / 100
    max_value = cfg["capital"] * cfg["max_capital_per_trade_pct"] / 100

    qty = min(math.floor(max_loss / risk_per_share), math.floor(max_value / entry))
    if qty < 1:
        return None, "capital/risk ke hisaab se 1 share bhi nahi aata"

    target = tick(entry + cfg["reward_risk"] * risk_per_share)
    return {
        "entry": entry,
        "sl": sl,
        "target": target,
        "qty": qty,
        "risk_rs": round(qty * risk_per_share, 2),
        "value_rs": round(qty * entry, 2),
    }, ""


class Guard:
    """Daily limits: max trades/day, max open positions, max daily loss."""

    FILE = "guard.json"

    def __init__(self, cfg):
        self.cfg = cfg

    def _state(self):
        s = read_json(self.FILE, {})
        if s.get("day") != date.today().isoformat():
            s = {"day": date.today().isoformat(), "trades": 0, "loss_rs": 0.0}
        return s

    def can_trade(self, open_positions):
        s = self._state()
        if s["trades"] >= self.cfg["max_trades_per_day"]:
            return False, "aaj ke max trades ho gaye"
        if open_positions >= self.cfg["max_open_positions"]:
            return False, "max open positions bhar gaye"
        if s["loss_rs"] >= self.cfg["capital"] * self.cfg["max_daily_loss_pct"] / 100:
            return False, "aaj ka max loss limit hit - kal milte hain"
        return True, ""

    def record_trade(self):
        s = self._state()
        s["trades"] += 1
        write_json(self.FILE, s)

    def record_loss(self, rs):
        s = self._state()
        s["loss_rs"] += max(0.0, rs)
        write_json(self.FILE, s)
