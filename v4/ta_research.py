import pandas as pd
import talib
import vectorbt as vbt

def indicators(frame):
    out=frame.copy()
    c=out["close"].astype(float)
    out["ema20"]=talib.EMA(c,timeperiod=20)
    out["ema50"]=talib.EMA(c,timeperiod=50)
    out["rsi"]=talib.RSI(c,timeperiod=14)
    return out

def backtest(frame):
    x=indicators(frame)
    entry=((x.ema20>x.ema50)&x.rsi.between(55,70)).shift(1,fill_value=False)
    exit=(x.ema20<x.ema50).shift(1,fill_value=False)
    return vbt.Portfolio.from_signals(x.close,entry,exit,init_cash=1000,fees=.0006,slippage=.0005,freq="5min")
