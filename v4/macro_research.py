"""Institutional research registry. No trading permissions or automatic report claims."""
import sqlite3, time, math
from urllib.parse import urlparse
SOURCES={
 "ubs":"ubs.com","morgan_stanley":"morganstanley.com",
 "jpm_asia":"am.jpmorgan.com","jpm_wealth":"jpmorgan.com",
 "hsbc":"hsbc.com.my","invesco":"invesco.com",
 "jpm_global":"jpmorganfunds.com","goldman_sachs":"goldmansachs.com"
}
def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS macro_reports(
      source TEXT,url TEXT,published REAL,observed REAL,summary TEXT,
      risk TEXT,PRIMARY KEY(source,url,published))""")
def register(db,source,url,published,summary,risk="unknown"):
    host=urlparse(url).hostname or ""
    domain=SOURCES[source]
    if urlparse(url).scheme!="https" or not (host==domain or host.endswith("."+domain)):
        raise ValueError("Unverified source domain")
    now=time.time()
    if not math.isfinite(published) or not 0<published<=now or not summary.strip() or risk not in ("low","medium","high","unknown"):
        raise ValueError("Invalid report")
    init(db)
    with db:
        db.execute("INSERT OR IGNORE INTO macro_reports VALUES(?,?,?,?,?,?)",(source,url,published,now,summary,risk))
def context(db,asof=None):
    asof=time.time() if asof is None else asof
    rows=db.execute("SELECT source,url,published,summary,risk FROM macro_reports WHERE published<=? AND observed<=? AND published>=? ORDER BY published DESC",(asof,asof,asof-90*86400)).fetchall()
    latest={}
    for source,url,published,summary,risk in rows:
        latest.setdefault(source,{"url":url,"published":published,"summary":summary,"risk":risk})
    return {"mode":"research_only","coverage":len(latest),"expected":len(SOURCES),"missing":sorted(set(SOURCES)-set(latest)),"reports":latest}
