import tkinter as tk
import math,time,threading,queue
from v4.bitget_feed import get
class Radar(tk.Canvas):
    def __init__(self,parent):
        super().__init__(parent,bg="#0b1322",highlightthickness=0)
        self.inbox=queue.Queue(maxsize=1);self.rows=[];self.angle=0.;self.stamp=0;self.error="Veri bekleniyor"
        self.bind("<Destroy>",lambda e:setattr(self,"closed",True));self.closed=False
        threading.Thread(target=self.feed,daemon=True).start();self.after(16,self.frame)
    def feed(self):
        while not self.closed:
            try:
                now=time.time()*1000;rows=[]
                for x in get("/fapi/v1/ticker/24hr"):
                    try:
                        p=float(x["lastPrice"]);v=float(x["quoteVolume"]);c=float(x["priceChangePercent"])
                        if p>0 and v>0 and all(map(math.isfinite,(p,v,c))) and abs(now-int(x["closeTime"]))<60000:rows.append((x["symbol"],p,v,c))
                    except (ValueError,TypeError,KeyError):continue
                msg=(sorted(rows,key=lambda x:-x[2]),time.time(),"")
            except Exception as e:msg=([],0,type(e).__name__)
            try:self.inbox.get_nowait()
            except queue.Empty:pass
            self.inbox.put_nowait(msg);time.sleep(5)
    def frame(self):
        if self.closed:return
        try:self.rows,self.stamp,self.error=self.inbox.get_nowait()
        except queue.Empty:pass
        if self.winfo_ismapped():
            self.delete("all");w=self.winfo_width();h=self.winfo_height();r=max(10,min(w,h)*.37)
            self.angle+=.0072
            fresh=time.time()-self.stamp<60
            self.create_text(15,15,anchor="nw",fill="#e5edf7",text=f"BITGET FUTURES • {len(self.rows) if fresh else 0} güncel coin • "+("CANLI" if fresh else self.error or "Veri eski"))
            self.create_text(15,35,anchor="nw",fill="#91a4bc",text="Yeşil: yükseliş | Kırmızı: düşüş | Boyut: hacim | Konum: görsel düzen")
            pts=[]
            if fresh:
                n=len(self.rows)
                for i,(symbol,p,v,c) in enumerate(self.rows):
                    y=1-2*(i+.5)/n;rr=math.sqrt(max(0,1-y*y));a=i*2.399963+self.angle
                    x=rr*math.cos(a);z=rr*math.sin(a);scale=1/(1.7-.5*z)
                    pts.append((z,w/2+x*r*scale,h/2+y*r*scale,max(2,min(10,math.log10(v)*scale)),symbol,p,c))
                for z,x,y,s,symbol,p,c in sorted(pts):
                    color="#46e0b0" if c>=0 else "#ff637d"
                    item=self.create_oval(x-s,y-s,x+s,y+s,fill=color,outline="")
                    self.tag_bind(item,"<Enter>",lambda e,t=f"{symbol} | {p:g} USDT | {c:+.2f}%":self.show_detail(t))
                    if z>.65 and s>5:self.create_text(x,y-s-8,text=symbol,fill="#b9c9dc",font=("Segoe UI",8))
        self.after(16,self.frame)
    def show_detail(self,text):
        self.delete("detail");self.create_text(15,self.winfo_height()-20,anchor="w",fill="#ffffff",text=text,tags="detail")
