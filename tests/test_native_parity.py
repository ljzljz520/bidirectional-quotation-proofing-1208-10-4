"""Cross-check the C accelerator against the pure-Python implementation.

Runs hundreds of randomized bidirectional strings (Latin, Hebrew, digits,
punctuation and every explicit control) and asserts both engines produce
identical resolved levels, types and L2 visual order.  When the native
library is absent the test verifies the fallback reports unavailable.
"""

import random
import unittest

from bidiproof.bidi import ctype, _reorder_py
from bidiproof import bidi as bidi_mod
from bidiproof._native import bridge

ALPHABET = list("abcABC") + list("אבגדהוז") + list("0123456789") + \
    list(" .,!?-+$()") + list("⁪⁫⁬⁭⁮⁦⁧⁨⁩")


class NativeParityTests(unittest.TestCase):
    def test_fallback_flag_consistent(self):
        # If the .so is missing the bridge must simply report unavailable,
        # never raise; callers then use the Python functions directly.
        self.assertIsInstance(bridge.native_available(), bool)

    def test_randomized_parity(self):
        if not bridge.native_available():
            self.skipTest("native library not built")
        rng = random.Random(20261210)
        for trial in range(400):
            n = rng.randint(1, 24)
            text = "".join(rng.choice(ALPHABET) for _ in range(n))
            raw = [ctype(ch) for ch in text]
            base = bidi_mod.base_direction(text, raw)

            # C path
            c_lv, c_ty = bridge.explicit_then_resolve(text, raw, base)
            c_idx = bridge.reorder(c_lv, c_ty, 0, len(c_lv))

            # Python path
            p_lv, p_ty = bidi_mod.explicit_levels(text, base, raw)
            p_lv, p_ty = bidi_mod._resolve_from_explicit(
                text, p_lv, p_ty, base)
            p_idx = _reorder_py(p_lv, p_ty, 0, len(p_lv))

            self.assertEqual(c_ty, p_ty, f"types differ: {text!r}")
            self.assertEqual(c_lv, p_lv, f"levels differ: {text!r}")
            self.assertEqual(c_idx, p_idx, f"order differs: {text!r}")

    def test_controls_never_emit_cells(self):
        if not bridge.native_available():
            self.skipTest("native library not built")
        rng = random.Random(42)
        for _ in range(100):
            text = "".join(rng.choice(ALPHABET)
                           for _ in range(rng.randint(1, 20)))
            raw = [ctype(c) for c in text]
            base = bidi_mod.base_direction(text, raw)
            lv, ty = bridge.explicit_then_resolve(text, raw, base)
            idx = bridge.reorder(lv, ty, 0, len(lv))
            # BN (type 7) control characters must never appear in visual order
            self.assertTrue(all(ty[i] != 7 for i in idx))


if __name__ == "__main__":
    unittest.main()
