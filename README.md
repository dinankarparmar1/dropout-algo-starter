# 🤖 Dropout Algo Starter

**Apna khud ka trading system. Coding nahi aati? Koi baat nahi.**
Double-click karo, kuch sawaalon ke jawab do, aur ho gaya.

📘 **Poori step-by-step guide (PDF): [GUIDE.pdf](GUIDE.pdf)**

Banaya: [Dinankar Dev Parmar](https://www.instagram.com/dropout.trader__/) · Dropout Traders

> ⚠️ **Sirf education ke liye.** Ye koi "paisa chhaapne wali machine" nahi hai, aur isme koi ready strategy nahi hai. Rules aap khud chunte ho. Main SEBI-registered advisor nahi hoon. [DISCLAIMER.md](DISCLAIMER.md) zaroor padho.

---

## Ye karta kya hai?

```
Roz 3:45 PM  ──►  Scanner  ──►  Aapke rules  ──►  Telegram pe signal  ──►  ✅ Confirm  ──►  Order
               (Nifty 50/500)   (aapne chune)    (qty, SL, target ready)   (aap dabaoge)   (SL+target apne aap)
```

- **Scanner built-in hai:** roz market band hone ke baad stocks check karta hai (free Yahoo Finance data). Chartink ki zaroorat nahi.
- **Rules bina coding ke:** EMA crossover, volume spike, trend filter, RSI, candle patterns (hammer, inverted hammer, bullish engulfing). Setup ke waqt bas y/n bolna hai.
- **Risk apne aap:** quantity, stop-loss, target, aur daily limits system khud nikaalta hai.
- **Aakhri faisla aapka:** har trade Telegram pe ✅ Confirm / ❌ Skip ke saath aata hai. Zerodha ke hisaab se retail ke liye full automation allowed nahi hai, isliye order aapke confirm ke baad hi lagta hai.
- **⏳ Time Machine:** apne rules ko pichle 2-3 saal ke asli data pe chala ke dekho: kitne trades, win rate, P&L, max girawat, aur equity chart. Bina future dekhe, bilkul live jaisa.
- **Paper mode default:** jab tak aap khud live on nahi karte, koi asli order nahi jaata.

---

## ⚡ Shuru karo (3 step, ~15 minute, sirf ek baar)

### 1. Python (Windows pe apne aap)
Windows 10/11 pe `START.bat` khud Python install kar deta hai, phir use ek baar dobara double-click karna hota hai.
Na ho paaye to [python.org/downloads](https://www.python.org/downloads/) se install karo, **"Add Python to PATH" pe tick lagake**.

### 2. Ye repo download karo
Upar hara **Code** button → **Download ZIP** → Desktop pe extract karo.

### 3. `START.bat` pe double-click karo
(Mac/Linux: terminal mein `bash start.sh`)

Pehli baar ek **setup wizard** khulega aur 4 cheezein poochega:

| Sawaal | Example jawab |
|---|---|
| 1. Capital aur risk | Rs 1,00,000, 1% per trade |
| 2. Aapke rules | EMA crossover? y · Volume spike? y · Patterns: 1,3 |
| 3. Telegram | @BotFather se bot banao, token paste karo, bot ko "hi" bhejo. Chat ID apne aap mil jaata hai. |
| 4. Zerodha | Abhi skip (pehle paper trading) |

**Pehla kaam:** Telegram pe `/timemachine` bhejo. 2-5 minute mein pata chal jaayega ki aapke rules pichle 2 saal mein kaise chalte. Result pasand na aaye to `python setup_wizard.py` se rules badlo aur dobara try karo.

**Bas.** Wizard ke end mein "computer on hote hi apne aap chalu?" pe **y** bolo. Uske baad kuch nahi karna, sab kuch apne aap hoga.

---

## 📅 Roz ka kaam: sirf Telegram

| Kya | Kaun karta hai |
|---|---|
| System start | 🤖 Apne aap (computer on hote hi) |
| 3:45 PM scan | 🤖 Apne aap |
| Entry lagi? SL/target hit? (paper) | 🤖 Apne aap, roz daily candles se. Telegram pe message aata hai |
| Friday ko weekly report | 🤖 Apne aap |
| Signal pe ✅ Confirm / ❌ Skip | 👤 **Aap** (1 tap) |

**Telegram commands** (bot ko bhejo):

| Command | Kaam |
|---|---|
| `/status` | Open trades |
| `/report` | Ab tak ka win rate aur P&L |
| `/scan` | Abhi turant scan |
| `/timemachine` | ⏳ Rules ko pichle 2 saal pe test karo (result + chart) |
| `/pause` / `/resume` | Naye signals band / chalu |
| `/login` | Zerodha login link (live mode) |

---

## 🔴 Live trading (paper mein 1 mahina chalane ke baad)

Live mein ye 2 cheezein chahiye, aur yahan se kharcha shuru hota hai:

1. **Static IP wali machine:** 1 April 2026 se Zerodha API order sirf whitelisted static IP se lete hain. Sabse aasaan raasta ek chhota VPS hai (~Rs 300–800/month). Usme ye folder copy karo aur `bash start.sh` chalao.
2. **Kite Connect app:** [developers.kite.trade](https://developers.kite.trade) pe app banao.
   - Redirect URL: `http://127.0.0.1:5000/`
   - Profile → **IP Whitelist** mein static IP daalo (hafte mein sirf 1 baar badal sakte ho)

Phir `python setup_wizard.py` dobara chalao → Step 4 mein API key/secret daalo → LIVE on karo.

**Roz ka login (phone se, 30 second):** subah 8:30 baje Telegram pe Zerodha login link aata hai. Login aap khud karte ho (2FA). Uske baad jo page khulta hai (wo "site can't be reached" dikha sakta hai, ye normal hai), uske address bar ka link copy karke bot ko bhej do. Bas, aaj ke liye ho gaya.

Daam aur rules badalte rehte hain. Zerodha ki official site pe latest zaroor check karo.

---

## 🛠️ Aur customize karna hai? (optional)

| Kya karna hai | Kahan |
|---|---|
| Rules badalne hain | `python setup_wizard.py` dobara, ya `rules.yaml` seedha edit |
| Capital, risk, scan time, limits | `config.yaml` |
| Apna khud ka naya rule (koi bhi indicator) | `strategy.py` → `custom_check()`. Claude se likhwao: [PROMPTS.md](PROMPTS.md) |
| Chartink scan use karna hai | `config.yaml` mein `signal_source: chartink` → neeche dekho |

**Chartink mode (advanced):** Chartink Premium alert ka webhook URL:
`http://<STATIC_IP>:8000/chartink?key=<.env wala WEBHOOK_KEY>`

---

## 🛡️ Safety (pehle se on)
- ✅ Har order se pehle aapka Confirm
- ✅ Max loss per trade, max trades/day, max open positions, daily loss limit
- ✅ Har trade pe stop-loss + target (GTT OCO) apne aap
- ✅ Entry 2 din mein nahi lagi to apne aap cancel
- ✅ Koi rule on nahi = koi signal nahi
- ✅ `/pause` se kabhi bhi naye signals band

## ❌ Kya mat karna
- `.env` file kisi ko mat dena, upload mat karna (isme aapki chaabiyan hain)
- Login automate mat karna
- Apna bana algo dusron ko chalane ke liye mat dena/bechna. Rules ke hisaab se ye sirf aapke (aur family) ke liye hai.
- Bina paper testing ke live mat jaana

## 📁 Files
| File | Kaam |
|---|---|
| `START.bat` / `start.sh` | ⭐ Sab kuch yahi chalata hai |
| `setup_wizard.py` | Sawaal-jawab wala setup |
| `rules.yaml` | Aapke trading rules |
| `config.yaml` | Capital, risk, limits, paper/live, scan time |
| `scanner.py` | Built-in daily scanner |
| `time_machine.py` | ⏳ Pichle saalon pe rules ka test (`python time_machine.py 3` = 3 saal) |
| `strategy.py` | Rules ka logic + `custom_check()` |
| `risk.py` | Quantity, target, limits |
| `orders.py` | Zerodha GTT orders (live) |
| `paper_trade.py` | Practice mode + report |
| `telegram_bot.py` | Alerts + Confirm button |
| `kite_login.py` | Roz ka Zerodha login |
| `PROMPTS.md` | Claude ke ready prompts |

Developers ke liye tests: `python -m pytest -q`

---

Kuch atak jaaye? Error copy karke [claude.ai](https://claude.ai) pe [PROMPTS.md](PROMPTS.md) ka **Prompt #5** ke saath bhejo.

Banaya ❤️ se: **@dropout.trader__**. Follow karo, aise aur tools aate rahenge.
