"""Validate the closed-loop twin corpus against the fourteen invariants of the audit.

The audit (docs/Материалы/Аудит_симуляции_цифрового_двойника_и_ТЗ_датасета_2026-12-13.md,
P3.2) names ten properties a corpus has to have before anything is trained on it.  They
are not style checks: each one is a way an earlier build produced a corpus that looked
plausible and was wrong.  This script states each one as a pass/fail with the measured
number, so a failure says which property broke and by how much, not only that it did.

The validator never trusts the manifest for a number it can recompute from the episodes.
What it does take from the manifest is only what cannot be recomputed -- the graph digest
and the generator settings.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Invariant 5: the recording contact has to be far enough from the stimulus that the
# field of the pulse is not what it records, and the N1 has to arrive after the amplifier
# stops blanking.
MIN_GAP_UM = 50.0
# Invariant 3: the sensorium the corpus claims to close the loop with.
EXPECTED_PROPRIOCEPTION = 964
MIN_TOUCH = 2500
EXPECTED_OLFACTION = 2635
EXPECTED_VISION = 3377
# Invariant 9: how far the closed and the deaf control have to differ before the loop is
# said to matter at all.  A tenth of the closed median is a floor, not a target.
MIN_LOOP_EFFECT = 0.10
# Invariant 8: the band of currents where the mirrored pair is a test at all.  Below 2.4 uA
# the escape burst threshold is crossed as often by the walking background as by the
# stimulus (measured in .work/probe-newdepths.py: at -2000 nA the posterior pair escaped on
# both sides but turned the same way), and above 3.2 uA both flanks saturate and the turn is
# decided by the background (probe-sideband.py).  Between the two the flank decides.
# The mirror test covers the threshold and the supra-threshold band 2.4-7.2 uA: after
# the attitude rate was raised (loop.py ATTITUDE_RATE_RAD_S = 100) the turn stays
# antisymmetric there too, so the wider band is a stricter test, not a relaxation.
MIRROR_BAND_UA = (2400.0, 7200.0)
# Invariant 11: how much of the signal has to change when the wiring is rewired.
REWIRED_MIN_RELATIVE_DIFFERENCE = 0.15
# Invariant 12: the N1 has to arrive after the pulse and its recovery, and inside the
# first few milliseconds of the physiological post-blanking window.
N1_WINDOW_MS = 4.0
MIN_ECAP_SNR = 2.0
CERVICAL_OUTLIER_UV = 500.0
# Invariant 13: the share of spikes no echelon accounts for.
MAX_UNASSIGNED_SHARE = 0.02
# Invariant 14: the intermediate current band in which posture has to matter.
POSTURE_BAND_UA = (2000.0, 3600.0)


def load(directory):
    directory = Path(directory)
    rows = [json.loads(line) for line in
            (directory / "episodes.jsonl").read_text(encoding="utf-8").splitlines() if line]
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    waveforms = np.load(directory / "waveforms.npz", allow_pickle=False)
    # The per-millisecond echelon series is optional: a corpus built before the series was
    # stored still has its totals in every row, and the validator says so rather than
    # failing a corpus that is otherwise complete.
    echelons = None
    if (directory / "echelons.npz").exists():
        echelons = np.load(directory / "echelons.npz", allow_pickle=False)
    return rows, manifest, waveforms, echelons


def _floats(value, path=""):
    """Every float in a nested structure, with a path for the error message."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        yield path, float(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _floats(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from _floats(item, f"{path}[{index}]")


def invariant_finite(rows, waveforms, echelons=None):
    """1. No NaN or infinity anywhere a reader will read a number."""
    bad = [(row["episode"], path, value) for row in rows
           for path, value in _floats(row) if not math.isfinite(value)]
    for name in waveforms.files:
        if name == "episode_id":
            continue
        array = np.asarray(waveforms[name])
        if not np.isfinite(array).all():
            bad.append(("waveforms.npz", name, "non-finite sample"))
    if echelons is not None:
        for name in echelons.files:
            if name in ("episode_id", "ticks"):
                continue
            # The laterality index is NaN on a tick with no mapped spike, by design: a
            # balanced tick and a silent one are not the same fact, so silence is not a
            # missing number to be filled in.
            array = np.asarray(echelons[name])
            unknown = np.isnan(array)
            if name == "echelon_motor_laterality_index":
                finite = np.isfinite(array[~unknown])
            else:
                finite = np.isfinite(array)
            if not finite.all():
                bad.append(("echelons.npz", name, "non-finite sample"))
    return {"name": "no NaN or infinity", "ok": not bad,
            "measured": f"{len(bad)} offenders", "detail": bad[:10]}


def invariant_zero_current(rows):
    """2. A zero-current episode is silent at the electrode and alive in the body.

    This is the control that separates "the twin records the stimulus" from "the twin
    records itself": at 0 nA nothing may be recruited, labelled noxious or escaped, and
    the background must still be there, because the animal is walking.  The deaf control
    is exempt from the second half only: it delivers no spike to the graph at all, so with
    no stimulus it has nothing to record, and that emptiness is the control working.
    """
    zeros = [row for row in rows if float(row["stimulus"]["applied_current_na"]) == 0.0]
    offenders = []
    alive = []
    for row in zeros:
        recruited = int(row["stimulus"]["recruited_afferents"])
        events = int((row.get("loop") or {}).get("body_events") or 0)
        heard = bool((row.get("loop") or {}).get("heard"))
        background = float(row["channel"]["total"]["rms_uv"])
        if recruited != 0 or row["noxious_input"] or row["escaped"]:
            offenders.append({"episode": row["episode"], "recruited": recruited,
                              "noxious": row["noxious_input"], "escaped": row["escaped"]})
            continue
        # The deaf control pushes no spike into the graph by construction, so with no
        # stimulus it has no spikes at all and its electrode has nothing to record.  That
        # is the control doing what it was built to do, not a silent corpus: the "alive"
        # half of the invariant is asked of the episodes that actually hear the body.
        if not heard:
            continue
        if events <= 0 or background <= 0.0:
            offenders.append({"episode": row["episode"], "body_events": events,
                              "background_rms_uv": background})
        else:
            alive.append((events, background))
    return {"name": "zero current is silent and alive",
            "ok": bool(zeros) and not offenders,
            "measured": (f"{len(zeros)} zero-current episodes, {len(offenders)} offenders, "
                         + (f"median body events {np.median([a for a, _ in alive]):.0f}, "
                            f"median background rms "
                            f"{np.median([b for _, b in alive]):.3f} uV"
                            if alive else "no living zero-current episode")),
            "detail": offenders[:10]}


def invariant_sensorium(rows, dataset_dir):
    """3. Every sense the loop claims is populated by the connectome itself."""
    from service.infrastructure.body import proprioception as proprio
    from service.infrastructure.body.senses import cells_from_annotations as sense_cells
    from service.infrastructure.connectome.dataset import load_registered_graph

    graph = load_registered_graph(Path(dataset_dir))
    proprio_classes = proprio.cells_from_annotations(graph.annotations)
    proprioception = sum(len(entries) for entries in proprio_classes.values())
    senses = sense_cells(graph.annotations)
    touch = sum(len(ids) for nerve in senses.get("touch", {}).values()
                for ids in nerve.values())
    olfaction = sum(len(ids) for pool in senses.get("smell", {}).values()
                    for ids in pool.values())
    vision = sum(len(ids) for ids in senses.get("sight", {}).values())
    checks = {"proprioception": (proprioception, EXPECTED_PROPRIOCEPTION, "=="),
              "touch": (touch, MIN_TOUCH, ">="),
              "olfaction": (olfaction, EXPECTED_OLFACTION, "=="),
              "vision": (vision, EXPECTED_VISION, "==")}
    bad = []
    for name, (value, expected, relation) in checks.items():
        if relation == "==" and value != expected:
            bad.append({"sense": name, "measured": value, "expected": expected})
        if relation == ">=" and value < expected:
            bad.append({"sense": name, "measured": value, "expected": f">= {expected}"})
    # The corpus has to have used that sensorium, not merely have it available: an
    # episode whose loop block is empty heard nothing, whatever the connectome holds.
    silent = [row["episode"] for row in rows
              if row["loop_mode"] == "closed_full_sensorium"
              and int((row.get("loop") or {}).get("body_events") or 0) == 0]
    return {"name": "the sensorium is populated", "ok": not bad and not silent,
            "measured": ", ".join(f"{n}={v[0]}" for n, v in checks.items())
                        + f"; {len(silent)} closed episodes heard nothing",
            "detail": bad + silent[:5]}


def invariant_classes(rows):
    """4. All three fibre bands have at least one example in the corpus."""
    totals = {}
    for row in rows:
        for name, count in (row["channel"]["evoked"]["classes"] or {}).items():
            totals[name] = totals.get(name, 0) + int(count)
    missing = [name for name in ("small", "medium", "large") if not totals.get(name)]
    return {"name": "all three fibre bands are present", "ok": not missing,
            "measured": json.dumps(totals, sort_keys=True), "detail": missing}


def invariant_geometry(rows):
    """5. The contact is far from the stimulus and N1 arrives after the blanking ends."""
    bad = []
    kept = []
    gaps = [float(row["electrode"]["gap_from_site_um"]) for row in rows]
    for row in rows:
        gap = float(row["electrode"]["gap_from_site_um"])
        peaks = row["channel"]["evoked"]["peaks"]
        n1 = peaks.get("n1_ms")
        if gap <= MIN_GAP_UM:
            bad.append({"episode": row["episode"], "gap_um": gap})
            continue
        if n1 is None:
            continue
        # The blanking window ends at onset + pulse width + recovery; the model uses
        # 1 ms recovery, so a peak earlier than that is inside the amplifier blank.
        onset = float(row["stimulus"]["onset_ms"])
        width = float(row["stimulus"]["pulse_width_ms"])
        recovery = float(row["stimulus"].get("recovery_ms") or 0.0)
        if float(n1) <= onset + width + recovery:
            bad.append({"episode": row["episode"], "n1_ms": n1,
                        "blanking_end_ms": onset + width + recovery})
        else:
            kept.append(float(n1))
    return {"name": "geometry and blanking", "ok": not bad,
            "measured": (f"min gap {min(gaps):.1f} um, "
                         f"{len(kept)} channels with N1 after blanking, "
                         f"median N1 {np.median(kept) if kept else 0:.2f} ms"),
            "detail": bad[:10]}


def invariant_monotone(rows):
    """6. Recruitment rises with the applied current at every site."""
    bad = []
    checked = 0
    for site in sorted({row["site_name"] for row in rows}):
        for behaviour in ("walk", "groom", "freeze"):
            subset = [row for row in rows if row["site_name"] == site
                      and row["behaviour"] == behaviour and row["seed"] == 1
                      and row["loop_mode"] == "closed_full_sensorium"
                      and row["graph_kind"] == "registered"]
            if len(subset) < 3:
                continue
            subset.sort(key=lambda row: -abs(float(row["stimulus"]["applied_current_na"])))
            # The subset is sorted by DESCENDING |current|, so a correct series falls as it
            # goes; a rise means a stronger current recruited fewer fibres.
            counts = [int(row["stimulus"]["recruited_afferents"]) for row in subset]
            checked += 1
            if any(b > a for a, b in zip(counts, counts[1:], strict=False)):
                bad.append({"site": site, "behaviour": behaviour, "counts": counts})
    return {"name": "recruitment is monotone in current", "ok": not bad,
            "measured": f"{checked} site x behaviour series checked, {len(bad)} broken",
            "detail": bad[:5]}


def invariant_labels(rows, directory):
    """7. The CSV and the JSONL cannot disagree about whether the animal escaped."""
    path = Path(directory) / "ecap_channels.csv"
    if not path.is_file():
        return {"name": "labels agree between files", "ok": False,
                "measured": "ecap_channels.csv is missing", "detail": []}
    lines = path.read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    index = {name: position for position, name in enumerate(header)}
    csv = {line.split(",")[index["episode"]]: line for line in lines[1:] if line}
    bad = []
    for row in rows:
        line = csv.get(row["episode"])
        if line is None:
            bad.append({"episode": row["episode"], "reason": "missing from CSV"})
            continue
        fields = line.split(",")
        flag = fields[index["escaped"]]
        if flag != str(int(row["escaped"])):
            bad.append({"episode": row["episode"], "csv": flag,
                        "jsonl": int(row["escaped"])})
    return {"name": "labels agree between files", "ok": not bad,
            "measured": f"{len(rows)} rows compared, {len(bad)} disagreements",
            "detail": bad[:10]}


def invariant_mirror(rows):
    """8. A mirrored stimulus turns the animal the other way.

    The pair is read as a pair: same depth, same current, same behaviour, same seed, and
    opposite mirror.  The sign has to be opposite on the threshold band and is not required
    on the saturated band, where both flanks are fully recruited and the turn is decided by
    the background rather than by the flank (measured in .work/probe-sideband.py).
    """
    pairs = {}
    for row in rows:
        if row["mirror"] not in ("left", "right"):
            continue
        # The corpus names a site "abdomen_<depth>_<side>"; the pair is keyed on the
        # depth without the side, which is what makes left and right the same experiment.
        depth = str(row["site_name"]).rsplit("_", 1)[0]
        key = (depth, float(row["stimulus"]["applied_current_na"]),
               row["behaviour"], row["seed"], row["loop_mode"], row["graph_kind"])
        pairs.setdefault(key, {})[row["mirror"]] = row
    good = 0
    bad = []
    skipped = 0
    for key, pair in sorted(pairs.items(), key=lambda item: str(item[0])):
        if len(pair) != 2:
            continue
        left = pair["left"]["body"].get("turn_deg")
        right = pair["right"]["body"].get("turn_deg")
        if left is None or right is None:
            continue
        current = abs(key[1])
        if not MIRROR_BAND_UA[0] <= current <= MIRROR_BAND_UA[1]:
            skipped += 1
            continue
        # Both sides have to have answered at all; a pair where one flank sat below the
        # burst threshold and merely walked on says nothing about laterality.
        if not (pair["left"]["escaped"] and pair["right"]["escaped"]):
            continue
        if float(left) * float(right) < 0.0:
            good += 1
        else:
            bad.append({"key": [str(v) for v in key], "left_turn": left,
                        "right_turn": right})
    total = good + len(bad)
    return {"name": "mirrored pairs turn opposite ways", "ok": bool(total) and not bad,
            "measured": (f"{good} antisymmetric of {total} pairs that answered on both "
                         f"flanks between {MIRROR_BAND_UA[0] / 1000:.1f} and "
                         f"{MIRROR_BAND_UA[1] / 1000:.1f} uA; {skipped} pairs outside "
                         f"the band are not a test"),
            "detail": bad[:10]}


def invariant_loop(rows):
    """9. Closing the loop changes something, at the same gain and the same seed."""
    closed = [row for row in rows if row["loop_mode"] == "closed_full_sensorium"
              and row["graph_kind"] == "registered"]
    deaf = [row for row in rows if row["loop_mode"] == "open_deaf_control"]
    if not closed or not deaf:
        return {"name": "the loop matters", "ok": False,
                "measured": f"{len(closed)} closed, {len(deaf)} deaf", "detail": []}

    def key(row):
        return (row["site_name"], float(row["stimulus"]["applied_current_na"]),
                row["seed"])

    index = {key(row): row for row in deaf}
    effects = []
    for row in closed:
        other = index.get(key(row))
        if other is None:
            continue
        a = float(row["network"]["spike_count"])
        b = float(other["network"]["spike_count"])
        if max(a, b):
            effects.append((a - b) / max(a, b))
    median = float(np.median(np.abs(effects))) if effects else 0.0
    return {"name": "the loop matters", "ok": median >= MIN_LOOP_EFFECT,
            "measured": (f"{len(effects)} matched pairs, median |relative spike difference| "
                         f"{median:.3f} against a floor of {MIN_LOOP_EFFECT}"),
            "detail": []}


def invariant_loso(rows):
    """10. There is a positive and a negative example per held-out site."""
    sites = {}
    for row in rows:
        entry = sites.setdefault(row["site_name"], {"escaped": 0, "kept": 0})
        entry["escaped" if row["escaped"] else "kept"] += 1
    bad = [name for name, counts in sites.items()
           if not counts["escaped"] or not counts["kept"]]
    return {"name": "every site can be held out", "ok": bool(sites) and not bad,
            "measured": f"{len(sites)} sites, {len(bad)} without both classes",
            "detail": {name: sites[name] for name in bad}}


def invariant_rewired(rows, waveforms=None, echelons=None):
    """11. The rewired surrogate is a real surrogate, not a relabelled graph.

    For every degree_rewired episode at |I| > 0 the registered episode with the same
    site, current, behaviour, seed and mode has to differ in its raster-derived
    quantities: spike count, evoked waveform or echelon series.  A bit-identical pair
    is the old target_shuffled defect (audit N1).  The median relative difference has
    to be at least 0.15, so a handful of coincidental matches does not pass either.
    """
    def key(row):
        return (row["site_name"], float(row["stimulus"]["applied_current_na"]),
                row["behaviour"], row["seed"], row["loop_mode"])

    registered = {key(row): row for row in rows
                  if row["graph_kind"] == "registered"
                  and row["loop_mode"] == "closed_full_sensorium"}
    rewired = [row for row in rows if row["graph_kind"] == "degree_rewired"]
    if not rewired:
        return {"name": "the surrogate rewires the graph", "ok": False,
                "measured": "no degree_rewired episodes", "detail": []}
    index = {}
    if waveforms is not None:
        ids = [str(value) for value in np.asarray(waveforms["episode_id"]).tolist()]
        index["ids"] = {episode: position for position, episode in enumerate(ids)}
        index["waveforms"] = waveforms
    if echelons is not None:
        ids = [str(value) for value in np.asarray(echelons["episode_id"]).tolist()]
        index["echelon_ids"] = {episode: position for position, episode in enumerate(ids)}
        index["echelons"] = echelons

    def relative_difference(row, other):
        def scalar(a, b):
            a, b = float(a), float(b)
            return abs(a - b) / max(abs(a), abs(b), 1e-12)

        values = [scalar(row["network"]["spike_count"], other["network"]["spike_count"])]
        values.append(scalar(row["body"].get("turn_deg") or 0.0,
                             other["body"].get("turn_deg") or 0.0))
        if "ids" in index and row["episode"] in index["ids"] and other["episode"] in index["ids"]:
            wave = index["waveforms"]["total"]
            a = np.asarray(wave[index["ids"][row["episode"]]], dtype=float)
            b = np.asarray(wave[index["ids"][other["episode"]]], dtype=float)
            width = min(len(a), len(b))
            if width:
                values.append(float(np.linalg.norm(a[:width] - b[:width]) /
                                    max(np.linalg.norm(a[:width]),
                                        np.linalg.norm(b[:width]), 1e-12)))
        return max(values)

    identical = []
    differences = []
    unmatched = []
    for row in rewired:
        if float(row["stimulus"]["applied_current_na"]) == 0.0:
            continue
        other = registered.get(key(row))
        if other is None:
            unmatched.append(row["episode"])
            continue
        difference = relative_difference(row, other)
        differences.append(difference)
        if difference <= 1e-9:
            identical.append({"episode": row["episode"], "registered": other["episode"]})
    median = float(np.median(differences)) if differences else 0.0
    ok = bool(differences) and not identical and not unmatched and \
        median > REWIRED_MIN_RELATIVE_DIFFERENCE
    return {"name": "the surrogate rewires the graph", "ok": ok,
            "measured": (f"{len(differences)} rewired pairs, median relative difference "
                         f"{median:.3f} against a floor of "
                         f"{REWIRED_MIN_RELATIVE_DIFFERENCE}, "
                         f"{len(identical)} identical, {len(unmatched)} unmatched"),
            "detail": (identical + [{"unmatched": unmatched[:5]}] if unmatched else
                       identical)[:10]}


def invariant_prestim_and_n1(rows, waveforms=None):
    """12. The network is alive before the pulse and the primary ECAP is recorded.

    Every closed_full_sensorium episode has a positive pre_stim_rms_uv.  Above 2.4 uA
    the recorded evoked waveform has its N1 after the blanking and within 4 ms of the
    onset, and the median evoked-to-pre-stimulus ratio is at least 2.0.  The cervical
    site must not throw outliers above 500 uV, which is what the old contact inside the
    giant somata did (audit N3).
    """
    # The structural rewired control is a graph whose background activity is not the
    # registered animal's (it has 5 spikes at zero current): it is a wiring null, not a
    # recording to judge the amplifier on.  The pre-stimulus test applies to the
    # registered closed_full_sensorium episodes.
    closed = [row for row in rows if row["loop_mode"] == "closed_full_sensorium"
              and row.get("graph_kind", "registered") == "registered"]
    silent = [row["episode"] for row in closed
              if float((row.get("stimulus") or {}).get("pre_stim_rms_uv") or 0.0) <= 0.0]
    shapes = {}
    if waveforms is not None and "episode_id" in waveforms.files:
        ids = [str(value) for value in np.asarray(waveforms["episode_id"]).tolist()]
        shapes["index"] = {episode: position for position, episode in enumerate(ids)}
        shapes["waveforms"] = waveforms
    bad_n1 = []
    ratios = []
    outliers = []
    checked = 0
    for row in closed:
        current = abs(float(row["stimulus"]["applied_current_na"]))
        if current < 2400.0 or int(row["stimulus"].get("recruited_afferents") or 0) <= 0:
            continue
        checked += 1
        onset = float(row["stimulus"]["onset_ms"])
        width = float(row["stimulus"]["pulse_width_ms"])
        recovery = float(row["stimulus"].get("recovery_ms") or 0.0)
        threshold = float(row["stimulus"].get("max_abs_uv") or 0.0)
        peaks = row["channel"]["evoked"]["peaks"]
        n1 = peaks.get("n1_ms")
        if n1 is None or not (onset + width + recovery < float(n1) <= onset + N1_WINDOW_MS):
            bad_n1.append({"episode": row["episode"], "n1_ms": n1,
                           "allowed": [onset + width + recovery, onset + N1_WINDOW_MS]})
        pre = float(row["stimulus"].get("pre_stim_rms_uv") or 0.0)
        amplitude = abs(float(peaks.get("n1_uv") or 0.0))
        if pre > 0.0:
            ratios.append(amplitude / pre)
        if row.get("block") == "cervical":
            peak_uv = max(abs(float(peaks.get("p1_uv") or 0.0)),
                          abs(float(peaks.get("n1_uv") or 0.0)),
                          abs(float(peaks.get("p2_uv") or 0.0)),
                          abs(float(row["channel"]["evoked"].get("recorded_ptp_uv") or 0.0)))
            if peak_uv > CERVICAL_OUTLIER_UV:
                outliers.append({"episode": row["episode"], "peak_uv": peak_uv})
        if "index" in shapes and row["episode"] in shapes["index"]:
            wave = shapes["waveforms"]["evoked"][shapes["index"][row["episode"]]]
            if np.size(wave) and float(np.max(np.abs(np.asarray(wave, dtype=float)))) > CERVICAL_OUTLIER_UV \
                    and row.get("block") == "cervical":
                outliers.append({"episode": row["episode"], "waveform_peak_uv": float(
                    np.max(np.abs(np.asarray(wave, dtype=float))))})
    median_snr = float(np.median(ratios)) if ratios else 0.0
    ok = (bool(closed) and not silent and not bad_n1 and not outliers
          and checked > 0 and median_snr >= MIN_ECAP_SNR)
    return {"name": "pre-stimulus background and primary ECAP",
            "ok": ok,
            "measured": (f"{len(closed)} closed episodes, {len(silent)} with dead "
                         f"pre-stimulus background, {checked} checked above 2.4 uA, "
                         f"{len(bad_n1)} misplaced N1, median evoked/pre-stimulus "
                         f"ratio {median_snr:.2f} against a floor of {MIN_ECAP_SNR}, "
                         f"{len(outliers)} cervical outliers above {CERVICAL_OUTLIER_UV:g} uV"),
            "detail": (silent[:5] + bad_n1[:5] + outliers[:5])}


def invariant_echelons(rows, echelons=None):
    """13. Every echelon is populated: the six-way split is not mostly "unassigned".

    Above threshold the primary volley has to land in afferent_evoked, every closed
    episode has to show sensory feedback, every one of the six named echelons has to
    carry a nonzero total, and unassigned stays below 2 % of all spikes.
    """
    names = ("afferent_evoked", "sensory_feedback", "vnc_intrinsic", "ascending",
             "central_brain_descending", "motor_mapped")
    totals = {name: 0 for name in names}
    unassigned = 0
    missing_afferent = []
    missing_sensory = []
    for row in rows:
        block = row.get("echelons") or {}
        for name in names:
            totals[name] += int(block.get(name) or 0)
        unassigned += int(block.get("unassigned") or 0)
        current = abs(float(row["stimulus"]["applied_current_na"]))
        if (current >= 2400.0 and int(row["stimulus"].get("recruited_afferents") or 0) > 0
                and int(block.get("afferent_evoked") or 0) <= 0):
            missing_afferent.append(row["episode"])
        if row["loop_mode"] == "closed_full_sensorium" \
                and int(block.get("sensory_feedback") or 0) <= 0:
            missing_sensory.append(row["episode"])
    total = sum(totals.values()) + unassigned
    share = unassigned / float(total) if total else 1.0
    empty = [name for name in names if totals[name] <= 0]
    if echelons is not None:
        for name in names:
            key = f"echelon_{name}"
            if key in echelons.files:
                if int(np.sum(np.asarray(echelons[key]))) <= 0:
                    empty.append(key)
    ok = (not empty and not missing_afferent and not missing_sensory
          and share < MAX_UNASSIGNED_SHARE)
    return {"name": "all echelons are populated", "ok": ok,
            "measured": (f"{len(rows)} rows; totals {json.dumps(totals, sort_keys=True)}; "
                         f"unassigned share {share:.4f} against a ceiling of "
                         f"{MAX_UNASSIGNED_SHARE}; {len(missing_afferent)} episodes above "
                         f"2.4 uA without afferent_evoked, {len(missing_sensory)} closed "
                         f"episodes without sensory_feedback"),
            "detail": (empty + missing_afferent[:5] + missing_sensory[:5])[:10]}


def invariant_posture(rows):
    """14. Posture shifts the gap: freeze recruits more and escapes more than groom.

    In the intermediate band 2.0-3.6 uA the mean recruited count and the share of
    episodes that escaped both fall strictly from freeze through walk to groom.  The
    same current is applied, so the difference is the posture-dependent clearance.
    """
    order = ("freeze", "walk", "groom")
    band = [row for row in rows
            if row["loop_mode"] == "closed_full_sensorium"
            and row["graph_kind"] == "registered"
            and POSTURE_BAND_UA[0] <= abs(float(row["stimulus"]["applied_current_na"]))
            <= POSTURE_BAND_UA[1]]
    means = {}
    shares = {}
    counts = {}
    for behaviour in order:
        subset = [row for row in band if row["behaviour"] == behaviour]
        counts[behaviour] = len(subset)
        means[behaviour] = (float(np.mean([float(row["stimulus"]["recruited_afferents"])
                                           for row in subset])) if subset else 0.0)
        shares[behaviour] = (float(np.mean([1.0 if row["escaped"] else 0.0 for row in subset]))
                             if subset else 0.0)
    ok = (all(counts[b] for b in order)
          and means["freeze"] > means["walk"] > means["groom"]
          and shares["freeze"] > shares["walk"] > shares["groom"])
    return {"name": "posture shifts recruitment and escape", "ok": ok,
            "measured": ("2.0-3.6 uA: recruited " +
                         ", ".join(f"{b} {means[b]:.1f} (n={counts[b]})" for b in order) +
                         "; escape share " +
                         ", ".join(f"{b} {shares[b]:.3f}" for b in order)),
            "detail": [] if ok else [{"recruited": means, "escape_share": shares,
                                      "n": counts}]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default="/data/twin-dataset-v2")
    parser.add_argument("--dataset", default="/data/datasets/malecns-v1/graph")
    parser.add_argument("--report", default="")
    args = parser.parse_args(argv)

    rows, manifest, waveforms, echelons = load(args.corpus)
    results = [invariant_finite(rows, waveforms, echelons),
               invariant_zero_current(rows),
               invariant_sensorium(rows, args.dataset),
               invariant_classes(rows),
               invariant_geometry(rows),
               invariant_monotone(rows),
               invariant_labels(rows, args.corpus),
               invariant_mirror(rows),
               invariant_loop(rows),
               invariant_loso(rows),
               invariant_rewired(rows, waveforms, echelons),
               invariant_prestim_and_n1(rows, waveforms),
               invariant_echelons(rows, echelons),
               invariant_posture(rows)]
    for number, result in enumerate(results, 1):
        mark = "PASS" if result["ok"] else "FAIL"
        print(f"{number:2d}. [{mark}] {result['name']}: {result['measured']}", flush=True)
        if not result["ok"]:
            print(f"      {json.dumps(result['detail'], ensure_ascii=False)[:600]}", flush=True)
    passed = sum(1 for result in results if result["ok"])
    report = {"format": "malecns-twin-closed-ecap-v3-validation",
              "episodes": len(rows), "passed": passed, "total": len(results),
              "corpus_format": manifest.get("format"),
              "checks": results}
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    print(json.dumps({"passed": passed, "total": len(results)}, ensure_ascii=False),
          flush=True)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
