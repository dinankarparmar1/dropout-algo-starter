"""
Zerodha Kite login - roz market khulne se pehle ek baar (START.bat ye khud karta hai).

    python kite_login.py              -> login
    python kite_login.py --if-needed  -> sirf tab jab aaj ka login nahi hua aur zaroorat hai

Kite Connect app mein Redirect URL rakho:  http://127.0.0.1:5000/
Tab browser apne aap khulega, aap login karoge, aur token apne aap save ho jaayega.
(Login/2FA aap khud karte ho - Zerodha ke rule ke hisaab se ise automate nahi karna.)
"""
import sys
import time
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from settings import env, load_config
from store import read_json, write_json

TOKEN_FILE = "access_token.json"
PORT = 5000


def _kite_class():
    try:
        from kiteconnect import KiteConnect
    except ImportError:
        raise SystemExit("kiteconnect install nahi hai: pip install -r requirements.txt")
    return KiteConnect


def logged_in_today():
    return read_json(TOKEN_FILE, {}).get("day") == date.today().isoformat()


def get_kite():
    """Aaj ka saved token load karke KiteConnect object deta hai."""
    if not logged_in_today():
        raise RuntimeError("Aaj ka Kite login nahi hua. Pehle chalao: python kite_login.py")
    kite = _kite_class()(api_key=env("KITE_API_KEY"))
    kite.set_access_token(read_json(TOKEN_FILE, {})["access_token"])
    return kite


def _token_from(text):
    text = text.strip()
    if "request_token=" in text:
        return parse_qs(urlparse(text).query).get("request_token", [""])[0]
    return text


def _wait_for_redirect(timeout=180):
    """127.0.0.1:5000 pe Zerodha ke redirect ka wait karke request_token pakadta hai."""
    got = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            got["token"] = parse_qs(urlparse(self.path).query).get("request_token", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>✅ Login ho gaya. Ye tab band kar do.</h2>".encode())

        def log_message(self, *a):
            pass

    try:
        srv = HTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        return None
    srv.timeout = 1
    deadline = time.time() + timeout
    while not got.get("token") and time.time() < deadline:
        srv.handle_request()
    srv.server_close()
    return got.get("token")


def login_url():
    return _kite_class()(api_key=env("KITE_API_KEY")).login_url()


def finish_login(text):
    """Request token (ya poora redirect URL) se aaj ka access token banake save karta hai."""
    kite = _kite_class()(api_key=env("KITE_API_KEY"))
    session = kite.generate_session(_token_from(text), api_secret=env("KITE_API_SECRET"))
    write_json(TOKEN_FILE, {"day": date.today().isoformat(), "access_token": session["access_token"]})
    return session.get("user_name", "")


def login():
    """Terminal se login (Telegram set na ho tab)."""
    url = login_url()
    print("\nZerodha login khul raha hai... (na khule to ye link browser mein kholo)\n   " + url)
    opened = webbrowser.open(url)
    token = _wait_for_redirect() if opened else None
    if not token:
        print("\nLogin ke baad browser ke address bar ka POORA URL copy karke yahan paste karo:")
        token = _token_from(input("> "))
    print(f"\n✅ Zerodha login ho gaya: {finish_login(token)}")


if __name__ == "__main__":
    if "--if-needed" in sys.argv:
        cfg = load_config()
        if not (cfg["mode"] == "live" or cfg["use_kite_candles"]) or logged_in_today():
            sys.exit(0)
    login()
