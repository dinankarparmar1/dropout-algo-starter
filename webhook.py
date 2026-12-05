"""
Chartink -> yahan signal aata hai.

Chartink alert mein webhook URL daalo:
    http://<AAPKA_STATIC_IP>:8000/chartink?key=<WEBHOOK_KEY>

Chartink ye bhejta hai: {"stocks": "SBIN,TCS", "trigger_prices": "812.5,3901", "scan_name": "..."}
"""
import hmac

from flask import Flask, abort, jsonify, request

from settings import env


def create_app(engine):
    app = Flask(__name__)
    key = env("WEBHOOK_KEY")

    @app.get("/health")
    def health():
        return {"ok": True, "mode": engine.cfg["mode"]}

    @app.post("/chartink")
    def chartink():
        if not hmac.compare_digest(request.args.get("key", ""), key):
            abort(403)
        data = request.get_json(silent=True) or request.form.to_dict()
        stocks = [s.strip().upper() for s in str(data.get("stocks", "")).split(",") if s.strip()]
        prices = [p.strip() for p in str(data.get("trigger_prices", "")).split(",")]
        results = []
        for i, sym in enumerate(stocks):
            try:
                price = float(prices[i])
            except (IndexError, ValueError):
                price = None
            results.append(engine.on_signal(sym, price, source=data.get("scan_name", "chartink")))
        return jsonify(results)

    return app
