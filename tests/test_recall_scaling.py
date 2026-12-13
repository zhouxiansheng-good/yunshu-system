"""Bound peer comparisons without using noisy wall-clock time as a CI gate."""
import argparse
import unittest

from test_runtime import yunshu


class CountedKey(str):
    comparisons = 0
    __hash__ = str.__hash__

    def __eq__(self, other):
        type(self).comparisons += 1
        return str.__eq__(self, other)


class RecallScalingTests(unittest.TestCase):
    def test_many_distinct_rules_do_not_scan_all_peers_per_card(self):
        for status in ("active", "candidate"):
            with self.subTest(status=status):
                size = 500
                cards = {str(i): dict(id=str(i), key=CountedKey(f"rule-{i:04}"), scope="global",
                                     type="workflow", status=status, instruction="Preserve the source.",
                                     exceptions=["Respect current scope."], domains=[], triggers=["build"],
                                     exclude=[], evidence=[], expires_at=None) for i in range(size)}
                args = argparse.Namespace(query="build", project="p", domain=["software"],
                                          preferences=False, include_candidates=True, limit=size, offline=True)
                CountedKey.comparisons = 0
                result = yunshu.learn_recall(args, {"cards": cards})
                self.assertEqual(len(result["cards"]), size)
                self.assertEqual([c["id"] for c in result["cards"]], [str(i) for i in range(size)])
                self.assertEqual(result["conflicts"], [])
                self.assertTrue(all(c["exceptions"] == ["Respect current scope."] for c in result["cards"]))
                self.assertLess(CountedKey.comparisons, size * 20,
                                "Unrelated keys must not require pairwise comparisons")


if __name__ == "__main__":
    unittest.main()
