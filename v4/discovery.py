"""Public DEX Screener discovery; not a complete Pump.fun launch feed."""
import json
from urllib.request import Request
from v4.safe_http import urlopen
from urllib.parse import quote

BASE = "https://api.dexscreener.com"

def get(path):
    with urlopen(Request(BASE+path, headers={"User-Agent":"PaperV4/1.0"}), timeout=10) as r:
        return json.load(r)

def discover():
    profiles = get("/token-profiles/latest/v1")
    return list(dict.fromkeys(p["tokenAddress"] for p in profiles
                              if p.get("chainId")=="solana" and p.get("tokenAddress")))

def pairs(token):
    rows = get("/token-pairs/v1/solana/"+quote(token,safe=""))
    return [p for p in rows if p.get("baseToken",{}).get("address")==token]

def observe(token):
    rows = pairs(token)
    if not rows:
        return None
    p = max(rows,key=lambda x: float((x.get("liquidity") or {}).get("usd") or 0))
    return {"token":token,"price_usd":p.get("priceUsd"),
            "liquidity_usd":(p.get("liquidity") or {}).get("usd"),
            "volume_5m":(p.get("volume") or {}).get("m5"),
            "dex":p.get("dexId"),"pair":p.get("pairAddress"),
            "eligible":False,"reason":"Independent security and executable quotes required"}
