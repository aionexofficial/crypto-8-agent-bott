import os, sqlite3
import streamlit as st
from v4.paper import Paper

st.set_page_config(page_title="AIONEX V4",layout="centered")
st.title("AIONEX V4 — Sanal işlem")
st.info("Gerçek emir yok. Canlı keşif ayrı monitor süreci gerektirir.")
path=os.environ.get("AIONEX_DB","paper_v4.sqlite")
p=Paper(path)
try:
    cash,halted=p.db.execute("SELECT cash,halted FROM account").fetchone()
    exposure=p.db.execute("SELECT COALESCE(SUM(cost),0) FROM positions").fetchone()[0]
    pnl=p.db.execute("SELECT COALESCE(SUM(pnl),0) FROM trades").fetchone()[0]
    st.metric("Sanal nakit (USD)",f"{cash:.2f}")
    st.metric("Gerçekleşmiş sanal K/Z (USD)",f"{pnl:.2f}")
    st.metric("Açık pozisyon maliyeti",f"{exposure:.2f}")
    st.write("Yeni girişler:", "Durduruldu" if halted else "Risk filtresine bağlı")
    if st.button("Yeni girişleri durdur"):
        p.halt()
        st.rerun()
    if st.button("Risk filtresine izin ver"):
        p.halt(False)
        st.rerun()
    if st.button("Yenile"):
        st.rerun()
    for title,sql in [
        ("İşlemler","SELECT * FROM trades ORDER BY id DESC LIMIT 100"),
        ("Coin gözlemleri","SELECT * FROM observations ORDER BY rowid DESC LIMIT 100"),
        ("Bağlantı hataları","SELECT * FROM errors ORDER BY rowid DESC LIMIT 20")]:
        st.subheader(title)
        try:
            cur=p.db.execute(sql)
            st.dataframe([dict(zip([c[0] for c in cur.description],r)) for r in cur.fetchall()])
        except sqlite3.OperationalError:
            st.caption("Henüz veri yok.")
finally:
    p.db.close()
