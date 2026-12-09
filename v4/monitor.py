import sqlite3, json, time, argparse
from datetime import datetime, timezone
from .discovery import discover, observe

def scan(db):
    db.execute("CREATE TABLE IF NOT EXISTS observations(ts TEXT, token TEXT, payload TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS errors(ts TEXT, message TEXT)")
    stamp=lambda: datetime.now(timezone.utc).isoformat()
    try:
        for token in discover()[:30]:
            try:
                row=observe(token)
                if row:
                    db.execute("INSERT INTO observations VALUES(?,?,?)",(stamp(),token,json.dumps(row)))
                    db.commit()
            except Exception as e:
                db.execute("INSERT INTO errors VALUES(?,?)",(stamp(),type(e).__name__))
                db.commit()
            time.sleep(.5)
    except Exception as e:
        db.execute("INSERT INTO errors VALUES(?,?)",(stamp(),type(e).__name__))
    db.commit()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--db",default="paper_v4.sqlite")
    parser.add_argument("--once",action="store_true")
    args=parser.parse_args()
    db=sqlite3.connect(args.db,timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    try:
        while True:
            scan(db)
            if args.once: break
            time.sleep(60)
    finally:
        db.close()

if __name__=="__main__":
    main()
