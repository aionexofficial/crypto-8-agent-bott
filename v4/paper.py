"""Persistent paper ledger. All prices are externally supplied observations."""
import sqlite3
import math
from datetime import datetime, timezone
from .risk import evaluate

class Paper:
    def __init__(self, path="paper_v4.sqlite"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS account(id INTEGER PRIMARY KEY, cash REAL, halted INTEGER);
        INSERT OR IGNORE INTO account VALUES(1,1000,0);
        CREATE TABLE IF NOT EXISTS positions(token TEXT PRIMARY KEY, qty REAL, cost REAL, entry REAL, peak REAL, stage INTEGER);
        CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, ts TEXT, token TEXT, side TEXT, cash REAL, pnl REAL);
        """)
    def halt(self, enabled=True):
        with self.db:
            self.db.execute("UPDATE account SET halted=? WHERE id=1",(int(enabled),))
    def enter(self, token, snapshot, price):
        if not math.isfinite(price) or price <= 0:
            return False
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            cash, halted = self.db.execute("SELECT cash,halted FROM account").fetchone()
            exposure = self.db.execute("SELECT COALESCE(SUM(cost),0) FROM positions").fetchone()[0]
            day = datetime.now(timezone.utc).date().isoformat()
            loss = self.db.execute("SELECT COALESCE(SUM(-pnl),0) FROM trades WHERE ts LIKE ? AND pnl<0",(day+"%",)).fetchone()[0]
            ok, size, _ = evaluate(snapshot,cash+exposure,loss,exposure)
            if halted or not ok or size > cash or self.db.execute("SELECT 1 FROM positions WHERE token=?",(token,)).fetchone():
                return False
            fill = price*(1+snapshot.slippage)
            qty = size*.99/fill
            self.db.execute("INSERT INTO positions VALUES(?,?,?,?,?,0)",(token,qty,size,fill,fill))
            self.db.execute("UPDATE account SET cash=cash-? WHERE id=1",(size,))
            self.db.execute("INSERT INTO trades(ts,token,side,cash,pnl) VALUES(?,?,?,?,?)",(datetime.now(timezone.utc).isoformat(),token,"BUY",-size,0))
            return True
    def mark(self, token, price, *, executable, danger=False, slippage=.02):
        if not math.isfinite(price) or price<0 or not math.isfinite(slippage) or not 0<=slippage<=1:
            return "invalid quote"
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            p=self.db.execute("SELECT qty,cost,entry,peak,stage FROM positions WHERE token=?",(token,)).fetchone()
            if not p: return "no position"
            qty,cost,entry,peak,stage=p
            peak=max(peak,price)
            self.db.execute("UPDATE positions SET peak=? WHERE token=?",(peak,token))
            if not executable:
                self.db.execute("UPDATE account SET halted=1 WHERE id=1")
                return "exit unavailable; entries halted"
            gain=price/entry-1
            targets=(.30,1.,2.,4.)
            stop=price<=entry*.85 or (peak>=entry*1.3 and price<=peak*.8)
            fraction=1. if danger or stop else (.25 if stage<3 else 1.) if stage<4 and gain>=targets[stage] else 0.
            if not fraction: return "hold"
            proceeds=qty*fraction*price*(1-slippage)*.99
            pnl=proceeds-cost*fraction
            self.db.execute("UPDATE account SET cash=cash+? WHERE id=1",(proceeds,))
            self.db.execute("INSERT INTO trades(ts,token,side,cash,pnl) VALUES(?,?,?,?,?)",(datetime.now(timezone.utc).isoformat(),token,"SELL",proceeds,pnl))
            if fraction==1: self.db.execute("DELETE FROM positions WHERE token=?",(token,))
            else: self.db.execute("UPDATE positions SET qty=?,cost=?,stage=? WHERE token=?",(qty*(1-fraction),cost*(1-fraction),stage+1,token))
            return "paper exit"
