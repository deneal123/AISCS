# /// script
# requires-python = ">=3.12"
# dependencies = ["PyMuPDF>=1.26,<2"]
# ///
"""Собирает PDF реферата из фрагментов manuscript/*.md через XeLaTeX."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "manuscript"
ORDER = ["01-vvedenie.md", "02-instrumentalnyi.md", "03-vychislitelnyi.md", "04-filosofskaya.md"]
OUT = ROOT / "build"
TEX = ROOT / "referat.tex"
PDF = OUT / "referat.pdf"

PREAMBLE = r"""% !TeX program = xelatex
\documentclass[12pt,a4paper]{article}
\usepackage{fontspec}
\usepackage[main=russian,english]{babel}
\usepackage[top=20mm,bottom=20mm,left=30mm,right=15mm]{geometry}
\usepackage{setspace,array,ragged2e,xurl,titlesec,needspace,booktabs}
\usepackage{microtype}
\usepackage{float}
\usepackage{fix-cm}
\titleformat{\section}{\fontsize{14}{17}\selectfont\bfseries\raggedright}{}{0em}{}
\titleformat{\subsection}{\fontsize{12.5}{15}\selectfont\bfseries\raggedright}{}{0em}{}
\setmainfont{Times New Roman}
\urlstyle{same}
\def\UrlBreaks{\do\/\do\-\do\_}
\setstretch{1.5}
\clubpenalty=3000\widowpenalty=3000
\setlength{\emergencystretch}{3em}
\setlength{\parindent}{1.25cm}
\usepackage{indentfirst}
\setlength{\parskip}{0pt}
\setcounter{tocdepth}{2}
\renewcommand{\contentsname}{Содержание}
\newcommand{\pubtablefont}{\fontsize{10.5}{13}\selectfont\hyphenpenalty=10000\exhyphenpenalty=10000}
\renewcommand{\arraystretch}{1.15}
\newcommand{\pubcaption}[1]{{#1}}
\begin{document}
"""

SPECIAL = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\nobreakspace{}",
    "^": r"\textasciicircum{}",
}
URL_RE = re.compile(r"(10\.\d{4,9}/[^\s]+)")


def escape(text: str) -> str:
    return "".join(SPECIAL.get(ch, ch) for ch in text)


def inline_plain(text: str) -> str:
    text = text.replace(" — now?", "~— now?")
    out: list[str] = []
    for part in URL_RE.split(text):
        if not part:
            continue
        if URL_RE.fullmatch(part):
            url = part.rstrip(".,;")
            tail = part[len(url):]
            out.append(r"\url{" + url + "}" + escape(tail))
        else:
            out.append(escape(part))
    return "".join(out)


TOKEN_RE = re.compile(r"(\*\*.+?\*\*)")


NBSP_RE = re.compile(r"(таблиц\w+|рисун\w+|глава\w*|раздел\w*)\s+(\d+)")
PREP_RE = re.compile(r"(?<![А-Яа-яЁёA-Za-z])([вксуоиаяВКСУОИАЯ])\s+(?=[А-Яа-яЁёA-Za-z])")
INITIAL_RE = re.compile(r"([А-ЯЁA-Z])\.\s*(?=[А-ЯЁA-Z]\.)")
INITIAL_NAME_RE = re.compile(r"([А-ЯЁA-Z])\.\s+(?=[А-ЯЁA-Z][а-яёa-z])")
ABBR_RE = re.compile(r"\b(Vol|No|P|pp|Art|Suppl|ed)\.\s+(?=\d)")
ED_RE = re.compile(r"\b(ed|Eds)\.\s+")
DASHNO_RE = re.compile(r"\.\s*—\s*(?=\d)")
FROM_RE = re.compile(r"\s+От\s+")
PERCENT_RE = re.compile(r"(\d)\s*%")
THOUSANDS_RE = re.compile(r"\b(\d{1,3})((?: \d{3})+)\b")
YEAR_RE = re.compile(r",\s+((?:19|20)\d\d)\b")


def inline(text: str) -> str:
    text = NBSP_RE.sub(lambda m: m.group(1) + "~" + m.group(2), text)
    text = PREP_RE.sub(lambda m: m.group(1) + "~", text)
    text = INITIAL_RE.sub(lambda m: m.group(1) + ".~", text)
    text = INITIAL_NAME_RE.sub(lambda m: m.group(1) + ".~", text)
    text = PERCENT_RE.sub(r"\1~%", text)
    text = THOUSANDS_RE.sub(lambda m: m.group(1) + m.group(2).replace(" ", "~"), text)
    text = ABBR_RE.sub(lambda m: m.group(1) + ".~", text)
    text = ED_RE.sub(lambda m: m.group(1) + ".~", text)
    text = DASHNO_RE.sub(lambda m: ".~—~", text)
    text = YEAR_RE.sub(lambda m: ",~" + m.group(1), text)
    out: list[str] = []
    for part in TOKEN_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append(r"\textbf{" + inline_plain(part[2:-2]) + "}")
        else:
            out.append(inline_plain(part))
    return "".join(out)


def column_weights(rows: list[list[str]]) -> list[float]:
    columns = max(len(r) for r in rows)
    weights = [0.0] * columns
    for row in rows:
        for idx, cell in enumerate(row):
            words = cell.split()
            longest = max((len(w) for w in words), default=1)
            needed = max(longest * 1.15, len(cell) * 0.62)
            weights[idx] = max(weights[idx], needed)
    return weights


def column_specs(columns: int, weights: list[float] | None = None) -> str:
    shares = [1.0] * columns
    if weights and len(weights) == columns:
        total_chars = sum(max(w, 4) for w in weights)
        floor = 0.19
        shares = [max(max(w, 4) / total_chars, floor) for w in weights]
        scale = sum(shares)
        shares = [s / scale for s in shares]
    cells = [
        r">{\RaggedRight\arraybackslash\hyphenpenalty=10000\exhyphenpenalty=10000\relax}p{\dimexpr "
        + f"{share:.4f}"
        + r"\linewidth-2\tabcolsep\relax}"
        for share in shares
    ]
    return "".join(cells)


def main() -> int:
    lines: list[str] = []
    for name in ORDER:
        path = SRC_DIR / name
        if not path.exists():
            print("missing", path, file=sys.stderr)
            return 1
        lines.extend(path.read_text("utf-8").split("\n"))
        lines.append("")

    out: list[str] = [PREAMBLE]
    index = 0
    table_number = 0
    in_references = False
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith("# "):
            out.append(
                r"\begin{center}\bfseries\fontsize{14}{18}\selectfont "
                + inline(line[2:])
                + r"\end{center}\vspace{6pt}"
                + r"\tableofcontents\clearpage"
            )
            index += 1
            continue
        if line.startswith("### "):
            out.append(r"\needspace{2\baselineskip}")
            out.append(
                r"\subsection*{" + inline(line[4:]) + "}"
                + r"\addcontentsline{toc}{subsection}{" + inline(line[4:]) + "}"
            )
            index += 1
            continue
        if line.startswith("## "):
            heading = line[3:].strip()
            in_references = heading in ("Литература", "Библиографический список")
            if in_references:
                out.append(r"\begingroup\raggedright\fontsize{11}{13.2}\selectfont\setstretch{1.05}\setlength{\parskip}{1.5pt}")
            out.append(r"\needspace{3\baselineskip}" if in_references else r"\needspace{6\baselineskip}")
            out.append(
                r"\section*{" + inline(heading) + "}"
                + r"\addcontentsline{toc}{section}{" + inline(heading) + "}"
            )
            index += 1
            continue
        if line.startswith("|"):
            rows: list[list[str]] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                row = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", cell or "") for cell in row):
                    rows.append(row)
                index += 1
            if not rows:
                continue
            table_number += 1
            columns = len(rows[0])
            caption = ""
            if out and out[-1].startswith(r"\pubcaption{"):
                caption = out.pop()
            spec = column_specs(columns, column_weights(rows))
            head_cells = " & ".join(r"\textbf{" + inline(cell) + "}" for cell in rows[0])
            body = [
                r"\begin{table}[H]",
                r"\pubtablefont",
                r"\noindent " + caption + r"\par\addvspace{3pt}",
                r"\centering",
                r"\begin{minipage}{\linewidth}",
                r"\centering",
                r"\begin{tabular}{@{}" + spec + "@{}}",
                r"\toprule",
                head_cells + r" \\ \midrule",
            ]
            for cells in rows[1:]:
                body.append(" & ".join(inline(cell) for cell in cells) + r" \\")
            body.extend([r"\bottomrule", r"\end{tabular}", r"\end{minipage}", r"\end{table}", r"\par\addvspace{6pt}"])
            out.extend(body)
            continue
        if line.startswith("Таблица "):
            out.append(r"\pubcaption{" + inline(line) + "}")
            index += 1
            continue
        if in_references:
            match = re.match(r"^(\d+)\.\s+(.*)$", line)
            if match:
                out.append(
                    r"\noindent\hangindent=1.4em\hangafter=1 "
                    + inline(match.group(1) + ". " + match.group(2))
                    + r"\par"
                )
                index += 1
                continue
        numbered = re.match(r"^(\d+)\.\s+", line)
        if numbered:
            out.append(
                r"\par\addvspace{2.5pt}\noindent\hangindent=1.6em\hangafter=1 "
                + inline(line)
                + r"\par"
            )
            index += 1
            continue
        out.append(inline(line) + r"\par")
        index += 1
    if in_references:
        out.append(r"\endgroup")
    out.append(r"\end{document}")

    OUT.mkdir(parents=True, exist_ok=True)
    TEX.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    for _ in range(2):
        result = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error",
             "-output-directory=" + str(OUT), str(TEX)],
            cwd=str(ROOT), capture_output=True, text=True,
        )
        if result.returncode != 0:
            log = OUT / "referat.log"
            snippet = log.read_text("utf-8", "replace")[-4000:] if log.exists() else result.stdout[-4000:]
            print("xelatex failed", file=sys.stderr)
            print(snippet, file=sys.stderr)
            return 1
    with pymupdf.open(PDF) as doc:
        pages = doc.page_count
    print(f"pdf={PDF.stat().st_size} pages={pages} tables={table_number}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
