"""Chronological research replay against a random block baseline; not a live strategy."""
import argparse
import csv
import json
import random
from .kronos_agent import Engine, validate, summarize, gate, PATHS, HORIZON, CONTEXT, COST
from .ai_agents import assess


def bootstrap(rows, seed):
    rng=random.Random(seed)
    ratios=[[float(v)/float(rows[i-1][4]) for v in rows[i][1:5]]
            for i in range(1,len(rows))]
    paths=[]
    for _ in range(PATHS):
        p=float(rows[-1][4]); path=[]
        while len(path)<HORIZON:
            start=rng.randrange(len(ratios)-5)
            for ratios_at in ratios[start:start+6]:
                candle=[p*v for v in ratios_at]; path.append(candle); p=candle[3]
        paths.append(path[:HORIZON])
    return paths


def result(future, side, reference):
    d=1 if side=="LONG" else -1
    entry=float(future[0][1])
    if abs(entry/reference-1)>.004: return None
    stop=entry*(1-d*.01); target=entry*(1+d*.025)
    for row in future:
        h,l=float(row[2]),float(row[3])
        if (l<=stop if d==1 else h>=stop): return -.01-COST
        if (h>=target if d==1 else l<=target): return .025-COST
    return d*(float(future[-1][4])/entry-1)-COST


def replay(rows, engine, max_windows=0):
    # Validate entire series with overlapping slices; never feed future data to either engine.
    for i in range(0,len(rows)-200,300):
        validate(rows[max(0,i-1):i+512])
    reports={k:[] for k in ("existing","kronos","bootstrap")}
    windows=0
    for i in range(CONTEXT,len(rows)-HORIZON+1,HORIZON):
        if max_windows and windows>=max_windows: break
        history=validate(rows[i-CONTEXT:i])
        future=rows[i:i+HORIZON]
        if any(int(b[0])-int(a[0])!=300000 for a,b in zip([history[-1]]+future[:-1],future)):
            continue
        windows+=1
        side=assess([float(r[4]) for r in history],[float(r[5]) for r in history])["decision"]
        if side not in ("LONG","SHORT"): continue
        reference=float(history[-1][4])
        pnl=result(future,side,reference)
        if pnl is None: continue
        reports["existing"].append(pnl)
        for name,paths in (("bootstrap",bootstrap(history,i)),("kronos",engine.sample(history))):
            report=summarize(paths,reference,history[-1][0],len(history))
            factor=gate(report,side)
            if factor: reports[name].append(pnl*factor)
    out={}
    for name,pnls in reports.items():
        equity=peak=1000.;dd=0.
        for pnl in pnls:
            equity+=100*pnl;peak=max(peak,equity);dd=max(dd,1-equity/peak)
        wins=sum(p for p in pnls if p>0); losses=-sum(p for p in pnls if p<0)
        out[name]={"trades":len(pnls),"net_pnl":100*sum(pnls),"win_rate":sum(p>0 for p in pnls)/len(pnls) if pnls else None,
                   "profit_factor":wins/losses if losses else None,"max_drawdown":dd}
    return {"windows":windows,"cost_round_trip":COST,"results":out,
            "limitations":"Fixed notional barrier replay, no funding, no full portfolio simulation; training overlap unknown; not proven out-of-sample."}


def main():
    p=argparse.ArgumentParser();p.add_argument("csv");p.add_argument("--max-windows",type=int,default=0);a=p.parse_args()
    with open(a.csv,newline="",encoding="utf-8-sig") as f:
        rows=[[float(r[k]) for k in ("timestamp","open","high","low","close","volume")] for r in csv.DictReader(f)]
    if len(rows)<CONTEXT+HORIZON: raise ValueError("insufficient history")
    print(json.dumps(replay(rows,Engine(),a.max_windows),indent=2,allow_nan=False))

if __name__=="__main__": main()
