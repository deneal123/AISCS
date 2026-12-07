# -*- coding: utf-8 -*-
"""Аудит двух корпусов для статьи PUB-003.

Читает два закреплённых артефакта и пересчитывает все числа статьи:
  1) R:/Aspa/materials/publications/documents/PUB-001/.../review/extraction.csv
     — реестр извлечения клинического корпуса (130 записей);
  2) R:/Aspa/simulations/data/registry.json
     — реестр 32 открытых средств моделирования (SIM-NNN).
Классификация средств по слоям выдачи задана таблицей LAYERS (авторское
решение, правило кодирования описано в статье) и проверяется на совпадение
числа кандидатов с реестром.

Пишет manuscript/metrics.json. Ничего не имитирует и не достраивает.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import statistics
from pathlib import Path

ROOT = Path("R:/Aspa")
HERE = Path(__file__).resolve().parent
PUB = HERE.parent
METRICS = PUB / "manuscript" / "metrics.json"

EXTRACTION = ROOT / "materials/publications/documents/PUB-001/neiro-miet/ru/review/extraction.csv"
REGISTRY = ROOT / "simulations/data/registry.json"

# Классификация слоёв: (L1 структура, L2 динамика, L3 тело и среда,
# L4 оператор регистрации). Значение — результат, сохранённый в проверенном
# сценарии: yes — полное, partial — ограниченное, no — отсутствует.
LAYERS = {
    "SIM-001": ("partial", "yes", "yes", "no"),
    "SIM-002": ("no", "yes", "no", "no"),
    "SIM-003": ("no", "yes", "partial", "no"),
    "SIM-004": ("partial", "no", "no", "no"),
    "SIM-005": ("partial", "yes", "no", "no"),
    "SIM-006": ("partial", "yes", "no", "no"),
    "SIM-007": ("yes", "no", "no", "no"),
    "SIM-008": ("partial", "no", "no", "no"),
    "SIM-009": ("partial", "yes", "no", "no"),
    "SIM-010": ("yes", "no", "no", "no"),
    "SIM-011": ("yes", "partial", "no", "no"),
    "SIM-012": ("partial", "no", "no", "no"),
    "SIM-013": ("no", "yes", "no", "no"),
    "SIM-014": ("no", "partial", "no", "no"),
    "SIM-015": ("no", "yes", "yes", "no"),
    "SIM-016": ("partial", "yes", "no", "no"),
    "SIM-017": ("yes", "no", "no", "no"),
    "SIM-018": ("no", "yes", "no", "no"),
    "SIM-019": ("no", "yes", "no", "no"),
    "SIM-020": ("no", "no", "yes", "no"),
    "SIM-021": ("no", "no", "yes", "no"),
    "SIM-022": ("no", "yes", "no", "no"),
    "SIM-023": ("no", "yes", "partial", "no"),
    "SIM-024": ("no", "yes", "no", "no"),
    "SIM-025": ("no", "no", "no", "partial"),
    "SIM-026": ("yes", "no", "no", "no"),
    "SIM-027": ("no", "partial", "no", "no"),
    "SIM-029": ("no", "partial", "no", "no"),
    "SIM-030": ("no", "no", "no", "no"),
    "SIM-031": ("no", "yes", "no", "no"),
    "SIM-032": ("no", "yes", "no", "no"),
    "SIM-033": ("partial", "no", "no", "no"),
}

MODEL_ROLES = {"diagnostic_or_prognostic_model", "stimulus_recognition",
               "scs_prediction_or_longitudinal"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def load_extraction() -> list[dict]:
    with open(EXTRACTION, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def v(row: dict, col: str) -> str:
    return (row.get(col) or "").strip()


def yes(row: dict, col: str) -> bool:
    return v(row, col).lower() == "yes"


def explicit_no(row: dict, col: str) -> bool:
    return v(row, col).lower() in {"no", "na", "n/a"}


def reported_interval(row: dict) -> bool:
    """Разброс оценки сообщён: доверительный интервал приведён или разброс описан."""
    return v(row, "confidence_intervals").lower() in {"reported", "yes"} \
        or yes(row, "uncertainty")


def stim_target(row: dict) -> bool:
    return "stimulus class" in v(row, "target_name").lower()


def fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    n = a + b + c + d

    def p(x: int) -> float:
        return (math.comb(a + b, x) * math.comb(c + d, a + c - x)) / math.comb(n, a + c)

    lo = max(0, a + c - (c + d))
    hi = min(a + b, a + c)
    p0 = p(a)
    total = 0.0
    for x in range(lo, hi + 1):
        px = p(x)
        if px <= p0 + 1e-12:
            total += px
    return min(1.0, total)


def access_class(value: str) -> str:
    s = value.lower()
    if not s or s == "nr":
        return "not_reported"
    if "features open" in s:
        return "partial"
    if s.startswith("open") or s in {"article"} or "publicly download" in s:
        return "open"
    if "request" in s or "eula" in s:
        return "on_request"
    if "closed" in s:
        return "closed"
    if "controlled" in s or "dua" in s:
        return "controlled"
    return "other"


def clinical_block(rows: list[dict]) -> dict:
    models = [r for r in rows if v(r, "synthesis_role") in MODEL_ROLES]
    chain = [len(rows),
             sum(1 for r in rows if not stim_target(r)),
             sum(1 for r in rows if yes(r, "person_level_validation")),
             sum(1 for r in rows if yes(r, "external_validation")),
             sum(1 for r in rows if reported_interval(r))]
    joint = [r for r in rows
             if not stim_target(r)
             and yes(r, "person_level_validation")
             and yes(r, "external_validation")
             and reported_interval(r)]

    # Вложенная цепь: каждое следующее звено считается только среди записей,
    # прошедших предыдущее. Маргинальные числа (chain) отвечают на вопрос
    # «сколько записей выполняют звено», вложенные — «сколько доходит до него».
    keep = list(rows)
    chain_nested = [len(keep)]
    for predicate in (
        lambda r: not stim_target(r),
        lambda r: yes(r, "person_level_validation"),
        lambda r: yes(r, "external_validation"),
        reported_interval,
    ):
        keep = [r for r in keep if predicate(r)]
        chain_nested.append(len(keep))

    def cell(rows_subset, key_a, key_b):
        a = sum(1 for r in rows_subset if yes(r, key_a) and yes(r, key_b))
        b = sum(1 for r in rows_subset if yes(r, key_a) and not yes(r, key_b))
        c = sum(1 for r in rows_subset if not yes(r, key_a) and yes(r, key_b))
        d = len(rows_subset) - a - b - c
        return {"a": a, "b": b, "c": c, "d": d, "p": fisher_two_sided(a, b, c, d)}

    recent = [r for r in models if v(r, "year") in {"2025", "2026"}]
    early = [r for r in models if v(r, "year") not in {"2025", "2026"}]

    def rate(subset, col):
        return {"yes": sum(1 for r in subset if yes(r, col)), "n": len(subset)}

    ecap = [r for r in rows if "ECAP" in v(r, "modality").upper()]
    ns = []
    for r in models:
        try:
            ns.append(int(float(v(r, "n_unique_subjects"))))
        except ValueError:
            pass

    perm = [r for r in rows
            if not stim_target(r)
            and not explicit_no(r, "person_level_validation")
            and not explicit_no(r, "external_validation")
            and (not explicit_no(r, "confidence_intervals")
                 or not explicit_no(r, "uncertainty"))]

    return {
        "records": len(rows),
        "model_studies": len(models),
        "chain": chain,
        "chain_nested": chain_nested,
        "joint_all_four": len(joint),
        "links": {
            "target": {"yes": chain[1], "no": chain[0] - chain[1], "denominator": len(rows)},
            "person": {"yes": chain[2], "no": chain[0] - chain[2], "denominator": len(rows)},
            "external": {"yes": chain[3], "no": chain[0] - chain[3], "denominator": len(rows)},
            "reported_interval": {"yes": chain[4], "no": chain[0] - chain[4],
                                  "denominator": len(rows)},
        },
        "model_rates": {
            "person": rate(models, "person_level_validation"),
            "external": rate(models, "external_validation"),
            "clinical": rate(models, "clinical_sample"),
            "calibration": rate(models, "calibration"),
            "uncertainty": rate(models, "uncertainty"),
            "reported_interval": {"yes": sum(1 for r in models if reported_interval(r)), "n": len(models)},
        },
        "nesting_all": cell(rows, "person_level_validation", "external_validation"),
        "nesting_models": cell(models, "person_level_validation", "external_validation"),
        "era": {
            "recent": {"n": len(recent),
                       "person": sum(1 for r in recent if yes(r, "person_level_validation")),
                       "external": sum(1 for r in recent if yes(r, "external_validation"))},
            "early": {"n": len(early),
                      "person": sum(1 for r in early if yes(r, "person_level_validation")),
                      "external": sum(1 for r in early if yes(r, "external_validation"))},
            "fisher_person": fisher_two_sided(
                sum(1 for r in recent if yes(r, "person_level_validation")),
                len(recent) - sum(1 for r in recent if yes(r, "person_level_validation")),
                sum(1 for r in early if yes(r, "person_level_validation")),
                len(early) - sum(1 for r in early if yes(r, "person_level_validation"))),
            "fisher_external": fisher_two_sided(
                sum(1 for r in recent if yes(r, "external_validation")),
                len(recent) - sum(1 for r in recent if yes(r, "external_validation")),
                sum(1 for r in early if yes(r, "external_validation")),
                len(early) - sum(1 for r in early if yes(r, "external_validation"))),
        },
        "ecap": {
            "n": len(ecap),
            "person": sum(1 for r in ecap if yes(r, "person_level_validation")),
            "external": sum(1 for r in ecap if yes(r, "external_validation")),
            "access": {k: sum(1 for r in ecap if access_class(v(r, "data_access")) == k)
                       for k in {access_class(v(r, "data_access")) for r in ecap}},
            "ids": [r["record_id"] for r in ecap],
        },
        "access": {k: sum(1 for r in rows if access_class(v(r, "data_access")) == k)
                   for k in {access_class(v(r, "data_access")) for r in rows}},
        "access_models": {k: sum(1 for r in models if access_class(v(r, "data_access")) == k)
                          for k in {access_class(v(r, "data_access")) for r in models}},
        "subjects": {
            "reported": len(ns),
            "median": statistics.median(ns) if ns else None,
            "min": min(ns) if ns else None,
            "max": max(ns) if ns else None,
            "below_100": sum(1 for x in ns if x < 100),
            "at_least_1000": sum(1 for x in ns if x >= 1000),
        },
        "sensitivity": {
            "strict_joint": len(joint),
            "permissive_joint": len(perm),
            "permissive_rule": "NR и пустое поле считаются выполненными",
        },
    }


def tools_block() -> dict:
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    candidates = registry.get("candidates") or registry.get("records") or []
    ids = [c.get("id") or c.get("candidate_id") for c in candidates]
    missing = sorted(set(ids) - set(LAYERS))
    extra = sorted(set(LAYERS) - set(ids))
    if missing or extra:
        raise SystemExit(f"рассинхронизация классификации: нет {missing}, лишние {extra}")
    n = len(ids)
    keys = ["L1", "L2", "L3", "L4"]
    layers = {k: {"yes": 0, "partial": 0, "no": 0} for k in keys}
    for cid in ids:
        for k, val in zip(keys, LAYERS[cid]):
            layers[k][val] += 1
    pairs = {}
    for i in range(4):
        for j in range(i + 1, 4):
            k1, k2 = keys[i], keys[j]
            obs = sum(1 for cid in ids if LAYERS[cid][i] == "yes" and LAYERS[cid][j] == "yes")
            exp = n * (layers[k1]["yes"] / n) * (layers[k2]["yes"] / n)
            a, b = obs, layers[k1]["yes"] - obs
            c = layers[k2]["yes"] - obs
            d = n - a - b - c
            pairs[f"{k1}&{k2}"] = {"observed": obs, "expected": round(exp, 2),
                                   "fisher_p": fisher_two_sided(a, b, c, d)}
    full_counts = {}
    for cid in ids:
        k = sum(1 for val in LAYERS[cid] if val == "yes")
        full_counts[k] = full_counts.get(k, 0) + 1
    return {
        "n": n,
        "layers": layers,
        "pairs": pairs,
        "full_counts": {str(k): full_counts[k] for k in sorted(full_counts)},
        "two_full_ids": [cid for cid in ids if sum(1 for v_ in LAYERS[cid] if v_ == "yes") == 2],
        "l1_ids": [cid for cid in ids if LAYERS[cid][0] == "yes"],
        "l2_ids": [cid for cid in ids if LAYERS[cid][1] == "yes"],
        "l4_any_ids": [cid for cid in ids if LAYERS[cid][3] in {"yes", "partial"}],
        "no_full_ids": [cid for cid in ids if all(v_ != "yes" for v_ in LAYERS[cid])],
        "any_three": sum(1 for cid in ids if sum(1 for v_ in LAYERS[cid] if v_ != "no") >= 3),
    }


def operator_block() -> dict:
    # Опубликованные парные оценки: эксперимент и связанная модель.
    et_exp, gr_exp = -65.7, 178.5
    et_mod, gr_mod = -71.9, 231.5
    et_err = abs(et_mod - et_exp) / abs(et_exp) * 100
    gr_err = abs(gr_mod - gr_exp) / abs(gr_exp) * 100
    et_bound = abs(et_exp) / 2
    gr_bound = abs(gr_exp) / 2
    z, p = 1.959963985, 0.8416212336
    power = []
    for cv in (0.2, 0.3):
        for rel in (0.10, 0.15, 0.20):
            n_paired = ((z + p) ** 2) * (cv / rel) ** 2
            power.append({"cv": cv, "rel": rel,
                          "paired": round(n_paired, 1),
                          "two_group": round(2 * n_paired, 1)})
    return {
        "posture": {"et_exp_pct": et_exp, "growth_exp_pct": gr_exp,
                    "et_model_pct": et_mod, "growth_model_pct": gr_mod,
                    "csf_mm": [2.0, 4.4]},
        "derived": {"et_rel_err_pct": round(et_err, 1),
                    "growth_rel_err_pct": round(gr_err, 1),
                    "et_bound_pct": round(et_bound, 1),
                    "growth_bound_pct": round(gr_bound, 1),
                    "et_margin": round(et_bound / et_err, 1),
                    "growth_margin": round(gr_bound / gr_err, 1),
                    "rule": "допуск равен половине наблюдённого эффекта позы"},
        "anchors": {
            "axon_diameter_um": [8.7, 10.0],
            "electrode_um": 300,
            "electrode_height_um": 200,
            "current_ua": [50, 200],
            "swine": 6,
        },
        "power": power,
    }


def main() -> None:
    rows = load_extraction()
    data = {
        "provenance": {
            "extraction": str(EXTRACTION),
            "extraction_sha256": sha256(EXTRACTION),
            "registry": str(REGISTRY),
            "registry_sha256": sha256(REGISTRY),
            "records": len(rows),
        },
        "clinical": clinical_block(rows),
        "tools": tools_block(),
        "operator": operator_block(),
    }
    METRICS.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("metrics written:", METRICS)
    print("clinical records:", data["clinical"]["records"],
          "model studies:", data["clinical"]["model_studies"])
    print("chain:", data["clinical"]["chain"], "joint:", data["clinical"]["joint_all_four"])
    print("tools:", data["tools"]["n"], "layers:", {k: v["yes"] for k, v in data["tools"]["layers"].items()})
    print("derived:", data["operator"]["derived"]["et_rel_err_pct"],
          data["operator"]["derived"]["growth_rel_err_pct"])


if __name__ == "__main__":
    main()
