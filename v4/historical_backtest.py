"""Offline paper backtest. CSV columns: timestamp,open,high,low,close,volume.
Single market, bar-close exits; no funding or order-book simulation.
"""
import argparse,csv,json,math
from .ai_agents import assess

def run(rows):
    if len(rows)<201: raise ValueError("At least 201 closed candles required")
    if any(not all(math.isfinite(x) for x in r[1:]) or min(r[1:5])<=0 or r[5]<0 for r in rows): raise ValueError("Invalid candle")
    if any(a[0]>=b[0] for a,b in zip(rows,rows[1:])): raise ValueError("Timestamps must be strictly increasing")
    equity=peak=5000.; drawdown=0.; position=None; trades=[]; fee=.0006; slip=.0005
    def close(price,reason):
        nonlocal equity,position
        side,entry,qty,best,strategy=position
        exit_price=price*(1-side*slip)
        pnl=side*qty*(exit_price-entry)-qty*(entry+exit_price)*fee
        equity+=pnl
        trades.append(dict(strategy=strategy,reason=reason,pnl=pnl))
        position=None
    for i in range(200,len(rows)):
        _,op,hi,lo,price,vol=rows[i]
        if position is None and equity>4750 and equity>peak*.95:
            history=rows[max(0,i-250):i]
            a=assess([r[4] for r in history],[r[5] for r in history])
            if a["decision"] in ("LONG","SHORT"):
                side=1 if a["decision"]=="LONG" else -1
                entry=op*(1+side*slip)
                position=(side,entry,min(100,equity*.1)/entry,0.,a.get("strategy","unknown"))
        marked=equity
        if position:
            side,entry,qty,best,strategy=position
            exit_price=price*(1-side*slip)
            gain=side*(exit_price-entry)/entry
            best=max(best,gain)
            position=(side,entry,qty,best,strategy)
            reason="STOP" if gain<=-.01 else "TARGET" if gain>=.025 else "TRAIL" if best>=.012 and best-gain>=.006 else None
            if reason: close(price,reason);marked=equity
            else: marked=equity+side*qty*(exit_price-entry)-qty*(entry+exit_price)*fee
        peak=max(peak,marked)
        drawdown=max(drawdown,(peak-marked)/peak)
    if position:close(rows[-1][4],"END_OF_TEST")
    stats={}
    for t in trades:
        s=stats.setdefault(t["strategy"],{"trades":0,"wins":0,"pnl":0.})
        s["trades"]+=1;s["wins"]+=int(t["pnl"]>0);s["pnl"]+=t["pnl"]
    return dict(initial=5000,final=equity,net_pnl=equity-5000,max_drawdown_pct=drawdown*100,trades=len(trades),win_rate_pct=100*sum(t["pnl"]>0 for t in trades)/len(trades) if trades else None,strategies=stats,limitations="Single market, bar-close exits, no funding, no depth, no daily loss gate")
def main():
    p=argparse.ArgumentParser();p.add_argument("csv");a=p.parse_args()
    with open(a.csv,newline="",encoding="utf-8-sig") as f:
        rows=[(float(r["timestamp"]),*[float(r[k]) for k in ("open","high","low","close","volume")]) for r in csv.DictReader(f)]
    print(json.dumps(run(rows),indent=2))
if __name__=="__main__":main()
