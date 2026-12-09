import tkinter as tk
from tkinter import ttk
import sqlite3,os,subprocess,threading,queue
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"AIONEX"
DATA.mkdir(parents=True,exist_ok=True)
DB=DATA/"multi-paper.sqlite"
from v4.multi_paper import init
from v4.shared_risk import marked_equity
with sqlite3.connect(DB) as db:init(db)
root=tk.Tk();root.title("AIONEX Desktop • PAPER");root.geometry("1050x650")
root.configure(bg="#101827")
status=tk.StringVar(value="Sanal işlem • gerçek emir yok")
balance=tk.StringVar();worker=None;messages=queue.Queue()
def control(active):
    with sqlite3.connect(DB,timeout=5) as db:db.execute("UPDATE multi_control SET active=? WHERE id=1",(active,))
def start():
    global worker
    control(1)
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
            messages.put("Sürüm "+local[:8]+(" • güncel" if local==remote else " • yeni sürüm mevcut; kontrollü yeniden başlatma gerekli"))
        except Exception as e:messages.put("Güncelleme kontrolü: "+type(e).__name__)
    threading.Thread(target=run,daemon=True).start()
def refresh():
    try:
        with sqlite3.connect(DB,timeout=1) as db:
            equity,peak,halted=db.execute("SELECT equity,peak,halted FROM shared_account").fetchone()
            marked=marked_equity(db,equity)
            active=db.execute("SELECT active FROM multi_control").fetchone()[0]
            balance.set(f"Sermaye {equity:.2f} USDT | Anlık {marked if marked is not None else 'veri eski'} | Risk {'KİLİTLİ' if halted else 'normal'} | {'Aktif' if active else 'Durdu'}")
            for item in table.get_children():table.delete(item)
            for row in db.execute("SELECT venue,market,side,entry,qty FROM multi_positions"):
                table.insert("", "end",values=(row[0],row[1],"LONG" if row[2]==1 else "SHORT",row[3],row[4]))
    except sqlite3.Error:pass
    while not messages.empty():status.set(messages.get())
    root.after(2000,refresh)
ttk.Label(root,text="AIONEX PRO • Desktop",font=("Segoe UI",24)).pack(pady=15)
ttk.Label(root,textvariable=balance).pack(pady=12)
bar=ttk.Frame(root);bar.pack(pady=10)
ttk.Button(bar,text="START",command=start).pack(side="left",padx=8)
ttk.Button(bar,text="STOP — yeni işlem",command=lambda:control(0)).pack(side="left",padx=8)
ttk.Button(bar,text="GitHub sürüm kontrolü",command=update_check).pack(side="left",padx=8)
table=ttk.Treeview(root,columns=("venue","market","side","entry","qty"),show="headings")
for col in table["columns"]:table.heading(col,text=col)
table.pack(fill="both",expand=True,padx=15,pady=15)
ttk.Label(root,textvariable=status).pack(pady=10)
def close():
    control(0)
    # Worker remains running to protect existing paper positions.
    root.destroy()
root.protocol("WM_DELETE_WINDOW",close)
refresh();update_check();root.mainloop()
