"""Research only: no exchange orders or position sizing."""
import math
from statistics import median, mean

def fit(returns):
    values=[float(x) for x in returns]
    if len(values)<100 or not all(math.isfinite(x) for x in values):
        raise ValueError("At least 100 finite same-horizon returns required")
    mu=median(values)
    b=mean(abs(x-mu) for x in values)
    if b<=0:raise ValueError("Degenerate distribution")
    return mu,b

def probability_above(spot,strike,mu,b):
    if not all(math.isfinite(x) for x in (spot,strike,mu,b)) or min(spot,strike,b)<=0:
        raise ValueError("Invalid parameters")
    k=math.log(strike/spot)
    return .5*math.exp(-(k-mu)/b) if k>=mu else 1-.5*math.exp((k-mu)/b)

def evaluate(prices,window=200):
    if window<100:raise ValueError("Window too short")
    prices=list(map(float,prices))
    if len(prices)<window+2 or any(not math.isfinite(x) or x<=0 for x in prices):
        raise ValueError("Invalid price history")
    returns=[math.log(b/a) for a,b in zip(prices,prices[1:])]
    errors=[]
    for i in range(window,len(returns)):
        try:mu,b=fit(returns[i-window:i])
        except ValueError:continue
        p=probability_above(prices[i],prices[i],mu,b)
        errors.append((p-float(returns[i]>0))**2)
    return {"samples":len(errors),"brier":mean(errors) if errors else None,"mode":"research_only"}
