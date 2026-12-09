import math,statistics
from .futures_signal import ema

def regime(closes):
    if len(closes)<60: return "UNKNOWN"
    fast,slow=ema(closes,20),ema(closes,50)
    returns=[b/a-1 for a,b in zip(closes[-21:-1],closes[-20:])]
    if statistics.pstdev(returns)>.015: return "VOLATILE"
    if abs(fast/slow-1)<.003: return "RANGE"
    return "BULL" if fast>slow else "BEAR"

def correlation(a,b):
    if len(a)!=len(b) or len(a)<30: return None
    x=[v/u-1 for u,v in zip(a,a[1:])]
    y=[v/u-1 for u,v in zip(b,b[1:])]
    try: return statistics.correlation(x,y)
    except statistics.StatisticsError: return None

def large_trades(rows,threshold=50000):
    trades=[]
    seen=set()
    for row in rows:
        try:
            value=float(row["price"])*float(row["size"])
            side=row["side"]
            if not math.isfinite(value) or value<=0 or side not in ("buy","sell"): continue
            tid=row.get("tradeId")
            if tid is not None:
                if tid in seen: continue
                seen.add(tid)
            trades.append((value,side))
        except (KeyError,ValueError,TypeError): continue
    typical=statistics.median(v for v,_ in trades) if trades else 0
    cutoff=max(threshold,typical*8) if len(trades)>=10 else threshold
    buy=sum(v for v,s in trades if s=="buy" and v>=cutoff)
    sell=sum(v for v,s in trades if s=="sell" and v>=cutoff)
    total=sum(v for v,_ in trades)
    return {"buy":buy,"sell":sell,"imbalance":(buy-sell)/(buy+sell) if buy+sell else None,"threshold_usdt":cutoff,"sample_count":len(trades),"large_count":sum(v>=cutoff for v,_ in trades),"large_share":(buy+sell)/total if total else None,"largest_usdt":max((v for v,_ in trades),default=0)}
