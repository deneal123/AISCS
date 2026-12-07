# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.9,<4"]
# ///
"""Автопроверка рисунков: находят ли подписи под заливкой и не выходят ли за холст."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import matplotlib.text as mtext
import matplotlib.patches as mpatches
import build_figures as bf

problems: list[str] = []
current = {"name": "?"}


def bbox_overlap(a, b):
    x0 = max(a.x0, b.x0); x1 = min(a.x1, b.x1)
    y0 = max(a.y0, b.y0); y1 = min(a.y1, b.y1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return (x1 - x0) * (y1 - y0)


def inspect(fig):
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    texts = [t for t in fig.findobj(mtext.Text) if t.get_visible() and t.get_text().strip()]
    patches = [p for p in fig.findobj(mpatches.Patch)
               if p.get_visible() and p.get_facecolor()[3] > 0.4]
    rects = [(t, t.get_window_extent(r)) for t in texts]
    prects = [(p, p.get_window_extent(r)) for p in patches]
    for t, tb in rects:
        area = max(tb.width * tb.height, 1e-6)
        for p, pb in prects:
            ov = bbox_overlap(tb, pb) / area
            # текст считается закрытым, если он почти целиком лежит под более поздней заливкой
            if ov > 0.8 and p.get_zorder() >= t.get_zorder():
                order_ok = id(p) > id(t)
                if order_ok:
                    problems.append(
                        f"{current['name']}: текст {t.get_text()[:40]!r} лежит под заливкой "
                        f"{type(p).__name__} (покрытие {ov:.0%}, zorder {t.get_zorder()}/{p.get_zorder()})"
                    )
                    break
    # текст за пределами холста
    figbb = fig.bbox
    for t, tb in rects:
        if tb.x0 < figbb.x0 - 1 or tb.y1 > figbb.y1 + 1 or tb.x1 > figbb.x1 + 1 or tb.y0 < figbb.y0 - 1:
            problems.append(f"{current['name']}: текст {t.get_text()[:40]!r} выходит за холст")
    # текст, залезающий в область другого графика
    for ax in fig.axes:
        abb = ax.bbox
        for t, tb in rects:
            if t.axes is ax:
                continue
            ov = bbox_overlap(tb, abb) / max(tb.width * tb.height, 1e-6)
            if ov > 0.4:
                problems.append(
                    f"{current['name']}: текст {t.get_text()[:36]!r} залезает в область другого графика ({ov:.0%})"
                )
    # наложение подписей друг на друга
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            t1, b1 = rects[i]; t2, b2 = rects[j]
            ov = bbox_overlap(b1, b2) / max(min(b1.width * b1.height, b2.width * b2.height), 1e-6)
            if ov > 0.35:
                problems.append(
                    f"{current['name']}: подписи пересекаются {t1.get_text()[:24]!r} и {t2.get_text()[:24]!r} ({ov:.0%})"
                )


_orig_save = bf.save


def save(fig, name):
    current["name"] = name
    inspect(fig)
    _orig_save(fig, name)


bf.save = save
for fn in ("fig_overlap", "fig_rates", "fig_cost", "fig_contract", "fig_pairs",
           "fig_layer_model", "fig_role_layers", "fig_sensory_lists",
           "fig_nociception", "fig_funnel"):
    getattr(bf, fn)()

print("\n".join(problems) if problems else "чисто")
print(f"находок: {len(problems)}")
