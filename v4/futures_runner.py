"""Paper only. Public Binance USD-M data; no credentials or order endpoints."""
import json, sqlite3, time, math, argparse, os
from . import okx_feed, bitget_feed
from urllib.request import urlopen
from urllib.parse import urlencode
from .futures_signal import signal, exit_decision, consensus
from .strategy_select import select

SYMBOLS=("BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT","XRPUSDT")
FEE=.0006
SLIP=.0005
def get(path, **params):
    if os.environ.get("PAPER_EXCHANGE")=="bitget": return bitget_feed.get(path,**params)
    if os.environ.get("PAPER_EXCHANGE","binance")=="okx": return okx_feed.get(path,**params)
    with urlopen("https://fapi.binance.com"+path+"?"+urlencode(params),timeout=10) as r:
        return json.load(r)

def universe(limit=30):
    if os.environ.get("PAPER_EXCHANGE")=="bitget": return bitget_feed.universe(limit)
    if os.environ.get("PAPER_EXCHANGE","binance")=="okx": return okx_feed.universe(limit)
    info=get("/fapi/v1/exchangeInfo")
    allowed={x["symbol"] for x in info["symbols"] if x.get("status")=="TRADING" and x.get("contractType")=="PERPETUAL" and x.get("quoteAsset")=="USDT"}
    rows=get("/fapi/v1/ticker/24hr")
    ranked=sorted((x for x in rows if x["symbol"] in allowed and float(x["quoteVolume"])>0),key=lambda x:float(x["quoteVolume"]),reverse=True)
    return tuple(x["symbol"] for x in ranked[:limit]) or SYMBOLS

def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS futures_account(id INTEGER PRIMARY KEY,cash REAL,halted INTEGER);
    INSERT OR IGNORE INTO futures_account VALUES(1,1000,0);
    CREATE TABLE IF NOT EXISTS futures_positions(symbol TEXT PRIMARY KEY,side TEXT,entry REAL,qty REAL,margin REAL,peak REAL,fee REAL);
    CREATE TABLE IF NOT EXISTS futures_trades(ts REAL,symbol TEXT,side TEXT,reason TEXT,pnl REAL);
    CREATE TABLE IF NOT EXISTS paper_marks(symbol TEXT PRIMARY KEY, ts REAL, bid REAL, ask REAL);
    CREATE TABLE IF NOT EXISTS worker_health(symbol TEXT PRIMARY KEY, ts REAL, status TEXT);
    CREATE TABLE IF NOT EXISTS agent_decisions(symbol TEXT PRIMARY KEY, ts REAL, payload TEXT);
    CREATE TABLE IF NOT EXISTS position_open_times(symbol TEXT PRIMARY KEY, opened REAL);
    CREATE TABLE IF NOT EXISTS shock_cooldown(symbol TEXT PRIMARY KEY, until REAL);
    CREATE TABLE IF NOT EXISTS position_risk(symbol TEXT PRIMARY KEY, stop REAL, funding REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS margin_meta(symbol TEXT PRIMARY KEY, leverage INTEGER, funding_slot INTEGER);
    CREATE TABLE IF NOT EXISTS strategy_positions(symbol TEXT PRIMARY KEY, strategy TEXT);
    CREATE TABLE IF NOT EXISTS strategy_results(ts REAL, strategy TEXT, pnl REAL);
    CREATE TABLE IF NOT EXISTS partial_profit(symbol TEXT PRIMARY KEY, realized REAL);
    CREATE TABLE IF NOT EXISTS equity_peak(id INTEGER PRIMARY KEY, value REAL);
    INSERT OR IGNORE INTO equity_peak VALUES(1,1000);
    CREATE TABLE IF NOT EXISTS futures_seen(symbol TEXT PRIMARY KEY,candle INTEGER);
    """)
def tick(db,symbol,allow_entry=True,quote_only=False):
    candle_error=None
    existing=db.execute("SELECT 1 FROM futures_positions WHERE symbol=?",(symbol,)).fetchone()
    book=None
    try:
        candles=[] if quote_only else get("/fapi/v1/klines",symbol=symbol,interval="5m",limit=250)
    except Exception as e:
        candles=[]
        candle_error=type(e).__name__+": "+str(e)[:120]
    now=int(time.time()*1000)
    closed=[c for c in candles if int(c[6])<now]
    fresh=len(closed)>=200 and now-int(closed[-1][6])<=360000
    decision=select([float(c[4]) for c in closed],[float(c[5]) for c in closed]) if fresh else {"decision":"WAIT","reason":candle_error or "stale candles"}
    from .market_context import regime,correlation,large_trades
    closes=[float(c[4]) for c in closed] if fresh else []
    decision["regime"]=regime(closes)
    sig=decision["decision"]
    correlations={}
    if sig in ("LONG","SHORT") and allow_entry and not existing:
        for other,side in db.execute("SELECT symbol,side FROM futures_positions WHERE symbol!=?",(symbol,)).fetchall():
            try:
                rows=get("/fapi/v1/klines",symbol=other,interval="5m",limit=250)
                lookup={int(c[0]):float(c[4]) for c in rows if int(c[6])<now}
                pairs=[(float(c[4]),lookup[int(c[0])]) for c in closed if int(c[0]) in lookup][-60:]
                corr=correlation([p[0] for p in pairs],[p[1] for p in pairs])
                correlations[other]=corr if side==sig or corr is None else -corr
            except Exception: correlations[other]=None
        if os.environ.get("PAPER_EXCHANGE")=="bitget":
            try: decision["large_trades"]=large_trades(bitget_feed.request("fills",symbol=symbol,limit=100))
            except Exception: decision["large_trades"]={"imbalance":None}
    decision["correlations"]=correlations
    higher_ok=False
    if sig in ("LONG","SHORT") and not existing:
        try:
            from .futures_signal import ema
            hourly=get("/fapi/v1/klines",symbol=symbol,interval="1h",limit=100)
            h=[float(c[4]) for c in hourly if int(c[6])<int(time.time()*1000)]
            if len(h)>=60 and int(time.time()*1000)-int(hourly[-1][6])<7200000:
                fast,slow=ema(h,20),ema(h,50)
                higher_ok=(h[-1]>fast>slow if sig=="LONG" else h[-1]<fast<slow)
        except Exception:
            higher_ok=False
    if not existing and allow_entry and sig in ("LONG","SHORT") and higher_ok and os.environ.get("PAPER_EXCHANGE")=="bitget":
        try: book=bitget_feed.request("merge-depth",symbol=symbol,limit="20")
        except Exception: pass
    funding_rows=None
    if existing and not quote_only and os.environ.get("PAPER_EXCHANGE")=="bitget":
        try:
            from .funding_feed import history
            funding_rows=history(symbol)
        except Exception as e: decision["funding_error"]=str(e)[:120]
    quote=get("/fapi/v1/ticker/bookTicker",symbol=symbol)
    now=int(time.time()*1000)
    bid,ask=float(quote["bidPrice"]),float(quote["askPrice"])
    if not (0<bid<=ask and math.isfinite(ask)) or abs(now-int(quote["time"]))>15000: raise ValueError("Invalid or stale quote")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not quote_only:
            db.execute("INSERT OR REPLACE INTO agent_decisions VALUES(?,?,?)",(symbol,time.time(),json.dumps(decision)))
        previous=db.execute("SELECT ts FROM paper_marks WHERE symbol=?",(symbol,)).fetchone()
        quote_ts=int(quote["time"])/1000
        if previous and previous[0]>quote_ts: return
        db.execute("INSERT OR REPLACE INTO paper_marks VALUES(?,?,?,?)",(symbol,quote_ts,bid,ask))
        # A monitor tick must never evaluate a new entry after a concurrent close.
        if quote_only and not db.execute("SELECT 1 FROM futures_positions WHERE symbol=?",(symbol,)).fetchone(): return
        # Track marked portfolio drawdown even when no new signal is available.
        cash_now=db.execute("SELECT cash FROM futures_account WHERE id=1").fetchone()[0]
        equity_now=cash_now
        complete=True
        for side,entry,qty,margin,ts,b,a in db.execute("SELECT p.side,p.entry,p.qty,p.margin,m.ts,m.bid,m.ask FROM futures_positions p LEFT JOIN paper_marks m ON p.symbol=m.symbol"):
            if ts is None or abs(time.time()-ts)>180:
                complete=False
                break
            mark=b if side=="LONG" else a
            equity_now+=margin+(1 if side=="LONG" else -1)*qty*(mark-entry)-qty*mark*(FEE+SLIP)
        if complete:
            peak_now=max(equity_now,db.execute("SELECT value FROM equity_peak WHERE id=1").fetchone()[0])
            db.execute("UPDATE equity_peak SET value=? WHERE id=1",(peak_now,))
            if equity_now<=950 or equity_now<=peak_now*.95:
                db.execute("UPDATE futures_account SET halted=1 WHERE id=1")
        cash,halted=db.execute("SELECT cash,halted FROM futures_account").fetchone()
        pos=db.execute("SELECT side,entry,qty,margin,peak,fee FROM futures_positions WHERE symbol=?",(symbol,)).fetchone()
        if pos:
            side,entry,qty,margin,peak,fee=pos
            d=1 if side=="LONG" else -1
            mark=bid if d==1 else ask
            peak=max(peak,mark) if d==1 else min(peak,mark)
            opened=db.execute("SELECT opened FROM position_open_times WHERE symbol=?",(symbol,)).fetchone()
            if opened is None:
                db.execute("INSERT INTO position_open_times VALUES(?,?)",(symbol,time.time()))
            age=time.time()-opened[0] if opened else 0
            from .margin import liquidation,funding
            meta=db.execute("SELECT leverage,funding_slot FROM margin_meta WHERE symbol=?",(symbol,)).fetchone()
            # Published rates, valued at the current paper mark (approximation).
            if meta and opened and funding_rows is not None:
                cursor=max(int(opened[0]*1000),meta[1] if meta[1]>1000000000000 else int(time.time()*1000))
                for ts,rate in funding_rows:
                    if not cursor<ts<=now: continue
                    cost=min(margin,funding(side,qty,mark,rate))
                    db.execute("INSERT OR IGNORE INTO position_risk VALUES(?,.01,0)",(symbol,))
                    db.execute("UPDATE position_risk SET funding=funding+? WHERE symbol=?",(cost,symbol))
                    margin-=cost
                    cursor=ts
                db.execute("UPDATE futures_positions SET margin=? WHERE symbol=?",(margin,symbol))
                db.execute("UPDATE margin_meta SET funding_slot=? WHERE symbol=?",(cursor,symbol))
            reason=exit_decision(side,entry,mark,peak,sig if age>=300 else "WAIT")
            risk=db.execute("SELECT stop,funding FROM position_risk WHERE symbol=?",(symbol,)).fetchone()
            if risk and reason in ("HOLD","STOP"):
                gain_now=d*(mark-entry)/entry
                reason="STOP" if gain_now<=-risk[0] else "HOLD"
            if meta and liquidation(side,entry,qty,margin,mark): reason="LIQUIDATION"
            db.execute("UPDATE futures_positions SET peak=? WHERE symbol=?",(peak,symbol))
            partial=db.execute("SELECT realized FROM partial_profit WHERE symbol=?",(symbol,)).fetchone()
            gain=d*(mark-entry)/entry
            if partial and reason=="HOLD" and gain<=.0025:
                reason="PROTECT_REMAINDER"
            if not partial and reason=="HOLD" and gain>=.012:
                fraction=.5
                fill=mark*(1-d*SLIP)
                pnl=d*qty*fraction*(fill-entry)-qty*fraction*fill*FEE
                db.execute("UPDATE futures_account SET cash=cash+? WHERE id=1",(margin*fraction+pnl,))
                db.execute("UPDATE futures_positions SET qty=?,margin=?,fee=? WHERE symbol=?",(qty*(1-fraction),margin*(1-fraction),fee*(1-fraction),symbol))
                db.execute("INSERT INTO partial_profit VALUES(?,?)",(symbol,pnl-fee*fraction))
                decision["execution"]="PARTIAL_TARGET"
                db.execute("UPDATE agent_decisions SET payload=? WHERE symbol=?",(json.dumps(decision),symbol))
                return
            if reason not in ("HOLD","INVALID"):
                decision["execution"]="CLOSE_"+reason
                db.execute("UPDATE agent_decisions SET payload=? WHERE symbol=?",(json.dumps(decision),symbol))
                fill=mark*(1-d*SLIP)
                pnl=d*qty*(fill-entry)-qty*fill*FEE
                pnl=max(-margin,pnl) if meta else pnl
                db.execute("UPDATE futures_account SET cash=cash+? WHERE id=1",(margin+pnl,))
                db.execute("DELETE FROM margin_meta WHERE symbol=?",(symbol,))
                db.execute("DELETE FROM futures_positions WHERE symbol=?",(symbol,))
                db.execute("DELETE FROM position_open_times WHERE symbol=?",(symbol,))
                db.execute("INSERT INTO futures_trades VALUES(?,?,?,?,?)",(time.time(),symbol,side,reason,pnl-fee+(partial[0] if partial else 0)-(risk[1] if risk else 0)))
                strategy_row=db.execute("SELECT strategy FROM strategy_positions WHERE symbol=?",(symbol,)).fetchone()
                if strategy_row:
                    db.execute("INSERT INTO strategy_results VALUES(?,?,?)",(time.time(),strategy_row[0],pnl-fee+(partial[0] if partial else 0)-(risk[1] if risk else 0)))
                db.execute("DELETE FROM strategy_positions WHERE symbol=?",(symbol,))
                db.execute("DELETE FROM partial_profit WHERE symbol=?",(symbol,))
                db.execute("DELETE FROM position_risk WHERE symbol=?",(symbol,))
            return
        def reject(reason):
            decision["execution"]=reason
            db.execute("UPDATE agent_decisions SET payload=? WHERE symbol=?",(json.dumps(decision),symbol))
        from .stress import circuit_breaker
        shock=circuit_breaker(closed,bid,ask)
        if shock and shock!="insufficient history":
            db.execute("INSERT OR REPLACE INTO shock_cooldown VALUES(?,?)",(symbol,time.time()+900))
            return reject(shock)
        cooldown=db.execute("SELECT until FROM shock_cooldown WHERE symbol=?",(symbol,)).fetchone()
        if cooldown and cooldown[0]>time.time(): return reject("market shock cooldown")
        if not allow_entry: return reject("entry disabled")
        if not fresh: return reject("stale candles")
        seen=db.execute("SELECT candle FROM futures_seen WHERE symbol=?",(symbol,)).fetchone()
        candle=int(closed[-1][0])
        if seen and seen[0]==candle: return reject("already evaluated candle")

        loss=db.execute("SELECT COALESCE(SUM(-pnl),0) FROM futures_trades WHERE ts>=? AND pnl<0",(time.time()-86400,)).fetchone()[0]
        exposure=db.execute("SELECT COALESCE(SUM(margin),0) FROM futures_positions").fetchone()[0]
        equity=cash+exposure
        for side,entry,qty,ts,b,a in db.execute("SELECT p.side,p.entry,p.qty,m.ts,m.bid,m.ask FROM futures_positions p LEFT JOIN paper_marks m ON p.symbol=m.symbol"):
            if ts is None or time.time()-ts>180: return reject("stale portfolio mark")
            mark=b if side=="LONG" else a
            equity+=(1 if side=="LONG" else -1)*qty*(mark-entry)-qty*mark*(FEE+SLIP)
        if equity<=0: return reject("invalid equity")
        peak_equity=max(equity,db.execute("SELECT value FROM equity_peak WHERE id=1").fetchone()[0])
        db.execute("UPDATE equity_peak SET value=? WHERE id=1",(peak_equity,))
        drawdown=1-equity/peak_equity
        if drawdown>=.05:
            db.execute("UPDATE futures_account SET halted=1 WHERE id=1")
            return reject("5 percent peak equity drawdown halt")
        if equity<=950:
            db.execute("UPDATE futures_account SET halted=1 WHERE id=1")
            return
        if halted: return reject("risk halt")
        if sig=="WAIT": return reject("no consensus")
        if loss>=.03*equity: return reject("daily loss limit")
        if (ask-bid)/bid>.002: return reject("spread too wide")
        # Confirm direction on independently closed hourly candles before entry.
        if sig not in ("LONG","SHORT"): return reject("no directional signal")
        # Higher-timeframe data is prefetched outside the database transaction.
        if not higher_ok: return reject("hourly trend not confirmed")
        if decision["regime"] not in (("BULL",) if sig=="LONG" else ("BEAR",)): return reject("market regime mismatch")
        current_others={x[0] for x in db.execute("SELECT symbol FROM futures_positions WHERE symbol!=?",(symbol,))}
        if current_others!=set(correlations): return reject("portfolio changed during analysis")
        if any(v is None or v>.8 for v in correlations.values()): return reject("correlated portfolio risk")
        imbalance=decision.get("large_trades",{}).get("imbalance")
        if imbalance is not None and imbalance*(1 if sig=="LONG" else -1)<-.6: return reject("opposing large trade pressure")
        reference=float(closed[-1][4])
        if abs((ask+bid)/2/reference-1)>.004: return reject("price moved too far from signal")
        recent=db.execute("SELECT ts FROM futures_trades WHERE symbol=? AND pnl<0 ORDER BY ts DESC LIMIT 1",(symbol,)).fetchone()
        if recent and time.time()-recent[0]<1800: return reject("30 minute loss cooldown")
        # Conservative directional concentration and adaptive sizing.
        same_side=db.execute("SELECT COUNT(*) FROM futures_positions WHERE side=?",(sig,)).fetchone()[0]
        if same_side>=2: return reject("direction concentration limit")
        recent_results=[x[0] for x in db.execute("SELECT pnl FROM futures_trades ORDER BY ts DESC,rowid DESC LIMIT 5")]
        streak=0
        for result in recent_results:
            if result>=0: break
            streak+=1
        size_factor=.5 if streak>=2 or drawdown>=.025 else 1.0
        if streak>=3:
            latest=db.execute("SELECT MAX(ts) FROM futures_trades").fetchone()[0]
            if latest and time.time()-latest<3600: return reject("portfolio loss cooldown")
        from .adaptive import assess
        from .strategy_guard import assess_strategy
        guard=assess_strategy(db,decision.get("strategy","none"),time.time())
        decision["strategy_guard"]=guard
        if guard["factor"]==0: return reject("strategy cooldown")
        size_factor=min(size_factor,guard["factor"])
        learning=assess(db,symbol,sig)
        decision["learning"]=learning
        size_factor=min(size_factor,learning["factor"])
        db.execute("UPDATE agent_decisions SET payload=? WHERE symbol=?",(json.dumps(decision),symbol))
        gross=db.execute("SELECT COALESCE(SUM(qty*entry),0) FROM futures_positions").fetchone()[0]
        margin=min(100*size_factor,equity*.10*size_factor,max(0,equity*.30-gross))
        if margin<=0: return reject("exposure limit")
        d=1 if sig=="LONG" else -1
        entry=(ask if d==1 else bid)*(1+d*SLIP)
        from .margin import leverage
        lev=leverage([float(c[4]) for c in closed],decision.get("score",0))
        # Keep notional exposure within existing 100 USDT / 30% risk limits.
        notional=margin
        margin=notional/lev
        qty=notional/entry
        fee=notional*FEE
        if os.environ.get("PAPER_EXCHANGE")=="bitget":
            try:
                from .execution import book_fill
                if book is None: return reject("order book unavailable")
                if abs(now-int(book["ts"]))>15000: return reject("stale order book")
                estimated=book_fill(book["asks" if d==1 else "bids"],qty)
                if estimated is None or abs(estimated/entry-1)>.002: return reject("insufficient order book liquidity")
                entry=estimated*(1+d*SLIP)
                qty=notional/entry
            except Exception: return reject("order book unavailable")
        gross=db.execute("SELECT COALESCE(SUM(qty*entry),0) FROM futures_positions").fetchone()[0]
        if gross+notional>equity*.30 or cash<margin+fee: return reject("notional exposure limit")
        from .execution import atr_stop
        stop=atr_stop(closed)
        db.execute("INSERT OR REPLACE INTO position_risk VALUES(?,?,0)",(symbol,stop))
        db.execute("INSERT OR REPLACE INTO strategy_positions VALUES(?,?)",(symbol,decision.get("strategy","none")))
        decision["atr_stop"]=stop
        db.execute("INSERT OR REPLACE INTO margin_meta VALUES(?,?,?)",(symbol,lev,int(time.time()*1000)))
        decision["leverage"]=lev
        db.execute("UPDATE agent_decisions SET payload=? WHERE symbol=?",(json.dumps(decision),symbol))
        decision["execution"]="OPEN_"+sig
        db.execute("UPDATE agent_decisions SET payload=? WHERE symbol=?",(json.dumps(decision),symbol))
        db.execute("INSERT OR REPLACE INTO futures_seen VALUES(?,?)",(symbol,candle))
        db.execute("DELETE FROM partial_profit WHERE symbol=?",(symbol,))
        db.execute("INSERT INTO futures_positions VALUES(?,?,?,?,?,?,?)",(symbol,sig,entry,qty,margin,entry,fee))
        db.execute("INSERT OR REPLACE INTO position_open_times VALUES(?,?)",(symbol,time.time()))
        db.execute("UPDATE futures_account SET cash=cash-? WHERE id=1",(margin+fee,))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",default="paper_v4.sqlite")
    p.add_argument("--once",action="store_true")
    args=p.parse_args()
    db=sqlite3.connect(args.db,timeout=30)
    init(db)
    venue=os.environ.get("PAPER_EXCHANGE","binance")
    if venue not in ("binance","okx","bitget"): raise ValueError("Unknown paper venue")
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS paper_venue(id INTEGER PRIMARY KEY, name TEXT)")
        previous=db.execute("SELECT name FROM paper_venue WHERE id=1").fetchone()
        if previous and previous[0]!=venue: raise RuntimeError("Use separate database for each venue")
        if not previous and venue!="binance" and db.execute("SELECT COUNT(*) FROM futures_positions").fetchone()[0]: raise RuntimeError("Existing positions require original venue")
        db.execute("INSERT OR IGNORE INTO paper_venue VALUES(1,?)",(venue,))
    symbols=SYMBOLS
    refresh=0
    offset=0
    ranked=[]
    next_rank=0
    next_backup=0
    import threading
    stop_monitor=threading.Event()
    def monitor():
        from concurrent.futures import ThreadPoolExecutor
        def check(symbol):
            conn=sqlite3.connect(args.db,timeout=10)
            try: tick(conn,symbol,allow_entry=False,quote_only=True)
            except Exception as e: print("position monitor",symbol,type(e).__name__,flush=True)
            finally: conn.close()
        conn=sqlite3.connect(args.db,timeout=10)
        try:
            with ThreadPoolExecutor(max_workers=4) as pool:
                while not stop_monitor.is_set():
                    started=time.monotonic()
                    active=[x[0] for x in conn.execute("SELECT symbol FROM futures_positions")]
                    list(pool.map(check,active))
                    stop_monitor.wait(max(0,1-(time.monotonic()-started)))
        finally: conn.close()
    worker=None
    if not args.once and args.db!=":memory:":
        worker=threading.Thread(target=monitor,daemon=True,name="position-monitor")
        worker.start()
    try:
        while True:
            if time.monotonic()>=refresh:
                try: symbols=universe(None)
                except Exception as e: print("universe",type(e).__name__,flush=True)
                refresh=time.monotonic()+900
            active=[x[0] for x in db.execute("SELECT symbol FROM futures_positions")]
            from .opportunity import batch as choose_batch,bitget_rank
            if venue=="bitget" and time.monotonic()>=next_rank:
                try: ranked=bitget_rank()
                except Exception: ranked=[]
                next_rank=time.monotonic()+60
            batch,offset=choose_batch(symbols,ranked,offset)
            for symbol in dict.fromkeys([*active,*batch]):
                try:
                    tick(db,symbol)
                    status="cycle completed"
                except Exception as e:
                    status=type(e).__name__
                    print(symbol,status,flush=True)
                with db:
                    db.execute("INSERT OR REPLACE INTO worker_health VALUES(?,?,?)",(symbol,time.time(),status))
            if time.monotonic()>=next_backup and os.environ.get("PAPER_BACKUP_DIR"):
                try:
                    from .backup import backup
                    backup(db,os.environ["PAPER_BACKUP_DIR"])
                except Exception as e: print("backup",str(e),flush=True)
                next_backup=time.monotonic()+3600
            if args.once: break
            time.sleep(10)
    finally:
        stop_monitor.set()
        if worker: worker.join(timeout=15)
        db.close()
if __name__=="__main__": main()
