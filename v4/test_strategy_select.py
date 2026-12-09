import unittest
from .strategy_select import select
class StrategyTests(unittest.TestCase):
    def test_flat(self):
        self.assertEqual(select([100.]*250,[100.]*250)["decision"],"WAIT")
    def test_breakout(self):
        r=select([100+i*.1 for i in range(250)],[100.]*249+[300.])
        self.assertEqual((r["decision"],r["strategy"]),("LONG","breakout"))
    def test_short(self):
        r=select([150-i*.1 for i in range(250)],[100.]*249+[300.])
        self.assertEqual((r["decision"],r["strategy"]),("SHORT","breakout"))
