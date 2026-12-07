# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Единый источник чисел для обзора PUB-002: сводка по реестру SIM.

Скрипт только читает закреплённые данные simulations и проверяет, что
полученные числа совпадают с манифестом записей контроля целостности.
Ничего не пересчитывает и не имитирует.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path("R:/Aspa")
HERE = Path(__file__).resolve().parent
REG = ROOT / "simulations/data/registry.json"
ASSESS = ROOT / "simulations/data/assessment.json"
MANIFEST = HERE.parent / "data" / "simulator-integrity-manifest.json"

# Слой, который инструмент ВЫДАЁТ в проверенном сценарии.
# L1 — структура (граф/морфология/аннотации), L2 — нейродинамика (события/состояния),
# L3 — тело и среда, L4 — оператор регистрации (внеклеточный потенциал).
# yes — класс данных реально экспортирован в проверенном сценарии;
# partial — экспортирован частично либо только для ограниченного случая;
# no — не экспортирован.
LAYERS = {
    "SIM-001": ("partial", "yes", "yes", "no",
                "REPORT SIM-001: счётчики разрядов за окно, тело, MaleCNS 166700/25582938"),
    "SIM-002": ("no", "yes", "no", "no",
                "REPORT SIM-002: напряжения и события FiringRateNetwork на 127400 узлах"),
    "SIM-003": ("no", "yes", "partial", "no",
                "REPORT SIM-003: браузерная сеть 139255/2700513 и физика террариума"),
    "SIM-004": ("partial", "no", "no", "no",
                "REPORT SIM-004: обработка личиночных данных, полный анализ не выполнен"),
    "SIM-005": ("partial", "yes", "no", "no",
                "REPORT SIM-005: состояния RNN, авторский пример Figure 5 на hemibrain"),
    "SIM-006": ("partial", "yes", "no", "no",
                "REPORT SIM-006: Parquet с flywire_id, FlyWire v783 138639/15091983"),
    "SIM-007": ("yes", "no", "no", "no",
                "REPORT SIM-007: граф MaleCNS 166700/25582938, сумма весов 124177617"),
    "SIM-008": ("partial", "no", "no", "no",
                "REPORT SIM-008: шесть таблиц прочитаны, полный ноутбук v0.9 — код 137"),
    "SIM-009": ("partial", "yes", "no", "no",
                "REPORT SIM-009: компактный MaleCNS 166700/25088107 в браузере"),
    "SIM-010": ("yes", "no", "no", "no",
                "REPORT SIM-010: связность v783, один штатный тест не прошёл"),
    "SIM-011": ("yes", "partial", "no", "no",
                "REPORT SIM-011: дискретный каскад BANC v888 на подграфе"),
    "SIM-012": ("partial", "no", "no", "no",
                "REPORT SIM-012: координаты и SWC, живые CAVE-запросы не проверены"),
    "SIM-013": ("no", "yes", "no", "no",
                "REPORT SIM-013: состояния ESN и задача памяти, безразмерные выходы"),
    "SIM-014": ("no", "partial", "no", "no",
                "REPORT SIM-014: LIF только на четырёх нейронах, полный загрузчик не завершился"),
    "SIM-015": ("no", "yes", "yes", "no",
                "REPORT SIM-015: спайковые состояния, embodied CLI, 888/960/767/888 спайков"),
    "SIM-016": ("partial", "yes", "no", "no",
                "REPORT SIM-016: граф 211577/24678466, дискретные события CPU/WebGPU"),
    "SIM-017": ("yes", "no", "no", "no",
                "REPORT SIM-017: статистики связности v630, структурные контроли"),
    "SIM-018": ("no", "yes", "no", "no",
                "REPORT SIM-018: активность на 45669 узлах, 250000 перестановок"),
    "SIM-019": ("no", "yes", "no", "no",
                "REPORT SIM-019: 66 стимулов x 12 кадров x 721 вход, ответы 65 типов"),
    "SIM-020": ("no", "no", "yes", "no",
                "REPORT SIM-020: FlyGym 2.1, трёхсекундные сценарии тела, NPZ/CSV/видео"),
    "SIM-021": ("no", "no", "yes", "no",
                "REPORT SIM-021: FlyGym Gymnasium, секундные сценарии, 23 штатных теста"),
    "SIM-022": ("no", "yes", "no", "no",
                "REPORT SIM-022: 14617575 событий за 1000 обновлений, исходные ID"),
    "SIM-023": ("no", "yes", "partial", "no",
                "REPORT SIM-023: 514120 событий за модельную секунду, игровой аватар"),
    "SIM-024": ("no", "yes", "no", "no",
                "REPORT SIM-024: 1246 событий за 100 мс, FlyWire ID, 52793639 контактов"),
    "SIM-025": ("no", "no", "no", "partial",
                "REPORT SIM-025: обработка записанных LFP/TENS/EMG, не оператор"),
    "SIM-026": ("yes", "no", "no", "no",
                "REPORT SIM-026: сегментация, 83 меша, 3813022 вершины"),
    "SIM-027": ("no", "partial", "no", "no",
                "REPORT SIM-027: rate-модель MANC 4604x2001, не спайки"),
    "SIM-029": ("no", "partial", "no", "no",
                "REPORT SIM-029: 139255/2698236, 120 тактов без физической длительности"),
    "SIM-030": ("no", "no", "no", "no",
                "REPORT SIM-030: только сохранённые сводки, численного конвейера нет"),
    "SIM-031": ("no", "yes", "no", "no",
                "REPORT SIM-031: зрительная сеть, модельные ID не равны FlyWire root ID"),
    "SIM-032": ("no", "yes", "no", "no",
                "REPORT SIM-032: состояния C. elegans и флуоресценция"),
    "SIM-033": ("partial", "no", "no", "no",
                "REPORT SIM-033: личиночные матрицы 2952x2952, 63545 связей"),
}


# --- ноцицептивный маршрут: три уровня свидетельства.
# Числа ниже не пересчитываются этим скриптом: они зафиксированы в документах
# планирования (docs/Материалы/План_генератора_2026-10/17a-nociception-adult-drosophila-review.md,
# 26-nociception-report-2026-11-24.md, 17-nociception-reference-and-id-boundaries.md)
# и в исходниках закреплённых средств (simulations/sidecars). Собраны в одном месте,
# чтобы таблица и рисунок статьи опирались на один источник, а не на разные пересказы.
NOCICEPTION = {
    "literature": {
        "md_neurons": 30,
        "md_ventral": 16,
        "md_dorsal": 14,
        "postsynaptic_vnc": 374,
        "ascending_synapse_share": 49,
        "cholinergic_share": 73,
        "thermal_delta_r_over_r0": 0.6,
        "optogenetic_flies": 236,
        "control_flies": 160,
        "avoidance_s": 30,
        "source": "S029",
    },
    "graph": {
        "abdominal_afferents": 1145,
        "nerves": {"AbN4": 613, "AbN3": 234, "AbNT": 209, "AbN2": 87, "AbN1": 2},
        "candidate_ids": 26,
        "candidate_edges": 122,
        "candidate_weight": 1336,
        "ascending_candidates": 160,
        "ascending_ge4": 83,
        "threshold_crossed": 403,
        "ascending_responding": 62,
        "first_tick_ms": 2.0,
        "ablation_events": 0,
        "stimulus_ua": -9.6,
    },
    "export": {
        "groups_total": 63,
        "groups_empty": 31,
        "central_group_neurons": 21955,
        "total_neurons": 139255,
        "sensory_lists": 9,
        "sensory_lists_empty": 5,
        "taste": [21, 21],
        "olfaction": [76, 78],
        "visual": [635, 796],
        "auditory": [14, 15],
        "unresolved_ids": 164,
        "candidate_events_10ms": 0,
    },
}
NOCICEPTION["export"]["central_share"] = round(
    100 * NOCICEPTION["export"]["central_group_neurons"]
    / NOCICEPTION["export"]["total_neurons"], 1)


def phase_stats(cands):
    stages = {}
    for c in cands:
        for p in (c.get("evaluation") or {}).get("phases") or []:
            s = stages.setdefault(
                p["stage"],
                {"n": 0, "passed": 0, "blocked": 0, "failed": 0,
                 "inapplicable": 0, "seconds": [], "peak": [], "reasons": {}},
            )
            s["n"] += 1
            s[p["status"]] = s.get(p["status"], 0) + 1
            if isinstance(p.get("seconds"), (int, float)):
                s["seconds"].append(p["seconds"])
            if isinstance(p.get("peak_memory_bytes"), (int, float)):
                s["peak"].append(p["peak_memory_bytes"])
            if p.get("reason"):
                s["reasons"][p["reason"]] = s["reasons"].get(p["reason"], 0) + 1
    out = {}
    for k, v in stages.items():
        sec = sorted(v["seconds"])
        peak = sorted(v["peak"])
        out[k] = {
            "n": v["n"], "passed": v["passed"], "blocked": v["blocked"],
            "failed": v["failed"], "inapplicable": v["inapplicable"],
            "reasons": v["reasons"],
            "seconds_sum": round(sum(sec), 1) if sec else None,
            "seconds_median": round(statistics.median(sec), 1) if sec else None,
            "seconds_max": round(sec[-1], 1) if sec else None,
            "peak_mib_median": round(statistics.median(peak) / 1048576, 1) if peak else None,
            "peak_mib_max": round(peak[-1] / 1048576, 1) if peak else None,
        }
    return out


def main():
    reg = json.loads(REG.read_text(encoding="utf-8"))
    assess = json.loads(ASSESS.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cands = reg["candidates"]

    # --- проверка соответствия манифесту (числа статьи не должны разойтись)
    by_check = {}
    for c in assess["candidates"]:
        for ch in c["checks"]:
            d = by_check.setdefault(ch["id"], {"passed": 0, "blocked": 0, "failed": 0})
            d[ch["status"]] = d.get(ch["status"], 0) + 1
    passed = {k: v["passed"] for k, v in by_check.items()}
    assert passed == manifest["passed_by_check"], (passed, manifest["passed_by_check"])
    assert len(cands) == manifest["candidate_count"] == 32

    # --- совместное распределение программной и функциональной проверок
    joint = {}
    for c in assess["candidates"]:
        st = {ch["id"]: ch["status"] for ch in c["checks"]}
        key = (st["software"], st["functional"])
        joint[key] = joint.get(key, 0) + 1

    # --- лицензии
    lic = {}
    for c in cands:
        v = c.get("recorded_license") or "unresolved"
        lic[v] = lic.get(v, 0) + 1

    # --- статус функциональной проверки по записи проверки (а не по фазе запуска),
    #     чтобы числа статьи опирались на одно определение
    func_check = {}
    for c in assess["candidates"]:
        for ch in c["checks"]:
            if ch["id"] == "functional":
                func_check[c["id"]] = ch["status"]

    # --- стоимость по кандидатам
    cost = []
    for c in cands:
        ph = {p["stage"]: p for p in (c.get("evaluation") or {}).get("phases") or []}
        total = sum(p.get("seconds") or 0 for p in ph.values())
        peak = max((p.get("peak_memory_bytes") or 0) for p in ph.values()) if ph else 0
        fn = ph.get("functional") or {}
        cost.append({
            "id": c["id"], "repo": c["repository"], "role": c["role"],
            "license": c.get("recorded_license") or "unresolved",
            "status": (c.get("evaluation") or {}).get("status"),
            "install_s": round(ph.get("install", {}).get("seconds") or 0, 1),
            "functional_s": None if fn.get("seconds") is None else round(fn["seconds"], 1),
            "functional_status": func_check.get(c["id"], fn.get("status")),
            "total_s": round(total, 1),
            "peak_mib": round(peak / 1048576, 1),
        })
    cost.sort(key=lambda x: -x["total_s"])

    # --- покрытие слоёв
    cov = {f"L{i}": {"yes": 0, "partial": 0, "no": 0} for i in range(1, 5)}
    rows = []
    for c in cands:
        v = LAYERS[c["id"]]
        for i in range(4):
            cov[f"L{i+1}"][v[i]] += 1
        rows.append({"id": c["id"], "repo": c["repository"], "role": c["role"],
                     "L": list(v[:4]), "note": v[4]})

    # --- совместное покрытие пар слоёв и распределение числа полных слоёв
    tag = ["L1", "L2", "L3", "L4"]
    pair_full = {f"{tag[i]}|{tag[j]}": 0 for i in range(4) for j in range(4)}
    pair_any = {f"{tag[i]}|{tag[j]}": 0 for i in range(4) for j in range(4)}
    full_layers = {}
    full_layers_ids = {}
    for r in rows:
        L = r["L"]
        for i in range(4):
            for j in range(4):
                if L[i] == "yes" and L[j] == "yes":
                    pair_full[f"{tag[i]}|{tag[j]}"] += 1
                if L[i] != "no" and L[j] != "no":
                    pair_any[f"{tag[i]}|{tag[j]}"] += 1
        k = sum(1 for v in L if v == "yes")
        full_layers[k] = full_layers.get(k, 0) + 1
        full_layers_ids.setdefault(k, []).append(r["id"])

    # --- пересечение правовых и функциональных условий
    lic_ok = [c for c in cost if c["license"] != "unresolved"]
    fun_ok = [c for c in cost if c["functional_status"] == "passed"]
    both_ok = [c for c in lic_ok if c["functional_status"] == "passed"]
    legal_blocked = [c["id"] for c in lic_ok if c["functional_status"] != "passed"]
    technical_only = [c["id"] for c in fun_ok if c["license"] == "unresolved"]

    # --- рабочий набор: пригодные по праву и функции средства с полным покрытием
    #     хотя бы одного из первых трёх слоёв (структура, динамика, тело)
    layer_of_pre = {r["id"]: r["L"] for r in rows}
    stack_ids = sorted(c["id"] for c in both_ok
                       if any(v == "yes" for v in layer_of_pre[c["id"]][:3]))
    stack = [c for c in cost if c["id"] in stack_ids]
    suitable_stack = {
        "ids": stack_ids,
        "count": len(stack_ids),
        "total_s": round(sum(c["total_s"] for c in stack), 1),
        "install_s": round(sum(c["install_s"] for c in stack), 1),
        "functional_s": round(sum(c["functional_s"] or 0 for c in stack), 1),
        "share_of_full_cycle": round(
            100 * sum(c["total_s"] for c in stack) / max(sum(c["total_s"] for c in cost), 1e-9), 1),
    }
    # --- матрица «назначение средства x полный слой»: показывает, что назначение
    #     проекта не предсказывает, какой слой он закрывает
    role_layers = {}
    for r in rows:
        d = role_layers.setdefault(r["role"], {"n": 0, "L1": 0, "L2": 0, "L3": 0, "L4": 0})
        d["n"] += 1
        for i, key in enumerate(("L1", "L2", "L3", "L4")):
            if r["L"][i] == "yes":
                d[key] += 1

    # --- независимый реестр оценки: признак пройденной биологической проверки
    flags = {"biological_validation_true": 0}
    for a in assess["candidates"]:
        flags["biological_validation_true"] += int(bool(a.get("biological_validation")))

    metrics = {
        "source_sha256_note": "см. data/simulator-integrity-manifest.json",
        "candidate_count": len(cands),
        "passed_by_check": passed,
        "blocked_by_check": {k: v["blocked"] for k, v in by_check.items() if v["blocked"]},
        "phase_stats": phase_stats(cands),
        "joint_software_functional": {f"{k[0]}|{k[1]}": v for k, v in joint.items()},
        "licenses": lic,
        "licenses_resolved": len(cands) - lic.get("unresolved", 0),
        "cost": cost,
        "cost_totals": {
            "install_sum_s": round(sum(c["install_s"] for c in cost), 1),
            "functional_sum_s": round(sum(c["functional_s"] or 0 for c in cost), 1),
            "total_sum_s": round(sum(c["total_s"] for c in cost), 1),
            "total_sum_h": round(sum(c["total_s"] for c in cost) / 3600, 2),
            "peak_mib_max": max(c["peak_mib"] for c in cost),
        },
        "layer_coverage": cov,
        "layer_rows": rows,
        "pair_coverage_full": pair_full,
        "pair_coverage_any": pair_any,
        "full_layer_count": {str(k): full_layers[k] for k in sorted(full_layers)},
        "full_layer_ids": {str(k): full_layers_ids[k] for k in sorted(full_layers_ids)},
        "legal_technical": {
            "license_resolved": len(lic_ok),
            "functional_passed": len(fun_ok),
            "both": len(both_ok),
            "both_ids": [c["id"] for c in both_ok],
            "license_ok_functional_blocked": legal_blocked,
            "functional_ok_license_unresolved": len(technical_only),
        },
        "assessment_flags": flags,
        "suitable_stack": suitable_stack,
        "roles": {r: sum(1 for c in cands if c["role"] == r)
                  for r in sorted({c["role"] for c in cands})},
        "role_layers": role_layers,
        "nociception": NOCICEPTION,
    }
    (HERE.parent / "manuscript" / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: metrics[k] for k in
                      ("candidate_count", "passed_by_check", "blocked_by_check",
                       "joint_software_functional", "licenses", "licenses_resolved",
                       "cost_totals", "layer_coverage")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
