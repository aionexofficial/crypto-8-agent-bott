import random,math

def simulate(pnls,capital=1000.,runs=2000,block=5,seed=42):
    pnls=[float(p) for p in pnls]
    if len(pnls)<30 or not all(math.isfinite(p) for p in pnls): raise ValueError("At least 30 finite closed trade results required")
    if capital<=0 or not 1<=runs<=10000 or not 1<=block<=len(pnls): raise ValueError("Invalid simulation settings")
    rng=random.Random(seed); endings=[]; drawdowns=[]
    for _ in range(runs):
        sample=[]
        while len(sample)<len(pnls):
            start=rng.randrange(len(pnls)-block+1)
            sample.extend(pnls[start:start+block])
        balance=peak=capital; dd=0.
        for p in sample[:len(pnls)]:
            balance+=p; peak=max(peak,balance); dd=max(dd,(peak-balance)/peak)
            if balance<=0: break
        endings.append(balance); drawdowns.append(dd)
    endings.sort();drawdowns.sort()
    return {"runs":runs,"ending_equity_p05":endings[int(.05*(runs-1))],"median_equity":endings[runs//2],"drawdown_p95":drawdowns[int(.95*(runs-1))],"loss_probability":sum(x<capital for x in endings)/runs,"assumption":"historical absolute PnL block resampling; not a forecast"}
