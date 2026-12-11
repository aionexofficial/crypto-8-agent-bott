import json,time,threading
_rate_lock=threading.Lock()
_next_request=0.0

def throttle():
    global _next_request
    with _rate_lock:
        now=time.monotonic()
        delay=max(0,_next_request-now)
        _next_request=max(now,_next_request)+.2
    if delay: time.sleep(delay)

from urllib.request import Request
from v4.safe_http import urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

def request(path,**params):
    url="https://api.bitget.com/api/v2/mix/market/"+path+"?"+urlencode({"productType":"USDT-FUTURES",**params})
    for attempt in range(3):
        try:
            throttle()
            with urlopen(Request(url,headers={"Accept":"application/json","User-Agent":"AIONEX-Paper/1.0"}),timeout=5) as response:
                j=json.load(response)
            break
        except HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt==2: raise
            retry=e.headers.get("Retry-After") if e.headers else None
            try: delay=max(2**attempt,min(60,float(retry))) if retry else 2**attempt
            except ValueError: delay=2**attempt
            time.sleep(delay)
        except (URLError,TimeoutError):
            if attempt==2: raise
            time.sleep(2**attempt)
    if j.get("code")!="00000": raise RuntimeError("Bitget response: "+str(j.get("code")))
    return j["data"]

def get(path,**params):
    if path.endswith("/24hr"):
        return [{"symbol":x["symbol"],"lastPrice":x["lastPr"],"closeTime":int(x["ts"]),"quoteVolume":x["quoteVolume"],"priceChangePercent":str(float(x.get("change24h") or 0)*100)} for x in request("tickers")]
    symbol=params["symbol"]
    if path.endswith("klines"):
        interval=params.get("interval","5m")
        granularity,duration={"5m":("5m",300000),"15m":("15m",900000),"1h":("1H",3600000),"4h":("4H",14400000),"1d":("1D",86400000)}[interval]
        rows=request("candles",symbol=symbol,granularity=granularity,limit=params.get("limit",250))
        now=int(time.time()*1000)
        return [[int(c[0]),*c[1:6],int(c[0])+duration-1] for c in sorted(rows,key=lambda c:int(c[0])) if int(c[0])+duration-1<now]
    if path.endswith("bookTicker"):
        try:
            from .bitget_ws import quote
            streamed=quote(symbol)
            if streamed: return streamed
        except ImportError: pass
        b=request("ticker",symbol=symbol)[0]
        return {"bidPrice":b["bidPr"],"askPrice":b["askPr"],"time":int(b["ts"])}
    raise ValueError("Unsupported path")

def universe(limit=30):
    contracts=request("contracts")
    active={x["symbol"] for x in contracts if x.get("symbolStatus")=="normal"}
    rows=request("tickers")
    rows=[x for x in rows if x["symbol"] in active and x["symbol"].endswith("USDT") and float(x.get("quoteVolume") or 0)>0]
    return tuple(x["symbol"] for x in sorted(rows,key=lambda x:float(x["quoteVolume"]),reverse=True)[:limit])
