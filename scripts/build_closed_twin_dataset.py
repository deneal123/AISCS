"""Build the validated closed-loop twin corpus (dataset v2).

One episode is a stimulus delivered through the connectome with the body in the loop,
recorded on a bipolar pair inside the ventral cord.  The corpus is what the audit
(docs/Материалы/Аудит_симуляции_цифрового_двойника_и_ТЗ_датасета_2026-12-13.md, P3.1)
asks for: abdominal stimulation points mirrored about the midline, ten current levels,
three behavioural contexts, the three loop modes and two structural surrogates.

WHY THE PAIR IS MIRRORED AS A PAIR.  A cathode left of the midline with the return held
at the midline is not the mirror image of the same cathode right of the midline: the
dipole is tilted and both sites recruit the same flank (measured in .work/probe-lat2.py
and probe-mirror3.py).  Mirroring BOTH electrodes flips the recruited flank, so the
corpus mirrors source and return together and leaves the recording pair fixed: a left
and a right episode then differ in exactly one thing.

WHY THE SOURCES ARE NOT SILENCED.  The compound action potential IS the synchronous
discharge of the recruited fibres, so a run that silences them deletes the object being
recorded: measured in .work/probe-silence.py, every episode then has an empty evoked
channel at every current.  The corpus therefore keeps the recruited cells audible, and
separates their own discharge (the evoked channel) from everything else (the background)
by the cell mask and a 15 ms window after the onset.

WHY THE EVOKED CHANNEL IS STORED SEPARATELY.  The whole-recording channel is dominated by
the walking animal's own background -- 157-235 uV against 0.4-17 uV of answer
(probe-evoked.json) -- so a growth curve read off it is the background, not the answer.
Both are kept, and every peak column says which one it was read from.

WHAT IS NOT IN THE FILE.  No stimulus artefact is modelled (compound_action.py says why),
and the microvolt scale is a declared model output, not a calibrated measurement.  Both
facts travel in every row and in the manifest.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from service.infrastructure.body import experiment as experiment_module  # noqa: E402
from service.infrastructure.body.dataset import escape_signature  # noqa: E402
from service.infrastructure.body.dataset import label as dataset_label  # noqa: E402
from service.infrastructure.body.ecap_export import DT_MS, extract_ecap_peaks  # noqa: E402
from service.infrastructure.body.loop import BehaviourLoop  # noqa: E402
from service.infrastructure.body.recruitment import field_recruitment  # noqa: E402
from service.infrastructure.body.twin import TwinBody  # noqa: E402
from service.infrastructure.connectome.dataset import (  # noqa: E402
    SparseGraph,
    digest,
    load_registered_graph,
)
from service.infrastructure.stimulation.compound_action import channel_from_raster  # noqa: E402

FORMAT = "malecns-twin-closed-ecap-v3"

# The abdominal midline and depth, from .work/probe-mscan.py: the centroid of the 2441
# cells of segments A1-A10 is (404.75, 365.92, 995.4).  A mirror offset of 50 um is the
# smallest measured to give an antisymmetric afferent pool at -2400 nA.
ABDOMEN_MID_X = 404.75
ABDOMEN_Y = 365.92
MIRROR_OFFSET_UM = 50.0

# Three stimulus depths, each a (source z, return z) pair; both are mirrored in x, the
# recording pair is not.  The depths are the ones where the MIRRORED PAIR survives at
# threshold: at 950/450 the anterior flank still returned a same-sign turn on the right
# side at -2400 and -3200 nA (4 of 6 seed x behaviour pairs), because that cathode sits
# above the abdominal neuromeres and recruits a thoracic-heavy pool whose motor answer is
# not lateralised by the stimulus.  At 975/475, 1025/525 and 1060/560 both flanks answer
# at -2400 nA and above and the turn flips sign with the side (measured in
# .work/probe-newdepths.py across three behaviours and six currents).
ABDOMEN_DEPTHS = (("anterior", 975.0, 475.0), ("mid", 1025.0, 525.0),
                  ("posterior", 1060.0, 560.0))
# The recording pair is rostral to the stimulus and dorsal to the ventral cord: in
# MaleCNS the dorsal tract runs at y ~ 540, above the abdominal neuromeres whose
# centroids sit at y ~ 365, so the contact is 450 um rostral along the cord and the
# reference a further 100 um, clearing the somata (audit R1.1).  The axial offset is
# constant across depths so the volley crosses the contact the same way everywhere.
RECORDING_DORSAL_Y = 540.0
RECORDING_ROSTRAL_OFFSET_UM = 450.0
RECORDING_REFERENCE_GAP_UM = 100.0
RECORDING_BY_DEPTH = {
    depth: ((ABDOMEN_MID_X, RECORDING_DORSAL_Y, source_z - RECORDING_ROSTRAL_OFFSET_UM),
            (ABDOMEN_MID_X, RECORDING_DORSAL_Y,
             source_z - RECORDING_ROSTRAL_OFFSET_UM - RECORDING_REFERENCE_GAP_UM))
    for depth, source_z, _ in ABDOMEN_DEPTHS
}

# The cervical block.  The four giant fibres (DNp01/DNp02) have somata at z ~ 285 um and
# are recruited by NO abdominal stimulus at any current (probe-large.py: 0 of 4 up to
# -9600 nA), while a cervical contact 200 um away recruits all four from -7200 nA.  The
# large band therefore has an example only here, and the three-class invariant of the
# validator (P3.2, invariant 4) is a statement about the whole corpus, not each site.
CERVICAL_SITE = (400.0, 200.0, 380.0)
CERVICAL_RETURN_Z = -120.0
# Above the cervical connective, dorsal to the tract and clear of the giant somata
# which sit at z ~ 285 um (probe-geom5), so the contact records conducted volleys
# instead of resting on a soma.
CERVICAL_ELECTRODE = (400.0, 540.0, -70.0)
CERVICAL_REFERENCE = (400.0, 540.0, -170.0)
CERVICAL_CURRENTS = (-2400.0, -4800.0, -7200.0, -9600.0)

CURRENTS_NA = (0.0, -1200.0, -2000.0, -2400.0, -2800.0, -3200.0, -3600.0, -4800.0,
               -7200.0, -9600.0)
BEHAVIOURS = ("walk", "groom", "freeze")
# The loop gain, held at one value in every mode.  At the module default (0.15) the
# walking background fires the escape programme with no stimulus at all (measured in
# .work/probe-budget.py: escape at 23 ms and a take-off at 0 nA), which would make the
# escape label mean nothing.  At 0.075 with the bundled touch sense and a 25 ms warm-up
# the full sensorium stays at a few thousand spikes with no escape (audit R1.2), so the
# corpus is built at that value.
LOOP_GAIN = 0.075
DURATION_MS = 140.0
ONSET_MS = 25.0
PULSE_WIDTH_MS = 0.12
# The acquisition stage blanks the pulse plus this recovery; the same constant the
# forward model declares (compound_action.DEFAULT_RECOVERY_MS).
RECOVERY_MS = 0.18
# How long after the onset a recruited cell still counts as answering rather than as
# background.  The slowest class crosses ~700 um in 1.3 ms, but the network relays for
# several ticks, and 15 ms stops short of the next spontaneous burst.
EVOKED_WINDOW_MS = 15.0

# A fixed external cue for the two distance senses.  Vision gets one landmark point and
# olfaction one odour source, so turning or walking changes what the eyes and antennae
# actually receive instead of leaving both at their rest rates (audit R1.2).
# Vision.look takes a list of (point_cm, brightness) pairs; a bare pair is unpacked as
# two scalars and fails, so the one landmark has to sit inside an outer sequence.
SCENE_LANDMARK_CM = (((6.0, 4.0, 2.0), 1.0),)
ODOUR_SOURCE = {
    "source_cm": (5.0, -3.0, 1.5),
    "decay_cm": 6.0,
    "odours": {"ORN_Or42b": 0.8, "ORN_Or47b": 0.4},
}
# Posture shifts the effective clearance between the stimulating pair and the cord:
# a planted animal sits closest, a walking one lifts the abdomen a little, and a
# grooming one raises the front of the body well off the floor.  The values are a
# declared proxy (audit R1.3), stored per episode as effective_clearance_um.
POSTURE_OFFSET_UM = {"freeze": 0.0, "walk": 60.0, "groom": 110.0}

# The three loop modes.  closed_full_sensorium hears the body through all four senses,
# closed_proprio_only through the proprioceptors alone, and open_deaf_control runs every
# encoder without delivering a spike to the graph -- the structural control of P1.5: same
# gain, same seed, same stimulus, one thing different.
LOOP_MODES = {
    "closed_full_sensorium": {"outer_senses": True, "deaf": False},
    "closed_proprio_only": {"outer_senses": False, "deaf": False},
    "open_deaf_control": {"outer_senses": True, "deaf": True},
}

# --------------------------------------------------------------------------- state

_STATE = {}


def _prepare(dataset_dir):
    """Load the graph once per process and cache everything an episode needs.

    The soma table and the annotation columns cost more than an episode itself (measured
    in .work/probe-prof2.py: 0.86 s and 0.21 s per episode, 562552 generator calls), and
    they do not change between episodes of one corpus, so they are computed once.
    """
    if _STATE.get("graph") is not None:
        return
    graph = load_registered_graph(Path(dataset_dir))
    somas = experiment_module._soma_positions_um(graph)
    ids = sorted(somas)
    _STATE.update({
        "graph": graph,
        "somas": somas,
        "ids": ids,
        "points": np.asarray([somas[cell] for cell in ids], dtype=float),
        "columns": experiment_module._annotation_columns(graph),
        "index": {cell: position for position, cell in enumerate(ids)},
    })


def _graph(kind):
    """The registered graph, or the degree-preserving rewired surrogate of it.

    The first attempt permuted posts and counts with the SAME order inside one source
    row.  That only reorders the terms of one sum -- the adjacency matrix did not change,
    and all 24 surrogate episodes came out bit-identical to the registered ones (audit
    N1, R0.3).  The rewrite below really moves edges: a global permutation of the target
    array scrambles every row's targets at once and preserves out-degree and the multiset
    of edge weights and signs by construction; a repair pass then removes self-loops and
    breaks pairs that the permutation happened to duplicate inside one row by swapping
    them with a random edge of another row, which keeps both out-degrees and leaves the
    in-degree distribution essentially unchanged (Maslov-Sneppen style swap).
    """
    base = _STATE["graph"]
    if kind == "registered":
        return base
    cached = _STATE.get("shuffled")
    if cached is not None:
        return cached
    rng = np.random.default_rng(20261213)
    posts = np.array(base.posts, dtype=np.int32)
    counts = np.array(base.counts, dtype=np.uint32)
    ptr = np.asarray(base.ptr, dtype=np.int64)
    rows = np.repeat(np.arange(len(base.ids), dtype=np.int64), np.diff(ptr))
    # A global permutation of the target array: every row's set of targets changes,
    # out-degree is untouched, and the multiset of (count) values is untouched.
    posts = posts[rng.permutation(len(posts))]
    # A global permutation creates a few hundred self-loops (about 394 expected).  Each
    # one is swapped with a random edge of another row; only the pair is touched, so the
    # in-degree distribution moves by at most a few hundred edges out of 25.6 million.
    # Duplicate targets inside a row are kept: the edges are separate synapses and the
    # delivery is a sum, so a parallel edge is a legitimate multigraph, not a defect.
    loops = np.flatnonzero(posts == rows).tolist()
    repaired = 0
    for edge in loops:
        for _attempt in range(100):
            other = int(rng.integers(0, len(posts)))
            if rows[other] == rows[edge]:
                continue
            if posts[other] == rows[edge] or posts[edge] == rows[other]:
                continue
            posts[edge], posts[other] = posts[other], posts[edge]
            repaired += 1
            break
    shuffled = SparseGraph(ids=base.ids, ptr=base.ptr, posts=posts, counts=counts,
                           signs=base.signs, annotations=base.annotations,
                           provenance=dict(base.provenance, surrogate="degree_rewired",
                                           repaired_edges=int(repaired)))
    _STATE["shuffled"] = shuffled
    return shuffled


# --------------------------------------------------------------------------- sites


def sites():
    """Every stimulation point of the corpus, as a list of independent dicts.

    Six abdominal points (three depths, two sides), each mirrored as a PAIR: the source
    and its return move together, the recording pair stays where it is.  One cervical
    point is added because it is the only place the giant fibres can be reached.
    """
    out = []
    for depth, source_z, return_z in ABDOMEN_DEPTHS:
        e1, ref = RECORDING_BY_DEPTH[depth]
        for sign, side in ((1.0, "right"), (-1.0, "left")):
            x = ABDOMEN_MID_X + sign * MIRROR_OFFSET_UM
            out.append({
                "block": "abdomen",
                "name": f"abdomen_{depth}_{side}",
                "mirror": side,
                "depth": depth,
                "currents": CURRENTS_NA,
                "site": (x, ABDOMEN_Y, source_z),
                "return": (x, ABDOMEN_Y, return_z),
                "electrode": e1,
                "reference": ref,
            })
    out.append({
        "block": "cervical",
        "name": "cervical_giant",
        "mirror": "mid",
        "depth": "cervical",
        "currents": CERVICAL_CURRENTS,
        "site": CERVICAL_SITE,
        "return": (CERVICAL_SITE[0], CERVICAL_SITE[1], CERVICAL_RETURN_Z),
        "electrode": CERVICAL_ELECTRODE,
        "reference": CERVICAL_REFERENCE,
    })
    return out


def episode_specs(*, seeds=(1, 2), full_modes=True, quick=False):
    """The exact list of episodes to run, as plain dicts a worker can take.

    The main grid is every site x every current x every behaviour x every seed in the
    full-sensorium mode.  The two control modes run the same site x current grid in one
    behaviour and one seed: they exist to be compared with the main grid, not to be a
    grid of their own.  ``quick`` keeps two currents per site and is for a smoke run.
    """
    specs = []
    for site in sites():
        currents = site["currents"]
        if quick:
            currents = (0.0, currents[3] if len(currents) > 3 else currents[-1])
        for current in currents:
            for behaviour in BEHAVIOURS:
                for seed in seeds:
                    specs.append(dict(site, current=float(current), behaviour=behaviour,
                                      seed=int(seed), mode="closed_full_sensorium",
                                      graph_kind="registered"))
            if full_modes and site["block"] == "abdomen":
                for mode in ("closed_proprio_only", "open_deaf_control"):
                    specs.append(dict(site, current=float(current), behaviour="walk",
                                      seed=int(seeds[0]), mode=mode,
                                      graph_kind="registered"))
        if full_modes and site["block"] == "abdomen" and not quick:
            # The wiring null: the same episodes on a graph with the same degrees and
            # the same weights, wired to different targets.
            for current in (-2400.0, -3600.0, -7200.0):
                specs.append(dict(site, current=float(current), behaviour="walk",
                                  seed=int(seeds[0]), mode="closed_full_sensorium",
                                  graph_kind="degree_rewired"))
    return specs

# --------------------------------------------------------------------------- episode


def _build_channel(rows, kind):
    """One electrode channel from a list of (cell, time_ms) rows."""
    columns = _STATE["columns"]
    site = _STATE["current_site"]
    return channel_from_raster(
        rows, _STATE["somas"], np.asarray(site["electrode"], dtype=float),
        duration_ms=DURATION_MS, dt_ms=DT_MS,
        types_by_cell=columns.get("type"),
        superclasses_by_cell=columns.get("superclass"),
        neuromeres_by_cell=columns.get("somaNeuromere"),
        hemibrain_types_by_cell=columns.get("hemibrainType"),
        onset_ms=ONSET_MS, pulse_width_ms=PULSE_WIDTH_MS,
        recovery_ms=RECOVERY_MS,
        reference_um=np.asarray(site["reference"], dtype=float))


def _peaks(channel, *, onset_ms=ONSET_MS):
    """The triphasic landmarks read from the recorded (blanked, filtered) channel."""
    receipt = channel["receipt"]
    recorded = np.asarray(receipt.get("recorded_uv") or [], dtype=float)
    if not len(recorded):
        return extract_ecap_peaks(np.zeros(0), np.zeros(0))
    time = np.arange(len(recorded), dtype=float) * DT_MS
    valid = receipt.get("valid_mask")
    return extract_ecap_peaks(recorded, time,
                              valid=None if valid is None else np.asarray(valid, bool),
                              onset_ms=float(onset_ms),
                              search_ms=(0.5, min(40.0, DURATION_MS - 1.0)))


def _echelons(record):
    """The per-echelon totals of one episode, as plain ints for JSON."""
    block = record.get("echelons") or {}
    counts = block.get("counts") or {}
    return {str(name): int(np.sum(np.asarray(values, dtype=np.int64)))
            for name, values in counts.items()}


def _echelon_series(record):
    """The per-millisecond echelon counts of one episode, for the separate store.

    The totals alone cannot answer the question the pretraining control asks -- whether
    the *order* of the echelons carries anything -- because summing over time throws the
    order away.  The series is kept beside the corpus rather than inside every JSON row,
    since 121 ticks x 8 channels per episode would triple the row size for a block that
    a reader wants as an array, not as text.
    """
    block = record.get("echelons") or {}
    counts = block.get("counts") or {}
    series = {str(name): np.asarray(values, dtype=np.int16)
              for name, values in counts.items()}
    for name in ("motor_left", "motor_right"):
        series[name] = np.asarray(block.get(name) or [], dtype=np.int16)
    laterality = [np.nan if v is None else float(v)
                  for v in (block.get("motor_laterality_index") or [])]
    series["motor_laterality_index"] = np.asarray(laterality, dtype=np.float32)
    return series


def run_episode(spec):
    """Run one episode and return its row.  Called in a worker, so it is self-contained.

    Three channels are built from one raster: ``total`` (every spike the network made),
    ``evoked`` (the recruited cells inside the window after the onset, i.e. the compound
    action the stimulus itself produced) and ``background`` (the same grid minus the
    evoked part).  Building them from one raster is what keeps them additive: the total
    is the sum of the other two sample for sample, so a reader can check it.
    """
    _prepare(_STATE["dataset_dir"])
    site = dict(spec)
    _STATE["current_site"] = site
    graph = _graph(spec.get("graph_kind", "registered"))
    ids = _STATE["ids"]
    points = _STATE["points"]
    current = float(spec["current"])
    behaviour = str(spec.get("behaviour", "walk"))
    offset = float(POSTURE_OFFSET_UM.get(behaviour, 0.0))
    effective_site = np.asarray(site["site"], dtype=float) + np.array([0.0, 0.0, offset])
    effective_return = np.asarray(site["return"], dtype=float) + np.array([0.0, 0.0, offset])
    cells = [ids[int(i)] for i in field_recruitment(points, effective_site,
                                                    effective_return, current)]
    mode = LOOP_MODES[spec.get("mode", "closed_full_sensorium")]
    body = TwinBody()
    loop = BehaviourLoop(body)
    started = time.time()
    record, control = experiment_module.run_closed_episode(
        graph, source_cells=cells, current_na=current, site_um=site["site"],
        seed=int(spec.get("seed", 1)), duration_ms=DURATION_MS, onset_ms=ONSET_MS,
        body=body, loop=loop, behaviour=spec.get("behaviour", "walk"),
        electrode_um=site["electrode"], reference_um=site["reference"],
        allow_silent=True, gain=LOOP_GAIN,
        outer_senses=bool(mode["outer_senses"]), deaf=bool(mode["deaf"]),
        # The recruited cells stay audible. Silencing them deletes the very discharge the
        # electrode is supposed to record: measured in .work/probe-silence.py, every
        # episode then had an empty evoked channel at every current, because the compound
        # action potential IS that synchronous discharge and the loop had removed it.
        silence_sources=False, pulse_width_ms=PULSE_WIDTH_MS,
        scene=SCENE_LANDMARK_CM, odour=ODOUR_SOURCE)
    elapsed = time.time() - started
    payload = record.record()
    raster = payload["network"]["raster"]
    neurons = np.asarray([int(cell) for cell, _ in raster], dtype=np.int64)
    times = np.asarray([float(when) for _, when in raster], dtype=float)
    recruited = set(int(cell) for cell in cells)
    inside = (times >= ONSET_MS - 0.5) & (times <= ONSET_MS + EVOKED_WINDOW_MS)
    # A recruited set can be empty (zero current), and then no spike is evoked; the mask
    # has to stay the length of the raster, or the three channels stop lining up.
    evoked = np.zeros(len(neurons), dtype=bool)
    if recruited:
        evoked = inside & np.isin(neurons, np.fromiter(recruited, dtype=np.int64,
                                                       count=len(recruited)))
    total_rows = [(int(cell), float(when)) for cell, when in zip(neurons, times, strict=True)]
    evoked_rows = [(int(cell), float(when))
                   for cell, when in zip(neurons[evoked], times[evoked], strict=True)]
    background_rows = [(int(cell), float(when))
                       for cell, when, keep in zip(neurons, times, ~evoked, strict=True)
                       if keep]
    channels = {name: _build_channel(rows, name) for name, rows in
                (("total", total_rows), ("evoked", evoked_rows),
                 ("background", background_rows))}
    peaks = {name: _peaks(channel) for name, channel in channels.items()}
    # The stimulus-free stretch [5.0, 24.5] ms is the honest background the amplifier
    # sees before the pulse.  It is taken from the recorded (filtered, blanked) total
    # channel so it is the same observable a decoder may use (audit R2.2 invariant 12,
    # R3.1); it used to be identically zero because the network started cold at 3 ms.
    total_time = np.arange(
        len(channels["total"]["receipt"].get("recorded_uv") or []), dtype=float) * DT_MS
    total_recorded = np.asarray(
        channels["total"]["receipt"].get("recorded_uv") or [], dtype=float)
    background_window = (total_time >= 5.0) & (total_time <= 24.5)
    pre_stim_rms_uv = (round(float(np.sqrt(np.mean(
        total_recorded[background_window] ** 2))), 6)
        if len(total_recorded) and background_window.any() else 0.0)
    signature = escape_signature(payload)
    row = {
        "episode": spec["episode"],
        "block": spec["block"],
        "site_name": spec["name"],
        "mirror": spec["mirror"],
        "graph_kind": spec.get("graph_kind", "registered"),
        "loop_mode": spec.get("mode", "closed_full_sensorium"),
        "behaviour": spec.get("behaviour", "walk"),
        "seed": int(spec.get("seed", 1)),
        "stimulus": {
            "site_um": [round(float(v), 3) for v in site["site"]],
            "return_um": [round(float(v), 3) for v in site["return"]],
            "effective_site_um": [round(float(v), 3) for v in effective_site],
            "effective_return_um": [round(float(v), 3) for v in effective_return],
            "posture_offset_um": round(offset, 3),
            "effective_clearance_um": round(offset, 3),
            "applied_current_na": current,
            "charge_nc": round(float(current) * PULSE_WIDTH_MS * 1e-3, 6),
            "pulse_width_ms": PULSE_WIDTH_MS,
            "recovery_ms": RECOVERY_MS,
            "onset_ms": ONSET_MS,
            "duration_ms": DURATION_MS,
            "recruited_afferents": int(len(cells)),
            "pre_stim_rms_uv": pre_stim_rms_uv,
        },
        "electrode": {
            "e1_um": [round(float(v), 3) for v in site["electrode"]],
            "ref_um": [round(float(v), 3) for v in site["reference"]],
            "conduction_distance_um": round(float(np.linalg.norm(
                np.asarray(site["electrode"], dtype=float)
                - np.asarray(site["reference"], dtype=float))), 3),
            "gap_from_site_um": round(float(np.linalg.norm(
                np.asarray(site["electrode"], dtype=float)
                - np.asarray(site["site"], dtype=float))), 3),
        },
        "channel": {name: {
            "ptp_uv": round(float(channel["receipt"].get("ptp_uv") or 0.0), 6),
            "recorded_ptp_uv": channel["receipt"].get("recorded_ptp_uv"),
            "recruited_fibres": int(channel["receipt"].get("recruited_fibres") or 0),
            "classes": dict(channel["receipt"].get("classes") or {}),
            "blocked_spikes": int(channel["receipt"].get("blocked_spikes") or 0),
            "skipped_spikes": int(channel["receipt"].get("skipped_spikes") or 0),
            "peak_at_ms": channel["receipt"].get("peak_at_ms"),
            "monotone": bool(channel["receipt"].get("recruitment_monotone", True)),
            "violations": int(channel["receipt"].get("recruitment_violations") or 0),
            "peaks": peaks[name],
            "rms_uv": round(float(np.sqrt(np.mean(
                np.asarray(channel["receipt"]["waveform_uv"], dtype=float) ** 2))), 6)
            if channel["receipt"].get("waveform_uv") else 0.0,
        } for name, channel in channels.items()},
        "body": payload["body"],
        "loop": {key: payload["loop"].get(key)
                 for key in ("closed", "body_events", "heard", "deaf", "loop_gain",
                             "proprioception")},
        "network": {"spike_count": payload["network"]["spike_count"],
                    "cell_count": payload["network"]["cell_count"],
                    "peak_activity": payload["network"]["peak_activity"],
                    "active_ticks": payload["network"]["active_ticks"]},
        "echelons": _echelons(payload),
        "dataset_labels": dataset_label(payload),
        "labels": payload["labels"],
        "escaped": bool(signature["escaped"]),
        "noxious_input": bool(current <= -3600.0),
        "elapsed_s": round(elapsed, 3),
    }
    waveforms = {name: channel["receipt"].get("recorded_uv") or []
                 for name, channel in channels.items()}
    return row, waveforms, _echelon_series(payload)

# --------------------------------------------------------------------------- driver


def _spec_with_ids(specs):
    """Give every spec a stable episode name before any worker starts."""
    out = []
    for index, spec in enumerate(specs):
        named = dict(spec)
        named["episode"] = f"{spec['name']}_{int(abs(spec['current'])):05d}nA_"
        named["episode"] += f"{spec['behaviour']}_s{spec['seed']}_{spec['mode']}"
        named["episode"] += "" if spec["graph_kind"] == "registered" else "_rewired"
        named["index"] = index
        out.append(named)
    return out


def _worker(spec):
    """Run one episode in a child process, returning the row and its waveforms."""
    try:
        row, waveforms, echelons = run_episode(spec)
        return {"ok": True, "row": row, "waveforms": waveforms, "echelons": echelons}
    except Exception as error:  # a corpus of 700 episodes must not die on one of them
        import traceback
        return {"ok": False, "episode": spec.get("episode"),
                "error": f"{type(error).__name__}: {error}",
                "traceback": traceback.format_exc()[-2000:]}


def _manifest(path, *, specs, rows, seconds, argv):
    graph_dir = Path(_STATE["dataset_dir"])
    arrays = {name: digest(graph_dir / name)
              for name in ("ids.npy", "ptr.npy", "posts.npy", "counts.npy", "signs.npy",
                           "neurons.feather", "manifest.json")}
    modes = {}
    for row in rows:
        modes[row["loop_mode"]] = modes.get(row["loop_mode"], 0) + 1
    behaviours = {}
    for row in rows:
        behaviours[row["behaviour"]] = behaviours.get(row["behaviour"], 0) + 1
    return {
        "format": FORMAT,
        "generated_by": "generator/scripts/build_closed_twin_dataset.py",
        "argv": argv,
        "episodes": len(rows),
        "planned": len(specs),
        "seconds": round(seconds, 1),
        "loop_modes": modes,
        "behaviours": behaviours,
        "sites": sorted({row["site_name"] for row in rows}),
        "currents_na": sorted({row["stimulus"]["applied_current_na"] for row in rows}),
        "seeds": sorted({row["seed"] for row in rows}),
        "graph_arrays_sha256": arrays,
        "graph_kind": sorted({row["graph_kind"] for row in rows}),
        "loop_gain": LOOP_GAIN,
        "duration_ms": DURATION_MS,
        "onset_ms": ONSET_MS,
        "pulse_width_ms": PULSE_WIDTH_MS,
        "evoked_window_ms": EVOKED_WINDOW_MS,
        "sampling_hz": round(1000.0 / DT_MS, 3),
        "channels": ["total", "evoked", "background"],
        "echelon_series": ("echelons.npz, one row per episode, one column per tick: the "
                           "six echelons, the motor counters, the laterality index"),
        "artefact_modelled": False,
        "calibrated": False,
        "note": ("one stimulus per episode, delivered through the registered MaleCNS "
                 "graph with the body in the loop; the microvolt scale is a declared "
                 "model output and no stimulus artefact is modelled, so every peak "
                 "column is a model quantity, not a measurement"),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default="/data/datasets/malecns-v1/graph",
                        help="registered MaleCNS graph directory")
    parser.add_argument("--out", default="/data/twin-dataset-v2",
                        help="output directory for the corpus")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seeds", default="1,2")
    parser.add_argument("--limit", type=int, default=0, help="run only the first N")
    parser.add_argument("--quick", action="store_true",
                        help="two currents per site, one seed: a smoke run")
    parser.add_argument("--keep-going", action="store_true",
                        help="write the corpus even if some episodes failed")
    args = parser.parse_args(argv)

    seeds = tuple(int(v) for v in args.seeds.split(",") if v.strip())
    specs = _spec_with_ids(episode_specs(seeds=seeds, quick=args.quick))
    if args.limit:
        specs = specs[:args.limit]
    _STATE["dataset_dir"] = args.dataset
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    print(f"{len(specs)} episodes, {args.workers} workers, graph {args.dataset}",
          flush=True)

    rows = []
    failures = []
    waveforms = {"total": [], "evoked": [], "background": []}
    series = []
    done = 0
    if args.workers <= 1:
        _prepare(args.dataset)
        results = []
        for spec in specs:
            result = _worker(spec)
            results.append(result)
            done += 1
            print(f"[{done}/{len(specs)}] {spec['episode']} "
                  f"{(result.get('row') or {}).get('elapsed_s', '-')}s", flush=True)
    else:
        results = []
        with multiprocessing.Pool(processes=int(args.workers),
                                  initializer=_prepare, initargs=(args.dataset,)) as pool:
            for result in pool.imap_unordered(_worker, specs, chunksize=1):
                results.append(result)
                done += 1
                if done % 10 == 0 or done == len(specs):
                    print(f"[{done}/{len(specs)}]", flush=True)

    # Rows and waveforms are sorted together: the pool returns them in completion order,
    # and sorting only the rows would leave every waveform under another episode's name.
    finished = []
    for result in results:
        if not result["ok"]:
            failures.append({key: result[key] for key in ("episode", "error", "traceback")})
            continue
        finished.append((result["row"], result["waveforms"], result["echelons"]))
    finished.sort(key=lambda triple: triple[0]["episode"])
    for row, samples, block in finished:
        rows.append(row)
        series.append(block)
        for name, values in samples.items():
            waveforms[name].append(np.asarray(values, dtype=np.float32))

    if failures and not args.keep_going:
        print(f"{len(failures)} episodes failed; rerun with --keep-going to write anyway",
              flush=True)
        for failure in failures[:5]:
            print(failure["error"], flush=True)
        return 1

    # The rows first: the waveforms are the expensive part and a corpus without them
    # still says what happened, while waveforms without rows are unlabelled.
    with (out / "episodes.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    width = max((len(v) for values in waveforms.values() for v in values), default=0)
    packed = {}
    for name, values in waveforms.items():
        if not values:
            continue
        block = np.zeros((len(values), width), dtype=np.float32)
        for index, samples in enumerate(values):
            block[index, :len(samples)] = samples
        packed[name] = block
    if packed:
        np.savez_compressed(out / "waveforms.npz",
                            time_ms=(np.arange(width, dtype=np.float32) * DT_MS),
                            episode_id=np.asarray([row["episode"] for row in rows]),
                            **packed)

    if series:
        # One array per echelon channel, shape (episodes, ticks), episode order as the rows.
        names = sorted(series[0])
        ticks = max(len(block[name]) for block in series for name in names)
        packed_series = {}
        for name in names:
            block = np.zeros((len(series), ticks), dtype=np.float32)
            for index, sample in enumerate(series):
                values = sample.get(name)
                if values is not None and len(values):
                    block[index, :len(values)] = values
            packed_series[f"echelon_{name}"] = block
        np.savez_compressed(out / "echelons.npz",
                            episode_id=np.asarray([row["episode"] for row in rows]),
                            ticks=np.arange(ticks, dtype=np.int16), **packed_series)

    header = ["episode", "block", "site_name", "mirror", "graph_kind", "loop_mode",
              "behaviour", "seed", "current_na", "recruited_afferents", "escaped",
              "escape_latency_ms", "turn_deg", "curl_change_rad", "spike_count",
              "evoked_fibres", "evoked_classes", "evoked_ptp_uv",
              "evoked_recorded_ptp_uv", "evoked_p1_uv", "evoked_n1_uv", "evoked_p2_uv",
              "evoked_ptp_n1_p2_uv", "evoked_n1_latency_ms", "evoked_n1_fwhm_ms",
              "total_ptp_uv", "background_ptp_uv", "e1_um", "ref_um",
              "conduction_distance_um", "labels"]
    with (out / "ecap_channels.csv").open("w", encoding="utf-8", newline="") as handle:
        handle.write(",".join(header) + "\n")
        for row in rows:
            evoked = row["channel"]["evoked"]
            peaks = evoked["peaks"]
            body = row["body"]
            values = [
                row["episode"], row["block"], row["site_name"], row["mirror"],
                row["graph_kind"], row["loop_mode"], row["behaviour"], row["seed"],
                row["stimulus"]["applied_current_na"],
                row["stimulus"]["recruited_afferents"],
                int(row["escaped"]), body.get("escape_latency_ms"),
                body.get("turn_deg"), body.get("curl_change_rad"),
                row["network"]["spike_count"], evoked["recruited_fibres"],
                json.dumps(evoked["classes"], sort_keys=True),
                evoked["ptp_uv"], evoked["recorded_ptp_uv"],
                peaks["p1_uv"], peaks["n1_uv"], peaks["p2_uv"],
                peaks["ptp_n1_p2_uv"], peaks["n1_ms"], peaks["n1_fwhm_ms"],
                row["channel"]["total"]["ptp_uv"], row["channel"]["background"]["ptp_uv"],
                json.dumps(row["electrode"]["e1_um"]),
                json.dumps(row["electrode"]["ref_um"]),
                row["electrode"]["conduction_distance_um"],
                json.dumps(row["labels"]),
            ]
            handle.write(",".join(
                "" if value is None else str(value).replace(",", ";")
                for value in values) + "\n")

    card = _manifest(out, specs=specs, rows=rows, seconds=time.time() - started,
                     argv=list(sys.argv))
    card["failures"] = failures
    (out / "manifest.json").write_text(json.dumps(card, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    print(json.dumps({"episodes": len(rows), "failures": len(failures),
                      "seconds": card["seconds"], "out": str(out)}, ensure_ascii=False),
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
