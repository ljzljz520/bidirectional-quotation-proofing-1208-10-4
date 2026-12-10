"""Generate the printable reference sheet and its annotation file.

Outputs, under the chosen directory:
  reference_sheet.txt  - two physical pages, monospaced cells, footer page no.
  annotations.json     - per paragraph: text, base, copy text, logical order,
                         physical order, and every glyph cell coordinate.

Run:  python -m bidiproof.make_reference [out_dir]
"""

import json
import os
import sys

from .bidi import base_direction
from .layout import render
from .reference import PARAGRAPHS, PAGE_GUARD_PARAGRAPH

COLUMNS = 24
BODY_ROWS = 18


def _render_page_text(page) -> str:
    lines = []
    for r in range(page.body_rows):
        lines.append("".join(
            g.text if g is not None else " " for g in page.rows[r]))
    cells = [" "] * page.columns
    for r, c in page.page_number_cells:
        cells[c] = page.rows[r][c]
    lines.append("".join(cells))
    return "\n".join(lines)


def build(out_dir: str):
    texts = [p[0] for p in PARAGRAPHS] + [PAGE_GUARD_PARAGRAPH]
    base_by_text = {p[0]: p[1] for p in PARAGRAPHS}
    doc = render(texts, COLUMNS, BODY_ROWS)

    sheet_parts = []
    annotations = []
    for para in doc.paragraphs:
        entry = {
            "paragraph": para.ordinal,
            "text": para.text,
            "base_level": base_by_text.get(para.text, base_direction(para.text)),
            "copy_text": "".join(
                g.text for g in sorted(
                    para.glyphs, key=lambda g: g.logical_index)),
            "logical_order": [
                g.text for g in sorted(
                    para.glyphs, key=lambda g: g.logical_index)],
            "physical_order": [
                g.text for g in sorted(
                    para.glyphs, key=lambda g: (g.page, g.row, g.col))],
            "glyphs": [
                {"ch": g.text, "logical_index": g.logical_index,
                 "level": g.level, "page": g.page + 1,
                 "row": g.row, "col": g.col}
                for g in para.glyphs],
        }
        annotations.append(entry)

    for page in doc.pages:
        sheet_parts.append(
            f"===== PAGE {page.number} ({page.side}) "
            f"cols={COLUMNS} rows={BODY_ROWS} =====")
        sheet_parts.append(_render_page_text(page))

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "reference_sheet.txt"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(sheet_parts) + "\n")
    with open(os.path.join(out_dir, "annotations.json"), "w",
              encoding="utf-8") as f:
        json.dump({"columns": COLUMNS, "body_rows": BODY_ROWS,
                   "paragraphs": annotations}, f, ensure_ascii=False, indent=2)
    return doc


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "reference_out"
    document = build(target)
    print(f"wrote {len(document.paragraphs)} paragraphs across "
          f"{len(document.pages)} pages into {target}/")
