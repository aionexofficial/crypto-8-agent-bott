"""Shared paper reservation ledger. Not an exchange execution adapter."""
import math,time
def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS shared_account(id INTEGER PRIMARY KEY CHECK(id=1),equity REAL NOT NULL,peak REAL NOT NULL,halted INTEGER NOT NULL);
    INSERT OR IGNORE INTO shared_account VALUES(1,1000,1000,0);
    CREATE TABLE IF NOT EXISTS shared_positions(venue TEXT,symbol TEXT,notional REAL,margin REAL,opened REAL,PRIMARY KEY(venue,symbol));
    CREATE TABLE IF NOT EXISTS shared_results(ts REAL,pnl REAL);
    """)
def reserve(db,venue,symbol,notional,margin):
    if not all(math.isfinite(x) for x in (notional,margin)) or not 0<margin<=notional: return False
    with db:
        db.execute("BEGIN IMMEDIATE")
        equity,peak,halted=db.execute("SELECT equity,peak,halted FROM shared_account WHERE id=1").fetchone()
        gross,locked=db.execute("SELECT COALESCE(SUM(notional),0),COALESCE(SUM(margin),0) FROM shared_positions").fetchone()
        loss=db.execute("SELECT COALESCE(SUM(-pnl),0) FROM shared_results WHERE ts>=? AND pnl<0",(time.time()-86400,)).fetchone()[0]
        if halted or equity<=950 or equity<=peak*.95 or loss>=equity*.03: return False
        if notional>min(100,equity*.1) or gross+notional>equity*.3 or locked+margin>equity: return False
        if db.execute("SELECT 1 FROM shared_positions WHERE symbol=?",(symbol,)).fetchone(): return False
        db.execute("INSERT INTO shared_positions VALUES(?,?,?,?,?)",(venue,symbol,notional,margin,time.time()))
        return True
def settle(db,venue,symbol,pnl):
    if not math.isfinite(pnl): raise ValueError("Invalid PnL")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("DELETE FROM shared_positions WHERE venue=? AND symbol=?",(venue,symbol)).rowcount: return False
        db.execute("INSERT INTO shared_results VALUES(?,?)",(time.time(),pnl))
        db.execute("UPDATE shared_account SET equity=equity+? WHERE id=1",(pnl,))
        db.execute("UPDATE shared_account SET peak=MAX(peak,equity),halted=CASE WHEN equity<=950 OR equity<=peak*.95 THEN 1 ELSE halted END WHERE id=1")
        return True
