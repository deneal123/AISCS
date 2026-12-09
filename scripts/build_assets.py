# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26"]
# ///
"""Ассеты доклада PRES-001 (12 кадров).

Один рисунок --- одно утверждение: внутреннего заголовка нет, утверждение несёт
заголовок кадра. Ширина рисунка равна ширине его показа на кадре, поэтому кегль
подписей на слайде совпадает с заданным здесь (полный кадр --- 9,0 дюйма,
половина кадра --- 4,3 дюйма). Источники: PUB-003 metrics.json, корпус эпизодов
цифрового двойника, отчёт 39-twin-dataset-2026-11-26.md.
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
    stages = ["включено в корпус",
              "целевая переменная\nотлична от класса стимула",
              "межсубъектная\nоценка",
              "внешняя\nпроверка",
              "сообщён разброс\nоценки"]
    vals = [130, 125, 31, 11, 0]
    y = np.arange(len(stages))[::-1].astype(float)
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(FULL, 4.15),
                                  gridspec_kw={"width_ratios": [1.62, 1.0]})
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
    ax.set_yticklabels(stages, fontsize=11.5, linespacing=0.95)
    ax.set_xlim(0, 158)
    ax.set_xticks([0, 30, 60, 90, 120])
    ax.set_xlabel("Работ, прошедших все предыдущие звенья, из 130", fontsize=10.5, labelpad=4)
    clean(ax, "x", 10.5)
    ax.tick_params(axis="y", length=0)

    # Ветка записей ECAP: сколько работ их содержит и сколько открыто.
    ax2.barh([1], [12], height=0.42, color=DARK, edgecolor=INK, linewidth=0.9, zorder=3)
    ax2.barh([0], [12], height=0.42, color="white", edgecolor=ACCENT, linewidth=1.2,
             hatch="///", zorder=3)
    ax2.text(12.5, 1, "12 работ", va="center", ha="left", fontsize=12.5, fontweight="bold")
    ax2.text(12.5, 0, "0 наборов", va="center", ha="left", fontsize=12.5,
             fontweight="bold", color=ACCENT)
    ax2.set_yticks([1, 0])
    ax2.set_yticklabels(["с записью\nсигнала", "открытый\nдоступ"],
                        fontsize=10.5, linespacing=0.95)
    ax2.set_xlim(0, 12.6)
    ax2.set_xticks([0, 4, 8, 12])
    ax2.set_xlabel("Работ из 12 имеющих запись", fontsize=9.5, labelpad=4)
    ax2.set_ylim(-0.55, 1.55)
    clean(ax2, "x", 10.5)
    ax2.tick_params(axis="y", length=0)

    fig.subplots_adjust(wspace=0.55)
    save(fig, "s02-deficit", ["PUB-003 metrics.json: clinical.chain_nested, clinical.ecap"],
         "Цепь требований 130 -> 125 -> 31 -> 11 -> 0 и ветка записей ECAP 12 -> 0 открытых")


# ------------------------------------------------- кадр 3: слои и их сложение

def fig_layers() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(FULL, 3.45), gridspec_kw={"width_ratios": [1.6, 1]})
    ax = axes[0]
    labels = ["L1 структура связей", "L2 нейронная динамика", "L3 тело и среда",
              "L4 измерительный канал"]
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
    ax.set_yticklabels(labels, fontsize=11)
    ax.set_xlim(0, 32)
    ax.set_xticks([0, 8, 16, 24, 32])
    ax.set_xlabel("Средств моделирования из 32", fontsize=10.5, labelpad=4)
    clean(ax, "x", 10.5)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.27), ncol=3, frameon=False,
              fontsize=10, handlelength=1.3, columnspacing=1.6)

    ax = axes[1]
    pairs = [("структура\nи динамика", 0, 2.5), ("структура\nи тело", 0, 0.62),
             ("динамика\nи тело", 2, 2.0)]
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
        ax.text(xx, v + 0.10, dec(v, 2) if v < 1 else dec(v, 1), ha="center", fontsize=11,
                color=ACCENT)
    ax.set_xticks(x)
    ax.set_xticklabels([p[0] for p in pairs], fontsize=10, linespacing=0.95)
    ax.set_ylim(0, 4.5)
    ax.set_yticks([0, 1, 2, 3, 4])
    ax.set_ylabel("Средств из 32", fontsize=10.5)
    clean(ax, "y", 10.5)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=9, loc="upper left", ncol=1,
              bbox_to_anchor=(-0.02, 1.02), handlelength=1.2, borderpad=0.1, labelspacing=0.2)

    fig.subplots_adjust(wspace=0.30)
    save(fig, "s03-layers", ["PUB-003 metrics.json: tools.layers, tools.pairs"],
         "Полное покрытие четырёх слоёв и совместное покрытие пар слоёв против ожидания")


# ------------------------------------------------ кадр 7: побеги по точкам

SITES = [("abdomen_behavioural", "брюшко поведенческое"), ("abdomen_posterior", "заднее брюшко"),
         ("abdomen_anterior", "переднее брюшко"), ("abdomen_front", "передний край"),
         ("thorax", "грудь"), ("brain", "мозг")]
SHORT = [("abdomen_behavioural", "брюшко\nповеденческое"), ("abdomen_posterior", "заднее\nбрюшко"),
         ("abdomen_anterior", "переднее\nбрюшко"), ("abdomen_front", "передний\nкрай"),
         ("thorax", "грудь"), ("brain", "мозг")]
MICRO = {0: "0", 1200: "1,2", 2400: "2,4", 3000: "3,0", 3600: "3,6", 4800: "4,8", 9600: "9,6"}


def fig_heatmap(rows) -> None:
    currents = sorted({r["current_na"] for r in rows}, reverse=True)
    grid = np.zeros((len(SHORT), len(currents)))
    for i, (site, _) in enumerate(SHORT):
        for j, cur in enumerate(currents):
            sel = [r for r in rows if r["reason"] == site and r["current_na"] == cur]
            grid[i, j] = sum("escape" in r["labels"] for r in sel) / max(len(sel), 1)
    fig, ax = plt.subplots(figsize=(HALF, 2.35))
    mesh = ax.pcolormesh(np.arange(len(currents) + 1) - 0.5, np.arange(len(SHORT) + 1) - 0.5,
                         grid, cmap="Greys", vmin=-0.22, vmax=1.0, edgecolors="white",
                         linewidth=3.0)
    for i in range(len(SHORT)):
        for j in range(len(currents)):
            n = int(round(grid[i, j] * 3))
            if n:
                ax.text(j, i, str(n), ha="center", va="center", fontsize=11,
                        color="white" if grid[i, j] > 0.55 else INK)
    ax.set_xticks(range(len(currents)))
    ax.set_xticklabels([MICRO.get(abs(int(c)), str(c)) for c in currents], fontsize=9.5,
                       rotation=45, ha="right", rotation_mode="anchor")
    ax.set_yticks(range(len(SHORT)))
    ax.set_yticklabels([name for _, name in SHORT], fontsize=9.5, linespacing=0.95)
    ax.set_xlabel("Ток стимуляции, мкА", fontsize=10, labelpad=3)
    ax.tick_params(length=0)
    ax.set_frame_on(False)
    ax.set_ylim(len(SHORT) - 0.5, -0.5)
    bar = fig.colorbar(mesh, ax=ax, fraction=0.042, pad=0.02, ticks=[0, 1 / 3, 2 / 3, 1])
    bar.ax.set_yticklabels(["0", "1", "2", "3"], fontsize=9)
    bar.set_label("побегов из 3", fontsize=9, labelpad=2)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0)
    save(fig, "s07-heatmap", [str(EPISODES), "labels, reason, current_na (126 эпизодов)"],
         "Число побегов из трёх прогонов по шести точкам и семи токам; нули не подписаны")


# ------------------------------------------ кадр 8: отклик сети и изгиб брюшка

def fig_response(rows) -> None:
    def series(site: str, cur: float, key: str):
        sel = [r for r in rows if r["reason"] == site and r["current_na"] == cur]
        return [r[key] for r in sel]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FULL, 3.15),
                                   gridspec_kw={"width_ratios": [1.42, 1]})
    t = np.arange(121)
    for cur, color, label, z in ((-9600.0, INK, "9,6 мкА", 3), (0.0, MID, "0 мкА", 2)):
        acts = series("abdomen_behavioural", cur, "network")["activity"] \
            if False else [r["network"]["activity"] for r in rows
                           if r["reason"] == "abdomen_behavioural" and r["current_na"] == cur]
        act = np.mean(acts, axis=0)
        ax1.step(t, act, where="mid", color=color, linewidth=1.3, zorder=z, label=label)
    ax1.annotate("", xy=(3, 1144), xytext=(3, 60),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT, linewidth=1.3))
    ax1.text(5.0, 1010, "импульс, 3-я мс", fontsize=9.5, color=ACCENT, va="center")
    ax1.annotate("", xy=(26, 690), xytext=(3, 690),
                 arrowprops=dict(arrowstyle="<|-|>", color=GREY, linewidth=1.0))
    ax1.text(28, 690, "латентность побега 9--12 мс", fontsize=9.5, color=GREY,
             ha="left", va="center")
    ax1.set_xlim(0, 120)
    ax1.set_ylim(-40, 1250)
    ax1.set_xticks([0, 20, 40, 60, 80, 100, 120])
    ax1.set_yticks([0, 400, 800, 1200])
    ax1.set_xlabel("Время от начала эпизода, мс", fontsize=10, labelpad=3)
    ax1.set_ylabel("Спайков за 1 мс", fontsize=10, labelpad=3)
    ax1.legend(frameon=False, fontsize=9.5, loc="upper right", handlelength=1.2,
               borderpad=0.2)
    clean(ax1, "y", 9.5)

    curs = [0, 1.2, 2.4, 3.0, 3.6, 4.8, 9.6]
    for i, cur in enumerate(curs):
        vals = [np.degrees(r["body"]["curl_change_rad"]) for r in rows
                if r["reason"] == "abdomen_behavioural" and abs(r["current_na"]) == cur * 1000]
        ax2.plot([i] * len(vals), vals, marker="o", markersize=4.5, linestyle="none",
                 color=INK, markerfacecolor=INK if np.mean(vals) < -2.86 else "white",
                 zorder=3)
        ax2.plot([i - 0.16, i + 0.16], [np.mean(vals)] * 2, color=ACCENT, linewidth=1.4,
                 zorder=4)
    ax2.axhline(-0.05 * 180 / np.pi, color=ACCENT, linewidth=1.1, linestyle=(0, (4, 2)),
                zorder=1)
    ax2.text(6.35, -0.05 * 180 / np.pi + 0.25, "порог \u22120,05 рад", fontsize=9, color=ACCENT,
             ha="right", va="bottom")
    ax2.axhspan(-0.98, -0.48, color=MID, alpha=0.20, zorder=1, linewidth=0)
    ax2.text(6.55, -0.73, "ходьба", fontsize=9, color=GREY, ha="right", va="center")
    ax2.set_xticks(range(len(curs)))
    ax2.set_xticklabels([dec(c, 1) for c in curs], fontsize=9.5)
    ax2.set_xlim(-0.6, 6.6)
    ax2.set_ylim(-11.2, 1.2)
    ax2.set_yticks([-10, -8, -6, -4, -2, 0])
    ax2.set_xlabel("Ток стимуляции, мкА", fontsize=10, labelpad=3)
    ax2.set_ylabel("Изгиб брюшка, градусы", fontsize=10, labelpad=3)
    clean(ax2, "y", 9.5)

    fig.subplots_adjust(wspace=0.30)
    save(fig, "s08-response",
         [str(EPISODES), "network.activity и body.curl_change_rad, поведенческая точка"],
         "Активность сети за 120 мс при 0 и 9,6 мкА и изгиб брюшка по токам против порога и ходьбы")


# ------------------------------------ кадр 9: дозовые кривые и перенос порога

def fig_transfer(rows) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(FULL, 3.45), gridspec_kw={"width_ratios": [1.8, 1]})
    ax = axes[0]
    marks = {"abdomen_behavioural": "o", "abdomen_posterior": "s", "abdomen_anterior": "^",
             "thorax": "v", "abdomen_front": "D", "brain": "P"}
    for site, name in SITES:
        xs, ys = [], []
        for cur in sorted({r["current_na"] for r in rows}):
            sel = [r for r in rows if r["reason"] == site and r["current_na"] == cur]
            if not sel:
                continue
            xs.append(abs(cur) / 1000.0)
            ys.append(np.mean([r["source_cell_count"] for r in sel]))
        filled = site in ("abdomen_behavioural", "abdomen_posterior")
        ax.plot(xs, ys, marker=marks[site], markersize=5.5, linewidth=1.4, color=INK,
                markerfacecolor=INK if filled else "white", label=name, zorder=3)
    ax.axvspan(0.0, 10.2, ymin=0.0, ymax=0.0)  # placeholder to keep axes stable
    ax.axhspan(200, 833, color=ACCENT, alpha=0.10, zorder=1, linewidth=0)
    ax.axhline(200, color=ACCENT, linewidth=1.1, linestyle=(0, (4, 2)), zorder=2)
    ax.text(10.1, 38, "порог по пяти точкам: 200 афферентов", fontsize=9.5,
            color=ACCENT, ha="right", va="bottom")
    ax.text(10.1, 520, "зона 200--833", fontsize=9.5, color=ACCENT, ha="right", va="center")
    ax.set_xlabel("Ток стимуляции, мкА", fontsize=10.5, labelpad=4)
    ax.set_ylabel("Возбуждено афферентов", fontsize=10.5)
    ax.set_xlim(0, 10.2)
    ax.set_ylim(0, 1520)
    clean(ax, "y", 10.5)
    ax.legend(frameon=False, fontsize=8.8, ncol=2, loc="upper left", handlelength=1.1,
              columnspacing=0.8, labelspacing=0.18, borderpad=0.1)

    ax = axes[1]
    bars = ax.bar(["пять точек\nобучения", "новая\nточка"], [100.0, 71.4], width=0.5,
                  color=[DARK, ACCENT], edgecolor=INK, linewidth=0.9, zorder=3)
    for bar, v, t in zip(bars, [100.0, 71.4], ["100 %", "71,4 %"], strict=True):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 4, t, ha="center", va="bottom",
                fontsize=12, fontweight="bold")
    ax.set_ylim(0, 128)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("Верных меток порога, %", fontsize=10.5)
    clean(ax, "y", 10.5)
    ax.tick_params(axis="x", length=0, labelsize=10)

    fig.subplots_adjust(wspace=0.32)
    save(fig, "s09-transfer", [str(EPISODES), "39-twin-dataset-2026-11-26.md, разделы 4-5"],
         "Набор афферентов по шести точкам, порог 200 и зона 200--833, перенос на новую точку")


# ------------------------------- кадр 10: допуск оператора и объём проверки

def fig_feasibility() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(FULL, 3.6), gridspec_kw={"width_ratios": [1.55, 1]})
    ax = axes[0]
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
        ax.text(104, yy + 0.03, "допуск " + dec(bound) + " %", va="center", ha="left",
                fontsize=9.5, color=ACCENT)
        ax.text(104, yy - 0.23, "запас " + dec(margin) + "\u00d7", va="center", ha="left",
                fontsize=9.5, color=ACCENT)
    ax.set_yticks([1, 0])
    ax.set_yticklabels([r[0] + "\nошибка " + dec(r[1]) + " %" for r in rows],
                       fontsize=9.5, linespacing=1.25)
    ax.set_xlim(0, 178)
    ax.set_ylim(-0.5, 1.5)
    ax.set_xticks([0, 25, 50, 75, 100, 125])
    ax.set_xlabel("Ошибка и допуск, % от исходного значения", fontsize=10, labelpad=4)
    clean(ax, "x", 10)
    ax.tick_params(axis="y", length=0)

    ax = axes[1]
    width = 0.34
    for j, cv in enumerate((0.2, 0.3)):
        xs = np.arange(3) + (j - 0.5) * width
        vs = [next(r["paired"] for r in M["operator"]["power"]
                   if r["cv"] == cv and r["rel"] == rel) for rel in (0.10, 0.15, 0.20)]
        bars = ax.bar(xs, vs, width=width, color=[INK, MID][j], edgecolor=INK, linewidth=0.8,
                      label="CV = " + dec(cv), zorder=3)
        for bar, v in zip(bars, vs, strict=True):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 2.5, f"{v:.0f}", ha="center",
                    fontsize=9.5, fontweight="bold")
    ax.set_xticks(np.arange(3))
    ax.set_xticklabels(["10 %", "15 %", "20 %"], fontsize=10)
    ax.set_xlabel("Обнаруживаемое различие", fontsize=10, labelpad=4)
    ax.set_ylabel("Пар наблюдений", fontsize=10.5)
    ax.set_ylim(0, 92)
    ax.set_yticks([0, 20, 40, 60, 80])
    clean(ax, "y", 10)
    ax.legend(frameon=False, fontsize=9, loc="upper left", ncol=1,
              bbox_to_anchor=(0.0, 1.02), handlelength=1.1, labelspacing=0.2,
              borderpad=0.1)
    ax.tick_params(axis="x", length=0)

    fig.subplots_adjust(wspace=0.34)
    save(fig, "s10-feasibility", ["PUB-003 metrics.json: operator.derived, operator.power"],
         "Ошибка оператора против допуска и число парных наблюдений при CV 0,2 и 0,3")


# -------------------------------------------- кадр 6: форма ECAP и кривая роста

def fig_ecap() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FULL, 2.75),
                                   gridspec_kw={"width_ratios": [1.15, 1]})
    t = np.linspace(0.0, 12.0, 1200)

    def bump(c, w, a):
        return a * np.exp(-((t - c) / w) ** 2)

    sig = bump(2.45, 0.42, 4.2) + bump(3.35, 0.34, -8.6) + bump(4.55, 0.60, 5.0) \
        + bump(6.6, 1.1, -1.3)
    ax1.axvspan(0.0, 1.5, color=ACCENT, alpha=0.13, zorder=1, linewidth=0)
    ax1.plot(t, sig, color=INK, linewidth=1.3, zorder=3)
    ax1.axhline(0, color=MID, linewidth=0.8, zorder=1)
    ax1.text(0.75, 0.0, "артефакт стимула, на 2--3 порядка больше", fontsize=8.5,
             color=ACCENT, ha="center", va="center", rotation=90)
    for x, y, s, dy in ((2.45, 4.2, "P1", 0.7), (3.35, -8.6, "N1", -0.6),
                        (4.55, 5.0, "P2", 0.7)):
        ax1.text(x, y + dy, s, fontsize=10, ha="center",
                 va="bottom" if dy > 0 else "top", fontweight="bold")
    ax1.set_xlim(0, 12)
    ax1.set_ylim(-11.5, 9.5)
    ax1.set_yticks([])
    ax1.set_xlabel("Время от импульса, мс", fontsize=10, labelpad=3)
    ax1.set_ylabel("Напряжение\nна контактах", fontsize=9.5, labelpad=3, linespacing=0.95)
    clean(ax1, "", 9.5)

    cur = np.linspace(0, 9.6, 400)
    thr, slope, top = 1.9, 1.55, 1.0
    amp = top / (1 + np.exp(-(cur - thr) / slope * 1.6))
    ax2.plot(cur, amp, color=INK, linewidth=1.6, zorder=3)
    ax2.plot([thr], [top / (1 + np.exp(0))], marker="o", markersize=5, color=ACCENT, zorder=4)
    ax2.annotate("порог", xy=(thr, 0.5), xytext=(thr + 0.9, 0.20), fontsize=9.5, color=ACCENT,
                 arrowprops=dict(arrowstyle="-", color=ACCENT, linewidth=0.9))
    ax2.axhline(1.0, color=MID, linewidth=0.8, linestyle=(0, (3, 2)), zorder=1)
    ax2.text(9.6, 0.93, "насыщение", fontsize=9, color=GREY, ha="right", va="top")
    ax2.set_xlim(0, 9.8)
    ax2.set_ylim(0, 1.12)
    ax2.set_yticks([0, 0.5, 1.0])
    ax2.set_ylabel("Амплитуда\nECAP", fontsize=10, labelpad=2, linespacing=0.95)
    ax2.set_xlabel("Ток стимуляции, мкА", fontsize=10, labelpad=3)
    clean(ax2, "y", 9.5)

    fig.subplots_adjust(wspace=0.28)
    save(fig, "s06-ecap", ["качественная схема по [S766]; амплитуды и токи условны"],
         "Форма ответа P1--N1--P2 после артефакта стимула и кривая роста с порогом и наклоном")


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
    fig_response(rows)
    fig_transfer(rows)
    fig_feasibility()
    fig_ecap()
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("assets", len(manifest))