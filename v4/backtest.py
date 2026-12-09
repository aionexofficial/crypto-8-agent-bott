"""Offline paper backtest. CSV columns: close, volume. No orders."""
import csv, argparse
from .futures_signal import signal, exit_decision
def run(rows):
    cash=1000.; pos=None; trades=[]; fee=.0006; slip=.0005
    for i in range(200,len(rows)):
        price,vol=rows[i]
        history=rows[max(0,i-250):i]
        sig=signal([x[0] for x in history],[x[1] for x in history])
        if pos:
            side,entry,qty,peak=pos
            d=1 if side=="LONG" else -1
            peak=max(peak,price) if d==1 else min(peak,price)
            reason=exit_decision(side,entry,price,peak,sig)
            if reason not in ("HOLD","INVALID"):
                fill=price*(1-d*slip)
                pnl=d*qty*(fill-entry)-fee*qty*(entry+fill)
                cash+=pnl; trades.append(pnl); pos=None
            else: pos=(side,entry,qty,peak)
        elif sig in ("LONG","SHORT") and cash>0:
            d=1 if sig=="LONG" else -1
            entry=price*(1+d*slip)
            pos=(sig,entry,min(10,cash*.01)/entry,entry)
    return {"closed":len(trades),"net_pnl":sum(trades),"realized_balance":cash,"open_position":bool(pos)}
def main():
    p=argparse.ArgumentParser();p.add_argument("csv");a=p.parse_args()
    with open(a.csv) as f: rows=[(float(r["close"]),float(r["volume"])) for r in csv.DictReader(f)]
    print(run(rows))
if __name__=="__main__": main()
