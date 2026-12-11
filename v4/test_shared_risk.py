import sqlite3,unittest
from .shared_risk import init,reserve,settle,mark
class SharedRiskTests(unittest.TestCase):
    def test_limits(self):
        with sqlite3.connect(":memory:") as db:
            init(db)
            self.assertTrue(reserve(db,"bitget","BTCUSDT",100,20))
            self.assertFalse(reserve(db,"okx","BTCUSDT",100,20))
            self.assertTrue(reserve(db,"okx","ETHUSDT",100,20))
            self.assertTrue(reserve(db,"bybit","SOLUSDT",100,20))
            for i in range(12):
                self.assertTrue(reserve(db,"bybit",f"TEST{i}",100,20))
            self.assertFalse(reserve(db,"bybit","XRPUSDT",10,2))
            self.assertTrue(settle(db,"bitget","BTCUSDT",-251))
            self.assertFalse(settle(db,"bitget","BTCUSDT",-251))
            self.assertFalse(reserve(db,"okx","XRPUSDT",10,2))
    def test_unrealized(self):
        import time
        with sqlite3.connect(":memory:") as db:
            init(db)
            self.assertTrue(reserve(db,"bitget","BTCUSDT",100,20))
            self.assertTrue(mark(db,"bitget","BTCUSDT",-251,time.time()))
            self.assertFalse(reserve(db,"okx","ETHUSDT",10,2))
            self.assertFalse(mark(db,"bitget","BTCUSDT",0,time.time()-60))
