import unittest
from .opportunity import rank,batch
class OpportunityTests(unittest.TestCase):
    def test_rank(self):
        rows=[dict(symbol="A",volume=1e8,bid=100,ask=100.01,change=.05),dict(symbol="B",volume=100,bid=100,ask=100.01,change=.05)]
        self.assertEqual([x[0] for x in rank(rows)],["A"])
    def test_rotation(self):
        symbols=tuple(str(i) for i in range(101))
        seen=set(); offset=0
        for _ in range(11):
            selected,offset=batch(symbols,[("0",1)],offset)
            seen.update(selected)
        self.assertEqual(seen,set(symbols))
