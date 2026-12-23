# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26"]
# ///
"""Ассеты доклада PRES-001 (10 кадров): графики и схемы по данным PUB-001,
PUB-003, корпуса v3 (522 запуска) и обучения training-v3.json.

Источники: PUB-001 extraction.csv, PUB-003 metrics.json, corpus-v3, training-v3.json.
Подписи на русском, внутреннего заголовка у рисунка нет.
"""
from __future__ import annotations

import csv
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
EXTRACTION = (ROOT.parent / "publications" / "documents" / "PUB-001" / "neiro-miet" / "ru"
              / "review" / "extraction.csv")
CORPUS = Path(r"R:/Aspa/.work/corpus-v3")
EPISODES = CORPUS / "episodes.jsonl"
TRAINING = HERE / "training-v3.json"

INK = "#1a1a1a"
BLUE = "#1F4E79"
RED = "#B02A2A"
GREEN = "#2E6B4E"
GRAY = "#4A4A4A"
GRID = "#D9D9D9"
PALE = "#EDF2F7"

plt.rcParams.update({
    "font.family": ["Arial", "DejaVu Sans"],
    "font.size": 10,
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
M = json.loads(METRICS.read_text("utf-8"))
TRAIN = json.loads(TRAINING.read_text("utf-8"))
ROWS = [json.loads(line) for line in EPISODES.read_text("utf-8").splitlines() if line.strip()]
STORE = np.load(CORPUS / "waveforms.npz", allow_pickle=False)
WAVE_IDS = {str(name): position for position, name in enumerate(STORE["episode_id"])}
WAVE_TIME = np.asarray(STORE["time_ms"], dtype=float)
WAVE_TOTAL = np.asarray(STORE["total"], dtype=float)
ECH = np.load(CORPUS / "echelons.npz", allow_pickle=False)
ECH_IDS = {str(name): position for position, name in enumerate(ECH["episode_id"])}
ECH_TICKS = np.asarray(ECH["ticks"], dtype=float)
MAIN = [row for row in ROWS
        if row["graph_kind"] == "registered" and row["loop_mode"] == "closed_full_sensorium"]
ABDOMEN = [row for row in MAIN if row["block"] == "abdomen"]
MANIFEST: list[dict] = []

CURRENTS = (0, 1200, 2000, 2400, 2800, 3200, 3600, 4800, 7200, 9600)
MICRO = {0: "0", 1200: "1,2", 2000: "2,0", 2400: "2,4", 2800: "2,8", 3200: "3,2",
         3600: "3,6", 4800: "4,8", 7200: "7,2", 9600: "9,6"}
POSTURES = (("freeze", "Покой (зазор +0 мкм)", BLUE),
            ("walk", "Ходьба (зазор +60 мкм)", RED),
            ("groom", "Чистка лапами (зазор +110 мкм)", GREEN))


def dec(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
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
    MANIFEST.append({
        "asset": f"document/assets/generated/{name}.png",
        "generated_by": "scripts/build_assets.py",
        "sources": sources,
        "note": note,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    })
    print("ok", name)


def clean(ax, grid: str = "x", size: int = 9) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if grid:
        ax.grid(axis=grid, color=GRID, linewidth=0.7, zorder=0)
        ax.set_axisbelow(True)
    ax.tick_params(length=3.5, labelsize=size)


def fibres(row) -> float:
    return float(row["channel"]["evoked"]["recruited_fibres"])


def current(row) -> float:
    return abs(float(row["stimulus"]["applied_current_na"]))


def panel_letter(ax, letter: str) -> None:
    ax.text(-0.02, 1.04, letter, transform=ax.transAxes, fontsize=12,
            fontweight="bold", va="bottom", ha="left")


def publication_access_breakdown() -> list[tuple[str, int, int, int]]:
    """Распределение 130 публикаций по типу исследования и статусу доступа к данным."""
    def cell(row: dict, column: str) -> str:
        return (row.get(column) or "").strip()

    def access_bucket(row: dict) -> str:
        value = cell(row, "data_access").lower()
        if not value or value == "nr" or value == "closed":
            return "closed"
        if value.startswith("open") or value == "article" or "publicly download" in value:
            return "open"
        return "request"

    model_roles = {"diagnostic_or_prognostic_model", "stimulus_recognition",
                   "scs_prediction_or_longitudinal"}
    groups = [
        ("Модели оценки боли", lambda r: r["synthesis_role"] in model_roles),
        ("Описания наборов данных", lambda r: r["synthesis_role"] == "dataset_descriptor"),
        ("Управление SCS и ECAP", lambda r: r["synthesis_role"] == "scs_technical_control"),
        ("Клиническая проверка шкал", lambda r: r["synthesis_role"] == "descriptive_validation"),
    ]
    with open(EXTRACTION, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result: list[tuple[str, int, int, int]] = []
    for label, pred in groups:
        sub = [r for r in rows if pred(r)]
        n_open = sum(1 for r in sub if access_bucket(r) == "open")
        n_req = sum(1 for r in sub if access_bucket(r) == "request")
        n_closed = sum(1 for r in sub if access_bucket(r) == "closed")
        result.append((label, n_open, n_req, n_closed))
    return result


def model_review_stats() -> tuple[list[tuple[str, int]], list[tuple[str, int]], int]:
    """Распределение 98 модельных работ по типу сигнала и показателям проверки."""
    roles = {"diagnostic_or_prognostic_model", "stimulus_recognition",
             "scs_prediction_or_longitudinal"}
    with open(EXTRACTION, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    models = [row for row in rows if row["synthesis_role"] in roles]
    total = len(models)

    def hits(value: str) -> list[str]:
        text = (value or "").lower()
        found: list[str] = []
        if "eeg" in text:
            found.append("eeg")
        if any(k in text for k in ("fmri", "fnirs", "meg", "lfp", "mri", "brain")):
            found.append("neuro")
        if "ecap" in text:
            found.append("ecap")
        if any(k in text for k in ("face", "video", "audio", "speech", "image", "rgb")):
            found.append("video")
        if any(k in text for k in ("eda", "ecg", "ppg", "emg", "imu", "movement",
                                   "physiolog", "autonomic", "heart", "respir", "temp",
                                   "wrist", "wearable", "biopotential")):
            found.append("periph")
        return found

    counts = {"periph": 0, "video": 0, "multi": 0, "eeg": 0,
              "neuro": 0, "other": 0, "ecap": 0}
    for row in models:
        matched = hits(row.get("modality", ""))
        if len(matched) > 1:
            counts["multi"] += 1
        elif len(matched) == 1:
            counts[matched[0]] += 1
        else:
            counts["other"] += 1

    modalities = [
        ("Периферические датчики", counts["periph"]),
        ("Видео, мимика, аудио", counts["video"]),
        ("Мультимодальные\n(видео + датчики и др.)", counts["multi"]),
        ("Электроэнцефалография", counts["eeg"]),
        ("Нейровизуализация", counts["neuro"]),
        ("Прочие / не указано", counts["other"]),
        ("Вызванный потенциал\nспинального электрода (ECAP)", counts["ecap"]),
    ]
    n_clin = sum(1 for r in models if (r.get("clinical_sample", "") or "").strip().lower() == "yes")
    n_subj = sum(1 for r in models
                 if (r.get("n_unique_subjects", "") or "").strip().upper() not in ("", "NR", "NA"))
    n_pers = sum(1 for r in models
                 if (r.get("person_level_validation", "") or "").strip().lower() == "yes")
    n_ext = sum(1 for r in models
                if (r.get("external_validation", "") or "").strip().lower() == "yes")
    quality = [
        ("Клиническая выборка\n(пациенты)", n_clin),
        ("Указано число\nучастников", n_subj),
        ("Межсубъектная проверка\n(новые пациенты)", n_pers),
        ("Внешняя проверка\n(независимая выборка)", n_ext),
    ]
    return modalities, quality, total


# ------------------------------------------------ кадр 3: структура 130 публикаций и доступ
def fig_data_criteria() -> None:
    """Структура 130 включённых публикаций по типу исследования и статусу доступа."""
    items = publication_access_breakdown()
    y = np.arange(len(items))[::-1].astype(float)
    fig, ax = plt.subplots(figsize=(9.6, 2.95))
    c_open = GREEN
    c_req = "#5B8DB8"
    c_closed = "#C4CDD5"
    labels = [it[0] for it in items]
    opens = np.array([it[1] for it in items], dtype=float)
    reqs = np.array([it[2] for it in items], dtype=float)
    closed = np.array([it[3] for it in items], dtype=float)
    totals = opens + reqs + closed
    ax.barh(y, opens, height=0.58, color=c_open, label="Открытый доступ", zorder=3)
    ax.barh(y, reqs, left=opens, height=0.58, color=c_req,
            label="По запросу / ограниченный", zorder=3)
    ax.barh(y, closed, left=opens + reqs, height=0.58, color=c_closed,
            label="Закрытые или не указано", zorder=3)
    for yy, tot, op, rq in zip(y, totals, opens, reqs, strict=True):
        tot_i, op_i, rq_i = int(tot), int(op), int(rq)
        is_scs = tot_i == 13
        if is_scs:
            note = f"{tot_i} (из них 12 с ECAP; открытых: 0)"
            color = RED
            weight = "bold"
        elif op_i > 0:
            note = f"{tot_i} (открытых: {op_i}, по запросу: {rq_i})"
            color = INK
            weight = "normal"
        else:
            note = f"{tot_i} (открытых: 0)"
            color = GRAY
            weight = "normal"
        ax.text(tot + 1.8, yy, note, va="center", ha="left",
                fontsize=10.2, color=color, fontweight=weight)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=10.4)
    ax.set_xlim(0, 146)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("Число публикаций (из 130)", fontsize=10.4, labelpad=3)
    ax.set_ylabel("Тип публикации", fontsize=10.4, labelpad=8)
    ax.tick_params(axis="y", length=0)
    clean(ax, "x", 9.6)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, 1.22), ncol=3,
              frameon=False, fontsize=9.8, handlelength=1.4, columnspacing=1.4)
    save(fig, "s03-data-criteria",
         ["PUB-001 extraction.csv: 130 включённых публикаций по типу и статусу доступа"],
         "Стековая горизонтальная диаграмма: 130 публикаций по 4 типам исследований "
         "(98 моделей, 15 описаний наборов, 13 технических SCS/ECAP, 4 описательной "
         "валидации) с разбивкой по доступу к данным (9 + 4 + 0 + 0 = 13 открытых)")


# ------------------------------------------------ кадр 4: 98 моделей — сводная диаграмма
def fig_models_modalities() -> None:
    """Сводная диаграмма 98 модельных работ: тип сигнала и уровень проверки."""
    items, quality, total = model_review_stats()
    labels = [name for name, _ in items]
    values = [value for _, value in items]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 4.95),
                                   gridspec_kw={"width_ratios": [1.15, 1.0], "wspace": 0.56})
    y = np.arange(len(values))[::-1].astype(float)  # сверху вниз: крупнейшие сверху, ECAP внизу
    colors = [BLUE, BLUE, "#3D6D9B", BLUE, BLUE, GRAY, RED]
    for yy, value, color in zip(y, values, colors, strict=True):
        share = value / total * 100
        if value:
            ax1.barh(yy, share, height=0.60, color=color, alpha=0.88, zorder=3)
            text = f"{dec(share)} % ({value}/{total})"
        else:
            ax1.plot([0.0], [yy], marker="|", markersize=13, markeredgewidth=2.2,
                     color=RED, zorder=4)
            text = f"0,0 % (0/{total})"
        ax1.text(share + 1.1 if value else 1.8, yy, text, va="center", ha="left",
                 fontsize=10.0, color=RED if color == RED else INK,
                 fontweight="bold" if color == RED else "normal")
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=9.8, linespacing=0.95)
    ax1.set_xlim(0, 56)
    ax1.set_xticks([0, 10, 20, 30, 40, 50])
    ax1.set_xlabel("Доля модельных работ, %", fontsize=10.2, labelpad=4)
    ax1.tick_params(axis="y", length=0)
    clean(ax1, "x", 9.5)
    panel_letter(ax1, "А")

    qy = np.arange(len(quality))[::-1].astype(float)  # сверху вниз по убыванию
    for yy, (_name, k) in zip(qy, quality, strict=True):
        share = k / total * 100
        ax2.barh(yy, share, height=0.54, color=BLUE, alpha=0.88, zorder=3)
        ax2.text(share + 2.0, yy, f"{dec(share)} % ({k}/{total})", va="center", ha="left",
                 fontsize=10.0, color=INK)
    ax2.set_yticks(qy)
    ax2.set_yticklabels([name for name, _ in quality], fontsize=9.8, linespacing=0.98)
    ax2.tick_params(axis="y", length=0)
    ax2.set_xlim(0, 112)
    ax2.set_xticks([0, 25, 50, 75, 100])
    ax2.set_xlabel("Доля модельных работ, %", fontsize=10.2, labelpad=4)
    clean(ax2, "x", 9.5)
    panel_letter(ax2, "Б")

    save(fig, "s04-models-modalities",
         ["PUB-001 extraction.csv: 98 моделей оценки боли (synthesis_role)"],
         "А: распределение 98 моделей оценки боли по типу входного сигнала (с выделением "
         "мультимодальных): периферические датчики 32, видео 24, мультимодальные 24, "
         "ЭЭГ 9, нейровизуализация 5, прочие 4, ECAP 0. "
         "Б: клиническая выборка 59/98, указано число участников 47/98, "
         "межсубъектная проверка 30/98, внешняя проверка 11/98")


# ------------------------------------------------ кадр 5: покрытие уровней
def fig_tools_bars() -> None:
    layers = M["tools"]["layers"]
    names = ["L1. Тело и биомеханика", "L2. Коннектомная нейродинамика",
             "L3. Протокол стимула и задача", "L4. Потенциал на электродах"]
    y = np.arange(4)[::-1].astype(float)
    fig, ax = plt.subplots(figsize=(9.0, 1.65))
    for yy, key in zip(y, ("L1", "L2", "L3", "L4"), strict=True):
        layer = layers[key]
        left = 0.0
        for part, color in (("yes", "#2B5B84"), ("partial", "#9BBAD3"), ("no", "#ECEFF2")):
            value = layer[part]
            ax.barh(yy, value, left=left, height=0.48, color=color, edgecolor="white",
                    linewidth=0.8, zorder=3)
            if value:
                ax.text(left + value / 2, yy, str(value), ha="center", va="center",
                        fontsize=8.6, color="white" if part != "no" else GRAY)
            left += value
        share = round(layer["yes"] / 32 * 100)
        ax.text(33.0, yy, f"{share} %", ha="left", va="center", fontsize=8.8,
                color=RED if share == 0 else BLUE, fontweight="bold")
    ax.text(33.0, 3.62, "полная\nреализация", ha="left", va="bottom", fontsize=8.0,
            color=GRAY, linespacing=0.95)
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=8.8)
    ax.set_xlim(0, 39)
    ax.set_xticks([0, 8, 16, 24, 32])
    ax.set_xlabel("Число программных средств из 32", fontsize=8.6, labelpad=2)
    ax.tick_params(axis="y", length=0)
    clean(ax, "x", 8.2)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for c in
                       ("#2B5B84", "#9BBAD3", "#ECEFF2")],
              labels=["полная реализация", "частичная реализация", "отсутствует"],
              frameon=False, fontsize=8.2, ncol=3, loc="lower left",
              bbox_to_anchor=(0.0, 1.0), borderaxespad=0.2, handlelength=1.2)
    save(fig, "s05-tools-bars", ["PUB-003 metrics.json: tools.layers"],
         "Покрытие четырёх уровней описания 32 открытыми средствами: полная, частичная "
         "реализация и отсутствие; L1 5/9/18, L2 16/4/12, L3 4/2/26, L4 0/1/31; "
         "справа доля полной реализации 16/50/12/0 %")


# ------------------------------------------------ кадр 6: анатомия двойника
def fig_anatomy() -> None:
    raw = plt.imread(OUT / "twin-body.png")
    h, w = raw.shape[:2]
    fig, ax = plt.subplots(figsize=(4.8, 4.8 * h / w))
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    ax.imshow(raw)
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ax.spines.values():
        side.set_visible(False)
    save(fig, "s06-anatomy", ["document/assets/generated/twin-body.png"],
         "Рендер цифрового двойника самца Drosophila maleCNS с коннектомом ЦНС, "
         "стимулирующими контактами STIM+/STIM− и регистрирующей парой E1/REF")


# ------------------------------------------------ кадр 6: схема замкнутого контура
def fig_closed_loop_schema() -> None:
    from matplotlib.patches import FancyArrowPatch, Rectangle

    fig, ax = plt.subplots(figsize=(5.6, 3.35))
    ax.set_xlim(0.0, 10.0)
    ax.set_ylim(0.0, 5.95)
    ax.axis("off")

    BLK = "#000000"

    def box(x, y, w, h, title, *, title_size=10.6, lw=1.35):
        rect = Rectangle(
            (x, y), w, h, facecolor="white", edgecolor=BLK, linewidth=lw, zorder=3,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontsize=title_size, fontweight="bold", color=BLK,
                linespacing=1.18, zorder=4)

    def ortho_arrow(pts, *, lw=1.3, ls="-"):
        # Строго ортогональная ломаная из чёрных отрезков со стрелкой на последнем сегменте.
        if len(pts) > 2:
            xs = [p[0] for p in pts[:-1]]
            ys = [p[1] for p in pts[:-1]]
            ax.plot(xs, ys, color=BLK, linewidth=lw, linestyle=ls,
                    solid_joinstyle="miter", zorder=4)
        arr = FancyArrowPatch(
            pts[-2], pts[-1], arrowstyle="-|>,head_length=6.0,head_width=3.3",
            color=BLK, linewidth=lw, linestyle=ls, mutation_scale=1.0, zorder=4,
        )
        ax.add_patch(arr)

    # Верхний ряд — прямой тракт: стимуляция -> коннектом ЦНС -> тело MuJoCo -> реакция тела
    box(0.08, 3.85, 2.35, 1.80, "Стимуляция", title_size=10.3)
    box(2.87, 3.85, 2.25, 1.80, "Коннектом\nЦНС", title_size=10.4)
    box(5.56, 3.85, 2.05, 1.80, "Тело\nMuJoCo", title_size=10.4)
    box(8.05, 3.85, 1.87, 1.80, "Реакция\nтела", title_size=10.3)

    ortho_arrow([(2.43, 4.75), (2.87, 4.75)])
    ortho_arrow([(5.12, 4.75), (5.56, 4.75)])
    ortho_arrow([(7.61, 4.75), (8.05, 4.75)])

    # Нижний ряд — ветка дифференциальной записи (слева) и сенсорная обратная связь (справа)
    box(0.08, 0.35, 4.05, 1.85, "Канал записи\nE1 − REF", title_size=10.6)
    box(4.60, 0.35, 5.32, 1.85, "Сенсорная\nобратная связь", title_size=10.8)

    # Ортогональный отвод от ЦНС к каналу записи E1 - REF
    ortho_arrow([(3.45, 3.85), (3.45, 2.20)])
    ax.text(3.25, 3.03, "вовлечённые\nволокна", ha="right", va="center",
            fontsize=8.6, color=BLK, linespacing=1.10)

    # Ортогональный контур обратной связи: тело -> сенсорные каналы -> ЦНС
    ortho_arrow([(6.58, 3.85), (6.58, 2.20)])
    ax.text(6.76, 3.03, "движение\nтела", ha="left", va="center",
            fontsize=8.6, color=BLK, linespacing=1.10)
    ortho_arrow([(4.85, 2.20), (4.85, 3.85)])
    ax.text(5.03, 3.03, "обратный\nприток", ha="left", va="center",
            fontsize=8.6, color=BLK, linespacing=1.10)

    save(fig, "s06-closed-loop-schema",
         ["Архитектура цифрового двойника corpus-v3"],
         "Строгая чёрно-белая блок-схема замкнутого сенсорно-моторного контура "
         "цифрового двойника с крупными названиями блоков без мелких подписей")

# ------------------------------------------------ кадр 7: модельный вызванный сигнал
def fig_evoked_signal() -> None:
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(9.2, 2.75),
                                        gridspec_kw={"width_ratios": [1.35, 1.0, 1.0]})
    curves = ((1200, "#86B6D9"), (2400, GREEN), (3600, BLUE), (4800, RED))
    bg_plotted = False
    for cur, color in curves:
        row = next(row for row in ABDOMEN if row["site_name"] == "abdomen_mid_left"
                   and row["behaviour"] == "freeze" and row["seed"] == 1
                   and current(row) == cur)
        signal = WAVE_TOTAL[WAVE_IDS[row["episode"]]]
        if not bg_plotted:
            pre = (WAVE_TIME >= 24.7) & (WAVE_TIME <= 25.0)
            ax1.plot(WAVE_TIME[pre] - 25.0, signal[pre], color=GRAY, linewidth=1.1,
                     zorder=3)
            bg_plotted = True
        inside = (WAVE_TIME >= 25.3) & (WAVE_TIME <= 28.0)
        ax1.plot(WAVE_TIME[inside] - 25.0, signal[inside], color=color, linewidth=1.25,
                 label=f"{dec(cur / 1000.0, 1)} мкА", zorder=4)
    # Разделение зоны 0–0,30 мс на импульс (0–0,12 мс) и паузу регистрации (0,12–0,30 мс).
    ax1.axvspan(0.0, 0.12, color=BLUE, alpha=0.34, zorder=1)
    ax1.axvspan(0.12, 0.30, color="#DCE2E8", alpha=0.92, zorder=1)
    ax1.axvline(0.0, color=INK, linewidth=0.8, linestyle="--", zorder=2)
    ax1.text(-0.18, 20, "фон", ha="center", va="bottom", fontsize=6.8, color=GRAY)
    ax1.annotate("Импульс (0,12 мс)\n+ пауза (0,18 мс)", xy=(0.16, 118), xytext=(0.48, 154),
                 ha="left", va="top", fontsize=7.3, color=GRAY, linespacing=1.05,
                 arrowprops={"arrowstyle": "->", "color": GRAY, "linewidth": 0.75,
                             "connectionstyle": "arc3,rad=0.10"})
    ax1.set_xlim(-0.34, 3.0)
    ax1.set_ylim(-165, 165)
    ax1.set_yticks([-150, -100, -50, 0, 50, 100, 150])
    ax1.set_xticks([0, 1, 2, 3])
    ax1.set_xlabel("Время после подачи импульса, мс", fontsize=8.4, labelpad=3)
    ax1.set_ylabel("Разность потенциалов (E1 − REF), мкВ", fontsize=8.4, labelpad=3)
    ax1.legend(frameon=False, fontsize=7.8, loc="lower right", handlelength=1.0,
               borderaxespad=0.2, labelspacing=0.22, title="ток", title_fontsize=7.8)
    clean(ax1, "y", 8.0)
    panel_letter(ax1, "А")

    band = (0, 1200, 2000, 2400, 2800, 3200, 3600)
    for pose, _, color in POSTURES:
        med = []
        for cur in band:
            values = [float(row["channel"]["evoked"]["recorded_ptp_uv"]) for row in ABDOMEN
                      if row["behaviour"] == pose and current(row) == cur]
            med.append(float(np.median(values)) if values else np.nan)
        ax2.plot(np.asarray(band) / 1000.0, med, marker="o", markersize=3.4, linewidth=1.35,
                 color=color, label={
                     "freeze": "Покой (+0 мкм)",
                     "walk": "Ходьба (+60 мкм)",
                     "groom": "Чистка лапами (+110 мкм)"}[pose])
    ax2.axvspan(2.0, 3.6, color=PALE, zorder=0)
    ax2.text(2.8, 126, "2,0–3,6 мкА", ha="center", va="bottom", fontsize=7.8, color=GRAY)
    ax2.set_xlim(-0.1, 3.85)
    ax2.set_ylim(0, 138)
    ax2.set_yticks([0, 30, 60, 90, 120])
    ax2.set_xticks([0, 1.2, 2.4, 3.6])
    ax2.set_xticklabels(["0", "1,2", "2,4", "3,6"])
    ax2.set_xlabel("Ток стимуляции, мкА", fontsize=8.4, labelpad=3)
    ax2.set_ylabel("Медианный размах ответа, мкВ", fontsize=8.4, labelpad=3)
    ax2.legend(frameon=False, fontsize=6.9, loc="upper left", handlelength=0.95,
               bbox_to_anchor=(-0.01, 0.91), borderaxespad=0.15, labelspacing=0.22)
    clean(ax2, "y", 8.0)
    panel_letter(ax2, "Б")

    f = np.asarray([fibres(row) for row in ABDOMEN])
    a = np.asarray([float(row["channel"]["evoked"]["recorded_ptp_uv"]) for row in ABDOMEN])
    pose_color = {"freeze": BLUE, "walk": RED, "groom": GREEN}
    for pose in ("freeze", "walk", "groom"):
        mask = np.asarray([row["behaviour"] == pose for row in ABDOMEN])
        ax3.plot(f[mask], a[mask], marker=".", markersize=2.4, linestyle="none",
                 color=pose_color[pose], alpha=0.55, zorder=3)
    # Квадратичная аппроксимация через ноль: a = b1 f + b2 f^2, все 360 наблюдений.
    design = np.column_stack([f, f * f])
    beta = np.linalg.lstsq(design, a, rcond=None)[0]
    pred = design @ beta
    r2 = 1.0 - float(((a - pred) ** 2).sum() / ((a - a.mean()) ** 2).sum())
    grid = np.linspace(0.0, 11000.0, 400)
    ax3.plot(grid, beta[0] * grid + beta[1] * grid ** 2, color=INK, linewidth=1.6, zorder=5)
    ax3.set_xlim(0, 11500)
    ax3.set_ylim(0, 1200)
    ax3.set_xticks([0, 4000, 8000])
    ax3.set_xticklabels(["0", "4 000", "8 000"])
    ax3.set_yticks([0, 400, 800, 1200])
    ax3.set_xlabel("Число вовлечённых нервных волокон", fontsize=8.4, labelpad=3)
    ax3.set_ylabel("Размах вызванного ответа, мкВ", fontsize=8.4, labelpad=3)
    r2_txt = dec(r2, 2).replace(",", "{,}")
    eq_txt = f"$y = b_1 N + b_2 N^2$\n$R^2 = {r2_txt}$"
    ax3.text(0.04, 0.97, eq_txt, transform=ax3.transAxes, fontsize=8.2,
             color=INK, va="top", ha="left", linespacing=1.22)
    clean(ax3, "y", 8.0)
    panel_letter(ax3, "В")

    fig.subplots_adjust(wspace=0.44)
    save(fig, "s07-evoked-signal", [str(EPISODES), str(CORPUS / "waveforms.npz")],
         "А: форма модельного вызванного ответа при 1,2; 2,4; 3,6; 4,8 мкА (средняя левая "
         "область, покой), ось времени от −0,3 до 3,0 мс (фон до t = 0, импульс 0–0,12 мс "
         "и пауза регистрации 0,12–0,30 мс); Б: медианный размах ответа от тока по трём "
         "положениям тела; В: размах против числа вовлечённых волокон (recruited_fibres), "
         "квадратичная аппроксимация через ноль, R² = 0,92, b1 = 0,0433 мкВ/волокно, "
         "b2 = 5,01e-6 мкВ/волокно²")


# ------------------------------------------------ кадр 8: контрольные режимы набора
def fig_dataset_controls() -> None:
    # Единый сопоставимый срез: ходьба, 6 областей брюшка, 1-й запуск, n = 6 на точку.
    slice_rows = [row for row in ROWS if row["behaviour"] == "walk" and row["seed"] == 1
                  and row["block"] == "abdomen"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 2.22),
                                   gridspec_kw={"width_ratios": [1.2, 1.0]})
    window = (ECH_TICKS >= 22) & (ECH_TICKS <= 45)
    t = ECH_TICKS[window] - 25.0
    full_walk = [row for row in slice_rows if row["graph_kind"] == "registered"
                 and row["loop_mode"] == "closed_full_sensorium" and current(row) == 3600]
    rewired_walk = [row for row in slice_rows if row["graph_kind"] == "degree_rewired"
                    and current(row) == 3600]
    series = [("echelon_vnc_intrinsic", full_walk, BLUE, "-", "брюшная цепочка"),
              ("echelon_ascending", full_walk, RED, "-", "восходящий тракт"),
              ("echelon_vnc_intrinsic", rewired_walk, BLUE, (0, (4, 2)),
               "брюшная цепочка, перестроенный граф"),
              ("echelon_ascending", rewired_walk, RED, (0, (4, 2)),
               "восходящий тракт, перестроенный граф")]
    for key, sel, color, style, label in series:
        arr = np.array([ECH[key][ECH_IDS[row["episode"]]] for row in sel])
        med = np.median(arr, axis=0)[window]
        ax1.plot(t, med, color=color, linestyle=style, linewidth=1.3, label=label,
                 zorder=3 if style == "-" else 4)
    ax1.axvline(0.0, color=GRAY, linewidth=0.8, linestyle=(0, (3, 2)), zorder=1)
    ax1.set_xlim(-3, 20)
    ax1.set_xticks([-3, 0, 5, 10, 15, 20])
    ax1.set_ylim(-2.5, 58)
    ax1.set_yticks([0, 10, 20, 30, 40, 50])
    ax1.set_xlabel("Время после подачи импульса, мс", fontsize=8.4, labelpad=3)
    ax1.set_ylabel("Спайков за 1 мс, медиана", fontsize=8.4, labelpad=3)
    ax1.legend(frameon=False, fontsize=7.6, loc="upper right", handlelength=1.6,
               borderaxespad=0.2, labelspacing=0.22)
    clean(ax1, "y", 8.0)
    panel_letter(ax1, "А")

    def mode_slice(loop_mode: str, graph: str = "registered") -> list[dict]:
        return [row for row in slice_rows if row["loop_mode"] == loop_mode
                and row["graph_kind"] == graph]

    modes = [("Основной контур", mode_slice("closed_full_sensorium"), BLUE, "o"),
             ("Только проприоцепция", mode_slice("closed_proprio_only"), GREEN, "s"),
             ("Без обратной связи", mode_slice("open_deaf_control"), GRAY, "^")]
    for name, sel, color, marker in modes:
        xs, meds = [], []
        for cur in CURRENTS:
            values = [row["network"]["spike_count"] for row in sel if current(row) == cur]
            if not values:
                continue
            xs.append(cur / 1000.0)
            meds.append(float(np.median(values)))
        ax2.plot(xs, meds, marker=marker, markersize=3.0, linewidth=1.25, color=color,
                 label=name)
    rewired = mode_slice("closed_full_sensorium", "degree_rewired")
    rxs, rmed = [], []
    for cur in (2400, 3600, 7200):
        values = [row["network"]["spike_count"] for row in rewired if current(row) == cur]
        if values:
            rxs.append(cur / 1000.0)
            rmed.append(float(np.median(values)))
    ax2.plot(rxs, rmed, linestyle="none", marker="D", markersize=4.0,
             markerfacecolor="white", markeredgecolor=RED, markeredgewidth=1.1,
             label="Перестроенный граф", zorder=5)
    ax2.set_xlim(-0.28, 9.95)
    ax2.set_ylim(-450, 16000)
    ax2.set_xticks([0, 2.4, 4.8, 7.2, 9.6])
    ax2.set_xticklabels(["0", "2,4", "4,8", "7,2", "9,6"])
    ax2.set_yticks([0, 5000, 10000, 15000])
    ax2.set_yticklabels(["0", "5 000", "10 000", "15 000"])
    ax2.set_xlabel("Ток стимуляции, мкА", fontsize=8.4, labelpad=3)
    ax2.set_ylabel("Спайков сети за 140 мс, медиана", fontsize=8.4, labelpad=3)
    ax2.legend(frameon=False, fontsize=7.8, loc="upper left", handlelength=1.4,
               borderaxespad=0.2, labelspacing=0.22)
    clean(ax2, "y", 8.0)
    panel_letter(ax2, "Б")

    fig.subplots_adjust(wspace=0.40)
    save(fig, "s08-dataset-controls", [str(EPISODES), str(CORPUS / "echelons.npz")],
         "Единый срез: ходьба, 6 областей брюшка, 1-й запуск, n = 6 на точку. "
         "А: активность брюшной цепочки и восходящего тракта при 3,6 мкА, время от −3 до "
         "+20 мс после импульса; сплошные кривые — исходный коннектом, пунктир — "
         "перестроенный граф; Б: медиана числа спайков сети за 140 мс от тока для "
         "основного контура, проприоцепции, без обратной связи и перестроенного графа")


# ------------------------------------------------ кадр 9: пилотная оценка алгоритма
FOLD_NAMES = {"abdomen_anterior_left": "брюшко: передн. лев.",
              "abdomen_anterior_right": "брюшко: передн. прав.",
              "abdomen_mid_left": "брюшко: средн. лев.",
              "abdomen_mid_right": "брюшко: средн. прав.",
              "abdomen_posterior_left": "брюшко: задн. лев.",
              "abdomen_posterior_right": "брюшко: задн. прав.",
              "cervical_giant": "шейный коннектив"}


def roc_curve_numpy(labels, probs):
    y = np.asarray(labels, dtype=int)
    p = np.asarray(probs, dtype=float)
    order = np.argsort(-p, kind="mergesort")
    y_sorted = y[order]
    p_sorted = p[order]
    distinct = np.where(np.diff(p_sorted))[0]
    idx = np.r_[distinct, y_sorted.size - 1]
    tps = np.cumsum(y_sorted)[idx]
    fps = (1 + idx) - tps
    tps = np.r_[0, tps]
    fps = np.r_[0, fps]
    tpr = tps / tps[-1]
    fpr = fps / fps[-1]
    auc = float(np.trapezoid(tpr, fpr))
    return fpr, tpr, auc


def continuous_oof_scores() -> dict[str, np.ndarray]:
    """Непрерывные оценки трех методов на отложенных областях (OOF).

    Для пороговых правил: score − порог, выбранный на обучающих фолдах
    (current_rule: |I| − cut_ua; ptp_rule: размах окна − cut_uv).
    Для CNN: вероятность класса 1 (как в training-v3.json).
    """
    oof = TRAIN["site_folds"]["oof"]
    if "score" in oof["current_rule"] and "score" in oof["ptp_rule"]:
        return {
            "current_rule": np.asarray(oof["current_rule"]["score"], dtype=float),
            "ptp_rule": np.asarray(oof["ptp_rule"]["score"], dtype=float),
            "ecap_waveform_cnn": np.asarray(oof["ecap_waveform_cnn"]["prob"], dtype=float),
        }
    folds = TRAIN["site_folds"]["folds"]
    n = len(oof["ecap_waveform_cnn"]["label"])
    cut_current = np.zeros(n)
    cut_ptp = np.zeros(n)
    for fold in folds:
        held = fold["held_out"]
        mask = np.asarray([row["site_name"] == held for row in MAIN])
        cut_current[mask] = float(fold["current_rule"]["cut_ua"])
        cut_ptp[mask] = float(fold["ptp_rule"]["cut_uv"])
    current_ua = np.asarray([current(row) / 1000.0 for row in MAIN])
    ptp_uv = continuous_ptp_uv()
    return {"current_rule": current_ua - cut_current,
            "ptp_rule": ptp_uv - cut_ptp,
            "ecap_waveform_cnn": np.asarray(oof["ecap_waveform_cnn"]["prob"], dtype=float)}


def continuous_ptp_uv() -> np.ndarray:
    """Размах наблюдаемого окна 0,30–12,0 мс после стимула для 384 основных запусков.

    Повторяет window_scalars()[0] из train_closed_twin.py: окно 234 отсчета
    (шаг 0,05 мс), первые 0,30 мс после начала стимула исключены.
    """
    offs = np.arange(0.0, 12.0 - 0.30, 0.05)
    ptp = np.zeros(len(MAIN))
    for i, row in enumerate(MAIN):
        total = WAVE_TOTAL[WAVE_IDS[row["episode"]]]
        onset = float(row["stimulus"]["onset_ms"])
        pos = np.rint((onset + 0.30 + offs) / 0.05).astype(int)
        pos = pos[(pos >= 0) & (pos < len(total))]
        ptp[i] = float(np.ptp(total[pos])) if len(pos) else 0.0
    return ptp


def fig_pilot_eval() -> None:
    folds = TRAIN["site_folds"]["folds"]
    names = [fold["held_out"] for fold in folds]
    rule = np.asarray([fold["current_rule"]["accuracy"] for fold in folds]) * 100
    ptp = np.asarray([fold["ptp_rule"]["accuracy"] for fold in folds]) * 100
    wave = np.asarray([fold["ecap_waveform_cnn"]["accuracy"] for fold in folds]) * 100
    order = np.argsort(rule)
    y = np.arange(len(folds))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 2.75),
                                   gridspec_kw={"width_ratios": [1.5, 1.2]})
    for yy, k in zip(y, order, strict=True):
        a, m, b = float(rule[k]), float(ptp[k]), float(wave[k])
        ax1.plot([a, max(m, b)], [yy, yy], color=GRID, linewidth=2.2, zorder=1,
                 solid_capstyle="round")
        ax1.plot(a, yy, "o", markerfacecolor="white", markeredgecolor=GRAY,
                 markersize=5.2, markeredgewidth=1.1, zorder=3)
        split = 0.15 if abs(m - b) < 2.0 else 0.0
        ax1.plot(m, yy + split, "s", markerfacecolor=BLUE, markeredgecolor=BLUE,
                 markersize=5.0, zorder=4)
        ax1.plot(b, yy - split, "o", markerfacecolor=RED, markeredgecolor=RED,
                 markersize=5.8, zorder=5)
        if names[k] == "cervical_giant":
            hi = max(m, b)
            ax1.text(hi + 2.5, yy, f"{dec(a)} → {dec(hi)} %",
                     va="center", fontsize=7.8, color=RED, fontweight="bold")
    ax1.set_yticks(y)
    ax1.set_yticklabels([FOLD_NAMES[names[k]] for k in order], fontsize=7.6)
    ax1.set_ylabel("Отложенная область", fontsize=8.2, labelpad=4)
    ax1.set_ylim(-0.7, len(folds) - 0.3)
    ax1.set_xlim(0, 114)
    ax1.set_xticks([0, 25, 50, 75, 100])
    ax1.set_xlabel("Точность на отложенной области, %", fontsize=8.4, labelpad=3)
    handles = [plt.Line2D([], [], linestyle="none", marker="o", markerfacecolor="white",
                          markeredgecolor=GRAY, markersize=5.2, markeredgewidth=1.1),
               plt.Line2D([], [], linestyle="none", marker="s", markerfacecolor=BLUE,
                          markeredgecolor=BLUE, markersize=5.0),
               plt.Line2D([], [], linestyle="none", marker="o", markerfacecolor=RED,
                          markeredgecolor=RED, markersize=5.8)]
    ax1.legend(handles, ["Порог по силе тока", "Порог по размаху сигнала",
                         "Свёрточная сеть (1D-CNN)"], frameon=True, facecolor="white",
               framealpha=0.94, edgecolor="none",
               fontsize=7.3, loc="upper left", bbox_to_anchor=(0.0, 0.99), ncol=1,
               handlelength=1.1, labelspacing=0.20, borderaxespad=0.15)
    clean(ax1, "x", 7.8)
    ax1.tick_params(axis="y", length=0)
    panel_letter(ax1, "А")

    oof = TRAIN["site_folds"]["oof"]
    continuous = continuous_oof_scores()
    methods = [("current_rule", "Порог по силе тока", GRAY, (0, (1.6, 1.4))),
               ("ptp_rule", "Порог по размаху сигнала", BLUE, "-"),
               ("ecap_waveform_cnn", "Свёрточная сеть (1D-CNN)", RED, "-")]
    for key, label, color, style in methods:
        lab = np.asarray(oof[key]["label"], dtype=int)
        score = continuous[key]
        fpr, tpr, auc = roc_curve_numpy(lab, score)
        ax2.plot(fpr, tpr, color=color, linestyle=style,
                 linewidth=1.7 if key == "ecap_waveform_cnn" else 1.2,
                 label=f"{label}: ROC-AUC {dec(auc, 3)}",
                 zorder=4 if key == "ecap_waveform_cnn" else 3)
    ax2.plot([0, 1], [0, 1], color=GRAY, linewidth=0.8, linestyle=(0, (3, 2)), zorder=1)
    ax2.set_xlim(0, 1)
    ax2.set_ylim(0, 1.01)
    ax2.set_xticks([0, 0.5, 1.0])
    ax2.set_yticks([0, 0.5, 1.0])
    ax2.set_xticklabels(["0", "0,5", "1,0"])
    ax2.set_yticklabels(["0", "0,5", "1,0"])
    ax2.set_xlabel("Доля ложных срабатываний", fontsize=8.4, labelpad=3)
    ax2.set_ylabel("Доля верных обнаружений", fontsize=8.4, labelpad=3)
    ax2.legend(frameon=False, fontsize=7.1, loc="lower right", handlelength=1.35,
               borderaxespad=0.15, labelspacing=0.24)
    clean(ax2, "", 7.8)
    panel_letter(ax2, "Б")

    fig.subplots_adjust(wspace=0.42)
    save(fig, "s09-pilot-eval", [str(TRAINING)],
         "А: точность трёх методов на каждой из семи отложенных областей стимуляции "
         "(перекрёстная проверка по областям): порог по силе тока, порог по размаху "
         "сигнала, регуляризованная 1D-CNN; Б: ROC-кривые по непрерывным отложенным "
         "оценкам (score − порог, выбранный на обучающих фолдах), AUC 0,840 / 0,965 / "
         "0,972")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    keep = ("twin-body", "twin-recording", "twin-route")
    for old in OUT.glob("*.png"):
        if not old.name.startswith(keep):
            old.unlink()
    fig_models_modalities()
    fig_data_criteria()
    fig_anatomy()
    fig_closed_loop_schema()
    fig_evoked_signal()
    fig_dataset_controls()
    fig_pilot_eval()
    (OUT / "manifest.json").write_text(
        json.dumps(MANIFEST, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("assets", len(MANIFEST))
