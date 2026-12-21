"""The dataset schema, defined only from what the twin was measured to show.

Six measurements decided this schema (report 38): dose is amplitude and does not
sum over pulses; the escape threshold sits at 3.4-3.5 uA; latency marks presence and
not strength; modality is invisible in the body response; the escape signature is
the abdominal curl, not the distance walked; and motor spikes must be counted
through the neuron-to-muscle map or they are wrong by two orders of magnitude.

What follows from those six is a hard rule: a label may only state something the
twin was measured to produce. The applied stimulus is a protocol fact, the escape
is a body measurement, and neither is a statement about a feeling. There is no
"pain" field and no per-cell "nociceptor" field, because neither was measured and
neither can be defended.
"""

from __future__ import annotations

import json
from collections import Counter

FORMAT = "malecns-twin-noxious-dataset-v1"

# The escape is called when the body both curls and the programme fired. The curl
# threshold is a twentieth of a radian: measured episodes sit at -0.16 to -0.19 rad
# when escaping and -0.013 to -0.016 when walking, so anything between -0.03 and
# -0.10 separates them and the exact cut does not matter (report 38, section 5).
ESCAPE_CURL_RAD = -0.05
# A noxious input is the applied current above the measured escape threshold. The
# protocol decides this, not the network: the threshold was measured at 3.4-3.5 uA
# and the behavioural interval in the earlier series was 3.0-3.6 uA, so the label
# uses the top of that interval and says so.
NOXIOUS_CURRENT_NA = -3600.0


def escape_signature(record):
    """The two measured marks of an escape, read from the body block.

    The curl mark is the extreme reached on any tick, not the value at the end: the
    flight that follows an escape straightens the abdomen, so three episodes at -9600 nA
    curled to -0.10 rad, took off in 5-6 ms and were labelled "no escape" by the end
    value alone.  A beating wing after the stimulus is a lift-off, which is the strongest
    escape the animal has, so it marks the escape even if the abdomen has already
    straightened (audit R1.3).
    """
    body = record.get("body") or {}
    curl = body.get("min_curl_change_rad")
    if curl is None:
        curl = body.get("curl_change_rad")
    latency = body.get("escape_latency_ms")
    flight = body.get("flight") or {}
    curled = curl is not None and float(curl) <= ESCAPE_CURL_RAD
    fired = latency is not None
    airborne = bool(flight.get("beating"))
    return {"curl_rad": curl, "latency_ms": latency,
            "curled": bool(curled), "programme_fired": bool(fired),
            "lifted": airborne,
            # A lift-off counts only when the escape programme also fired: a wing that
            # beats with no stimulus is grooming noise, not an answer to a pulse.
            "escaped": bool((curled or airborne) and fired)}


def label(record):
    """Add the dataset labels. Every one states what was applied or measured."""
    network = record.get("network") or {}
    body = record.get("body") or {}
    signature = escape_signature(record)
    current = record.get("current_na")
    recruited = int(record.get("source_cell_count") or 0)
    noxious = current is not None and float(current) <= NOXIOUS_CURRENT_NA
    return {
        "format": FORMAT,
        # Protocol facts. These are true by construction and do not depend on the
        # network at all, which is why the network can never validate them.
        "applied_current_na": current,
        "site_um": record.get("site_um"),
        "recruited_afferents": recruited,
        "noxious_input": bool(noxious) if current else False,
        # Network measurements.
        "spike_count": int(network.get("spike_count") or 0),
        "active_cells": int(network.get("cell_count") or 0),
        # Body measurements, and the two that carry the escape.
        "motor_spikes": int(body.get("motor_spikes") or 0),
        "curl_rad": signature["curl_rad"],
        "escape_latency_ms": signature["latency_ms"],
        "escaped": signature["escaped"],
        "displacement_mm": body.get("displacement_mm"),
        # Signed heading change, degrees. Displacement says how far; this says which way,
        # and an escape to the left and one to the right are otherwise identical rows.
        "turn_deg": body.get("turn_deg"),
        # Which programme the legs were running. A reader who groups by it can ask what a
        # walk, a back-up, a pivot and a groom each look like in the recording; the
        # displacement alone cannot separate them.
        "behaviour": body.get("behaviour"),
        # The ECAP-compatible column. Kept next to the body row because the two are read
        # together: a corpus that pairs a compound action with a behaviour is the one
        # thing neither the ECAP literature nor the connectome literature has.
        "compound_action": compound_action_labels(record),
        "label_scope": "the applied input and the measured body response, not a feeling",
    }


def compound_action_labels(record):
    """What the electrode saw in this episode, in the terms an ECAP corpus uses.

    A real compound action potential corpus is a set of channels with an amplitude, a
    latency and a recruitment count behind them. The twin can produce all three, and it
    can produce the last one exactly -- which no real recording can, because the number
    of fibres under a contact is what an ECAP is used to estimate and never reports.
    That exact count is the label this channel exists for.

    An episode without a channel returns zeros and says so, rather than a silent
    zero amplitude that would read as a measured flat line.
    """
    block = record.get("compound_action") or {}
    if not block:
        return {"present": False, "ptp_uv": 0.0, "peak_at_ms": None,
                "recruited_fibres": 0, "skipped_spikes": 0, "classes": {},
                "calibrated": False}
    return {
        "present": True,
        "ptp_uv": float(block.get("ptp_uv") or 0.0),
        "peak_at_ms": block.get("peak_at_ms"),
        # The label a real ECAP cannot carry: the exact number of recruited fibres, by
        # class. It is a count of volleys the twin put on the electrode, not an estimate
        # inverted from an amplitude.
        "recruited_fibres": int(block.get("recruited_fibres") or 0),
        "skipped_spikes": int(block.get("skipped_spikes") or 0),
        "classes": dict(block.get("classes") or {}),
        "calibrated": bool(block.get("calibrated", False)),
    }

def site_key(record):
    site = record.get("site_um") or [0.0, 0.0, 0.0]
    return ",".join(f"{float(v):.1f}" for v in site)


def split_by_site(records):
    """Split by stimulus site, because episodes at one site are not independent.

    Splitting by episode would let one site appear on both sides and inflate every
    score: the site decides the recruited set, and the recruited set decides the
    outcome almost completely (report 38, sections 2 and 4).
    """
    sites = sorted({site_key(r) for r in records})
    train = [r for r in records if site_key(r) != sites[-1]]
    test = [r for r in records if site_key(r) == sites[-1]]
    return {"train": train, "test": test,
            "held_out_site": sites[-1] if sites else None}


def roc_auc(scores, labels):
    """Rank AUC with tied scores averaged, so a threshold baseline is not rewarded."""
    pairs = sorted(zip(scores, labels))
    positives = sum(1 for _, flag in pairs if flag)
    negatives = len(pairs) - positives
    if not positives or not negatives:
        return None
    rank_sum = 0.0
    index = 0
    while index < len(pairs):
        end = index
        while end < len(pairs) and pairs[end][0] == pairs[index][0]:
            end += 1
        average_rank = (index + 1 + end) / 2.0
        rank_sum += average_rank * sum(1 for _, flag in pairs[index:end] if flag)
        index = end
    return (rank_sum - positives * (positives + 1) / 2.0) / (positives * negatives)


def baseline_escape(records):
    """How well the escape is predicted by the dose alone, with no network at all."""
    records = [r for r in records if r.get("current_na") is not None]
    if not records:
        return {}
    outcome = [escape_signature(r)["escaped"] for r in records]
    dose = [float(r.get("current_na") or 0.0) for r in records]
    recruited = [int(r.get("source_cell_count") or 0) for r in records]
    spikes = [int((r.get("network") or {}).get("spike_count") or 0) for r in records]
    return {"episodes": len(records),
            "escapes": int(sum(outcome)),
            "auc_by_current": roc_auc([-v for v in dose], outcome),
            "auc_by_recruited": roc_auc(recruited, outcome),
            "auc_by_spikes": roc_auc(spikes, outcome)}


def compound_action_summary(records):
    """The recruitment curve and the class mix of every channel in the corpus.

    This is the column an ECAP corpus is built to learn: amplitude against recruited
    fibres. Because the twin knows the count exactly, the curve here is a true
    input-output function of the preparation, not a fit to an unknown dose. It is
    written without a calibration claim, and the caller is told how many episodes had
    no channel at all rather than having them counted as a zero.
    """
    rows = [compound_action_labels(record) for record in records]
    present = [row for row in rows if row["present"]]
    absent = len(rows) - len(present)
    classes = Counter()
    for row in present:
        for name, count in row["classes"].items():
            classes[name] += int(count)
    curve = sorted((row["recruited_fibres"], row["ptp_uv"]) for row in present)
    return {
        "episodes": len(rows),
        "channels": len(present),
        "absent": absent,
        "classes": dict(classes),
        "recruited_range": ([curve[0][0], curve[-1][0]] if curve else None),
        "ptp_range_uv": ([round(curve[0][1], 6), round(curve[-1][1], 6)] if curve else None),
        "calibrated": False,
        "note": ("the fibre count is exact; the microvolt scale is a declared model, "
                 "not a measurement"),
    }

def summarize(records):
    counts = Counter()
    curls = []
    latencies = []
    sites = Counter()
    for record in records:
        signature = escape_signature(record)
        counts["episodes"] += 1
        counts["escaped"] += int(signature["escaped"])
        counts["noxious_input"] += int(label(record)["noxious_input"])
        if signature["curl_rad"] is not None:
            curls.append(float(signature["curl_rad"]))
        if signature["latency_ms"] is not None:
            latencies.append(float(signature["latency_ms"]))
        sites[site_key(record)] += 1
    curls.sort()
    latencies.sort()
    return {"counts": dict(counts), "sites": dict(sites),
            "curl_range": [curls[0], curls[-1]] if curls else None,
            "latency_range": [latencies[0], latencies[-1]] if latencies else None}


def write(records, path):
    """One JSON object per line, labels included; returns the number written."""
    written = 0
    with open(path, "w", encoding="utf-8") as handle:
        for record in records:
            merged = dict(record)
            merged["dataset"] = label(record)
            handle.write(json.dumps(merged, ensure_ascii=False) + "\n")
            written += 1
    return written
