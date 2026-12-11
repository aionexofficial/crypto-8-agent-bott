"""Conservative empirical-Bayes adaptation; never increases baseline risk."""
import math,time

def estimate(values):
    values=[float(v) for v in values if math.isfinite(float(v))]
    n=len(values)
    wins=sum(v>0 for v in values)
    probability=(wins+5)/(n+10)
    mean=sum(values)/(n+10)
    factor=1.0
    if n>=20 and mean<0:
        factor=.5
    if n>=40 and mean<0 and probability<.35:
        factor=.25
    return {"samples":n,"smoothed_win_rate":probability,"shrunk_net_pnl":mean,"factor":factor}

def assess(db,symbol,side,now=None):
    now=time.time() if now is None else now
    cutoff=now-30*86400
    groups={}
    groups["direction"]=estimate([r[0] for r in db.execute("SELECT pnl FROM futures_trades WHERE ts>=? AND ts<=? AND side=? ORDER BY ts DESC,rowid DESC LIMIT 100",(cutoff,now,side))])
    groups["coin_direction"]=estimate([r[0] for r in db.execute("SELECT pnl FROM futures_trades WHERE ts>=? AND ts<=? AND symbol=? AND side=? ORDER BY ts DESC,rowid DESC LIMIT 100",(cutoff,now,symbol,side))])
    return {"factor":min(g["factor"] for g in groups.values()),"groups":groups}
