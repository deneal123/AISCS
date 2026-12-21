"""The two corpus scripts, checked where they can be checked without the graph.

The corpus itself is built in the container against the registered MaleCNS graph; what can
be pinned here is the part that decides WHAT gets run and HOW the surrogate is made, because
both are places where a plausible-looking corpus can be wrong in a way no invariant notices.
"""

import numpy as np

from scripts.build_closed_twin_dataset import (
    _STATE,
    ABDOMEN_MID_X,
    CURRENTS_NA,
    LOOP_GAIN,
    LOOP_MODES,
    MIRROR_OFFSET_UM,
    _graph,
    _spec_with_ids,
    episode_specs,
    sites,
)
from scripts.validate_closed_twin_dataset import (
    invariant_classes,
    invariant_echelons,
    invariant_geometry,
    invariant_labels,
    invariant_loso,
    invariant_mirror,
    invariant_monotone,
    invariant_posture,
    invariant_prestim_and_n1,
    invariant_rewired,
    invariant_zero_current,
)
from service.infrastructure.connectome.dataset import SparseGraph


def test_the_mirror_pair_moves_both_electrodes_and_leaves_the_recording():
    points = sites()
    paired = [p for p in points if p["mirror"] in ("left", "right")]
    assert len(paired) == 6
    for depth in ("anterior", "mid", "posterior"):
        left = next(p for p in paired if p["depth"] == depth and p["mirror"] == "left")
        right = next(p for p in paired if p["depth"] == depth and p["mirror"] == "right")
        # The source and its return are mirrored together: a pair that moved only the
        # cathode would tilt the dipole and recruit the same flank twice.
        assert left["site"][0] == right["site"][0] * -1 + 2 * ABDOMEN_MID_X
        assert left["return"][0] == right["return"][0] * -1 + 2 * ABDOMEN_MID_X
        assert left["site"][0] == ABDOMEN_MID_X - MIRROR_OFFSET_UM
        assert right["site"][0] == ABDOMEN_MID_X + MIRROR_OFFSET_UM
        # Everything else is the same, or the pair would differ in two things.
        assert left["return"][1:] == right["return"][1:]
        assert left["site"][1:] == right["site"][1:]
        assert left["electrode"] == right["electrode"]
        assert left["reference"] == right["reference"]


def test_the_cervical_block_is_the_only_place_the_giant_band_can_appear():
    points = sites()
    cervical = [p for p in points if p["block"] == "cervical"]
    assert len(cervical) == 1
    assert cervical[0]["mirror"] == "mid"
    assert max(cervical[0]["currents"]) == -2400.0
    assert min(cervical[0]["currents"]) == -9600.0
    assert cervical[0]["site"][2] < 500.0


def test_the_episode_grid_is_complete_and_every_name_is_unique():
    specs = _spec_with_ids(episode_specs(seeds=(1, 2)))
    assert len(specs) == 522
    assert len({spec["episode"] for spec in specs}) == len(specs)
    abdomen = [s for s in specs if s["block"] == "abdomen"]
    # Six abdominal points x ten currents x three behaviours x two seeds.
    main = [s for s in abdomen if s["mode"] == "closed_full_sensorium"
            and s["graph_kind"] == "registered"]
    assert len(main) == 6 * len(CURRENTS_NA) * 3 * 2
    # Two control modes, one behaviour and one seed each.
    for mode in ("closed_proprio_only", "open_deaf_control"):
        assert len([s for s in abdomen if s["mode"] == mode]) == 6 * len(CURRENTS_NA)
    assert len([s for s in abdomen if s["graph_kind"] == "degree_rewired"]) == 6 * 3


def test_the_surrogate_keeps_degrees_and_weights_and_changes_targets():
    ids = np.arange(6, dtype=np.int64)
    ptr = np.asarray([0, 3, 5, 8, 9, 12, 15], dtype=np.int64)
    posts = np.asarray([1, 2, 3, 0, 4, 0, 2, 5, 1, 0, 3, 4, 2, 5, 1], dtype=np.int32)
    counts = np.arange(1, 16, dtype=np.uint32)
    signs = np.asarray([1, -1, 1, -1, 1, -1], dtype=np.int8)
    base = SparseGraph(ids=ids, ptr=ptr, posts=posts, counts=counts, signs=signs,
                       annotations={}, provenance={})
    saved = dict(_STATE)
    try:
        _STATE.clear()
        _STATE["graph"] = base
        shuffled = _graph("degree_rewired")
        # The surrogate holds the out-degree of every row, the weight on each edge and
        # every sign, and moves the TARGETS: a permutation of target vertices, then a
        # swap repair of self-loops.  The previous build permuted posts and counts in
        # one row with the same order, which is a reordering of one sum and not a new
        # graph at all (audit N1, R0.3).
        assert shuffled.signs is base.signs
        assert np.array_equal(shuffled.ptr, base.ptr)
        assert np.array_equal(shuffled.counts, base.counts)
        for row in range(len(ids)):
            start, stop = int(ptr[row]), int(ptr[row + 1])
            assert stop - start == int(ptr[row + 1] - ptr[row])
            assert not np.any(shuffled.posts[start:stop] == row)
        assert _graph("registered") is base
        assert sorted(shuffled.posts.tolist()) == sorted(posts.tolist())
    finally:
        _STATE.clear()
        _STATE.update(saved)


def _row(**overrides):
    row = {
        "episode": "e", "block": "abdomen", "site_name": "abdomen_mid_right",
        "mirror": "right", "depth": "mid", "graph_kind": "registered",
        "loop_mode": "closed_full_sensorium", "behaviour": "walk", "seed": 1,
        "stimulus": {"applied_current_na": -2400.0, "onset_ms": 25.0,
                     "pulse_width_ms": 0.12, "recovery_ms": 0.18,
                     "recruited_afferents": 100, "pre_stim_rms_uv": 0.8},
        "electrode": {"gap_from_site_um": 520.0},
        "channel": {"evoked": {"classes": {"small": 100, "medium": 10, "large": 2},
                                "peaks": {"n1_ms": 26.7, "n1_uv": -40.0,
                                          "p1_uv": 20.0, "p2_uv": 30.0},
                                "recorded_ptp_uv": 70.0},
                    "total": {"rms_uv": 12.0}, "background": {"rms_uv": 11.0}},
        "body": {"turn_deg": -6.0, "escape_latency_ms": 8.0},
        "network": {"spike_count": 1000}, "loop": {"body_events": 10},
        "echelons": {"afferent_evoked": 100, "sensory_feedback": 500,
                     "vnc_intrinsic": 400, "ascending": 100,
                     "central_brain_descending": 100, "motor_mapped": 50,
                     "unassigned": 1},
        "escaped": True, "noxious_input": False,
    }
    row.update(overrides)
    return row


def test_the_invariants_accept_a_minimal_good_corpus():
    rows = [_row(episode="r"), _row(episode="l", mirror="left",
                                    body={"turn_deg": 6.0, "escape_latency_ms": 9.0}),
        _row(episode="zero", stimulus={"applied_current_na": 0.0, "onset_ms": 25.0,
                                       "pulse_width_ms": 0.12, "recovery_ms": 0.18,
                                       "recruited_afferents": 0, "pre_stim_rms_uv": 0.8},
             escaped=False, channel={"evoked": {"classes": {}, "peaks": {}},
                                     "total": {"rms_uv": 12.0},
                                     "background": {"rms_uv": 11.0}}),
        _row(episode="low", stimulus={"applied_current_na": -1200.0, "onset_ms": 25.0,
                                      "pulse_width_ms": 0.12, "recovery_ms": 0.18,
                                      "recruited_afferents": 40, "pre_stim_rms_uv": 0.8},
                 channel={"evoked": {"classes": {"small": 4}, "peaks": {"n1_ms": 26.9}},
                          "total": {"rms_uv": 12.0}, "background": {"rms_uv": 11.0}})]
    assert invariant_zero_current(rows)["ok"]
    assert invariant_classes(rows)["ok"]
    assert invariant_geometry(rows)["ok"]
    assert invariant_monotone(rows)["ok"]
    assert invariant_mirror(rows)["ok"]
    assert invariant_loso(rows)["ok"]
    assert invariant_prestim_and_n1(rows)["ok"]
    assert invariant_echelons(rows)["ok"]


def test_each_invariant_rejects_its_own_failure():
    zero = _row(stimulus={"applied_current_na": 0.0, "onset_ms": 25.0,
                          "pulse_width_ms": 0.12, "recovery_ms": 0.18,
                          "recruited_afferents": 5, "pre_stim_rms_uv": 0.8})
    assert not invariant_zero_current([zero])["ok"]
    assert not invariant_classes([_row(channel={"evoked": {"classes": {"small": 1},
                                                          "peaks": {"n1_ms": 8.0}}})])["ok"]
    close = _row(electrode={"gap_from_site_um": 10.0})
    assert not invariant_geometry([close])["ok"]
    early = _row(channel={"evoked": {"classes": {"small": 1}, "peaks": {"n1_ms": 3.5}}})
    assert not invariant_geometry([early])["ok"]
    same_sign = [_row(episode="r"), _row(episode="l", mirror="left",
                                         body={"turn_deg": -6.0})]
    assert not invariant_mirror(same_sign)["ok"]
    # The mirror band is now 2.4-7.2 uA, so a same-sign pair at 4.8 uA is a failure.
    high = [
        _row(episode="r", stimulus={"applied_current_na": -4800.0, "onset_ms": 25.0,
                                    "pulse_width_ms": 0.12, "recovery_ms": 0.18,
                                    "recruited_afferents": 100, "pre_stim_rms_uv": 0.8}),
        _row(episode="l", mirror="left",
             stimulus={"applied_current_na": -4800.0, "onset_ms": 25.0,
                       "pulse_width_ms": 0.12, "recovery_ms": 0.18,
                       "recruited_afferents": 100, "pre_stim_rms_uv": 0.8},
             body={"turn_deg": -6.0, "escape_latency_ms": 8.0})]
    assert not invariant_mirror(high)["ok"]
    # Invariant 11: a rewired episode identical to its registered twin is rejected.
    rewired = _row(episode="r_rewired", graph_kind="degree_rewired")
    assert not invariant_rewired([_row(episode="r"), rewired])["ok"]
    # Invariant 12: a dead pre-stimulus background or a late N1 is rejected.
    dead = _row(stimulus={**_row()["stimulus"], "pre_stim_rms_uv": 0.0})
    assert not invariant_prestim_and_n1([dead])["ok"]
    late = _row(channel={"evoked": {"classes": {"small": 1},
                                    "peaks": {"n1_ms": 30.0, "n1_uv": -40.0},
                                    "recorded_ptp_uv": 70.0},
                         "total": {"rms_uv": 12.0}, "background": {"rms_uv": 11.0}})
    assert not invariant_prestim_and_n1([late])["ok"]
    # Invariant 13: an empty echelon or too many unassigned spikes is rejected.
    empty = _row(echelons={"afferent_evoked": 100, "sensory_feedback": 500,
                           "vnc_intrinsic": 400, "ascending": 100,
                           "central_brain_descending": 0, "motor_mapped": 50,
                           "unassigned": 1})
    assert not invariant_echelons([empty])["ok"]
    noisy = _row(echelons={"afferent_evoked": 100, "sensory_feedback": 500,
                           "vnc_intrinsic": 400, "ascending": 100,
                           "central_brain_descending": 100, "motor_mapped": 50,
                           "unassigned": 100})
    assert not invariant_echelons([noisy])["ok"]
    # Invariant 14: without posture ordering there is no effect.
    flat = [_row(episode=f"{name}", behaviour=name)
            for name in ("freeze", "walk", "groom")]
    assert not invariant_posture(flat)["ok"]
    ordered = [_row(episode="f", behaviour="freeze",
                    stimulus={**_row()["stimulus"], "recruited_afferents": 300}),
               _row(episode="w", behaviour="walk",
                    stimulus={**_row()["stimulus"], "recruited_afferents": 200}),
               _row(episode="w2", behaviour="walk", escaped=False,
                    stimulus={**_row()["stimulus"], "recruited_afferents": 200}),
               _row(episode="g", behaviour="groom", escaped=False,
                    stimulus={**_row()["stimulus"], "recruited_afferents": 100})]
    assert invariant_posture(ordered)["ok"]


def test_labels_invariant_catches_a_disagreeing_csv(tmp_path):
    rows = [_row()]
    (tmp_path / "ecap_channels.csv").write_text(
        "episode,escaped\ne,0\n", encoding="utf-8")
    assert not invariant_labels(rows, tmp_path)["ok"]
    (tmp_path / "ecap_channels.csv").write_text(
        "episode,escaped\ne,1\n", encoding="utf-8")
    assert invariant_labels(rows, tmp_path)["ok"]


def test_the_loop_is_held_at_one_gain_and_the_recording_is_not_silenced():
    assert LOOP_GAIN == 0.075
    assert LOOP_MODES["closed_full_sensorium"] == {"outer_senses": True, "deaf": False}
    assert LOOP_MODES["open_deaf_control"] == {"outer_senses": True, "deaf": True}
