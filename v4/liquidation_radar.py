"""Public liquidation snapshots; Binance USD-M only, not a complete market feed."""
import argparse,sqlite3,time,json,math
import websocket

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",default="liquidations.sqlite");a=p.parse_args()
    with sqlite3.connect(a.db) as db:
        db.execute("CREATE TABLE IF NOT EXISTS liquidations(venue TEXT,symbol TEXT,ts INTEGER,side TEXT,price REAL,qty REAL,usd REAL,PRIMARY KEY(venue,symbol,ts,side,price,qty))")
        while True:
            ws=None
            try:
                ws=websocket.create_connection("wss://fstream.binance.com/ws/!forceOrder@arr",timeout=60)
                while True:
                    data=json.loads(ws.recv())
                    o=data.get("o",{})
                    if data.get("e")!="forceOrder" or o.get("X")!="FILLED":continue
                    price=float(o["ap"]);qty=float(o["z"]);ts=int(o["T"])
                    if not all(math.isfinite(x) and x>0 for x in (price,qty)):continue
                    side={"SELL":"LONG","BUY":"SHORT"}.get(o["S"])
                    if not side:continue
                    with db:
                        db.execute("INSERT OR IGNORE INTO liquidations VALUES(?,?,?,?,?,?,?)",("binanceusdm",o["s"],ts,side,price,qty,price*qty))
                        db.execute("DELETE FROM liquidations WHERE ts<?",(int(time.time()*1000)-30*86400000,))
                    print(json.dumps({"symbol":o["s"],"liquidated_side":side,"usd":price*qty,"timestamp":ts}),flush=True)
            except Exception as e:
                print("Liquidation stream disconnected:",type(e).__name__,flush=True)
            finally:
                if ws:ws.close()
            time.sleep(5)
if __name__=="__main__":main()
