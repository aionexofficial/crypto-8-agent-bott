import unittest
from .execution import atr_stop,book_fill
from .margin import liquidation,funding,leverage
class ExecutionTests(unittest.TestCase):
    def test_book(self):
        self.assertAlmostEqual(book_fill([[100,1],[101,1]],2),100.5)
        self.assertIsNone(book_fill([[100,1]],2))
    def test_atr(self):
        self.assertEqual(atr_stop([[0,100,100,100,100]]*20),.005)
        self.assertEqual(atr_stop([[0,100,110,90,100]]*20),.01)
    def test_margin(self):
        self.assertTrue(liquidation("LONG",100,1,10,90))
        self.assertTrue(liquidation("SHORT",100,1,10,110))
        self.assertAlmostEqual(funding("LONG",1,100,.0001),.01)
        self.assertAlmostEqual(funding("SHORT",1,100,.0001),-.01)
        self.assertEqual(leverage([100]*30,6),10)
