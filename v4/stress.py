import math

def circuit_breaker(candles,bid,ask):
    if not (math.isfinite(bid) and math.isfinite(ask) and 0<bid<=ask): return "invalid quote"
    if (ask-bid)/bid>.002: return "spread shock"
    if len(candles)<13: return "insufficient history"
    closes=[float(c[4]) for c in candles[-13:]]
    if any(not math.isfinite(p) or p<=0 for p in closes): return "invalid candles"
    if abs(closes[-1]/closes[-2]-1)>=.025: return "five minute price shock"
    if abs(closes[-1]/closes[-13]-1)>=.07: return "hourly price shock"
    if abs((bid+ask)/2/closes[-1]-1)>=.015: return "live price shock"
    return None

def scenarios():
    base=[[i,100,100,100,100,100,0] for i in range(13)]
    cases=[]
    for name,price,bid,ask in [
        ("normal",100,100,100.01),("flash crash",90,90,90.01),
        ("short squeeze",110,110,110.01),("spread explosion",100,99,101),
        ("live gap",100,95,95.01),("invalid quote",100,0,1)]:
        rows=[x[:] for x in base]
        rows[-1][4]=price
        cases.append({"scenario":name,"blocked":circuit_breaker(rows,bid,ask)})
    return cases

if __name__=="__main__":
    import json
    print(json.dumps(scenarios(),indent=2))
