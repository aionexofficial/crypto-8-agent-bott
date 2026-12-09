"""Bitget books15 snapshot stream; public data only."""
import json,threading,time
_lock=threading.Lock()
_books={}
_wanted=set()
_thread=None

def worker():
    import websocket
    while True:
        ws=None
        try:
            ws=websocket.create_connection("wss://ws.bitget.com/v2/ws/public",timeout=2)
            subscribed=set()
            ping=time.monotonic()
            while True:
                with _lock: wanted=set(_wanted)
                for op,items in (("unsubscribe",subscribed-wanted),("subscribe",wanted-subscribed)):
                    if items:
                        ws.send(json.dumps({"op":op,"args":[{"instType":"USDT-FUTURES","channel":"books15","instId":s} for s in sorted(items)]}))
                subscribed=wanted
                if time.monotonic()-ping>25:
                    ws.send("ping");ping=time.monotonic()
                try: raw=ws.recv()
                except websocket.WebSocketTimeoutException: continue
                if raw=="pong": continue
                if not raw: raise ConnectionError("closed")
                msg=json.loads(raw)
                if msg.get("event")=="error": raise RuntimeError(str(msg.get("msg")))
                if msg.get("arg",{}).get("channel")!="books15" or msg.get("action")!="snapshot": continue
                symbol=msg["arg"]["instId"]
                for book in msg.get("data",[]):
                    if book.get("bids") and book.get("asks") and abs(time.time()*1000-int(book["ts"]))<15000:
                        with _lock:
                            if symbol in _wanted: _books[symbol]=book
        except Exception:
            with _lock: _books.clear()
        finally:
            if ws:
                try: ws.close()
                except Exception: pass
        time.sleep(5)

def snapshots(symbols):
    global _thread
    with _lock:
        _wanted.clear();_wanted.update(symbols)
        for s in list(_books):
            if s not in _wanted: del _books[s]
        if _thread is None or not _thread.is_alive():
            _thread=threading.Thread(target=worker,daemon=True,name="public-depth")
            _thread.start()
        return {s:dict(b) for s,b in _books.items() if abs(time.time()*1000-int(b["ts"]))<5000}
