"""Six echelons: where in the nervous system a spike happened, per millisecond.

A closed episode produces one raster, and a raster alone cannot say whether the animal
answered at its sensors, in the cord, on the way up, in the brain, or at the muscle.
The dataset needs that split, because the whole point of the corpus is to learn which
stage of the loop a stimulation waveform reaches -- and a single spike count collapses
the six into one number that no analysis can take apart again.

The division is not invented here: every cell of the MaleCNS graph carries a superclass
and a neuromere, and those two columns are the evidence for the echelon.  What the
columns cannot decide is the order of precedence when a cell could belong to two
echelons, which is why the order is written down once, below, instead of being
re-derived at each call site.
"""

from __future__ import annotations

import numpy as np

# The six echelons, in the order a signal travels them.  The names are the dataset
# column names, so a reader of the corpus sees the same words as a reader of this file.
ECHELONS = (
    "afferent_evoked",       # sensory neurons of the cord answering the pulse
    "sensory_feedback",      # the body encoders: touch, smell, sight, proprioception
    "vnc_intrinsic",         # local interneurons of the ventral cord
    "ascending",             # neurons carrying the answer towards the brain
    "central_brain_descending",  # brain output coming back down
    "motor_mapped",          # neurons that reach a muscle the body actually has
)

# Superclasses that name an echelon directly.  A superclass not listed here is counted
# as vnc_intrinsic only if its neuromere is a cord neuromere; otherwise it falls to
# "unassigned", which is reported rather than hidden.
AFFERENT_SUPERCLASSES = ("vnc_sensory", "vnc_sensory_tbc", "cb_sensory", "cb_sensory_tbc")
ASCENDING_SUPERCLASSES = ("ascending_neuron", "sensory_ascending", "efferent_ascending")
DESCENDING_SUPERCLASSES = ("descending_neuron", "efferent_descending", "cb_motor",
                           "cb_efferent", "sensory_descending")
# Cells the annotation table types only by where they live (central brain, optic lobe,
# visual projection, endocrine) were counted as unassigned: 347950 spikes of a 408
# episode corpus (audit N4).  They are brain output by anatomy, not by a name they lack.
# The names the MaleCNS annotation table actually uses. The first list had "central",
# "optic" and "endocrine", none of which occur there: 144 901 cells carry no neuromere,
# and their superclasses are ol_intrinsic, cb_intrinsic, ol_sensory, cb_endocrine and the
# *_tbc variants.  They all fell into unassigned.
CENTRAL_SUPERCLASSES = ("central", "optic", "visual_projection", "visual_centrifugal",
                        "endocrine", "ol_intrinsic", "cb_intrinsic", "ol_sensory",
                        "cb_endocrine", "cb_sensory_tbc", "vnc_tbc", "vnc_sensory_tbc",
                        "vnc_endocrine", "ENS", "visual_projection_tbc",
                        "sensory_ascending_tbc", "descending_neuron_tbc")
CORD_SUPERCLASSES = ("vnc_intrinsic", "vnc_tbc", "vnc_efferent", "vnc_motor",
                     "vnc_endocrine")
# Neuromeres above the neck.  A cell whose soma sits in one of these is not in the cord,
# whatever its superclass says, and calling it a cord interneuron would move a brain
# spike into the thoracic channel.
BRAIN_NEUROMERES = ("LB", "CG", "GNG", "MX", "DC", "TC", "MD", "NO", "ATL", "AMP",
                    "CRE", "GOR", "EPA", "SIP", "SAD", "PRW", "AVLP", "PVLP", "PLP",
                    "WED", "ME", "LO", "LOP", "AL", "AMMC", "FB", "EB", "PB")


def echelon_of(superclass, neuromere, *, mapped=False, encoder=False,
               brain_neuromeres=BRAIN_NEUROMERES):
    """Which echelon a cell belongs to, from its superclass, neuromere and motor map.

    Precedence, and why.  A cell that reaches a muscle is counted at the muscle even if
    its soma sits in the cord, because what the body did is read from there and counting
    it twice would make the motor channel disagree with the body record.  A body encoder
    is counted at the encoder echelon next, because the same cells are both recruited by
    the field and driven by the body: a thoracic bristle is a vnc_sensory neuron, and in
    a closed episode it fires from touch with no stimulus at all.  Cell identity cannot
    separate those two roles, so the cell is counted as an encoder and the recruited set
    is kept in the stimulus block, where the count is exact.  A brain cell is counted in
    the brain before its superclass is consulted, because the superclass of a descending
    neuron says what it does, not where it is.
    """
    if mapped:
        return "motor_mapped"
    if encoder:
        return "sensory_feedback"
    name = str(superclass or "")
    where = str(neuromere or "")
    if where in brain_neuromeres:
        return "central_brain_descending"
    if name in ASCENDING_SUPERCLASSES:
        return "ascending"
    if name in DESCENDING_SUPERCLASSES:
        return "central_brain_descending"
    if name in CENTRAL_SUPERCLASSES:
        return "central_brain_descending"
    if name in AFFERENT_SUPERCLASSES:
        return "afferent_evoked"
    if name in CORD_SUPERCLASSES:
        return "vnc_intrinsic"
    if where and where not in brain_neuromeres:
        return "vnc_intrinsic"
    return "unassigned"


def classify(graph_columns, mapped_ids, *, encoder_ids=(),
             brain_neuromeres=BRAIN_NEUROMERES):
    """Echelon of every cell the columns describe, as {cell_id: echelon}."""
    superclasses = graph_columns.get("superclass") or {}
    neuromeres = graph_columns.get("somaNeuromere") or {}
    mapped = set(int(c) for c in (mapped_ids or ()))
    encoders = set(int(c) for c in (encoder_ids or ()))
    out = {}
    for cell in set(superclasses) | set(neuromeres):
        out[int(cell)] = echelon_of(superclasses.get(cell), neuromeres.get(cell),
                                    mapped=int(cell) in mapped,
                                    encoder=int(cell) in encoders,
                                    brain_neuromeres=brain_neuromeres)
    return out


def per_tick(spike_neurons, spike_times_ms, echelon_by_cell, *, duration_ms,
             mapped_side=None):
    """Counts per echelon per millisecond, plus the motor laterality index.

    ``mapped_side`` maps a motor neuron to "left" or "right"; the laterality index is
    (left - right) / (left + right) per tick, which is the number an analysis needs to
    ask whether a stimulus was answered on one flank.  It is None on a tick with no
    mapped spike rather than zero, because a balanced tick and a silent one are not the
    same fact.
    """
    ticks = int(duration_ms) + 1
    counts = {name: np.zeros(ticks, dtype=np.int32) for name in ECHELONS}
    counts["unassigned"] = np.zeros(ticks, dtype=np.int32)
    left = np.zeros(ticks, dtype=np.int32)
    right = np.zeros(ticks, dtype=np.int32)
    sides = mapped_side or {}
    for cell, time in zip(spike_neurons, spike_times_ms, strict=True):
        tick = int(round(float(time)))
        if tick < 0 or tick >= ticks:
            continue
        name = echelon_by_cell.get(int(cell), "unassigned")
        counts[name][tick] += 1
        if name == "motor_mapped":
            side = sides.get(int(cell))
            if side == "left":
                left[tick] += 1
            elif side == "right":
                right[tick] += 1
    laterality = [None] * ticks
    for tick in range(ticks):
        total = int(left[tick]) + int(right[tick])
        if total:
            laterality[tick] = round((int(left[tick]) - int(right[tick])) / float(total), 6)
    return {"ticks": ticks, "sampling_hz": 1000.0,
            "counts": {name: [int(v) for v in array] for name, array in counts.items()},
            "motor_left": [int(v) for v in left],
            "motor_right": [int(v) for v in right],
            "motor_laterality_index": laterality,
            "note": ("one row per millisecond; a cell is counted in exactly one echelon, "
                     "and a cell whose place the annotation table does not state is "
                     "counted as unassigned rather than guessed")}
