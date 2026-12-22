# -*- coding: utf-8 -*-
"""
美股每日/每周雷达大屏（云端脱敏版） - 自动行情同步脚本
仅拉取公开市场数据（大盘资金、12大板块、关注股公开行情），不含任何个人账户/持仓/金额信息。
"""
import datetime
import json
import os
import sys
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_JS = os.path.join(BASE_DIR, "data.js")

MARKET_PROXIES = [
    {"symbol": "SPY",  "name": "标普500"},
    {"symbol": "QQQ",  "name": "纳指100"},
    {"symbol": "IWM",  "name": "罗素2000"},
    {"symbol": "DIA",  "name": "道琼斯"},
    {"symbol": "TLT",  "name": "20年美债"},
    {"symbol": "GLD",  "name": "黄金ETF"},
    {"symbol": "^VIX", "name": "恐慌指数"},
    {"symbol": "^TNX", "name": "10年美债收益率"},
]

SECTORS = [
    {"symbol": "SMH",  "name": "半导体"},
    {"symbol": "IGV",  "name": "AI软件"},
    {"symbol": "XLK",  "name": "科技"},
    {"symbol": "XLC",  "name": "通讯服务"},
    {"symbol": "XLY",  "name": "可选消费"},
    {"symbol": "XLF",  "name": "金融"},
    {"symbol": "XLV",  "name": "医疗创新"},
    {"symbol": "XLE",  "name": "能源"},
    {"symbol": "XLI",  "name": "工业"},
    {"symbol": "XLP",  "name": "必需消费"},
    {"symbol": "XLU",  "name": "公用事业"},
    {"symbol": "XLRE", "name": "房地产"},
]

WATCHLIST = [
    {"symbol": "APP",  "sector": "AI广告平台",     "support": 365.0, "note": "公开趋势观察位 $365"},
    {"symbol": "RDDT", "sector": "AI应用与社区",   "support": 84.6,  "note": "关注搜索流量与广告增速"},
    {"symbol": "CRDO", "sector": "高速互联/光通信", "support": 93.0,  "note": "公开趋势观察位 $93"},
    {"symbol": "MU",   "sector": "HBM与存储芯片",  "support": 580.0, "note": "关注 HBM/NAND 合约价"},
    {"symbol": "ALAB", "sector": "高速互联/PCIe",  "support": 167.1, "note": "AI集群互联板块联动"},
    {"symbol": "MRVL", "sector": "定制芯片/光互连", "support": 117.8, "note": "关注数据中心业务指引"},
    {"symbol": "AVGO", "sector": "AI ASIC/网络",   "support": 278.0, "note": "AI算力网络龙头风向标"},
    {"symbol": "TSM",  "sector": "先进制程代工",   "support": 321.1, "note": "关注产能利用率与关税动向"},
    {"symbol": "IBKR", "sector": "券商金融科技",   "support": None,  "note": "美股活跃度晴雨表"},
]


def fetch_yahoo_chart(symbol):
    enc = urllib.parse.quote(symbol, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{enc}?range=1mo&interval=1d"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        result = payload["chart"]["result"][0]
        meta = result.get("meta", {})
        timestamps = result.get("timestamp") or []
        quote = (result.get("indicators", {}).get("quote") or [{}])[0]
        raw_closes = quote.get("close") or []
        raw_vols = quote.get("volume") or []

        points = []
        for i, c in enumerate(raw_closes):
            if c is None:
                continue
            v = raw_vols[i] if i < len(raw_vols) and raw_vols[i] is not None else 0
            ts = timestamps[i] if i < len(timestamps) else None
            dt = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%m/%d") if ts else ""
            points.append((dt, float(c), float(v)))

        if not points:
            return None

        last_dt, last_close, last_vol = points[-1]
        price = float(meta.get("regularMarketPrice") or last_close)
        prev_close = points[-2][1] if len(points) >= 2 else float(meta.get("chartPreviousClose") or price)
        chg_1d = ((price - prev_close) / prev_close * 100.0) if prev_close else 0.0

        week_ref = points[-6][1] if len(points) >= 6 else points[0][1]
        chg_1w = ((price - week_ref) / week_ref * 100.0) if week_ref else 0.0

        prior_vols = [p[2] for p in points[:-1][-20:] if p[2] > 0]
        avg_vol = (sum(prior_vols) / len(prior_vols)) if prior_vols else 0.0
        vol_ratio = (last_vol / avg_vol) if (avg_vol > 0 and last_vol > 0) else None
        dollar_vol = (price * last_vol) if last_vol > 0 else None

        spark = [{"d": p[0], "c": round(p[1], 2)} for p in points[-10:]]
        return {
            "price": round(price, 2),
            "change1dPct": round(chg_1d, 2),
            "change1wPct": round(chg_1w, 2),
            "dollarVolume": round(dollar_vol, 0) if dollar_vol is not None else None,
            "volRatio": round(vol_ratio, 2) if vol_ratio is not None else None,
            "lastDate": last_dt,
            "sparkline": spark,
        }
    except Exception as e:
        print(f"[WARN] fetch failed for {symbol}: {e}")
        return None


def main():
    ok = 0
    total = len(MARKET_PROXIES) + len(SECTORS) + len(WATCHLIST)

    market = []
    for m in MARKET_PROXIES:
        q = fetch_yahoo_chart(m["symbol"])
        if q:
            ok += 1
        market.append({**m, **(q or {"price": None, "change1dPct": 0, "change1wPct": 0, "sparkline": []})})

    sectors = []
    for s in SECTORS:
        q = fetch_yahoo_chart(s["symbol"])
        if q:
            ok += 1
        sectors.append({**s, **(q or {"price": None, "change1dPct": 0, "change1wPct": 0, "sparkline": []})})

    stocks = []
    for w in WATCHLIST:
        q = fetch_yahoo_chart(w["symbol"])
        if q:
            ok += 1
        stocks.append({**w, **(q or {"price": None, "change1dPct": 0, "change1wPct": 0, "sparkline": []})})

    utc_now = datetime.datetime.now(datetime.timezone.utc)
    pt_now = utc_now - datetime.timedelta(hours=8)
    payload = {
        "updatedAtUTC": utc_now.strftime("%Y-%m-%d %H:%M UTC"),
        "updatedAtPT": pt_now.strftime("%Y-%m-%d %H:%M PT"),
        "quoteSuccess": f"{ok}/{total}",
        "market": market,
        "sectors": sectors,
        "stocks": stocks,
    }

    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write("window.RADAR_DATA = ")
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write(";\n")

    print(f"Cloud sync finished: {ok}/{total} quotes written to {OUT_JS}")
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
