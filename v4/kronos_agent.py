"""Optional Kronos forecast worker. No order APIs; independent samples, not guarantees."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import math

STEP = 300_000
HORIZON = 24
PATHS = 100
CONTEXT = 512
COST = .0022  # existing paper fee + slippage, round trip
MODEL = "NeoQuasar/Kronos-small"
TOKENIZER = "NeoQuasar/Kronos-Tokenizer-base"


def mode():
    value = os.getenv("AIONEX_KRONOS_MODE", "off").lower()
    return value if value in ("off", "shadow", "paper_gate") else "off"


def validate(rows):
    rows = [list(r[:6]) for r in rows[-CONTEXT:]]
    if len(rows) < 200:
        raise ValueError("insufficient candle history")
    for i, r in enumerate(rows):
        if len(r) != 6 or not all(math.isfinite(float(x)) for x in r):
            raise ValueError("invalid candles")
        t,o,h,l,c,v = map(float,r)
        if not (0 < l <= min(o,c) <= max(o,c) <= h and v >= 0):
            raise ValueError("invalid OHLCV")
        if i and int(t)-int(rows[i-1][0]) != STEP:
            raise ValueError("non-contiguous candles")
    return rows


class Engine:
    def __init__(self):
        self.predictor = None

    def load(self):
        if self.predictor is not None:
            return
        import sys
        root = Path(os.environ.get("KRONOS_PATH", ".kronos-source")).resolve()
        if not (root / "model" / "kronos.py").is_file():
            raise RuntimeError("Kronos source not installed")
        sys.path.insert(0, str(root))
        from model import Kronos, KronosTokenizer, KronosPredictor
        tokenizer = KronosTokenizer.from_pretrained(TOKENIZER).eval()
        model = Kronos.from_pretrained(MODEL).eval()
        self.predictor = KronosPredictor(model, tokenizer, device=os.getenv("KRONOS_DEVICE", "cpu"), max_context=CONTEXT)

    def sample(self, rows, count=PATHS):
        import numpy as np
        import pandas as pd
        rows = validate(rows)
        self.load()
        arr = np.asarray(rows, dtype=float)
        df = pd.DataFrame(arr[:,1:6], columns=["open","high","low","close","volume"])
        df["amount"] = df.volume * df[["open","high","low","close"]].mean(axis=1)
        x = pd.Series(pd.to_datetime(arr[:,0].astype("int64"), unit="ms"))
        y = pd.Series(pd.date_range(x.iloc[-1]+pd.Timedelta(minutes=5), periods=HORIZON, freq="5min"))
        results = []
        # sample_count > 1 is averaged by Kronos. Repeat inputs instead.
        for start in range(0, count, 10):
            n = min(10, count-start)
            batch = self.predictor.predict_batch([df]*n,[x]*n,[y]*n,HORIZON,
                                                 sample_count=1,verbose=False)
            results.extend(d[["open","high","low","close"]].to_numpy() for d in batch)
        return np.asarray(results, dtype=float)


def summarize(paths, reference, candle, context):
    import numpy as np
    p = np.asarray(paths, dtype=float)
    if p.shape != (PATHS,HORIZON,4) or not np.isfinite(p).all() or (p<=0).any():
        raise ValueError("invalid forecast paths")
    o,h,l,c = (p[:,:,i] for i in range(4))
    h = np.maximum.reduce([h,o,c])
    l = np.minimum.reduce([l,o,c])
    sides = {}
    for side,d in (("LONG",1),("SHORT",-1)):
        target = reference*(1+d*.025)
        stop = reference*(1-d*.01)
        hits = stops = 0
        returns = []
        for hi,lo,cl in zip(h,l,c):
            ret = d*(cl[-1]/reference-1)
            for a,b in zip(hi,lo):
                stopped = b<=stop if d==1 else a>=stop
                won = a>=target if d==1 else b<=target
                # Intracandle ordering unknown: conservatively stop first.
                if stopped:
                    stops += 1; ret=-.01; break
                if won:
                    hits += 1; ret=.025; break
            returns.append(ret-COST)
        sides[side] = {"target_first": hits/PATHS, "stop_first": stops/PATHS,
                       "expected_net": float(np.mean(returns))}
    q = np.quantile(c,[.1,.5,.9],axis=0)
    up = float(np.mean(c[:,-1]>reference))
    direction = "LONG" if up>=.65 else "SHORT" if up<=.35 else "WAIT"
    width = float((q[2,-1]-q[0,-1])/reference)
    if width>.08: direction="WAIT"
    return {"status":"ready","model":MODEL,"candle":int(candle),"context":context,
            "paths":PATHS,"horizon":HORIZON,"interval":"5m","reference":reference,
            "p_up":up,"direction":direction,"sides":sides,
            "lower":q[0].tolist(),"median":q[1].tolist(),"upper":q[2].tolist(),
            "width":width,"mode":mode()}


def gate(report, side):
    """Only reduces/vetoes a pre-existing signal, never creates one."""
    if side not in ("LONG","SHORT") or report.get("status")!="ready" or report.get("direction")!=side:
        return 0.
    stats=report["sides"][side]
    if stats["expected_net"]<=0 or stats["target_first"]<.40 or stats["stop_first"]>=.35:
        return 0.
    return 1. if stats["target_first"]>=.60 else .5


class ForecastWorker:
    def __init__(self, engine=None):
        self.engine = engine or Engine()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kronos")
        self.lock = threading.Lock()
        self.job = None
        self.cache = {}
        self.revisit = set()

    def _forecast(self, rows):
        rows=validate(rows)
        p=self.engine.sample(rows)
        return summarize(p,float(rows[-1][4]),rows[-1][0],len(rows))

    def _collect(self):
        if self.job and self.job[1].done():
            key,future=self.job
            try:
                result=future.result()
            except Exception as e:
                result={"status":"error","error":type(e).__name__,"mode":mode(),"candle":key[2]}
            self.cache[key]=result
            self.revisit.add(key)
            self.job=None
        now=time.time()*1000
        self.cache={k:v for k,v in self.cache.items() if now-k[2]<2*STEP}
        self.revisit.intersection_update(self.cache)

    def ready_markets(self, venue):
        with self.lock:
            self._collect()
            found=[k for k in self.revisit if k[0]==venue]
            self.revisit.difference_update(found)
            return list(dict.fromkeys(k[1] for k in found))

    def request(self, venue, market, rows, side):
        if mode()=="off":
            return {"status":"off"}
        key=(venue,market,int(rows[-1][0]))
        with self.lock:
            self._collect()
            if key in self.cache:
                return dict(self.cache[key])
            if self.job:
                return {"status":"pending" if self.job[0]==key else "busy","mode":mode()}
            if side not in ("LONG","SHORT"):
                return {"status":"no_candidate","mode":mode()}
            self.job=(key,self.pool.submit(self._forecast,[list(r) for r in rows]))
            return {"status":"pending","mode":mode()}

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
