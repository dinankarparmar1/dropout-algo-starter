"""config.yaml aur .env padhne wala chhota helper. Isko chhedne ki zaroorat nahi."""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LOGS = ROOT / "logs"
DATA.mkdir(exist_ok=True)
LOGS.mkdir(exist_ok=True)

load_dotenv(ROOT / ".env")


def load_config(path=None):
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if cfg.get("mode") not in ("paper", "live"):
        raise ValueError("config.yaml: mode sirf 'paper' ya 'live' ho sakta hai")
    if cfg["risk_per_trade_pct"] > 5:
        print("WARNING: risk_per_trade_pct 5% se zyada hai. Lagaatar 5 loss = capital ka 25%+ gaya.")
    return cfg


def env(name, required=True):
    val = os.getenv(name, "").strip()
    if required and not val:
        raise RuntimeError(f".env mein {name} khaali hai. README dekho.")
    return val
