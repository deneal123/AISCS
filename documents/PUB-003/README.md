# PUB-003 — разрыв между клиническими корпусами и открытыми средствами моделирования

**Название:** «Разрыв между клиническими корпусами и открытыми средствами моделирования при стимуляции спинного мозга».

**English:** The gap between clinical corpora and open modelling tools in spinal cord stimulation.

**Журнал:** «Биомедицинская радиоэлектроника», ISSN 1560-4136, специальность 2.2.12.
**Готовность по ИПР:** март 2027 г. **Статус:** черновик, не подан. **УДК:** 612.8:004.942 (предложен к редакционному уточнению).

## Вопрос и структура статьи

Статья завершает трёхчастный литературный обзор диссертации и отвечает на один вопрос: замыкается ли контур требований к синтетическому источнику данных, если объединить два независимо собранных корпуса — клинический и инструментальный. Замыкание определено как одновременное выполнение четырёх условий: целевая переменная не является классом стимула, оценка межсубъектна, выполнена внешняя проверка, сообщена неопределённость результата.

Тезисы работы Т1–Т4: цепь требований не замыкается (130 → 125 → 31 → 11 → 0); дефициты двух корпусов не аддитивны; оператор регистрации — единственное звено с измеримым критерием приёмки (ошибка 9,4 % и 29,7 % при допуске 32,9 % и 89,2 %); перенос между видами не закрывается ни одним корпусом.

Статья самостоятельна: она не ссылается на ранее опубликованные части обзора, не описывает собственную разработку и не утверждает, что синтетический источник уже создан. Её предмет — условия, при которых такое утверждение становится проверяемым.

## Структура каталога

| Путь | Назначение |
|---|---|
| [manuscript/manuscript-source.md](manuscript/manuscript-source.md) | Исходный текст с ключами цитирования `[S219]` и списком «ключ \| описание» |
| [manuscript/manuscript-body.md](manuscript/manuscript-body.md) | Собранный текст с нумерованными ссылками (выход нормализатора) |
| [manuscript/metrics.json](manuscript/metrics.json) | Пересчёт всех чисел статьи из двух закреплённых артефактов |
| [manuscript/plan-pub003.md](manuscript/plan-pub003.md) | Список дел и микро-отчёты |
| [tools/normalize_refs.py](tools/normalize_refs.py) | Нумерация ссылок по первому упоминанию |
| [tools/audit_corpus.py](tools/audit_corpus.py) | Пересчёт метрик из `extraction.csv` и `registry.json` |
| [tools/build_latex.py](tools/build_latex.py) | `main.tex` (точка входа) и `build/latex/main.pdf` через XeLaTeX |
| [tools/build_docx.py](tools/build_docx.py) | DOCX (Times New Roman 12 pt, интервал 2,0) |
| [tools/build_pdf.py](tools/build_pdf.py) | PDF и HTML по правилам журнала |
| [tools/export_word.ps1](tools/export_word.ps1) | DOC 97-2003, Word-PDF и статистика Word через COM (через `%TEMP%`) |
| [figures/build_figures.py](figures/build_figures.py) | Четыре рисунка (PNG 400 dpi, PDF, SVG) |
| [metadata.json](metadata.json) | Названия, УДК, подписи, веса колонок таблиц |
| [journal-profile.json](journal-profile.json) | Требования издателя и фактическая сверка |
| [audit.md](audit.md) | Научная, текстовая и визуальная проверка |
| [legacy/](legacy/) | Прежняя редакция от 24.10.2026, не используется сборщиками |

## Сборка

Из этого каталога, по порядку:

```
uv run --no-project tools/normalize_refs.py     # ссылки и manuscript-body.md
uv run --no-project tools/audit_corpus.py       # manuscript/metrics.json
uv run --no-project figures/build_figures.py    # четыре рисунка в трёх форматах
uv run --no-project tools/build_latex.py        # main.tex и build/latex/main.pdf
uv run --no-project tools/build_docx.py         # build/article.docx
uv run --no-project tools/build_pdf.py --spacing 1.5   # build/article-spacing15.pdf
powershell.exe -NoProfile -File tools/export_word.ps1   # build/article.doc и build/article-word.pdf
```

Проверки: `uv run --no-project build/lint.py`, `build/spell.py`, `build/checks.py`, `build/stats.py`.

## Текущие метрики (03.12.2026)

| Показатель | Значение |
|---|---:|
| Объём основного текста | 7 620 слов |
| Объём файла целиком | 9 538 слов |
| Аннотация / Abstract | 274 / 523 слова |
| Источников | 36 |
| Таблиц | 8 |
| Рисунков | 3 |
| XeLaTeX | 20 страниц |
| PDF при интервале 1,5 | 22 страницы |
| Word при двойном интервале | 34 страницы |

Ориентир издателя — не более 20 страниц. При двойном интервале Word даёт 34 страницы; превышение объясняется восемью таблицами и тремя рисунками. При подаче таблицы 4 и 8 выносятся в дополнительный файл, что сокращает объём.

Авторы, контакты и сопроводительные документы требуют подтверждения. УДК предложен для редакционного уточнения.