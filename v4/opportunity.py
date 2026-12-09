"""Rank public futures markets for paper scanning; not a return forecast."""
import math

def rank(rows):
    result=[]
    for row in rows:
        try:
            symbol=row["symbol"]
            volume=float(row["volume"])
            bid,ask=float(row["bid"]),float(row["ask"])
            change=abs(float(row["change"]))
            if not all(math.isfinite(x) for x in (volume,bid,ask,change)): continue
            if not (0<bid<=ask and volume>=1000000): continue
            spread=(ask-bid)/bid
            if spread>.002 or change>.25: continue
            score=math.log10(volume)*min(change,.12)/(1+1000*spread)
            result.append((symbol,score))
        except (KeyError,ValueError,TypeError): continue
    return sorted(result,key=lambda x:(-x[1],x[0]))

def bitget_rank():
    from .bitget_feed import request
    return rank([{"symbol":x["symbol"],"volume":x.get("quoteVolume"),"bid":x.get("bidPr"),"ask":x.get("askPr"),"change":x.get("change24h")} for x in request("tickers")])

def batch(symbols,ranked,offset,size=20):
    if not symbols: return [],0
    size=min(size,len(symbols))
    # Reserve at least half the capacity for exhaustive rotation.
    count=max(1,(size+1)//2)
    rotation=[symbols[(offset+i)%len(symbols)] for i in range(count)]
    allowed=set(symbols)
    priority=[s for s,_ in ranked if s in allowed and s not in rotation]
    chosen=list(dict.fromkeys(rotation+priority))[:size]
    for i in range(len(symbols)):
        if len(chosen)>=size: break
        symbol=symbols[(offset+count+i)%len(symbols)]
        if symbol not in chosen: chosen.append(symbol)
    return chosen,(offset+count)%len(symbols)
