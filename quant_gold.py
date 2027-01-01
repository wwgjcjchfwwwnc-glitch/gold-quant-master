import os
import time
import json
import math
import datetime
import urllib.parse
import requests

TELEGRAM_TOKEN = os.environ.get("TG_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TG_CHAT_ID")

# إعدادات إدارة المخاطر (رأس مال 1000 دولار ومخاطرة 1% = 10 دولار للصفقة)
ACCOUNT_BALANCE = 1000.0
RISK_PERCENT = 1.0

def fetch_yahoo(symbol, interval="15m", range_str="5d"):
    p1 = "https" + "://"
    p2 = "query1." + "finance." + "yahoo." + "com"
    p3 = "/v8/finance/chart/" + symbol + f"?interval={interval}&range={range_str}"
    url = p1 + p2 + p3
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        res = requests.get(url, headers=headers, timeout=15).json()
        result_list = res.get("chart", {}).get("result")
        if not result_list or "timestamp" not in result_list[0]:
            print(f"تحذير: لم ترجع بيانات صالحة للرمز {symbol} (السوق مغلق أو عطلة)")
            return []

        result = result_list[0]
        timestamps = result["timestamp"]
        quote = result["indicators"]["quote"][0]

        bars = []
        for i in range(len(timestamps)):
            if quote["open"][i] is not None and quote["close"][i] is not None:
                bars.append({
                    "t": time.strftime('%H:%M', time.gmtime(timestamps[i])),
                    "o": round(quote["open"][i], 2),
                    "h": round(quote["high"][i], 2),
                    "l": round(quote["low"][i], 2),
                    "c": round(quote["close"][i], 2),
                    "v": quote["volume"][i] or 0
                })
        return bars
    except Exception as e:
        print(f"خطأ في الاتصال لجلب {symbol}: {e}")
        return []

def check_news_shield():
    try:
        p1 = "https" + "://nfs.faireconomy." + "media/ff_calendar_thisweek.json"
        news = requests.get(p1, timeout=10).json()
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        for event in news:
            if event.get("country") == "USD" and event.get("impact") == "High":
                ev_time = datetime.datetime.fromisoformat(event["date"]).astimezone(datetime.timezone.utc)
                diff_mins = abs((ev_time - now_utc).total_seconds()) / 60.0
                if diff_mins <= 60:
                    return False, event.get("title", "خبر اقتصادي أمريكي هام")
        return True, "الأجندة الاقتصادية آمنة ✅"
    except Exception:
        return True, "تعذر فحص الأجندة (استمرار التحليل)"

def check_intermarket():
    score_buy = 0
    score_sell = 0
    details = []
    try:
        dxy = fetch_yahoo("DX-Y.NYB", "15m", "5d")[-5:]
        if len(dxy) >= 2:
            if dxy[-1]['c'] < dxy[0]['o']:
                score_buy += 1
                details.append("الدولار هابط (يدعم الشراء)")
            elif dxy[-1]['c'] > dxy[0]['o']:
                score_sell += 1
                details.append("الدولار صاعد (يدعم البيع)")

        tnx = fetch_yahoo("%5ETNX", "15m", "5d")[-5:]
        if len(tnx) >= 2:
            if tnx[-1]['c'] < tnx[0]['o']:
                score_buy += 1
                details.append("عوائد السندات هابطة")
            elif tnx[-1]['c'] > tnx[0]['o']:
                score_sell += 1
                details.append("عوائد السندات صاعدة")

        silver = fetch_yahoo("SI=F", "15m", "5d")[-5:]
        if len(silver) >= 2:
            if silver[-1]['c'] > silver[0]['o']:
                score_buy += 1
                details.append("الفضة تؤكد الصعود")
            elif silver[-1]['c'] < silver[0]['o']:
                score_sell += 1
                details.append("الفضة تؤكد الهبوط")
    except Exception:
        details.append("بيانات الربط جزئية")
    return score_buy, score_sell, " | ".join(details) if details else "لا توجد بيانات ربط"

def run_quant_engine():
    is_safe, news_status = check_news_shield()
    if not is_safe:
        return {"blocked": True, "reason": news_status}

    bars = fetch_yahoo("GC=F", "15m", "5d")[-50:]
    if len(bars) < 40:
        print("السوق مغلق حالياً أو لا توجد شموع كافية للتحليل الكمي.")
        return None

    # 1. خوارزمية VWAP (متوسط السعر المرجح بالحجم)
    cum_pv = sum(((b['h'] + b['l'] + b['c']) / 3) * b['v'] for b in bars[-20:])
    cum_v = sum(b['v'] for b in bars[-20:])
    vwap = round(cum_pv / cum_v, 2) if cum_v > 0 else bars[-1]['c']

    # 2. خوارزمية المراجحة الإحصائية (Z-Score)
    closes = [b['c'] for b in bars[-20:]]
    mean_p = sum(closes) / len(closes)
    std_p = math.sqrt(sum((x - mean_p) ** 2 for x in closes) / len(closes))
    z_score = round((bars[-1]['c'] - mean_p) / std_p, 2) if std_p > 0 else 0

    # 3. خوارزمية التقلب الديناميكي (ATR)
    trs = [max(bars[i]['h'] - bars[i]['l'], abs(bars[i]['h'] - bars[i-1]['c']), abs(bars[i]['l'] - bars[i-1]['c'])) for i in range(-14, 0)]
    atr = round(sum(trs) / len(trs), 2)

    # 4. مدرسة السيولة و SMC + فيبوناتشي الذهبية
    recent = bars[-22:-2]
    liq_high = max(b['h'] for b in recent)
    liq_low = min(b['l'] for b in recent)
    fib_618_buy = round(liq_high - (liq_high - liq_low) * 0.618, 2)
    fib_618_sell = round(liq_low + (liq_high - liq_low) * 0.618, 2)

    # 5. تدفق الأوامر (CVD) والسلوك السعري (Engulfing)
    cvd_prev = (bars[-2]['c'] - bars[-2]['o']) * bars[-2]['v']
    cvd_curr = (bars[-1]['c'] - bars[-1]['o']) * bars[-1]['v']
    prev_b, curr_b = bars[-2], bars[-1]

    bull_engulf = curr_b['c'] > curr_b['o'] and curr_b['c'] > prev_b['h']
    bear_engulf = curr_b['c'] < curr_b['o'] and curr_b['c'] < prev_b['l']

    im_buy, im_sell, im_text = check_intermarket()

    # نظام التصويت الكمي والفني (من 10 نقاط)
    buy_points = 0
    sell_points = 0
    reasons = []

    if curr_b['c'] > vwap:
        buy_points += 2
        reasons.append("فوق VWAP المؤسساتي")
    else:
        sell_points += 2
        reasons.append("تحت VWAP المؤسساتي")

    if prev_b['l'] < liq_low and curr_b['c'] > liq_low:
        buy_points += 2
        reasons.append("سحب سيولة سفلي (SMC)")
    if prev_b['h'] > liq_high and curr_b['c'] < liq_high:
        sell_points += 2
        reasons.append("سحب سيولة علوي (SMC)")

    if z_score <= -1.2 or curr_b['l'] <= fib_618_buy:
        buy_points += 2
        reasons.append("تشبع بيعي إحصائي / فيبوناتشي 0.618")
    if z_score >= 1.2 or curr_b['h'] >= fib_618_sell:
        sell_points += 2
        reasons.append("تشبع شرائي إحصائي / فيبوناتشي 0.618")

    buy_points += im_buy
    sell_points += im_sell

    if bull_engulf and cvd_curr > cvd_prev:
        buy_points += 2
        reasons.append("شمعة ابتلاعية + تدفق شرائي (CVD)")
    if bear_engulf and cvd_curr < cvd_prev:
        sell_points += 2
        reasons.append("شمعة ابتلاعية + تدفق بيعي (CVD)")

    # حساب إدارة المخاطر وحجم العقد (Lot Size)
    risk_amount = ACCOUNT_BALANCE * (RISK_PERCENT / 100.0)
    sl_distance = max(round(atr * 1.5, 2), 2.5)
    lot_size = max(round(risk_amount / (sl_distance * 100), 2), 0.01)

    if buy_points >= 7 and bull_engulf:
        sl = round(curr_b['c'] - sl_distance, 2)
        tp = round(curr_b['c'] + (sl_distance * 2.5), 2)
        return {
            "blocked": False, "type": "BUY", "score": buy_points, "entry": curr_b['c'],
            "sl": sl, "tp": tp, "vwap": vwap, "z": z_score, "lot": lot_size,
            "reasons": " + ".join(reasons), "intermarket": im_text, "news": news_status, "bars": bars[-15:]
        }

    if sell_points >= 7 and bear_engulf:
        sl = round(curr_b['c'] + sl_distance, 2)
        tp = round(curr_b['c'] - (sl_distance * 2.5), 2)
        return {
            "blocked": False, "type": "SELL", "score": sell_points, "entry": curr_b['c'],
            "sl": sl, "tp": tp, "vwap": vwap, "z": z_score, "lot": lot_size,
            "reasons": " + ".join(reasons), "intermarket": im_text, "news": news_status, "bars": bars[-15:]
        }

    return None

def send_alert(res):
    tg_base = "https" + "://api." + "telegram." + "org/bot" + str(TELEGRAM_TOKEN)
    if res.get("blocked"):
        msg = f"⚠️ *درع حماية الأخبار نشط* ⚠️\nتم تعليق التداول مؤقتاً بسبب قرب صدور خبر اقتصادي خطير:\n• *{res['reason']}*"
        requests.post(tg_base + "/sendMessage", data={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"}, timeout=15)
        return

    labels = [b['t'] for b in res['bars']]
    closes = [b['c'] for b in res['bars']]
    vwap_line = [res['vwap'] for _ in range(15)]

    chart_config = {
        "type": "line",
        "data": {
            "labels": labels,
            "datasets": [
                {"label": "Gold Price", "data": closes, "borderColor": "gold", "fill": False},
                {"label": "Institutional VWAP", "data": vwap_line, "borderColor": "cyan", "fill": False}
            ]
        },
        "options": {"title": {"display": True, "text": f"Quant Master Engine - {res['type']} ({res['score']}/10)"}}
    }
    encoded = urllib.parse.quote(json.dumps(chart_config))
    chart_url = "https" + "://quickchart." + "io/chart?c=" + encoded

    direction = "شراء كمي مؤكد (BUY) 🟢" if res['type'] == "BUY" else "بيع كمي مؤكد (SELL) 🔴"
    caption = (
        f"🧠 *تقرير المحرك الكمي الشامل للذهب* 🧠\n\n"
        f"• *القرار:* {direction}\n"
        f"• *قوة التوافق:* {res['score']} من 10 نقاط ⭐\n"
        f"• *سعر الدخول:* {res['entry']}\n"
        f"• *وقف الخسارة (SL):* {res['sl']}\n"
        f"• *الهدف (TP):* {res['tp']}\n"
        f"• *حجم العقد المقترح (مخاطرة 1%):* `{res['lot']} Lot`\n\n"
        f"🔬 *تحليل الخوارزميات والأسواق:*\n"
        f"• *مؤشر VWAP:* {res['vwap']} | *انحراف Z-Score:* {res['z']}\n"
        f"• *توافق الأسواق:* {res['intermarket']}\n"
        f"• *المدارس المؤيدة:* {res['reasons']}\n"
        f"• *حالة الأخبار:* {res['news']}"
    )
    requests.post(tg_base + "/sendPhoto", data={"chat_id": TELEGRAM_CHAT_ID, "photo": chart_url, "caption": caption, "parse_mode": "Markdown"}, timeout=15)

signal = run_quant_engine()
if signal:
    send_alert(signal)
