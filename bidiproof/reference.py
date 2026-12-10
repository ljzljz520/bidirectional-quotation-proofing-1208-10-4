"""The 32-paragraph bidirectional proofing reference sheet.

Every expected_visual value was derived by hand from the UAX #9 rules
(weak W1-W7, neutral N1/N2, explicit embedding/override/isolate controls,
L1 reset, L2 level reorder).  These literals are independent of the
engine under test; the test suite asserts the engine reproduces them.

Glyphs are shown cell-by-cell in PHYSICAL left-to-right cell order, so a
pure Hebrew logical string 'אבג' appears as 'גבא'.  Explicit control
characters never occupy a cell.
"""

LRE = "‪"
RLE = "‫"
PDF = "‬"
LRO = "‭"
RLO = "‮"
LRI = "⁦"
RLI = "⁧"
FSI = "⁨"
PDI = "⁩"

# (text, base_level, expected_visual, category)
PARAGRAPHS = [
    ("abc", 0, "abc", "pure LTR"),
    ("אבג", 1, "גבא", "pure RTL"),
    ("abc אבג", 0, "abc גבא", "L base, trailing RTL run"),
    ("אבג abc", 1, "abc גבא", "R base, trailing LTR run"),
    ("aאבb", 0, "aבאb", "interleaved runs on L base"),
    ("אבaג", 1, "גaבא", "interleaved runs on R base"),
    ("a ב", 0, "a ב", "neutral space between L and R takes base"),
    ("a- ב", 0, "a- ב", "ES ON between L and R"),
    ("אב 12", 1, "12 בא", "R base with trailing EN run"),
    ("12 אב", 1, "בא 12", "R base, EN then RTL"),
    ("a12 ב", 0, "a12 ב", "EN after L stays EN, L base neutrals"),
    ("א12 ב", 1, "ב 12א", "EN after R on R base"),
    ("a+3 ב", 0, "a+3 ב", "CS between ENs becomes EN"),
    ("12.34 אב", 1, "בא 12.34", "CS decimal between ENs"),
    ("a$5 ב", 0, "a$5 ב", "ET adjacent to EN becomes EN"),
    ("a $5 ב", 0, "a $5 ב", "ET separated by WS stays ON"),
    ("12-34", 0, "12-34", "ES between ENs becomes EN"),
    ("אב!גד", 1, "דג!בא", "ON between R runs stays R"),
    ("ab!cd", 0, "ab!cd", "ON between L runs stays L"),
    (f"a{LRE}אב{PDF}b", 0, "aבאb", "LRE embedding on L base"),
    (f"{RLE}abc{PDF} אב", 0, "abc בא", "RLE: Latin run stays LTR inside RTL line"),
    (f"a{RLE}אב{PDF}b", 0, "aבאb", "RLE with native RTL letters"),
    (f"a{LRO}אב{PDF}b", 0, "aאבb", "LRO forces RTL letters LTR"),
    (f"{RLO}abc{PDF} אב", 0, "cba בא", "RLO forces Latin RTL"),
    (f"a{LRE}{RLE}abc{PDF}{PDF}b", 0, "aabcb", "nested LRE>RLE two levels"),
    (f"{LRI}abc{PDI} אב", 1, "בא abc", "LRI isolates Latin run"),
    (f"a{RLI}abc{PDI}b", 0, "aabcb", "RLI isolate inside L text"),
    (f"{FSI}אב{PDI} abc", 0, "בא abc", "FSI detects RTL first-strong"),
    (f"{FSI}abc{PDI} אב", 1, "בא abc", "FSI detects LTR first-strong"),
    ("אב א-ב", 1, "ב-א בא", "hyphenated RTL run"),
    ("a(ב)b", 0, "a(ב)b", "paired ON around single RTL letter"),
    ("אב! 12", 1, "12 !בא", "exclamation then EN on R base"),
]

# A paragraph whose trailing RTL run is physically adjacent to the
# page-number footer cell, used to prove drag selection stops at the body.
PAGE_GUARD_PARAGRAPH = "שלום עולם END"
