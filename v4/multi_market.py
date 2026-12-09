"""Public market data only. No credentials or order methods."""
import math,time
from concurrent.futures import ThreadPoolExecutor
VENUES=("binanceusdm","bybit","okx","bitget","gateio","kucoinfutures","mexc","bingx")

def scan_venue(venue):
    import ccxt
    exchange=getattr(ccxt,venue)({"enableRateLimit":True,"timeout":8000,"options":{"defaultType":"swap"}})
    markets=exchange.load_markets()
    symbols={s for s,m in markets.items() if m.get("swap") and m.get("linear") and m.get("settle")=="USDT" and m.get("active") is not False}
    if not exchange.has.get("fetchTickers"): raise RuntimeError("Bulk ticker unsupported")
    ticks=exchange.fetch_tickers()
    rows=[]
    now=time.time()*1000
    for s in symbols:
        t=ticks.get(s)
        if not t: continue
        try:
            price=float(t["last"])
            if not math.isfinite(price) or price<=0: continue
            ts=t.get("timestamp")
            fresh=ts is not None and abs(now-float(ts))<=60000
            rows.append(dict(venue=venue,symbol=s,price=price,change=t.get("percentage"),volume=t.get("quoteVolume"),bid=t.get("bid"),ask=t.get("ask"),timestamp=ts,fresh=fresh))
        except (ValueError,TypeError,KeyError): continue
    return {"venue":venue,"markets":len(symbols),"rows":rows,"error":None}

def scan():
    def safe(venue):
        try: return scan_venue(venue)
        except Exception as e: return {"venue":venue,"markets":0,"rows":[],"error":type(e).__name__+": "+str(e)[:140]}
    with ThreadPoolExecutor(max_workers=len(VENUES)) as pool:
        return list(pool.map(safe,VENUES))
