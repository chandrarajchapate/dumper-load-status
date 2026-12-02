import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai_model import LoadClassifier, CLASSES


class TestLoadClassifier(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clf = LoadClassifier()
        cls.capacity = 60000

    def test_classifies_empty(self):
        label, conf = self.clf.classify(0, self.capacity, 0)
        self.assertEqual(label, "EMPTY")
        self.assertGreater(conf, 0.5)

    def test_classifies_under_loaded(self):
        label, _ = self.clf.classify(18000, self.capacity, 22)
        self.assertEqual(label, "UNDER_LOADED")

    def test_classifies_optimal(self):
        label, _ = self.clf.classify(49000, self.capacity, 82)
        self.assertEqual(label, "OPTIMAL")

    def test_classifies_overloaded(self):
        label, _ = self.clf.classify(66000, self.capacity, 108)
        self.assertEqual(label, "OVERLOADED")

    def test_label_always_valid(self):
        for weight, fill in [(0, 0), (30000, 50), (55000, 90), (70000, 115)]:
            label, conf = self.clf.classify(weight, self.capacity, fill)
            self.assertIn(label, CLASSES)
            self.assertGreaterEqual(conf, 0.0)
            self.assertLessEqual(conf, 1.0)


if __name__ == "__main__":
    unittest.main()
