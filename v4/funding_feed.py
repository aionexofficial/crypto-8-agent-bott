"""Read-only funding data. Rates are not execution or settlement records."""
import math
from .bitget_feed import request

def current(symbol):
    rows=request("current-fund-rate",symbol=symbol)
    row=next(x for x in rows if x["symbol"]==symbol)
    rate=float(row["fundingRate"])
    if not math.isfinite(rate): raise ValueError("Invalid funding rate")
    return {"symbol":symbol,"rate":rate,"next_time":int(row["nextUpdate"]),"interval_hours":int(row["fundingRateInterval"])}

def history(symbol):
    rows=request("history-fund-rate",symbol=symbol,pageSize="100")
    result={}
    for row in rows:
        rate=float(row["fundingRate"])
        ts=int(row["fundingTime"])
        if math.isfinite(rate) and ts>0: result[ts]=rate
    return sorted(result.items())
