import sqlite3,time,os
from pathlib import Path

def backup(db, directory, keep=24):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    target=directory/f"paper-{time.time_ns()}.sqlite"
    temp=target.with_suffix(".tmp")
    try:
        with sqlite3.connect(temp) as dest:
            db.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise RuntimeError("Backup integrity check failed")
        os.replace(temp,target)
        for old in sorted(directory.glob("paper-*.sqlite"))[:-keep]:
            old.unlink()
    finally:
        if temp.exists(): temp.unlink()
    return target
