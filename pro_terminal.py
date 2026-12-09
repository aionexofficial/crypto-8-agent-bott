import streamlit as st
import requests
import pandas as pd
import time
import threading
import json
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from v4.bitget_feed import request as bitget_request

def get(path,params):
    if path=="tickers":
        result=[]
        for x in bitget_request("tickers"):
            try:
                symbol=x["symbol"]
                if not symbol.endswith("USDT"): continue
                last=float(x["lastPr"])
                change=float(x["change24h"])
                if last<=0 or change<=-1: continue
                result.append({"instId":symbol[:-4]+"-USDT-SWAP","last":last,"open24h":last/(1+change),"volCcy24h":float(x["baseVolume"]),"ts":x["ts"]})
            except (KeyError,ValueError,TypeError): continue
        return result
    if path=="candles":
        return sorted(bitget_request("candles",symbol="BTCUSDT",granularity="1m",limit=100),key=lambda x:int(x[0]),reverse=True)
    if path=="books":
        b=bitget_request("merge-depth",symbol="BTCUSDT",limit=20)
        return [b]
    if path=="trades":
        return [{"ts":x["ts"],"side":x["side"],"px":x["price"],"sz":x["size"]} for x in bitget_request("fills",symbol="BTCUSDT",limit=50)]
    raise ValueError("Unsupported market endpoint")

@st.cache_resource
def liquidation_feed():
    import websocket
    lock=threading.Lock()
    events=deque(maxlen=500)
    status={"connected":False}
    def worker():
        while True:
            try:
                def opened(ws):
                    ws.send(json.dumps({"op":"subscribe","args":["allLiquidation.BTCUSDT","allLiquidation.ETHUSDT","allLiquidation.SOLUSDT"]}))
                def message(ws,raw):
                    msg=json.loads(raw)
                    with lock:
                        if msg.get("op")=="subscribe": status["connected"]=msg.get("success") is True
                        if msg.get("topic","").startswith("allLiquidation."):
                            for x in msg.get("data",[]):
                                events.append({"UTC":pd.to_datetime(int(x["T"]),unit="ms",utc=True),"Coin":x["s"],"Pozisyon yönü":x["S"],"Miktar":float(x["v"]),"İflas fiyatı":float(x["p"])})
                websocket.WebSocketApp("wss://stream.bybit.com/v5/public/linear",on_open=opened,on_message=message).run_forever(ping_interval=20,ping_timeout=10)
            except Exception: pass
            finally:
                with lock: status["connected"]=False
            time.sleep(15)
    threading.Thread(target=worker,daemon=True,name="public-liquidations").start()
    return lock,events,status

@st.cache_data(ttl=3,show_spinner=False)
def snapshot():
    jobs=[("tickers",{"instType":"SWAP"}),("books",{"instId":"BTC-USDT-SWAP","sz":"20"}),("trades",{"instId":"BTC-USDT-SWAP","limit":"50"}),("candles",{"instId":"BTC-USDT-SWAP","bar":"1m","limit":"100"})]
    def run(job):
        try: return get(*job)
        except Exception as e: return {"error":type(e).__name__+": "+str(e)[:160]}
    with ThreadPoolExecutor(max_workers=4) as pool: return list(pool.map(run,jobs))

@st.fragment(run_every=3)
def terminal():
    st.markdown("### AIONEX / LIVE COMMAND")
    page=st.radio("Terminal bölümü",["Radar","Piyasa","Grafikler","Emir akışı","Likidasyon","Ajanlar","Borsalar","3D Likidite","Korelasyon"],horizontal=True,key="terminal_navigation",label_visibility="collapsed")
    quality=st.selectbox("3D grafik kalitesi",["Ultra HD","Dengeli","Mobil hafif"],key="aionex_3d_quality")
    height={"Ultra HD":680,"Dengeli":480,"Mobil hafif":360}[quality]
    ratio={"Ultra HD":2,"Dengeli":1.5,"Mobil hafif":1}[quality]
    config={"responsive":True,"displaylogo":False,"displayModeBar":True,"plotGlPixelRatio":ratio,"toImageButtonOptions":{"format":"png","filename":"AIONEX-live-3D","width":1920,"height":1080,"scale":2}}
    data=snapshot()
    for name,value in zip(("Fiyat","Emir defteri","İşlem akışı","Mum"),data):
        if isinstance(value,dict) and "error" in value: st.warning(name+": "+value["error"])
    ticks,books,trades,candles=[v if isinstance(v,list) else [] for v in data]
    now=time.time()*1000
    ticks=[t for t in ticks if t["instId"].endswith("-USDT-SWAP") and abs(now-int(t["ts"]))<60000 and float(t["open24h"])>0]
    st.caption("Bitget USDⓈ perpetual | 3 sn yenileme hedefi | "+time.strftime("%H:%M:%S UTC",time.gmtime()))
    if not ticks: st.warning("Güncel fiyat akışı yok")
    cols=st.columns(3)
    for col,coin in zip(cols,["BTC","ETH","SOL"]):
        t=next((x for x in ticks if x["instId"]==coin+"-USDT-SWAP"),None)
        if t: col.metric(coin,t["last"],f'{(float(t["last"])/float(t["open24h"])-1)*100:+.2f}%')
        else: col.metric(coin,"—")
    up=sum(float(t["last"])>float(t["open24h"]) for t in ticks)
    down=sum(float(t["last"])<float(t["open24h"]) for t in ticks)
    recent=[t for t in trades if abs(now-int(t["ts"]))<60000]
    liq_status="Bağlantı bekleniyor"
    if page=="Ajanlar":
        try:
            lock,events,status=liquidation_feed()
            with lock: liq_status="Abonelik açık" if status["connected"] else "Bağlantı bekleniyor"
        except Exception: pass
    if page=="Grafikler":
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
                    st.caption(label+" • baz coin")
                    st.dataframe(pd.DataFrame([{"Fiyat":float(x[0]),"Miktar":float(x[1])} for x in b[side][:10]]),hide_index=True)
            else: st.caption("Güncel emir defteri yok")

    if page=="Piyasa":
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

    if page=="Emir akışı":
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
            st.dataframe([{"UTC":pd.to_datetime(int(t["ts"]),unit="ms",utc=True),"Yön":t["side"],"Fiyat":t["px"],"Baz coin":t["sz"]} for t in recent],hide_index=True)
        else: st.caption("Güncel işlem akışı yok")


    if page=="Radar":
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
        st.markdown("**3D Neural Market Radar**")
        if ticks:
            try:
                import plotly.graph_objects as go
                import math
                points=[]
                for t in ticks:
                    p=float(t["last"]); o=float(t["open24h"])
                    v=float(t.get("volCcy24h") or 0)*p
                    if p>0 and o>0 and v>0 and all(map(math.isfinite,(p,o,v))):
                        points.append((t["instId"].split("-")[0],100*(p/o-1),math.log10(v),p))
                points=sorted(points,key=lambda x:x[2],reverse=True)[:100]
                if points:
                    names,x,y,prices=map(list,zip(*points))
                    z=[math.log10(p) for p in prices]
                    fig=go.Figure(go.Scatter3d(x=x,y=y,z=z,mode="markers+text",text=names,textposition="top center",textfont=dict(size=12,color="#e2f5ef"),marker=dict(size=[4+min(12,abs(p)) for p in x],color=x,colorscale=[[0,"#ff365c"],[.5,"#526575"],[1,"#32ffab"]],cmid=0,opacity=.85),customdata=prices,hovertemplate="%{text}<br>24h: %{x:.2f}%<br>Fiyat: %{customdata}<extra></extra>"))
                    fig.update_layout(template="plotly_dark",paper_bgcolor="#080e18",height=height,margin=dict(l=0,r=0,t=0,b=0),uirevision="aionex-radar",scene=dict(bgcolor="#080e18",xaxis_title="24s değişim %",yaxis_title="log10 yaklaşık USDT hacmi",zaxis_title="log10 fiyat",camera=dict(eye=dict(x=1.5,y=1.5,z=.9))))
                    st.plotly_chart(fig,use_container_width=True,key="neural_3d",config=config)
                    st.caption("Bitget • en yüksek yaklaşık hacimli 100 piyasa • 3 sn yenileme hedefi • noktalar gerçek piyasa ölçümleridir, korelasyon ağı değildir.")
            except Exception as e:
                st.caption("3D radar kullanılamıyor: "+type(e).__name__)
        else: st.caption("3D radar için güncel piyasa verisi bekleniyor.")
        st.markdown("**3D canlı piyasa küresi**")
        if ticks:
            import math
            import plotly.graph_objects as go
            ordered=sorted(ticks,key=lambda t:t["instId"])
            n=len(ordered)
            xyz=[]; colors=[]; sizes=[]; labels=[]
            for i,t in enumerate(ordered):
                change=100*(float(t["last"])/float(t["open24h"])-1)
                z=1-2*(i+.5)/n
                theta=i*math.pi*(3-math.sqrt(5))
                radius=1+min(.3,abs(change)/100)
                xy=math.sqrt(max(0,1-z*z))
                xyz.append((radius*xy*math.cos(theta),radius*xy*math.sin(theta),radius*z))
                colors.append(change)
                sizes.append(5+min(10,abs(change)))
                labels.append(f'{t["instId"]} | {change:+.2f}% | {t["last"]}')
            x,y,z=zip(*xyz)
            fig=go.Figure(go.Scatter3d(x=x,y=y,z=z,mode="markers",text=labels,hovertemplate="%{text}<extra></extra>",marker=dict(size=sizes,color=colors,colorscale=[[0,"#ff315b"],[.5,"#8395aa"],[1,"#00efab"]],cmid=0,opacity=.9)))
            fig.update_layout(template="plotly_dark",height=height,paper_bgcolor="#080e18",margin=dict(l=0,r=0,t=0,b=0),uirevision="market-sphere",scene=dict(xaxis=dict(visible=False),yaxis=dict(visible=False),zaxis=dict(visible=False),aspectmode="cube",bgcolor="#080e18"))
            st.plotly_chart(fig,use_container_width=True,key="live_sphere",config=config)
            st.caption(f"{n} güncel piyasa • renk: 24s değişim • küre konumu görsel yerleşimdir, korelasyon değildir.")

    if page=="Korelasyon":
        import math
        import plotly.graph_objects as go
        catalog=tuple(t["instId"].replace("-USDT-SWAP","USDT") for t in sorted(ticks,key=lambda t:float(t["volCcy24h"])*float(t["last"]),reverse=True))
        groups=max(1,(len(catalog)+23)//24)
        group=st.selectbox("Coin grubu",list(range(groups)),format_func=lambda n:f"{n*24+1}–{min((n+1)*24,len(catalog))} / {len(catalog)}",key="corr_group")
        selected=st.multiselect("Tüm coinlerden seç",catalog,key="corr_coins",max_selections=24)
        symbols=tuple(selected) if selected else catalog[group*24:(group+1)*24]
        nodes,edges=correlation_snapshot(symbols)
        pos={s:(math.cos(i*2.39996)*math.sqrt(1-z*z),math.sin(i*2.39996)*math.sqrt(1-z*z),z) for i,s in enumerate(nodes) for z in [1-2*(i+.5)/len(nodes)]}
        fig=go.Figure()
        for a,b,c in edges:
            x,y,z=zip(pos[a],pos[b])
            fig.add_trace(go.Scatter3d(x=x,y=y,z=z,mode="lines",line=dict(color="#22cc99" if c>0 else "#ff4569",width=2+abs(c)*4),text=[f"{a} / {b}: {c:.2f}"]*2,hoverinfo="text",showlegend=False))
        if nodes:
            x,y,z=zip(*(pos[s] for s in nodes))
            fig.add_trace(go.Scatter3d(x=x,y=y,z=z,mode="markers+text",text=nodes,marker=dict(size=7,color="#80bfff"),showlegend=False))
            fig.update_layout(template="plotly_dark",height=height,uirevision="correlation",margin=dict(l=0,r=0,t=0,b=0))
            st.plotly_chart(fig,use_container_width=True,config=config,key="correlation_network")
        else: st.warning("Yeterli güncel mum verisi yok.")
        st.caption("Son 60 eşleşen kapanmış 5 dk mumun getiri korelasyonu • yeşil pozitif, kırmızı negatif • mutlak korelasyon ≥ 0.70 • 60 sn önbellek • konumlar görsel yerleşimdir.")
    if page=="3D Likidite":
        import plotly.graph_objects as go
        import math
        st.markdown("**Canlı 3D emir derinliği ağı • Bitget**")
        catalog=tuple(t["instId"].replace("-USDT-SWAP","USDT") for t in sorted(ticks,key=lambda t:float(t["volCcy24h"])*float(t["last"]),reverse=True))
        groups=max(1,(len(catalog)+23)//24)
        group=st.selectbox("Coin grubu",list(range(groups)),format_func=lambda n:f"{n*24+1}–{min((n+1)*24,len(catalog))} / {len(catalog)}",key="depth_group")
        selected=st.multiselect("Tüm coinlerden seç",catalog,key="depth_coins",max_selections=24)
        symbols=tuple(selected) if selected else catalog[group*24:(group+1)*24]
        rows=liquidity_snapshot(symbols)
        fig=go.Figure()
        for side,color in (("bids","#24e5a0"),("asks","#ff486b")):
            x=[];y=[];z=[];labels=[]
            for i,(symbol,book) in enumerate(rows):
                if not book or abs(time.time()*1000-int(book["ts"]))>15000: continue
                try:
                    mid=(float(book["bids"][0][0])+float(book["asks"][0][0]))/2
                    for p,q,*_ in book[side]:
                        p,q=float(p),float(q)
                        if not all(map(math.isfinite,(p,q))) or p<=0 or q<=0: continue
                        x.append(i);y.append(10000*(p/mid-1));z.append(math.log10(1+p*q));labels.append(f"{symbol} | {p:g} | {p*q:,.0f} USDT")
                except (KeyError,ValueError,IndexError,ZeroDivisionError): continue
            fig.add_trace(go.Scatter3d(x=x,y=y,z=z,mode="markers",name="Alış" if side=="bids" else "Satış",text=labels,hovertemplate="%{text}<extra></extra>",marker=dict(color=color,size=[3+min(9,v) for v in z],opacity=.85)))
        fig.update_layout(template="plotly_dark",height=height,uirevision="live-depth",margin=dict(l=0,r=0,t=0,b=0),scene=dict(xaxis=dict(title="Coin",tickvals=list(range(len(rows))),ticktext=[s for s,_ in rows]),yaxis_title="Orta fiyata uzaklık (bps)",zaxis_title="log10(1 + USDT emir tutarı)"))
        if any(len(t.x) for t in fig.data): st.plotly_chart(fig,use_container_width=True,config=config,key="live_depth_3d")
        else: st.warning("Güncel emir derinliği alınamadı.")
        st.caption("Tüm güncel piyasalar seçilebilir • grup başına en fazla 24 coin • WebSocket 15 seviye / REST 20 seviye • 3 saniye ekran yenileme hedefi • 15 saniyeden eski veri gösterilmez. Bekleyen emirler gerçekleşmiş işlem veya likidasyon değildir.")

    if page=="Likidasyon":
        st.markdown("**Likidasyon akışı • Bybit**")
        liq_status="Bağlantı bekleniyor"
        try:
            lock,events,status=liquidation_feed()
            with lock:
                liquidations=list(events)
                liq_status="Abonelik açık" if status["connected"] else "Bağlantı bekleniyor"
            st.caption(liq_status+" • BTC / ETH / SOL • WebSocket")
            if liquidations:
                liq=pd.DataFrame(liquidations)
                liq=liq[liq["UTC"]>=pd.Timestamp.now(tz="UTC")-pd.Timedelta(minutes=5)].copy()
                if not liq.empty:
                    liq["Tahmini USDT"]=liq["Miktar"]*liq["İflas fiyatı"]
                    st.metric("Son 5 dk alınan likidasyon olayları",len(liq))
                    st.bar_chart(liq.groupby(["Coin","Pozisyon yönü"])["Tahmini USDT"].sum().unstack(fill_value=0))
                    st.caption("İflas fiyatı üzerinden yaklaşık tutar; tüm borsanın toplamı değildir.")
                st.dataframe(pd.DataFrame(liquidations[-30:][::-1]),hide_index=True)
            else: st.caption("Henüz likidasyon olayı alınmadı.")
        except ImportError: st.caption("WebSocket bağımlılığı kurulmadı.")

    if page=="Ajanlar":
        st.markdown("**8 ajan • canlı analiz durumu**")
        fresh_book=bool(books and abs(now-int(books[0]["ts"]))<60000)
        fresh_candles=bool(candles and abs(now-int(candles[0][0]))<120000)
        agents=[
            ("01 Piyasa tarayıcı",f"{len(ticks)} güncel piyasa" if ticks else "Veri bekliyor"),
            ("02 Momentum",f"{up} yükselen / {down} düşen" if ticks else "Veri bekliyor"),
            ("03 Trend","Mum verisi hazır" if fresh_candles else "Veri bekliyor"),
            ("04 Emir defteri","Derinlik verisi hazır" if fresh_book else "Veri bekliyor"),
            ("05 İşlem akışı",f"{len(recent)} güncel işlem"),
            ("06 Likidasyon",liq_status),
            ("07 Risk kontrolü","İşlem motorundan telemetri bekleniyor"),
            ("08 Portföy / emir motoru","İşlem motorundan telemetri bekleniyor"),
        ]
        st.dataframe(pd.DataFrame(agents,columns=["Modül","Son gözlem"]),hide_index=True)
        st.caption("Analiz modülleri; bağımsız AI ajanları veya emir yürütme durumu değildir.")


    if page=="Borsalar":
        results=multi_snapshot()
        st.dataframe([{"Borsa":v["venue"],"Piyasa":v["markets"],"Alınan":len(v["rows"]),"Güncel":sum(x["fresh"] for x in v["rows"]),"Durum":v["error"] or "Yanıt alındı"} for v in results],hide_index=True)
        rows=[x for v in results for x in v["rows"]]
        if rows:
            st.dataframe(pd.DataFrame(rows),hide_index=True)
        st.caption("Zaman damgası olmayan fiyatlar güncel olarak doğrulanmaz. Bu ekran emir açmaz.")

@st.cache_data(ttl=30,show_spinner=False)
def multi_snapshot():
    from v4.multi_market import scan
    return scan()

@st.cache_data(ttl=3,show_spinner=False)
def liquidity_snapshot(symbols):
    from v4.depth_ws import snapshots
    live=snapshots(symbols)
    def fetch(symbol):
        if symbol in live: return symbol,live[symbol]
        try: return symbol,bitget_request("merge-depth",symbol=symbol,limit="20")
        except Exception: return symbol,None
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(fetch,symbols))

@st.cache_data(ttl=60,show_spinner=False)
def correlation_snapshot(symbols):
    from v4.correlation_network import network
    return network(symbols)
