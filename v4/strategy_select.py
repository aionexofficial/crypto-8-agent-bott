"""Select a paper entry strategy without bypassing existing risk gates."""
from .futures_signal import consensus

def select(closes, volumes):
    result=consensus(closes,volumes)
    result["strategy"]="none"
    if result["decision"]=="WAIT": return result
    votes=result["votes"]
    direction=1 if result["decision"]=="LONG" else -1
    if votes["breakout"]==direction and votes["momentum"]==direction:
        result["strategy"]="breakout"
    elif votes["trend"]==direction and votes["macd"]==direction:
        result["strategy"]="trend"
    else:
        result["decision"]="WAIT"
        result["reason"]="No supported strategy confirmation"
    return result
