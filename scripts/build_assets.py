# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26"]
# ///
"""Ассеты доклада PRES-001 (10 кадров).

Один рисунок — одно утверждение: внутреннего заголовка нет, утверждение несёт
заголовок кадра. Ширина рисунка равна ширине его показа на кадре, поэтому кегль
подписей на слайде совпадает с заданным здесь (полный кадр — 9,0 дюйма, половина
кадрa — 4,3 дюйма). Источники: PUB-003 metrics.json, PUB-002
manuscript-source.md, корпус эпизодов цифрового двойника.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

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
    "font.family": ["Arial", "DejaVu Sans"],
    "font.size": 11,
    "axes.linewidth": 1.0,
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "savefig.dpi": 400,
    "figure.facecolor": "white",
    "text.color": INK,
})

FULL = 9.0
HALF = 4.3
M = json.loads(METRICS.read_text("utf-8"))
manifest: list[dict] = []


def dec(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def save(fig, name: str, sources: list[str], note: str) -> None:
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


def clean(ax, grid: str = "x", size: int = 11) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if grid:
        ax.grid(axis=grid, color=LIGHT, linewidth=0.7, zorder=0)
        ax.set_axisbelow(True)
    ax.tick_params(length=3.5, labelsize=size)


# ------------------------------------------------------------ кадр 2: дефицит

def fig_deficit() -> None:
    stages = ["включено в корпус (PRISMA 2020)", "целевая переменная не класс стимула",
              "межсубъектная оценка", "внешняя проверка",
              "сообщён разброс оценки"]
    vals = [130, 125, 31, 11, 0]
    y = np.arange(len(stages))[::-1].astype(float)
    fig, ax = plt.subplots(figsize=(FULL, 4.7))
    colors = [MID, DARK, DARK, DARK, ACCENT]
    ax.barh(y, vals, height=0.56, color=colors, edgecolor=INK, linewidth=0.9, zorder=3)
    for yy, v in zip(y, vals, strict=True):
        if v >= 60:
            ax.text(v - 3, yy, str(v), va="center", ha="right", fontsize=14,
                    fontweight="bold", color="white")
        else:
            ax.text(v + 2.5, yy, str(v), va="center", ha="left", fontsize=14,
                    fontweight="bold", color=ACCENT if v == 0 else INK)
    for i in range(len(vals) - 1):
        mid = (y[i] + y[i + 1]) / 2
        ax.text(139, mid, "\u2212" + str(vals[i] - vals[i + 1]), va="center", ha="left",
                fontsize=11.5, color=GREY)
    ax.text(139, y[0] + 0.44, "выбыло", va="center", ha="left", fontsize=10, color=GREY)
    ax.set_yticks(y)
    ax.set_yticklabels(stages, fontsize=12)
    ax.set_xlim(0, 158)
    ax.set_xticks([0, 30, 60, 90, 120])
    ax.set_xlabel("Работ, прошедших все предыдущие звенья, из 130 включённых",
                  fontsize=11, labelpad=4)
    clean(ax, "x", 11)
    ax.tick_params(axis="y", length=0)
    save(fig, "s02-deficit", ["PUB-003 metrics.json: clinical.chain_nested, clinical.access"],
         "Цепь требований к целевой записи: 130 -> 125 -> 31 -> 11 -> 0")


# ------------------------------------------------- кадр 3: слои и их сложение

def _layers(ax) -> None:
    labels = ["L1 структура связей", "L2 нейронная динамика", "L3 тело и среда",
              "L4 оператор регистрации"]
    full = [5, 16, 4, 0]
    part = [9, 4, 2, 1]
    none = [18, 12, 26, 31]
    y = np.arange(len(labels))[::-1]
    ax.barh(y, full, height=0.54, color=INK, edgecolor=INK, linewidth=0.9, zorder=3,
            label="полное")
    ax.barh(y, part, left=full, height=0.54, color=MID, edgecolor=INK, linewidth=0.9,
            zorder=3, label="частичное")
    ax.barh(y, none, left=np.array(full) + np.array(part), height=0.54, color=LIGHT,
            edgecolor=INK, linewidth=0.9, zorder=3, label="отсутствует")
    for yy, f, p, n in zip(y, full, part, none, strict=True):
        if f:
            ax.text(f / 2, yy, str(f), ha="center", va="center", color="white",
                    fontsize=11.5, fontweight="bold")
        if p:
            ax.text(f + p / 2, yy, str(p), ha="center", va="center", fontsize=11.5)
        if n:
            ax.text(f + p + n / 2, yy, str(n), ha="center", va="center", fontsize=11.5)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=11.5)
    ax.set_xlim(0, 32)
    ax.set_xticks([0, 8, 16, 24, 32])
    ax.set_xlabel("Средств моделирования из 32", fontsize=11, labelpad=4)
    clean(ax, "x", 11)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.26), ncol=3, frameon=False,
              fontsize=10.5, handlelength=1.3, columnspacing=1.6)


def _pairs(ax) -> None:
    pairs = [("L1 + L2", 0, 2.5), ("L1 + L3", 0, 0.62), ("L2 + L3", 2, 2.0)]
    x = np.arange(len(pairs))
    obs = [p[1] for p in pairs]
    exp = [p[2] for p in pairs]
    w = 0.36
    ax.bar(x - w / 2, obs, width=w, color=INK, edgecolor=INK, linewidth=0.9, zorder=3,
           label="наблюдено")
    ax.bar(x + w / 2, exp, width=w, color="white", edgecolor=ACCENT, linewidth=1.3,
           hatch="///", zorder=3, label="ожидание при независимости")
    for xx, v in zip(x - w / 2, obs, strict=True):
        ax.text(xx, v + 0.10, str(v), ha="center", fontsize=12.5, fontweight="bold")
    for xx, v in zip(x + w / 2, exp, strict=True):
        ax.text(xx, v + 0.10, dec(v, 2) if v < 1 else dec(v, 1), ha="center", fontsize=11.5,
                color=ACCENT)
    ax.set_xticks(x)
    ax.set_xticklabels([p[0] for p in pairs], fontsize=11.5)
    ax.set_ylim(0, 3.9)
    ax.set_yticks([0, 1, 2, 3])
    ax.set_ylabel("Средств из 32", fontsize=11)
    clean(ax, "y", 11)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=9.5, loc="upper center", ncol=1,
              bbox_to_anchor=(0.42, 1.02), handlelength=1.3, borderpad=0.2, labelspacing=0.25)


def fig_layers() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(FULL, 3.55), gridspec_kw={"width_ratios": [1.55, 1]})
    _layers(axes[0])
    _pairs(axes[1])
    fig.subplots_adjust(wspace=0.32)
    save(fig, "s03-layers", ["PUB-003 metrics.json: tools.layers, tools.pairs"],
         "Полное покрытие слоёв и совместное покрытие пар слоёв против ожидания")


# ------------------------------------------------ кадр 6: корпус эпизодов

SITES = [("abdomen_behavioural", "поведенческая"), ("abdomen_posterior", "заднее брюшко"),
         ("abdomen_anterior", "переднее брюшко"), ("abdomen_front", "передний край"),
         ("thorax", "грудь"), ("brain", "мозг")]
SHORT = [("abdomen_behavioural", "повед."), ("abdomen_posterior", "задн.\nбрюшко"),
         ("abdomen_anterior", "перед.\nбрюшко"), ("abdomen_front", "перед.\nкрай"),
         ("thorax", "грудь"), ("brain", "мозг")]


def fig_heatmap(rows) -> None:
    currents = sorted({r["current_na"] for r in rows})[::-1]
    grid = np.zeros((len(SHORT), len(currents)))
    for i, (site, _) in enumerate(SHORT):
        for j, cur in enumerate(currents):
            sel = [r for r in rows if r["reason"] == site and r["current_na"] == cur]
            grid[i, j] = sum("escape" in r["labels"] for r in sel) / max(len(sel), 1)
    fig, ax = plt.subplots(figsize=(HALF, 2.55))
    ax.pcolormesh(np.arange(len(currents) + 1) - 0.5, np.arange(len(SHORT) + 1) - 0.5, grid,
                  cmap="Greys", vmin=-0.45, vmax=1.0, edgecolors="white", linewidth=3.0)
    for i in range(len(SHORT)):
        for j in range(len(currents)):
            n = int(round(grid[i, j] * 3))
            ax.text(j, i, f"{n}/3", ha="center", va="center", fontsize=10.5,
                    color="white" if grid[i, j] > 0.55 else INK)
    ax.set_xticks(range(len(currents)))
    ax.set_xticklabels([("0" if c == 0 else f"{abs(int(c))}") for c in currents], fontsize=10.5)
    ax.set_yticks(range(len(SHORT)))
    ax.set_yticklabels([name for _, name in SHORT], fontsize=9.5, linespacing=0.95)
    ax.set_xlabel("Ток стимуляции, нА (по модулю)", fontsize=10, labelpad=3)
    ax.tick_params(length=0)
    ax.set_frame_on(False)
    ax.set_ylim(len(SHORT) - 0.5, -0.5)
    save(fig, "s06-heatmap", [str(EPISODES), "labels, reason, current_na (126 эпизодов)"],
         "Доля эпизодов с побегом из трёх прогонов: шесть точек на семь токов")


# ------------------------------------ кадр 7: дозовые кривые и перенос порога

def _dose(ax, rows) -> None:
    marks = {"abdomen_behavioural": "o", "abdomen_posterior": "s", "abdomen_anterior": "^",
             "thorax": "v"}
    for site, name in SITES:
        xs, ys = [], []
        for cur in sorted({r["current_na"] for r in rows}):
            sel = [r for r in rows if r["reason"] == site and r["current_na"] == cur]
            if not sel:
                continue
            xs.append(abs(cur) / 1000.0)
            ys.append(np.mean([r["source_cell_count"] for r in sel]))
        if site in marks:
            ax.plot(xs, ys, marker=marks[site], markersize=6.0, linewidth=1.6, color=INK,
                    markerfacecolor="white" if site != "thorax" else INK, label=name)
        else:
            ax.plot(xs, ys, linewidth=1.2, color=MID, zorder=1)
    ax.axhline(833, color=ACCENT, linewidth=1.1, linestyle=(0, (4, 2)), zorder=1)
    ax.annotate("833 афферента — побег\nна поведенческой точке",
                xy=(0.52, 745), xycoords=("axes fraction", "data"),
                xytext=(0.52, 745), textcoords=("axes fraction", "data"),
                fontsize=10, color=ACCENT, ha="left", va="top", linespacing=1.25)
    ax.set_xlabel("Ток стимуляции, мкА (по модулю)", fontsize=11, labelpad=4)
    ax.set_ylabel("Набрано афферентов", fontsize=11)
    ax.set_xlim(0, 10.2)
    ax.set_ylim(0, 1520)
    clean(ax, "y", 11)
    ax.legend(frameon=False, fontsize=9.5, ncol=2, loc="upper left", handlelength=1.2,
              columnspacing=0.9, labelspacing=0.2, borderpad=0.1)


def _transfer(ax) -> None:
    bars = ax.bar(["пять точек\nобучения", "новая\nточка"], [100.0, 71.4], width=0.5,
                  color=[DARK, ACCENT], edgecolor=INK, linewidth=0.9, zorder=3)
    for bar, v, t in zip(bars, [100.0, 71.4], ["100 %", "71,4 %"], strict=True):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 4, t, ha="center", va="bottom",
                fontsize=12, fontweight="bold")
    ax.set_ylim(0, 128)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("Верных меток порога, %", fontsize=11)
    clean(ax, "y", 11)
    ax.tick_params(axis="x", length=0, labelsize=10)


def fig_transfer(rows) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(FULL, 3.35), gridspec_kw={"width_ratios": [1.75, 1]})
    _dose(axes[0], rows)
    _transfer(axes[1])
    fig.subplots_adjust(wspace=0.30)
    save(fig, "s07-transfer", [str(EPISODES), "39-twin-dataset-2026-11-26.md, разделы 4-5"],
         "Набор афферентов по шести точкам и перенос порога на удержанную точку")


# ------------------------------- кадр 8: допуск оператора и объём проверки

def _operator(ax) -> None:
    d = M["operator"]["derived"]
    rows = [("порог ECAP", d["et_rel_err_pct"], d["et_bound_pct"], d["et_margin"]),
            ("скорость роста", d["growth_rel_err_pct"], d["growth_bound_pct"],
             d["growth_margin"])]
    for i, (_, err, bound, margin) in enumerate(rows):
        yy = 1 - i
        ax.barh(yy, err, height=0.34, color=DARK, edgecolor=INK, linewidth=0.9, zorder=3)
        ax.barh(yy, bound - err, left=err, height=0.34, color=PALE, edgecolor=MID,
                linewidth=0.9, hatch="///", zorder=2)
        ax.plot([bound, bound], [yy - 0.22, yy + 0.22], color=ACCENT, linewidth=2.6, zorder=4)
        ax.text(err + 2.0, yy, dec(err) + " %", va="center", fontsize=11, fontweight="bold")
        ax.text(100, yy + 0.02, "допуск " + dec(bound) + " %", va="center", ha="left",
                fontsize=10, color=ACCENT)
        ax.text(100, yy - 0.22, "запас " + dec(margin) + "\u00d7", va="center", ha="left",
                fontsize=10, color=ACCENT)
    ax.set_yticks([1, 0])
    ax.set_yticklabels([r[0] for r in rows], fontsize=11)
    ax.set_xlim(0, 178)
    ax.set_ylim(-0.5, 1.5)
    ax.set_xticks([0, 25, 50, 75, 100, 125])
    ax.set_xlabel("Ошибка, % от наблюдённого эффекта положения тела", fontsize=10.5, labelpad=4)
    clean(ax, "x", 11)
    ax.tick_params(axis="y", length=0)


def _power(ax) -> None:
    width = 0.34
    for j, cv in enumerate((0.2, 0.3)):
        xs = np.arange(3) + (j - 0.5) * width
        vs = [next(r["paired"] for r in M["operator"]["power"]
                   if r["cv"] == cv and r["rel"] == rel) for rel in (0.10, 0.15, 0.20)]
        bars = ax.bar(xs, vs, width=width, color=[INK, MID][j], edgecolor=INK, linewidth=0.8,
                      label="вариация 0," + str(round(cv * 10)), zorder=3)
        for bar, v in zip(bars, vs, strict=True):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 2.5, f"{v:.0f}", ha="center",
                    fontsize=10, fontweight="bold")
    ax.axhline(130, color=ACCENT, linewidth=1.1, linestyle=(0, (4, 2)), zorder=2)
    ax.text(2.42, 113, "130 записей корпуса", ha="right", va="center", fontsize=9.5,
            color=ACCENT)
    ax.set_xticks(np.arange(3))
    ax.set_xticklabels(["10 %", "15 %", "20 %"], fontsize=10.5)
    ax.set_xlabel("обнаруживаемое различие", fontsize=10.5, labelpad=4)
    ax.set_ylabel("Пар наблюдений", fontsize=11)
    ax.set_ylim(0, 190)
    ax.set_yticks([0, 50, 100, 150])
    clean(ax, "y", 11)
    ax.legend(frameon=False, fontsize=9.5, loc="upper left", ncol=1,
              bbox_to_anchor=(0.0, 1.03), handlelength=1.1, labelspacing=0.25,
              borderpad=0.1)
    ax.tick_params(axis="x", length=0)


def fig_feasibility() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(FULL, 4.1), gridspec_kw={"width_ratios": [1.55, 1]})
    _operator(axes[0])
    _power(axes[1])
    fig.subplots_adjust(wspace=0.34)
    save(fig, "s08-feasibility", ["PUB-003 metrics.json: operator.derived, operator.power"],
         "Ошибка оператора против допуска и необходимое число парных наблюдений")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    keep = ("twin-body", "twin-recording", "twin-route")
    for old in OUT.glob("*.png"):
        if not old.name.startswith(keep):
            old.unlink()
    rows = [json.loads(line) for line in EPISODES.read_text("utf-8").splitlines() if line.strip()]
    fig_deficit()
    fig_layers()
    fig_heatmap(rows)
    fig_transfer(rows)
    fig_feasibility()
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("assets", len(manifest))