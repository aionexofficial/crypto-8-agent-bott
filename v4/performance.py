import sqlite3, argparse, json, math

def report(db):
    rows=db.execute("SELECT ts,pnl FROM futures_trades ORDER BY ts,rowid").fetchall()
    pnls=[float(p) for _,p in rows]
    gains=sum(p for p in pnls if p>0); losses=-sum(p for p in pnls if p<0)
    equity=peak=1000.; drawdown=0.
    for p in pnls:
        equity+=p; peak=max(peak,equity); drawdown=max(drawdown,(peak-equity)/peak)
    return {"closed_trades":len(pnls),"net_realized_pnl":sum(pnls),"win_rate":sum(p>0 for p in pnls)/len(pnls) if pnls else None,"profit_factor":gains/losses if losses else None,"expectancy_usdt":sum(pnls)/len(pnls) if pnls else None,"realized_drawdown_pct":100*drawdown,"gross_wins":gains,"gross_losses":losses}

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--db",default="paper_v4.sqlite"); a=p.parse_args()
    with sqlite3.connect(a.db) as db: print(json.dumps(report(db),indent=2))
