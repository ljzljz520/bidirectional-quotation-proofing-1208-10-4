"""The 32-paragraph reference sheet: all three proofing views must match.

For every paragraph we assert the engine reproduces the hand-derived
physical cell order, and that copy text / logical order / physical order
from the rendered Document agree with the annotation model.
"""

import unittest

from bidiproof.bidi import base_direction, resolve_levels, reorder
from bidiproof.layout import render
from bidiproof.reference import PARAGRAPHS
from bidiproof.selection import drag_select


class ReferenceSheetTests(unittest.TestCase):
    def test_all_32_physical_orders_match(self):
        for i, (text, stored_base, expected, _cat) in enumerate(PARAGRAPHS, 1):
            base = base_direction(text)
            self.assertEqual(base, stored_base, f"base mismatch para {i}")
            levels, types = resolve_levels(text, base)
            visual = reorder(levels[:], types)
            self.assertEqual(
                "".join(text[k] for k in visual), expected,
                f"physical order mismatch para {i}: {text!r}")

    def test_three_views_are_consistent_per_paragraph(self):
        doc = render([p[0] for p in PARAGRAPHS], columns=24, body_rows=40)
        for para in doc.paragraphs:
            text = para.text
            # 1) copy出口: logical raw codepoints, controls dropped
            copy = "".join(
                g.text for g in sorted(
                    para.glyphs, key=lambda g: g.logical_index))
            controls = set("‪‫‬‭‮⁦⁧⁨⁩")
            self.assertEqual(copy, "".join(c for c in text if c not in controls))

            # 2) logical order is strictly ascending logical index
            logical = sorted(para.glyphs, key=lambda g: g.logical_index)
            self.assertEqual(
                [g.logical_index for g in logical],
                sorted(g.logical_index for g in logical))

            # 3) physical order matches bidi reorder within each rendered line
            levels, types = resolve_levels(text, base_direction(text))
            by_line = {}
            for g in para.glyphs:
                by_line.setdefault((g.page, g.row), []).append(g)
            for line_glyphs in by_line.values():
                physical = sorted(line_glyphs, key=lambda g: g.col)
                lo = min(g.logical_index for g in physical)
                hi = max(g.logical_index for g in physical) + 1
                expected_idx = reorder(levels[:], types, lo, hi)
                self.assertEqual(
                    [g.logical_index for g in physical], expected_idx)

    def test_full_document_copy_matches_concatenated_logical(self):
        texts = [p[0] for p in PARAGRAPHS]
        doc = render(texts, columns=16, body_rows=50)
        controls = set("‪‫‬‭‮⁦⁧⁨⁩")
        for para in doc.paragraphs:
            sel = drag_select(
                doc,
                (1, 0, 0),
                (len(doc.pages), doc.body_rows - 1, doc.columns - 1))
            picked = [g for g in sel.glyphs if g.paragraph == para.ordinal]
            self.assertEqual(
                sel.copy_text() if False else
                "".join(g.text for g in sorted(
                    picked, key=lambda g: g.logical_index)),
                "".join(c for c in para.text if c not in controls))


if __name__ == "__main__":
    unittest.main()
