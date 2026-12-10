"""Nested directional quotes and caret/selection/copy linkage.

Two short nested-direction quotes are fed into a mixed manuscript:
  quote A - its closing instruction still missing its tail byte (open),
  quote B - fully marked while the column width is still the old value.
Logical caret position, physical selection and the copy outlet must all
follow the same stream state.
"""

import unittest

from bidiproof.stream import StreamEngine
from bidiproof.selection import drag_select
from bidiproof.layout import render
from bidiproof.bidi import LRI, RLI, PDI, RLE, PDF, base_direction

# closing PDI (U+2069) encodes to E2 81 A9
PDI_BYTES = PDI.encode("utf-8")
assert PDI_BYTES == b"\xe2\x81\xa9"


class NestedQuoteTests(unittest.TestCase):
    def test_open_quote_missing_tail_byte(self):
        eng = StreamEngine(columns=12)
        # quote A: RLI ... with PDI split so the final byte never arrives yet
        prefix = f"body {RLI}abc".encode("utf-8")
        eng.feed(prefix)
        eng.feed(PDI_BYTES[:2])          # incomplete closing instruction
        # partial trailing bytes decode to nothing
        self.assertTrue(eng.open_text.endswith("abc"))
        self.assertNotIn(PDI, eng.open_text)
        # unmatched RLI still raises the Latin run above the base level
        glyphs = eng.open_glyphs()
        base = base_direction(eng.open_text)
        levels = {g.logical_index: g.level for g in glyphs}
        latin = [li for li, lv in levels.items()
                 if eng.open_text[li] == "a"]
        self.assertTrue(all(levels[li] > base for li in latin))
        self.assertTrue(all(levels[li] % 2 == 0 for li in latin))  # RLI -> even

        # completing the byte must close the isolate cleanly
        eng.feed(PDI_BYTES[2:])
        self.assertIn(PDI, eng.logical_text)
        self.assertEqual(eng.cursor_logical_index(), len(eng.open_text))

    def test_completed_quote_at_old_width_survives_width_change(self):
        eng = StreamEngine(columns=6)
        payload = f"pre {LRI}abc{PDI} {RLI}עב{PDI} post".encode("utf-8")
        eng.feed(payload)
        old_glyphs = eng.open_glyphs()
        old_logical = "".join(g.text for g in sorted(
            old_glyphs, key=lambda g: g.logical_index))
        eng.set_width(10)
        new_glyphs = eng.open_glyphs()
        new_logical = "".join(g.text for g in sorted(
            new_glyphs, key=lambda g: g.logical_index))
        self.assertEqual(old_logical, new_logical)   # chars preserved
        # but wrapping differs
        self.assertNotEqual(
            sorted({g.row for g in old_glyphs}),
            sorted({g.row for g in new_glyphs}))

    def test_caret_physical_selection_and_copy_share_state(self):
        # render a document and check the three views over one nested quote
        text = f"z{LRI}abc{PDI}q"
        doc = render([text], columns=10, body_rows=5)
        para = doc.paragraphs[0]
        # select the isolate's Latin cells physically
        latin_glyphs = [g for g in para.glyphs if g.text in "abc"]
        self.assertEqual(len(latin_glyphs), 3)
        top = latin_glyphs[0]
        sel = drag_select(
            doc, (1, top.row, min(g.col for g in latin_glyphs)),
            (1, top.row, max(g.col for g in latin_glyphs)))
        # copy出口 returns logical order regardless of physical selection
        self.assertEqual(sel.copy_text(), "abc")
        self.assertEqual(sel.logical_order(), ["a", "b", "c"])

        # caret at logical end maps through the same glyph model
        eng = StreamEngine(columns=10)
        eng.feed(text.encode("utf-8"))
        self.assertEqual(eng.cursor_logical_index(), len(text))
        self.assertEqual(
            eng.cursor_logical_index(),
            max(g.logical_index for g in eng.open_glyphs()) + 1)

    def test_two_level_nesting_levels(self):
        text = f"x{LRI}{RLI}ab{PDI}{PDI}y"
        eng = StreamEngine(columns=12)
        eng.feed(text.encode("utf-8"))
        glyphs = eng.open_glyphs()
        lv = {g.logical_index: g.level for g in glyphs}
        a_idx = text.index("a")
        b_idx = text.index("b")
        # LRI (level 2) then inner RLI (level 3); L chars flip to even 4
        self.assertEqual(lv[a_idx], 4)
        self.assertEqual(lv[b_idx], 4)
        # outer isolate content sits on the even LRI level
        outer = [g for g in glyphs if g.text == "x"]
        self.assertTrue(all(g.level == 0 for g in outer))


if __name__ == "__main__":
    unittest.main()
