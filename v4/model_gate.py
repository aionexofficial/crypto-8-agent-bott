"""Research candidate evaluation; never automatically enables live orders."""
import math

def evaluate(candidate, incumbent=None):
    required=("trades","net_pnl","profit_factor","max_drawdown","out_of_sample")
    if any(k not in candidate for k in required): return False,"missing metrics"
    if candidate["out_of_sample"] is not True: return False,"independent test required"
    if not all(isinstance(candidate[k],(int,float)) and math.isfinite(candidate[k]) for k in required[:-1]): return False,"invalid metrics"
    if candidate["trades"]<100 or candidate["net_pnl"]<=0 or candidate["profit_factor"]<1.2 or not 0<=candidate["max_drawdown"]<=.05:
        return False,"risk or sample threshold"
    if incumbent is not None and candidate["net_pnl"]<=incumbent["net_pnl"]: return False,"incumbent not improved"
    return True,"eligible for paper shadow testing only"
