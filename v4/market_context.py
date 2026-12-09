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
    buy=sell=0.
    for row in rows:
        try:
            value=float(row["price"])*float(row["size"])
            if not math.isfinite(value) or value<threshold: continue
            if row["side"]=="buy": buy+=value
            elif row["side"]=="sell": sell+=value
        except (KeyError,ValueError,TypeError): continue
    return {"buy":buy,"sell":sell,"imbalance":(buy-sell)/(buy+sell) if buy+sell else None}
