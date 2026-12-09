"""Approximate isolated paper margin, not exchange liquidation rules."""
import math

def leverage(closes,score):
    moves=[abs(b/a-1) for a,b in zip(closes[-21:-1],closes[-20:])]
    vol=sum(moves)/len(moves) if moves else 1
    return max(1,min(10,int(.005/max(vol,.0005)),2*abs(score)))

def liquidation(side,entry,qty,margin,mark,maintenance=.005):
    direction=1 if side=="LONG" else -1
    return margin+direction*qty*(mark-entry)<=qty*mark*maintenance

def funding(side,qty,mark,rate):
    return (1 if side=="LONG" else -1)*qty*mark*rate
