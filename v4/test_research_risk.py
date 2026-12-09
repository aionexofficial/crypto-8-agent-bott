import unittest
from .model_gate import evaluate
from .monte_carlo import simulate
class ResearchRiskTests(unittest.TestCase):
    def test_gate(self):
        c=dict(trades=120,net_pnl=30,profit_factor=1.5,max_drawdown=.03,out_of_sample=True)
        self.assertTrue(evaluate(c)[0])
        self.assertFalse(evaluate(dict(c,trades=5))[0])
        self.assertFalse(evaluate(dict(c,out_of_sample=False))[0])
    def test_bootstrap(self):
        r=simulate([-1]*30,runs=20)
        self.assertEqual(r["ending_equity_p05"],970)
        self.assertEqual(r["loss_probability"],1)
        with self.assertRaises(ValueError): simulate([1])
