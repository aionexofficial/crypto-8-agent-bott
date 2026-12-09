"""Offline paper research only; never changes live settings."""
from itertools import product
from .futures_signal import consensus

def evaluate(rows, start, end, stop, target, threshold):
    equity=1000.; peak=equity; dd=0.; trades=0; wins=0; pos=None
    for i in range(start,end):
        price=float(rows[i][0])
        if price<=0: raise ValueError("Invalid price")
        if pos:
            direction,entry=pos
            ret=direction*(price/entry-1)
            if ret<=-stop or ret>=target or i==end-1:
                pnl=10*(ret-.0022)
                equity+=pnl; trades+=1; wins+=pnl>0
                peak=max(peak,equity); dd=max(dd,(peak-equity)/peak)
                pos=None
            continue
        if i==end-1: continue
        # Signal uses previous closed candle, fill at next close as approximation.
        history=rows[max(0,i-250):i]
        c=consensus([float(x[0]) for x in history],[float(x[1]) for x in history])
        if c["decision"]!="WAIT" and abs(c["score"])>=threshold:
            pos=(1 if c["decision"]=="LONG" else -1,price)
    return {"pnl":equity-1000,"drawdown":dd,"trades":trades,"win_rate":wins/trades if trades else 0}

def optimize(rows):
    if len(rows)<1000: raise ValueError("At least 1000 chronological closed candles required")
    split=int(len(rows)*.7)
    candidates=[]
    for stop,target,threshold in product((.0075,.01,.015),(.015,.025,.035),(4,5,6)):
        train=evaluate(rows,200,split,stop,target,threshold)
        if train["trades"]>=10:
            candidates.append((train["pnl"]-1000*train["drawdown"],stop,target,threshold,train))
    if not candidates: return {"status":"insufficient_trades"}
    _,stop,target,threshold,train=max(candidates,key=lambda x:x[0])
    validation=evaluate(rows,split,len(rows),stop,target,threshold)
    return {"status":"candidate" if validation["trades"]>=10 and validation["pnl"]>0 else "rejected","stop":stop,"target":target,"threshold":threshold,"train":train,"validation":validation}
