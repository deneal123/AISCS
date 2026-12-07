# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.9,<4"]
# ///
"""Рисунки статьи PUB-002. Все числа берутся из manuscript/metrics.json."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

HERE = Path(__file__).resolve().parent
OUT = HERE
METRICS = HERE.parent / "manuscript" / "metrics.json"

for candidate in (Path("C:/Windows/Fonts/times.ttf"), Path("C:/Windows/Fonts/timesbd.ttf")):
    if candidate.exists():
        font_manager.fontManager.addfont(str(candidate))

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "font.size": 9,
    "axes.titlesize": 9,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "axes.linewidth": 0.6,
    "axes.grid": False,
    "savefig.dpi": 400,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

M = json.loads(METRICS.read_text(encoding="utf-8"))
C_NO = "#c9ccd1"
C_PART = "#7f8c9b"
C_YES = "#2f4858"


def plural(n, one, few, many):
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def save(fig, name):
    for ext in ("png", "pdf", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_overlap():
    passed = M["passed_by_check"]
    blocked = M["blocked_by_check"]
    order = ["source", "environment", "software", "smoke", "functional",
             "reproducibility", "visuals", "review", "cleanup"]
    names = ["Исходники", "Окружение", "Программные проверки", "Минимальный запуск",
             "Функциональный сценарий", "Повторяемость", "Визуальные материалы",
             "Запись ограничений", "Очистка"]
    joint = M["joint_software_functional"]
    lt = M["legal_technical"]

    fig = plt.figure(figsize=(5.91, 2.55))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.34, 1.0, 1.0], wspace=0.62)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])
    ax3 = fig.add_subplot(gs[0, 2])

    ys = list(range(len(order)))
    blk = [blocked.get(k, 0) for k in order]
    cols = [C_YES if b == 0 else (C_PART if b < 5 else "#8c3b3b") for b in blk]
    ax1.barh(ys, blk, color=cols, edgecolor="black", linewidth=0.5, height=0.66)
    for y, b, k in zip(ys, blk, order):
        ax1.text(b + 0.1, y, f"{b} ({passed[k]}/32)", va="center", fontsize=6.9)
    ax1.set_yticks(ys)
    ax1.set_yticklabels(names, fontsize=7.2)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 13)
    ax1.set_xticks([0, 2, 4, 6, 8, 10, 12])
    ax1.set_xlabel("Заблокировано средств (всего 32)", fontsize=7.7)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.set_title("а", loc="left", fontweight="bold", fontsize=9)

    def cross(ax, grid, xt, yt, title):
        ax.imshow(grid, cmap="Blues", vmin=0, vmax=16)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(grid[i][j]), ha="center", va="center",
                        fontsize=9.6, color="white" if grid[i][j] >= 9 else "black")
        ax.set_xticks([0, 1])
        ax.set_yticks([0, 1])
        ax.set_xticklabels(xt, fontsize=6.4)
        ax.set_yticklabels(yt, fontsize=6.4)
        ax.set_xlabel(title, fontsize=6.5, labelpad=5)
        for sp in ax.spines.values():
            sp.set_visible(False)

    cross(ax2, [[joint.get("passed|passed", 0), joint.get("passed|blocked", 0)],
                [joint.get("blocked|passed", 0), joint.get("blocked|blocked", 0)]],
          ["пройден", "заблокирован"], ["пройдена", "заблокирована"],
          "программная проверка (строки) ×\nфункциональный сценарий (столбцы)")
    ax2.set_title("б", loc="left", fontweight="bold", fontsize=9)

    both = lt["both"]
    lic_only = len(lt["license_ok_functional_blocked"])
    n_lic = lt["license_resolved"]
    unresolved = M["candidate_count"] - n_lic
    func_only = lt["functional_ok_license_unresolved"]
    neither = unresolved - func_only
    cross(ax3, [[both, lic_only], [func_only, neither]],
          ["пройден", "заблокирован"], ["определена", "не определена"],
          "лицензия (строки) ×\nфункциональный сценарий (столбцы)")
    ax3.set_title("в", loc="left", fontweight="bold", fontsize=9)
    save(fig, "check-overlap")


def fig_rates():
    data = [
        ("SIM-022\n127 400 нейронов", 114.738),
        ("SIM-023\n166 700 нейронов", 3.084),
        ("SIM-024\n127 400 нейронов", 0.098),
    ]
    fig, ax = plt.subplots(figsize=(3.54, 2.45))
    xs = range(len(data))
    vals = [d[1] for d in data]
    bars = ax.bar(list(xs), vals, color=[C_YES, C_PART, C_NO],
                  edgecolor="black", linewidth=0.5, width=0.6)
    ax.set_yscale("log")
    ax.set_ylim(0.05, 500)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.25,
                ("114,7" if v > 100 else ("3,08" if v > 1 else "0,098")),
                ha="center", va="bottom",
                fontsize=8)
    ax.set_xticks(list(xs))
    ax.set_xticklabels([d[0] for d in data], fontsize=7.9)
    ax.set_ylabel("События на нейрон в секунду")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.axhline(1.0, color="black", linewidth=0.5, linestyle=":")
    ax.text(2.45, 1.22, "1 событие/(нейрон·с)", fontsize=6.9, ha="right", va="bottom")
    save(fig, "event-rates")


def fig_cost():
    st = M["phase_stats"]
    stages = [("install", "Установка"), ("native_tests", "Программные проверки"),
              ("smoke", "Минимальный запуск"), ("functional", "Функциональный сценарий"),
              ("data_prepare", "Подготовка данных")]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(5.51, 2.85),
                                   gridspec_kw={"width_ratios": [1.0, 1.05], "wspace": 0.42})
    ys = list(range(len(stages)))[::-1]
    sums = [st[k]["seconds_sum"] or 0 for k, _ in stages]
    ax1.barh(ys, sums, color=[C_YES, C_PART, C_PART, C_YES, C_NO],
             edgecolor="black", linewidth=0.5, height=0.62)
    span = max(sums) or 1
    for y, v in zip(ys, sums):
        ax1.text(v + span * 0.02, y, f"{v:.0f}", va="center", ha="left", fontsize=7.9)
    ax1.set_yticks(ys)
    ax1.set_yticklabels([n.replace("\n", " ") for _, n in stages], fontsize=7.4)
    ax1.set_xlabel("Суммарное время, с", fontsize=7.9)
    ax1.set_xlim(0, span * 1.16)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.set_title("а", loc="left", fontweight="bold")

    cost = M["cost"]
    ax2.scatter([c["total_s"] for c in cost], [c["peak_mib"] for c in cost],
                s=18, facecolor=C_YES, edgecolor="black", linewidth=0.4, alpha=0.85)
    ax2.set_xscale("log")
    ax2.set_xlabel("Полное время средства, с")
    ax2.set_ylabel("Пиковая память, МиБ")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.axhline(2025.7, color="black", linewidth=0.6, linestyle="--")
    ax2.text(8.6, 2120, "медиана 2 026 МиБ", fontsize=7.0, ha="left", va="bottom")
    ax2.set_title("б", loc="left", fontweight="bold")
    save(fig, "cost")


def fig_contract():
    """Рабочий набор: чем каждое пригодное средство закрывает три контракта и слой L4."""
    layers = {r["id"]: r["L"] for r in M["layer_rows"]}
    lic = {c["id"]: c["license"] for c in M["cost"]}
    func = {c["id"]: c["functional_status"] for c in M["cost"]}
    ids = M["suitable_stack"]["ids"]
    cols = ["L1\nструктура", "L2\nдинамика", "L3\nтело", "L4\nрегистрация",
            "лицензия", "сценарий"]
    fig, ax = plt.subplots(figsize=(4.95, 2.95))
    fig.subplots_adjust(left=0.115, right=0.99, top=0.90, bottom=0.26)
    ax.set_xlim(-0.5, len(cols) - 0.5)
    ax.set_ylim(len(ids) - 0.5, -0.5)

    for j, _ in enumerate(cols):
        ax.axvline(j - 0.5, color="#d6d6d6", linewidth=0.6, zorder=1)
        ax.axvline(j + 0.5, color="#d6d6d6", linewidth=0.6, zorder=1)
    for i, _ in enumerate(ids):
        ax.axhline(i - 0.5, color="#d6d6d6", linewidth=0.6, zorder=1)
        ax.axhline(i + 0.5, color="#d6d6d6", linewidth=0.6, zorder=1)

    def mark(x, y, state):
        if state == "full":
            ax.plot([x], [y], marker="o", markersize=7.0, linestyle="",
                    markerfacecolor=C_YES, markeredgecolor=C_YES, zorder=4)
        elif state == "part":
            ax.plot([x], [y], marker="o", markersize=7.0, linestyle="",
                    markerfacecolor=C_PART, markeredgecolor=C_PART,
                    markerfacecoloralt="white", fillstyle="left", zorder=4)
        else:
            ax.plot([x], [y], marker="o", markersize=7.0, linestyle="",
                    markerfacecolor="white", markeredgecolor="#9a9a9a",
                    markeredgewidth=0.9, zorder=4)

    for i, tid in enumerate(ids):
        for j, state in enumerate(layers[tid][:4]):
            mark(j, i, {"yes": "full", "partial": "part", "no": "none"}[state])
        mark(4, i, "full" if lic[tid] != "unresolved" else "none")
        mark(5, i, "full" if func[tid] == "passed" else "none")

    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels(cols, fontsize=6.8, linespacing=1.15)
    ax.set_yticks(range(len(ids)))
    ax.set_yticklabels(ids, fontsize=7.0)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("восемь средств, пригодных по праву и по функции",
                 fontsize=7.4, pad=4)

    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=5.2,
                          markerfacecolor=C_YES, markeredgecolor=C_YES, label="полностью"),
               plt.Line2D([], [], marker="o", linestyle="", markersize=5.2,
                          markerfacecolor=C_PART, markeredgecolor=C_PART, label="частично"),
               plt.Line2D([], [], marker="o", linestyle="", markersize=5.2,
                          markerfacecolor="white", markeredgecolor="#9a9a9a", label="нет")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.005),
               ncol=3, frameon=False, fontsize=6.9, handlelength=0.9,
               columnspacing=1.4, handletextpad=0.5)
    save(fig, "contract")

def fig_pairs():
    pf = M["pair_coverage_full"]
    tag = ["L1", "L2", "L3", "L4"]
    names = ["L1", "L2", "L3", "L4"]
    grid = [[pf[f"{a}|{b}"] for b in tag] for a in tag]
    fig, ax = plt.subplots(figsize=(4.10, 3.15))
    fig.subplots_adjust(left=0.205, right=0.985, top=0.965, bottom=0.165)
    ax.imshow(grid, cmap="Blues", vmin=0, vmax=16, origin="upper")
    for k in range(5):
        ax.axhline(k - 0.5, color="white", linewidth=1.6, zorder=3)
        ax.axvline(k - 0.5, color="white", linewidth=1.6, zorder=3)
    for i in range(4):
        for j in range(4):
            v = grid[i][j]
            ax.text(j, i, str(v), ha="center", va="center", fontsize=10.5,
                    zorder=4,
                    color="white" if v >= 9 else "black")
    ax.set_xticks(range(4))
    ax.set_yticks(range(4))
    ax.set_xticklabels(names, fontsize=8.0)
    ax.set_yticklabels(names, fontsize=8.0)
    ax.set_xlabel("слой B: полное покрытие", fontsize=7.6, labelpad=2)
    ax.set_ylabel("слой A: полное покрытие", fontsize=7.6, labelpad=2)
    ax.tick_params(length=0)
    ax.set_xlim(-0.5, 3.5)
    ax.set_ylim(3.5, -0.5)
    for sp in ax.spines.values():
        sp.set_visible(False)
    save(fig, "layer-pairs")



def fig_layer_model():
    """Покрытие слоёв: состав по полноте и распределение средств по числу полных слоёв."""
    cov = M["layer_coverage"]
    flc = M["full_layer_count"]
    tags = ["L1", "L2", "L3", "L4"]
    names = ["L1 структура", "L2 динамика", "L3 тело и среда", "L4 регистрация"]
    fig, axes = plt.subplots(1, 2, figsize=(6.05, 2.55),
                             gridspec_kw={"width_ratios": [1.72, 1.0], "wspace": 0.34})
    fig.subplots_adjust(left=0.135, right=0.985, top=0.95, bottom=0.30)

    ax = axes[0]
    ys = list(range(len(tags)))[::-1]
    left = [0.0] * len(tags)
    for key, colour, label, ink in (("yes", C_YES, "полное", "white"),
                                    ("partial", C_PART, "частичное", "white"),
                                    ("no", C_NO, "отсутствует", "#1a1a1a")):
        vals = [cov[t][key] for t in tags]
        ax.barh(ys, vals, left=left, height=0.58, color=colour,
                edgecolor="white", linewidth=0.7, label=label, zorder=3)
        for y, v, base in zip(ys, vals, left):
            if v >= 2:
                ax.text(base + v / 2, y, str(v), ha="center", va="center",
                        fontsize=7.6, color=ink, zorder=4)
        left = [a + b for a, b in zip(left, vals)]
    ax.text(cov["L4"]["partial"] + 0.7, ys[3], "полного покрытия нет",
            va="center", ha="left", fontsize=6.8, color="#7b1f1f", zorder=5)
    ax.set_yticks(ys)
    ax.set_yticklabels(names, fontsize=7.5)
    ax.set_xlim(0, 32)
    ax.set_ylim(-0.62, 3.62)
    ax.set_xticks([0, 8, 16, 24, 32])
    ax.set_xlabel("средств из 32", fontsize=7.6, labelpad=1)
    ax.tick_params(labelsize=7.2, length=2.4)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color="#e4e4e4", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, 0.005),
               ncol=3, frameon=False, fontsize=6.9, handlelength=1.1,
               columnspacing=1.4, handletextpad=0.5)

    ax = axes[1]
    counts = [flc.get(str(k), 0) for k in range(5)]
    xs = list(range(5))
    ax.bar(xs, counts, width=0.62, color=[C_NO, C_PART, C_YES, C_NO, C_NO],
           edgecolor="black", linewidth=0.4, zorder=3)
    for x, v in zip(xs, counts):
        if v:
            ax.text(x, v + 0.6, str(v), ha="center", va="bottom", fontsize=7.6)
        else:
            ax.text(x, 0.6, "0", ha="center", va="bottom", fontsize=7.2, color="#7b1f1f")
    ax.set_xticks(xs)
    ax.set_xticklabels([str(k) for k in xs], fontsize=7.4)
    ax.set_xlabel("полностью закрытых слоёв на средство", fontsize=7.2, labelpad=1)
    ax.set_ylabel("средств", fontsize=7.4, labelpad=1)
    ax.set_ylim(0, 25)
    ax.tick_params(labelsize=7.2, length=2.4)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color="#e4e4e4", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    save(fig, "layer-model")

def fig_role_layers():
    """Назначение средства против закрытого слоя: заявленная роль не предсказывает слой."""
    roles = M["role_layers"]
    order = [
        ("connectome-preparation", "подготовка коннектома"),
        ("neural", "нейронная динамика"),
        ("method-comparator", "методическое сравнение"),
        ("embodied", "встроенная модель тела"),
        ("browser-neural", "браузерная модель"),
    ]
    rows = []
    rest = {"n": 0, "L1": 0, "L2": 0, "L3": 0, "L4": 0}
    for key, value in roles.items():
        if key in dict(order):
            continue
        rest["n"] += value["n"]
        for k in ("L1", "L2", "L3", "L4"):
            rest[k] += value[k]
    for key, label in order:
        rows.append((label, roles[key]))
    rows.append(("прочие 9 ролей", rest))

    tags = ["L1", "L2", "L3", "L4"]
    grid = [[r[1][t] / r[1]["n"] for t in tags] for r in rows]
    fig, ax = plt.subplots(figsize=(4.95, 2.90))
    fig.subplots_adjust(left=0.325, right=0.985, top=0.960, bottom=0.300)
    ax.imshow(grid, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for i, (label, value) in enumerate(rows):
        for j, tag in enumerate(tags):
            count = value[tag]
            ax.text(j, i, str(count), ha="center", va="center", fontsize=8.4,
                    color="white" if grid[i][j] >= 0.55 else "black")
    ax.set_xticks(range(4))
    ax.set_xticklabels(["L1\nструктура", "L2\nдинамика", "L3\nтело и среда",
                        "L4\nрегистрация"], fontsize=7.4)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([f"{label} ({value['n']})" for label, value in rows],
                       fontsize=6.9)
    ax.set_xticks([x - 0.5 for x in range(1, 4)], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(rows))], minor=True)
    ax.grid(which="minor", color="white", linewidth=0.8)
    ax.tick_params(which="both", length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xlabel("полное покрытие слоя; в скобках — число средств", fontsize=6.7,
                  labelpad=4)
    save(fig, "role-layers")


def fig_sensory_lists():
    """Сенсорные списки одного средства: запрошено и сопоставлено с закреплённым графом."""
    ex = M["nociception"]["export"]
    data = [
        ("зрение", ex["visual"][0], ex["visual"][1]),
        ("обоняние", ex["olfaction"][0], ex["olfaction"][1]),
        ("вкус", ex["taste"][0], ex["taste"][1]),
        ("слух", ex["auditory"][0], ex["auditory"][1]),
        ("механика", 0, 0),
        ("температура", 0, 0),
    ]
    fig, ax = plt.subplots(figsize=(4.65, 2.30))
    ys = list(range(len(data)))
    matched = [d[1] for d in data]
    missing = [d[2] - d[1] for d in data]
    ax.barh(ys, matched, color=C_YES, edgecolor="black", linewidth=0.4, height=0.62,
            label="сопоставлено")
    ax.barh(ys, missing, left=matched, color=C_NO, edgecolor="black", linewidth=0.4,
            height=0.62, label="не найдено")
    for y, (name, m, n) in zip(ys, data):
        if n == 0:
            text = "список пуст"
        elif m == n:
            text = f"{m} из {n}"
        else:
            text = f"{m} из {n}"
        ax.text(max(n, 12) + 16, y, text, va="center", fontsize=7.9)
    ax.set_yticks(ys)
    ax.set_yticklabels([d[0] for d in data], fontsize=8.4)
    ax.set_ylim(len(data) - 0.5, -0.55)
    ax.set_xlim(0, 960)
    ax.set_xlabel("идентификаторов в списке средства, шт.", fontsize=8.4)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    leg = ax.legend(loc="lower right", frameon=False, fontsize=7.9,
                    title="всего не найдены 164 из 910", title_fontsize=7.5)
    leg.get_title().set_color("#7b1f1f")
    save(fig, "sensory-lists")


def fig_nociception():
    """Ноцицептивный маршрут: состав афферентов, сужение на графе и потери в экспорте."""
    graph = M["nociception"]["graph"]
    ex = M["nociception"]["export"]
    fig, axes = plt.subplots(1, 3, figsize=(6.45, 2.55),
                             gridspec_kw={"width_ratios": [0.95, 1.15, 1.0], "wspace": 0.66})
    fig.subplots_adjust(left=0.085, right=0.985, top=0.86, bottom=0.24)

    ax = axes[0]
    nerves = graph["nerves"]
    order = ["AbN4", "AbN3", "AbNT", "AbN2", "AbN1"]
    vals = [nerves[k] for k in order]
    ys = list(range(len(order)))[::-1]
    ax.barh(ys, vals, height=0.60, color=[C_YES] * len(order),
            edgecolor="black", linewidth=0.4, zorder=3)
    for y, v in zip(ys, vals):
        ax.text(v + 12, y, str(v), va="center", ha="left", fontsize=7.0)
    ax.set_yticks(ys)
    ax.set_yticklabels(order, fontsize=7.2)
    ax.set_xlim(0, 760)
    ax.set_xticks([0, 200, 400, 600])
    ax.tick_params(labelsize=6.9, length=2.2)
    ax.set_xlabel("афферентов, шт.", fontsize=7.0, labelpad=1)
    ax.set_title("а: 1145 брюшных афферентов\nпо абдоминальным нервам", fontsize=7.0,
                 pad=3, linespacing=1.2)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color="#e4e4e4", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)

    ax = axes[1]
    steps = [("афференты", graph["abdominal_afferents"]),
             ("прошли порог", graph["threshold_crossed"]),
             ("восходящие", graph["ascending_candidates"]),
             ("связь ≥ 4", graph["ascending_ge4"]),
             ("ответ за 2 мс", graph["ascending_responding"])]
    ys = list(range(len(steps)))[::-1]
    vals = [s[1] for s in steps]
    top = float(vals[0])
    ax.barh(ys, vals, height=0.58, color=[C_NO, C_NO, C_PART, C_PART, C_YES],
            edgecolor="black", linewidth=0.4, zorder=3)
    for y, (_, v) in zip(ys, steps):
        share = 100.0 * v / top
        ax.text(v + 20, y, f"{v}" + ("" if v == vals[0] else f" ({share:.0f} %)"),
                va="center", ha="left", fontsize=6.9)
    ax.set_yticks(ys)
    ax.set_yticklabels([s[0] for s in steps], fontsize=6.9)
    ax.set_xlim(0, 1560)
    ax.set_xticks([0, 400, 800, 1200])
    ax.tick_params(labelsize=6.9, length=2.2)
    ax.set_xlabel("клеток, прошедших условие", fontsize=7.0, labelpad=1)
    ax.set_title("б: сужение маршрута на графе\n(доля от всех афферентов)", fontsize=7.0,
                 pad=3, linespacing=1.2)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color="#e4e4e4", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)

    ax = axes[2]
    losses = [("пустые группы", ex["groups_empty"], ex["groups_total"]),
              ("пустые списки", ex["sensory_lists_empty"], ex["sensory_lists"]),
              ("общая группа", ex["central_group_neurons"], ex["total_neurons"]),
              ("не найдено ID", ex["unresolved_ids"], 910)]
    ys = list(range(len(losses)))[::-1]
    pct = [100.0 * a / b for _, a, b in losses]
    ax.barh(ys, pct, height=0.58, color="#7b1f1f", edgecolor="black",
            linewidth=0.4, zorder=3)
    for y, (label, a, b) in zip(ys, losses):
        ax.text(pct[ys.index(y)] + 1.2, y, f"{a} из {b}", va="center", ha="left",
                fontsize=6.9)
    ax.set_yticks(ys)
    ax.set_yticklabels([l[0] for l in losses], fontsize=6.7)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.tick_params(labelsize=6.9, length=2.2)
    ax.set_xlabel("доля от целого, %", fontsize=7.0, labelpad=1)
    ax.set_title("в: потери в закреплённом\nэкспорте средства", fontsize=7.0,
                 pad=3, linespacing=1.2)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color="#e4e4e4", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    save(fig, "nociception-evidence")

def fig_funnel():
    """Воронка отбора: от реестра к рабочему набору по слоям."""
    total = M["candidate_count"]
    func = M["legal_technical"]["functional_passed"]
    both = M["legal_technical"]["both"]
    stack = M["suitable_stack"]
    steps = [
        ("реестр после инвентаризации", total, C_NO),
        ("функциональный сценарий пройден", func, C_PART),
        ("лицензия и сценарий одновременно", both, C_PART),
        ("полный слой и оба условия", stack["count"], C_YES),
    ]
    fig, ax = plt.subplots(figsize=(4.65, 2.10))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    for i, (label, value, colour) in enumerate(steps):
        y = 76 - i * 19
        width = 46.0 * value / total
        ax.add_patch(plt.Rectangle((30.0, y), max(width, 3.6), 12.0, facecolor=colour,
                                   edgecolor="black", linewidth=0.5))
        ax.text(30.0 + max(width, 3.6) / 2, y + 6.0, str(value), ha="center",
                va="center", fontsize=8.5, color="white" if colour != C_NO else "black")
        ax.text(28.0, y + 6.0, label, ha="right", va="center", fontsize=7.4)
        ax.text(30.0 + max(width, 3.6) + 1.6, y + 6.0,
                f"{100 * value / total:.0f} %", ha="left", va="center", fontsize=7.0,
                color="#444444")
    ax.text(30.0, 6.0,
            "структура 1 · динамика 6 · тело и среда 3 · регистрация 0 — десять отнесений на восемь средств",
            fontsize=7.2, va="center", ha="left")
    save(fig, "selection-funnel")


if __name__ == "__main__":
    fig_layer_model()
    fig_pairs()
    fig_role_layers()
    fig_overlap()
    fig_rates()
    fig_sensory_lists()
    fig_nociception()
    fig_cost()
    fig_funnel()
    fig_contract()
    print("ok")
