import json,time,sqlite3
from pathlib import Path
from urllib.request import urlopen
import streamlit as st
import streamlit.components.v1 as components
from v4.multi_paper import init
from v4 import macro_research
DATA=Path.home()/".aionex-cloud"
DATA.mkdir(mode=0o700,exist_ok=True)
DB=DATA/"research.sqlite"
def get(path):
    with urlopen("https://api.bitget.com/api/v2/mix/market/"+path,timeout=6) as f:
        return json.load(f)["data"]
@st.cache_data(ttl=15,show_spinner=False)
def quotes():
    out={"markets":[],"updated":0,"error":"Bitget unavailable"}
    try:
        rows=get("tickers?productType=USDT-FUTURES")
        out.update(markets=sorted([dict(symbol=x["symbol"],price=float(x["lastPr"]),change=float(x.get("change24h",0))*100,volume=float(x.get("quoteVolume",0))) for x in rows],key=lambda x:-x["volume"]),updated=time.time(),error="")
    except Exception:pass
    try:
        out["candles"]=sorted([dict(time=int(x[0])//1000,open=float(x[1]),high=float(x[2]),low=float(x[3]),close=float(x[4])) for x in get("candles?symbol=BTCUSDT&productType=USDT-FUTURES&granularity=5m&limit=100")],key=lambda x:x["time"])
    except Exception:pass
    try:
        out.update(book=get("merge-depth?symbol=BTCUSDT&productType=USDT-FUTURES&limit=20"),book_received=time.time())
    except Exception:pass
    return out
@st.fragment(run_every=20)
def terminal():
    out=quotes()
    with sqlite3.connect(DB) as db:
        init(db)
        db.row_factory=sqlite3.Row
        for key,query in {"account":"SELECT * FROM shared_account","positions":"SELECT * FROM multi_positions","trades":"SELECT * FROM multi_trades ORDER BY ts DESC LIMIT 30","agents":"SELECT * FROM multi_decisions ORDER BY ts DESC LIMIT 20"}.items():
            out[key]=[dict(x) for x in db.execute(query)]
    html=Path(__file__).with_name("web_terminal.html").read_text(encoding="utf-8")
    payload=json.dumps(out,allow_nan=False).replace("<","\\u003c")
    html=html.replace("<header>","<script>window.AIONEX_EMBED=true;</script><header>",1)
    html=html.replace("</script></html>","render("+payload+");</script></html>")
    st.caption("Bulut görünümü • 20 sn yenileme • ayrı sanal hesap; bu panel işlem motoru başlatmaz.")
    components.html(html,height=1500,scrolling=True)
