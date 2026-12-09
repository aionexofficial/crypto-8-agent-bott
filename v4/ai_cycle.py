"""Research scheduler; candidates never automatically place trades."""
import argparse,json,sqlite3,time,os,math
from pathlib import Path
from .neural_train import train,features
from .strategy_select import select
from .model_gate import evaluate
from .news_context import fetch

def compare(rows,model):
    c,v=zip(*rows)
    start=max(200,int((len(c)-36)*.8)+24)
    reports={}
    for name in ("consensus","neural"):
        equity=peak=1000.;dd=0.;pnls=[]
        for i in range(start,len(c)-12,12):
            if name=="neural": side=int(model.predict([features(c,v,i)])[0])
            else: side={"LONG":1,"SHORT":-1,"WAIT":0}[select(c[max(0,i-249):i+1],v[max(0,i-249):i+1])["decision"]]
            if not side: continue
            pnl=100*(side*(c[i+12]/c[i]-1)-.0022)
            pnls.append(pnl);equity+=pnl;peak=max(peak,equity);dd=max(dd,1-equity/peak)
        wins=sum(x for x in pnls if x>0);loss=-sum(x for x in pnls if x<0)
        reports[name]={"trades":len(pnls),"net_pnl":sum(pnls),"profit_factor":wins/loss if loss else 0,"max_drawdown":dd,"out_of_sample":True}
    return reports

def cycle(db,out):
    import joblib
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    results={}
    for (symbol,) in db.execute("SELECT symbol FROM ai_candles GROUP BY symbol HAVING COUNT(*)>=1500").fetchall():
        try:
            raw=db.execute("SELECT ts,close,volume FROM ai_candles WHERE symbol=? ORDER BY ts DESC LIMIT 20000",(symbol,)).fetchall()[::-1]
            # Use only the latest uninterrupted sequence.
            start=0
            for i in range(1,len(raw)):
                if raw[i][0]-raw[i-1][0]!=300000:start=i
            rows=[(c,v) for _,c,v in raw[start:]]
            if len(rows)<1500:continue
            model,metrics=train(rows)
            scores=compare(rows,model)
            ok,reason=evaluate(scores["neural"],scores["consensus"])
            safe="".join(x for x in symbol if x.isalnum())
            target=out/(safe+".joblib")
            temp=out/(safe+".tmp")
            joblib.dump(model,temp);os.replace(temp,target)
            results[symbol]={"training":metrics,"comparison":scores,"shadow_eligible":ok,"reason":reason}
        except Exception as e:results[symbol]={"error":type(e).__name__+": "+str(e)[:120]}
    report={"ts":time.time(),"models":results,"news":fetch(),"mode":"research_only"}
    temp=out/"report.tmp";temp.write_text(json.dumps(report),encoding="utf-8");os.replace(temp,out/"report.json")
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",default="ai-research.sqlite");p.add_argument("--out",default="data/models");p.add_argument("--once",action="store_true");a=p.parse_args()
    while True:
        try:
            with sqlite3.connect(a.db) as db: print(json.dumps(cycle(db,a.out)),flush=True)
        except Exception as e:print(type(e).__name__,str(e)[:120],flush=True)
        if a.once:break
        time.sleep(21600)
if __name__=="__main__":main()
