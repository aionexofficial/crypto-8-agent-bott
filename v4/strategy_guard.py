def assess_strategy(db,strategy,now):
    rows=db.execute("SELECT ts,pnl FROM strategy_results WHERE strategy=? AND ts>=? ORDER BY ts DESC,rowid DESC LIMIT 50",(strategy,now-30*86400)).fetchall()
    n=len(rows)
    net=sum(p for _,p in rows)
    factor=1.
    if n>=20 and net<0:
        factor=.5
        if n>=30 and sum(p>0 for _,p in rows)/n<.35:
            factor=0. if now-rows[0][0]<86400 else .25
    return {"factor":factor,"samples":n,"net":net}
