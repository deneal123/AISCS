# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Собирает PDF-превью статьи из manuscript/manuscript-body.md через Edge headless.

Word COM на этой машине зависает на ExportAsFixedFormat, поэтому PDF-превью
строится независимым маршрутом: Markdown -> HTML (стили журнала) -> Edge
--headless --print-to-pdf. PDF не является файлом для подачи (журнал требует
.doc), он нужен для вычитки и внутренней проверки вёрстки.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BODY = ROOT / "manuscript" / "manuscript-body.md"
BUILD = ROOT / "build"
EDGE = pathlib.Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
META = json.loads((ROOT / "metadata.json").read_text("utf-8"))

CSS = """
@page { size: A4; margin: 20mm 10mm 25mm 30mm; }
h1, h2, h3, table, figure { break-after: auto; }
h2 + p, h3 + p { break-before: avoid; }
html { font-family: 'Times New Roman', 'Liberation Serif', serif; }
body { font-size: 12pt; line-height: var(--spacing, 2); margin: 0; text-align: justify;
       hyphens: auto; -webkit-hyphens: auto; }
h1 { font-size: 14pt; line-height: 1.4; text-align: center; margin: 0 0 12pt 0;
     font-weight: bold; }
h2 { font-size: 12pt; line-height: 1.4; margin: 2pt 0 0.5pt 0; font-weight: bold;
     page-break-after: avoid; }
h3 { font-size: 12pt; line-height: 1.4; margin: 2pt 0 0.5pt 0; font-weight: bold;
     font-style: italic; page-break-after: avoid; }
p { margin: 0; text-indent: 12.5mm; orphans: 2; widows: 2; }
p.udc { text-align: left; margin: 0 0 6pt 0; text-indent: 0; }
p.caption { font-size: 9.2pt; line-height: 1.12; text-indent: 0; text-align: left;
            margin: 1pt 0 2pt 0; }
p.caption-en { font-size: 9.2pt; line-height: 1.12; text-indent: 0; text-align: left;
               margin: 0 0 3pt 0; font-style: italic; }
figure { margin: 1pt 0 0 0; text-align: center; page-break-inside: avoid; }
figure figcaption { font-size: 9.2pt; line-height: 1.12; text-indent: 0;
         text-align: left; margin: 1pt 0 2pt 0; }
figure figcaption.cap-en { font-style: italic; margin: 0 0 3pt 0; }
figure img { width: 150mm; max-width: 100%; }
figure.w140 img { width: 140mm; }
figure.w130 img { width: 130mm; }
figure.w120 img { width: 120mm; }
figure.w110 img { width: 110mm; }
figure.w100 img { width: 100mm; }
figure.w90 img { width: 90mm; }
figure.w85 img { width: 85mm; }
figure.w92 img { width: 92mm; }
figure.w106 img { width: 106mm; }
figure.w97 img { width: 97mm; }
figure.w110 img { width: 110mm; }
figure.w84 img { width: 84mm; }
figure.w126 img { width: 126mm; }
figure.w115 img { width: 115mm; }
figure.w105 img { width: 105mm; }
figure.w125 img { width: 125mm; }
p.figure-link { text-align: center; margin: 8pt 0 2pt 0; }
ol { margin: 0 0 6pt 0; padding-left: 14pt; }
ol li { margin: 0 0 3pt 0; text-align: justify; font-size: 10pt;
        line-height: 1.3; }
table.keep { page-break-inside: avoid; }
table { width: 100%; border-collapse: collapse; font-size: 7.6pt; line-height: 1.0;
        margin: 2pt 0 2pt 0; }
p.tcap { page-break-after: avoid; break-after: avoid; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
th, td { border: 0.5pt solid #000; padding: 1.1pt 3.5pt; vertical-align: top;
         text-align: left; }
th { font-weight: bold; }
strong { font-weight: bold; }
.ref { font-size: 8.6pt; line-height: 1.28; margin: 0;
       padding-left: 14pt; text-indent: -14pt; page-break-inside: avoid; }
p.note { font-size: 8.6pt; line-height: 1.12; margin: 2pt 0 4pt 0; text-align: justify;
         text-indent: 0; }
p.en-abstract { font-size: 10.5pt; line-height: 1.10; margin: 0 0 2pt 0;
       text-align: justify; }
p.en-abstract strong { font-weight: bold; }
/* Английский реферат всегда начинается с новой страницы: иначе заголовок с
   первым абзацем остаются внизу листа, а остальные абзацы уходят вперёд. */
h2.abstract-page { break-before: page; page-break-before: always; }
"""


NBSP = "\u00a0"
DIGIT_GROUP = re.compile(r"(?<=\d) (?=\d{3}(?!\d))")


def no_break_numbers(text: str) -> str:
    """Неразрывный пробел внутри групп разрядов: 166 700 -> 166\u00a0700."""
    return DIGIT_GROUP.sub(NBSP, text)


def inline_bold(text: str) -> str:
    esc = html.escape(text, quote=False)
    esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
    return no_break_numbers(esc)


def image_data_uri(rel: str) -> str:
    path = (ROOT / rel).resolve()
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{payload}"


def convert(markdown: str) -> str:
    lines = markdown.split("\n")
    out: list[str] = []
    paragraph: list[str] = []
    index = 0
    is_references = False
    in_abstract_en = False

    def flush() -> None:
        if not paragraph:
            return
        text = " ".join(paragraph).strip()
        paragraph.clear()
        if not text:
            return
        if text.startswith("Примечание."):
            out.append(f'<p class="note">{inline_bold(text)}</p>')
        elif re.match(r"^Таблица \d+\.", text):
            out.append(f'<p class="caption tcap">{inline_bold(text)}</p>')
        elif re.match(r"^Table \d+\.", text):
            out.append(f'<p class="caption-en tcap">{inline_bold(text)}</p>')
        elif re.match(r"^Рисунок \d+\.", text):
            out.append(f'<p class="caption">{inline_bold(text)}</p>')
        elif re.match(r"^Figure \d+\.", text):
            out.append(f'<p class="caption-en">{inline_bold(text)}</p>')
        elif re.match(r"^\d+\.\s", text):
            out.append(f'<p class="ref">{inline_bold(text)}</p>')
        elif in_abstract_en:
            out.append(f'<p class="en-abstract">{inline_bold(text)}</p>')
        else:
            out.append(f"<p>{inline_bold(text)}</p>")

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if not stripped:
            flush()
            index += 1
            continue

        if stripped.startswith("|"):
            flush()
            rows: list[str] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append(lines[index].strip())
                index += 1
            cells = [[c.strip() for c in row.strip("|").split("|")] for row in rows]
            cells = [c for c in cells if not all(re.fullmatch(r":?-{2,}:?", v or "") for v in c)]
            if not cells:
                continue
            head, body_rows = cells[0], cells[1:]
            # Небольшие таблицы нельзя разрывать между страницами: строка-хвост
            # на следующей странице отделяется от заголовка.
            tcls = ""
            out.append(f"<table{tcls}>")
            out.append("<thead><tr>" + "".join(f"<th>{inline_bold(c)}</th>" for c in head) + "</tr></thead>")
            out.append("<tbody>")
            for row in body_rows:
                out.append("<tr>" + "".join(f"<td>{inline_bold(c)}</td>" for c in row) + "</tr>")
            out.append("</tbody></table>")
            continue

        match = re.match(r"^!\[(.*?)\]\((.+?)\)(?:\{width=(\d+)\})?$", stripped)
        if match:
            flush()
            alt, rel = match.group(1), match.group(2)
            width = match.group(3)
            cls = f' style="width:{width}mm"' if width else ""
            index += 1
            # Подписи к рисунку забираем внутрь <figure>, иначе английская подпись
            # отрывается от изображения при переносе страницы.
            caps: list[tuple[str, str]] = []
            probe = index
            for cls_cap, pat in (("cap", r"^Рисунок \d+\."), ("cap-en", r"^Figure \d+\.")):
                while probe < len(lines) and not lines[probe].strip():
                    probe += 1
                if probe < len(lines) and re.match(pat, lines[probe].strip()):
                    caps.append((cls_cap, lines[probe].strip()))
                    probe += 1
                else:
                    break
            if caps:
                index = probe
                caption_html = "".join(
                    f'<figcaption class="{c}">{inline_bold(txt)}</figcaption>' for c, txt in caps
                )
                out.append(
                    f'<figure><img{cls} src="{image_data_uri(rel)}" alt="{html.escape(alt, quote=True)}">'
                    f"{caption_html}</figure>"
                )
            else:
                out.append(
                    f'<figure><img{cls} src="{image_data_uri(rel)}" alt="{html.escape(alt, quote=True)}"></figure>'
                )
            continue

        if stripped.startswith("### "):
            flush()
            out.append(f"<h3>{inline_bold(stripped[4:])}</h3>")
            index += 1
            continue
        if stripped.startswith("## "):
            flush()
            heading = stripped[3:].strip()
            is_references = heading == "Литература"
            in_abstract_en = heading.lower() == "abstract"
            cls = ' class="abstract-page"' if in_abstract_en else ""
            out.append(f"<h2{cls}>{inline_bold(heading)}</h2>")
            index += 1
            continue
        if stripped.startswith("# "):
            flush()
            out.append(f"<h1>{inline_bold(stripped[2:])}</h1>")
            if META.get("udc"):
                out.append(f'<p class="udc">УДК {html.escape(META["udc"])}</p>')
            index += 1
            continue

        if re.match(r"^\d+\.\s", stripped):
            flush()
            items: list[str] = []
            while index < len(lines) and re.match(r"^\d+\.\s", lines[index].strip()):
                items.append(lines[index].strip())
                index += 1
            if is_references:
                for item in items:
                    out.append(f'<p class="ref">{inline_bold(item)}</p>')
                continue
            out.append('<ol start="%d">' % int(re.match(r"^(\d+)", items[0]).group(1)))
            for item in items:
                out.append("<li>" + inline_bold(re.sub(r"^\d+\.\s+", "", item)) + "</li>")
            out.append("</ol>")
            continue

        paragraph.append(stripped)
        index += 1

    flush()
    document = (
        "<!doctype html><html lang=\"ru\"><head><meta charset=\"utf-8\">"
        f"<title>PUB-002</title><style>{CSS}</style></head><body>"
        + "\n".join(out)
        + "</body></html>"
    )
    return document


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--spacing", default="2", choices=("2", "1.5"),
                        help="межстрочный интервал: 2 — требование журнала, 1.5 — оценка объёма")
    args = parser.parse_args()
    suffix = "preview" if args.spacing == "2" else "spacing15"

    markdown = BODY.read_text(encoding="utf-8")
    document = convert(markdown)
    if args.spacing != "2":
        document = document.replace("<style>", f'<style>:root{{--spacing:{args.spacing}}}', 1)

    out_html = BUILD / f"article-{suffix}.html"
    out_pdf = BUILD / f"article-{suffix}.pdf"
    BUILD.mkdir(parents=True, exist_ok=True)
    out_html.write_text(document, encoding="utf-8")
    if out_pdf.exists():
        out_pdf.unlink()
    result = subprocess.run(
        [
            str(EDGE),
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_pdf}",
            out_html.as_uri(),
        ],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if not out_pdf.exists():
        print(result.stdout[-2000:], result.stderr[-2000:])
        return 1
    print(f"html={out_html.stat().st_size} pdf={out_pdf.stat().st_size} out={out_pdf.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())