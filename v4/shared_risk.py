"""Shared paper reservation ledger. Not an exchange execution adapter."""
import math,time
def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS shared_account(id INTEGER PRIMARY KEY CHECK(id=1),equity REAL NOT NULL,peak REAL NOT NULL,halted INTEGER NOT NULL);
    INSERT OR IGNORE INTO shared_account VALUES(1,5000,5000,0);
    CREATE TABLE IF NOT EXISTS shared_positions(venue TEXT,symbol TEXT,notional REAL,margin REAL,opened REAL,PRIMARY KEY(venue,symbol));
    CREATE TABLE IF NOT EXISTS shared_marks(venue TEXT,symbol TEXT,pnl REAL NOT NULL,ts REAL NOT NULL,PRIMARY KEY(venue,symbol));
    CREATE TABLE IF NOT EXISTS shared_results(ts REAL,pnl REAL);
    """)
    with db:
        db.execute("UPDATE shared_account SET equity=5000,peak=5000 WHERE id=1 AND equity=1000 AND peak=1000 AND halted=0 AND NOT EXISTS(SELECT 1 FROM shared_positions) AND NOT EXISTS(SELECT 1 FROM shared_results)")
def marked_equity(db,equity):
    rows=db.execute("SELECT m.pnl,m.ts FROM shared_positions p LEFT JOIN shared_marks m ON p.venue=m.venue AND p.symbol=m.symbol").fetchall()
    if any(ts is None or abs(time.time()-ts)>15 for pnl,ts in rows): return None
    return equity+sum(pnl for pnl,ts in rows)

def mark(db,venue,symbol,pnl,ts):
    if not all(math.isfinite(x) for x in (pnl,ts)) or abs(time.time()-ts)>15: return False
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM shared_positions WHERE venue=? AND symbol=?",(venue,symbol)).fetchone(): return False
        db.execute("INSERT INTO shared_marks VALUES(?,?,?,?) ON CONFLICT(venue,symbol) DO UPDATE SET pnl=excluded.pnl,ts=excluded.ts WHERE excluded.ts>=shared_marks.ts",(venue,symbol,pnl,ts))
        equity,peak=db.execute("SELECT equity,peak FROM shared_account WHERE id=1").fetchone()
        marked=marked_equity(db,equity)
        if marked is not None:
            peak=max(peak,marked)
            db.execute("UPDATE shared_account SET peak=?,halted=CASE WHEN ?<=4750 OR ?<=?*.95 THEN 1 ELSE halted END WHERE id=1",(peak,marked,marked,peak))
        return True

def reserve(db,venue,symbol,notional,margin):
    if not all(math.isfinite(x) for x in (notional,margin)) or not 0<margin<=notional: return False
    with db:
        db.execute("BEGIN IMMEDIATE")
        equity,peak,halted=db.execute("SELECT equity,peak,halted FROM shared_account WHERE id=1").fetchone()
        gross,locked=db.execute("SELECT COALESCE(SUM(notional),0),COALESCE(SUM(margin),0) FROM shared_positions").fetchone()
        loss=db.execute("SELECT COALESCE(SUM(-pnl),0) FROM shared_results WHERE ts>=? AND pnl<0",(time.time()-86400,)).fetchone()[0]
        marked=marked_equity(db,equity)
        if marked is None: return False
        equity=min(equity,marked)
        if halted or equity<=4750 or equity<=peak*.95 or loss>=equity*.03: return False
        if notional>min(100,equity*.1) or gross+notional>equity*.3 or locked+margin>equity: return False
        if db.execute("SELECT 1 FROM shared_positions WHERE symbol=?",(symbol,)).fetchone(): return False
        db.execute("INSERT INTO shared_positions VALUES(?,?,?,?,?)",(venue,symbol,notional,margin,time.time()))
        db.execute("INSERT OR REPLACE INTO shared_marks VALUES(?,?,0,?)",(venue,symbol,time.time()))
        return True
def settle(db,venue,symbol,pnl):
    if not math.isfinite(pnl): raise ValueError("Invalid PnL")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("DELETE FROM shared_positions WHERE venue=? AND symbol=?",(venue,symbol)).rowcount: return False
        db.execute("DELETE FROM shared_marks WHERE venue=? AND symbol=?",(venue,symbol))
        db.execute("INSERT INTO shared_results VALUES(?,?)",(time.time(),pnl))
        db.execute("UPDATE shared_account SET equity=equity+? WHERE id=1",(pnl,))
        db.execute("UPDATE shared_account SET peak=MAX(peak,equity),halted=CASE WHEN equity<=4750 OR equity<=peak*.95 THEN 1 ELSE halted END WHERE id=1")
        return True
