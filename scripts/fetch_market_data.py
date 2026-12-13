#!/usr/bin/env python3
"""
CryptoCalc JP — 国内暗号資産 Public API データ自動収集スクリプト（標準ライブラリのみ）
GMOコイン・bitbank・bitFlyerの板価格とGMO主要9銘柄の1h/4h RSI・200SMA乖離を
data/market_snapshot.json へ出力します。
"""

import datetime
import json
import os
import urllib.request
from pathlib import Path

UA = os.environ.get("CRYPTOCALC_UA", "Mozilla/5.0 (compatible; CryptoCalcJP-Bot/1.0)")
JST = datetime.timezone(datetime.timedelta(hours=9))

RSI_PAIRS = [
    ("BTC_JPY", "Bitcoin"),
    ("ETH_JPY", "Ethereum"),
    ("XRP_JPY", "XRP"),
    ("SOL_JPY", "Solana"),
    ("DOGE_JPY", "Dogecoin"),
    ("LTC_JPY", "Litecoin"),
    ("BCH_JPY", "Bitcoin Cash"),
    ("ADA_JPY", "Cardano"),
    ("SUI_JPY", "Sui"),
]

GMO_SPOT_FEES = {
    "BTC_JPY": (-0.01, 0.05),
    "ETH_JPY": (-0.01, 0.05),
    "XRP_JPY": (-0.01, 0.05),
    "SOL_JPY": (-0.03, 0.09),
    "DOGE_JPY": (-0.03, 0.09),
}
BITBANK_FEES = {
    "BTC_JPY": (0.00, 0.10),  # 2026-02-02 改定後
    "ETH_JPY": (-0.02, 0.12),
    "XRP_JPY": (-0.02, 0.12),
    "SOL_JPY": (-0.02, 0.12),
    "DOGE_JPY": (-0.02, 0.12),
}


def get_json(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def calc_rsi(closes, period: int = 14):
    if len(closes) < period + 1:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_g = sum(gains[:period]) / period
    avg_l = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_g = (avg_g * (period - 1) + gains[i]) / period
        avg_l = (avg_l * (period - 1) + losses[i]) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return round(100.0 - 100.0 / (1.0 + rs), 1)


def fetch_gmo_klines_1h(symbol: str, days_back: int = 10):
    now_jst = datetime.datetime.now(JST)
    # GMOコインのklinesは朝6:00 JSTで日付切替のため、0:00-5:59は前日扱い
    base_date = (now_jst - datetime.timedelta(days=1)).date() if now_jst.hour < 6 else now_jst.date()
    seen = {}
    for d in range(days_back, -1, -1):
        dt_str = (base_date - datetime.timedelta(days=d)).strftime("%Y%m%d")
        url = f"https://api.coin.z.com/public/v1/klines?symbol={symbol}&interval=1hour&date={dt_str}"
        try:
            data = get_json(url, timeout=8).get("data", [])
            for row in data:
                seen[int(row["openTime"])] = float(row["close"])
        except Exception:
            continue
    return [seen[k] for k in sorted(seen.keys())]


def fetch_gmo_klines_1d(symbol: str):
    now_jst = datetime.datetime.now(JST)
    seen = {}
    for yr in (now_jst.year - 1, now_jst.year):
        url = f"https://api.coin.z.com/public/v1/klines?symbol={symbol}&interval=1day&date={yr}"
        try:
            data = get_json(url, timeout=8).get("data", [])
            for row in data:
                seen[int(row["openTime"])] = float(row["close"])
        except Exception:
            continue
    return [seen[k] for k in sorted(seen.keys())]


def main():
    now_jst = datetime.datetime.now(JST)
    snapshot = {
        "fetched_at_jst": now_jst.strftime("%Y-%m-%d %H:%M JST"),
        "gmo_spot": {},
        "gmo_lev": {},
        "bitbank": {},
        "bitflyer": {},
        "rsi_pairs": [],
    }

    # 1. GMOコイン Ticker
    try:
        gmo_data = get_json("https://api.coin.z.com/public/v1/ticker").get("data", [])
        spot_map = {"BTC": "BTC_JPY", "ETH": "ETH_JPY", "XRP": "XRP_JPY", "SOL": "SOL_JPY", "DOGE": "DOGE_JPY"}
        for row in gmo_data:
            sym = row.get("symbol", "")
            if sym in spot_map:
                pair = spot_map[sym]
                mk, tk = GMO_SPOT_FEES[pair]
                snapshot["gmo_spot"][pair] = {
                    "ask": float(row["ask"]),
                    "bid": float(row["bid"]),
                    "last": float(row["last"]),
                    "maker": mk,
                    "taker": tk,
                }
            elif sym in GMO_SPOT_FEES:
                snapshot["gmo_lev"][sym] = {
                    "ask": float(row["ask"]),
                    "bid": float(row["bid"]),
                    "last": float(row["last"]),
                    "maker": 0.00,
                    "taker": 0.03,
                }
    except Exception as e:
        print(f"[WARN] GMO ticker fetch failed: {e}")

    # 2. bitbank Ticker
    for pair in ["BTC_JPY", "ETH_JPY", "XRP_JPY", "SOL_JPY", "DOGE_JPY"]:
        try:
            d = get_json(f"https://public.bitbank.cc/{pair.lower()}/ticker").get("data", {})
            mk, tk = BITBANK_FEES[pair]
            snapshot["bitbank"][pair] = {
                "ask": float(d["sell"]),
                "bid": float(d["buy"]),
                "last": float(d["last"]),
                "maker": mk,
                "taker": tk,
            }
        except Exception as e:
            print(f"[WARN] bitbank {pair} failed: {e}")

    # 3. bitFlyer Ticker
    for pair in ["BTC_JPY", "ETH_JPY", "XRP_JPY"]:
        try:
            d = get_json(f"https://api.bitflyer.com/v1/ticker?product_code={pair}")
            snapshot["bitflyer"][pair] = {
                "ask": float(d["best_ask"]),
                "bid": float(d["best_bid"]),
                "last": float(d["ltp"]),
                "maker": 0.15,
                "taker": 0.15,
            }
        except Exception as e:
            print(f"[WARN] bitFlyer {pair} failed: {e}")

    # 4. GMOコイン 9銘柄 RSI(14) & 200SMA乖離
    for pair, name in RSI_PAIRS:
        c1h = fetch_gmo_klines_1h(pair, days_back=10)
        if not c1h:
            continue
        last_p = c1h[-1]
        rsi1h = calc_rsi(c1h, 14)
        sma_slice = c1h[-200:] if len(c1h) >= 200 else c1h
        sma200 = sum(sma_slice) / len(sma_slice)
        dev200 = round((last_p - sma200) / sma200 * 100, 2) if sma200 > 0 else 0.0
        chg1h = round((last_p - c1h[-2]) / c1h[-2] * 100, 2) if len(c1h) >= 2 else 0.0
        chg24h = round((last_p - c1h[-25]) / c1h[-25] * 100, 2) if len(c1h) >= 25 else 0.0

        c4h = c1h[3::4] if len(c1h) >= 60 else c1h
        if len(c1h) % 4 != 0:
            c4h = c4h + [last_p]
        rsi4h = calc_rsi(c4h, 14)

        c1d = fetch_gmo_klines_1d(pair)
        rsi1d = calc_rsi(c1d, 14) if c1d else rsi4h

        snapshot["rsi_pairs"].append({
            "pair": pair,
            "name": name,
            "last": last_p,
            "rsi1h": rsi1h,
            "rsi4h": rsi4h,
            "rsi1d": rsi1d,
            "dev200": dev200,
            "chg1h": chg1h,
            "chg24h": chg24h,
        })

    out_path = Path(__file__).resolve().parent.parent / "data" / "market_snapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Wrote {out_path} ({len(snapshot['rsi_pairs'])} RSI pairs)")


if __name__ == "__main__":
    main()
