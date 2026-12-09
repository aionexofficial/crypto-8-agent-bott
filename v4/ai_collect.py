"""Public market data collector; never sends orders."""
import sqlite3,time,argparse,math
from .bitget_feed import get,universe
def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS ai_candles(symbol TEXT,ts INTEGER,close REAL,volume REAL,PRIMARY KEY(symbol,ts))")
    db.commit()
def collect(db,symbol,rows,now=None):
    now=int(time.time()*1000) if now is None else now
    valid=[]
    for row in rows:
        try:
            ts=int(row[0]);c=float(row[4]);v=float(row[5])
            if ts+300000<=now and ts%300000==0 and math.isfinite(c) and math.isfinite(v) and c>0 and v>=0: valid.append((symbol,ts,c,v))
        except (ValueError,TypeError,IndexError): continue
    with db: db.executemany("INSERT OR IGNORE INTO ai_candles VALUES(?,?,?,?)",valid)
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",default="ai-research.sqlite");p.add_argument("--once",action="store_true");a=p.parse_args()
    db=sqlite3.connect(a.db);init(db)
    while True:
        try:
            for symbol in universe(30):
                try: collect(db,symbol,get("/fapi/v1/klines",symbol=symbol,interval="5m",limit=250))
                except Exception as e: print(symbol,type(e).__name__,flush=True)
        except Exception as e: print(type(e).__name__,flush=True)
        if a.once: break
        time.sleep(300)
if __name__=="__main__": main()
