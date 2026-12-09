import sqlite3, argparse, json, math, statistics

def report(db,since=0):
    rows=db.execute("SELECT ts,pnl FROM futures_trades WHERE ts>=? ORDER BY ts,rowid",(since,)).fetchall()
    pnls=[float(p) for _,p in rows]
    gains=sum(p for p in pnls if p>0); losses=-sum(p for p in pnls if p<0)
    equity=peak=1000.; drawdown=0.
    for p in pnls:
        equity+=p; peak=max(peak,equity); drawdown=max(drawdown,(peak-equity)/peak)
    daily={}
    for ts,pnl in rows: daily[int(ts//86400)]=daily.get(int(ts//86400),0)+pnl
    returns=[]
    balance=1000.
    if daily:
        for day in range(min(daily),max(daily)+1):
            p=daily.get(day,0)
            if balance<=0: break
            returns.append(p/balance)
            balance+=p
    sd=statistics.stdev(returns) if len(returns)>1 else 0
    sharpe=math.sqrt(365)*statistics.mean(returns)/sd if sd else None
    return {"daily_realized_sharpe_approx":sharpe,"recovery_factor_approx":sum(pnls)/(1000*drawdown) if drawdown else None,"closed_trades":len(pnls),"net_realized_pnl":sum(pnls),"win_rate":sum(p>0 for p in pnls)/len(pnls) if pnls else None,"profit_factor":gains/losses if losses else None,"expectancy_usdt":sum(pnls)/len(pnls) if pnls else None,"realized_drawdown_pct":100*drawdown,"gross_wins":gains,"gross_losses":losses}

def periods(db,now=None):
    import time
    now=time.time() if now is None else now
    return {name:report(db,now-days*86400) for name,days in (("24h",1),("7d",7),("30d",30))}

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--db",default="paper_v4.sqlite"); a=p.parse_args()
    with sqlite3.connect(a.db) as db: print(json.dumps({"all":report(db),**periods(db)},indent=2))
