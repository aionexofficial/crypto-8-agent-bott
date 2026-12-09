import os, sqlite3
import streamlit as st
from v4.futures_runner import init
st.set_page_config(page_title="AIONEX Futures")
st.title("AIONEX Futures — PAPER")
st.caption("Sanal işlemler; gerçek emir gönderilmez. Ayrı runner gereklidir.")
db=sqlite3.connect(os.environ.get("AIONEX_DB","paper_v4.sqlite"),timeout=30)
try:
    init(db)
    cash,halted=db.execute("SELECT cash,halted FROM futures_account").fetchone()
    pnl=db.execute("SELECT COALESCE(SUM(pnl),0) FROM futures_trades").fetchone()[0]
    st.metric("Sanal nakit",f"{cash:.2f} USDT")
    st.metric("Kapanan işlemlerin net K/Z",f"{pnl:.2f} USDT")
    st.write("Yeni girişler:", "Duraklatıldı" if halted else "İzinli")
    if st.button("Yeni girişleri duraklat"):
        with db: db.execute("UPDATE futures_account SET halted=1")
        st.rerun()
    if st.button("Yeni girişlere izin ver"):
        with db: db.execute("UPDATE futures_account SET halted=0")
        st.rerun()
    if st.button("Yenile"): st.rerun()
    for title,sql in [("Açık pozisyonlar","SELECT * FROM futures_positions"),("Kapanan işlemler","SELECT * FROM futures_trades ORDER BY ts DESC LIMIT 100")]:
        st.subheader(title)
        cur=db.execute(sql)
        st.dataframe([dict(zip([c[0] for c in cur.description],r)) for r in cur.fetchall()])
finally: db.close()
