# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26"]
# ///
"""Рисунки PUB-003: цепь требований, покрытие слоёв, контур замыкания.

Серия построена по одному правилу: рисунок показывает связь величин, а не повторяет
таблицу. Палитра нейтральная, шрифт тот же, что в наборе Times (DejaVu Serif), все
подписи набраны непосредственно у объектов, легенды сведены к минимуму.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, Rectangle

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "figures"
M = json.loads((ROOT / "manuscript" / "metrics.json").read_text("utf-8"))

INK = "#1a1a1a"
DARK = "#3f3f3f"
GREY = "#7d7d7d"
MID = "#a9a9a9"
LIGHT = "#dcdcdc"
PALE = "#f2f2f2"
RED = "#8f3a30"

plt.rcParams.update(
    {
        "font.family": "DejaVu Serif",
        "font.size": 8.0,
        "axes.linewidth": 0.7,
        "axes.edgecolor": INK,
        "savefig.dpi": 400,
        "figure.facecolor": "white",
        "text.color": INK,
    }
)


def save(fig, name: str) -> None:
    for ext in ("png", "pdf", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    print("ok", name)


def canvas(w: float, h: float):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    return fig, ax


def arrow(ax, x1, y1, x2, y2, color=INK, lw=0.8, ls="-", style="-|>", scale=7):
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1), (x2, y2), arrowstyle=style, mutation_scale=scale,
            linewidth=lw, color=color, linestyle=ls,
            shrinkA=0, shrinkB=0, zorder=3,
        )
    )

def fig_requirement_chain() -> None:
    """Воронка цепи: каждая ступень — доля записей, прошедших все предыдущие звенья."""
    ch = M["clinical"]["chain_nested"]
    stages = [
        "включено в корпус",
        "метка не класс стимула",
        "межсубъектная оценка",
        "внешняя проверка",
        "сообщённая неопределённость",
    ]
    fig, ax = plt.subplots(figsize=(6.45, 2.70))
    y = np.arange(len(ch))[::-1]
    colors = [MID, DARK, DARK, DARK, RED]
    ax.barh(y, ch, height=0.46, color=colors, edgecolor=INK, linewidth=0.7, zorder=2)
    for yi, v in zip(y, ch):
        ax.text(v + 2.6, yi, str(v), va="center", ha="left", fontsize=9.0, fontweight="bold")
    # Отток подписан в промежутке между столбцами: у края столбца подпись
    # наезжала на число записей, а вынос за холст обрезался при вставке.
    for i in range(1, len(ch)):
        prev, cur = ch[i - 1], ch[i]
        drop = prev - cur
        y_mid = (y[i] + y[i - 1]) / 2
        ax.text(138.0, y_mid, f"−{drop}", fontsize=7.0, color=GREY, ha="left", va="center")
    ax.set_yticks(y)
    ax.set_yticklabels(stages, fontsize=7.4)
    ax.set_xlim(0, 172)
    ax.set_ylim(-0.60, len(ch) - 0.30)
    ax.set_xticks([0, 30, 60, 90, 120])
    ax.set_xlabel("Записей, прошедших все предыдущие звенья", fontsize=7.8, labelpad=2)
    ax.tick_params(axis="both", labelsize=7.3, length=2.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color=LIGHT, linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    ax.text(138.0, len(ch) - 0.44, "отток", fontsize=6.9, color=GREY, ha="left")
    save(fig, "requirement-chain")


def fig_layer_joint() -> None:
    """Покрытие слоёв и распределение средств по числу полных слоёв."""
    layers = M["tools"]["layers"]
    keys = ["L1", "L2", "L3", "L4"]
    names = ["L1 структура", "L2 динамика", "L3 тело и среда", "L4 оператор регистрации"]
    fig, axes = plt.subplots(1, 2, figsize=(6.45, 2.42),
                             gridspec_kw={"width_ratios": [1.55, 1]})

    ax = axes[0]
    y = np.arange(len(keys))[::-1]
    left = np.zeros(len(keys))
    series = [
        (np.array([layers[k]["yes"] for k in keys]), "полное", DARK),
        (np.array([layers[k]["partial"] for k in keys]), "частичное", MID),
        (np.array([layers[k]["no"] for k in keys]), "отсутствует", LIGHT),
    ]
    for values, label, color in series:
        ax.barh(y, values, left=left, height=0.46, color=color, edgecolor="white",
                linewidth=1.0, label=label, zorder=2)
        for yy, l, v in zip(y, left, values):
            if v >= 4:
                ax.text(l + v / 2, yy, str(v), ha="center", va="center", fontsize=7.0,
                        color="white" if color == DARK else INK, zorder=3)
        left = left + values
    for yy, k in zip(y, keys):
        ax.text(33.4, yy, f"{layers[k]['yes']}/{layers[k]['partial']}/{layers[k]['no']}",
                va="center", ha="left", fontsize=6.9, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=7.2)
    ax.set_xlim(0, 41)
    ax.set_ylim(-0.55, 3.9)
    ax.set_xticks([0, 8, 16, 24, 32])
    ax.set_xlabel("Средств из 32", fontsize=7.6, labelpad=2)
    ax.text(33.4, 3.62, "полн./част./нет", fontsize=6.6, color=GREY, ha="left", va="center")
    ax.tick_params(labelsize=7.2, length=2.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.42, -0.24), ncol=3, frameon=False,
              fontsize=6.9, handlelength=1.1, handleheight=0.8, columnspacing=1.4)
    ax.set_title("а", fontsize=8.6, loc="left", fontweight="bold", pad=3)

    ax = axes[1]
    counts = M["tools"]["full_counts"]
    vals = [counts["0"], counts["1"], counts["2"]]
    bars = ax.bar([0, 1, 2], vals, width=0.52, color=[LIGHT, MID, DARK],
                  edgecolor=INK, linewidth=0.7, zorder=2)
    ax.text(2.0, vals[2] + 2.2, "SIM-001,\nSIM-015", ha="center", va="bottom",
            fontsize=6.5, color=GREY, linespacing=1.2)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.5, str(v), ha="center", va="bottom",
                fontsize=8.0, fontweight="bold")
    ax.axhline(2.5, color=RED, linewidth=0.8, linestyle=(0, (3, 1.8)), zorder=1)
    ax.text(2.55, 2.5, "2,5", fontsize=6.6, color=RED, ha="left", va="center", clip_on=False)
    ax.set_xticks([0, 1, 2])
    ax.set_xticklabels(["ни одного", "один", "два"], fontsize=7.2)
    ax.set_xlabel("полностью покрытых слоёв", fontsize=7.2, labelpad=2)
    ax.set_ylabel("Средств", fontsize=7.2)
    ax.set_ylim(0, 30)
    ax.set_xlim(-0.5, 2.5)
    ax.tick_params(labelsize=7.2, length=2.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_title("б", fontsize=8.6, loc="left", fontweight="bold", pad=3)
    fig.subplots_adjust(wspace=0.36)
    save(fig, "layer-joint")


def fig_deficit_matrix() -> None:
    """Свойства источника против корпусов: матрица состояний и итог объединения."""
    props = [
        "целевая переменная",
        "открытая запись сигнала",
        "оператор регистрации",
        "структура и динамика",
        "переиспользование представления",
    ]
    # 2 — есть, 1 — частично, 0 — нет, -1 — неприменимо
    state = [
        [2, 0, 2],
        [0, 2, 1],
        [0, 1, 0],
        [-1, 0, 0],
        [0, 0, 0],
    ]
    fig, axes = plt.subplots(1, 2, figsize=(6.45, 2.55),
                             gridspec_kw={"width_ratios": [1.9, 1.0]})

    ax = axes[0]
    columns = ["клинический\nкорпус", "корпус\nсредств", "объеди-\nнение"]
    for j in range(3):
        ax.text(j, len(props) - 0.35, columns[j], ha="center", va="bottom",
                fontsize=7.0, linespacing=1.15)
    for i, row in enumerate(state):
        yy = len(props) - 1 - i
        for j, value in enumerate(row):
            face = {2: DARK, 1: "white", 0: "white", -1: "white"}[value]
            ax.plot(j, yy, marker="o", markersize=8.2, markeredgecolor=INK,
                    markeredgewidth=0.7, markerfacecolor=face,
                    fillstyle="left" if value == 1 else "full", zorder=3)
            if value == -1:
                ax.plot(j, yy, marker="x", markersize=6.0, markeredgewidth=0.9,
                        color=GREY, zorder=4)
        ax.text(-0.62, yy, props[i], ha="right", va="center", fontsize=7.0)
    ax.set_xlim(-0.62, 2.62)
    ax.set_ylim(-0.7, len(props) - 0.05)
    ax.axis("off")
    for j in range(3):
        ax.plot([j, j], [-0.55, len(props) - 0.75], color=LIGHT, linewidth=0.6, zorder=1)
    ax.text(1.0, -1.35, "●  есть    ◐  частично    ○  нет    ×  неприменимо",
            ha="center", va="center", fontsize=6.6, color=GREY)
    ax.set_title("а", fontsize=8.6, loc="left", fontweight="bold", pad=2)

    ax = axes[1]
    short = ["клини-\nческий", "сред-\nства", "объеди-\nнение"]
    full = [1, 1, 2]
    part = [0, 1, 1]
    none = [3, 3, 2]
    na = [1, 0, 0]
    x = np.arange(3)
    base = np.array(full) + np.array(part)
    ax.bar(x, full, width=0.46, color=DARK, edgecolor=INK, linewidth=0.6, zorder=2)
    ax.bar(x, part, width=0.46, bottom=full, color="white", edgecolor=INK,
           linewidth=0.6, hatch="////", zorder=2)
    ax.bar(x, none, width=0.46, bottom=base, color=LIGHT, edgecolor=INK,
           linewidth=0.6, zorder=2)
    ax.bar(x, na, width=0.46, bottom=base + np.array(none), color="white",
           edgecolor=INK, linewidth=0.6, hatch="xxxx", zorder=2)
    for xi, f, pt, n, k in zip(x, full, part, none, na):
        if f:
            ax.text(xi, f / 2, str(f), ha="center", va="center", fontsize=7.0,
                    color="white", fontweight="bold", zorder=4)
        if pt:
            ax.text(xi, f + pt / 2, str(pt), ha="center", va="center", fontsize=6.8, zorder=4)
        if n:
            ax.text(xi, f + pt + n / 2, str(n), ha="center", va="center", fontsize=6.8, zorder=4)
        if k:
            ax.text(xi, f + pt + n + k / 2, "×", ha="center", va="center",
                    fontsize=7.4, color=INK, zorder=4)
    ax.set_xticks(x)
    ax.set_xticklabels(short, fontsize=6.6, linespacing=1.12)
    ax.set_xlim(-0.55, 2.55)
    ax.set_ylim(0, 5.6)
    ax.set_yticks([0, 1, 2, 3, 4, 5])
    ax.set_ylabel("Свойств из пяти", fontsize=6.9, labelpad=1)
    ax.tick_params(axis="both", labelsize=6.8, length=2.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_title("б", fontsize=8.6, loc="left", fontweight="bold", pad=2)
    fig.subplots_adjust(wspace=0.46, left=0.225, right=0.985, top=0.82, bottom=0.22)
    save(fig, "deficit-matrix")

if __name__ == "__main__":
    fig_requirement_chain()
    fig_layer_joint()
    fig_deficit_matrix()
