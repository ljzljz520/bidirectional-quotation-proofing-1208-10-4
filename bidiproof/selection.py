"""On-press hit testing and rectangular drag selection.

Coordinates are (page_number, row, col).  Page-number footer cells are
explicitly outside the selectable body region: a rectangle that reaches
the footer row contributes no selection there.
"""

from dataclasses import dataclass

from .layout import Document, Glyph, Page


@dataclass(slots=True)
class Selection:
    glyphs: list[Glyph]

    def copy_text(self) -> str:
        """What the copy buffer must contain: logical order, raw codepoints."""
        ordered = sorted(self.glyphs, key=lambda g: (g.paragraph, g.logical_index))
        return "".join(g.text for g in ordered)

    def logical_order(self) -> list[str]:
        ordered = sorted(self.glyphs, key=lambda g: (g.paragraph, g.logical_index))
        return [g.text for g in ordered]

    def physical_order(self) -> list[str]:
        ordered = sorted(self.glyphs, key=lambda g: (g.page, g.row, g.col))
        return [g.text for g in ordered]

    def positions(self) -> list[str]:
        return [g.visual for g in sorted(
            self.glyphs, key=lambda g: (g.page, g.row, g.col))]


def hit_test(doc: Document, page_number: int, row: int, col: int):
    """Return the glyph under a press point, or None (including on page no.)."""
    page = doc.page_by_number(page_number)
    if page is None or row < 0 or row >= page.body_rows:
        return None
    if not (0 <= col < page.columns):
        return None
    return page.rows[row][col]


def drag_select(doc: Document, a, b) -> Selection:
    """Select every body glyph whose cell center lies in rectangle a..b.

    a/b are (page_number, row, col); page order dominates row order.
    Footer cells (row == body_rows) can never be selected.
    """
    (p1, r1, c1), (p2, r2, c2) = a, b
    if (p1, r1, c1) > (p2, r2, c2):
        (p1, r1, c1), (p2, r2, c2) = (p2, r2, c2), (p1, r1, c2)

    chosen: list[Glyph] = []
    for page in doc.pages:
        if not (p1 <= page.number <= p2):
            continue
        r_lo = r1 if page.number == p1 else 0
        r_hi = r2 if page.number == p2 else page.body_rows - 1
        r_hi = min(r_hi, page.body_rows - 1)
        c_lo = c1 if page.number == p1 else 0
        c_hi = c2 if page.number == p2 else page.columns - 1
        for r in range(max(0, r_lo), r_hi + 1):
            line = page.rows[r]
            for c in range(max(0, c_lo), min(page.columns - 1, c_hi) + 1):
                g = line[c]
                if g is not None:
                    chosen.append(g)
    return Selection(chosen)
