"""Streaming: arbitrary byte-boundary pause/resume and width changes.

The same logical bytes must yield identical paragraph layout whether sent
in one shot or split at every possible byte offset (including inside a
multi-byte UTF-8 sequence).  A width change while a paragraph is still open
must not drop any already-accepted character.
"""

import unittest

from bidiproof.stream import StreamEngine
from bidiproof.bidi import base_direction, resolve_levels, reorder

SAMPLE = "abc אבג 12 ‫def‬ שלום\nmixed עברית LTR 34\nfinal פיסקה".encode("utf-8")


def visual_of(text, width):
    levels, types = resolve_levels(text, base_direction(text))
    kept = [i for i, t in enumerate(types) if t != 7]  # BN == 7
    out = []
    for s in range(0, len(kept), width):
        chunk = kept[s:s + width]
        out.append("".join(text[i] for i in reorder(
            levels[:], types, chunk[0], chunk[-1] + 1)))
    return out


class StreamingTests(unittest.TestCase):
    def test_split_at_every_byte_boundary_matches_continuous(self):
        for cut in range(1, len(SAMPLE)):
            chunked = StreamEngine(columns=10)
            chunked.feed(SAMPLE[:cut])
            chunked.feed(SAMPLE[cut:])
            whole = StreamEngine(columns=10)
            whole.feed(SAMPLE)
            self.assertEqual(chunked.finalized, whole.finalized)
            self.assertEqual(chunked.open_text, whole.open_text)
            self.assertEqual(chunked.logical_text, whole.logical_text)
            self.assertEqual(chunked.raw_bytes, SAMPLE)

    def test_single_byte_feeds_through_multibyte_sequences(self):
        eng = StreamEngine(columns=8)
        for b in SAMPLE:
            eng.feed(bytes([b]))
        ref = StreamEngine(columns=8)
        ref.feed(SAMPLE)
        self.assertEqual(eng.logical_text, ref.logical_text)

    def test_layout_matches_paragraph_by_paragraph(self):
        eng = StreamEngine(columns=10)
        eng.feed(SAMPLE)
        all_text = SAMPLE.decode("utf-8").split("\n")
        for offset, text in enumerate(all_text):
            glyphs = eng.layout_paragraph(text, offset)
            expected_lines = visual_of(text, 10)
            got_lines = []
            cur = []
            last_row = -1
            for g in glyphs:
                if g.row != last_row and cur:
                    got_lines.append("".join(cur))
                    cur = []
                cur.append(g.text)
                last_row = g.row
            if cur:
                got_lines.append("".join(cur))
            self.assertEqual(got_lines, expected_lines, text)

    def test_pause_inside_utf8_then_resume(self):
        # Hebrew alef = 0xD7 0x90; split exactly between the two bytes.
        eng = StreamEngine(columns=6)
        first = eng.feed(b"\xd7")
        self.assertEqual(first, "")        # nothing decodable yet
        self.assertEqual(eng.open_text, "")
        second = eng.feed(b"\x90abc")
        self.assertEqual(second, "אabc")
        self.assertEqual(eng.open_text, "אabc")

    def test_width_change_keeps_open_characters_intact(self):
        eng = StreamEngine(columns=4)
        payload = "אבג abc שלום".encode("utf-8")
        eng.feed(payload)
        before = eng.open_text
        before_visual = eng.open_visual_string()
        eng.set_width(6)
        self.assertEqual(eng.open_text, before)          # no char lost
        # re-laid at new width, every original glyph still present
        glyphs = eng.open_glyphs()
        self.assertEqual(
            sorted(g.text for g in glyphs),
            sorted(ch for ch in before))
        # final logical text unchanged regardless of width
        eng.set_width(3)
        self.assertEqual(eng.open_text, before)
        self.assertNotEqual(eng.open_visual_string(), before_visual)

    def test_width_change_does_not_touch_finalized_paragraphs(self):
        eng = StreamEngine(columns=5)
        eng.feed("אבג abc\n".encode("utf-8"))
        frozen = list(eng.finalized)
        eng.set_width(99)
        self.assertEqual(eng.finalized, frozen)
        eng.feed("second עבר".encode("utf-8"))
        self.assertEqual(eng.finalized, frozen)

    def test_continuous_vs_chunked_final_layout_equal(self):
        # split at every boundary, compare end-state rendered visual lines
        ref = StreamEngine(columns=7)
        ref.feed(SAMPLE)
        for cut in range(0, len(SAMPLE), 3):
            eng = StreamEngine(columns=7)
            eng.feed(SAMPLE[:cut])
            eng.feed(SAMPLE[cut:])
            self.assertEqual(
                [eng.layout_paragraph(t, i) for i, t in
                 enumerate(eng.finalized + [eng.open_text])],
                [ref.layout_paragraph(t, i) for i, t in
                 enumerate(ref.finalized + [ref.open_text])])


if __name__ == "__main__":
    unittest.main()
