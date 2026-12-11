"""Read-only public market research; separate SQLite archive."""
import argparse,sqlite3,time,json,math
from concurrent.futures import ThreadPoolExecutor
from .multi_market import VENUES

def collect(venue):
    import ccxt
    ex=getattr(ccxt,venue)({"enableRateLimit":True,"timeout":8000,"options":{"defaultType":"swap"}})
    ex.load_markets()
    markets=[s for s,m in ex.markets.items() if m.get("swap") and m.get("linear") and m.get("settle")=="USDT" and m.get("active") is not False]
    for method,kind in [("fetch_funding_rates","funding"),("fetch_open_interests","open_interest"),("fetch_tickers","ticker")]:
        try:
            if not getattr(ex,method,None):continue
            data=getattr(ex,method)(markets)
            for symbol,value in data.items():
                if symbol in markets:yield venue,symbol,kind,time.time(),json.dumps(value,default=str)
        except Exception as e:
            yield venue,"*",kind+"_error",time.time(),json.dumps({"error":type(e).__name__})

def arbitrage(db):
    quotes={}
    for venue,symbol,ts,payload in db.execute("SELECT venue,symbol,ts,payload FROM latest WHERE kind='ticker'"):
        if time.time()-ts>60:continue
        d=json.loads(payload)
        if not d.get("timestamp") or abs(time.time()*1000-d["timestamp"])>15000:continue
        bid,ask=d.get("bid"),d.get("ask")
        if bid and ask and 0<bid<=ask:quotes.setdefault(symbol,[]).append((venue,bid,ask))
    return sorted([dict(symbol=s,buy=a[0],sell=b[0],net_pct=100*(b[1]/a[2]-1-.0022)) for s,qs in quotes.items() for a in qs for b in qs if a[0]!=b[0] and b[1]/a[2]>1.0022],key=lambda x:x["net_pct"],reverse=True)

def report(paper_db):
    with sqlite3.connect(paper_db) as db:
        return {label:dict(zip(("trades","wins","net_pnl"),db.execute("SELECT COUNT(*),COALESCE(SUM(pnl>0),0),COALESCE(SUM(pnl),0) FROM multi_trades WHERE ts>=?",(time.time()-days*86400,)).fetchone())) for label,days in (("daily",1),("weekly",7),("monthly",30))}

def correlation(a,b):
    if len(a)!=len(b) or len(a)<20: return None
    if any(not math.isfinite(x) or x<=0 for x in a+b):return None
    x=[math.log(v/u) for u,v in zip(a,a[1:])];y=[math.log(v/u) for u,v in zip(b,b[1:])]
    mx=sum(x)/len(x);my=sum(y)/len(y)
    den=math.sqrt(sum((v-mx)**2 for v in x)*sum((v-my)**2 for v in y))
    return sum((u-mx)*(v-my) for u,v in zip(x,y))/den if den else None

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",default="market-research.sqlite");p.add_argument("--paper-db",default="multi-paper.sqlite");p.add_argument("--once",action="store_true");a=p.parse_args()
    with sqlite3.connect(a.db) as db:
        db.execute("CREATE TABLE IF NOT EXISTS archive(venue TEXT,symbol TEXT,kind TEXT,ts REAL,payload TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS latest(venue TEXT,symbol TEXT,kind TEXT,ts REAL,payload TEXT,PRIMARY KEY(venue,symbol,kind))")
        def safe(v):
            try:return list(collect(v))
            except Exception as e:return [(v,"*","connection_error",time.time(),json.dumps({"error":type(e).__name__}))]
        while True:
            with ThreadPoolExecutor(max_workers=8) as pool:
                for rows in pool.map(safe,VENUES):
                    with db:
                        db.executemany("INSERT INTO archive VALUES(?,?,?,?,?)",rows)
                        db.executemany("INSERT OR REPLACE INTO latest VALUES(?,?,?,?,?)",rows)
            print(json.dumps({"arbitrage_indicative":arbitrage(db),"reports":report(a.paper_db)},default=str),flush=True)
            if a.once:break
            time.sleep(60)
if __name__=="__main__":main()
