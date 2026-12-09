import unittest,math
from v4.laplace_research import fit,probability_above,evaluate
class LaplaceTests(unittest.TestCase):
    def test_tails(self):
        self.assertAlmostEqual(probability_above(100,100,0,.01),.5)
        self.assertAlmostEqual(probability_above(100,100*math.exp(.01),0,.01),.5/math.e)
        self.assertAlmostEqual(probability_above(100,100*math.exp(-.01),0,.01),1-.5/math.e)
    def test_fit(self):
        self.assertEqual(fit([-1,1]*50),(0,1))
        with self.assertRaises(ValueError):fit([0]*100)
    def test_evaluate(self):
        self.assertEqual(evaluate([100+math.sin(i) for i in range(250)])["samples"],49)
