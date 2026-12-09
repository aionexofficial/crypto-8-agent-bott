import json,time
from urllib.request import urlopen
from urllib.parse import urlencode

def request(path,**params):
    with urlopen("https://api.bitget.com/api/v2/mix/market/"+path+"?"+urlencode({"productType":"USDT-FUTURES",**params}),timeout=10) as response:
        j=json.load(response)
    if j.get("code")!="00000": raise RuntimeError("Bitget response: "+str(j.get("code")))
    return j["data"]

def get(path,**params):
    if path.endswith("/24hr"):
        return [{"symbol":x["symbol"],"lastPrice":x["lastPr"],"quoteVolume":x["quoteVolume"],"priceChangePercent":str(float(x.get("change24h") or 0)*100)} for x in request("tickers")]
    symbol=params["symbol"]
    if path.endswith("klines"):
        rows=request("candles",symbol=symbol,granularity="5m",limit=params.get("limit",250))
        now=int(time.time()*1000)
        return [[int(c[0]),*c[1:6],int(c[0])+299999] for c in sorted(rows,key=lambda c:int(c[0])) if int(c[0])+299999<now]
    if path.endswith("bookTicker"):
        b=request("ticker",symbol=symbol)[0]
        return {"bidPrice":b["bidPr"],"askPrice":b["askPr"],"time":int(b["ts"])}
    raise ValueError("Unsupported path")

def universe(limit=30):
    contracts=request("contracts")
    active={x["symbol"] for x in contracts if x.get("symbolStatus")=="normal"}
    rows=request("tickers")
    rows=[x for x in rows if x["symbol"] in active and x["symbol"].endswith("USDT") and float(x.get("quoteVolume") or 0)>0]
    return tuple(x["symbol"] for x in sorted(rows,key=lambda x:float(x["quoteVolume"]),reverse=True)[:limit])
