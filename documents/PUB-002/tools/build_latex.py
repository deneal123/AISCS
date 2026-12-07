# /// script
# requires-python = ">=3.12"
# dependencies = ["PyMuPDF>=1.26,<2"]
# ///
"""Собирает XeLaTeX-версию рукописи PUB-002 из manuscript/manuscript-body.md.

Единственный источник текста — manuscript-source.md (через normalize_refs.py).
Скрипт целиком перезаписывает корневой main.tex — контрактную точку входа,
на которую ссылаются data/publications.json и создание документа в service/core.py, —
и компилирует его в build/latex/main.pdf. Вспомогательные файлы xelatex остаются
в build/latex/; случайные копии main.pdf/main.aux/main.log в корне удаляются
до компиляции, иначе xelatex подхватывает чужой aux и падает.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "manuscript" / "manuscript-body.md"
OUT = ROOT / "build" / "latex"
TEX = ROOT / "main.tex"
PDF = OUT / "main.pdf"
META = json.loads((ROOT / "metadata.json").read_text("utf-8"))

PREAMBLE = r"""% !TeX program = xelatex
% Производный файл: собран tools/build_latex.py из manuscript/manuscript-body.md.
% Правки вносить в manuscript/manuscript-source.md, затем пересобрать.
\documentclass[12pt,a4paper]{article}
\usepackage{fontspec}
\usepackage[main=russian,english]{babel}
\usepackage[top=20mm,bottom=25mm,left=30mm,right=10mm]{geometry}
\usepackage{setspace,graphicx,array,longtable,ragged2e,xurl,titlesec}
\usepackage{fix-cm}
\usepackage{needspace}
\titleformat{\section}{\fontsize{14}{17}\selectfont\bfseries\raggedright}{}{0em}{}
\titleformat{\subsection}{\fontsize{12}{15}\selectfont\bfseries\raggedright}{}{0em}{}
\setmainfont{Times New Roman}
\urlstyle{same}
\setstretch{1.5}
\clubpenalty=3000\widowpenalty=3000
% Плавающие рисунки: страница из одних рисунков допускается только при полном
% заполнении, иначе LaTeX оставляет полупустые страницы.
\renewcommand{\topfraction}{0.92}
\renewcommand{\bottomfraction}{0.85}
\renewcommand{\textfraction}{0.06}
\renewcommand{\floatpagefraction}{0.95}
\setcounter{topnumber}{3}
\setcounter{bottomnumber}{3}
\setcounter{totalnumber}{4}
\setlength{\emergencystretch}{3em}
\setlength{\parindent}{1.25cm}
\setlength{\parskip}{0pt}
\newcommand{\pubcaption}[1]{\par\addvspace{3pt}{\fontsize{9.5}{12}\selectfont #1\par}\addvspace{1pt}}
\newcommand{\pubnote}[1]{\par\addvspace{1pt}{\fontsize{9}{10.8}\selectfont\noindent #1\par}}
\newcommand{\pubref}[1]{\par\addvspace{1pt}{\fontsize{8.3}{9.6}\selectfont\raggedright\hangindent=14pt\hangafter=1 #1\par}}
\newcommand{\pubtablefont}{\fontsize{8.8}{10.2}\selectfont}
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
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
URL_RE = re.compile(r"((?:https?://|10\.\d{4,9}/)[^\s]+)")
TOKEN_RE = re.compile(r"(\*\*.+?\*\*)")


def escape(text: str) -> str:
    return "".join(SPECIAL.get(ch, ch) for ch in text)


def inline(text: str) -> str:
    """Экранирует текст, сохраняя **жирный** и вынося адреса в команду url."""
    out: list[str] = []
    for part in TOKEN_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append(r"\textbf{" + inline_plain(part[2:-2]) + "}")
        else:
            out.append(inline_plain(part))
    return "".join(out)


def inline_plain(text: str) -> str:
    out: list[str] = []
    for part in URL_RE.split(text):
        if not part:
            continue
        if URL_RE.fullmatch(part):
            url = part.rstrip(".,;")
            # Закрывающая скобка принадлежит тексту, если открывающей внутри адреса нет
            while url.endswith(")") and url.count("(") < url.count(")"):
                url = url[:-1]
            tail = part[len(url):]
            out.append(r"\url{" + url + "}" + escape(tail))
        else:
            out.append(escape(part))
    return "".join(out)


def column_weights(columns: int, table_index: int) -> list[float]:
    weights = META.get("table_column_weights", {}).get(str(table_index))
    if not weights or len(weights) != columns:
        weights = [1 / columns] * columns
    return weights


def column_specs(columns: int, table_index: int) -> str:
    weights = column_weights(columns, table_index)
    specs = []
    for weight in weights:
        specs.append(
            r">{\RaggedRight\arraybackslash}p{\dimexpr "
            + f"{weight:.4f}"
            + r"\linewidth-2\tabcolsep-2\arrayrulewidth\relax}"
        )
    return "|" + "|".join(specs) + "|"


def needspace_for(path: Path) -> int:
    """Место под рисунок: высота изображения плюс две трёхстрочные подписи."""
    height = 0.0
    if path.exists():
        with pymupdf.open(path) as document:
            height = document[0].rect.height
    return int(round(height + 2 * 3 * 11.4 + 12))


def main() -> int:
    text = SRC.read_text("utf-8")
    lines = text.split("\n")
    out: list[str] = [PREAMBLE]
    out.append(r"\noindent УДК " + escape(META["udc"]) + r"\par")
    index = 0
    table_number = 0
    figure_number = 0
    in_references = False
    while index < len(lines):
        raw = lines[index]
        line = raw.strip()
        if not line:
            index += 1
            continue
        if line.startswith("# "):
            out.append(
                r"\begin{center}\bfseries\fontsize{14}{17}\selectfont "
                + inline(line[2:])
                + r"\end{center}"
            )
            index += 1
            continue
        if line.startswith("### "):
            out.append(r"\subsection*{" + inline(line[4:]) + "}")
            index += 1
            continue
        if line.startswith("## "):
            heading = line[3:].strip()
            in_references = heading == "Литература"
            out.append(r"\section*{" + inline(heading) + "}")
            index += 1
            continue
        match = re.match(r"^!\[(.*?)\]\((.+?)\)(?:\{width=(\d+)\})?$", line)
        if match:
            rel = Path(match.group(2)).with_suffix(".pdf").as_posix()
            width = match.group(3) or "150"
            # Рисунок и подписи оформляем плавающим блоком: LaTeX сам подбирает
            # место в верхней или нижней части страницы, поэтому в тексте не
            # остаётся провалов, а изображение не отрывается от подписи.
            block = [r"\begin{figure}[!htbp]", r"\centering"]
            block.append(
                r"\includegraphics[width="
                + width
                + r"mm]{"
                + rel
                + r"}"
            )
            index += 1
            while index < len(lines) and not lines[index].strip():
                index += 1
            caption_lines = 0
            while index < len(lines) and re.match(r"^(Рисунок|Figure)\s", lines[index]):
                block.append(r"\nopagebreak\pubcaption{" + inline(lines[index].strip()) + "}")
                caption_lines += 1
                index += 1
                while index < len(lines) and not lines[index].strip():
                    index += 1
            block.append(r"\end{figure}")
            out.extend(block)
            figure_number += 1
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
            caption_ru = ""
            caption_en = ""
            if out and out[-1].startswith(r"\pubcaption{"):
                caption_en = out.pop()
            if out and out[-1].startswith(r"\pubcaption{"):
                caption_ru = out.pop()
            # Подписи вносим в первую головку longtable: тогда они не могут
            # остаться внизу страницы без таблицы, а при переносе повторяется
            # только шапка, без подписей.
            spec = column_specs(columns, table_number)
            weights = column_weights(columns, table_number)
            # Таблица набирается longtable: она может переноситься между
            # страницами, повторяя шапку. Резерв в восемь строк гарантирует,
            # что на странице окажутся подпись, шапка и несколько строк,
            # и таблица не начнётся одной шапкой у нижнего края.
            head_cells = " & ".join(
                r"\textbf{" + inline(cell) + "}" for cell in rows[0]
            )
            span = (
                r"\multicolumn{" + str(columns) + r"}{@{}p{\dimexpr\linewidth"
                r"-2\tabcolsep\relax}@{}}{"
            )
            # Короткие таблицы набираются tabular: она не переносится между
            # страницами, поэтому шапка не может остаться на предыдущей
            # странице отдельно от строк. Длинные таблицы по-прежнему идут
            # через longtable с повторяющейся шапкой.
            short = len(rows) <= 12
            if short:
                body = [
                    r"\par\needspace{" + str(90 + 26 * len(rows)) + r"pt}",
                    r"\pubtablefont",
                    r"\noindent",
                    r"\begin{tabular}{" + spec + "}",
                    r"\hline",
                    span + caption_ru + r"\par " + caption_en + r"} \\",
                    r"\hline",
                    head_cells + r" \\ \hline",
                ]
            else:
                body = [
                    r"\par\needspace{" + str(90 + 40) + r"pt}",
                    r"\pubtablefont",
                    r"\begin{longtable}{" + spec + "}",
                    r"\hline",
                    span + caption_ru + r"\par " + caption_en + r"} \\",
                    r"\hline",
                    head_cells + r" \\ \hline",
                    r"\endfirsthead",
                    r"\hline",
                    head_cells + r" \\ \hline",
                    r"\endhead",
                    r"\hline",
                    r"\endfoot",
                ]
            for position, cells in enumerate(rows[1:], 1):
                rendered = [
                    r"\textbf{" + inline(cell) + "}" if position == 0 else inline(cell)
                    for cell in cells
                ]
                body.append(" & ".join(rendered) + r" \\ \hline")
            body.append(r"\end{tabular}" if short else r"\end{longtable}")
            body.append(r"\par\addvspace{6pt}")
            out.extend(body)
            continue
        if in_references:
            match = re.match(r"^(\d+)\.\s+(.*)$", line)
            if match:
                out.append(r"\pubref{" + inline(match.group(1) + ". " + match.group(2)) + "}")
                index += 1
                continue
        if line.startswith("Примечание."):
            out.append(r"\pubnote{" + inline(line) + "}")
            index += 1
            continue
        if re.match(r"^(Таблица|Table|Рисунок|Figure)\s", line):
            out.append(r"\pubcaption{" + inline(line) + "}")
            index += 1
            continue
        if line.startswith(("**Ключевые слова:**", "**Keywords:**")):
            out.append(r"\noindent " + inline(line) + r"\par")
            index += 1
            continue
        out.append(inline(line) + r"\par")
        index += 1
    out.append(r"\end{document}")

    # В корне PUB-002 остаётся единственный .tex (main.tex) — точка входа.
    # Вспомогательные файлы xelatex и PDF живут только в build/latex: случайные
    # копии в корне (от ручных прогонов) удаляются ДО компиляции, иначе xelatex
    # подхватит чужой main.aux и упадёт с «Missing \begin{document}».
    OUT.mkdir(parents=True, exist_ok=True)
    for stray in ("main.pdf", "main.aux", "main.log", "main.synctex.gz"):
        extra = ROOT / stray
        if extra.exists():
            extra.unlink()
    TEX.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    for _ in range(2):
        result = subprocess.run(
            [
                "xelatex",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "-output-directory=" + str(OUT),
                str(TEX),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            log = OUT / "main.log"
            snippet = log.read_text("utf-8", "replace")[-4000:] if log.exists() else result.stdout[-4000:]
            print("xelatex failed", file=sys.stderr)
            print(snippet, file=sys.stderr)
            return 1
    with pymupdf.open(PDF) as document:
        pages = document.page_count
    print(f"pdf={PDF.stat().st_size} pages={pages} figures={figure_number} tables={table_number}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
