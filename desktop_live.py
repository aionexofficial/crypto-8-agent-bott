import tkinter as tk
from tkinter import ttk
from v4.bitget_ws import subscribe,quote,status
from v4.depth_ws import snapshots
class LivePanel(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent)
        self.symbol=tk.StringVar(value="BTCUSDT")
        self.info=tk.StringVar(value="Bağlantı bekleniyor")
        ttk.Combobox(self,textvariable=self.symbol,values=("BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT","XRPUSDT"),state="readonly").pack(pady=8)
        ttk.Label(self,textvariable=self.info).pack()
        self.book=ttk.Treeview(self,columns=("Taraf","Fiyat","Miktar"),show="headings",height=8)
        for c in self.book["columns"]:
            self.book.heading(c,text=c);self.book.column(c,width=65,minwidth=30)
        self.book.pack(fill="both",expand=True)
        self.refresh()
    def refresh(self):
        s=self.symbol.get()
        subscribe([s]);q=quote(s);state,_,_=status()
        b=snapshots([s]).get(s)
        self.info.set(f"{s} | Alış {q['bidPrice']:g} | Satış {q['askPrice']:g} | WebSocket" if q else f"{s} | Güncel fiyat yok | {state}")
        for item in self.book.get_children():self.book.delete(item)
        if b:
            for side,key in (("SATIŞ","asks"),("ALIŞ","bids")):
                for level in b[key][:15]:self.book.insert("","end",values=(side,*level[:2]))
        else:self.book.insert("","end",values=("Veri bekleniyor","",""))
        self.after(500,self.refresh)
