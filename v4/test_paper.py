import unittest
from dataclasses import replace
from .risk import Snapshot, evaluate
from .paper import Paper

GOOD=Snapshot(True,True,True,True,.10,3,3.5,.01,1)

class Tests(unittest.TestCase):
    def test_gate(self):
        self.assertEqual(evaluate(GOOD,1000,0,0)[:2],(True,10))
        for bad in (replace(GOOD,mint_revoked=False),replace(GOOD,sniper_share=.2),
                    replace(GOOD,age_seconds=3),replace(GOOD,smart_wallets=2),
                    replace(GOOD,volume_ratio=2),replace(GOOD,slippage=.03)):
            self.assertFalse(evaluate(bad,1000,0,0)[0])
        self.assertFalse(evaluate(GOOD,1000,30,0)[0])
        self.assertFalse(evaluate(GOOD,1000,0,50)[0])
    def test_ledger(self):
        p=Paper(":memory:")
        self.addCleanup(p.db.close)
        self.assertTrue(p.enter("synthetic",GOOD,1))
        self.assertFalse(p.enter("synthetic",GOOD,1))
        self.assertEqual(p.mark("synthetic",1.5,executable=True),"paper exit")
        self.assertEqual(p.mark("synthetic",.5,executable=False),"exit unavailable; entries halted")
        self.assertFalse(p.enter("other",GOOD,1))
        self.assertEqual(p.mark("synthetic",.5,executable=True,danger=True),"paper exit")
        self.assertEqual(p.db.execute("SELECT COUNT(*) FROM positions").fetchone()[0],0)

if __name__=="__main__":
    unittest.main()
