"""Accessible read-aloud handoff track built on the double-page layout.

A proofreader listens in *spoken order*: the logical paragraph sequence as it
resolves out of the manuscript stream, never physical cell order.  Within a
paragraph the body is read in logical order, foreign book titles are announced
at their logical position, and each attached footnote is announced once after
the paragraph body.  Footnote page numbers are kept out of the spoken sentence:
they live in ``Cue.page_numbers`` / ``Track.page_number_list`` and are never
spliced into the text.

Every cue is anchored to the confirmed paper proof: a cue owns the glyphs its
span occupied, so a listener may jump from any sentence boundary (each full
stop included) back to the exact page, row and column.  ``sign`` validates the
track against the approved reading script and freezes it; a signed track keeps
its old paper coordinates and is never re-laid out when the column width
changes (existing recordings are not re-spaced).

Footnotes are written inline as Unicode marks ``‹ ... ›``; foreign book titles
as guillemets ``« ... »``.  All of these are ordinary codepoints, so a stream
that splits their UTF-8 encoding across feeds resumes to the identical result.
"""

from dataclasses import dataclass, field
from hashlib import blake2b

from .bidi import PDI, PDF, base_direction, reorder, resolve_levels
from .layout import render
from .stream import StreamEngine

FN_OPEN = "‹"   # ‹  footnote mark open
FN_CLOSE = "›"  # ›  footnote mark close (a right-reading closer)
TITLE_OPEN = "«"   # «  foreign book title open
TITLE_CLOSE = "»"  # »  foreign book title close

SENTENCE_END = set("。．.!?！？")
SENTENCE_TRAILERS = set("”’\"'）)]】」』》›")

# multi-byte closers whose trailing bytes may still be buffered by the decoder
_CLOSER_ENCODINGS = tuple(
    c.encode("utf-8") for c in (FN_CLOSE, TITLE_CLOSE, PDI, PDF))


# ---------------------------------------------------------------------------
# paper -> spoken order
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class Item:
    kind: str      # "body" | "title" | "footnote"
    text: str      # spoken text, delimiters stripped
    start: int     # logical codepoint offsets inside the paragraph text
    end: int
    mark_start: int = -1   # footnote mark glyph offsets (open/close)
    mark_end: int = -1


def _sentence_items(plain: str, base: int):
    items = []
    start = 0
    n = len(plain)
    i = 0
    while i < n:
        if plain[i] in SENTENCE_END:
            end = i + 1
            while end < n and plain[end] in SENTENCE_TRAILERS:
                end += 1
            items.append(Item("body", plain[start:end],
                              base + start, base + end))
            start = end
            i = end
        else:
            i += 1
    if start < n:
        items.append(Item("body", plain[start:], base + start, base + n))
    return items


def parse_items(text: str):
    """Split a paragraph into ordered spoken items.

    Footnote spans are reported separately so callers can place them after the
    paragraph body; titles and body sentences stay in logical order.  An
    unterminated mark is left as ordinary body text (it is never spoken as a
    half-delivered footnote).
    """
    body_and_titles = []
    footnotes = []
    i = 0
    n = len(text)
    plain_start = 0

    def flush(upto):
        if upto > plain_start:
            body_and_titles.extend(
                _sentence_items(text[plain_start:upto], plain_start))

    while i < n:
        ch = text[i]
        if ch == FN_OPEN:
            j = text.find(FN_CLOSE, i + 1)
            if j != -1:
                flush(i)
                footnotes.append(Item("footnote", text[i + 1:j], i, j + 1,
                                      i, j + 1))
                i = j + 1
                plain_start = i
                continue
        elif ch == TITLE_OPEN:
            j = text.find(TITLE_CLOSE, i + 1)
            if j != -1:
                flush(i)
                body_and_titles.append(
                    Item("title", text[i + 1:j], i, j + 1, i, j + 1))
                i = j + 1
                plain_start = i
                continue
        i += 1
    flush(n)
    return body_and_titles, footnotes


# ---------------------------------------------------------------------------
# cues and tracks
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class Cue:
    seq: int
    paragraph: int
    segment: int
    kind: str                  # "body" | "title" | "footnote"
    text: str                  # spoken sentence; page numbers never spliced in
    page_numbers: list         # printed pages listed separately, read once
    paper: list                # Glyph objects on the reference paper
    visual: str                # physical cell order of the anchored glyphs

    def start_anchor(self):
        return self.paper[0] if self.paper else None

    def end_anchor(self):
        return self.paper[-1] if self.paper else None

    def jump_back(self):
        """Paper location(s) a listener clicks to check the sentence again."""
        return [(g.page + 1, g.row, g.col) for g in self.paper]

    def sentence_stop(self):
        """True when the cue ends on a full stop / sentence terminator."""
        return bool(self.text) and (
            self.text[-1] in SENTENCE_END or self.text[-1] in SENTENCE_TRAILERS)


@dataclass(slots=True)
class Segment:
    index: int
    paragraph: int
    cues: list = field(default_factory=list)

    def spoken_text(self) -> str:
        return "".join(c.text for c in self.cues)


@dataclass(slots=True)
class Track:
    cues: list
    segments: list
    signed: bool
    revision: int
    text: str
    width: int
    paper_sig: str = ""
    script_sig: str = ""

    def signature(self) -> tuple:
        return (self.signed, self.revision, self.text, self.width,
                self.paper_sig, self.script_sig)

    def segment_of(self, paragraph: int):
        for seg in self.segments:
            if seg.paragraph == paragraph:
                return seg
        return None

    def page_number_list(self) -> list:
        """Distinct footnote page labels, listed once, never inside a cue."""
        seen = []
        for c in self.cues:
            for p in c.page_numbers:
                if p not in seen:
                    seen.append(p)
        return seen

    def locate_by_paper(self, page: int, row: int, col: int):
        """Cue covering the given physical page cell on the anchored proof."""
        for c in self.cues:
            for g in c.paper:
                if (g.page + 1, g.row, g.col) == (page, row, col):
                    return c
        return None

    def desk_script(self) -> list:
        """(paragraph ordinal, spoken string) per segment, for the desk."""
        return [(seg.paragraph, seg.spoken_text()) for seg in self.segments]


def _paper_sig(paragraphs) -> str:
    h = blake2b(digest_size=12)
    for p in paragraphs:
        for g in sorted(p.glyphs, key=lambda g: g.logical_index):
            h.update(f"{g.logical_index}:{g.page}:{g.row}:{g.col};".encode())
    return h.hexdigest()


def _glyphs_for(para, start, end):
    by_idx = {g.logical_index: g for g in para.glyphs}
    return [by_idx[i] for i in range(start, end) if i in by_idx]


def _visual_of(glyphs):
    return "".join(g.text for g in sorted(
        glyphs, key=lambda g: (g.page, g.row, g.col)))


def build_track(document, corrections=None) -> Track:
    """Build the unsigned spoken track in logical paragraph order."""
    corrections = corrections or {}
    cues = []
    segments = []

    for para in document.paragraphs:
        ordered, notes = parse_items(para.text)
        seg = Segment(index=para.ordinal, paragraph=para.ordinal)
        segments.append(seg)

        for item in ordered:
            if not item.text:
                continue
            paper = _glyphs_for(para, item.start, item.end)
            cue = Cue(
                seq=len(cues), paragraph=para.ordinal, segment=para.ordinal,
                kind=item.kind, text=item.text, page_numbers=[],
                paper=paper, visual=_visual_of(paper),
            )
            cues.append(cue)
            seg.cues.append(cue)

        for k, note in enumerate(notes, 1):
            fid = f"{para.ordinal}:{k}"
            text = corrections.get(fid, note.text)
            if not text:
                continue
            mark_paper = _glyphs_for(para, note.mark_start, note.mark_end)
            page = mark_paper[0].page + 1 if mark_paper else 0
            cue = Cue(
                seq=len(cues), paragraph=para.ordinal, segment=para.ordinal,
                kind="footnote", text=text, page_numbers=[page],
                paper=mark_paper, visual=_visual_of(mark_paper),
            )
            cues.append(cue)
            seg.cues.append(cue)

    text = "".join(c.text for c in cues)
    return Track(cues, segments, signed=False, revision=0, text=text,
                 width=document.columns, paper_sig=_paper_sig(document.paragraphs))


# ---------------------------------------------------------------------------
# signing / freeze
# ---------------------------------------------------------------------------

def script_signature(track: Track) -> str:
    """Order-sensitive signature of the spoken script (paragraph + string)."""
    h = blake2b(digest_size=12)
    for para, spoken in track.desk_script():
        h.update(f"{para}\x1f{spoken}\x1f".encode())
    return h.hexdigest()


def sign(track: Track, approved_script=None) -> Track:
    """Confirm the track against the approved reading script and freeze it.

    ``approved_script`` is the auditor's list of ``(paragraph, string)``;
    omitting it signs whatever the current logical order resolves to.
    Once signed a track is immutable: it keeps its paper anchors and width so
    a later column-width change can neither re-space nor reorder it.
    """
    sig = script_signature(track)
    if approved_script is not None:
        approved = list(approved_script)
        if approved != track.desk_script():
            raise ValueError("spoken track does not match approved script")
    track.signed = True
    track.revision += 1
    track.script_sig = sig
    return track


def resize_keeps_recording(recorded: Track, document, corrections=None) -> Track:
    """Lay the manuscript out at a new width without touching the recording.

    The signed recording is returned unchanged (same cues, anchors, width),
    even though the freshly rendered document may wrap differently.
    """
    fresh = build_track(document, corrections)
    if recorded.signed:
        return recorded
    return fresh


# ---------------------------------------------------------------------------
# concurrent delivery gate (classroom live listening)
# ---------------------------------------------------------------------------

class SpeechGate:
    """Sequences a chapter while the auditor listens.

    A delayed right-reading closer and a footnote correction may arrive
    together.  Rules, per the stated handover contract:

    * a *signed* track is never re-sequenced by a late arrival; it keeps
      reproducing the old approved paper positions (it is simply acknowledged);
    * an *unsigned* track may not change spoken order until every closer has
      fully arrived.  While a closer is still split in the decoder buffer, a
      correction is held (``held=True``) and the current order stays put;
      only once the closer completes does the correction take effect.
    """

    def __init__(self, document, engine: StreamEngine | None = None):
        self.document = document
        self.engine = engine
        self.corrections: dict = {}
        self.held: bool = False
        self.track = build_track(document)

    def _pending_closer_bytes(self) -> bytes:
        if self.engine is None:
            return b""
        buf = self.engine.buffered_bytes
        for enc in _CLOSER_ENCODINGS:
            if buf and enc.startswith(buf):
                return buf
        return b""

    def apply_correction(self, fid: str, text: str):
        """Apply a footnote correction as it arrives in the live stream."""
        if self.track.signed:
            # signed audio replays the old paper; the correction is not applied
            self.held = False
            return self.track
        if self._pending_closer_bytes():
            self.held = True
            return self.track
        self.held = False
        self.corrections[fid] = text
        self.track = build_track(self.document, self.corrections)
        return self.track

    def feed_closer(self, tail: bytes):
        """Deliver the missing bytes of the delayed closer; release any hold."""
        if self.engine is not None:
            self.engine.feed(tail)
        self.held = False
        if not self.track.signed:
            self.track = build_track(self.document, self.corrections)
        return self.track

    def sign(self, approved_script=None) -> Track:
        return sign(self.track, approved_script)


# ---------------------------------------------------------------------------
# broadcast desk feed: paragraph ordinal + string, identical to a whole read
# ---------------------------------------------------------------------------

def desk_feed_chunked(chunks) -> list:
    """Feed arbitrary byte chunks (split anywhere) and return the desk feed.

    Every chunk may cut a direction control, a foreign character or a footnote
    closer.  Because the incremental decoder reassembles each character once,
    the resulting ``(paragraph, string)`` list equals a single whole read.
    """
    eng = StreamEngine(columns=1)
    for chunk in chunks:
        eng.feed(chunk)
    return _desk_from_engine(eng)


def desk_feed_whole(data: bytes) -> list:
    eng = StreamEngine(columns=1)
    eng.feed(data)
    return _desk_from_engine(eng)


def _desk_from_engine(eng: StreamEngine) -> list:
    paras = eng.finalized + ([eng.open_text] if eng.open_text else [])
    track = build_track(render(paras, columns=eng.columns, body_rows=1))
    return track.desk_script()
