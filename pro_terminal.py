import streamlit as st
import requests
import pandas as pd
import time
from concurrent.futures import ThreadPoolExecutor

def get(path,params):
    r=requests.get("https://www.okx.com/api/v5/market/"+path,params=params,timeout=5)
    r.raise_for_status()
    j=r.json()
    if j.get("code")!="0": raise ValueError("Exchange response")
    return j["data"]

@st.cache_data(ttl=10,show_spinner=False)
def snapshot():
    jobs=[("tickers",{"instType":"SWAP"}),("books",{"instId":"BTC-USDT-SWAP","sz":"20"}),("trades",{"instId":"BTC-USDT-SWAP","limit":"50"}),("candles",{"instId":"BTC-USDT-SWAP","bar":"1m","limit":"100"})]
    def run(job):
        try: return get(*job)
        except Exception: return []
    with ThreadPoolExecutor(max_workers=4) as pool: return list(pool.map(run,jobs))

@st.fragment(run_every=10)
def terminal():
    ticks,books,trades,candles=snapshot()
    now=time.time()*1000
    ticks=[t for t in ticks if t["instId"].endswith("-USDT-SWAP") and abs(now-int(t["ts"]))<60000 and float(t["open24h"])>0]
    st.caption("OKX USDⓈ perpetual | 10 sn yenileme hedefi | "+time.strftime("%H:%M:%S UTC",time.gmtime()))
    if not ticks: st.warning("Güncel fiyat akışı yok")
    cols=st.columns(3)
    for col,coin in zip(cols,["BTC","ETH","SOL"]):
        t=next((x for x in ticks if x["instId"]==coin+"-USDT-SWAP"),None)
        if t: col.metric(coin,t["last"],f'{(float(t["last"])/float(t["open24h"])-1)*100:+.2f}%')
        else: col.metric(coin,"—")
    left,right=st.columns([2,1])
    with left:
        st.markdown("**BTC • 1M / Fiyat akışı**")
        if candles and abs(now-int(candles[0][0]))<120000:
            df=pd.DataFrame([{"UTC":pd.to_datetime(int(c[0]),unit="ms",utc=True),"Fiyat":float(c[4]),"Hacim":float(c[5])} for c in reversed(candles)])
            st.line_chart(df,x="UTC",y="Fiyat")
            st.bar_chart(df,x="UTC",y="Hacim")
        else: st.caption("Mum verisi yok")
    with right:
        st.markdown("**Emir defteri • BTC**")
        if books and abs(now-int(books[0]["ts"]))<60000:
            b=books[0]
            for side,label in [("asks","Satış"),("bids","Alış")]:
                st.caption(label+" • kontrat")
                st.dataframe(pd.DataFrame([{"Fiyat":float(x[0]),"Miktar":float(x[1])} for x in b[side][:10]]),hide_index=True)
        else: st.caption("Güncel emir defteri yok")
    st.markdown("**Piyasa ısı haritası • 24 saat**")
    if ticks:
        rows=sorted(ticks,key=lambda t:float(t.get("volCcy24h") or 0)*float(t["last"]),reverse=True)[:48]
        import html
        cells=[]
        for t in rows:
            pct=(float(t["last"])/float(t["open24h"])-1)*100
            color="#145b48" if pct>=0 else "#782b40"
            cells.append(f'<div style="background:{color};padding:8px;border-radius:3px;text-align:center">{html.escape(t["instId"].split("-")[0])}<br>{pct:+.2f}%</div>')
        st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(65px,1fr));gap:4px">'+''.join(cells)+'</div>',unsafe_allow_html=True)
    st.markdown("**Trade tape • Borsada gerçekleşen işlemler**")
    recent=[t for t in trades if abs(now-int(t["ts"]))<60000]
    if recent: st.dataframe([{"UTC":pd.to_datetime(int(t["ts"]),unit="ms",utc=True),"Yön":t["side"],"Fiyat":t["px"],"Kontrat":t["sz"]} for t in recent],hide_index=True)
    else: st.caption("Güncel işlem akışı yok")
