"""Research only: public RSS and out-of-sample directional agent evaluation."""
import argparse,sqlite3,time,json
from urllib.request import Request
from .safe_http import urlopen
from defusedxml.ElementTree import fromstring
FEEDS={"crypto":"https://www.coindesk.com/arc/outboundfeeds/rss/"}
DIRECTIONAL=("trend","momentum","ema_alignment","macd","rsi","breakout")
def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS research_news(url TEXT PRIMARY KEY,title TEXT,published TEXT,category TEXT,received REAL);
    CREATE TABLE IF NOT EXISTS agent_forecasts(venue TEXT,market TEXT,candle INTEGER,agent TEXT,vote INTEGER,price REAL,outcome INTEGER,PRIMARY KEY(venue,market,candle,agent));
    """)
def record(db,venue,market,candle,price,agents):
    # Evaluate only against the next observed closed candle, never the entry candle.
    for old,agent,vote,entry in db.execute("SELECT candle,agent,vote,price FROM agent_forecasts WHERE venue=? AND market=? AND outcome IS NULL AND candle<?",(venue,market,candle)).fetchall():
        if candle-old==300000:
            outcome=int((price-entry)*vote>0) if vote else -1
        else:outcome=-2
        db.execute("UPDATE agent_forecasts SET outcome=? WHERE venue=? AND market=? AND candle=? AND agent=?",(outcome,venue,market,old,agent))
    for agent in (*DIRECTIONAL,"volume","risk"):
        vote=int(agents.get(agent,0))
        db.execute("INSERT OR IGNORE INTO agent_forecasts VALUES(?,?,?,?,?,?,?)",(venue,market,candle,agent,vote,price,None if agent in DIRECTIONAL else -3))
def scores(db):
    return [dict(agent=a,evaluated=n,correct=w,accuracy=100*w/n if n else None) for a,n,w in db.execute("SELECT agent,SUM(CASE WHEN outcome IN (0,1) THEN 1 ELSE 0 END),SUM(CASE WHEN outcome=1 THEN 1 ELSE 0 END) FROM agent_forecasts GROUP BY agent")]
def news(db):
    for category,url in FEEDS.items():
        try:
            with urlopen(Request(url,headers={"User-Agent":"AIONEX research"}),timeout=10) as response:
                root=fromstring(response.read(2000000))
            with db:
                for item in root.findall(".//item"):
                    link=item.findtext("link","")
                    if link.startswith("https://"):
                        db.execute("INSERT OR IGNORE INTO research_news VALUES(?,?,?,?,?)",(link,item.findtext("title",""),item.findtext("pubDate",""),category,time.time()))
        except Exception as e:print(category,type(e).__name__,flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",required=True);a=p.parse_args()
    with sqlite3.connect(a.db,timeout=30) as db:
        init(db)
        while True:
            news(db)
            print(json.dumps(scores(db)),flush=True)
            time.sleep(300)
if __name__=="__main__":main()
