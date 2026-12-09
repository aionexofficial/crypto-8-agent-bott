"""Public paper quote stream. No authentication or order endpoints."""
import json, math, threading, time

_lock=threading.Lock()
_quotes={}
_wanted=set()
_thread=None
_status="idle"

def _worker():
    global _status
    import websocket
    while True:
        ws=None
        try:
            ws=websocket.create_connection("wss://ws.bitget.com/v2/ws/public",timeout=2)
            subscribed=set()
            ping=time.monotonic()
            with _lock: _status="connected"
            while True:
                with _lock: pending=sorted(_wanted-subscribed)
                for i in range(0,len(pending),20):
                    group=pending[i:i+20]
                    ws.send(json.dumps({"op":"subscribe","args":[{"instType":"USDT-FUTURES","channel":"ticker","instId":s} for s in group]}))
                    subscribed.update(group)
                    time.sleep(.2)
                if time.monotonic()-ping>=25:
                    ws.send("ping")
                    ping=time.monotonic()
                try: raw=ws.recv()
                except websocket.WebSocketTimeoutException: continue
                if raw=="pong": continue
                if not raw: raise ConnectionError("WebSocket closed")
                msg=json.loads(raw)
                if msg.get("event")=="error": raise RuntimeError(str(msg.get("msg","subscription error")))
                if msg.get("arg",{}).get("channel")!="ticker": continue
                for x in msg.get("data",[]):
                    try:
                        symbol=x.get("instId") or msg["arg"]["instId"]
                        bid,ask=float(x["bidPr"]),float(x["askPr"])
                        ts=int(x["ts"])
                        if 0<bid<=ask and math.isfinite(ask) and abs(time.time()*1000-ts)<15000:
                            with _lock: _quotes[symbol]={"bidPrice":bid,"askPrice":ask,"time":ts}
                    except (KeyError,ValueError,TypeError): continue
        except Exception as e:
            with _lock:
                _status=type(e).__name__+": "+str(e)[:120]
                _quotes.clear()
        finally:
            if ws:
                try: ws.close()
                except Exception: pass
        time.sleep(5)

def subscribe(symbols):
    global _thread
    with _lock:
        _wanted.update(symbols)
        if _thread is None or not _thread.is_alive():
            _thread=threading.Thread(target=_worker,daemon=True,name="bitget-public-quotes")
            _thread.start()

def quote(symbol):
    subscribe([symbol])
    with _lock:
        q=_quotes.get(symbol)
        if q and abs(time.time()*1000-q["time"])<5000: return dict(q)
    return None

def status():
    with _lock:
        return _status,len(_wanted),sum(abs(time.time()*1000-q["time"])<5000 for q in _quotes.values())
