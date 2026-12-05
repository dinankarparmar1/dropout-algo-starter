"""
Telegram: alerts bhejna + ✅ Confirm / ❌ Skip buttons.
Order tabhi lagta hai jab AAP Confirm dabaate ho. (Full automation retail ke liye allowed nahi.)
"""
import time

import requests

from settings import env

API = "https://api.telegram.org/bot{token}/{method}"


def find_chat_id(token):
    """Bot ko /start bhejne ke baad aapka chat id apne aap nikaalta hai."""
    r = requests.get(API.format(token=token, method="getUpdates"), timeout=20)
    r.raise_for_status()
    for upd in reversed(r.json().get("result", [])):
        msg = upd.get("message") or upd.get("edited_message")
        if msg:
            return str(msg["chat"]["id"]), msg["chat"].get("first_name", "")
    return None, None


def send_once(token, chat_id, text):
    requests.post(API.format(token=token, method="sendMessage"),
                  json={"chat_id": chat_id, "text": text}, timeout=20).raise_for_status()


class Telegram:
    def __init__(self):
        self.token = env("TELEGRAM_BOT_TOKEN", required=False)
        self.chat_id = env("TELEGRAM_CHAT_ID", required=False)
        self.enabled = bool(self.token and self.chat_id)
        if not self.enabled:
            print("Telegram set nahi hai - messages sirf terminal mein dikhenge.")

    def _call(self, method, **data):
        r = requests.post(API.format(token=self.token, method=method), json=data, timeout=35)
        r.raise_for_status()
        return r.json()

    def send(self, text, buttons=None):
        if not self.enabled:
            print("\n[TELEGRAM]\n" + text + "\n")
            return
        data = {"chat_id": self.chat_id, "text": text}
        if buttons:
            data["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in buttons]]}
        try:
            self._call("sendMessage", **data)
        except Exception as e:
            print("Telegram send fail:", e)

    def send_photo(self, path, caption=""):
        if not self.enabled or not path:
            return
        try:
            with open(path, "rb") as f:
                r = requests.post(API.format(token=self.token, method="sendPhoto"),
                                  data={"chat_id": self.chat_id, "caption": caption[:1000]},
                                  files={"photo": f}, timeout=60)
            r.raise_for_status()
        except Exception as e:
            print("Telegram photo fail:", e)

    def ask_confirm(self, trade_id, text):
        self.send(text, buttons=[("✅ Confirm", f"ok:{trade_id}"), ("❌ Skip", f"no:{trade_id}")])

    def listen(self, on_answer, on_text=None):
        """Buttons + commands (/status, /report ...) ka wait (alag thread mein chalta hai)."""
        if not self.enabled:
            return
        offset = None
        while True:
            try:
                res = self._call("getUpdates", offset=offset, timeout=30,
                                 allowed_updates=["callback_query", "message"])
                for upd in res.get("result", []):
                    offset = upd["update_id"] + 1
                    cb, msg = upd.get("callback_query"), upd.get("message")
                    if cb:
                        # Sirf aapke chat se aaya button maana jaayega
                        if str(cb["message"]["chat"]["id"]) != str(self.chat_id):
                            continue
                        self._call("answerCallbackQuery", callback_query_id=cb["id"])
                        action, _, trade_id = cb["data"].partition(":")
                        on_answer(trade_id, action == "ok")
                    elif msg and on_text and msg.get("text"):
                        if str(msg["chat"]["id"]) != str(self.chat_id):
                            continue
                        on_text(msg["text"].strip())
            except Exception as e:
                print("Telegram listen error:", e)
                time.sleep(5)
