# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26"]
# ///
"""Ассеты доклада PRES-001.

Источники: manuscript/metrics.json статьи PUB-003 (корпуса, цепь требований,
оператор, мощность) и корпус эпизодов цифрового двойника. Один рисунок —
одна мысль: внутреннего заголовка нет, утверждение несёт заголовок слайда.
Каждый файл попадает в document/assets/generated вместе с манифестом.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "document" / "assets" / "generated"
METRICS = ROOT.parent / "publications" / "documents" / "PUB-003" / "manuscript" / "metrics.json"
EPISODES = Path(r"R:/Aspa/.work/connectome-routing-20261028/twin-dataset/episodes.jsonl")

INK = "#1a1a1a"
DARK = "#3f3f3f"
GREY = "#6f6f6f"
MID = "#a9a9a9"
LIGHT = "#dcdcdc"
PALE = "#f2f2f2"
ACCENT = "#8f3a30"

plt.rcParams.update({
    "font.family": ["Arial", "DejaVu Sans"], "font.size": 10,
    "axes.linewidth": 0.9, "axes.edgecolor": INK, "axes.labelcolor": INK,
    "xtick.color": INK, "ytick.color": INK,
    "savefig.dpi": 400, "figure.facecolor": "white", "text.color": INK,
})

W = 6.3
M = json.loads(METRICS.read_text("utf-8"))
manifest = []


def dec(value, digits=1):
    return f"{value:.{digits}f}".replace(".", ",")


def save(fig, name, sources, note):
    path = OUT / f"{name}.png"
    fig.savefig(path, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    manifest.append({
        "asset": f"document/assets/generated/{name}.png",
        "generated_by": "scripts/build_assets.py",
        "sources": sources,
        "note": note,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    })
    print("ok", name)


def clean(ax, grid="x", size=9):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if grid:
        ax.grid(axis=grid, color=LIGHT, linewidth=0.6, zorder=0)
        ax.set_axisbelow(True)
    ax.tick_params(length=2.5, labelsize=size)


# ---------------------------------------------------------------- отдельные

def fig_funnel():
    stages = ["выявлено поиском", "после снятия дубликатов", "запрошен полный текст",
              "получено отчётов", "включено в корпус"]
    vals = [403, 382, 197, 132, 130]
    y = np.arange(len(stages))[::-1]
    fig, ax = plt.subplots(figsize=(3.15, 2.25))
    ax.barh(y, vals, height=0.52, color=[LIGHT, LIGHT, MID, DARK, INK],
            edgecolor=INK, linewidth=0.7, zorder=3)
    for yy, v in zip(y, vals, strict=True):
        ax.text(v + 7, yy, str(v), va="center", fontsize=12.5, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels(stages, fontsize=10.5)
    ax.set_xlim(0, 470)
    ax.set_xlabel("Публикаций", fontsize=10, labelpad=2)
    clean(ax, "x")
    ax.tick_params(axis="y", length=0)
    save(fig, "funnel",
         ["PUB-001 neiro-miet/manuscript.md:67", "PUB-003 metrics.json: clinical.records"],
         "Отбор публикаций первого обзора: 403 -> 130")


def fig_access():
    modes = [("не указан", "not_reported"), ("открыт", "open"), ("по запросу", "on_request"),
             ("закрыт", "closed"), ("контролируемый", "controlled"), ("частично", "partial")]
    allv = [M["clinical"]["access"][key] for _, key in modes]
    ecap = [M["clinical"]["ecap"]["access"].get(key, 0) for _, key in modes]
    y = np.arange(len(modes))[::-1]
    fig, ax = plt.subplots(figsize=(3.15, 2.55))
    ax.barh(y + 0.19, allv, height=0.34, color=LIGHT, edgecolor=INK, linewidth=0.6,
            label="все 130 работ", zorder=2)
    ax.barh(y - 0.19, ecap, height=0.34, color=ACCENT, edgecolor=INK, linewidth=0.6,
            label="12 работ с записями ECAP", zorder=3)
    for yy, v in zip(y + 0.19, allv, strict=True):
        ax.text(v + 1.8, yy, str(v), va="center", fontsize=10)
    for yy, v in zip(y - 0.19, ecap, strict=True):
        ax.text(v + 1.8, yy, str(v), va="center", fontsize=10, color=ACCENT, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels([name for name, _ in modes], fontsize=10.5)
    ax.set_xlim(0, 104)
    ax.set_xlabel("Работ", fontsize=10, labelpad=2)
    clean(ax, "x")
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.26), ncol=2, frameon=False,
              fontsize=9.5, handlelength=1.2, columnspacing=1.6)
    save(fig, "access", ["PUB-003 metrics.json: clinical.access, clinical.ecap.access"],
         "Режим доступа к корпусу и к записям ECAP; ни одна запись ECAP не открыта")


def fig_chain():
    stages = ["включено в корпус", "целевая переменная\nне класс стимула",
              "межсубъектная\nоценка", "внешняя\nпроверка",
              "сообщённый разброс\nоценки"]
    vals = [130, 125, 31, 11, 0]
    y = np.arange(len(stages))[::-1]
    fig, ax = plt.subplots(figsize=(W, 2.55))
    ax.barh(y, vals, height=0.5, color=[MID, DARK, DARK, DARK, ACCENT],
            edgecolor=INK, linewidth=0.7, zorder=3)
    for yy, v in zip(y, vals, strict=True):
        ax.text(v + 3, yy, str(v), va="center", fontsize=12.5, fontweight="bold",
                color=ACCENT if v == 0 else INK)
    ax.set_yticks(y)
    ax.set_yticklabels(stages, fontsize=9.5, linespacing=1.05)
    ax.set_xlim(0, 148)
    ax.set_xlabel("Работ, прошедших все предыдущие звенья", fontsize=10, labelpad=2)
    clean(ax, "x")
    ax.tick_params(axis="y", length=0)
    save(fig, "chain", ["PUB-003 metrics.json: clinical.chain_nested"],
         "Цепь требований к целевой записи: 130 -> 125 -> 31 -> 11 -> 0")


def fig_layers():
    labels = ["L1 структура\nсвязей", "L2 нейронная\nдинамика",
              "L3 тело\nи среда", "L4 оператор\nрегистрации"]
    full = [5, 16, 4, 0]
    part = [9, 4, 2, 1]
    none = [18, 12, 26, 31]
    y = np.arange(len(labels))[::-1]
    fig, ax = plt.subplots(figsize=(W, 2.3))
    ax.barh(y, full, height=0.46, color=INK, edgecolor=INK, linewidth=0.7, zorder=3,
            label="полное")
    ax.barh(y, part, left=full, height=0.46, color=MID, edgecolor=INK, linewidth=0.7,
            zorder=3, label="частичное")
    ax.barh(y, none, left=np.array(full) + np.array(part), height=0.46, color=LIGHT,
            edgecolor=INK, linewidth=0.7, zorder=3, label="отсутствует")
    for yy, f, p, n in zip(y, full, part, none, strict=True):
        if f:
            ax.text(f / 2, yy, str(f), ha="center", va="center", color="white",
                    fontsize=10.5, fontweight="bold")
        if p:
            ax.text(f + p / 2, yy, str(p), ha="center", va="center", fontsize=10.5)
        if n:
            ax.text(f + p + n / 2, yy, str(n), ha="center", va="center", fontsize=10.5)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=10, linespacing=1.05)
    ax.set_xlim(0, 32)
    ax.set_xlabel("Средств моделирования из 32", fontsize=10, labelpad=2)
    clean(ax, "x")
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.30), ncol=3, frameon=False,
              fontsize=10, handlelength=1.3, columnspacing=1.8)
    save(fig, "layers", ["PUB-003 metrics.json: tools.layers"],
         "Покрытие четырёх слоёв описания 32 средствами моделирования")


SITES = [("abdomen_behavioural", "поведенческая\nточка"), ("abdomen_posterior", "заднее\nбрюшко"),
         ("abdomen_anterior", "переднее\nбрюшко"), ("abdomen_front", "передний\nкрай"),
         ("thorax", "грудь"), ("brain", "мозг")]


def fig_heatmap(rows):
    currents = sorted({r["current_na"] for r in rows})[::-1]
    grid = np.zeros((len(SITES), len(currents)))
    for i, (site, _) in enumerate(SITES):
        for j, cur in enumerate(currents):
            sel = [r for r in rows if r["reason"] == site and r["current_na"] == cur]
            grid[i, j] = sum("escape" in r["labels"] for r in sel) / max(len(sel), 1)
    fig, ax = plt.subplots(figsize=(W, 2.85))
    im = ax.imshow(grid, cmap="Greys", vmin=0, vmax=1, aspect="auto")
    for i in range(len(SITES)):
        for j in range(len(currents)):
            n = int(round(grid[i, j] * 3))
            ax.text(j, i, f"{n}/3", ha="center", va="center", fontsize=10.5,
                    color="white" if grid[i, j] > 0.55 else INK)
    ax.set_xticks(range(len(currents)))
    ax.set_xticklabels([("0" if c == 0 else f"{abs(int(c))}") for c in currents], fontsize=10)
    ax.set_yticks(range(len(SITES)))
    ax.set_yticklabels([name for _, name in SITES], fontsize=10, linespacing=1.05)
    ax.set_xlabel("Ток стимуляции, нА (по модулю)", fontsize=10, labelpad=2)
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=0.026, pad=0.012)
    cb.set_label("доля эпизодов\nс побегом", fontsize=9)
    cb.set_ticks([0, 0.5, 1])
    cb.ax.set_yticklabels(["0", "0,5", "1"], fontsize=9)
    cb.outline.set_visible(False)
    save(fig, "twin-heatmap", [str(EPISODES), "labels, reason, current_na (126 эпизодов)"],
         "Доля эпизодов с побегом по точке стимула и току, 126 эпизодов")


def fig_dose(rows):
    marks = {"abdomen_behavioural": "o", "abdomen_posterior": "s", "abdomen_anterior": "^",
             "abdomen_front": "D", "thorax": "v", "brain": "P"}
    fig, ax = plt.subplots(figsize=(W, 2.95))
    for site, name in SITES:
        xs, ys = [], []
        for cur in sorted({r["current_na"] for r in rows}):
            sel = [r for r in rows if r["reason"] == site and r["current_na"] == cur]
            if not sel:
                continue
            xs.append(abs(cur) / 1000.0)
            ys.append(np.mean([r["source_cell_count"] for r in sel]))
        hot = site in ("abdomen_behavioural", "abdomen_posterior")
        ax.plot(xs, ys, marker=marks[site], markersize=5.0, linewidth=1.3,
                color=INK if hot else MID,
                markerfacecolor="white" if hot else MID, label=name.replace("\n", " "))
    ax.axhline(833, color=ACCENT, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
    ax.text(6.2, 862, "побег на поведенческой точке — с 833 афферентов",
            fontsize=9, color=ACCENT, ha="left")
    ax.set_xlabel("Ток стимуляции, мкА (по модулю)", fontsize=10, labelpad=2)
    ax.set_ylabel("Набрано афферентов", fontsize=10)
    ax.set_xlim(0, 10.4)
    ax.set_ylim(0, 1320)
    clean(ax, "y", 9.5)
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="lower center", handlelength=1.4,
              columnspacing=1.0, labelspacing=0.25, bbox_to_anchor=(0.5, 1.0))
    save(fig, "twin-dose", [str(EPISODES), "source_cell_count, current_na, reason"],
         "Кривые набора афферентов по шести точкам стимуляции")


def fig_transfer():
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.55), gridspec_kw={"width_ratios": [1.15, 1]})
    ax = axes[0]
    names = ["ток", "набранные\nафференты", "спайки\nсети"]
    vals = [0.8188, 0.9969, 0.9997]
    bars = ax.bar(names, vals, width=0.52, color=[LIGHT, MID, DARK], edgecolor=INK,
                  linewidth=0.7, zorder=3)
    for bar, v in zip(bars, vals, strict=True):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.012, dec(v, 4),
                ha="center", va="bottom", fontsize=11, fontweight="bold", color=INK)
    ax.axhline(0.5, color=GREY, linewidth=0.8, linestyle=(0, (2, 2)), zorder=2)
    ax.set_ylim(0.4, 1.12)
    ax.set_ylabel("AUC", fontsize=10)
    ax.set_title("разделимость внутри одной точки", fontsize=9.5, pad=4)
    clean(ax, "y", 10)
    ax = axes[1]
    bars = ax.bar(["обучение", "новая\nточка"], [100.0, 71.4], width=0.48,
                  color=[DARK, ACCENT], edgecolor=INK, linewidth=0.7, zorder=3)
    for bar, v in zip(bars, [100.0, 71.4], strict=True):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 3, dec(v) + " %",
                ha="center", va="bottom", fontsize=10.5, fontweight="bold", color=INK)
    ax.set_ylim(0, 125)
    ax.set_ylabel("Верных меток, %", fontsize=10)
    ax.set_title("перенос порога", fontsize=9.5, pad=4)
    clean(ax, "y", 10)
    fig.subplots_adjust(wspace=0.34)
    save(fig, "twin-transfer", ["39-twin-dataset-2026-11-26.md, раздел 5"],
         "AUC внутри точки и точность переноса порога на удержанную точку")


# ---------------------------------------------------------------- пары

def _checks(ax):
    groups = ["проверки\n+ сценарий", "только\nкод", "только\nсценарий", "ничего"]
    vals = [20, 7, 4, 1]
    x = np.arange(4)
    ax.bar(x, vals, width=0.52, color=[INK, ACCENT, MID, LIGHT], edgecolor=INK,
           linewidth=0.7, zorder=3)
    for xx, v in zip(x, vals, strict=True):
        ax.text(xx, v + 0.5, str(v), ha="center", fontsize=11, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(groups, fontsize=8.5, linespacing=1.05)
    ax.set_ylim(0, 24)
    ax.set_ylabel("Средств из 32", fontsize=9)
    ax.set_title("проверки и сценарий", fontsize=10, pad=4)
    clean(ax, "y", 9)
    ax.tick_params(axis="x", length=0)


def _rates(ax):
    names = ["127 400\nнейронов", "166 700\nнейронов", "авторское\nсредство"]
    rates = [114.7, 3.08, 0.098]
    x = np.arange(3)
    ax.bar(x, rates, width=0.46, color=[INK, MID, LIGHT], edgecolor=INK, linewidth=0.7,
           zorder=3)
    ax.set_yscale("log")
    ax.set_ylim(0.05, 900)
    for xx, v in zip(x, rates, strict=True):
        ax.text(xx, v * 1.45, dec(v, 3 if v < 1 else 1), ha="center",
                fontsize=11, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=9)
    ax.set_xlabel("три работающих средства", fontsize=9, labelpad=2)
    ax.set_ylabel("Событий на нейрон в секунду", fontsize=9)
    ax.set_yticks([0.1, 1, 10, 100])
    ax.set_yticklabels(["0,1", "1", "10", "100"])
    ax.set_title("частота событий", fontsize=10, pad=4)
    clean(ax, "y", 9)
    ax.tick_params(axis="x", length=0)


def fig_checks():
    fig, ax = plt.subplots(figsize=(W, 2.4))
    _checks(ax)
    ax.set_title("")
    save(fig, "checks", ["PUB-002 manuscript-source.md (проверки и сценарии)"],
         "Совместный исход программных проверок и функционального сценария")


def fig_rates():
    fig, ax = plt.subplots(figsize=(W, 2.4))
    _rates(ax)
    ax.set_title("")
    save(fig, "rates", ["PUB-002 manuscript-source.md:161"],
         "Удельная частота событий у трёх средств: разброс в 1170 раз")


def fig_pair_quality():
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.35), gridspec_kw={"width_ratios": [1.15, 1]})
    _checks(axes[0])
    _rates(axes[1])
    fig.subplots_adjust(wspace=0.38)
    save(fig, "pair-quality",
         ["PUB-003 metrics.json: tools", "PUB-002 manuscript-source.md:161"],
         "Работающие средства расходятся в 1170 раз по частоте событий")


def _bridge(ax):
    pairs = [("структура\nи динамика", 0, 2.5), ("структура\nи тело", 0, 0.62),
             ("динамика\nи тело", 2, 2.0)]
    x = np.arange(len(pairs))
    obs = [p[1] for p in pairs]
    exp = [p[2] for p in pairs]
    w = 0.34
    ax.bar(x - w / 2, obs, width=w, color=INK, edgecolor=INK, linewidth=0.7, zorder=3,
           label="наблюдено")
    ax.bar(x + w / 2, exp, width=w, color="white", edgecolor=ACCENT, linewidth=1.1,
           hatch="///", zorder=3, label="ожидание при независимости")
    for xx, v in zip(x - w / 2, obs, strict=True):
        ax.text(xx, v + 0.06, str(v), ha="center", fontsize=11, fontweight="bold")
    for xx, v in zip(x + w / 2, exp, strict=True):
        ax.text(xx, v + 0.06, dec(v, 2), ha="center", fontsize=10.5, color=ACCENT)
    ax.set_xticks(x)
    ax.set_xticklabels([p[0] for p in pairs], fontsize=9.5, linespacing=1.05)
    ax.set_ylim(0, 3.5)
    ax.set_ylabel("Средств из 32", fontsize=9.5)
    ax.set_title("пары слоёв, покрытых полностью", fontsize=9.5, pad=4)
    clean(ax, "y", 9)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=9, loc="upper right", handlelength=1.3, borderpad=0.2)


def _matrix(ax):
    props = ["целевая переменная", "открытая запись", "оператор регистрации",
             "структура и динамика", "переиспользование"]
    series = [[2, 0, 0, 1, 0], [0, 1, 1, 0, 0], [2, 1, 0, 0, 0]]
    cols = ["клинический\nкорпус, 130", "средства\n32", "объеди-\nнение"]
    y = np.arange(len(props))[::-1]
    for j, values in enumerate(series):
        for yy, val in zip(y, values, strict=True):
            if val == 2:
                ax.scatter(j, yy, s=260, color=INK, edgecolor=INK, zorder=3)
            elif val == 1:
                ax.scatter(j, yy, s=260, color=MID, edgecolor=INK, linewidth=1.0, zorder=3)
            else:
                ax.scatter(j, yy, s=260, color="white", edgecolor=GREY, linewidth=1.0, zorder=3)
    ax.set_xticks(range(3))
    ax.set_xticklabels(cols, fontsize=10, linespacing=1.05)
    ax.set_yticks(y)
    ax.set_yticklabels(props, fontsize=10)
    ax.set_xlim(-0.5, 2.5)
    ax.set_ylim(-0.65, 4.5)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    ax.grid(axis="y", color=LIGHT, linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    handles = [
        plt.Line2D([], [], marker="o", linestyle="", color=INK, markersize=11, label="есть"),
        plt.Line2D([], [], marker="o", linestyle="", color=MID, markersize=11, label="частично"),
        plt.Line2D([], [], marker="o", linestyle="", markerfacecolor="white",
                   markeredgecolor=GREY, markersize=11, label="нет"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3,
              frameon=False, fontsize=9.5, handletextpad=0.3, columnspacing=1.6)


def fig_bridge():
    fig, ax = plt.subplots(figsize=(W, 2.4))
    _bridge(ax)
    ax.set_title("")
    save(fig, "bridge", ["PUB-003 metrics.json: tools.full_counts"],
         "Средств с полным покрытием обоих слоёв: 0 из 32 при ожидании 2,5")


def fig_pair_additivity():
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.35), gridspec_kw={"width_ratios": [1, 1.3]})
    _bridge(axes[0])
    _matrix(axes[1])
    fig.subplots_adjust(wspace=0.62)
    save(fig, "pair-additivity",
         ["PUB-003 metrics.json: tools.full_counts, clinical, tools (таблицы 4 и 5)"],
         "Покрытие не складывается ни внутри корпуса средств, ни при объединении")


def _operator(ax):
    d = M["operator"]["derived"]
    rows = [("порог ECAP", d["et_rel_err_pct"], d["et_bound_pct"], d["et_margin"]),
            ("скорость роста", d["growth_rel_err_pct"], d["growth_bound_pct"], d["growth_margin"])]
    for i, (_, err, bound, margin) in enumerate(rows):
        yy = 1 - i
        ax.barh(yy, err, height=0.30, color=DARK, edgecolor=INK, linewidth=0.7, zorder=3)
        ax.barh(yy, bound - err, left=err, height=0.30, color=PALE, edgecolor=MID,
                linewidth=0.7, hatch="///", zorder=2)
        ax.plot([bound], [yy], marker="|", color=ACCENT, markersize=16, mew=2.2, zorder=4)
        ax.text(err + 2.5, yy, dec(err) + " %", va="center", fontsize=9.5, fontweight="bold")
        ax.text(136, yy - 0.26, "допуск " + dec(bound) + " %", va="center", ha="right",
                fontsize=8.5, color=ACCENT)
        ax.text(136, yy + 0.30, "запас " + dec(margin) + "×", va="center", ha="right",
                fontsize=8.5, color=ACCENT)
    ax.set_yticks([1, 0])
    ax.set_yticklabels([r[0] for r in rows], fontsize=9.5)
    ax.set_xlim(0, 140)
    ax.set_ylim(-0.5, 1.5)
    ax.set_xticks([0, 25, 50, 75, 100, 125])
    ax.set_xlabel("Ошибка, % от наблюдённого эффекта", fontsize=9, labelpad=2)
    ax.set_title("оператор регистрации: ошибка и допуск", fontsize=9, pad=4)
    clean(ax, "x", 9)
    ax.tick_params(axis="y", length=0)


def _power(ax):
    width = 0.32
    for j, cv in enumerate((0.2, 0.3)):
        xs = np.arange(3) + (j - 0.5) * width
        vs = [next(r["paired"] for r in M["operator"]["power"]
                   if r["cv"] == cv and r["rel"] == rel) for rel in (0.10, 0.15, 0.20)]
        bars = ax.bar(xs, vs, width=width, color=[INK, MID][j], edgecolor=INK, linewidth=0.6,
                      label=f"CV 0,{round(cv * 10)}", zorder=3)
        for bar, v in zip(bars, vs, strict=True):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 2.0, f"{v:.0f}", ha="center",
                    fontsize=8.5, fontweight="bold")
    ax.axhline(130, color=ACCENT, linewidth=0.9, linestyle=(0, (4, 2)), zorder=2)
    ax.text(2.45, 108, "130 записей корпуса", ha="right", va="center",
            fontsize=8.5, color=ACCENT)
    ax.set_xticks(np.arange(3))
    ax.set_xticklabels(["10 %", "15 %", "20 %"], fontsize=9)
    ax.set_xlabel("обнаруживаемое различие", fontsize=9, labelpad=2)
    ax.set_ylabel("Пар наблюдений", fontsize=9)
    ax.set_ylim(0, 185)
    clean(ax, "y", 9)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left", ncol=2,
              bbox_to_anchor=(0.0, 1.0), handlelength=1.1, columnspacing=1.2)
    ax.set_title("необходимый объём проверки", fontsize=9, pad=4)


def fig_matrix():
    fig, ax = plt.subplots(figsize=(W, 2.8))
    _matrix(ax)
    ax.set_title("")
    save(fig, "matrix", ["PUB-003: таблицы 4 и 5"],
         "Пять свойств целевого домена в двух корпусах и в объединении")


def fig_pair_feasibility():
    fig, axes = plt.subplots(1, 2, figsize=(W, 2.35), gridspec_kw={"width_ratios": [1.05, 1]})
    _operator(axes[0])
    _power(axes[1])
    fig.subplots_adjust(wspace=0.40)
    save(fig, "pair-feasibility",
         ["PUB-003 metrics.json: operator.derived, operator.power"],
         "Допуск на оператор регистрации и объём проверки, доступный на корпусе")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    keep = ("twin-body", "twin-recording", "twin-route")
    for old in OUT.glob("*.png"):
        if not old.name.startswith(keep):
            old.unlink()
    fig_funnel()
    fig_access()
    fig_chain()
    fig_layers()
    fig_checks()
    fig_rates()
    fig_bridge()
    fig_matrix()
    fig_pair_quality()
    fig_pair_feasibility()
    rows = [json.loads(line) for line in EPISODES.read_text("utf-8").splitlines() if line.strip()]
    fig_heatmap(rows)
    fig_dose(rows)
    fig_transfer()
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("assets", len(manifest))
