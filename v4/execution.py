import math

def atr_stop(candles):
    if len(candles)<15: return .01
    ranges=[]
    for previous,current in zip(candles[-15:-1],candles[-14:]):
        high,low,close=float(current[2]),float(current[3]),float(previous[4])
        ranges.append(max(high-low,abs(high-close),abs(low-close)))
    price=float(candles[-1][4])
    if price<=0 or not all(math.isfinite(x) for x in ranges): return .01
    return max(.005,min(.01,2*sum(ranges)/len(ranges)/price))

def book_fill(levels,quantity):
    if quantity<=0: raise ValueError("Invalid quantity")
    left=quantity
    cost=0.
    for price,size,*_ in levels:
        price,size=float(price),float(size)
        if not (math.isfinite(price) and math.isfinite(size) and price>0 and size>0): continue
        take=min(left,size)
        cost+=take*price
        left-=take
        if left<=1e-12: return cost/quantity
    return None
