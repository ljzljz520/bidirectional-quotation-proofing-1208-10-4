"""Double-page spread layout with per-glyph physical positions.

Columns are fixed-width cells (one glyph per cell).  Paragraphs are
resolved independently; explicit bidi controls occupy no cells.  Page
numbers live in a dedicated footer row and are never part of the body
glyph stream, so body selections cannot drag them in.
"""

from dataclasses import dataclass

from .bidi import BN, base_direction, resolve_levels, reorder


@dataclass(slots=True)
class Glyph:
    text: str
    logical_index: int       # index within its paragraph
    paragraph: int           # paragraph ordinal in the document
    level: int
    page: int
    row: int
    col: int

    @property
    def visual(self):
        return f"p{self.page}r{self.row}c{self.col}"


@dataclass(slots=True)
class Page:
    number: int
    columns: int
    body_rows: int
    rows: list[list[Glyph | str | None]]
    page_number_cells: list[tuple[int, int]]
    side: str                # "left" or "right" in the spread

    def cell(self, row, col):
        if 0 <= row < len(self.rows) and 0 <= col < self.columns:
            return self.rows[row][col]
        return None


@dataclass(slots=True)
class Paragraph:
    text: str
    ordinal: int
    glyphs: list[Glyph]
    levels: list[int]
    types: list[int]


@dataclass(slots=True)
class Document:
    columns: int
    body_rows: int
    pages: list[Page]
    paragraphs: list[Paragraph]

    def page_by_number(self, number):
        return self.pages[number - 1] if 1 <= number <= len(self.pages) else None


def _page_number_str(n: int) -> str:
    return f"[{n}]"


def render(texts, columns: int, body_rows: int = 20) -> Document:
    """Render an ordered list of paragraph strings onto physical pages."""
    pages: list[Page] = []
    paragraphs: list[Paragraph] = []

    def new_page():
        page = Page(
            number=len(pages) + 1,
            columns=columns,
            body_rows=body_rows,
            rows=[[None] * columns for _ in range(body_rows + 1)],
            page_number_cells=[],
            side="right" if len(pages) % 2 == 0 else "left",
        )
        pn = _page_number_str(page.number)
        start = (columns - len(pn)) // 2
        for k, ch in enumerate(pn):
            page.page_number_cells.append((body_rows, start + k))
            page.rows[body_rows][start + k] = ch  # plain string, not a Glyph
        pages.append(page)
        return page

    cur = new_page()
    row = 0

    def advance_row():
        nonlocal cur, row
        row += 1
        if row == body_rows:
            cur = new_page()
            row = 0

    for ordinal, text in enumerate(texts):
        base_level = base_direction(text)
        levels, types = resolve_levels(text, base_level)
        kept = [i for i, t in enumerate(types) if t != BN]
        para = Paragraph(text, ordinal, [], levels, types)
        paragraphs.append(para)
        for s in range(0, len(kept), columns):
            chunk = kept[s:s + columns]
            visual = reorder(levels, types, chunk[0], chunk[-1] + 1)
            for col, li in enumerate(visual):
                g = Glyph(
                    text=text[li], logical_index=li, paragraph=ordinal,
                    level=levels[li], page=cur.number - 1, row=row, col=col,
                )
                cur.rows[row][col] = g
                para.glyphs.append(g)
            advance_row()
        advance_row()  # blank separator line between paragraphs

    return Document(columns, body_rows, pages, paragraphs)
