"""Page-number guard: a drag over a footer cell must never select it."""

import unittest

from bidiproof.layout import render
from bidiproof.reference import PARAGRAPHS, PAGE_GUARD_PARAGRAPH
from bidiproof.selection import drag_select, hit_test


class PageNumberGuardTests(unittest.TestCase):
    def setUp(self):
        self.texts = [p[0] for p in PARAGRAPHS] + [PAGE_GUARD_PARAGRAPH]
        self.doc = render(self.texts, columns=24, body_rows=12)

    def test_footer_cells_never_hit(self):
        for page in self.doc.pages:
            for r, c in page.page_number_cells:
                self.assertIsNone(hit_test(self.doc, page.number, r, c))

    def test_drag_including_footer_row_excludes_page_number(self):
        for page in self.doc.pages:
            fr = page.body_rows
            sel = drag_select(
                self.doc,
                (page.number, 0, 0),
                (page.number, fr, page.columns - 1))
            self.assertTrue(all(g.row < fr for g in sel.glyphs))
            # nothing from the footer string "[n]" leaks into copy text
            self.assertNotIn(f"[{page.number}]", sel.copy_text())

    def test_rtl_run_adjacent_to_footer_is_selectable_but_footer_not(self):
        last = self.doc.pages[-1]
        # find the lowest body glyph in the last used column region
        body_glyphs = [
            g for g in last.rows[last.body_rows - 1] if g is not None]
        if body_glyphs:
            g = body_glyphs[-1]
            self.assertIsNotNone(
                hit_test(self.doc, last.number, g.row, g.col))
        fr, fc = last.page_number_cells[0]
        self.assertIsNone(hit_test(self.doc, last.number, fr, fc))

    def test_rectangle_across_two_pages_keeps_footer_clear(self):
        if len(self.doc.pages) < 2:
            self.skipTest("need >=2 pages")
        sel = drag_select(
            self.doc,
            (1, 0, 0),
            (2, self.doc.body_rows, self.doc.columns - 1))
        for g in sel.glyphs:
            self.assertLess(g.row, self.doc.body_rows)


if __name__ == "__main__":
    unittest.main()
