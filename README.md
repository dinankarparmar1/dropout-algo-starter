# 🤖 Dropout Algo Starter

**Apna khud ka trading system banao, Claude AI ki help se. Coding aani zaroori nahi.**

Banaya: [Dinankar Dev Parmar](https://www.instagram.com/dropout.trader__/) · Dropout Traders

> ⚠️ **Sirf education ke liye.** Ye koi "paisa chhaapne wali machine" nahi hai, aur isme koi ready strategy nahi hai. Main SEBI-registered advisor nahi hoon. Poora [DISCLAIMER.md](DISCLAIMER.md) padhe bina live mode mat chalana.

---

## Ye kya hai?

Ek **khaali dhaancha (template)**. Isme scanning, risk, order aur alert ka poora system ready hai. Bas **strategy aapki** hogi.

Apne rules aap `strategy.py` mein daaloge, Claude ki help se ([PROMPTS.md](PROMPTS.md) dekho). Isliye ye aapka **khud ka banaya (self-developed) algo** hoga, kisi aur ka nahi.

## Kaise kaam karta hai

```
Chartink scan  ──►  webhook.py  ──►  strategy.py  ──►  risk.py
(saare NSE stocks)   (signal aaya)   (aapke rules)    (qty, SL, target, limits)
                                                          │
                                                          ▼
                     orders.py   ◄──  ✅ Confirm  ◄──  Telegram
               (GTT buy, phir SL+target)   (AAP dabaoge)
```

1. **Chartink** roz aapka scan chalata hai aur match hone wale stocks webhook se bhejta hai.
2. **strategy.py** dobara check karta hai aur entry/SL nikaalta hai.
3. **risk.py** quantity nikaalta hai (max loss per trade fix) aur daily limits lagata hai.
4. **Telegram** pe poori trade detail aati hai, saath mein ✅ Confirm / ❌ Skip button.
5. Confirm karte hi **GTT buy** lagta hai. Fill hone par **GTT OCO** (stop-loss + target ek saath) lag jaata hai.
6. Har cheez `logs/trades.csv` mein record hoti hai.

**Confirm button kyun?** Zerodha ke hisaab se retail traders ke liye full automation allowed nahi hai, aur order lagane mein manual intervention chahiye. Isliye system sab kaam karta hai, par aakhri "haan" aap bolte ho.

---

## Kya chahiye aur kharcha (approx, khud check karo)

| Cheez | Kyun | Kharcha |
|---|---|---|
| Zerodha account | Trading | - |
| Kite Connect API | Orders (aur candle data paid plan mein) | Personal plan free (sirf orders); data wala plan paid |
| VPS / cloud server (static IP) | 1 April 2026 se API order sirf whitelisted static IP se jaata hai | ~Rs 300–800/month |
| Chartink Premium | Webhook alerts | Chartink ki site pe check karo |
| Telegram bot | Alerts + Confirm | Free |
| Python | Code chalane ke liye | Free |

Daam badalte rehte hain. Zerodha aur Chartink ki official site pe ek baar zaroor check karo.

---

## Setup (step by step)

### Step 1: Python + code
```bash
git clone https://github.com/dinankarparmar1/dropout-algo-starter.git
cd dropout-algo-starter
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
```

### Step 2: Pehle bina kisi API ke test karo
```bash
python main.py test SBIN 812.5
```
Terminal mein trade message aayega, `y` dabao. Phir `python paper_trade.py report` se dekho. Ye chal gaya, matlab code theek hai.

Tests chalane ho to: `python -m pytest -q`

### Step 3: Server + static IP
- Koi bhi VPS lo (AWS Lightsail, DigitalOcean, Hostinger VPS…). Unka public IP fixed (static) hona chahiye.
- Code wahan copy karo, Step 1 dobara karo.

### Step 4: Kite Connect
1. [developers.kite.trade](https://developers.kite.trade) pe account aur ek app banao.
2. Redirect URL: `http://127.0.0.1` (sirf token copy karna hai).
3. API key aur secret `.env` mein daalo.
4. Profile → **IP Whitelist** mein apne VPS ka static IP daalo. (Exchange rule: hafte mein sirf ek baar badal sakte ho, dhyaan se daalo.)

### Step 5: Telegram bot
1. Telegram pe **@BotFather** → `/newbot` → token `.env` mein `TELEGRAM_BOT_TOKEN` mein daalo.
2. Apne naye bot ko koi bhi message bhejo.
3. Browser mein kholo: `https://api.telegram.org/bot<TOKEN>/getUpdates` → `"chat":{"id": 12345...}` wala number `TELEGRAM_CHAT_ID` mein daalo.

### Step 6: Apni strategy likho (sabse important)
- [PROMPTS.md](PROMPTS.md) ka **Prompt #1** Claude ko do, apne rules ke saath.
- Claude jo `strategy.py` de, usse replace karo. `python -m pytest -q` chalake check karo.
- `config.yaml` mein capital aur risk set karo.

### Step 7: Chartink scan + webhook
1. [chartink.com](https://chartink.com) pe apne rules ka scan banao (Claude se Prompt #2 se banwa sakte ho).
2. Scan pe **Create Alert** → webhook URL:
   ```
   http://<AAPKA_STATIC_IP>:8000/chartink?key=<WEBHOOK_KEY>
   ```
   `WEBHOOK_KEY` wahi jo `.env` mein hai. Ye password jaisa hai, kisi ko mat dikhana.
3. Agar Chartink port 8000 wala URL accept na kare, to `config.yaml` mein `port: 80` karke chalao.

### Step 8: Chalao
```bash
python kite_login.py     # roz subah ek baar (login aap khud karoge)
python main.py           # server start
```

---

## Roz ka routine
1. Subah `python kite_login.py` (2 min).
2. Telegram pe signal aaye → detail dekho → ✅ ya ❌.
3. Hafte mein ek baar `logs/trades.csv` dekho: kya kaam kar raha hai, kya nahi.

## Paper se live kab?
- **Kam se kam 1 mahina / 20+ trades** paper mode mein.
- Paper mode mein exit apne aap track nahi hota. Jab SL ya target hit ho, likho: `python paper_trade.py close <ID> <price>`
- Result samajh mein aaye, tabhi `config.yaml` mein `mode: live` karo, aur shuru mein **chhote capital** se.

## Safety rules (code mein pehle se on)
- ✅ Har order se pehle aapka Confirm
- ✅ Max loss per trade, max trades per day, max open positions, daily loss limit
- ✅ Har trade pe stop-loss (OCO) apne aap
- ✅ Entry 2 din mein nahi lagi to apne aap cancel
- ✅ Webhook password-protected

## Kya mat karna
- ❌ `.env` file ya API key kabhi share/upload mat karna
- ❌ Login (2FA) automate mat karna
- ❌ Apna algo dusron ko chalane ke liye mat dena/bechna. Rules ke hisaab se ye sirf aapke aur family ke liye hai.
- ❌ Bina paper testing ke live mat jaana

## Files
| File | Kaam |
|---|---|
| `strategy.py` | ⭐ Aapke rules (yahi badalna hai) |
| `config.yaml` | Capital, risk, limits, paper/live |
| `main.py` | Sab jodne wala engine |
| `webhook.py` | Chartink se signal lena |
| `risk.py` | Quantity, target, daily limits |
| `orders.py` | Zerodha GTT orders (live) |
| `paper_trade.py` | Practice mode + report |
| `telegram_bot.py` | Alerts + Confirm button |
| `kite_login.py` | Roz ka Zerodha login |
| `PROMPTS.md` | Claude ke ready prompts |

---

Kuch atak jaaye? [PROMPTS.md](PROMPTS.md) ka **"Error theek karo"** prompt use karo.

Banaya ❤️ se: **@dropout.trader__**. Follow karo, aur aise aur tools aate rahenge.
