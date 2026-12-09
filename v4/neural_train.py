"""Offline research model; never sends orders or overrides risk controls."""
import argparse,csv,json
from pathlib import Path

def features(closes,volumes,i):
    p=closes[i]
    return [p/closes[i-k]-1 for k in (1,3,12,24)]+[volumes[i]/max(1e-12,sum(volumes[i-24:i])/24),sum(abs(closes[j]/closes[j-1]-1) for j in range(i-23,i+1))/24]

def train(rows):
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.neural_network import MLPClassifier
    from sklearn.metrics import balanced_accuracy_score
    c,v=zip(*rows)
    if len(c)<1500: raise ValueError("At least 1500 closed candles required")
    x=[];y=[]
    for i in range(24,len(c)-12):
        x.append(features(c,v,i))
        ret=c[i+12]/c[i]-1
        y.append(1 if ret>.003 else -1 if ret<-.003 else 0)
    split=int(len(x)*.8)
    model=make_pipeline(StandardScaler(),MLPClassifier(hidden_layer_sizes=(32,16,8),max_iter=300,random_state=42))
    model.fit(x[:split-12],y[:split-12])
    pred=model.predict(x[split:])
    score=float(balanced_accuracy_score(y[split:],pred))
    return model,{"balanced_accuracy":score,"test_samples":len(pred),"training_samples":split-12,"status":"research_only"}

def main():
    import joblib
    p=argparse.ArgumentParser()
    p.add_argument("csv");p.add_argument("--output",default="data/neural_candidate.joblib")
    a=p.parse_args()
    with open(a.csv,newline="") as f: rows=[(float(r["close"]),float(r["volume"])) for r in csv.DictReader(f)]
    model,report=train(rows)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    joblib.dump(model,out)
    print(json.dumps(report))
if __name__=="__main__": main()
