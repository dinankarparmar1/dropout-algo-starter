"""
Setup wizard - sirf sawaalon ke jawab do, baaki sab apne aap.
START.bat (Windows) / start.sh (Mac/Linux) ise pehli baar khud chalata hai.
Dobara setup karna ho:  python setup_wizard.py
"""
import re
import secrets
from pathlib import Path

from settings import ROOT

CFG = ROOT / "config.yaml"
RULES = ROOT / "rules.yaml"
ENV = ROOT / ".env"


# ---------------- file edit helpers (comments safe rehte hain) ----------------
def set_top(text, key, value):
    pat = re.compile(rf"^{re.escape(key)}:.*$", re.M)
    if not pat.search(text):
        raise KeyError(key)
    return pat.sub(f"{key}: {value}", text, count=1)


def set_nested(text, section, key, value):
    m = re.search(rf"^{re.escape(section)}:\n((?:[ \t]+.*\n?)+)", text, re.M)
    if not m:
        raise KeyError(section)
    block = re.sub(rf"^(\s+){re.escape(key)}:.*$", rf"\g<1>{key}: {value}", m.group(1), count=1, flags=re.M)
    return text[:m.start(1)] + block + text[m.end(1):]


def write_env(values):
    lines = [f"{k}={v}" for k, v in values.items()]
    ENV.write_text("# setup_wizard.py ne banaya. Ye file KABHI share/upload mat karna.\n" + "\n".join(lines) + "\n",
                   encoding="utf-8")


def read_env():
    out = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


# ---------------- sawaal poochne wale helpers ----------------
def ask(q, default=""):
    a = input(f"{q}" + (f" [{default}]" if default != "" else "") + ": ").strip()
    return a or str(default)


def ask_num(q, default, cast=float):
    while True:
        try:
            return cast(ask(q, default))
        except ValueError:
            print("  Sirf number likho.")


def yes(q, default="n"):
    return ask(q + " (y/n)", default).lower().startswith("y")


def title(t):
    print("\n" + "=" * 50 + f"\n  {t}\n" + "=" * 50)


# ---------------- wizard ----------------
def step_money(cfg):
    title("1/4  Paisa aur risk")
    capital = ask_num("Is system ko kitna capital dena hai (Rs)?", 100000, int)
    risk = ask_num("Ek trade mein max kitna % loss chalega?", 1)
    if risk > 2:
        print(f"  ⚠️  {risk}% matlab lagaatar 5 loss pe ~{risk * 5:.0f}% capital gaya. Soch lo.")
    rr = ask_num("Target kitne guna risk ka? (2 = 1:2)", 2)
    cfg = set_top(cfg, "capital", capital)
    cfg = set_top(cfg, "risk_per_trade_pct", risk)
    cfg = set_top(cfg, "reward_risk", rr)
    return cfg


def step_rules(rules):
    title("2/4  Aapke trading rules (aap chuno, koi suggestion nahi)")
    print("Jo rules 'y' karoge, wo sab ek saath match hone par hi signal aayega.\n")
    u = ask("Kaunse stocks scan karein? 1 = Nifty 50, 2 = Nifty 500", "1")
    rules = set_top(rules, "universe", "nifty500" if u == "2" else "nifty50")

    on = yes("EMA crossover (tez EMA dheemi ko upar cross kare)?")
    rules = set_nested(rules, "ema_cross", "enabled", str(on).lower())
    if on:
        rules = set_nested(rules, "ema_cross", "fast", ask_num("  Tez EMA", 9, int))
        rules = set_nested(rules, "ema_cross", "slow", ask_num("  Dheemi EMA", 21, int))

    on = yes("Volume spike (aaj volume average se zyada)?")
    rules = set_nested(rules, "volume_spike", "enabled", str(on).lower())
    if on:
        rules = set_nested(rules, "volume_spike", "multiple", ask_num("  Kitne guna?", 1.5))

    on = yes("Price kisi EMA ke upar ho (trend filter)?")
    rules = set_nested(rules, "price_above_ema", "enabled", str(on).lower())
    if on:
        rules = set_nested(rules, "price_above_ema", "period", ask_num("  EMA period", 200, int))

    on = yes("RSI range filter?")
    rules = set_nested(rules, "rsi", "enabled", str(on).lower())
    if on:
        rules = set_nested(rules, "rsi", "min", ask_num("  RSI kam se kam", 50))
        rules = set_nested(rules, "rsi", "max", ask_num("  RSI zyada se zyada", 70))

    print("\nCandle pattern (koi bhi ek ho to chalega). Numbers comma se likho, ya khaali chhodo:")
    print("  1 = hammer   2 = inverted_hammer   3 = bullish_engulfing")
    names = {"1": "hammer", "2": "inverted_hammer", "3": "bullish_engulfing"}
    picked = [names[x.strip()] for x in ask("Patterns", "").split(",") if x.strip() in names]
    rules = set_top(rules, "candle_patterns", "[" + ", ".join(picked) + "]")
    return rules


def step_telegram(envv):
    title("3/4  Telegram (phone pe alert + Confirm button)")
    if envv.get("TELEGRAM_CHAT_ID") and not yes("Telegram pehle se set hai. Dobara karna hai?"):
        return envv
    print("1. Telegram mein @BotFather kholo -> /newbot likho -> bot ka naam do")
    print("2. Wo ek TOKEN dega (jaise 123456:ABC-xyz...)")
    token = ask("Token yahan paste karo (skip ke liye Enter)", "")
    if not token:
        print("  Skip. Alerts sirf is screen pe dikhenge.")
        return envv
    from telegram_bot import find_chat_id, send_once
    for _ in range(3):
        input("3. Ab apne naye bot ko Telegram pe 'hi' bhejo, phir yahan Enter dabao...")
        try:
            chat_id, name = find_chat_id(token)
        except Exception as e:
            print(f"  Token galat lag raha hai ({e}). Dobara check karo.")
            return step_telegram(envv)
        if chat_id:
            send_once(token, chat_id, "✅ Dropout Algo Starter jud gaya! Signals yahin aayenge.")
            print(f"  ✅ Jud gaya ({name}). Telegram pe test message check karo.")
            envv.update(TELEGRAM_BOT_TOKEN=token, TELEGRAM_CHAT_ID=chat_id)
            return envv
        print("  Message nahi mila. Bot ko 'hi' bhejo aur dobara Enter dabao.")
    return envv


def step_zerodha(envv, cfg):
    title("4/4  Zerodha (sirf LIVE trading ke liye - abhi skip kar sakte ho)")
    print("Paper mode mein Zerodha ki zaroorat nahi. Pehle 1 mahina paper chalao.")
    if not yes("Abhi Zerodha Kite Connect jodna hai?"):
        cfg = set_top(cfg, "mode", "paper")
        return envv, cfg
    print("\n1. developers.kite.trade pe app banao")
    print("2. Redirect URL:  http://127.0.0.1:5000/")
    print("3. App ke page se API key aur API secret copy karo")
    envv["KITE_API_KEY"] = ask("API key", envv.get("KITE_API_KEY", ""))
    envv["KITE_API_SECRET"] = ask("API secret", envv.get("KITE_API_SECRET", ""))
    print("\n   Roz subah Telegram pe login link aayega: login karo, jo page khule uska link bot ko bhej do.")
    print("\n⚠️  Live order ke liye STATIC IP zaroori hai. Kite developer console ->")
    print("    Profile -> IP Whitelist mein us machine ka static IP daalo jahan ye chalega.")
    if yes("Static IP whitelist ho gaya aur LIVE mode on karna hai?"):
        cfg = set_top(cfg, "mode", "live")
        print("  ⚠️  LIVE mode ON. Har order se pehle Telegram pe Confirm aayega.")
    else:
        cfg = set_top(cfg, "mode", "paper")
    return envv, cfg


def step_autostart():
    title("Bonus  Apne aap chalu")
    if not yes("Computer on hote hi system apne aap chalu ho jaaye? (recommended)", "y"):
        return
    import os
    import platform
    import subprocess
    if platform.system() == "Windows":
        startup = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
        (startup / "DropoutAlgoStarter.bat").write_text(
            f'@echo off\r\ncd /d "{ROOT}"\r\nstart "Dropout Algo Starter" /min cmd /c START.bat\r\n', encoding="utf-8")
        print("  ✅ Ho gaya. Laptop on hote hi system chhoti window mein chalu ho jaayega.")
    else:
        line = f'@reboot cd "{ROOT}" && bash start.sh >> logs/run.log 2>&1'
        try:
            cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
            if line not in cur:
                subprocess.run(["crontab", "-"], input=cur.rstrip("\n") + "\n" + line + "\n", text=True, check=True)
            print("  ✅ Ho gaya (crontab @reboot).")
        except Exception as e:
            print(f"  Nahi ho paya ({e}). Ye line crontab -e mein khud daal do:\n  {line}")


def main():
    print("\n🤖 Dropout Algo Starter - Setup\n(Har sawaal mein [ ] wala default chahiye to bas Enter dabao)")
    cfg, rules, envv = CFG.read_text(encoding="utf-8"), RULES.read_text(encoding="utf-8"), read_env()
    cfg = step_money(cfg)
    rules = step_rules(rules)
    envv = step_telegram(envv)
    envv, cfg = step_zerodha(envv, cfg)
    step_autostart()
    envv.setdefault("WEBHOOK_KEY", secrets.token_urlsafe(24))
    for k in ("KITE_API_KEY", "KITE_API_SECRET", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        envv.setdefault(k, "")
    CFG.write_text(cfg, encoding="utf-8")
    RULES.write_text(rules, encoding="utf-8")
    write_env(envv)
    print("\n✅ Setup complete! Settings save ho gayi (config.yaml, rules.yaml, .env).")
    print("   Ab kuch nahi karna. Roz market band hone ke baad signal Telegram pe aayega.")
    print("   Telegram pe /help bhejo: /status, /report, /pause jaise commands milenge.\n")


if __name__ == "__main__":
    main()
