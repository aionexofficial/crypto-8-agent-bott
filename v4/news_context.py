import re,time
from urllib.request import Request
from v4.safe_http import urlopen
from defusedxml import ElementTree

POS={"approval","adoption","surge","rally","inflows","upgrade"}
NEG={"hack","exploit","lawsuit","ban","outflows","crash","liquidation"}
def sentiment(titles):
    scores=[]
    for title in titles:
        words=set(re.findall(r"[a-z]+",title.lower()))
        scores.append(len(words&POS)-len(words&NEG))
    return {"count":len(scores),"score":sum(scores)/len(scores) if scores else None}

def fetch():
    try:
        with urlopen(Request("https://www.coindesk.com/arc/outboundfeeds/rss/",headers={"User-Agent":"AIONEX-Paper/1.0"}),timeout=5) as response:
            root=ElementTree.fromstring(response.read(1000000))
        result=sentiment([x.text or "" for x in root.findall(".//item/title")][:30])
        return {**result,"ts":time.time(),"status":"research_only"}
    except Exception as e:
        return {"score":None,"count":0,"status":type(e).__name__}
