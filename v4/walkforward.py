import argparse,csv,json
from .optimizer import optimize,evaluate

def walkforward(rows,train=1000,test=300):
    if len(rows)<train+test: raise ValueError("Insufficient candles")
    results=[]
    for start in range(0,len(rows)-train-test+1,test):
        history=rows[start:start+train]
        model=optimize(history)
        if model["status"]!="candidate":
            results.append({"start":start+train,"status":"no_trade"})
            continue
        block=rows[start:start+train+test]
        result=evaluate(block,train,len(block),model["stop"],model["target"],model["threshold"])
        results.append({"start":start+train,"status":"tested",**result})
    return {"folds":results,"net_pnl":sum(x.get("pnl",0) for x in results),"trades":sum(x.get("trades",0) for x in results),"model":"offline close-price approximation"}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("csv",help="Chronological CSV: timestamp,close,volume")
    args=p.parse_args()
    with open(args.csv,newline="") as f:
        data=list(csv.DictReader(f))
    times=[int(x["timestamp"]) for x in data]
    if any(b<=a for a,b in zip(times,times[1:])): raise ValueError("Timestamps must strictly increase")
    rows=[(float(x["close"]),float(x["volume"])) for x in data]
    print(json.dumps(walkforward(rows),indent=2))
if __name__=="__main__": main()
