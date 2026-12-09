import tkinter as tk
from tkinter import ttk
import threading,time,json,queue,math
class Events(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent);self.events=queue.Queue(maxsize=500)
        self.table=ttk.Treeview(self,columns=("Tür","Coin","Taraf","Fiyat","USDT"),show="headings",height=8)
        for c in self.table["columns"]:
            self.table.heading(c,text=c);self.table.column(c,width=65,minwidth=30)
        self.table.pack(fill="both",expand=True)
        self.status=tk.StringVar(value="Bybit bağlantısı bekleniyor");ttk.Label(self,textvariable=self.status).pack()
        threading.Thread(target=self.feed,daemon=True).start();self.after(250,self.refresh)
    def feed(self):
        import websocket
        symbols=("BTCUSDT","ETHUSDT","SOLUSDT")
        while True:
            ws=None
            try:
                ws=websocket.create_connection("wss://stream.bybit.com/v5/public/linear",timeout=2)
                ws.send(json.dumps({"op":"subscribe","args":[p+s for s in symbols for p in ("publicTrade.","allLiquidation.")]}))
                ping=time.monotonic()
                while True:
                    if time.monotonic()-ping>20:ws.send(json.dumps({"op":"ping"}));ping=time.monotonic()
                    try:m=json.loads(ws.recv())
                    except websocket.WebSocketTimeoutException:continue
                    if m.get("success") is False:raise RuntimeError("subscription rejected")
                    topic=m.get("topic","")
                    if not topic.startswith(("publicTrade.","allLiquidation.")):continue
                    liq=topic.startswith("allLiquidation.")
                    for x in m.get("data",[]):
                        try:
                            p=float(x["p"]);v=float(x["v"]);ts=int(x["T"]);amount=p*v
                            if not math.isfinite(amount) or p<=0 or v<=0 or abs(time.time()*1000-ts)>15000:continue
                            if not liq and amount<50000:continue
                            self.events.put_nowait(("Likidasyon" if liq else "Büyük işlem",x["s"],x["S"],p,round(amount,2)))
                        except (KeyError,ValueError,TypeError,queue.Full):continue
            except Exception:
                try:self.events.put_nowait(("Bağlantı kesildi","","","",""))
                except queue.Full:pass
            finally:
                if ws:
                    try:ws.close()
                    except Exception:pass
            time.sleep(5)
    def refresh(self):
        for _ in range(100):
            try:row=self.events.get_nowait()
            except queue.Empty:break
            self.status.set("Son olay: "+time.strftime("%H:%M:%S")+" • "+row[0])
            self.table.insert("",0,values=row)
        for i in self.table.get_children()[200:]:self.table.delete(i)
        self.after(250,self.refresh)
