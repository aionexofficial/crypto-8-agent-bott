import json, os, sqlite3, threading, time, subprocess, sys
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from v4.safe_http import urlopen
import webbrowser
import asyncio
import websockets
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"AIONEX"
DATA.mkdir(exist_ok=True,parents=True)
DB=DATA/"multi-paper-5000.sqlite"
from v4.multi_paper import init
with sqlite3.connect(DB) as db:init(db)
state={"markets":[],"updated":0,"error":"Connecting"}
lock=threading.Lock()
def candles():
    with urlopen("https://api.bitget.com/api/v2/mix/market/candles?symbol=BTCUSDT&productType=USDT-FUTURES&granularity=5m&limit=100",timeout=10) as f:
        rows=json.load(f)["data"]
    return sorted([dict(time=int(x[0])//1000,open=float(x[1]),high=float(x[2]),low=float(x[3]),close=float(x[4])) for x in rows],key=lambda x:x["time"])
def feed():
    while True:
        try:
            with urlopen("https://api.bitget.com/api/v2/mix/market/tickers?productType=USDT-FUTURES",timeout=10) as f:
                data=json.load(f)
            rows=[{"symbol":x["symbol"],"price":float(x["lastPr"]),"change":float(x.get("change24h",0))*100,"volume":float(x.get("quoteVolume",0))} for x in data["data"]]
            with lock:
                live=time.time()-state.get("exchange_ws_ts",0)<10
                prior={x["symbol"]:x for x in state["markets"]} if live else {}
                state.update(markets=sorted([prior.get(x["symbol"],x) for x in rows],key=lambda x:-x["volume"]),updated=time.time(),error="")
                if not live:state["price_source"]="REST"
        except Exception as e:
            with lock:state["error"]=str(e)
        try:
            bars=candles()
            with lock:state["candles"]=bars
        except Exception:pass
        try:
            with urlopen("https://api.bitget.com/api/v2/mix/market/merge-depth?symbol=BTCUSDT&productType=USDT-FUTURES&limit=20",timeout=8) as f:
                book=json.load(f)["data"]
            with lock:state.update(book=book,book_received=time.time())
        except Exception:
            with lock:state.pop("book",None)
        time.sleep(3)
async def exchange_prices():
    while True:
        try:
            async with websockets.connect("wss://ws.bitget.com/v2/ws/public",open_timeout=10,ping_interval=None,max_size=4194304) as ws:
                subscribed=set()
                heartbeat=time.monotonic()
                while True:
                    with lock: symbols={x["symbol"] for x in state["markets"]}
                    missing=sorted(symbols-subscribed)
                    for i in range(0,len(missing),40):
                        batch=missing[i:i+40]
                        await ws.send(json.dumps({"op":"subscribe","args":[{"instType":"USDT-FUTURES","channel":"ticker","instId":x} for x in batch]}))
                        subscribed.update(batch)
                        await asyncio.sleep(.2)
                    if time.monotonic()-heartbeat>=20:
                        await ws.send("ping");heartbeat=time.monotonic()
                    try: raw=await asyncio.wait_for(ws.recv(),timeout=3)
                    except asyncio.TimeoutError:
                        with lock: age=time.time()-state.get("exchange_ws_ts",0)
                        if subscribed and age>30:break
                        continue
                    if raw=="pong":continue
                    packet=json.loads(raw)
                    if packet.get("event")=="error":raise RuntimeError("Ticker subscription rejected")
                    if packet.get("arg",{}).get("channel")!="ticker":continue
                    updates={}
                    for x in packet.get("data",[]):
                        symbol=x.get("instId") or packet["arg"].get("instId")
                        price=float(x.get("lastPr",0))
                        if symbol and price>0:updates[symbol]=price
                    if updates:
                        with lock:
                            state["markets"]=[{**x,"price":updates[x["symbol"]]} if x["symbol"] in updates else x for x in state["markets"]]
                            state.update(exchange_ws_ts=time.time(),updated=time.time(),price_source="WebSocket",error="")
        except Exception as e:
            print("Bitget WebSocket:",type(e).__name__,flush=True)
        with lock:state["price_source"]="REST"
        await asyncio.sleep(3)
def venue_health():
    import ccxt
    from concurrent.futures import ThreadPoolExecutor
    from v4.multi_market import VENUES
    def probe(venue):
        started=time.monotonic()
        try:
            ex=getattr(ccxt,venue)({"timeout":5000,"enableRateLimit":True})
            if ex.has.get("fetchTime"):
                remote=ex.fetch_time()
                if remote is None:raise ValueError("No exchange time")
            else:
                ex.fetch_markets()
            result={"venue":venue,"status":"OK","latency_ms":round((time.monotonic()-started)*1000),"checked":time.time()}
        except Exception as e:
            result={"venue":venue,"status":"ERROR","error":type(e).__name__,"checked":time.time()}
        with lock:
            state.setdefault("venue_health",{})[venue]=result
    with ThreadPoolExecutor(max_workers=8) as pool:
        while True:
            list(pool.map(probe,VENUES))
            time.sleep(30)
def snapshot():
    with lock:out=dict(state)
    with sqlite3.connect(DB,timeout=2) as db:
        db.row_factory=sqlite3.Row
        for key,query in {"strategies":"SELECT strategy,COUNT(*) AS closed,SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END) AS wins,SUM(pnl) AS pnl FROM strategy_results GROUP BY strategy","strategy_open":"SELECT strategy,COUNT(*) AS opened FROM strategy_open GROUP BY strategy","account":"SELECT * FROM shared_account","control":"SELECT * FROM multi_control","positions":"SELECT p.*,m.pnl AS unrealized,m.ts AS mark_ts FROM multi_positions p LEFT JOIN shared_marks m ON p.venue=m.venue AND p.coin=m.symbol","trades":"SELECT * FROM multi_trades ORDER BY ts DESC LIMIT 30","agents":"SELECT * FROM multi_decisions ORDER BY ts DESC LIMIT 20"}.items():
            try:out[key]=[dict(x) for x in db.execute(query)]
            except sqlite3.Error:out[key]=[]
        from v4.shared_risk import marked_equity
        if out.get("account"):
            out["marked_equity"]=marked_equity(db,out["account"][0]["equity"])
    return out
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in ("127.0.0.1:8765","localhost:8765"):
            self.send_error(403);return
        try:
            if self.path=="/":data=(ROOT/"web_terminal.html").read_bytes();typ="text/html; charset=utf-8"
            elif self.path=="/state":data=json.dumps(snapshot()).encode();typ="application/json"
            else:self.send_error(404);return
            self.send_response(200);self.send_header("Content-Type",typ);self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-Frame-Options","DENY");self.send_header("Referrer-Policy","no-referrer");self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com; style-src 'self' 'unsafe-inline'; connect-src 'self' ws://127.0.0.1:8766; frame-ancestors 'none'; object-src 'none'; base-uri 'none'");self.end_headers();self.wfile.write(data)
        except Exception:self.send_error(503)
    def log_message(self,*args):pass
async def stream(ws):
    while True:
        try:
            await ws.send(json.dumps(await asyncio.to_thread(snapshot)))
            await asyncio.sleep(.5)
        except websockets.exceptions.ConnectionClosed:
            return
async def socket_server():
    async with websockets.serve(stream,"127.0.0.1",8766,origins=["http://127.0.0.1:8765","http://localhost:8765"]):
        await asyncio.Future()
if __name__=="__main__":
    threading.Thread(target=lambda:asyncio.run(socket_server()),daemon=True).start()
    server=ThreadingHTTPServer(("127.0.0.1",8765),Handler)
    threading.Thread(target=feed,daemon=True).start()
    threading.Thread(target=venue_health,daemon=True).start()
    threading.Thread(target=lambda:asyncio.run(exchange_prices()),daemon=True).start()
    webbrowser.open("http://127.0.0.1:8765")
    with (DATA/"web-worker.log").open("a",encoding="utf-8") as log:
        worker=subprocess.Popen([sys.executable,"-m","v4.multi_paper","--db",str(DB)],cwd=ROOT,stdout=log,stderr=log)
        try:
            server.serve_forever()
        finally:
            worker.terminate()
            worker.wait(timeout=10)
            server.server_close()
