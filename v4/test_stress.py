import unittest
from .stress import scenarios
class StressTests(unittest.TestCase):
    def test_scenarios(self):
        results=scenarios()
        self.assertIsNone(results[0]["blocked"])
        for case in results[1:]:
            self.assertIsNotNone(case["blocked"],case["scenario"])
