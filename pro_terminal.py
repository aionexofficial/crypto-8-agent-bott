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
    st.markdown("**Market intelligence • BTC**")
    if books and abs(now-int(books[0]["ts"]))<60000:
        b=books[0]
        bid=sum(float(x[1]) for x in b["bids"])
        ask=sum(float(x[1]) for x in b["asks"])
        if bid+ask>0 and b["bids"] and b["asks"]:
            best_bid=float(b["bids"][0][0]); best_ask=float(b["asks"][0][0])
            c1,c2=st.columns(2)
            c1.metric("Order flow imbalance (depth)",f"{100*(bid-ask)/(bid+ask):+.2f}%")
            if best_bid+best_ask>0: c2.metric("Spread",f"{20000*(best_ask-best_bid)/(best_ask+best_bid):.2f} bps")
            st.progress(bid/(bid+ask),text="Alış derinliği / toplam derinlik")
            st.caption("İlk 20 seviye • bekleyen emirler, gerçekleşmiş işlem değildir")
    if ticks:
        changes=[(t["instId"].split("-")[0],100*(float(t["last"])/float(t["open24h"])-1)) for t in ticks]
        up=sum(p>0 for _,p in changes); down=sum(p<0 for _,p in changes)
        c1,c2=st.columns(2)
        c1.metric("Yükselen",up); c2.metric("Düşen",down)
        st.progress(up/len(changes),text="Yükselen piyasa oranı")
        with st.expander("Momentum sıralaması"):
            st.dataframe(pd.DataFrame(sorted(changes,key=lambda x:abs(x[1]),reverse=True)[:30],columns=["Coin","24s %"]),hide_index=True)
    st.markdown("**Trade tape • Borsada gerçekleşen işlemler**")
    recent=[t for t in trades if abs(now-int(t["ts"]))<60000]
    if recent:
        buys=sum(float(t["sz"]) for t in recent if t["side"]=="buy")
        sells=sum(float(t["sz"]) for t in recent if t["side"]=="sell")
        if buys+sells>0: st.progress(buys/(buys+sells),text="Son alınan işlemlerde alış hacmi oranı")
        st.dataframe([{"UTC":pd.to_datetime(int(t["ts"]),unit="ms",utc=True),"Yön":t["side"],"Fiyat":t["px"],"Kontrat":t["sz"]} for t in recent],hide_index=True)
    else: st.caption("Güncel işlem akışı yok")

    st.markdown("**Fırsat radarı • momentum ve likidite**")
    if ticks:
        import altair as alt
        import math
        radar=[]
        for t in ticks:
            try:
                p=float(t["last"]); o=float(t["open24h"]); v=float(t.get("volCcy24h") or 0)*p
                change=100*(p/o-1)
                if p>0 and v>0 and math.isfinite(change) and math.isfinite(v):
                    radar.append({"Coin":t["instId"].split("-")[0],"Momentum":change,"Hacim":v,"Puan":min(100,abs(change)*3+math.log10(max(v,1))*5)})
            except (ValueError,TypeError,KeyError,ZeroDivisionError): continue
        if radar:
            df=pd.DataFrame(radar).sort_values("Puan",ascending=False).head(80)
            st.altair_chart(alt.Chart(df).mark_circle(opacity=.75).encode(x="Momentum:Q",y=alt.Y("Hacim:Q",scale=alt.Scale(type="log")),size="Puan:Q",color=alt.condition("datum.Momentum >= 0",alt.value("#52d6a0"),alt.value("#ef6464")),tooltip=["Coin","Momentum","Hacim","Puan"]).properties(height=260).interactive(),use_container_width=True)
            st.caption("Puan, mutlak 24 saatlik hareket ve yaklaşık USDT hacminden hesaplanır; işlem sinyali veya başarı olasılığı değildir.")
    st.markdown("**8 ajan • canlı analiz durumu**")
    fresh_book=bool(books and abs(now-int(books[0]["ts"]))<60000)
    fresh_candles=bool(candles and abs(now-int(candles[0][0]))<120000)
    agents=[
        ("01 Piyasa tarayıcı",f"{len(ticks)} güncel piyasa" if ticks else "Veri bekliyor"),
        ("02 Momentum",f"{up} yükselen / {down} düşen" if ticks else "Veri bekliyor"),
        ("03 Trend","Mum verisi hazır" if fresh_candles else "Veri bekliyor"),
        ("04 Emir defteri","Derinlik verisi hazır" if fresh_book else "Veri bekliyor"),
        ("05 İşlem akışı",f"{len(recent)} güncel işlem"),
        ("06 Likidasyon","Bağlantı henüz kurulmadı"),
        ("07 Risk kontrolü","İşlem motorundan telemetri bekleniyor"),
        ("08 Portföy / emir motoru","İşlem motorundan telemetri bekleniyor"),
    ]
    st.dataframe(pd.DataFrame(agents,columns=["Modül","Son gözlem"]),hide_index=True)
    st.caption("Analiz modülleri; bağımsız AI ajanları veya emir yürütme durumu değildir.")
