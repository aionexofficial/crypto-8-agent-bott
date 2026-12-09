import unittest,sqlite3
from .adaptive import estimate,assess
from .futures_runner import init

class AdaptiveTests(unittest.TestCase):
    def test_cold_start(self):
        self.assertEqual(estimate([-1]*19)["factor"],1)
    def test_losses(self):
        self.assertEqual(estimate([-1]*20)["factor"],.5)
        self.assertEqual(estimate([-1]*40)["factor"],.25)
    def test_no_risk_increase(self):
        self.assertEqual(estimate([5]*100)["factor"],1)
    def test_future_and_old_data_excluded(self):
        db=sqlite3.connect(":memory:")
        init(db)
        now=4000000
        db.executemany("INSERT INTO futures_trades VALUES(?,?,?,?,?)",[(now+1,"BTCUSDT","LONG","STOP",-1)]*40+[(0,"BTCUSDT","LONG","STOP",-1)]*40)
        self.assertEqual(assess(db,"BTCUSDT","LONG",now)["factor"],1)
        db.close()
