import unittest
from .market_context import regime,correlation,large_trades
from .news_context import sentiment
class ContextTests(unittest.TestCase):
    def test_regime(self):
        self.assertEqual(regime([100]*100),"RANGE")
        self.assertEqual(regime([100+i for i in range(100)]),"BULL")
        self.assertEqual(regime([200-i for i in range(100)]),"BEAR")
    def test_correlation(self):
        a=[100+i for i in range(60)]
        self.assertAlmostEqual(correlation(a,a),1)
        self.assertIsNone(correlation([100]*60,[100]*60))
    def test_large_trades(self):
        self.assertEqual(large_trades([{"price":100,"size":600,"side":"buy"}])["imbalance"],1)
    def test_sentiment(self):
        self.assertEqual(sentiment(["hack crash"])["score"],-2)
        self.assertIsNone(sentiment([])["score"])

    def test_walkforward(self):
        from .walkforward import walkforward
        result=walkforward([(100,100)]*1300)
        self.assertEqual(result["trades"],0)
        self.assertEqual(result["folds"][0]["status"],"no_trade")
