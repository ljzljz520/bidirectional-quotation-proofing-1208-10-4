"""Throughput: lay out 100,000 short lines on a single core under 1.4 s.

The timing covers the full per-line pipeline (bidi resolution + level
reorder), which is the work a proofing session repeats for every line.
The assertion is generous enough for a busy CI box but enforces the
stated single-core budget.
"""

import os
import time
import unittest

from bidiproof.bidi import base_direction, resolve_levels, reorder

N_LINES = 100_000
BUDGET_SECONDS = 1.4

LINES = [
    "abc אבג 12",
    "שלום world 34",
    "mixed עברית 7!",
    "a⁦abc⁩b",
    "12.34 דבר",
]
# explicit controls that occupy no physical cell, per line template
NON_CELL = {"⁦", "⁩"}


def _layout_all(lines):
    total = 0
    for text in lines:
        base = base_direction(text)
        levels, types = resolve_levels(text, base)
        total += len(reorder(levels[:], types))
    return total


class PerformanceTests(unittest.TestCase):
    def test_100k_short_lines_under_budget(self):
        workload = [LINES[i % len(LINES)] for i in range(N_LINES)]
        # warm up caches (bidi type table) outside the timed region
        _layout_all(workload[:1000])

        start = time.perf_counter()
        total = _layout_all(workload)
        elapsed = time.perf_counter() - start

        expected = sum(1 for t in workload for ch in t if ch not in NON_CELL)
        self.assertEqual(total, expected)
        print(f"\n100k lines: {elapsed:.3f}s "
              f"({N_LINES / elapsed:,.0f} lines/s), glyphs={total}")
        self.assertLessEqual(
            elapsed, BUDGET_SECONDS,
            f"{elapsed:.3f}s exceeded {BUDGET_SECONDS}s single-core budget")


if __name__ == "__main__":
    unittest.main()
