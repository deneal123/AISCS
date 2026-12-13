# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26"]
# ///
"""Ассеты доклада PRES-001 (11 кадров).

Один рисунок --- одно утверждение: внутреннего заголовка нет, утверждение несёт
заголовок кадра, пояснения остаются в речи спикера. Ширина рисунка равна ширине
его показа на кадре, поэтому кегль подписей на слайде совпадает с заданным здесь
(полный кадр --- 9,0 дюйма, половина кадра --- 4,3 дюйма). Источники: PUB-003
metrics.json, корпус эпизодов цифрового двойника, корпус ECAP-совместимых
эпизодов, обученная базовая модель.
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
ECAP = HERE / "ecap-real.json"
TRAINING = HERE / "training-results.json"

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
ECAP_DATA = json.loads(ECAP.read_text("utf-8"))
TRAIN = json.loads(TRAINING.read_text("utf-8"))
manifest: list[dict] = []


def dec(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Доля и её 95 % интервал Уилсона; знаменатель --- число средств или работ."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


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


# --------------------------------------------------- кадр 3: дефицит в корпусе

def fig_deficit() -> None:
    stages = ["включено в корпус",
              "целевая переменная\nотлична от класса стимула",
              "межсубъектная\nоценка",
              "внешняя\nпроверка",
              "сообщён разброс\nоценки"]
    vals = list(M["clinical"]["chain_nested"])
    y = np.arange(len(stages))[::-1].astype(float)
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(FULL, 4.15),
                                  gridspec_kw={"width_ratios": [1.72, 1.0]})
    colors = [MID, DARK, DARK, DARK, ACCENT]
    ax.barh(y, vals, height=0.56, color=colors, edgecolor=INK, linewidth=0.9, zorder=3)
    for yy, v in zip(y, vals, strict=True):
        lo, hi = (round(b * 130, 3) for b in wilson(v, 130))
        ax.errorbar(v, yy + 0.34, xerr=[[v - lo], [hi - v]], fmt="none",
                    ecolor=INK, elinewidth=1.1, capsize=3, capthick=1.1, zorder=5)
        if v >= 60:
            ax.text(v - 3, yy, str(v), va="center", ha="right", fontsize=14,
                    fontweight="bold", color="white")
        else:
            ax.text(hi + 2.0, yy, str(v), va="center", ha="left", fontsize=14,
                    fontweight="bold", color=ACCENT if v == 0 else INK)
    ax.text(139, y[0] + 0.52, "убыль", va="bottom", ha="left", fontsize=9.5, color=GREY)
    for i in range(len(vals) - 1):
        mid = (y[i] + y[i + 1]) / 2
        ax.text(139, mid, "\u2212" + str(vals[i] - vals[i + 1]), va="center", ha="left",
                fontsize=11.5, color=GREY)
    ax.set_yticks(y)
    ax.set_yticklabels(stages, fontsize=11.5, linespacing=0.95)
    ax.set_xlim(0, 165)
    ax.set_xticks([0, 30, 60, 90, 120])
    ax.set_xlabel("Работ из 130", fontsize=10.5, labelpad=4)
    clean(ax, "x", 10.5)
    ax.tick_params(axis="y", length=0)

    ecap = M["clinical"]["ecap"]
    acc = ecap["access"]
    # 12 работ с записью ответа по режиму доступа: открытых наборов нет ни одного
    modes = [("не указан", acc["not_reported"], LIGHT),
             ("закрыт", acc["closed"], MID),
             ("по контролю", acc["controlled"], DARK),
             ("открыт", acc.get("open", 0), ACCENT)]
    ys = np.arange(len(modes))[::-1].astype(float)
    for yy, (name, value, color) in zip(ys, modes, strict=True):
        if value:
            ax2.barh([yy], [value], height=0.52, color=color, edgecolor=INK, linewidth=0.9,
                     zorder=3)
            ax2.text(value + 0.3, yy, str(value), va="center", ha="left", fontsize=12.5,
                     fontweight="bold", color=ACCENT if name == "открыт" else INK)
        else:
            # нулевая полоса не рисуется, но её место обозначено меткой у оси
            ax2.text(0.3, yy, "0", va="center", ha="left", fontsize=12.5,
                     fontweight="bold", color=ACCENT)
    ax2.set_yticks(ys)
    ax2.set_yticklabels([m[0] for m in modes], fontsize=10.5)
    ax2.set_xlim(0, 11.6)
    ax2.set_xticks([0, 3, 6, 9])
    ax2.set_xlabel("Работ из 12", fontsize=9.5, labelpad=4)
    ax2.set_ylim(-0.6, 3.6)
    clean(ax2, "x", 10.5)
    ax2.tick_params(axis="y", length=0)

    fig.subplots_adjust(wspace=0.62)
    save(fig, "s03-deficit", ["PUB-003 metrics.json: clinical.chain_nested, clinical.ecap"],
         "Последовательность отбора 130 -> 125 -> 31 -> 11 -> 0 и режим доступа в 12 работах "
         "с записью ответа: 8 не указан, 3 закрыт, 1 по контролю, 0 открыт; отрезки --- "
         "95 % интервал Уилсона доли в пересчёте на число работ")


# ------------------------------------------------ кадр 4: покрытие слоёв

def fig_layers() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(FULL, 3.45), gridspec_kw={"width_ratios": [1.6, 1]})
    ax = axes[0]
    labels = ["структура связей", "нейронная динамика", "тело и среда",
              "измерительный канал"]
    full = [M["tools"]["layers"][k]["yes"] for k in ("L1", "L2", "L3", "L4")]
    part = [M["tools"]["layers"][k]["partial"] for k in ("L1", "L2", "L3", "L4")]
    none = [M["tools"]["layers"][k]["no"] for k in ("L1", "L2", "L3", "L4")]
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
        lo, hi = (v * 32 for v in wilson(f, 32))
        ax.errorbar(f, yy + 0.33, xerr=[[f - lo], [hi - f]], fmt="none",
                    ecolor=ACCENT, elinewidth=1.0, capsize=2.5, capthick=1.0, zorder=6)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=11)
    ax.set_ylim(-0.62, 3.6)
    ax.set_xlim(0, 32)
    ax.set_xticks([0, 8, 16, 24, 32])
    ax.set_xlabel("Инструментов из 32", fontsize=10.5, labelpad=4)
    clean(ax, "x", 10.5)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.27), ncol=3, frameon=False,
              fontsize=10, handlelength=1.3, columnspacing=1.6)

    ax = axes[1]
    pairs = M["tools"]["pairs"]
    keys = ["L1&L2", "L1&L3", "L2&L3"]
    names = ["структура\nи динамика", "структура\nи тело", "динамика\nи тело"]
    x = np.arange(len(keys))
    obs = [pairs[k]["observed"] for k in keys]
    exp = [pairs[k]["expected"] for k in keys]
    w = 0.36
    ax.bar(x - w / 2, obs, width=w, color=INK, edgecolor=INK, linewidth=0.9, zorder=3,
           label="наблюдено")
    ax.bar(x + w / 2, exp, width=w, color="white", edgecolor=ACCENT, linewidth=1.3,
           hatch="///", zorder=3, label="ожидание")
    for xx, v, k in zip(x - w / 2, obs, keys, strict=True):
        ax.text(xx, v + 0.12, str(v), ha="center", fontsize=12.5, fontweight="bold")
        ax.text(xx, 4.30, "p = " + dec(pairs[k]["fisher_p"], 3), ha="center", fontsize=8.5,
                color=ACCENT)
    for xx, v in zip(x + w / 2, exp, strict=True):
        ax.text(xx, v + 0.12, dec(v, 2) if v < 1 else dec(v, 1), ha="center", fontsize=11,
                color=ACCENT)
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=10, linespacing=0.95)
    ax.set_ylim(0, 5.2)
    ax.set_yticks([0, 1, 2, 3, 4])
    ax.set_ylabel("Инструментов из 32", fontsize=10.5)
    clean(ax, "y", 10.5)
    ax.tick_params(axis="x", length=0)
    ax.legend(frameon=False, fontsize=8.5, loc="upper center", ncol=2,
              bbox_to_anchor=(0.5, -0.20), handlelength=1.2, borderpad=0.1,
              labelspacing=0.2, columnspacing=1.0)

    fig.subplots_adjust(wspace=0.30)
    save(fig, "s04-layers", ["PUB-003 metrics.json: tools.layers, tools.pairs"],
         "Полное покрытие четырёх слоёв с 95 % интервалом Уилсона доли и совместное "
         "покрытие трёх пар слоёв против ожидания при независимости с точным критерием Фишера")


# --------------------------------------------- кадр 5: побеги по точкам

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
    fig, (ax, axr) = plt.subplots(1, 2, figsize=(5.85, 2.75),
                                  gridspec_kw={"width_ratios": [2.35, 1.0]}, sharey=True)
    ax.pcolormesh(np.arange(len(currents) + 1) - 0.5, np.arange(len(SHORT) + 1) - 0.5,
                  grid, cmap="Greys", vmin=-0.22, vmax=1.0, edgecolors="white", linewidth=3.0)
    for i in range(len(SHORT)):
        for j in range(len(currents)):
            n = int(round(grid[i, j] * 3))
            if n:
                ax.text(j, i, str(n), ha="center", va="center", fontsize=13.5, color="white")
    ax.set_xticks(range(len(currents)))
    ax.set_xticklabels([MICRO.get(abs(int(c)), str(c)) for c in currents], fontsize=11,
                       rotation=45, ha="right", rotation_mode="anchor")
    ax.set_yticks(range(len(SHORT)))
    ax.set_yticklabels([name for _, name in SHORT], fontsize=11, linespacing=0.95)
    ax.set_xlabel("Ток стимуляции, мкА", fontsize=11.5, labelpad=2)
    ax.tick_params(length=0)
    ax.set_frame_on(False)
    ax.set_ylim(len(SHORT) - 0.5, -0.5)

    for i, (site, _) in enumerate(SHORT):
        sel = [r for r in rows if r["reason"] == site]
        k = sum("escape" in r["labels"] for r in sel)
        frac = k / max(len(sel), 1)
        lo, hi = wilson(k, len(sel))
        axr.errorbar(frac, i, xerr=[[frac - lo], [hi - frac]], fmt="o", markersize=4.0,
                     color=INK, markerfacecolor=INK if k else "white", ecolor=GREY,
                     elinewidth=1.0, capsize=2.2, capthick=1.0, zorder=4)
        axr.text(1.04, i, f"{k}/{len(sel)}", va="center", ha="left", fontsize=9.5,
                 color=GREY)
    axr.set_xlim(-0.08, 1.32)
    axr.set_xticks([0, 0.5, 1.0])
    axr.set_xticklabels(["0", "0,5", "1"], fontsize=11)
    axr.set_xlabel("Доля побегов", fontsize=11.5, labelpad=2)
    for side in ("top", "right", "left"):
        axr.spines[side].set_visible(False)
    axr.tick_params(axis="y", length=0)
    axr.tick_params(axis="x", length=2.5, labelsize=11)

    fig.subplots_adjust(wspace=0.06)
    save(fig, "s05-heatmap", [str(EPISODES), "labels, reason, current_na (126 эпизодов)"],
         "Число побегов из трёх прогонов по шести точкам и семи токам и доля побегов "
         "по точке с 95 % интервалом Уилсона")


# ----------------------------------- кадр 7: отклик сети и изгиб брюшка

def fig_response(rows) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FULL, 3.15),
                                   gridspec_kw={"width_ratios": [1.42, 1]})
    t = np.arange(121)
    for cur, color, label, z in ((-9600.0, INK, "9,6 мкА", 3), (0.0, MID, "0 мкА", 2)):
        acts = [np.cumsum(r["network"]["activity"]) for r in rows
                if r["reason"] == "abdomen_behavioural" and r["current_na"] == cur]
        mean = np.mean(acts, axis=0)
        sd = np.std(acts, axis=0, ddof=1)
        ax1.fill_between(t, mean - sd, mean + sd, color=color, alpha=0.18, linewidth=0,
                         zorder=z - 0.5)
        ax1.plot(t, mean, color=color, linewidth=1.4, zorder=z, label=label)
    ax1.set_xlim(0, 120)
    ax1.set_ylim(0, 2400)
    ax1.set_xticks([0, 20, 40, 60, 80, 100, 120])
    ax1.set_yticks([0, 800, 1600, 2400])
    ax1.annotate("1144 клетки за один тик", xy=(4.6, 1125.0), xytext=(20.0, 1215.0),
                 fontsize=9.0, color=INK, va="center", ha="left",
                 arrowprops={"arrowstyle": "-", "linewidth": 0.8, "color": GREY,
                             "shrinkA": 2.0, "shrinkB": 2.0})
    ax1.set_xlabel("Время от начала эпизода, мс", fontsize=10, labelpad=3)
    ax1.set_ylabel("Накопленные спайки", fontsize=10, labelpad=3)
    ax1.legend(frameon=False, fontsize=9.5, loc="center right", handlelength=1.2,
               borderpad=0.2, labelspacing=0.25)
    clean(ax1, "y", 9.5)

    curs = [0, 1.2, 2.4, 3.0, 3.6, 4.8, 9.6]
    for i, cur in enumerate(curs):
        vals = [np.degrees(r["body"]["curl_change_rad"]) for r in rows
                if r["reason"] == "abdomen_behavioural" and abs(r["current_na"]) == cur * 1000]
        jitter = np.linspace(-0.12, 0.12, len(vals))
        ax2.plot([i] * len(vals) + jitter, vals, marker="o", markersize=3.6, linestyle="none",
                 color=MID, markerfacecolor=MID, markeredgecolor=INK, markeredgewidth=0.6,
                 zorder=3)
        mean = float(np.mean(vals))
        sd = float(np.std(vals, ddof=1))
        ax2.errorbar(i, mean, yerr=[[min(sd, mean - min(vals))], [min(sd, max(vals) - mean)]],
                     fmt="none", ecolor=ACCENT, elinewidth=1.3, capsize=4, capthick=1.3,
                     zorder=4)
        ax2.plot([i - 0.19, i + 0.19], [mean] * 2, color=ACCENT, linewidth=1.8, zorder=5)
    ax2.axhline(-0.05 * 180 / np.pi, color=ACCENT, linewidth=1.1, linestyle=(0, (4, 2)),
                zorder=1)
    ax2.text(6.35, -0.05 * 180 / np.pi + 0.35, "порог \u22120,05 рад", fontsize=9,
             color=ACCENT, ha="right", va="bottom")
    # полоса ходьбы: размах изгиба на эпизодах без побега в поведенческой точке;
    # двойник по умолчанию идёт, поэтому отсутствие побега означает ходьбу
    walk = [np.degrees(r["body"]["curl_change_rad"]) for r in rows
            if r["reason"] == "abdomen_behavioural" and "escape" not in r["labels"]]
    ax2.axhspan(min(walk), max(walk), color=MID, alpha=0.20, zorder=1, linewidth=0)
    ax2.text(6.55, float(np.mean(walk)), "ходьба", fontsize=9, color=GREY, ha="right", va="center")

    ax2.set_xticks(range(len(curs)))
    ax2.set_xticklabels([dec(c, 1) for c in curs], fontsize=9.5)
    ax2.set_xlim(-0.6, 6.6)
    ax2.set_ylim(-11.6, 2.5)
    ax2.set_yticks([-10, -8, -6, -4, -2, 0])
    ax2.set_xlabel("Ток стимуляции, мкА", fontsize=10, labelpad=3)
    ax2.set_ylabel("Изгиб брюшка, градусы", fontsize=10, labelpad=3)
    clean(ax2, "y", 9.5)

    fig.subplots_adjust(wspace=0.30)
    save(fig, "s07-response",
         [str(EPISODES), "network.activity и body.curl_change_rad, поведенческая точка"],
         "Активность сети при 0 и 9,6 мкА с полосой стандартного отклонения по трём сидам "
         "и изгиб брюшка по токам: три сида, среднее и разброс")


# ------------------- кадр 6: запись ответа двойника и кривая роста с теорией

def hill_recruitment(current, fmax, i50, power):
    """Классическая кривая вовлечения: доля волокон как функция тока."""
    current = np.asarray(current, dtype=float)
    gain = np.where(current > 0, 1.0 / (1.0 + (i50 / np.maximum(current, 1e-9)) ** power), 0.0)
    return fmax * gain


def fit_recruitment(current, fibres):
    """Три параметра кривой вовлечения подбираются перебором по сетке."""
    current = np.asarray(current, dtype=float)
    fibres = np.asarray(fibres, dtype=float)
    best = None
    for i50 in np.arange(0.3, 6.01, 0.02):
        for power in np.arange(0.8, 8.01, 0.05):
            gain = hill_recruitment(current, 1.0, i50, power)
            denom = float((gain * gain).sum())
            if denom <= 0:
                continue
            fmax = float((gain * fibres).sum() / denom)
            residual = float(((fmax * gain - fibres) ** 2).sum())
            if best is None or residual < best[0]:
                best = (residual, fmax, i50, power)
    return best[1], best[2], best[3]


def proportional_theory(fibres, amplitude):
    """Теория точечного источника: размах пропорционален числу вовлечённых волокон.

    Свободный параметр один --- вклад одного волокна в микровольтах. Насыщение кривой
    роста получается само: волокна кончаются, потому что при больших токах вовлечено
    почти всё доступное.
    """
    fibres = np.asarray(fibres, dtype=float)
    amplitude = np.asarray(amplitude, dtype=float)
    per_fibre = float((fibres * amplitude).sum() / (fibres * fibres).sum())
    predicted = per_fibre * fibres
    residual = float(((predicted - amplitude) ** 2).sum())
    total = float(((amplitude - amplitude.mean()) ** 2).sum())
    return per_fibre, predicted, 1.0 - residual / total


def _site_series(site):
    """Точки кривой роста: среднее и разброс по двум сидам, fibres и ptp."""
    rows = ECAP_DATA["curves"][site]
    xs, amps, sds, fibres = [], [], [], []
    for cur in sorted({r["current"] for r in rows}, key=abs):
        sel = [r for r in rows if r["current"] == cur]
        xs.append(abs(cur) / 1000.0)
        amps.append(float(np.mean([r["ptp"] for r in sel])))
        sds.append(float(np.std([r["ptp"] for r in sel], ddof=1)))
        fibres.append(float(np.mean([r["fibres"] for r in sel])))
    return np.asarray(xs), np.asarray(amps), np.asarray(sds), np.asarray(fibres)


def fig_ecap_real() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FULL, 3.55),
                                   gridspec_kw={"width_ratios": [1.12, 1]})
    marks = {"abdomen_posterior": "s", "abdomen_behavioural": "o"}
    styles = {"abdomen_posterior": "-", "abdomen_behavioural": (0, (4, 2))}
    names = {"abdomen_posterior": "заднее брюшко", "abdomen_behavioural": "поведенческая точка"}
    grid = np.linspace(0.0, 10.2, 600)
    theory = {}
    for site, marker in marks.items():
        x, amp, sd, fib = _site_series(site)
        fmax, i50, power = fit_recruitment(x, fib)
        per_fibre, _, r2 = proportional_theory(fib, amp)
        theory[site] = (per_fibre, r2, fmax, i50, power)
        ax1.plot(grid, per_fibre * hill_recruitment(grid, fmax, i50, power),
                 color=ACCENT, linewidth=1.5, linestyle=styles[site], zorder=3)
        ax1.errorbar(x, amp, yerr=sd, marker=marker, markersize=5.0, linestyle="none",
                     color=INK, markerfacecolor=INK if site == "abdomen_posterior" else "white",
                     ecolor=GREY, elinewidth=0.9, capsize=2.5, capthick=0.9, zorder=4)
        ax2.plot(grid, hill_recruitment(grid, fmax, i50, power), color=ACCENT,
                 linewidth=1.4, linestyle=styles[site], zorder=3, label=names[site])
        ax2.plot(x, fib, marker=marker, markersize=5.0, linestyle="none", color=INK,
                 markerfacecolor=INK if site == "abdomen_posterior" else "white",
                 markeredgewidth=0.9, zorder=4, label=None)

    for site, y_text in (("abdomen_posterior", 296.0), ("abdomen_behavioural", 170.0)):
        per_fibre, r2, _, _, _ = theory[site]
        scale = dec(per_fibre, 2) + " мкВ на волокно, R\u00b2 = " + dec(r2, 2)
        caption = names[site] + ":\n" + scale
        ax1.text(5.30, y_text, caption, fontsize=9.0, color=ACCENT, va="top", ha="left",
                 linespacing=1.05)
    ax1.set_xlabel("Ток стимуляции, мкА", fontsize=10.5, labelpad=4)
    ax1.set_ylabel("Размах ответа, мкВ", fontsize=10.5)
    ax1.set_xlim(0, 10.2)
    ax1.set_ylim(0, 340)
    ax1.set_xticks([0, 2, 4, 6, 8, 10])
    ax1.set_yticks([0, 100, 200, 300])
    clean(ax1, "y", 10)

    ax2.set_xlabel("Ток стимуляции, мкА", fontsize=10.5, labelpad=4)
    ax2.set_ylabel("Число вовлечённых волокон", fontsize=10.5)
    ax2.set_xlim(0, 10.2)
    ax2.set_ylim(0, 560)
    ax2.set_xticks([0, 2, 4, 6, 8, 10])
    ax2.set_yticks([0, 200, 400])
    ax2.legend(loc="lower right", frameon=False, fontsize=9.0, handlelength=1.6,
               borderaxespad=0.2, labelspacing=0.35)
    clean(ax2, "y", 10)

    fig.subplots_adjust(wspace=0.30)
    save(fig, "s06-ecap-real",
         ["R:/Aspa/.work/ecap-export/corpus5-channels.jsonl (70 эпизодов)",
          "R:/Aspa/materials/text/document/chapters/01-foundations.tex:"
          " A(I) как функционал вовлечения"],
         "Слева кривые роста двух точек: точки --- средние по двум сидам, линия --- теория "
         "точечного источника с постоянным вкладом волокна; справа число вовлечённых волокон "
         "по тем же токам, откуда берётся насыщение")


# ------------------------------------------ кадр 8: состав корпуса и разбиение

def fig_dataset(rows) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FULL, 3.15),
                                   gridspec_kw={"width_ratios": [1.55, 1]})
    sites = [name for name, _ in SHORT]
    names = dict(SHORT)
    esc = [sum("escape" in r["labels"] for r in rows if r["reason"] == s) for s in sites]
    rest = [sum("escape" not in r["labels"] for r in rows if r["reason"] == s) for s in sites]
    x = np.arange(len(sites))
    ax1.bar(x, rest, width=0.58, color=LIGHT, edgecolor=INK, linewidth=0.9, zorder=3,
            label="побега нет")
    ax1.bar(x, esc, width=0.58, bottom=rest, color=ACCENT, edgecolor=INK, linewidth=0.9,
            zorder=3, label="побег")
    for xx, k in zip(x, esc, strict=True):
        if k:
            ax1.text(xx, rest[list(x).index(xx)] + k / 2, str(k), ha="center", va="center",
                     fontsize=10, color="white", fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels([names[s].replace("брюшко ", "") for s in sites], fontsize=9.5,
                        rotation=30, ha="right", rotation_mode="anchor")
    ax1.set_ylim(0, 28)
    ax1.set_yticks([0, 7, 14, 21])
    ax1.set_ylabel("Эпизодов на точку, из 21", fontsize=10.5)
    clean(ax1, "y", 10)
    ax1.tick_params(axis="x", length=0)
    ax1.legend(frameon=False, fontsize=9, loc="upper right", handlelength=1.2,
               borderpad=0.2, labelspacing=0.25)

    first = TRAIN["random_split"][0]
    parts = [("обучение", first["train"], INK), ("контроль", first["valid"], MID),
             ("тест", first["test"], ACCENT)]
    labels = [p[0] for p in parts]
    values = [p[1] for p in parts]
    bars = ax2.bar(labels, values, width=0.52, color=[p[2] for p in parts],
                   edgecolor=INK, linewidth=0.9, zorder=3)
    for bar, v in zip(bars, values, strict=True):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 2.0, str(v), ha="center",
                 fontsize=12, fontweight="bold")
    ax2.set_ylim(0, 104)
    ax2.set_yticks([0, 25, 50, 75, 100])
    ax2.set_ylabel("Эпизодов", fontsize=10.5)
    ax2.set_xlabel("Стратифицированное разбиение, 5 повторов", fontsize=9.5, labelpad=4)
    clean(ax2, "y", 10)
    ax2.tick_params(axis="x", length=0, labelsize=10)

    fig.subplots_adjust(wspace=0.32)
    save(fig, "s08-dataset", [str(EPISODES), str(TRAINING)],
         "Эпизоды по шести точкам с разделением на побег и его отсутствие; размеры "
         "стратифицированного разбиения 88 / 19 / 19 на одном из пяти повторов")


# ------------------------------------- кадр 10: кривая обучения и перенос точки

def fig_learning() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FULL, 3.20),
                                   gridspec_kw={"width_ratios": [1.25, 1]})
    curve = TRAIN["learning_curve"]
    size = np.array([c["size"] for c in curve], dtype=float)
    acc = np.array([c["test_accuracy"] for c in curve], dtype=float) * 100
    sd = np.array([c["test_sd"] for c in curve], dtype=float) * 100
    tr = np.array([c["train_accuracy"] for c in curve], dtype=float) * 100
    ax1.fill_between(size, acc - sd, acc + sd, color=MID, alpha=0.35, linewidth=0, zorder=2)
    ax1.plot(size, acc, color=INK, linewidth=1.6, marker="o", markersize=5, zorder=3,
             label="на отложенных 26 эпизодах")
    ax1.plot(size, tr, color=GREY, linewidth=1.2, linestyle=(0, (3, 2)), zorder=3,
             label="на обучении")
    ax1.set_xlim(10, 92)
    ax1.set_ylim(70, 103)
    ax1.set_yticks([75, 85, 95])
    ax1.set_xlabel("Эпизодов в обучении", fontsize=10.5, labelpad=3)
    ax1.set_ylabel("Верных меток, %", fontsize=10.5, labelpad=3)
    ax1.legend(frameon=False, fontsize=9, loc="lower right", handlelength=1.3,
               borderpad=0.2, labelspacing=0.25)
    clean(ax1, "y", 10)

    # Сравнение обученной модели с однопороговым правилом по числу возбуждённых
    # клеток на одном и том же протоколе «одна точка вон». Точность считается по
    # объединённым предсказаниям шести фолдов, поэтому фолд без побегов не даёт
    # ложных ста процентов.
    pooled = TRAIN["pooled_loso"]["model"]
    rule = TRAIN["pooled_loso"]["rule"]
    names = ["модель\nпять признаков", "правило\nпорог по клеткам"]
    vals = [pooled["accuracy"] * 100, rule["accuracy"] * 100]
    x = np.arange(len(names))
    bars = ax2.bar(x, vals, width=0.50, color=[INK, MID], edgecolor=INK, linewidth=0.9,
                   zorder=3)
    ax2.axhline(76.2, color=ACCENT, linewidth=1.0, linestyle=(0, (4, 2)), zorder=2,
                label="всегда «побега нет»: 76,2 %")
    for bar, v in zip(bars, vals, strict=True):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 2.0, dec(v), ha="center",
                 fontsize=12, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names, fontsize=9.5, linespacing=0.95)
    ax2.set_xlim(-0.62, len(names) - 0.38)
    ax2.set_ylim(0, 112)
    ax2.set_yticks([0, 25, 50, 75, 100])
    ax2.set_ylabel("Верных меток, %", fontsize=10.5, labelpad=3)
    ax2.set_xlabel("Шесть фолдов «одна точка вон»", fontsize=9.5, labelpad=4)
    ax2.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.30),
               handlelength=1.6)
    clean(ax2, "y", 10)
    ax2.tick_params(axis="x", length=0)

    fig.subplots_adjust(wspace=0.30)
    save(fig, "s10-learning", [str(TRAINING)],
         "Кривая обучения по пяти повторам с полосой стандартного отклонения и точность "
         "обученной модели и однопорогового правила по объединённым предсказаниям шести "
         "фолдов «одна точка вон» против доли мажоритарного класса")


# ------------------------------- кадр 9: признаки и их разделяющая способность

def fig_features(rows) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(FULL, 3.10),
                                   gridspec_kw={"width_ratios": [1.15, 1]})
    names = ["ток стимуляции", "возбуждённые\nклетки", "спайки", "пиковая\nактивность",
             "активные\nтики"]
    coef = TRAIN["full_fit"]["coefficients"]
    y = np.arange(len(names))[::-1]
    colors = [GREY] + [INK] * 4
    ax1.barh(y, coef, height=0.55, color=colors, edgecolor=INK, linewidth=0.9, zorder=3)
    for yy, v in zip(y, coef, strict=True):
        ax1.text(v + 0.04, yy, dec(v, 2), va="center", ha="left", fontsize=10.5)
    ax1.set_yticks(y)
    ax1.set_yticklabels(names, fontsize=10, linespacing=0.95)
    ax1.set_xlim(0, 1.85)
    ax1.set_xticks([0, 0.5, 1.0, 1.5])
    ax1.set_xlabel("Вес признака после стандартизации", fontsize=10, labelpad=3)
    clean(ax1, "x", 9.5)
    ax1.tick_params(axis="y", length=0)

    # Разделение по числу возбуждённых клеток: два облака эпизодов и общая зона
    # 523--555, из-за которой остаются ошибки на отложенной точке.
    esc = [r["dataset"]["recruited_afferents"] for r in rows if "escape" in r["labels"]]
    no = [r["dataset"]["recruited_afferents"] for r in rows if "escape" not in r["labels"]]
    rng = np.random.default_rng(7)
    for value, yy, color, label in ((no, 0, MID, "побега нет"), (esc, 1, ACCENT, "побег")):
        jitter = rng.uniform(-0.16, 0.16, len(value))
        ax2.plot(value, np.full(len(value), yy) + jitter, marker="o", markersize=4.0,
                 linestyle="none", color=color, markeredgecolor=INK, markeredgewidth=0.5,
                 zorder=3, label=label)
    ax2.axvspan(523, 555, facecolor=ACCENT, alpha=0.22, edgecolor=ACCENT,
                linewidth=0.9, zorder=1)
    ax2.annotate("общая зона\n523--555", xy=(545, 1.30), xytext=(760, 1.52),
                 fontsize=9, ha="left", va="center",
                 arrowprops=dict(arrowstyle="-", color=INK, linewidth=0.8,
                                 shrinkA=0, shrinkB=2))
    ax2.set_yticks([0, 1])
    ax2.set_yticklabels(["побега нет", "побег"], fontsize=10)
    ax2.set_ylim(-0.55, 1.85)
    ax2.set_xlim(-40, 1230)
    ax2.set_xticks([0, 300, 600, 900, 1200])
    ax2.set_xlabel("Возбуждённых сенсорных клеток", fontsize=10, labelpad=3)
    clean(ax2, "x", 9.5)
    ax2.tick_params(axis="y", length=0)

    fig.subplots_adjust(wspace=0.34)
    save(fig, "s09-features", [str(TRAINING), str(EPISODES)],
         "Веса пяти признаков логистической регрессии после стандартизации и распределение "
         "числа возбуждённых клеток по классам с общей зоной 523--555")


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
    fig_ecap_real()
    fig_response(rows)
    fig_dataset(rows)
    fig_features(rows)
    fig_learning()
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("assets", len(manifest))
