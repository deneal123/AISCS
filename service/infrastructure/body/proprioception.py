"""The body tells the network where it is: proprioception, closing the loop.

Before this module the coupling was one-way. A stimulus reached the connectome, the
connectome reached the muscles, the body moved, and the network never learned that it
had moved: every episode was open loop, and an escape turned into a fall because
nothing reported the ground. That is the largest missing piece of the twin as a
simulator, and it is not a physics problem -- it is a missing wire.

The wire is not invented. The connectome has 964 proprioceptive sensory cells inside
the registered graph, and they are exactly the classes that measure what the body is
doing:

  * 426 campaniform sensilla -- 218 entering through ADMN, 195 through DMetaN, and 13
    scattered over the leg nerves -- which sit at the joints and in the abdominal wall
    and measure the strain of the cuticle;
  * 425 chordotonal organs -- 193 through MetaLN, 163 through MesoLN, 36 through ProLN,
    33 through ProCN -- the stretch receptors of the femur and the tibia;
  * 113 hair plates, 35 of them through PrN, 33 through MesoLN, 26 through MetaLN, which
    measure the angle of the coxa at the body.

THE ENCODING, AND WHY IT IS NOT A PER-CELL RATE CODE. The first version fired each
cell independently, spread over the phase of its own accumulator. That was measured
and it does not work, for a reason worth writing down: a single spike into this graph
delivers a fraction of a millivolt, the kernel gain is 0.075, and one cell firing
alone moves its targets by less than the distance to threshold, so the loop died at
the sensor layer -- 964 driven cells produced 3 downstream spikes, and a bent leg
produced the same 3 (see .work/twin/prop3.py, prop5.py). A joint, in the animal, is
measured by a whole sheet of sensilla that fire together because they sit on the same
piece of cuticle and are deformed by the same movement. Encoding that sheet as a
sheet -- all the cells assigned to one joint firing on the same millisecond -- is both
closer to the anatomy and the only encoding measured to propagate (prop10.py,
prop11.py): at gain 0.15 a still animal recruits 129 downstream cells, a bent front
leg 276, a bent hind leg 338, and the front and hind signatures differ in 151 and 230
cells respectively. At gain 0.075 the same experiment gives 10, 10 and 4.

HOW A CELL FINDS ITS JOINT. The nerve a sensillum enters the ganglion through says
which segment it belongs to, and the soma side says which flank: ProLN, ProCN, PrN,
DProN and VProN carry T1, MesoLN carries T2, MetaLN and DMetaN carry T3, ADMN, PDMN and
the AbN series carry the abdomen. Within that segment and that side the cells of a
class are dealt round-robin over the joints the class measures. What is still NOT
claimed: the connectome does not say which campaniform sensillum of T2 sits on the
femur and which on the tibia, so the finer assignment remains a proxy, and every record
says so.
"""

from __future__ import annotations

# Which cell classes carry the body state, by the subclass the annotation gives them.
PROPRIOCEPTIVE_CLASSES = ("campaniform sensilla", "chordotonal organ", "hair plate")
# Joint families the twin has, and the class that measures each. A hair plate measures
# the angle at the coxa; a chordotonal organ measures stretch across the femur and the
# tibia; a campaniform sensillum measures strain where the leg meets the body and where
# the abdominal segments meet each other. The tarsus is matched as "tarsus_" and not as
# "tarsus", because the four passive tarsal joints behind the first have no sensillum of
# their own here: matching the bare prefix gave 24 unsensed joints a share of the leg
# campaniform cells and took them away from the ones that are measured.
JOINT_CLASSES = (
    ("coxa", "hair plate"),
    ("femur", "chordotonal organ"),
    ("tibia", "chordotonal organ"),
    ("tarsus_", "campaniform sensilla"),
    ("abdomen", "campaniform sensilla"),
)
# Which nerve carries which segment. A prefix rather than an exact name for the legs,
# because the abdominal series is AbN1..AbNT and each of them is the abdomen.
SEGMENT_NERVES = {
    "T1": ("ProLN", "ProCN", "PrN", "DProN", "VProN"),
    "T2": ("MesoLN",),
    "T3": ("MetaLN", "DMetaN"),
    "abdomen": ("ADMN", "PDMN"),
}
# The rate a joint fires at when it is at rest, and at full excursion. A chordotonal
# organ of a fly fires from a few Hz to a few hundred; the twin uses 8..150 Hz.  The
# earlier 2..40 Hz kept a walking animal at thirteen spikes in a proprioception-only loop
# at loop gain 0.075, which is not a feedback channel (audit R1.2); 150 Hz still leaves
# the shared 1 ms grid and the 0.075 gain below a false escape at zero current.
REST_HZ = 8.0
FULL_HZ = 150.0
# A joint has to leave its rest angle by this fraction of its travel before its sensilla
# notice. Without the deadband a standing fly has every sensillum firing at the rest rate
# and a slow walk is indistinguishable from standing.
DEADBAND = 0.02


def cells_from_annotations(annotations, *, classes=PROPRIOCEPTIVE_CLASSES):
    """Sort the proprioceptive cells of an annotation table into class -> cells.

    Each entry keeps the nerve and the soma side, because that is what places the cell
    on a segment and a flank; an id alone cannot. The shape is
    {class: [(bodyId, nerve, side), ...]}, which is what Proprioception takes, and the
    table is the registered graph's own annotation table rather than a second read of
    neurons.feather, so the population cannot drift from the one the twin runs on.
    """
    ids = annotations.get("bodyId") or []
    subclass = annotations.get("subclass") or [None] * len(ids)
    nerve = annotations.get("entryNerve") or [None] * len(ids)
    soma = annotations.get("somaSide") or [None] * len(ids)
    root = annotations.get("rootSide") or [None] * len(ids)
    out = {}
    for index, cell in enumerate(ids):
        kind = subclass[index]
        if kind in classes and cell is not None:
            out.setdefault(str(kind), []).append(
                (int(cell), nerve[index], _side(soma[index], root[index])))
    return out


def _side(soma_side, root_side):
    """Which flank a cell is on, or None.

    The soma side answers for most cells, but every proprioceptive cell of the leg has
    it empty and carries the flank in rootSide instead: the sensillum sits in the
    cuticle and has no soma on a side of the ganglion, so the side of the neurite is the
    only laterality the connectome records. "M", "unknown" and the empty string are not
    sides and are read as None.
    """
    for value in (soma_side, root_side):
        text = "" if value is None else str(value).strip()
        if text in ("L", "R"):
            return text
    return None


def joint_class(joint_name):
    """Which sensory class measures this joint, or None if the twin has no sensor for it."""
    for prefix, sensory in JOINT_CLASSES:
        if joint_name.startswith(prefix):
            return sensory
    return None


def segment_of_nerve(nerve):
    """Which body segment a sensillum's entry nerve belongs to, or None if unknown."""
    if not nerve:
        return None
    nerve = str(nerve).strip()
    if nerve.startswith("AbN"):
        return "abdomen"
    for segment, names in SEGMENT_NERVES.items():
        if nerve in names:
            return segment
    return None


def segment_of_joint(joint_name):
    """Which body segment a joint belongs to, read from the name the body gives it."""
    if joint_name.startswith("abdomen"):
        return "abdomen"
    for segment in ("T1", "T2", "T3"):
        if "_%s_" % segment in joint_name:
            return segment
    return None


def side_of_joint(joint_name):
    """'L', 'R', or None for a joint that lies on the midline."""
    if joint_name.endswith("_left"):
        return "L"
    if joint_name.endswith("_right"):
        return "R"
    return None


def _entries(ids):
    """Normalise a class's cells to (bodyId, nerve, side) triples."""
    out = []
    for entry in ids:
        if isinstance(entry, (tuple, list)):
            cell = int(entry[0])
            nerve = entry[1] if len(entry) > 1 else None
            side = entry[2] if len(entry) > 2 else None
        elif isinstance(entry, dict):
            cell = int(entry["id"])
            nerve = entry.get("nerve")
            side = entry.get("side")
        else:
            cell, nerve, side = int(entry), None, None
        out.append((cell, nerve, side))
    return sorted(out)


def assign_cells(cells, joints):
    """Deal the cells of each class over the joints that class measures.

    A cell whose nerve names a segment is dealt only among the joints of that segment,
    and among the joints on its own side when the joint has a side. A cell whose nerve
    is unknown falls back to the whole class, which keeps a hand-written cell list -- as
    in the tests -- meaningful. The assignment is recorded as a proxy either way.
    """
    out = {joint: [] for joint in joints}
    for sensory, ids in cells.items():
        targets = [joint for joint in joints if joint_class(joint) == sensory]
        if not targets:
            continue
        by_segment = {}
        for joint in targets:
            by_segment.setdefault(segment_of_joint(joint), []).append(joint)
        counters = {}
        for cell, nerve, side in _entries(ids):
            segment = segment_of_nerve(nerve)
            pool = by_segment.get(segment) or targets
            narrowed = [joint for joint in pool
                        if side not in ("L", "R") or side_of_joint(joint) in (None, side)]
            if narrowed:
                pool = narrowed
            key = (segment, side if narrowed else None, sensory)
            index = counters.get(key, 0)
            out[pool[index % len(pool)]].append(cell)
            counters[key] = index + 1
    return out


class Proprioception:
    name = "proprioception"
    """Drives the proprioceptive cells from the joint angles the body reached.

    The encoder is a rate code with a rest rate, so a standing animal is not silent: a
    real hair plate is not silent either, and a network that only hears the body when it
    moves cannot tell standing from deaf. What a joint rate controls is how often its
    sheet fires; a sheet fires as a sheet.

    ``gain`` multiplies the rate a joint fires at. It is the knob the measurements in
    the module header were taken with, and it lives here rather than in the caller so
    that the number in a record is the number the encoding used.
    """

    def __init__(self, body, cells, *, rest_hz=REST_HZ, full_hz=FULL_HZ,
                 deadband=DEADBAND, gain=1.0):
        self.body = body
        self.rest_hz = float(rest_hz)
        self.full_hz = float(full_hz)
        self.deadband = float(deadband)
        self.gain = float(gain)
        self.classes = {name: [entry[0] for entry in _entries(ids)]
                        for name, ids in cells.items() if ids}
        joints = [name for name in self.body.qpos_index
                  if joint_class(name) is not None]
        self.joints = joints
        self.by_joint = assign_cells(cells, joints)
        self.rest_angles = {}
        self.rates = {joint: self.rest_hz for joint in joints}
        self.phase = {joint: (index * 0.37) % 1.0
                      for index, joint in enumerate(joints)}
        self.capture()
        self.spikes = 0
        self.fired = {}
        self.sheets = 0

    def capture(self):
        """Take the standing pose as the rest angle of every joint."""
        self.rest_angles = {name: float(self.body.data.qpos[self.body.qpos_index[name]])
                            for name in self.joints}
        return dict(self.rest_angles)

    def limits(self, joint):
        """Travel of a joint from the model, used to normalise its displacement."""
        index = self.body.joint_index.get(joint)
        if index is None:
            return 1.0
        low, high = self.body.model.jnt_range[index]
        span = float(high) - float(low)
        return span if span > 1e-6 else 1.0

    def angle_error(self, joint):
        value = float(self.body.data.qpos[self.body.qpos_index[joint]])
        rest = self.rest_angles.get(joint, value)
        return (value - rest) / self.limits(joint)

    def rates_now(self):
        """Firing rate per joint, Hz, from the current pose."""
        out = {}
        for joint in self.joints:
            error = abs(self.angle_error(joint))
            excess = max(0.0, error - self.deadband)
            scale = min(1.0, excess / max(1e-9, 1.0 - self.deadband))
            out[joint] = (self.rest_hz + (self.full_hz - self.rest_hz) * scale) * self.gain
        self.rates = out
        return dict(out)

    def class_rates(self):
        """Mean rate of the joints a class measures, for a receipt."""
        out = {}
        for sensory in self.classes:
            values = [self.rates.get(joint, self.rest_hz) for joint in self.joints
                      if joint_class(joint) == sensory]
            if values:
                out[sensory] = sum(values) / len(values)
        return {name: round(value, 3) for name, value in out.items()}

    def events(self, tick_ms, dt_s=0.001, phase=None):
        """Map of neuron id -> spikes this tick; a joint fires its whole sheet together.

        ``phase`` is accepted for callers written against the per-cell version and is
        ignored: the phase now belongs to the joint, because a sheet that fires out of
        step is not the sensor the animal has and was measured not to propagate.
        """
        rates = self.rates_now()
        out = {}
        for joint in self.joints:
            cells = self.by_joint.get(joint)
            if not cells:
                continue
            value = self.phase[joint] + rates[joint] * dt_s
            if value >= 1.0:
                value -= 1.0
                self.sheets += 1
                for cell in cells:
                    out[cell] = 1
                    self.spikes += 1
                    self.fired[cell] = self.fired.get(cell, 0) + 1
            self.phase[joint] = value
        return out

    def record(self):
        sizes = [len(v) for v in self.by_joint.values()]
        assignment = ("proxy: nerve and side place a cell on a segment and a flank, "
                      "the joint within them is dealt, not measured")
        driven = {c for ids in self.by_joint.values() for c in ids}
        declared = {c for ids in self.classes.values() for c in ids}
        return {
            "classes": {name: len(ids) for name, ids in self.classes.items()},
            "joints": len(self.joints),
            "cells_per_joint": (min(sizes, default=0), max(sizes, default=0)),
            "rates_hz": self.class_rates(),
            "gain": self.gain,
            "spikes": int(self.spikes),
            "sheets": int(self.sheets),
            "driven_cells": len(driven),
            "cells_without_a_joint": len(declared - driven),
            "encoding": "a joint fires its sheet of sensilla on one millisecond",
            "assignment": assignment,
        }
