import os
import unittest
from unittest.mock import patch
from .kronos_agent import validate, summarize, gate, PATHS, HORIZON, ForecastWorker
from .kronos_backtest import bootstrap, result

class KronosTests(unittest.TestCase):
    def setUp(self):
        self.rows=[[i*300000,100,101,99,100,1] for i in range(512)]

    def test_validate(self):
        self.assertEqual(len(validate(self.rows)),512)
        with self.assertRaises(ValueError): validate(self.rows[:-2]+self.rows[-1:])

    def test_independent_paths_and_gate(self):
        paths=[[[100,103,100,103]]*HORIZON for _ in range(PATHS)]
        r=summarize(paths,100,123,512)
        self.assertEqual(r["p_up"],1)
        self.assertEqual(r["sides"]["LONG"]["target_first"],1)
        self.assertEqual(gate(r,"LONG"),1)
        self.assertEqual(gate(r,"SHORT"),0)
        self.assertEqual(gate({"status":"pending"},"LONG"),0)

    def test_same_candle_stop_first(self):
        paths=[[[100,103,98,103]]*HORIZON for _ in range(PATHS)]
        r=summarize(paths,100,123,512)
        self.assertEqual(r["sides"]["LONG"]["stop_first"],1)
        self.assertEqual(gate(r,"LONG"),0)
        self.assertLess(result([[0,100,103,98,103,1]],"LONG",100),0)

    def test_bootstrap(self):
        self.assertEqual(bootstrap(self.rows,42),bootstrap(self.rows,42))
        self.assertEqual(len(bootstrap(self.rows,42)),PATHS)

    def test_disabled_no_model(self):
        w=ForecastWorker()
        try:
            with patch.dict(os.environ,{"AIONEX_KRONOS_MODE":"off"}):
                self.assertEqual(w.request("bitget","BTC",self.rows,"LONG"),{"status":"off"})
        finally: w.close()

    def test_paper_size_factor_preserves_risk_checks(self):
        import sqlite3,time
        from .multi_paper import init,process
        with sqlite3.connect(":memory:") as db:
            init(db)
            now=time.time()
            book={"timestamp":now*1000,"asks":[[100.01,100]],"bids":[[100,100]]}
            args=(db,"bitget","BTC/USDT:USDT","BTC",100,100.01,now,"LONG",1,book)
            self.assertEqual(process(*args,size_factor=0),"forecast gate")
            self.assertEqual(process(*args,size_factor=.5),"LONG")
            self.assertAlmostEqual(db.execute("SELECT notional FROM shared_positions").fetchone()[0],50.)
