import argparse, sqlite3, json
from pathlib import Path
import duckdb
import pandas as pd
from apscheduler.schedulers.blocking import BlockingScheduler

def archive(source, destination):
    with sqlite3.connect(source,timeout=10) as src:
        trades=pd.read_sql_query("SELECT rowid AS source_id,* FROM multi_trades",src)
    with duckdb.connect(str(destination)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS paper_trades AS SELECT * FROM trades WHERE false")
        db.execute("INSERT INTO paper_trades SELECT * FROM trades WHERE source_id NOT IN (SELECT source_id FROM paper_trades)")
        return db.execute("SELECT count(*),coalesce(sum(pnl),0) FROM paper_trades").fetchone()

def report(destination, output):
    import quantstats as qs
    with duckdb.connect(str(destination),read_only=True) as db:
        rows=db.execute("SELECT ts,pnl FROM paper_trades ORDER BY ts").df()
    if rows.empty:return
    rows["day"]=pd.to_datetime(rows.ts,unit="s",utc=True).dt.floor("D")
    daily=rows.groupby("day").pnl.sum()
    daily=daily.reindex(pd.date_range(daily.index.min(),daily.index.max(),freq="D"),fill_value=0)
    equity=1000+daily.cumsum()
    returns=daily/(equity-daily)
    result={"trades":len(rows),"net_pnl":float(rows.pnl.sum()),"win_rate":float((rows.pnl>0).mean()),"daily_realized_max_drawdown":float(qs.stats.max_drawdown(returns)),"daily_realized_sharpe":float(qs.stats.sharpe(returns,periods=365)) if len(returns)>1 and returns.std()>0 else None,"basis":"realized daily paper PnL; excludes open positions"}
    Path(output).write_text(json.dumps(result,indent=2),encoding="utf-8")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",required=True);p.add_argument("--archive",required=True);p.add_argument("--report",required=True)
    a=p.parse_args()
    def job():
        archive(a.source,a.archive)
        report(a.archive,a.report)
    job()
    scheduler=BlockingScheduler(timezone="UTC")
    scheduler.add_job(job,"interval",minutes=5,max_instances=1,coalesce=True)
    scheduler.start()
if __name__=="__main__":main()
