import tkinter as tk
from tkinter import ttk
import sqlite3,os,subprocess,threading,queue,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"AIONEX"
DATA.mkdir(parents=True,exist_ok=True)
DB=DATA/"multi-paper.sqlite"
from v4.multi_paper import init
from v4.shared_risk import marked_equity
with sqlite3.connect(DB) as db:init(db)
root=tk.Tk();root.title("AIONEX FUTURES TRADING PRO • PAPER");root.geometry("1050x650")
root.configure(bg="#101827")
style=ttk.Style(root)
style.theme_use("clam")
style.configure(".",background="#101827",foreground="#e5edf7",font=("Segoe UI",10))
style.configure("Treeview",background="#172538",fieldbackground="#172538",foreground="#e5edf7",rowheight=20)
style.configure("Treeview.Heading",background="#24364d",foreground="#54dfb1")
style.configure("TButton",background="#24364d",foreground="#e5edf7",padding=10)
style.map("TButton",background=[("active","#34516a")])
update_pending=False
status=tk.StringVar(value="Sanal işlem • gerçek emir yok")
balance=tk.StringVar();worker=None;messages=queue.Queue()
def control(active):
    with sqlite3.connect(DB,timeout=5) as db:db.execute("UPDATE multi_control SET active=? WHERE id=1",(active,))
def start():
    control(1)
    launch_worker()
def launch_worker():
    global worker
    if worker is None or worker.poll() is not None:
        import sys
        log=open(DATA/"worker.log","a")
        try:worker=subprocess.Popen([sys.executable,"-m","v4.multi_paper","--db",str(DB)],cwd=ROOT,stdout=log,stderr=log)
        finally:log.close()
def update_check():
    def run():
        try:
            local=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True,timeout=10).strip()
            remote=subprocess.check_output(["git","ls-remote","https://github.com/aionexofficial/crypto-8-agent-bott.git","refs/heads/main"],cwd=ROOT,text=True,timeout=15).split()[0]
            messages.put(("revision",local,remote))
        except Exception as e:messages.put("Güncelleme kontrolü: "+type(e).__name__)
    threading.Thread(target=run,daemon=True).start()
def refresh():
    try:
        with sqlite3.connect(DB,timeout=1) as db:
            equity,peak,halted=db.execute("SELECT equity,peak,halted FROM shared_account").fetchone()
            marked=marked_equity(db,equity)
            active=db.execute("SELECT active FROM multi_control").fetchone()[0]
            for item in ai_table.get_children():ai_table.delete(item)
            for venue,market,ts,payload in db.execute("SELECT venue,market,ts,payload FROM multi_decisions ORDER BY ts DESC LIMIT 100"):
                d=json.loads(payload);ai_table.insert("","end",values=(venue,market,d.get("decision"),str(d.get("agents",{}))+" | Kronos: "+str(d.get("kronos",{}).get("status","off"))+" "+str(d.get("kronos",{}).get("direction","")),round(time.time()-ts)))
            balance.set(f"FUTURES • PAPER | Motor: {'ÇALIŞIYOR' if worker is not None and worker.poll() is None else 'KAPALI'} | Sermaye {equity:.2f} USDT | Anlık {marked if marked is not None else 'veri eski'} | Risk {'KİLİTLİ' if halted else 'normal'} | {'Aktif' if active else 'Durdu'}")
            for item in table.get_children():table.delete(item)
            for item in history.get_children():history.delete(item)
            for row in db.execute("SELECT venue,market,reason,pnl FROM multi_trades ORDER BY ts DESC LIMIT 50"):
                history.insert("", "end",values=row)
            points=[x[0] for x in db.execute("SELECT pnl FROM multi_trades ORDER BY ts DESC LIMIT 200")][::-1]
            draw_curve(points)
            for row in db.execute("SELECT p.venue,p.market,p.side,p.entry,p.qty,m.pnl,m.ts FROM multi_positions p LEFT JOIN shared_marks m ON p.venue=m.venue AND p.coin=m.symbol"):
                pnl=f"{row[5]:+.4f}" if row[6] is not None and time.time()-row[6]<15 else "Veri eski"
                table.insert("", "end",values=(row[0],row[1],"LONG" if row[2]==1 else "SHORT",row[3],row[4],pnl))
    except sqlite3.Error:pass
    while not messages.empty():
        msg=messages.get()
        if isinstance(msg,tuple):
            _,local,remote=msg
            if local!=remote: schedule_update()
            else: status.set("Sürüm "+local[:8]+" • güncel")
        else: status.set(msg)
    root.after(1000,refresh)
ttk.Label(root,text="AIONEX FUTURES TRADING PRO",font=("Segoe UI",18)).pack(pady=3)
ttk.Label(root,textvariable=balance).pack(pady=3)
bar=ttk.Frame(root);bar.pack(pady=2)
ttk.Button(bar,text="FUTURES START",command=start).pack(side="left",padx=8)
ttk.Button(bar,text="FUTURES STOP",command=lambda:control(0)).pack(side="left",padx=8)
ttk.Button(bar,text="GitHub sürüm kontrolü",command=update_check).pack(side="left",padx=8)
root.state("zoomed")
dashboard=ttk.Frame(root);dashboard.pack(fill="both",expand=True,padx=8,pady=4)
for i,w in enumerate((3,5,3)):dashboard.columnconfigure(i,weight=w,uniform="dashboard")
dashboard.rowconfigure(0,weight=3);dashboard.rowconfigure(1,weight=2)
def panel(title,row,col):
    p=ttk.LabelFrame(dashboard,text=title,padding=3)
    p.grid(row=row,column=col,sticky="nsew",padx=3,pady=3)
    return p
from desktop_radar import Radar
from desktop_live import LivePanel
from desktop_events import Events
radar_tab=panel("CANLI 3D PİYASA",0,1)
radar=Radar(radar_tab);radar.pack(fill="both",expand=True)
live=LivePanel(panel("FİYAT / EMİR DEFTERİ",0,0));live.pack(fill="both",expand=True)
events=Events(panel("BÜYÜK İŞLEMLER / LİKİDASYON",0,2));events.pack(fill="both",expand=True)
positions=panel("FUTURES • LONG / SHORT",1,0)
performance=panel("PERFORMANS / İŞLEM GEÇMİŞİ",1,1)
trades=ttk.Frame(performance);trades.pack(side="bottom",fill="both",expand=True)
ai_tab=panel("AI / AJAN KARARLARI",1,2)
ai_table=ttk.Treeview(ai_tab,columns=("Borsa","Coin","Karar","8 Ajan","Yaş sn"),show="headings",height=5)
for col in ai_table["columns"]:
    ai_table.heading(col,text=col);ai_table.column(col,width=65,minwidth=30)
ai_table.pack(fill="both",expand=True)
history=ttk.Treeview(trades,columns=("Borsa","Coin","Çıkış","Net K/Z"),show="headings",height=4)
for col in history["columns"]:
    history.heading(col,text=col);history.column(col,width=80,minwidth=35)
history.pack(fill="both",expand=True)
chart=tk.Canvas(performance,bg="#101827",highlightthickness=0);chart.pack(fill="both",expand=True)
def draw_curve(points):
    chart.delete("all")
    if not points:chart.create_text(20,25,anchor="w",fill="#a9bbce",text="Henüz kapanan sanal işlem yok");return
    values=[0.]
    for p in points:values.append(values[-1]+p)
    w=max(100,chart.winfo_width());h=max(100,chart.winfo_height());lo=min(values);hi=max(values);span=max(.01,hi-lo)
    coords=[]
    for i,v in enumerate(values):coords.extend((20+i*(w-40)/(len(values)-1),h-20-(v-lo)*(h-40)/span))
    chart.create_line(*coords,fill="#54dfb1",width=2)
    chart.create_text(20,10,anchor="nw",fill="#e5edf7",text=f"Son işlemler net K/Z: {values[-1]:.2f} USDT")
table=ttk.Treeview(positions,columns=("venue","market","side","entry","qty","Net K/Z"),show="headings",height=5)
for col in table["columns"]:
    table.heading(col,text=col);table.column(col,width=60,minwidth=30)
table.pack(fill="both",expand=True,padx=2,pady=2)
ttk.Label(root,textvariable=status).pack(pady=10)
def close():
    control(0)
    # Worker remains running to protect existing paper positions.
    root.destroy()
root.protocol("WM_DELETE_WINDOW",close)
def schedule_update():
    global update_pending
    if update_pending:return
    update_pending=True
    apply_update()
def apply_update():
    global update_pending
    try:
        with sqlite3.connect(DB,timeout=2) as db:
            db.execute("BEGIN IMMEDIATE")
            active=db.execute("SELECT active FROM multi_control WHERE id=1").fetchone()[0]
            count=db.execute("SELECT COUNT(*) FROM multi_positions").fetchone()[0]
            if count:
                status.set("Yeni sürüm hazır • açık pozisyonların kapanması bekleniyor")
                root.after(15000,apply_update);return
            db.execute("UPDATE multi_control SET active=0 WHERE id=1")
        if worker is not None and worker.poll() is None:
            worker.terminate()
            try:worker.wait(timeout=5)
            except subprocess.TimeoutExpired:
                status.set("Güncelleme ertelendi: motor durmadı")
                update_pending=False;return
        env=os.environ.copy()
        env["AIONEX_RESUME"]=str(int(bool(active and worker is not None)))
        subprocess.Popen(["cmd.exe","/c",str(ROOT/"AIONEX-Desktop.bat")],cwd=ROOT,env=env)
        root.destroy()
    except Exception as e:
        status.set("Güncelleme ertelendi: "+type(e).__name__)
        update_pending=False
def supervise():
    if not update_pending:
        try:
            with sqlite3.connect(DB,timeout=1) as db:
                active=db.execute("SELECT active FROM multi_control WHERE id=1").fetchone()[0]
                count=db.execute("SELECT COUNT(*) FROM multi_positions").fetchone()[0]
            if (active or count) and (worker is None or worker.poll() is not None):
                launch_worker()
        except Exception as e:status.set("Motor kontrolü: "+type(e).__name__)
    root.after(10000,supervise)
def periodic_update():
    update_check();root.after(60000,periodic_update)
refresh();periodic_update()
if os.environ.pop("AIONEX_RESUME","0")=="1":root.after(500,start)
root.after(1000,supervise)
root.mainloop()
