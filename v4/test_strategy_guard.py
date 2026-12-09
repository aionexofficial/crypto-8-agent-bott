import sqlite3,unittest
from .strategy_guard import assess_strategy
class GuardTests(unittest.TestCase):
    def test_guard(self):
        db=sqlite3.connect(":memory:")
        db.execute("CREATE TABLE strategy_results(ts REAL,strategy TEXT,pnl REAL)")
        now=2000000
        self.assertEqual(assess_strategy(db,"trend",now)["factor"],1)
        db.executemany("INSERT INTO strategy_results VALUES(?,?,?)",[(now-i,"trend",-1) for i in range(30)])
        self.assertEqual(assess_strategy(db,"trend",now)["factor"],0)
        self.assertEqual(assess_strategy(db,"trend",now+86401)["factor"],.25)
        self.assertEqual(assess_strategy(db,"breakout",now)["factor"],1)
        db.close()
