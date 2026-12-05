# 🧠 Claude ke ready prompts

**Kaise use karein:** [claude.ai](https://claude.ai) kholo → jo file chahiye uska poora code copy karke chat mein paste karo → neeche ka prompt bhejo. `[ ]` wali jagah apni details bharo.

> Claude se kabhi "best strategy batao" ya "kaunsa stock khareedun" mat poochna. Rules **aap** socho, Claude unhe code mein badlega.

---

## 1. Apna custom rule jodo ⭐
> Basic rules (EMA, volume, RSI, patterns) ke liye coding nahi chahiye: `python setup_wizard.py` chalao.
> Ye prompt tab ke liye hai jab koi naya indicator/rule chahiye jo wizard mein nahi hai.
```
Main "Dropout Algo Starter" use kar raha hoon. Ye meri strategy.py file hai:
[strategy.py ka code paste karo]

custom_check(symbol, candles) function mein ye rule jodo:
[jaise: aaj ka close pichle 20 din ke high se upar ho (breakout) / MACD line signal line ke upar ho / Supertrend green ho]

candles ek pandas DataFrame hai (open, high, low, close, volume), aakhri row = aaj.
Baaki file mat badalna. Har line pe simple Hinglish comment likhna.
Ek pytest test bhi likh do jo nakli candles se dikhaye ki rule sahi pakad raha hai.
```

## 2. Wahi rules Chartink scan mein
```
Meri strategy ke rules ye hain: [same rules]
Chartink.com ke scanner ke liye step-by-step batao ki ye conditions kaise banaun
(kaunsa dropdown, kaunsa indicator, kaunsi value). Daily timeframe, NSE cash stocks.
```

## 3. Candle pattern jodna
```
strategy.py mein ek function add karo jo [hammer / bullish engulfing / inverted hammer / morning star]
pehchane. Pattern ki definition comment mein likho (body, wick ka ratio).
Phir check() mein ise ek extra rule ki tarah jodo. Test bhi likho.
```

## 4. Backtest (pichla data pe check)
```
Mere paas daily OHLCV data ki CSV hai (columns: date, open, high, low, close, volume).
Meri strategy.py ke check() aur levels() use karke ek backtest.py likho:
- entry next din agar high toota, SL/target risk.py ke plan_trade() se
- brokerage + slippage 0.2% per side maan lo
- output: total trades, win rate, average win/loss, max drawdown, equity curve PNG
Look-ahead bias na ho, iska dhyaan rakhna aur batana ki kaise bachaya.
```

## 5. Error theek karo
```
Main Dropout Algo Starter chala raha hoon. Ye command chalaya: [command]
Ye error aaya:
[poora error paste karo]
Related file ka code: [paste]
Simple Hinglish mein batao galti kya hai aur exact fix kya hai.
```

## 6. Risk settings samjho
```
Mera capital Rs [X] hai. config.yaml mein risk_per_trade_pct [Y], reward_risk [Z].
Agar lagaatar 5 trade loss hon to kitna nuksaan hoga? Aur 10 mein se 4 jeete to?
Table bana ke samjhao. Koi recommendation nahi, sirf hisaab.
```

## 7. Naya safety rule
```
risk.py ke Guard class mein ye limit jodo: [jaise: ek hi sector ke 2 se zyada stocks nahi /
Friday ko naya trade nahi / result wale hafte mein skip]. Test bhi likho.
```

## 8. Trailing stop-loss
```
orders.py mein PROTECTED trades ke liye trailing SL jodo: [jaise: price 1R upar jaaye to SL entry pe,
2R pe SL 1R pe]. GTT OCO ko modify_gtt se update karna. Fake kite wale test ki tarah test likho.
```

## 9. Weekly report
```
logs/trades.csv padh ke ek weekly_report.py banao jo batayein: is hafte ke signals, kitne confirm kiye,
kitne skip, wins/losses, total P&L. Result Telegram pe bhi bhej de (telegram_bot.py ka Telegram class use karo).
```

## 10. Code samjhao
```
[koi bhi file paste karo]
Ye file line by line simple Hinglish mein samjhao, jaise main 10th class ka student hoon.
```

---

**Tip:** Har badlav ke baad `python -m pytest -q` chalao. Sab pass ho, tabhi aage badho.
