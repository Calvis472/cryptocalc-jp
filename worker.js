/**
 * CryptoCalc JP — Cloudflare Worker (/api/live)
 * 国内主要7社のPublic APIから最新板価格（Bid/Ask）を並列取得し、
 * Cloudflareエッジキャッシュ（60秒）付きで返却します（完全無料枠内）。
 */

const GMO_SPOT_FEES = {
  BTC_JPY: [-0.01, 0.05],
  ETH_JPY: [-0.01, 0.05],
  XRP_JPY: [-0.01, 0.05],
  SOL_JPY: [-0.03, 0.09],
  DOGE_JPY: [-0.03, 0.09],
};

const BITBANK_FEES = {
  BTC_JPY: [0.00, 0.10],
  ETH_JPY: [-0.02, 0.12],
  XRP_JPY: [-0.02, 0.12],
  SOL_JPY: [-0.02, 0.12],
  DOGE_JPY: [-0.02, 0.12],
};

async function fetchJson(url, timeoutMs = 4500) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      signal: controller.signal,
      headers: { "User-Agent": "Mozilla/5.0 (compatible; CryptoCalcJP-Worker/1.0)" },
    });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

function formatJstNow() {
  const jst = new Date(Date.now() + 9 * 60 * 60 * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${jst.getUTCFullYear()}-${pad(jst.getUTCMonth() + 1)}-${pad(jst.getUTCDate())} ${pad(jst.getUTCHours())}:${pad(jst.getUTCMinutes())}:${pad(jst.getUTCSeconds())} JST`;
}

async function buildLiveSnapshot() {
  const out = {
    fetched_at_jst: formatJstNow(),
    live_edge_cache_sec: 60,
    gmo_spot: {},
    gmo_lev: {},
    bitbank: {},
    bitflyer: {},
    coincheck: {},
    bittrade: {},
    zaif: {},
    btcbox: {},
  };

  const tasks = [];

  // 1. GMO Coin (1 call for all spot + lev)
  tasks.push(
    fetchJson("https://api.coin.z.com/public/v1/ticker").then((res) => {
      const spotMap = { BTC: "BTC_JPY", ETH: "ETH_JPY", XRP: "XRP_JPY", SOL: "SOL_JPY", DOGE: "DOGE_JPY" };
      for (const row of res?.data || []) {
        const sym = row.symbol || "";
        if (spotMap[sym]) {
          const pair = spotMap[sym];
          const [maker, taker] = GMO_SPOT_FEES[pair];
          out.gmo_spot[pair] = { ask: Number(row.ask), bid: Number(row.bid), last: Number(row.last), maker, taker };
        } else if (GMO_SPOT_FEES[sym]) {
          out.gmo_lev[sym] = { ask: Number(row.ask), bid: Number(row.bid), last: Number(row.last), maker: 0.0, taker: 0.03 };
        }
      }
    })
  );

  // 2. bitbank (1 call for all JPY pairs)
  tasks.push(
    fetchJson("https://public.bitbank.cc/tickers_jpy").then((res) => {
      for (const d of res?.data || []) {
        const pair = String(d.pair || "").toUpperCase();
        if (BITBANK_FEES[pair]) {
          const [maker, taker] = BITBANK_FEES[pair];
          out.bitbank[pair] = { ask: Number(d.sell), bid: Number(d.buy), last: Number(d.last), maker, taker };
        }
      }
    })
  );

  // 3. bitFlyer (3 calls)
  for (const pair of ["BTC_JPY", "ETH_JPY", "XRP_JPY"]) {
    tasks.push(
      fetchJson(`https://api.bitflyer.com/v1/ticker?product_code=${pair}`).then((d) => {
        if (d?.best_ask && d?.best_bid) {
          out.bitflyer[pair] = { ask: Number(d.best_ask), bid: Number(d.best_bid), last: Number(d.ltp), maker: 0.15, taker: 0.15 };
        }
      })
    );
  }

  // 4. Coincheck (4 calls)
  for (const pair of ["BTC_JPY", "ETH_JPY", "XRP_JPY", "DOGE_JPY"]) {
    tasks.push(
      fetchJson(`https://coincheck.com/api/ticker?pair=${pair.toLowerCase()}`).then((d) => {
        if (d?.ask && d?.bid) {
          out.coincheck[pair] = { ask: Number(d.ask), bid: Number(d.bid), last: Number(d.last), maker: 0.0, taker: 0.0 };
        }
      })
    );
  }

  // 5. BitTrade (5 calls)
  for (const pair of ["BTC_JPY", "ETH_JPY", "XRP_JPY", "SOL_JPY", "DOGE_JPY"]) {
    const sym = pair.replace("_", "").toLowerCase();
    tasks.push(
      fetchJson(`https://api-cloud.bittrade.co.jp/market/detail/merged?symbol=${sym}`).then((d) => {
        const tick = d?.tick;
        if (tick?.ask?.[0] && tick?.bid?.[0]) {
          out.bittrade[pair] = { ask: Number(tick.ask[0]), bid: Number(tick.bid[0]), last: Number(tick.close), maker: 0.0, taker: 0.1 };
        }
      })
    );
  }

  // 6. Zaif (2 calls)
  for (const pair of ["BTC_JPY", "ETH_JPY"]) {
    tasks.push(
      fetchJson(`https://api.zaif.jp/api/1/ticker/${pair.toLowerCase()}`).then((d) => {
        if (d?.ask && d?.bid) {
          out.zaif[pair] = { ask: Number(d.ask), bid: Number(d.bid), last: Number(d.last), maker: 0.0, taker: 0.1 };
        }
      })
    );
  }

  // 7. BTCBOX (2 calls)
  for (const [pair, coin, fee] of [
    ["BTC_JPY", "btc", 0.05],
    ["ETH_JPY", "eth", 0.10],
  ]) {
    tasks.push(
      fetchJson(`https://www.btcbox.co.jp/api/v1/ticker?coin=${coin}`).then((d) => {
        if (d?.sell && d?.buy) {
          out.btcbox[pair] = { ask: Number(d.sell), bid: Number(d.buy), last: Number(d.last), maker: fee, taker: fee };
        }
      })
    );
  }

  await Promise.allSettled(tasks);
  return out;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (url.pathname === "/api/live") {
      const cache = caches.default;
      const cacheKey = new Request(url.origin + "/api/live", { method: "GET" });
      const cached = await cache.match(cacheKey);
      if (cached) {
        return cached;
      }

      const payload = await buildLiveSnapshot();
      const response = new Response(JSON.stringify(payload), {
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": "public, max-age=60, s-maxage=60",
          "Access-Control-Allow-Origin": "*",
        },
      });
      ctx.waitUntil(cache.put(cacheKey, response.clone()));
      return response;
    }

    return env.ASSETS.fetch(request);
  },
};
