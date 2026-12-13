#!/usr/bin/env python3
"""
CryptoCalc JP — 国内暗号資産 Public API 全銘柄自動収集スクリプト（標準ライブラリのみ）
GMOコイン・bitbank・bitFlyerの板価格と、国内板取引の約50銘柄（GMO＋bitbank合算）の
1h/4h/日足 RSI(14)・200SMA乖離を data/market_snapshot.json へ出力します。
"""

import concurrent.futures
import datetime
import json
import os
import urllib.request
from pathlib import Path

UA = os.environ.get("CRYPTOCALC_UA", "Mozilla/5.0 (compatible; CryptoCalcJP-Bot/1.0)")
JST = datetime.timezone(datetime.timedelta(hours=9))

MAJOR_ORDER = [
    "BTC_JPY", "ETH_JPY", "XRP_JPY", "SOL_JPY", "DOGE_JPY",
    "ADA_JPY", "BCH_JPY", "LTC_JPY", "SUI_JPY", "AVAX_JPY",
]

COIN_NAMES = {
    "BTC": "Bitcoin", "ETH": "Ethereum", "XRP": "XRP", "SOL": "Solana",
    "DOGE": "Dogecoin", "LTC": "Litecoin", "BCH": "Bitcoin Cash", "ADA": "Cardano",
    "SUI": "Sui", "AVAX": "Avalanche", "LINK": "Chainlink", "DOT": "Polkadot",
    "ATOM": "Cosmos", "XLM": "Stellar", "SHIB": "Shiba Inu", "PEPE": "Pepe",
    "ARB": "Arbitrum", "OP": "Optimism", "POL": "Polygon", "MATIC": "Polygon",
    "ASTR": "Astar", "FLR": "Flare", "MONA": "Monacoin", "TRX": "TRON",
    "TON": "Toncoin", "HBAR": "Hedera", "NEAR": "NEAR", "APT": "Aptos",
    "RENDER": "Render", "IMX": "Immutable", "GRT": "The Graph", "GALA": "Gala",
    "AXS": "Axie Infinity", "SAND": "The Sandbox", "MANA": "Decentraland",
    "CHZ": "Chiliz", "ENJ": "Enjin Coin", "BAT": "Basic Attention",
    "MKR": "Maker", "AAVE": "Aave", "UNI": "Uniswap", "LDO": "Lido DAO",
    "DAI": "Dai", "APE": "ApeCoin", "BNB": "BNB", "OMG": "OMG Network",
    "BOBA": "Boba Network", "OAS": "Oasys", "QTUM": "Qtum", "XYM": "Symbol",
    "IOST": "IOST", "MASK": "Mask Network", "CYBER": "Cyber", "KLAY": "Kaia",
    "KAIA": "Kaia", "ELF": "aelf", "FCR": "FCR Coin", "NAC": "NOT A HOTEL",
    "MNT": "Mantle", "WILD": "Wilder World", "VIRTUAL": "Virtuals",
    "PENGU": "Pudgy Penguins", "TRUMP": "Official Trump", "WLFI": "WLFI",
}

GMO_CORE_PAIRS = [
    "BTC_JPY", "ETH_JPY", "XRP_JPY", "SOL_JPY", "DOGE_JPY",
    "LTC_JPY", "BCH_JPY", "ADA_JPY", "SUI_JPY",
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


def get_json(url: str, timeout: int = 8):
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
    if avg_g == 0 and avg_l == 0:
        return 50.0
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return round(100.0 - 100.0 / (1.0 + rs), 1)


def compute_metrics(pair: str, source: str, c1h, c1d):
    if not c1h:
        return None
    sym = pair.split("_")[0]
    last_p = c1h[-1]
    rsi1h = calc_rsi(c1h, 14)
    sma_slice = c1h[-200:] if len(c1h) >= 200 else c1h
    sma200 = sum(sma_slice) / len(sma_slice)
    dev200 = round((last_p - sma200) / sma200 * 100, 2) if sma200 > 0 else 0.0
    chg1h = round((last_p - c1h[-2]) / c1h[-2] * 100, 2) if len(c1h) >= 2 and c1h[-2] > 0 else 0.0
    chg24h = round((last_p - c1h[-25]) / c1h[-25] * 100, 2) if len(c1h) >= 25 and c1h[-25] > 0 else 0.0

    c4h = c1h[3::4] if len(c1h) >= 60 else c1h
    if len(c1h) % 4 != 0:
        c4h = c4h + [last_p]
    rsi4h = calc_rsi(c4h, 14)
    rsi1d = calc_rsi(c1d, 14) if c1d and len(c1d) >= 15 else rsi4h

    return {
        "pair": pair,
        "name": COIN_NAMES.get(sym, sym),
        "source": source,
        "is_major": pair in MAJOR_ORDER,
        "last": last_p,
        "rsi1h": rsi1h,
        "rsi4h": rsi4h,
        "rsi1d": rsi1d,
        "dev200": dev200,
        "chg1h": chg1h,
        "chg24h": chg24h,
    }


def fetch_gmo_pair(pair: str):
    now_jst = datetime.datetime.now(JST)
    base_date = (now_jst - datetime.timedelta(days=1)).date() if now_jst.hour < 6 else now_jst.date()
    seen1h = {}
    for d in range(9, -1, -1):
        dt_str = (base_date - datetime.timedelta(days=d)).strftime("%Y%m%d")
        url = f"https://api.coin.z.com/public/v1/klines?symbol={pair}&interval=1hour&date={dt_str}"
        try:
            for row in get_json(url, timeout=6).get("data", []):
                seen1h[int(row["openTime"])] = float(row["close"])
        except Exception:
            continue
    c1h = [seen1h[k] for k in sorted(seen1h.keys())]

    seen1d = {}
    for yr in (now_jst.year - 1, now_jst.year):
        url = f"https://api.coin.z.com/public/v1/klines?symbol={pair}&interval=1day&date={yr}"
        try:
            for row in get_json(url, timeout=6).get("data", []):
                seen1d[int(row["openTime"])] = float(row["close"])
        except Exception:
            continue
    c1d = [seen1d[k] for k in sorted(seen1d.keys())]
    return compute_metrics(pair, "GMO", c1h, c1d)


def fetch_bitbank_pair(bb_pair: str):
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    seen1h = {}
    for d in range(9, -1, -1):
        dt_str = (now_utc - datetime.timedelta(days=d)).strftime("%Y%m%d")
        url = f"https://public.bitbank.cc/{bb_pair}/candlestick/1hour/{dt_str}"
        try:
            cs = get_json(url, timeout=6).get("data", {}).get("candlestick", [])
            if cs:
                for row in cs[0].get("ohlcv", []):
                    # [open, high, low, close, volume, timestamp]
                    seen1h[int(row[5])] = float(row[3])
        except Exception:
            continue
    c1h = [seen1h[k] for k in sorted(seen1h.keys())]

    seen1d = {}
    for yr in (now_utc.year - 1, now_utc.year):
        url = f"https://public.bitbank.cc/{bb_pair}/candlestick/1day/{yr}"
        try:
            cs = get_json(url, timeout=6).get("data", {}).get("candlestick", [])
            if cs:
                for row in cs[0].get("ohlcv", []):
                    seen1d[int(row[5])] = float(row[3])
        except Exception:
            continue
    c1d = [seen1d[k] for k in sorted(seen1d.keys())]
    norm_pair = bb_pair.upper()
    return compute_metrics(norm_pair, "bitbank", c1h, c1d)


def main():
    now_jst = datetime.datetime.now(JST)
    snapshot = {
        "fetched_at_jst": now_jst.strftime("%Y-%m-%d %H:%M JST"),
        "gmo_spot": {},
        "gmo_lev": {},
        "bitbank": {},
        "bitflyer": {},
        "coincheck": {},
        "bittrade": {},
        "zaif": {},
        "btcbox": {},
        "rsi_pairs": [],
    }

    # 1. GMOコイン Ticker
    gmo_extra_spot = []
    try:
        gmo_data = get_json("https://api.coin.z.com/public/v1/ticker").get("data", [])
        spot_map = {"BTC": "BTC_JPY", "ETH": "ETH_JPY", "XRP": "XRP_JPY", "SOL": "SOL_JPY", "DOGE": "DOGE_JPY"}
        for row in gmo_data:
            sym = row.get("symbol", "")
            if sym in spot_map:
                pair = spot_map[sym]
                mk, tk = GMO_SPOT_FEES[pair]
                snapshot["gmo_spot"][pair] = {
                    "ask": float(row["ask"]), "bid": float(row["bid"]),
                    "last": float(row["last"]), "maker": mk, "taker": tk,
                }
            elif sym in GMO_SPOT_FEES:
                snapshot["gmo_lev"][sym] = {
                    "ask": float(row["ask"]), "bid": float(row["bid"]),
                    "last": float(row["last"]), "maker": 0.00, "taker": 0.03,
                }
            elif "_" not in sym:
                gmo_extra_spot.append(sym)
    except Exception as e:
        print(f"[WARN] GMO ticker fetch failed: {e}")

    # 2. bitbank All JPY Tickers (1 request for all ~47 pairs!)
    bb_all_pairs = []
    try:
        bb_rows = get_json("https://public.bitbank.cc/tickers_jpy").get("data", [])
        for d in bb_rows:
            bb_pair = d.get("pair", "").lower()
            if not bb_pair.endswith("_jpy"):
                continue
            if float(d.get("vol") or 0) <= 0:
                continue
            bb_all_pairs.append(bb_pair)
            up = bb_pair.upper()
            if up in BITBANK_FEES:
                mk, tk = BITBANK_FEES[up]
                snapshot["bitbank"][up] = {
                    "ask": float(d["sell"]), "bid": float(d["buy"]),
                    "last": float(d["last"]), "maker": mk, "taker": tk,
                }
    except Exception as e:
        print(f"[WARN] bitbank tickers_jpy failed: {e}")

    # 3. bitFlyer Ticker
    for pair in ["BTC_JPY", "ETH_JPY", "XRP_JPY"]:
        try:
            d = get_json(f"https://api.bitflyer.com/v1/ticker?product_code={pair}")
            snapshot["bitflyer"][pair] = {
                "ask": float(d["best_ask"]), "bid": float(d["best_bid"]),
                "last": float(d["ltp"]), "maker": 0.15, "taker": 0.15,
            }
        except Exception as e:
            print(f"[WARN] bitFlyer {pair} failed: {e}")

    # 3b. Coincheck Ticker (Maker 0.00% / Taker 0.00% for major pairs)
    for pair in ["BTC_JPY", "ETH_JPY", "XRP_JPY", "DOGE_JPY"]:
        try:
            d = get_json(f"https://coincheck.com/api/ticker?pair={pair.lower()}")
            if d.get("ask") and d.get("bid"):
                snapshot["coincheck"][pair] = {
                    "ask": float(d["ask"]), "bid": float(d["bid"]),
                    "last": float(d["last"]), "maker": 0.00, "taker": 0.00,
                }
        except Exception as e:
            print(f"[WARN] Coincheck {pair} failed: {e}")

    # 3c. BitTrade Ticker (Maker 0.00% / Taker 0.10%)
    for pair in ["BTC_JPY", "ETH_JPY", "XRP_JPY", "SOL_JPY", "DOGE_JPY"]:
        try:
            sym = pair.replace("_", "").lower()
            d = get_json(f"https://api-cloud.bittrade.co.jp/market/detail/merged?symbol={sym}")
            tick = d.get("tick") or {}
            if tick.get("ask") and tick.get("bid"):
                snapshot["bittrade"][pair] = {
                    "ask": float(tick["ask"][0]), "bid": float(tick["bid"][0]),
                    "last": float(tick["close"]), "maker": 0.00, "taker": 0.10,
                }
        except Exception as e:
            print(f"[WARN] BitTrade {pair} failed: {e}")

    # 3d. Zaif Ticker (Maker 0.00% / Taker 0.10%)
    for pair in ["BTC_JPY", "ETH_JPY"]:
        try:
            d = get_json(f"https://api.zaif.jp/api/1/ticker/{pair.lower()}")
            if d.get("ask") and d.get("bid"):
                snapshot["zaif"][pair] = {
                    "ask": float(d["ask"]), "bid": float(d["bid"]),
                    "last": float(d["last"]), "maker": 0.00, "taker": 0.10,
                }
        except Exception as e:
            print(f"[WARN] Zaif {pair} failed: {e}")

    # 3e. BTCBOX Ticker (BTC: 0.05%, ETH: 0.10%)
    for pair, coin, fee in [("BTC_JPY", "btc", 0.05), ("ETH_JPY", "eth", 0.10)]:
        try:
            d = get_json(f"https://www.btcbox.co.jp/api/v1/ticker?coin={coin}")
            if d.get("sell") and d.get("buy"):
                snapshot["btcbox"][pair] = {
                    "ask": float(d["sell"]), "bid": float(d["buy"]),
                    "last": float(d["last"]), "maker": fee, "taker": fee,
                }
        except Exception as e:
            print(f"[WARN] BTCBOX {pair} failed: {e}")

    # 4. Parallel RSI & 200SMA fetch for all domestic board pairs (GMO core 9 + bitbank remaining ~39)
    covered = set(GMO_CORE_PAIRS)
    # Skip bcc_jpy (bitbank's legacy ticker for BCH) since BCH_JPY is already covered
    bb_targets = [p for p in bb_all_pairs if p.upper() not in covered and p != "bcc_jpy"]

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(fetch_gmo_pair, p) for p in GMO_CORE_PAIRS]
        futs += [ex.submit(fetch_bitbank_pair, p) for p in bb_targets]
        for fut in concurrent.futures.as_completed(futs):
            try:
                item = fut.result()
                if item:
                    results.append(item)
            except Exception:
                pass

    # Sort cleanly: MAJOR_ORDER first, then alphabetical
    def sort_key(x):
        if x["pair"] in MAJOR_ORDER:
            return (0, MAJOR_ORDER.index(x["pair"]), x["pair"])
        return (1, 999, x["pair"])

    results.sort(key=sort_key)
    snapshot["rsi_pairs"] = results

    out_path = Path(__file__).resolve().parent.parent / "data" / "market_snapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Wrote {out_path} ({len(results)} domestic pairs)")


if __name__ == "__main__":
    main()
