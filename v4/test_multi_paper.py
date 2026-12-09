import sqlite3,time,unittest
from .multi_paper import init,process
class MultiPaperTests(unittest.TestCase):
    def test_execution(self):
        with sqlite3.connect(":memory:") as db:
            init(db)
            now=time.time()
            book={"timestamp":now*1000,"asks":[[100.01,100]],"bids":[[100,100]]}
            self.assertEqual(process(db,"bitget","BTC/USDT:USDT","BTC",100,100.01,now,"LONG",1),"missing fresh depth")
            self.assertEqual(process(db,"bitget","BTC/USDT:USDT","BTC",100,100.01,now,"LONG",1,book),"LONG")
            self.assertEqual(process(db,"okx","BTC/USDT:USDT","BTC",100,100.01,now,"LONG",1,book),"duplicate coin")
            self.assertEqual(process(db,"bitget","BTC/USDT:USDT","BTC",98,98.01,time.time()),"STOP")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM multi_positions").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM multi_trades").fetchone()[0],1)
            self.assertLess(db.execute("SELECT equity FROM shared_account").fetchone()[0],1000)
