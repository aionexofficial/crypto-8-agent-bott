"""Paper-only directional strategy; inputs must be closed candles."""
import math

def ema(xs,n):
    a=2/(n+1)
    v=xs[0]
    for x in xs[1:]: v=a*x+(1-a)*v
    return v

def signal(closes, volumes):
    if len(closes)<200 or len(closes)!=len(volumes): return "WAIT"
    if not all(math.isfinite(x) and x>0 for x in closes): return "WAIT"
    if not all(math.isfinite(x) and x>=0 for x in volumes): return "WAIT"
    fast,mid,slow=(ema(closes,n) for n in (20,50,200))
    base=sum(volumes[-21:-1])/20
    if base<=0 or volumes[-1]<1.5*base: return "WAIT"
    if closes[-1]>fast>mid>slow and closes[-1]>closes[-2]: return "LONG"
    if closes[-1]<fast<mid<slow and closes[-1]<closes[-2]: return "SHORT"
    return "WAIT"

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
