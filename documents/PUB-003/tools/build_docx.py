# /// script
# requires-python = ">=3.12"
# dependencies = ["python-docx>=1.2,<2"]
# ///
"""Собирает рукопись PUB-002 из manuscript/manuscript-body.md в .docx по правилам журнала.

Правила: A4, Times New Roman 12, двойной интервал, поля 20/25/30/10 мм, номера
страниц, рисунки сразу после первого упоминания, подписи на двух языках.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "manuscript/manuscript-body.md"
OUT = ROOT / "build"
OUT.mkdir(parents=True, exist_ok=True)
META = json.loads((ROOT / "metadata.json").read_text("utf-8"))

FONT = "Times New Roman"
BODY_PT = 12


def set_run(run, size=BODY_PT, bold=False, italic=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT)


def fmt(par, first_line=0.0, space_after=0, align=None, line=2.0):
    pf = par.paragraph_format
    pf.line_spacing = line
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    pf.first_line_indent = Mm(first_line)
    if align is not None:
        par.alignment = align


def add_rich(par, text, size=BODY_PT):
    """Разбирает **жирный** и вставляет фрагменты по порядку."""
    for i, chunk in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not chunk:
            continue
        run = par.add_run(chunk)
        set_run(run, size=size, bold=(i % 2 == 1))


def add_page_numbers(section):
    footer = section.footer
    par = footer.paragraphs[0]
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = par.add_run()
    set_run(run, size=11)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    txt = OxmlElement("w:t")
    txt.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    for el in (fld_begin, instr, fld_sep, txt, fld_end):
        run._r.append(el)


def cell_text(cell, text, size=10, bold=False):
    par = cell.paragraphs[0]
    fmt(par, first_line=0, align=WD_ALIGN_PARAGRAPH.LEFT, line=1.0)
    add_rich(par, text, size=size)
    for run in par.runs:
        run.bold = bold or run.bold


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Mm(210)
    sec.page_height = Mm(297)
    sec.top_margin = Mm(20)
    sec.bottom_margin = Mm(25)
    sec.left_margin = Mm(30)
    sec.right_margin = Mm(10)
    add_page_numbers(sec)

    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = Pt(BODY_PT)

    lines = SRC.read_text("utf-8").split("\n")
    i = 0
    first_h1 = True
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1
            continue

        if line.startswith("# "):
            par = doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6, line=1.0)
            add_rich(par, line[2:], size=14)
            for run in par.runs:
                run.bold = True
            # УДК и анонс авторов
            par = doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=0, line=1.0)
            add_rich(par, f"УДК {META['udc']}", size=12)
            i += 1
            continue

        if line.startswith("## "):
            par = doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=3, line=2.0)
            add_rich(par, line[3:], size=12)
            for run in par.runs:
                run.bold = True
            i += 1
            continue

        if line.startswith("### "):
            par = doc.add_paragraph()
            fmt(par, first_line=10, space_after=0, line=2.0)
            add_rich(par, line[4:], size=12)
            for run in par.runs:
                run.bold = True
            i += 1
            continue

        if line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i].strip())
                i += 1
            rows = []
            for row in block:
                if set(row.replace("|", "").strip()) <= {"-", ":"}:
                    continue
                cells = [c.strip() for c in row.strip("|").split("|")]
                rows.append(cells)
            if not rows:
                continue
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = True
            for r, cells in enumerate(rows):
                for c, value in enumerate(cells):
                    cell_text(table.cell(r, c), value, size=9, bold=(r == 0))
            doc.add_paragraph()
            continue

        m = re.match(r"^!\[(.*?)\]\((.*?)\)(?:\{width=(\d+)\})?$", line)
        if m:
            path = (ROOT / m.group(2)).resolve()
            width = int(m.group(3)) if m.group(3) else 150
            par = doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2, line=1.0)
            run = par.add_run()
            run.add_picture(str(path), width=Mm(width))
            i += 1
            continue

        if line.startswith("Примечание."):
            par = doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=3, line=1.0)
            add_rich(par, line, size=10)
            i += 1
            continue

        if re.match(r"^(Таблица|Рисунок|Table|Figure)\s", line):
            par = doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=3, line=1.0)
            add_rich(par, line, size=10)
            i += 1
            continue

        if re.match(r"^\d+\.\s", line):
            par = doc.add_paragraph()
            fmt(par, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=0, line=2.0)
            par.paragraph_format.left_indent = Mm(8)
            add_rich(par, line, size=11)
            i += 1
            continue

        par = doc.add_paragraph()
        fmt(par, first_line=10, align=WD_ALIGN_PARAGRAPH.JUSTIFY, line=2.0)
        add_rich(par, line, size=BODY_PT)
        i += 1

    out = OUT / "article.docx"
    doc.save(out)
    return out


if __name__ == "__main__":
    path = build()
    print("saved", path, path.stat().st_size)
