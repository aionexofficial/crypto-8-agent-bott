"""Rule-based agents, not eight independently trained neural models."""
import math
from .strategy_select import select
def assess(closes,volumes,news=None):
    result=select(closes,volumes)
    votes=result.get("votes",{})
    agents={k:votes.get(k,0) for k in ("trend","momentum","ema_alignment","macd","rsi","breakout")}
    agents["volume"]=int(result.get("volume_gate",False))
    agents["risk"]=int(result.get("volatility_gate",False))
    flags=[]
    if len(closes)>=25 and len(closes)==len(volumes) and all(math.isfinite(x) and x>0 for x in closes) and all(math.isfinite(x) and x>=0 for x in volumes):
        change=abs(closes[-1]/closes[-2]-1)
        baseline=sum(volumes[-25:-1])/24
        if change>.025 and baseline>0 and volumes[-1]>baseline*5: flags.append("abnormal price-volume spike")
    if flags:
        result["decision"]="WAIT"
        result["reason"]="abnormal market activity"
    return {**result,"agents":agents,"flags":flags,"news":news,"news_mode":"research_only"}
