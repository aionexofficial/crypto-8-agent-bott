import os,time,sqlite3,json,subprocess
from pathlib import Path
import streamlit as st
REPO="https://github.com/aionexofficial/crypto-8-agent-bott"
@st.cache_data(ttl=60,show_spinner=False)
def revision():
    try:
        return subprocess.check_output(["git","rev-parse","HEAD"],cwd=Path(__file__).parent,timeout=3,text=True).strip()
    except Exception:return os.getenv("GIT_COMMIT","")
@st.fragment(run_every=10)
def status_panel():
    st.subheader("AIONEX • Sistem merkezi")
    sha=revision()
    st.caption("GitHub sürümü: "+(sha[:12] if sha else "Çalışan sürüm kimliği alınamadı"))
    st.markdown("[Kaynak kod]("+REPO+") · [Otomatik testler]("+REPO+"/actions)")
    if sha:st.markdown("[Çalışan commit]("+REPO+"/commit/"+sha+")")
    st.caption("GitHub'a bağlı Streamlit dağıtımı yeni commitleri yeniden dağıtır. Yenileme anlık olmayabilir.")
    path=Path(os.getenv("MULTI_PAPER_DB","multi-paper.sqlite"))
    if not path.is_file():
        st.info("Çoklu borsa motorunun veritabanı bu sunucuda bağlı değil. Mevcut Bitget paneli ayrı çalışır.")
    else:
        try:
            from v4.shared_risk import marked_equity
            with sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2) as db:
                equity,peak,halted=db.execute("SELECT equity,peak,halted FROM shared_account WHERE id=1").fetchone()
                marked=marked_equity(db,equity)
                a,b,c=st.columns(3)
                a.metric("Sanal sermaye",f"{equity:.2f} USDT")
                b.metric("Anlık değer",f"{marked:.2f} USDT" if marked is not None else "Veri eski")
                c.metric("Risk kilidi","Kilitli" if halted else "Açık")
                for title,sql in [("Açık pozisyonlar","SELECT * FROM multi_positions"),("Son işlemler","SELECT * FROM multi_trades ORDER BY ts DESC LIMIT 100")]:
                    st.write(title)
                    cur=db.execute(sql);st.dataframe([dict(zip([x[0] for x in cur.description],row)) for row in cur.fetchall()],hide_index=True)
        except Exception as e:st.warning("Motor verisi: "+type(e).__name__)
    report=Path(os.getenv("AI_REPORT","data/models/report.json"))
    with st.expander("AI araştırma ve eğitim"):
        if report.is_file():
            try:
                data=json.loads(report.read_text());st.caption("Rapor yaşı: "+str(round(time.time()-data["ts"]))+" saniye");st.json(data)
            except Exception as e:st.warning(type(e).__name__)
        else:st.info("Eğitim raporu henüz bu sunucuda bulunmuyor.")
