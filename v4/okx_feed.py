import json
from urllib.request import urlopen
from urllib.parse import urlencode

def request(path, **params):
    with urlopen("https://www.okx.com/api/v5/market/"+path+"?"+urlencode(params),timeout=10) as response:
        payload=json.load(response)
    if payload.get("code")!="0": raise RuntimeError("OKX market response")
    return payload["data"]

def get(path, **params):
    symbol=params.get("symbol","")
    inst=symbol[:-4]+"-USDT-SWAP" if symbol.endswith("USDT") else ""
    if path.endswith("klines"):
        bar,duration={"5m":("5m",300000),"1h":("1H",3600000),"15m":("15m",900000),"4h":("4H",14400000),"1d":("1D",86400000)}[params.get("interval","5m")]
        rows=request("candles",instId=inst,bar=bar,limit=min(300,int(params.get("limit",250))))
        return [[int(c[0]),c[1],c[2],c[3],c[4],c[5],int(c[0])+duration-1] for c in reversed(rows) if c[8]=="1"]
    if path.endswith("bookTicker"):
        b=request("books",instId=inst,sz=1)[0]
        return {"bidPrice":b["bids"][0][0],"askPrice":b["asks"][0][0],"time":int(b["ts"])}
    raise ValueError("Unsupported OKX path")

def universe(limit=30):
    rows=request("tickers",instType="SWAP")
    rows=[x for x in rows if x["instId"].endswith("-USDT-SWAP") and float(x.get("volCcy24h") or 0)>0]
    rows.sort(key=lambda x:float(x["volCcy24h"])*float(x["last"]),reverse=True)
    return tuple(x["instId"].replace("-USDT-SWAP","USDT") for x in rows[:limit])
