"""Public-data-only multi-venue paper worker. Separate database; no order APIs."""
import argparse,sqlite3,time,math,json,os
from telegram_alerts import notify
from .shared_risk import init as risk_init,marked_equity
from .ai_agents import assess as select
from .multi_market import VENUES
from . import macro_research, laplace_research, news_agent_research
from .kronos_agent import ForecastWorker, mode as kronos_mode, gate as kronos_gate
FEE=.0006
SLIP=.0005

def init(db):
    risk_init(db)
    macro_research.init(db)
    news_agent_research.init(db)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS multi_control(id INTEGER PRIMARY KEY,active INTEGER);
    INSERT OR IGNORE INTO multi_control VALUES(1,1);
    CREATE TABLE IF NOT EXISTS multi_positions(venue TEXT,market TEXT,coin TEXT,side INTEGER,entry REAL,qty REAL,peak REAL,PRIMARY KEY(venue,market));
    CREATE TABLE IF NOT EXISTS multi_trades(ts REAL,venue TEXT,market TEXT,reason TEXT,pnl REAL);
    CREATE TABLE IF NOT EXISTS multi_decisions(venue TEXT,market TEXT,ts REAL,payload TEXT,PRIMARY KEY(venue,market));
    CREATE TABLE IF NOT EXISTS strategy_open(venue TEXT,market TEXT,strategy TEXT,PRIMARY KEY(venue,market));
    CREATE TABLE IF NOT EXISTS strategy_results(ts REAL,strategy TEXT,pnl REAL);
    CREATE TABLE IF NOT EXISTS scan_coverage(venue TEXT,market TEXT,attempted REAL,analyzed REAL,error TEXT,PRIMARY KEY(venue,market));
    CREATE TABLE IF NOT EXISTS multi_seen(venue TEXT,market TEXT,candle INTEGER,PRIMARY KEY(venue,market));
    """)

def process(db,venue,market,coin,bid,ask,ts,decision="WAIT",candle=0,book=None,strategy="unknown",size_factor=1.):
    if not all(math.isfinite(x) for x in (bid,ask,ts)) or not 0<bid<=ask or abs(time.time()-ts)>15: return "stale"
    with db:
        db.execute("BEGIN IMMEDIATE")
        p=db.execute("SELECT side,entry,qty,peak FROM multi_positions WHERE venue=? AND market=?",(venue,market)).fetchone()
        equity,peak,halted=db.execute("SELECT equity,peak,halted FROM shared_account WHERE id=1").fetchone()
        if p:
            side,entry,qty,best=p
            price=(bid if side==1 else ask)*(1-side*SLIP)
            pnl=side*qty*(price-entry)-qty*(entry+price)*FEE
            gain=side*(price-entry)/entry
            best=max(best,gain)
            previous=db.execute("SELECT ts FROM shared_marks WHERE venue=? AND symbol=?",(venue,coin)).fetchone()
            if previous and previous[0]>ts: return "old mark"
            db.execute("UPDATE multi_positions SET peak=? WHERE venue=? AND market=?",(best,venue,market))
            db.execute("INSERT OR REPLACE INTO shared_marks VALUES(?,?,?,?)",(venue,coin,pnl,ts))
            reason="STOP" if gain<=-.01 else "TARGET" if gain>=.025 else "TRAIL" if best>=.012 and best-gain>=.006 else None
            if reason:
                db.execute("DELETE FROM multi_positions WHERE venue=? AND market=?",(venue,market))
                db.execute("DELETE FROM shared_positions WHERE venue=? AND symbol=?",(venue,coin))
                db.execute("DELETE FROM shared_marks WHERE venue=? AND symbol=?",(venue,coin))
                db.execute("INSERT INTO shared_results VALUES(?,?)",(time.time(),pnl))
                db.execute("INSERT INTO multi_trades VALUES(?,?,?,?,?)",(time.time(),venue,market,reason,pnl))
                strat=db.execute("SELECT strategy FROM strategy_open WHERE venue=? AND market=?",(venue,market)).fetchone()
                db.execute("INSERT INTO strategy_results VALUES(?,?,?)",(time.time(),strat[0] if strat else "unknown",pnl))
                db.execute("DELETE FROM strategy_open WHERE venue=? AND market=?",(venue,market))
                equity+=pnl
                db.execute("UPDATE shared_account SET equity=? WHERE id=1",(equity,))
            marked=marked_equity(db,equity)
            if marked is not None:
                peak=max(peak,marked)
                db.execute("UPDATE shared_account SET peak=?,halted=CASE WHEN ?<=4750 OR ?<=?*.95 THEN 1 ELSE halted END WHERE id=1",(peak,marked,marked,peak))
            return reason or "HOLD"
        if decision not in ("LONG","SHORT") or not candle: return "WAIT"
        if halted or not db.execute("SELECT active FROM multi_control WHERE id=1").fetchone()[0]: return "paused"
        marked=marked_equity(db,equity)
        if marked is None: return "missing marks"
        budget=min(marked,equity)
        loss=db.execute("SELECT COALESCE(SUM(-pnl),0) FROM shared_results WHERE ts>=? AND pnl<0",(time.time()-86400,)).fetchone()[0]
        if budget<=4750 or budget<=peak*.95 or loss>=budget*.03 or (ask-bid)/bid>.002: return "risk"
        if db.execute("SELECT 1 FROM shared_positions WHERE symbol=?",(coin,)).fetchone(): return "duplicate coin"
        if db.execute("SELECT 1 FROM multi_seen WHERE venue=? AND market=? AND candle=?",(venue,market,candle)).fetchone(): return "duplicate candle"
        gross=db.execute("SELECT COALESCE(SUM(notional),0) FROM shared_positions").fetchone()[0]
        if not math.isfinite(size_factor) or not 0<size_factor<=1: return "forecast gate"
        size=min(100*size_factor,budget*.1*size_factor,budget*.3-gross)
        if size<10: return "exposure"
        side=1 if decision=="LONG" else -1
        entry=(ask if side==1 else bid)*(1+side*SLIP)
        qty=size/entry
        from .execution import book_fill
        if not book or book.get("timestamp") is None or abs(time.time()*1000-book["timestamp"])>15000: return "missing fresh depth"
        try: fill=book_fill(book["asks" if side==1 else "bids"],qty)
        except (ValueError,TypeError,KeyError): return "invalid depth"
        if fill is None or abs(fill/entry-1)>.002: return "insufficient depth"
        entry=fill*(1+side*SLIP)
        qty=size/entry
        db.execute("INSERT INTO shared_positions VALUES(?,?,?,?,?)",(venue,coin,size,size,time.time()))
        db.execute("INSERT INTO shared_marks VALUES(?,?,?,?)",(venue,coin,-size*FEE*2,ts))
        db.execute("INSERT INTO multi_positions VALUES(?,?,?,?,?,?,0)",(venue,market,coin,side,entry,qty))
        db.execute("INSERT OR REPLACE INTO multi_seen VALUES(?,?,?)",(venue,market,candle))
        db.execute("INSERT OR REPLACE INTO strategy_open VALUES(?,?,?)",(venue,market,strategy))
        return decision

def main():
    import ccxt
    p=argparse.ArgumentParser();p.add_argument("--db",default="multi-paper.sqlite");p.add_argument("--control",choices=["start","stop"]);a=p.parse_args()
    db=sqlite3.connect(a.db,timeout=30);init(db)
    if a.control:
        with db: db.execute("UPDATE multi_control SET active=? WHERE id=1",(int(a.control=="start"),))
        return
    db.close()
    from concurrent.futures import ThreadPoolExecutor
    kronos=ForecastWorker()
    def venue_worker(venue):
        db=sqlite3.connect(a.db,timeout=30)
        exchanges={};offset={}; refreshed=0
        while True:
            try:
                if venue not in exchanges:
                    ex=getattr(ccxt,venue)({"enableRateLimit":True,"timeout":5000,"options":{"defaultType":"swap"}})
                    ex.load_markets();exchanges[venue]=ex
                ex=exchanges[venue]
                if time.time()-refreshed>3600:
                    ex.load_markets(True);refreshed=time.time()
                markets=[s for s,m in ex.markets.items() if m.get("swap") and m.get("linear") and m.get("settle")=="USDT" and m.get("active") is not False]
                if not markets: time.sleep(10);continue
                with db:
                    db.executemany("INSERT OR IGNORE INTO scan_coverage VALUES(?,?,NULL,NULL,NULL)",[(venue,m) for m in markets])
                    for (old,) in db.execute("SELECT market FROM scan_coverage WHERE venue=?",(venue,)).fetchall():
                        if old not in markets: db.execute("DELETE FROM scan_coverage WHERE venue=? AND market=?",(venue,old))
                active=[x[0] for x in db.execute("SELECT market FROM multi_positions WHERE venue=?",(venue,))]
                i=offset.get(venue,0);batch=[markets[(i+j)%len(markets)] for j in range(min(3,len(markets)))];offset[venue]=(i+3)%len(markets)
                revisit=kronos.ready_markets(venue) if kronos_mode()!="off" else []
                batch=list(dict.fromkeys(batch+revisit))
                for market in dict.fromkeys(active+batch):
                    try:
                        decision="WAIT";candle=0;strategy="unknown";size_factor=1.;forecast=None
                        if market in batch:
                            with db: db.execute("UPDATE scan_coverage SET attempted=?,error=? WHERE venue=? AND market=?",(time.time(),"insufficient fresh candles",venue,market))
                            try:
                                rows=ex.fetch_ohlcv(market,"5m",limit=513 if kronos_mode()!="off" else 250)
                            except Exception:
                                if kronos_mode()=="off": raise
                                rows=ex.fetch_ohlcv(market,"5m",limit=250)
                            now=time.time()*1000
                            rows=[x for x in rows if x[0]+300000<=now]
                            if len(rows)>=200 and now-rows[-1][0]<=660000:
                                analysis=select([x[4] for x in rows],[x[5] for x in rows]);decision=analysis["decision"];candle=rows[-1][0];strategy=analysis.get("strategy","unknown")
                                analysis["macro_research"]=macro_research.context(db)
                                if kronos_mode()!="off":
                                    forecast=kronos.request(venue,market,rows,decision)
                                    analysis["kronos"]=forecast
                                    factor=kronos_gate(forecast,decision)
                                    analysis["kronos_factor"]=factor
                                    if kronos_mode()=="paper_gate" and market not in active and decision in ("LONG","SHORT"):
                                        size_factor=factor
                                        if not factor: decision="WAIT"
                                        analysis["decision"]=decision
                                try:
                                    analysis["laplace_research"]=laplace_research.evaluate([x[4] for x in rows],window=100)
                                except ValueError:
                                    analysis["laplace_research"]={"mode":"research_only","status":"insufficient data"}
                                with db:
                                    db.execute("INSERT OR REPLACE INTO multi_decisions VALUES(?,?,?,?)",(venue,market,time.time(),json.dumps(analysis)))
                                    news_agent_research.record(db,venue,market,candle,rows[-1][4],analysis.get("agents",{}))
                                    db.execute("UPDATE scan_coverage SET analyzed=?,error=NULL WHERE venue=? AND market=?",(time.time(),venue,market))
                        book=ex.fetch_order_book(market,20) if decision in ("LONG","SHORT") else None
                        if book is not None:
                            # Local receipt time is not a substitute for exchange timestamp.
                            if book.get("timestamp") is None: decision="WAIT"
                        t=ex.fetch_ticker(market)
                        if kronos_mode()=="paper_gate" and decision in ("LONG","SHORT"):
                            if not forecast or forecast.get("candle")!=candle or time.time()*1000-candle>600000 or abs((float(t["bid"])+float(t["ask"]))/2/forecast["reference"]-1)>.004: decision="WAIT"
                        result=process(db,venue,market,ex.market(market)["base"],float(t["bid"]),float(t["ask"]),float(t["timestamp"])/1000,decision,candle,book,strategy,size_factor)
                        print(venue,market,result,flush=True)
                        if result in ("LONG","SHORT","STOP","TARGET","TRAIL"):
                            token=os.environ.get("TELEGRAM_BOT_TOKEN","")
                            chat=os.environ.get("TELEGRAM_CHAT_ID","")
                            if token and chat:
                                balance=db.execute("SELECT equity FROM shared_account WHERE id=1").fetchone()[0]
                                msg=f"AIONEX PC | SANAL | {venue} {market} | {result} | Bakiye: {balance:.2f} USDT"
                                if result in ("STOP","TARGET","TRAIL"):
                                    last=db.execute("SELECT pnl FROM multi_trades WHERE venue=? AND market=? ORDER BY ts DESC LIMIT 1",(venue,market)).fetchone()
                                    if last: msg+=f" | Net K/Z: {last[0]:+.4f} USDT"
                                if not notify(token,chat,msg): print("Telegram delivery failed",flush=True)
                    except Exception as e:
                        with db: db.execute("UPDATE scan_coverage SET error=? WHERE venue=? AND market=?",(type(e).__name__,venue,market))
                        print(venue,market,type(e).__name__,flush=True)
            except Exception as e: print(venue,type(e).__name__,flush=True)

            time.sleep(2)
    with ThreadPoolExecutor(max_workers=len(VENUES)) as pool:
        futures=[pool.submit(venue_worker,v) for v in VENUES]
        for future in futures:future.result()
if __name__=="__main__": main()
