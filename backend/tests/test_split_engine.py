from datetime import datetime, timezone, timedelta
from unittest import TestCase

from app.services.split_engine import Rule, preview, validate_budget

T = datetime(2026, 1, 1, tzinfo=timezone.utc)


class SplitTests(TestCase):
    def test_brief(self):
        rules = [Rule("mother", 1, T, 10_000_000), Rule("brother", 2, T, 5_000_000),
                 Rule("savings", 3, T, 20_000_000), Rule("giving", 4, T, basis_points=1000)]
        plan = preview(60_000_000, rules)
        self.assertEqual(plan.remaining_kobo, 19_000_000)
        self.assertEqual(plan.allocations[-1].planned_kobo, 6_000_000)

    def test_priority_and_skip(self):
        rows = preview(100, [Rule("c", 3, T, 15), Rule("b", 2, T, 25),
                             Rule("a", 1, T, 80)]).allocations
        self.assertEqual([r.planned_kobo for r in rows], [80, 0, 15])
        self.assertEqual(rows[1].available_before_kobo, 20)
        self.assertEqual(rows[1].status, "skipped_insufficient_funds")

    def test_older_first(self):
        rules = [Rule("a", 1, T + timedelta(seconds=1), 60), Rule("z", 1, T, 60)]
        self.assertEqual(preview(100, rules).allocations[0].destination, "z")

    def test_paused(self):
        self.assertEqual(preview(100, [Rule("a", 1, T, 10, active=False)]).allocations, ())

    def test_rounding(self):
        rules = [Rule(k, 1, T, basis_points=5000) for k in "ab"]
        self.assertEqual(preview(101, rules).remaining_kobo, 1)
        self.assertEqual(preview(1, rules).allocations[0].status, "skipped_below_one_kobo")

    def test_manual_limit(self):
        rule = Rule("a", 1, T, basis_points=5000)
        row = preview(100, [rule], available_kobo=40).allocations[0]
        self.assertEqual((row.requested_kobo, row.planned_kobo), (50, 0))

    def test_duplicate(self):
        rule = Rule("a", 1, T, 1)
        with self.assertRaises(ValueError):
            preview(100, [rule, rule])

    def test_invalid(self):
        for value in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                Rule("a", 1, T, value)
        for args in [(0, 1, None), (11, 1, None), (1, 1, 5), (1, None, 10001)]:
            with self.assertRaises(ValueError):
                Rule("a", args[0], T, args[1], args[2])

    def test_budget(self):
        with self.assertRaises(ValueError):
            validate_budget(100, [Rule("a", 1, T, 101)])

    def test_conservation(self):
        rules = [Rule("a", 1, T, 75), Rule("b", 2, T, basis_points=3333)]
        for salary in range(1, 1001):
            plan = preview(salary, rules)
            self.assertGreaterEqual(plan.remaining_kobo, 0)
            self.assertEqual(sum(r.planned_kobo for r in plan.allocations)
                             + plan.remaining_kobo, salary)
