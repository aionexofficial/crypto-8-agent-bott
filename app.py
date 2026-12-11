import os
import time
import json
import streamlit as st
os.environ.setdefault("PAPER_DB","/tmp/crypto-paper-v3.sqlite3")
import storage as db
import market_engine as m
import solana_agents as agents
from reports import report
import hmac
from datetime import datetime, timezone
from telegram_alerts import notify
st.set_page_config(page_title="AIONEX Trading Terminal",page_icon="📈",layout="wide")
st.markdown("""<style>
.stApp {background:#0b1220;color:#e5edf7}
[data-testid="stMetric"] {background:#142033;border:1px solid #293b53;border-radius:14px;padding:14px}
[data-testid="stMetricValue"] {color:#58d6b1}
.stButton button {border-radius:10px;min-height:44px;width:100%}
.block-container {padding-top:2rem;padding-bottom:3rem}
@media(max-width:600px){.block-container{padding-left:1rem;padding-right:1rem}}
</style>""",unsafe_allow_html=True)
st.title("AIONEX")
st.caption("Trading Terminal • Sanal işlem")
st.caption("Ücretsiz Streamlit modu • yalnızca sanal işlemler")
from terminal_status import status_panel
status_panel()

# Public market overview uses independent exchange feeds; never substitutes execution prices.
import requests
@st.cache_data(ttl=45,show_spinner=False)
def headline_quotes():
    errors=[]
    for venue,url in [("OKX","https://www.okx.com/api/v5/market/tickers?instType=SWAP"),("Bybit","https://api.bybit.com/v5/market/tickers?category=linear")]:
        try:
            response=requests.get(url,timeout=6);response.raise_for_status();payload=response.json()
            if venue=="OKX":
                rows={x["instId"]: (float(x["last"]),float(x["open24h"])) for x in payload["data"] if x["instId"] in ["BTC-USDT-SWAP","ETH-USDT-SWAP","SOL-USDT-SWAP"] and abs(time.time()*1000-int(x["ts"]))<180000}
                result=[(c,*rows[c+"-USDT-SWAP"]) for c in ("BTC","ETH","SOL") if c+"-USDT-SWAP" in rows]
            else:
                if abs(time.time()*1000-int(payload["time"]))>180000: raise ValueError("Stale response")
                rows={x["symbol"]: (float(x["lastPrice"]),float(x["prevPrice24h"])) for x in payload["result"]["list"] if x["symbol"] in ["BTCUSDT","ETHUSDT","SOLUSDT"]}
                result=[(c,*rows[c+"USDT"]) for c in ("BTC","ETH","SOL") if c+"USDT" in rows]
            if len(result)==3 and all(p>0 and o>0 for _,p,o in result): return venue,result,errors
        except Exception as e: errors.append(venue+": "+type(e).__name__)
    return None,[],errors
@st.fragment(run_every=45)
def headline_panel():
    venue,rows,errors=headline_quotes()
    st.subheader("Piyasa")
    if rows:
        for coin,price,opening in rows:
            st.metric(coin,f"{price:,.2f} USDT",f"{(price/opening-1)*100:+.2f}%")
        st.caption(venue+" perpetual • 45 sn yenileme")
    else: st.caption("Piyasa verisi geçici olarak kullanılamıyor.")
    if errors:
        with st.expander("Bağlantı ayrıntıları"): st.write(errors)
from cloud_terminal import terminal
terminal()

st.subheader("Global borsa radarı")
try:
    import ccxt
    import math
    from concurrent.futures import ThreadPoolExecutor
    defaults=["binance","bybit","okx","bitget","gate","mexc","kucoin","kraken","coinbase","htx","bingx","hyperliquid"]
    with st.expander("Piyasa ayarları",expanded=False):
        venues=st.multiselect("Borsalar (aynı anda en fazla 12)",ccxt.exchanges,default=[x for x in defaults if x in ccxt.exchanges],max_selections=12)
        kind=st.radio("Piyasa türü",["Spot","USDT perpetual"],horizontal=True)
    @st.cache_data(ttl=900,show_spinner=False)
    def discover_coins(ids,kind):
        def one(eid):
            try:
                ex=getattr(ccxt,eid)({"enableRateLimit":True,"timeout":8000,"options":{"defaultType":"swap" if kind!="Spot" else "spot"}})
                markets=ex.load_markets()
                coins={m["base"] for m in markets.values() if m.get("base") and m.get("quote")=="USDT" and m.get("active") is not False and (m.get("spot") if kind=="Spot" else m.get("swap") and m.get("linear") and m.get("settle")=="USDT")}
                return eid,sorted(coins),None
            except Exception as e: return eid,[],type(e).__name__
        with ThreadPoolExecutor(max_workers=4) as pool: return list(pool.map(one,ids))
    catalog=discover_coins(tuple(venues),kind) if venues else []
    coins=sorted({c for _,items,_ in catalog for c in items})
    st.caption(f"{len(coins)} farklı coin • seçili borsalardaki aktif USDT piyasaları • liste 15 dakikada yenilenir")
    with st.expander("Borsa bazında coin listeleri"):
        for eid,items,error in catalog:
            st.write(eid, len(items), error or "")
            if items: st.text(", ".join(items))
    coin=st.selectbox("Tüm coinlerde ara",coins,index=coins.index("BTC") if "BTC" in coins else (0 if coins else None),key="global_coin")
    @st.cache_data(ttl=90,show_spinner=False)
    def global_quotes(ids,kind,coin):
        def one(eid):
            try:
                ex=getattr(ccxt,eid)({"enableRateLimit":True,"timeout":8000,"options":{"defaultType":"swap" if kind!="Spot" else "spot"}})
                markets=ex.load_markets()
                candidates=[m for m in markets.values() if m.get("base")==coin and m.get("quote")=="USDT" and m.get("active") is not False and (m.get("spot") if kind=="Spot" else m.get("swap") and m.get("linear") and m.get("settle")=="USDT")]
                if not candidates: return {"Borsa":eid,"Durum":"Uygun USDT piyasası yok"}
                t=ex.fetch_ticker(candidates[0]["symbol"])
                price=float(t["last"])
                if not math.isfinite(price) or price<=0: raise ValueError("Invalid price")
                ts=t.get("timestamp")
                status="Zaman damgası yok" if not ts else ("Eski veri" if abs(time.time()*1000-ts)>180000 else "Güncel")
                return {"Borsa":eid,"Piyasa":candidates[0]["symbol"],"Fiyat USDT":price,"24s %":t.get("percentage"),"Alış":t.get("bid"),"Satış":t.get("ask"),"Hacim USDT":t.get("quoteVolume"),"Durum":status,"Alınma UTC":datetime.now(timezone.utc).isoformat()}
            except Exception as e: return {"Borsa":eid,"Durum":type(e).__name__}
        with ThreadPoolExecutor(max_workers=4) as pool: return list(pool.map(one,ids))
    @st.fragment(run_every=90)
    def global_view():
        if venues and coin:
            rows=global_quotes(tuple(venues),kind,coin)
            st.dataframe(rows,hide_index=True)
            st.caption("90 saniye yenileme hedefi • yalnızca halka açık veri • borsa hataları ayrı gösterilir • gerçek emir yok")
    global_view()
except ImportError:
    st.warning("Çoklu borsa kütüphanesi henüz kurulmadı.")

st.warning("Tarama yalnızca aktif oturumda çalışır. Yerel SQLite dosyası sunucu yeniden kurulursa silinebilir. Bu panelin kontrolleri tüm ziyaretçiler için ortaktır; özel kullanım için Streamlit erişimini sınırlandırın.")
db.init()
# Community Cloud viewer identity; legacy fallback for older Streamlit releases.
try:
    owner=str(st.secrets.get("OWNER_EMAIL","")).strip().lower()
except Exception:
    owner=""
identity=""
for attr in ("user","experimental_user"):
    try:
        viewer=getattr(st,attr)
        identity=str(getattr(viewer,"email","") or "").strip().lower()
        if identity: break
    except Exception:
        pass
authorized=bool(owner and identity and hmac.compare_digest(owner,identity))
# Explicit opt-in for private, single-owner Community Cloud paper deployments.
# This relies on the hosting platform's access list, not on application identity.
try:
    private_paper=st.secrets.get("TRUST_PRIVATE_PAPER_APP",False) is True
except Exception:
    private_paper=False
if not identity and owner and private_paper:
    authorized=True
    st.caption("Özel uygulama erişimine güveniliyor • yalnızca sanal işlemler")
if not authorized:
    if not owner: st.error("OWNER_EMAIL ayarı okunamadı. Secrets kaydını kontrol edin.")
    elif not identity: st.warning("Streamlit oturum e-postası okunamadı. Özel uygulamayı davet edilen hesapla açın.")
    else: st.warning("Oturum hesabı OWNER_EMAIL ile eşleşmiyor.")
else:
    st.success("Yönetici erişimi doğrulandı.")
try:
    tg_token=st.secrets.get("TELEGRAM_BOT_TOKEN","")
    tg_chat=st.secrets.get("TELEGRAM_CHAT_ID","")
except Exception: tg_token,tg_chat="",""
if authorized:
    if st.button("Telegram test bildirimi",disabled=not bool(tg_token and tg_chat)):
        if notify(tg_token,tg_chat,"V8 test: yalnızca sanal işlemler."): st.success("Telegram bildirimi gönderildi")
        else: st.error("Telegram bildirimi başarısız")
with db.transaction() as c:
    mode,_,_,_=db.read(c)
    c.execute("CREATE TABLE IF NOT EXISTS auto_boot(id INTEGER PRIMARY KEY)")
    first_boot=authorized and c.execute("INSERT OR IGNORE INTO auto_boot VALUES(1)").rowcount==1
if first_boot and mode=="STOPPED": db.control("START")
for label,action in [("Başlat","START"),("Durdur","STOP"),("ACİL DURDUR","EMERGENCY"),("Acil kilidi sıfırla (başlatmaz)","RESET")]:
    if st.button(label,key=action,disabled=not authorized):
        try:
            db.control(action)
            st.rerun()
        except ValueError as e: st.error(str(e))
@st.fragment(run_every=10)
def panel():
    with db.transaction() as c:
        mode,epoch,state,hb=db.read(c)
        due=authorized and mode=="RUNNING" and time.time()-hb>=30
        if due:
            c.execute("UPDATE state SET heartbeat=? WHERE id=1",(time.time(),))
    if due:
        try:
            quotes,errors=m.scan_exchanges()
            state["quotes"],state["errors"]=quotes,errors
            if time.time()-state.get("last_sol",0)>=120:
                state["last_sol"]=time.time()
                try: state["solana"]=agents.inspect(m.scan_solana())
                except Exception as e: state["errors"].append(str(e)[:180])
            try: p,reason=m.plan(state,quotes)
            except Exception as e: p,reason=None,str(e)[:180]
            committed=False
            with db.transaction() as c:
                current,generation,_,_=db.read(c)
                if current=="RUNNING" and generation==epoch:
                    if p:
                        db.event(c,"PAPER",p)
                        committed=True
                        state["cash"][p["buy"]]-=p["paid"]
                        state["cash"][p["sell"]]+=p["received"]
                        state["inventory"][p["bk"]]+=p["qty"]
                        state["inventory"][p["sk"]]-=p["qty"]
                        state["pnl"]+=p["pnl"]
                    else: db.event(c,"REJECT",{"reason":reason})
                    marks={q["venue"]+"|"+q["symbol"]:q["bid"] for q in quotes}
                    if state["inventory"] and all(k in marks for k in state["inventory"]):
                        state["equity"]=sum(state["cash"].values())+sum(q*marks[k] for k,q in state["inventory"].items())
                    state["last_scan"]=time.time()
                    c.execute("UPDATE state SET payload=?,heartbeat=? WHERE id=1",(json.dumps(state,allow_nan=False),time.time()))
            if committed and not notify(tg_token,tg_chat,f"V8 SANAL: {p['symbol']} {p['buy']} → {p['sell']} | Net fark: {p['pnl']:.6f} USDT") and tg_token and tg_chat:
                st.warning("Telegram bildirimi gönderilemedi")
        except Exception as e: st.error(str(e)[:180])
    with db.transaction() as c:
        mode,_,state,hb=db.read(c)
        events=c.execute("SELECT ts,kind,payload FROM events ORDER BY id DESC").fetchall()
    st.write("Durum:",mode)
    st.metric("Sanal portföy (son tam fiyat seti)",f'{state["equity"]:.4f} USDT')
    st.metric("Arbitraj farkı toplamı",f'{state["pnl"]:.6f} USDT')
    st.caption("İşlem limiti 10 USDT / %1 • kayma %2 • varsayımsal komisyon %0,1")
    st.subheader("Borsa fiyatları")
    st.dataframe(state["quotes"])
    st.subheader("Solana gözlem")
    st.dataframe(state["solana"])
    if state["errors"]:
        with st.expander("Tarama bağlantı ayrıntıları"): st.write(state["errors"])
    st.caption("Balina göstergesi hesap yoğunluğudur, transfer takibi değildir. Hype göstergesi hacim/likidite oranıdır, sosyal medya analizi değildir.")
    st.subheader("8 ajan")
    st.write("Scanner: fiyatlar | Risk: limitler | Sniper: sanal dolum | Whale: hesap yoğunluğu | Rug: kısmi RPC | Exit: iki taraflı arbitraj | Hype: hacim göstergesi | Manager: raporlar")
    st.subheader("İşlem günlüğü")
    st.dataframe([dict(time=t,kind=k,detail=p) for t,k,p in events[:200]])
    st.subheader("Günlük performans (UTC)")
    daily=report(events)
    today=datetime.now(timezone.utc).date().isoformat()
    if authorized and mode=="RUNNING" and tg_token and tg_chat:
        previous=[d for d in daily if d["UTC gün"]<today]
        if previous:
            d=previous[-1]
            day=d["UTC gün"]
            with db.transaction() as c:
                c.execute("CREATE TABLE IF NOT EXISTS daily_alerts (day TEXT PRIMARY KEY)")
                claimed=c.execute("INSERT OR IGNORE INTO daily_alerts VALUES (?)",(day,)).rowcount==1
            if claimed:
                msg=f"V8 SANAL RAPOR (UTC) {day}\nİşlem: {d['Sanal işlem']}\nRed: {d['Red']}\nNet arbitraj farkı: {d['Net fark USDT']:.6f} USDT\nSon portföy: {state['equity']:.4f} USDT"
                if not notify(tg_token,tg_chat,msg):
                    with db.transaction() as c:
                        c.execute("DELETE FROM daily_alerts WHERE day=?",(day,))
                    st.warning("Günlük Telegram raporu gönderilemedi; sonraki taramada tekrar denenir.")
    st.dataframe(daily)
    if daily: st.line_chart(daily,x="UTC gün",y="Net fark USDT")
    st.caption("30 günlük test hedefi; gözlenen gün: "+str(len(daily))+". Kesintisiz çalışma kanıtı değildir.")
    st.download_button("Günlüğü indir",json.dumps(events,ensure_ascii=False),"paper-log.json","application/json")
panel()

from stress_test import stress
st.subheader("Agresif stres testi — %10")
st.caption("50 yapay fiyat senaryosu; yönsel risk testi, canlı arbitraj değil. Normal bakiye değişmez.")
if authorized and st.button("50 agresif sanal test çalıştır"):
    st.session_state["stress_results"]=stress()
if authorized and "stress_results" in st.session_state:
    results=st.session_state["stress_results"]
    st.metric("Test sonu sanal bakiye",f'{results[-1]["Bakiye"]:.2f} USDT')
    st.line_chart([r["Bakiye"] for r in results])
    st.dataframe(results)

# Integrated paper futures, sharing the existing administrator gate.
import sqlite3
os.environ["PAPER_EXCHANGE"]="bitget"
from v4.futures_runner import init as futures_init, tick as futures_tick, SYMBOLS, universe as futures_universe

from v4.futures_runner import get as public_market_get, SYMBOLS as LIVE_SYMBOLS
from v4.futures_signal import signal as live_signal
@st.cache_data(ttl=30,show_spinner=False)
def live_market_snapshot():
    tickers=public_market_get("/fapi/v1/ticker/24hr")
    indexed={t["symbol"]:t for t in tickers}
    rows=[]
    for symbol in LIVE_SYMBOLS:
        t=indexed.get(symbol)
        if not t or abs(time.time()*1000-int(t["closeTime"]))>60000: continue
        candles=public_market_get("/fapi/v1/klines",symbol=symbol,interval="5m",limit=250)
        closed=[c for c in candles if int(c[6])<int(time.time()*1000)]
        fresh=len(closed)>=200 and time.time()*1000-int(closed[-1][6])<360000
        rows.append({"Piyasa":symbol,"Fiyat USDT":float(t["lastPrice"]),"24s %":float(t["priceChangePercent"]),"24s hacim USDT":float(t["quoteVolume"]),"Sinyal":live_signal([float(c[4]) for c in closed],[float(c[5]) for c in closed]) if fresh else "VERİ YOK","UTC":datetime.fromtimestamp(int(t["closeTime"])/1000,timezone.utc).isoformat()})
    return rows
@st.fragment(run_every=30)
def live_market_panel():
    st.subheader("Canlı Bitget Futures piyasası")
    try:
        rows=live_market_snapshot()
        if not rows: st.warning("Güncel ticker bulunamadı")
        for row in rows:
            st.metric(row["Piyasa"],f'{row["Fiyat USDT"]:,.4f}',f'{row["24s %"]:+.2f}%')
        st.dataframe(rows,hide_index=True,use_container_width=True)
        st.caption("Bitget public USDT Futures • 30 saniyelik yenileme hedefi • sinyaller kapanmış 5 dakikalık mumlardan")
    except Exception as e:
        st.error("Canlı piyasa verisi alınamadı: "+type(e).__name__+" — "+str(e)[:160]+". Sahte fiyat gösterilmiyor.")
live_market_panel()

st.subheader("Canlı teknik analiz")
chart_symbol=st.selectbox("Piyasa",LIVE_SYMBOLS,key="live_chart_symbol")
chart_interval=st.selectbox("Mum aralığı",["5m","15m","1h","4h","1d"],key="live_chart_interval")
@st.cache_data(ttl=30,show_spinner=False)
def chart_data(symbol,interval):
    return public_market_get("/fapi/v1/klines",symbol=symbol,interval=interval,limit=250)
@st.fragment(run_every=30)
def technical_chart():
    try:
        import pandas as pd
        import altair as alt
        raw=chart_data(chart_symbol,chart_interval)
        frame=pd.DataFrame([{"UTC":pd.to_datetime(int(c[0]),unit="ms",utc=True),"Open":float(c[1]),"High":float(c[2]),"Low":float(c[3]),"Close":float(c[4]),"Volume":float(c[5])} for c in raw])
        for n in (20,50,200):
            frame[f"EMA{n}"]=frame.Close.ewm(span=n,adjust=False).mean()
        base=alt.Chart(frame).encode(x=alt.X("UTC:T",title="UTC"),color=alt.condition("datum.Close >= datum.Open",alt.value("#58d6b1"),alt.value("#ef6464")))
        wick=base.mark_rule().encode(y=alt.Y("Low:Q",scale=alt.Scale(zero=False)),y2="High:Q")
        body=base.mark_bar(size=4).encode(y="Open:Q",y2="Close:Q",tooltip=["UTC:T","Open:Q","High:Q","Low:Q","Close:Q"])
        ema=alt.Chart(frame).transform_fold(["EMA20","EMA50","EMA200"],as_=["EMA","Price"]).mark_line().encode(x="UTC:T",y=alt.Y("Price:Q",scale=alt.Scale(zero=False)),color="EMA:N")
        st.altair_chart((wick+body+ema).properties(height=340).interactive(),use_container_width=True)
        st.bar_chart(frame.set_index("UTC")["Volume"])
        st.caption("Bitget verisi • kapanmış mumlar • EMA göstergeleri seçilen aralığa aittir")
    except Exception as e: st.warning("Grafik verisi alınamadı: "+type(e).__name__)
technical_chart()

st.header("Bitget Futures — LONG / SHORT")
st.caption("Otomatik sanal LONG / SHORT • 1000 USDT test hesabı • aktif oturum gerekli • STOP yeni işlemleri engeller, açık pozisyon koruması sürer")
fpath=os.environ.get("AIONEX_BITGET_DB","/tmp/aionex-futures-bitget.sqlite")
with sqlite3.connect(fpath,timeout=30) as fc:
    futures_init(fc)
    fc.execute("CREATE TABLE IF NOT EXISTS panel_futures_control(id INTEGER PRIMARY KEY, active INTEGER, last REAL)")
    fc.execute("INSERT OR IGNORE INTO panel_futures_control VALUES(1,1,0)")
    active=fc.execute("SELECT active FROM panel_futures_control").fetchone()[0]
    if st.button("Futures başlat",disabled=not authorized):
        db.control("START")
        fc.execute("UPDATE panel_futures_control SET active=1 WHERE id=1")
        st.caption("Otomatik tarama açık; risk kilidi varsa korunur.")
    if st.button("Futures durdur / acil durdur",disabled=not authorized):
        fc.execute("UPDATE panel_futures_control SET active=0 WHERE id=1")
        # Manual pause is separate from the persistent risk lock.
@st.cache_data(ttl=900,show_spinner=False)
def futures_catalog():
    return futures_universe(None)

@st.fragment(run_every=10)
def futures_view():
    with sqlite3.connect(fpath,timeout=30) as fc:
        with db.transaction() as c:
            global_mode,_,_,_=db.read(c)
        fc.commit()
        claimed=False
        if authorized:
            claimed=fc.execute("UPDATE panel_futures_control SET last=? WHERE id=1 AND last<?",(time.time(),time.time()-30)).rowcount==1
            fc.commit()
        if claimed:
            entry_enabled=global_mode=="RUNNING" and bool(fc.execute("SELECT active FROM panel_futures_control").fetchone()[0])
            try:
                catalog=futures_catalog() if entry_enabled else ()
                if entry_enabled and not catalog: raise ValueError("Empty active market catalog")
            except Exception as e:
                catalog=()
                st.warning("Futures katalog: "+str(e)[:180])
            fc.execute("CREATE TABLE IF NOT EXISTS scan_cursor(id INTEGER PRIMARY KEY, offset INTEGER)")
            fc.execute("INSERT OR IGNORE INTO scan_cursor VALUES(1,0)")
            offset=fc.execute("SELECT offset FROM scan_cursor WHERE id=1").fetchone()[0]
            batch=[catalog[(offset+i)%len(catalog)] for i in range(min(20,len(catalog)))] if catalog else []
            fc.execute("UPDATE scan_cursor SET offset=? WHERE id=1",((offset+len(batch))%len(catalog) if catalog else 0,))
            fc.commit()
            active_symbols=[x[0] for x in fc.execute("SELECT symbol FROM futures_positions")]
            st.caption(f"Futures katalog: {len(catalog)} coin • bu tur: {len(batch)} • açık pozisyonlar öncelikli")
            for symbol in dict.fromkeys([*active_symbols,*batch]):
                try:
                    with db.transaction() as c:
                        current,_,_,_=db.read(c)
                    can_enter=current=="RUNNING" and bool(fc.execute("SELECT active FROM panel_futures_control").fetchone()[0])
                    if not can_enter and symbol not in active_symbols: continue
                    before=fc.execute("SELECT side FROM futures_positions WHERE symbol=?",(symbol,)).fetchone()
                    last=fc.execute("SELECT COALESCE(MAX(rowid),0) FROM futures_trades").fetchone()[0]
                    futures_tick(fc,symbol,allow_entry=can_enter)
                    with fc: fc.execute("INSERT OR REPLACE INTO worker_health VALUES(?,?,?)",(symbol,time.time(),"cycle completed"))
                    after=fc.execute("SELECT side FROM futures_positions WHERE symbol=?",(symbol,)).fetchone()
                    if tg_token and tg_chat:
                        if not before and after:
                            notify(tg_token,tg_chat,f"FUTURES SANAL: {symbol} {after[0]} açıldı")
                        for side,reason,pnl in fc.execute("SELECT side,reason,pnl FROM futures_trades WHERE rowid>? AND symbol=?",(last,symbol)):
                            notify(tg_token,tg_chat,f"FUTURES SANAL: {symbol} {side} kapandı | {reason} | {pnl:.4f} USDT")
                except Exception as e:
                    with fc: fc.execute("INSERT OR REPLACE INTO worker_health VALUES(?,?,?)",(symbol,time.time(),type(e).__name__+": "+str(e)[:180]))
                    st.warning(symbol+": "+type(e).__name__+" — "+str(e)[:180])
        cash,halted=fc.execute("SELECT cash,halted FROM futures_account").fetchone()
        active=fc.execute("SELECT active FROM panel_futures_control").fetchone()[0]
        pnl=fc.execute("SELECT COALESCE(SUM(pnl),0) FROM futures_trades").fetchone()[0]
        st.write("Futures:", "Aktif" if active else "Durdu")
        from v4.bitget_ws import status as ws_status
        connection,subscriptions,fresh_quotes=ws_status()
        st.caption(f"WebSocket: {connection} • Abonelik: {subscriptions} • Güncel fiyat: {fresh_quotes} • REST yedek aktif")
        marks=fc.execute("SELECT COUNT(*),MAX(ts) FROM paper_marks WHERE ts>=?",(time.time()-180,)).fetchone()
        st.caption("Bitget • son 180 saniyede güncel fiyat alınan coin: "+str(marks[0]))
        if not marks[0]: st.warning("Canlı fiyat doğrulanmadı; yeni işlem için güncel veri gerekli.")
        with st.expander("Ajan kararları ve işlem engelleri"):
            decisions=[]
            for symbol,ts,payload in fc.execute("SELECT symbol,ts,payload FROM agent_decisions ORDER BY ts DESC LIMIT 200"):
                d=json.loads(payload)
                decisions.append({"Coin":symbol,"Karar":d.get("decision"),"Puan":d.get("score"),"Neden":d.get("execution",d.get("reason","")),"Veri yaşı (sn)":round(time.time()-ts)})
            st.dataframe(decisions)
        unrealized=0
        complete=True
        for side,entry,qty,ts,bid,ask in fc.execute("SELECT p.side,p.entry,p.qty,m.ts,m.bid,m.ask FROM futures_positions p LEFT JOIN paper_marks m ON p.symbol=m.symbol"):
            if ts is None or time.time()-ts>180:
                complete=False
                continue
            mark=bid if side=="LONG" else ask
            unrealized+=(1 if side=="LONG" else -1)*qty*(mark-entry)-qty*mark*.0011
        st.metric("Açık pozisyon tahmini net K/Z",f"{unrealized:.2f} USDT" if complete else "Veri eksik")
        st.metric("Sanal nakit",f"{cash:.2f} USDT")
        st.metric("Gerçekleşen net K/Z",f"{pnl:.2f} USDT")
        count,wins,losses=fc.execute("SELECT COUNT(*),COALESCE(SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END),0),COALESCE(SUM(CASE WHEN pnl<0 THEN 1 ELSE 0 END),0) FROM futures_trades").fetchone()
        margin=fc.execute("SELECT COALESCE(SUM(margin),0) FROM futures_positions").fetchone()[0]
        c1,c2,c3=st.columns(3)
        c1.metric("Kapanan işlem",count)
        c2.metric("Kazanma oranı",f"{100*wins/count:.1f}%" if count else "—")
        c3.metric("Açık marjin",f"{margin:.2f} USDT")
        history=fc.execute("SELECT ts,pnl FROM futures_trades ORDER BY ts,rowid").fetchall()
        if history:
            import pandas as pd
            df=pd.DataFrame(history,columns=["ts","pnl"])
            df["UTC"]=pd.to_datetime(df["ts"],unit="s",utc=True)
            df["Net K/Z"]=df["pnl"].cumsum()
            st.line_chart(df,x="UTC",y="Net K/Z")
            st.download_button("Futures CSV indir",df.to_csv(index=False),"futures-paper.csv","text/csv")
        last=fc.execute("SELECT last FROM panel_futures_control WHERE id=1").fetchone()[0]
        st.caption("Son tarama girişimi: "+(datetime.fromtimestamp(last,timezone.utc).isoformat() if last else "Henüz yok"))
        st.caption("Kazanma oranı geçmiş sanal işlemlerdir; gelecek performansı göstermez. Açık pozisyonların anlık K/Z ve funding dahil değildir.")
        for title,sql in [("Açık pozisyonlar","SELECT * FROM futures_positions"),("Kapanan işlemler","SELECT * FROM futures_trades ORDER BY ts DESC LIMIT 100")]:
            st.subheader(title)
            cur=fc.execute(sql)
            st.dataframe([dict(zip([c[0] for c in cur.description],row)) for row in cur.fetchall()])
    st.caption("Durdurma yeni işlemleri engeller; aktif oturumda mevcut sanal pozisyonların çıkış kontrolleri sürer.")
futures_view()

st.subheader("Strateji laboratuvarı — Backtest")
st.caption("Kronolojik CSV: close, volume. Kapanış fiyatı simülasyonu; funding, likidasyon ve mum içi hareketler dahil değildir.")
upload=st.file_uploader("Geçmiş piyasa verisi (CSV)",type=["csv"],disabled=not authorized)
if authorized and upload is not None and st.button("Backtest çalıştır"):
    try:
        import pandas as pd
        import math
        from v4.backtest import run
        frame=pd.read_csv(upload,nrows=50001)
        if not 201<=len(frame)<=50000: raise ValueError("201–50000 satır gerekli")
        rows=[(float(c),float(v)) for c,v in zip(frame["close"],frame["volume"])]
        if not all(math.isfinite(c) and math.isfinite(v) and c>0 and v>=0 for c,v in rows): raise ValueError("Geçersiz fiyat veya hacim")
        st.json(run(rows))
    except Exception as e: st.error("Backtest başarısız: "+str(e)[:150])
