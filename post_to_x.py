#!/usr/bin/env python3
"""
CryptoCalc JP — X(Twitter) 自動図解速報BOT
data/market_snapshot.json から客観データのみで構成された速報テキスト＆1200x630 PNGカードを生成し、
X API Free (v1.1 media upload + v2 tweet) で自動投稿します。
※売買推奨・投資助言に該当する文言は一切含めません。

Usage:
  python3 scripts/post_to_x.py --dry-run   # ローカル確認（PNG生成＋投稿文表示のみ）
  python3 scripts/post_to_x.py             # 環境変数のX APIキーを使って実投稿
"""

import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT_PATH = ROOT / "data" / "market_snapshot.json"
CARD_OUT = ROOT / "data" / "latest_x_card.png"


def fmt_price(v: float) -> str:
    if v >= 1000:
        return f"{round(v):,}"
    if v >= 10:
        return f"{v:.3f}"
    return f"{v:.4f}"


def build_summary(snap: dict, site_url: str) -> dict:
    rsi_pairs = snap.get("rsi_pairs", [])
    btc = next((p for p in rsi_pairs if p["pair"] == "BTC_JPY"), {"last": 0, "chg24h": 0, "rsi1h": 50})
    low_rsi = min(rsi_pairs, key=lambda x: x["rsi1h"]) if rsi_pairs else None
    high_rsi = max(rsi_pairs, key=lambda x: x["rsi1h"]) if rsi_pairs else None

    gmo_btc = snap.get("gmo_spot", {}).get("BTC_JPY")
    bb_btc = snap.get("bitbank", {}).get("BTC_JPY")
    bf_btc = snap.get("bitflyer", {}).get("BTC_JPY")

    def sp_pct(d):
        if not d:
            return None
        mid = (d["ask"] + d["bid"]) / 2
        return ((d["ask"] - d["bid"]) / mid) * 100 if mid > 0 else 0.0

    gmo_sp = sp_pct(gmo_btc)
    bb_sp = sp_pct(bb_btc)
    bf_sp = sp_pct(bf_btc)

    lines = [
        f"【国内暗号資産データ速報】{snap.get('fetched_at_jst', '')}",
        f"BTC/JPY: {fmt_price(btc['last'])}円 (24h {btc['chg24h']:+.2f}%)",
    ]
    sp_parts = []
    if gmo_sp is not None:
        sp_parts.append(f"GMO {gmo_sp:.3f}%")
    if bb_sp is not None:
        sp_parts.append(f"bitbank {bb_sp:.3f}%")
    if bf_sp is not None:
        sp_parts.append(f"bitFlyer {bf_sp:.3f}%")
    if sp_parts:
        lines.append("板スプレッド: " + " / ".join(sp_parts))

    if low_rsi and high_rsi:
        lines.append("")
        lines.append(f"■ 1時間足 RSI(14) レンジ（国内全{len(rsi_pairs)}銘柄）")
        lines.append(f"・最低水準: {low_rsi['pair'].replace('_', '/')} (RSI {low_rsi['rsi1h']:.1f} / 200SMA比 {low_rsi['dev200']:+.2f}%)")
        lines.append(f"・最高水準: {high_rsi['pair'].replace('_', '/')} (RSI {high_rsi['rsi1h']:.1f} / 200SMA比 {high_rsi['dev200']:+.2f}%)")

    lines.append("")
    lines.append("※公開APIの客観データ集計（投資助言ではありません）")
    if site_url:
        lines.append(f"2028年分離課税試算・詳細ボード▼\n{site_url}")
    lines.append("#仮想通貨 #ビットコイン #暗号資産")

    return {
        "text": "\n".join(lines),
        "btc": btc,
        "low_rsi": low_rsi,
        "high_rsi": high_rsi,
        "spreads": [("GMOコイン", gmo_sp), ("bitbank", bb_sp), ("bitFlyer", bf_sp)],
        "fetched_at": snap.get("fetched_at_jst", ""),
    }


def render_card_png(summary: dict, out_path: Path):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("[WARN] Pillow not installed; skipping PNG card generation.")
        return None

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), (15, 23, 42))
    draw = ImageDraw.Draw(img)

    # Subtle header bar
    draw.rectangle([(0, 0), (W, 92)], fill=(30, 58, 138))

    # Load a clean font (Noto Sans CJK or DejaVu fallback)
    font_candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    font_path = next((p for p in font_candidates if os.path.exists(p)), None)
    f_lg = ImageFont.truetype(font_path, 44) if font_path else ImageFont.load_default()
    f_md = ImageFont.truetype(font_path, 28) if font_path else ImageFont.load_default()
    f_sm = ImageFont.truetype(font_path, 22) if font_path else ImageFont.load_default()

    draw.text((50, 26), f"CryptoCalc JP  |  {summary['fetched_at']}", fill=(255, 255, 255), font=f_md)

    btc = summary["btc"]
    draw.text((50, 130), f"BTC/JPY: {fmt_price(btc['last'])} JPY  ({btc['chg24h']:+.2f}% / 24h)", fill=(248, 250, 252), font=f_lg)

    # Spread Box
    draw.rounded_rectangle([(50, 220), (575, 520)], radius=18, fill=(30, 41, 59), outline=(51, 65, 85), width=2)
    draw.text((80, 248), "BTC/JPY Board Spread (%)", fill=(147, 197, 253), font=f_md)
    y = 310
    for name, sp in summary["spreads"]:
        val_str = f"{sp:.4f}%" if sp is not None else "N/A"
        draw.text((80, y), f"{name}", fill=(226, 232, 240), font=f_md)
        draw.text((380, y), val_str, fill=(110, 231, 183), font=f_md)
        y += 62

    # RSI Box
    draw.rounded_rectangle([(625, 220), (1150, 520)], radius=18, fill=(30, 41, 59), outline=(51, 65, 85), width=2)
    draw.text((655, 248), "Domestic All-Pair 1h RSI(14)", fill=(147, 197, 253), font=f_md)
    lo = summary["low_rsi"]
    hi = summary["high_rsi"]
    if lo:
        draw.text((655, 315), f"LOW : {lo['pair']}  RSI {lo['rsi1h']:.1f}", fill=(110, 231, 183), font=f_md)
        draw.text((655, 358), f"200SMA dev: {lo['dev200']:+.2f}%", fill=(148, 163, 184), font=f_sm)
    if hi:
        draw.text((655, 415), f"HIGH: {hi['pair']}  RSI {hi['rsi1h']:.1f}", fill=(253, 164, 175), font=f_md)
        draw.text((655, 458), f"200SMA dev: {hi['dev200']:+.2f}%", fill=(148, 163, 184), font=f_sm)

    draw.text((50, 565), "Objective Public API Snapshot (Not investment advice)", fill=(148, 163, 184), font=f_sm)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    print(f"[OK] Saved X card image: {out_path}")
    return out_path


def post_tweet(text: str, image_path: Path | None):
    import requests
    from requests_oauthlib import OAuth1

    api_key = os.environ["X_API_KEY"]
    api_secret = os.environ["X_API_SECRET"]
    access_token = os.environ["X_ACCESS_TOKEN"]
    access_secret = os.environ["X_ACCESS_SECRET"]
    auth = OAuth1(api_key, api_secret, access_token, access_secret)

    media_id = None
    if image_path and image_path.exists():
        with open(image_path, "rb") as f:
            r_up = requests.post(
                "https://upload.twitter.com/1.1/media/upload.json",
                auth=auth,
                files={"media": f},
                timeout=20,
            )
            r_up.raise_for_status()
            media_id = r_up.json().get("media_id_string")

    payload = {"text": text}
    if media_id:
        payload["media"] = {"media_ids": [media_id]}

    r_tw = requests.post(
        "https://api.twitter.com/2/tweets",
        auth=auth,
        json=payload,
        timeout=20,
    )
    r_tw.raise_for_status()
    print("[OK] Tweet posted:", r_tw.json())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Do not call X API; print tweet and generate PNG only")
    args = parser.parse_args()

    snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    site_url = os.environ.get("SITE_URL", "https://cryptocalc-jp.pages.dev/")
    summary = build_summary(snap, site_url)
    card_path = render_card_png(summary, CARD_OUT)

    print("----- TWEET PREVIEW -----")
    print(summary["text"])
    print("-------------------------")

    if args.dry_run:
        print("[DRY RUN] Skipping X API post.")
    else:
        post_tweet(summary["text"], card_path)


if __name__ == "__main__":
    main()
