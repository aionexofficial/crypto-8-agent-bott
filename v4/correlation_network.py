import time,math
from concurrent.futures import ThreadPoolExecutor
from .bitget_feed import get
from .market_context import correlation

def network(symbols):
    def fetch(s):
        try:
            rows=get("/fapi/v1/klines",symbol=s,interval="5m",limit=100)
            now=time.time()*1000
            if not rows or now-int(rows[-1][6])>360000: return s,{}
            return s,{int(r[0]):float(r[4]) for r in rows if int(r[6])<now and float(r[4])>0 and math.isfinite(float(r[4]))}
        except Exception: return s,{}
    with ThreadPoolExecutor(max_workers=4) as pool: data=dict(pool.map(fetch,symbols))
    nodes=[s for s,v in data.items() if len(v)>=60]
    edges=[]
    for i,a in enumerate(nodes):
        for b in nodes[i+1:]:
            times=sorted(data[a].keys() & data[b].keys())[-60:]
            if len(times)<60 or any(y-x!=300000 for x,y in zip(times,times[1:])): continue
            c=correlation([data[a][t] for t in times],[data[b][t] for t in times])
            if c is not None and math.isfinite(c) and abs(c)>=.7: edges.append((a,b,c))
    return nodes,edges
