"""Paper-only directional strategy; inputs must be closed candles."""
import math

def ema(xs,n):
    a=2/(n+1)
    v=xs[0]
    for x in xs[1:]: v=a*x+(1-a)*v
    return v

def consensus(closes, volumes):
    if len(closes)<200 or len(closes)!=len(volumes) or not all(math.isfinite(x) and x>0 for x in closes) or not all(math.isfinite(x) and x>=0 for x in volumes):
        return {"decision":"WAIT","votes":{},"reason":"Invalid data"}
    p=closes[-1]
    fast,mid,slow=(ema(closes,n) for n in (20,50,200))
    def vote(x): return 1 if x>0 else -1 if x<0 else 0
    changes=[b-a for a,b in zip(closes[-15:-1],closes[-14:])]
    gains=sum(max(x,0) for x in changes); losses=sum(max(-x,0) for x in changes)
    rsi=100*gains/(gains+losses) if gains+losses else 50
    votes={"trend":vote(fast-slow),"momentum":vote(p-closes[-13]),"ema_alignment":1 if p>fast>mid>slow else -1 if p<fast<mid<slow else 0,"macd":vote(ema(closes,12)-ema(closes,26)),"rsi":1 if 50<rsi<75 else -1 if 25<rsi<50 else 0,"breakout":1 if p>max(closes[-21:-1]) else -1 if p<min(closes[-21:-1]) else 0}
    base=sum(volumes[-21:-1])/20
    volume_ok=base>0 and volumes[-1]>=1.5*base
    volatility=sum(abs(b/a-1) for a,b in zip(closes[-21:-1],closes[-20:]))/20
    risk_ok=volatility<=.02
    score=sum(votes.values())
    decision="LONG" if score>=4 and votes["ema_alignment"]==1 else "SHORT" if score<=-4 and votes["ema_alignment"]==-1 else "WAIT"
    if not volume_ok or not risk_ok: decision="WAIT"
    return {"decision":decision,"votes":votes,"volume_gate":volume_ok,"volatility_gate":risk_ok,"score":score}

def signal(closes, volumes):
    return consensus(closes,volumes)["decision"]

def exit_decision(side, entry, mark, favorable_peak, new_signal):
    if side not in ("LONG","SHORT") or not all(math.isfinite(x) and x>0 for x in (entry,mark,favorable_peak)):
        return "INVALID"
    direction=1 if side=="LONG" else -1
    gain=direction*(mark-entry)/entry
    peak=max(0,direction*(favorable_peak-entry)/entry,gain)
    if gain<=-.01: return "STOP"
    if gain>=.025: return "TARGET"
    if peak>=.012 and peak-gain>=.006: return "TRAIL"
    if new_signal in ("LONG","SHORT") and new_signal!=side: return "REVERSAL"
    return "HOLD"
