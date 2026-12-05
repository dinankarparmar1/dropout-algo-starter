"""
Zerodha Kite login - roz market khulne se pehle ek baar chalao:

    python kite_login.py

Zerodha ke rule ke hisaab se login (2FA) aapko khud karna hai. Ise automate mat karna.
Access token sirf us din ke liye valid hota hai.
"""
from datetime import date

from settings import env
from store import read_json, write_json

TOKEN_FILE = "access_token.json"


def _kite_class():
    try:
        from kiteconnect import KiteConnect
    except ImportError:
        raise SystemExit("kiteconnect install nahi hai: pip install -r requirements.txt")
    return KiteConnect


def get_kite():
    """Aaj ka saved token load karke KiteConnect object deta hai."""
    saved = read_json(TOKEN_FILE, {})
    if saved.get("day") != date.today().isoformat():
        raise RuntimeError("Aaj ka Kite login nahi hua. Pehle chalao: python kite_login.py")
    kite = _kite_class()(api_key=env("KITE_API_KEY"))
    kite.set_access_token(saved["access_token"])
    return kite


def login():
    KiteConnect = _kite_class()
    kite = KiteConnect(api_key=env("KITE_API_KEY"))
    print("\n1) Ye link browser mein kholo aur Zerodha login karo:\n")
    print("   ", kite.login_url())
    print("\n2) Login ke baad browser ka URL dekho. Usme 'request_token=XXXX' hoga.")
    request_token = input("\n   request_token yahan paste karo: ").strip()
    session = kite.generate_session(request_token, api_secret=env("KITE_API_SECRET"))
    write_json(TOKEN_FILE, {"day": date.today().isoformat(), "access_token": session["access_token"]})
    print(f"\n✅ Login ho gaya: {session.get('user_name', '')}. Ab chalao: python main.py")


if __name__ == "__main__":
    login()
