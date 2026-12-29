import unittest
from itertools import product

from unique_exams.selection import sample_choices


class TestSelection(unittest.TestCase):
    def test_every_combination_once_at_capacity(self):
        versions = sample_choices([2, 1, 3], 6)
        self.assertCountEqual(
            [tuple(version) for version in versions],
            product(range(2), range(1), range(3)),
        )

    def test_partial_batch_from_large_pool(self):
        versions = sample_choices([10] * 9, 100)
        self.assertEqual(len(versions), 100)
        self.assertEqual(len({tuple(version) for version in versions}), 100)
        for version in versions:
            self.assertEqual(len(version), 9)
            self.assertTrue(all(0 <= index < 10 for index in version))

    def test_over_capacity_reports_the_limit(self):
        with self.assertRaisesRegex(ValueError, "6 distinct"):
            sample_choices([2, 3], 7)

    def test_no_alternatives(self):
        for sizes in ([], [2, 0]):
            with self.subTest(sizes=sizes), self.assertRaises(ValueError):
                sample_choices(sizes, 1)
