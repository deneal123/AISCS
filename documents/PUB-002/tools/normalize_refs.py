# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Присваивает ссылкам номера по первому упоминанию и собирает manuscript-body.md.

Источник — manuscript-source.md: в тексте стоят ключи вида [S219] или [S219,S738],
а список литературы состоит из строк «ключ | описание». Скрипт проверяет, что
каждый ключ цитируется и каждая цитата имеет описание, затем нумерует по порядку
первого появления.
"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANUSCRIPT = HERE.parent / "manuscript"
SRC = MANUSCRIPT / "manuscript-source.md"
OUT = MANUSCRIPT / "manuscript-body.md"
MARK = re.compile(r"\[(S\d{3}(?:,\s*S\d{3})*)\]")


def main() -> None:
    text = SRC.read_text(encoding="utf-8")
    body, sep, tail = text.partition("\n## Литература\n")
    if not sep:
        raise SystemExit("не найден раздел «## Литература»")
    ref_block, sep2, abstract = tail.partition("\n## Abstract\n")
    if not sep2:
        raise SystemExit("не найден раздел «## Abstract»")

    refs: dict[str, str] = {}
    for raw in ref_block.strip().splitlines():
        line = raw.strip()
        if not line:
            continue
        key, bar, rest = line.partition("|")
        if not bar:
            raise SystemExit(f"строка списка литературы без разделителя: {line}")
        key = key.strip()
        if key in refs:
            raise SystemExit(f"повтор ключа {key}")
        refs[key] = rest.strip()

    numbering: dict[str, int] = {}

    def repl(match: re.Match[str]) -> str:
        nums = []
        for key in [k.strip() for k in match.group(1).split(",")]:
            if key not in refs:
                raise SystemExit(f"цитата без описания: {key}")
            if key not in numbering:
                numbering[key] = len(numbering) + 1
            nums.append(numbering[key])
        return "[" + ", ".join(str(n) for n in nums) + "]"

    new_body = MARK.sub(repl, body)

    missing = [k for k in refs if k not in numbering]
    if missing:
        raise SystemExit("описаны, но не цитируются: " + ", ".join(missing))
    if len(numbering) != len(refs):
        raise SystemExit("число ключей не совпало")

    lines = [f"{numbering[k]}. {refs[k]}" for k in sorted(refs, key=lambda k: numbering[k])]
    out = (
        new_body.rstrip()
        + "\n\n## Литература\n\n"
        + "\n\n".join(lines)
        + "\n\n## Abstract\n"
        + abstract.rstrip()
        + "\n"
    )
    OUT.write_text(out, encoding="utf-8", newline="\n")

    words = len(new_body.split())
    print(f"ссылок: {len(refs)}, слов в теле: {words}, символов: {len(out)}")


if __name__ == "__main__":
    main()
