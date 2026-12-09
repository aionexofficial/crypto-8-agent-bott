from freqtrade.strategy import IStrategy
import talib.abstract as ta
from pandas import DataFrame

class AionexPaper(IStrategy):
    INTERFACE_VERSION = 3
    can_short = True
    timeframe = "5m"
    startup_candle_count = 100
    minimal_roi = {"0": 0.025}
    stoploss = -0.01
    trailing_stop = True
    trailing_stop_positive = 0.006
    trailing_stop_positive_offset = 0.012
    trailing_only_offset_is_reached = True
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["ema20"] = ta.EMA(dataframe, timeperiod=20)
        dataframe["ema50"] = ta.EMA(dataframe, timeperiod=50)
        dataframe["rsi"] = ta.RSI(dataframe)
        dataframe["volume_mean"] = dataframe["volume"].rolling(20).mean().shift(1)
        return dataframe
    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        liquid = (dataframe.volume > 1.5 * dataframe.volume_mean) & (dataframe.volume > 0)
        dataframe.loc[liquid & (dataframe.ema20 > dataframe.ema50) & dataframe.rsi.between(55, 70), "enter_long"] = 1
        dataframe.loc[liquid & (dataframe.ema20 < dataframe.ema50) & dataframe.rsi.between(30, 45), "enter_short"] = 1
        return dataframe
    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe.ema20 < dataframe.ema50) & (dataframe.volume > 0), "exit_long"] = 1
        dataframe.loc[(dataframe.ema20 > dataframe.ema50) & (dataframe.volume > 0), "exit_short"] = 1
        return dataframe
