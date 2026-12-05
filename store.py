"""JSON state + CSV trade journal. Sab kuch data/ aur logs/ folder mein save hota hai."""
import csv
import json
import threading
from datetime import datetime

from settings import DATA, LOGS

_lock = threading.Lock()

JOURNAL_FIELDS = ["time", "mode", "event", "id", "symbol", "qty", "entry", "sl", "target", "note"]


def read_json(name, default):
    path = DATA / name
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(name, obj):
    path = DATA / name
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
    tmp.replace(path)


def journal(mode, event, trade=None, note=""):
    """Har signal, confirm, order, fill, exit ka ek line ka record: logs/trades.csv"""
    trade = trade or {}
    row = {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": mode,
        "event": event,
        "id": trade.get("id", ""),
        "symbol": trade.get("symbol", ""),
        "qty": trade.get("qty", ""),
        "entry": trade.get("entry", ""),
        "sl": trade.get("sl", ""),
        "target": trade.get("target", ""),
        "note": note,
    }
    path = LOGS / "trades.csv"
    with _lock:
        new = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=JOURNAL_FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)
    print(f"[{row['time']}] {event} {row['symbol']} {note}")
