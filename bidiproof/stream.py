"""Incremental byte-stream input feeding the layout engine.

A stream may be paused and resumed at arbitrary byte boundaries: a UTF-8
sequence split across feeds is decoded once by the persistent incremental
decoder and produces the same logical characters as a single feed.

Paragraphs are finalized on '\\n'.  Finalized paragraphs keep their text
forever; only the still-open paragraph is re-laid when the column width
changes, and none of its (already accepted) characters may be lost.
Backspace removes one logical codepoint, including an unclosed direction
declaration (LRE/RLE/LRI/...).
"""

from codecs import getincrementaldecoder

from .bidi import resolve_levels, reorder, BN, base_direction
from .layout import Glyph

DIR_OPENERS = {"‪", "‫", "‭", "‮", "⁦", "⁧", "⁨"}
DIR_CLOSERS = {"‬", "⁩"}
LINE_SEP = "\n"


class StreamEngine:
    def __init__(self, columns: int, body_rows: int = 20):
        self.columns = columns
        self.body_rows = body_rows
        self._decoder = getincrementaldecoder("utf-8")(errors="strict")
        self.finalized: list[str] = []
        self.open_text = ""
        self._raw_bytes = b""

    # -- input -------------------------------------------------------------
    def feed(self, data: bytes) -> str:
        """Accept bytes; return characters decoded on this call (may be '')."""
        self._raw_bytes += data
        decoded = self._decoder.decode(data)
        for ch in decoded:
            if ch == LINE_SEP:
                self.finalized.append(self.open_text)
                self.open_text = ""
            else:
                self.open_text += ch
        return decoded

    def backspace(self) -> str | None:
        """Delete and return the last logical codepoint, or None."""
        if not self.open_text:
            if self.finalized:
                last = self.finalized.pop()
                self.open_text = last
            else:
                return None
        ch = self.open_text[-1]
        self.open_text = self.open_text[:-1]
        return ch

    def set_width(self, columns: int):
        """Change column width; finalized text is untouched, open chars kept."""
        if columns <= 0:
            raise ValueError("columns must be positive")
        self.columns = columns

    @property
    def logical_text(self) -> str:
        return LINE_SEP.join(self.finalized + [self.open_text])

    @property
    def raw_bytes(self) -> bytes:
        return self._raw_bytes

    @property
    def buffered_bytes(self) -> bytes:
        """Bytes held by the decoder that do not yet form a full character.

        A multi-byte mark (bidi closer, footnote closer) split across feeds
        leaves its leading bytes here until the tail arrives.
        """
        return self._decoder.getstate()[0]

    # -- layout views ------------------------------------------------------
    def layout_paragraph(self, text: str, base_offset: int):
        """Return glyphs for one paragraph laid at the current width."""
        base = base_direction(text)
        levels, types = resolve_levels(text, base)
        kept = [i for i, t in enumerate(types) if t != BN]
        glyphs: list[Glyph] = []
        row = 0
        for s in range(0, len(kept), self.columns):
            chunk = kept[s:s + self.columns]
            visual = reorder(levels, types, chunk[0], chunk[-1] + 1)
            for col, li in enumerate(visual):
                glyphs.append(Glyph(
                    text=text[li], logical_index=li, paragraph=base_offset,
                    level=levels[li], page=0, row=row, col=col,
                ))
            row += 1
        return glyphs

    def open_glyphs(self):
        return self.layout_paragraph(self.open_text, len(self.finalized))

    def open_visual_string(self) -> str:
        return "|".join(
            "".join(self.open_text[i] for i in line)
            for line in self._open_visual_lines()
        )

    def _open_visual_lines(self):
        base = base_direction(self.open_text)
        levels, types = resolve_levels(self.open_text, base)
        kept = [i for i, t in enumerate(types) if t != BN]
        lines = []
        for s in range(0, len(kept), self.columns):
            chunk = kept[s:s + self.columns]
            lines.append(reorder(levels, types, chunk[0], chunk[-1] + 1))
        return lines

    def cursor_logical_index(self) -> int:
        """Logical caret position (codepoint count of open paragraph)."""
        return len(self.open_text)
