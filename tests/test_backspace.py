"""Backspacing a direction declaration: both result views must update.

Two distinct outcomes are checked (not just whole-paragraph forwarding):
  1. remove the opening declaration -> the nested run drops its override
  2. remove the closing declaration -> the run stays open to the caret
Each case asserts BOTH the copy出口 (logical) and the physical selection
(view) change together.
"""

import unittest

from bidiproof.stream import StreamEngine
from bidiproof.bidi import RLE, PDF, LRI, PDI, RLI, resolve_levels, base_direction


class BackspaceDeclarationTests(unittest.TestCase):
    def _physical(self, eng):
        return eng.open_visual_string()

    def test_backspace_opening_declaration_removes_override(self):
        eng = StreamEngine(columns=12)
        eng.feed(f"x{RLE}abc".encode("utf-8"))   # no closing PDF yet
        before_logical = eng.open_text
        before_physical = self._physical(eng)

        # backspace only removes 'c' first; walk back to the opener
        removed = eng.backspace()
        self.assertEqual(removed, "c")
        eng.backspace(); eng.backspace()          # remove 'b','a'
        opener = eng.backspace()
        self.assertEqual(opener, RLE)

        self.assertNotIn(RLE, eng.open_text)
        self.assertEqual(eng.open_text, "x")
        # physical view recomputed without the override
        self.assertEqual(self._physical(eng), "x")
        self.assertNotEqual(self._physical(eng), before_physical)
        # logical caret follows
        self.assertEqual(eng.cursor_logical_index(), 1)

    def test_backspace_closing_declaration_leaves_run_open(self):
        eng = StreamEngine(columns=12)
        eng.feed(f"x{RLE}abc{PDF}y".encode("utf-8"))
        full_logical = eng.open_text
        closed_physical = self._physical(eng)

        removed = eng.backspace()                  # remove 'y'
        self.assertEqual(removed, "y")
        closer = eng.backspace()                   # remove the PDF
        self.assertEqual(closer, PDF)

        self.assertNotIn(PDF, eng.open_text)
        # the RLE is now unmatched: its run stays governed to end of stream
        levels, types = resolve_levels(
            eng.open_text, base_direction(eng.open_text))
        rle_pos = eng.open_text.index(RLE)
        # characters after the opener inherit the RLE level; the L chars
        # then flip (I2) onto a level strictly above the base
        tail = [i for i in range(rle_pos + 1, len(eng.open_text))
                if types[i] != 7]
        self.assertTrue(all(levels[i] > base_direction(eng.open_text)
                            for i in tail))
        self.assertTrue(all(levels[i] % 2 == 0 for i in tail))
        # both views reflect the new state
        self.assertNotEqual(self._physical(eng), closed_physical)
        self.assertEqual(eng.open_text, full_logical[:-2])

    def test_backspace_isolate_opener_and_closer(self):
        for opener, closer in ((LRI, PDI), (RLI, PDI)):
            eng = StreamEngine(columns=10)
            eng.feed(f"p{opener}ab{closer}q".encode("utf-8"))
            eng.backspace()                         # q
            self.assertEqual(eng.backspace(), closer)
            eng.backspace(); eng.backspace()        # b, a
            self.assertEqual(eng.backspace(), opener)
            self.assertEqual(eng.open_text, "p")

    def test_backspace_never_replays_whole_paragraph_only(self):
        # incremental edits must each change state by exactly one codepoint
        eng = StreamEngine(columns=10)
        eng.feed("אבג abc".encode("utf-8"))
        seen = [eng.open_text]
        while eng.open_text:
            eng.backspace()
            seen.append(eng.open_text)
        # strict one-codepoint shrinking chain, no jumps / no full resend
        for prev, nxt in zip(seen, seen[1:]):
            self.assertEqual(len(prev) - len(nxt), 1)
        self.assertEqual(seen[-1], "")
        self.assertIsNone(eng.backspace())

    def test_backspace_feeds_through_finalized_boundary(self):
        eng = StreamEngine(columns=10)
        eng.feed("one\ntwo".encode("utf-8"))
        self.assertEqual(eng.finalized, ["one"])
        ch = eng.backspace()
        self.assertEqual(ch, "o")
        self.assertEqual(eng.open_text, "tw")
        self.assertEqual(eng.finalized, ["one"])


if __name__ == "__main__":
    unittest.main()
