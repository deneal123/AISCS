"""The senses the twin did not have: touch, smell and sight.

Before this module the animal could feel only its own joints. It had no contact sense,
so a claw pressing on the floor and a claw waving in the air produced the same raster;
no smell, so an odour plume was not an input at all; and no sight, so a looming object
was invisible. Every claim below about what the animal can sense is therefore about a
wire that did not exist, and the three encoders here are that wire.

WHAT IS MEASURED AND WHAT IS A PROXY. The connectome fixes the cells; it does not fix
which sensillum sits on which claw, nor where a photoreceptor looks. So each encoder
says which part of its assignment is anatomy and which is a declared choice:

  * touch -- 3359 bristle cells in three subclasses: 768 leg bristles, 2206
    mechanosensory bristles and 385 wing bristles. Their entry nerve names the segment
    (ProLN/DProN/VProN/ProCN/PrN T1, MesoLN T2, MetaLN/DMetaN T3, ADMN/PDMN abdomen)
    and their soma or root side names the flank. Nerve and side are anatomy; which
    bristle of that segment sits on which claw is a proxy, dealt round-robin. Wing
    bristles are not dealt onto legs at all: they enter on ADMN, and ADMN carries both
    the abdominal bristles and the wing ones, so the subclass -- not the nerve -- is
    what decides that a wing bristle belongs to a wing.
  * smell -- 2635 olfactory receptor neurons in 53 receptor types (ORN_DA1, ORN_VA1d,
    ...). The receptor type is anatomy: an ORN that expresses DA1 answers DA1. The
    side is anatomy too (rootSide), so the two antennae are two sheets and an odour
    that reaches only one of them drives only that one. No glomerular map is invented.
  * sight -- 3377 R1-R6 photoreceptors, 2265 with a right-side root and 1112 with a
    left-side one. Their retinotopy is NOT in the connectome: 0 of 3377 carry a hex
    coordinate (assignedOlHex1/2) and 13 carry a soma. The eye is therefore dealt over
    a lattice as a declared proxy, one lattice per eye, and the receipt says so.

The three share one interface -- events(tick_ms, dt_s) returning cell id -> spikes for
this millisecond -- so a closed loop can hand the body any subset of them. They fire as
sheets for the same reason the proprioceptors do (see proprioception.py): one cell alone
delivers less than the distance to threshold and the channel dies at the sensor. A
sheet, not a cell, is also what the lattice deals: seven photoreceptors that look in the
same direction fire on the same millisecond, because that is what a facet is.
"""
from __future__ import annotations

import math

import numpy as np


# -- touch ---------------------------------------------------------------------------
# Which segment an entry nerve belongs to.  This is anatomy: the leg nerves are named
# after the segment they enter, and the abdominal nerves after the abdomen.
NERVE_SEGMENTS = {
    "ProLN": ("T1_left", "T1_right"),
    "ProCN": ("T1_left", "T1_right"),
    "PrN": ("T1_left", "T1_right"),
    "DProN": ("T1_left", "T1_right"),
    "VProN": ("T1_left", "T1_right"),
    "MesoLN": ("T2_left", "T2_right"),
    "MetaLN": ("T3_left", "T3_right"),
    "DMetaN": ("T3_left", "T3_right"),
    "ADMN": ("abdomen",),
    "PDMN": ("abdomen",),
}
# The subclass that says a bristle is on a wing and not on the body.  Without this the
# 385 wing bristles of ADMN were either dropped or, worse, dealt onto the abdomen.
WING_SUBCLASS = "wing bristle"
WING_SHEETS = ("wing_left", "wing_right")
# The connectome writes a flank as one letter; the body writes it as a word.
SIDE_WORDS = {"L": "left", "R": "right"}
# A claw carrying the animal's weight presses with roughly a sixth of it; the rate scale
# is set so a standing leg fires near its rest rate and a leg taking the whole weight
# fires near the full rate.  Measured in .work/twin/contact_shape.py: a standing animal
# has 10 floor contacts, and the model's own weight is 0.966 dyne.
BODY_WEIGHT_DYNE = 0.966
# A leg's 300-600 bristles fired as one synchronous sheet, a burst the graph read as a
# ten-cell proprioceptive volley at gain 0.10-0.12 and therefore as a stimulus (audit
# R1.2).  Splitting the deck into bundles of this many cells, each with its own phase,
# is the same treatment the eye already gets (EYE_CELLS_PER_BIN) and turns one sheet
# into a graded rate.
TOUCH_CELLS_PER_BUNDLE = 27
CONTACT_REST_DYNE = 0.02
CONTACT_FULL_DYNE = 0.45
TOUCH_REST_HZ = 2.0
TOUCH_FULL_HZ = 60.0
CONTACT_DEADBAND_DYNE = 0.005

# -- smell ---------------------------------------------------------------------------
ODOUR_REST_HZ = 0.5
ODOUR_FULL_HZ = 80.0
# Concentration is in arbitrary units on [0, 1]; below this the animal does not respond.
ODOUR_THRESHOLD = 0.02

# -- sight ---------------------------------------------------------------------------
# A single eye covers a little more than a hemisphere, and the two eyes overlap in front
# the way a fly's do.  The lattice is a proxy for the retinotopy, but its SIZE is set by
# the cell count rather than picked: EYE_CELLS_PER_BIN cells share one phase, so the
# lattice has one bin per facet-sized group and a point of light drives a facet, not a
# single cell that cannot reach threshold on its own.
EYE_CELLS_PER_BIN = 7
# Each eye spans 200 degrees of azimuth, centred on its own side, so the two eyes overlap
# by ten degrees in front and by ten behind -- a fly sees almost all round itself.
EYE_HORIZON_RAD = math.radians(200.0)
EYE_VERTICAL_RAD = math.radians(160.0)
EYE_CENTRE_RAD = {"L": math.pi / 2.0, "R": -math.pi / 2.0}
VISION_REST_HZ = 0.5
VISION_FULL_HZ = 60.0
VISION_THRESHOLD = 0.02


def _side(soma, root):
    """The flank a cell is on: the soma side if it has one, else the root side.

    All 964 proprioceptive cells and most sensory cells of the legs carry an empty
    somaSide and a filled rootSide, so reading only the soma side loses the flank of
    everything that matters.
    """
    for value in (soma, root):
        text = str(value) if value is not None else ""
        if text in ("L", "R"):
            return text
    return None


class ContactSense:
    name = "touch"
    """The claws tell the network what they are standing on.

    A sheet fires at a rate set by the force its part of the body carries: a leg sheet by
    the floor reaction under that leg, a wing sheet by the floor under that wing, the
    abdominal sheet by the floor under the abdomen.  A leg in the air carries nothing and
    fires at the rest rate, which is what lets the network tell a planted foot from a
    swinging one -- the distinction the gait had to prescribe before, because nothing
    reported it.
    """

    def __init__(self, body, cells, *, rest_hz=TOUCH_REST_HZ, full_hz=TOUCH_FULL_HZ,
                 rest_dyne=CONTACT_REST_DYNE, full_dyne=CONTACT_FULL_DYNE,
                 deadband_dyne=CONTACT_DEADBAND_DYNE, dt_s=0.001, nerves=None):
        self.body = body
        self.rest_hz = float(rest_hz)
        self.full_hz = float(full_hz)
        self.rest_dyne = float(rest_dyne)
        self.full_dyne = max(float(full_dyne), float(rest_dyne) + 1e-9)
        self.deadband = float(deadband_dyne)
        self.dt_s = float(dt_s)
        self.nerves = dict(NERVE_SEGMENTS if nerves is None else nerves)
        self.by_sheet, self.dropped = self._assign(cells)
        # The name the earlier version used; a sheet is a leg, a wing or the abdomen.
        self.legs = sorted(self.by_sheet)
        # Bundles: sheet -> list of cell groups, each with its own phase.
        self.bundles = {}
        self.phase = {}
        self.bundle_index = {}
        index = 0
        for name in self.legs:
            cells_of_leg = self.by_sheet.get(name) or []
            groups = [cells_of_leg[start:start + TOUCH_CELLS_PER_BUNDLE]
                      for start in range(0, len(cells_of_leg), TOUCH_CELLS_PER_BUNDLE)]
            self.bundles[name] = [group for group in groups if group]
            # Enumerate the bundles: keying every bundle by the LAST index of its sheet
            # left the earlier bundles unkeyed, and events() raised KeyError on the
            # first sheet that had more than one bundle (the corpus never got past it).
            for group_index, _group in enumerate(self.bundles[name]):
                self.bundle_index[(name, group_index)] = index
                self.phase[(name, index)] = (index * 0.29) % 1.0
                index += 1
        self.forces = {name: 0.0 for name in self.legs}
        self.rates = {name: self.rest_hz for name in self.legs}
        self.spikes = 0
        self.sheets = 0
        self.fired = {}
        self.touching = 0
        self._needles = sorted(((name, name) for name in self.legs),
                               key=lambda pair: -len(pair[0]))

    def _assign(self, cells):
        """Deal each (subclass, nerve) group's cells over the sheets that nerve enters.

        The connectome does not resolve a single bristle to a single claw, so the deal
        is a proxy and is recorded as one.  What is not a proxy is the nerve and the
        subclass: a ProLN cell is a front-leg cell and an ADMN wing bristle is a wing
        cell, which is why a wing bristle is never dealt onto the abdomen.  A cell whose
        side is known is only ever dealt onto a sheet of that side.
        """
        out = {}
        dropped = 0
        for key, value in (cells or {}).items():
            if isinstance(key, tuple):
                subclass, nerve = key[0], key[1]
            else:
                subclass, nerve = None, key
            sides = value if isinstance(value, dict) else {None: list(value)}
            if subclass == WING_SUBCLASS:
                targets = WING_SHEETS
            else:
                targets = self.nerves.get(str(nerve))
                if not targets:
                    dropped += sum(len(ids) for ids in sides.values())
                    continue
            for side, ids in sides.items():
                word = SIDE_WORDS.get(str(side))
                if word is None:
                    pool = list(targets)
                else:
                    pool = [name for name in targets
                            if name.endswith("_" + word) or name == "abdomen"]
                if not pool:
                    dropped += len(ids)
                    continue
                for index, cell in enumerate(sorted(int(v) for v in ids)):
                    out.setdefault(pool[index % len(pool)], []).append(int(cell))
        cleaned = {name: sorted(set(ids)) for name, ids in out.items()}
        return cleaned, dropped

    def _contacts(self):
        """Force each sheet carries, in dyne, from the contacts the model has."""
        import mujoco

        model, data = self.body.model, self.body.data
        floor = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        forces = {name: 0.0 for name in self.legs}
        touching = 0
        buffer = np.zeros(6, dtype=np.float64)
        for index in range(data.ncon):
            contact = data.contact[index]
            if floor >= 0 and contact.geom1 != floor and contact.geom2 != floor:
                continue
            other = contact.geom2 if contact.geom1 == floor else contact.geom1
            name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, int(other)) or ""
            sheet = None
            for needle, candidate in self._needles:
                if needle in name:
                    sheet = candidate
                    break
            if sheet is None:
                # A head or antenna that brushes the floor carries no sheet that is
                # wired to a claw, so it is left out rather than guessed onto one.
                continue
            mujoco.mj_contactForce(model, data, index, buffer)
            magnitude = float(np.linalg.norm(buffer[:3]))
            forces[sheet] += magnitude
            touching += 1
        self.touching = touching
        return forces

    def rates_now(self):
        """Rate per sheet from the force under it, with one dead band.

        The dead band and the rest force were subtracted in different units before: the
        force lost only 0.005 dyne while the denominator had already removed 0.02, so a
        leg at exactly the rest force still fired above the rest rate.  One offset is
        used for both, and it is the larger of the two.
        """
        self.forces = self._contacts()
        offset = max(self.rest_dyne, self.deadband)
        span = max(1e-9, self.full_dyne - offset)
        out = {}
        for name in self.legs:
            force = max(0.0, self.forces[name] - offset)
            scale = min(1.0, force / span)
            out[name] = self.rest_hz + (self.full_hz - self.rest_hz) * scale
        self.rates = out
        return dict(out)

    def events(self, tick_ms, dt_s=None, phase=None):
        dt = self.dt_s if dt_s is None else float(dt_s)
        rates = self.rates_now()
        out = {}
        for name in self.legs:
            for group_index, bundle in enumerate(self.bundles.get(name) or []):
                key = (name, self.bundle_index[(name, group_index)])
                value = self.phase[key] + rates[name] * dt
                if value >= 1.0:
                    value -= 1.0
                    self.sheets += 1
                    for cell in bundle:
                        out[cell] = 1
                        self.spikes += 1
                        self.fired[cell] = self.fired.get(cell, 0) + 1
                self.phase[key] = value
        return out

    def record(self):
        return {
            "sense": "touch",
            "cells": len({c for ids in self.by_sheet.values() for c in ids}),
            "sheets": len(self.legs),
            "per_sheet": {name: len(ids) for name, ids in self.by_sheet.items()},
            "cells_without_a_sheet": int(self.dropped),
            "forces_dyne": {name: round(v, 4) for name, v in self.forces.items()},
            "rates_hz": {name: round(v, 3) for name, v in self.rates.items()},
            "touching_claws": int(self.touching),
            "spikes": int(self.spikes),
            "sheet_events": int(self.sheets),
            "anatomy": "entry nerve names the segment, subclass names leg or wing, side names the flank",
            "assignment": "proxy: the bristles of a nerve and flank are dealt over its sheets, "
                          "because the connectome does not resolve one bristle to one claw",
        }


class Olfaction:
    name = "smell"
    """An odour field becomes spikes on the receptor neurons that answer it.

    The field is given per receptor type, because that is the only thing the connectome
    fixes: a cell typed ORN_DA1 answers DA1.  No glomerular map is invented here.  What
    the side does buy is two antennae: a type is one sheet per antenna, so a field that
    reaches only the left antenna drives only the left sheet.  A caller that wants a
    plume hands in a source and a decay length and the concentration is computed at each
    antenna from its measured position, which is the whole point of having two.
    """

    def __init__(self, cells, *, body=None, antenna_cm=None, rest_hz=ODOUR_REST_HZ,
                 full_hz=ODOUR_FULL_HZ, threshold=ODOUR_THRESHOLD, dt_s=0.001):
        self.body = body
        self.rest_hz = float(rest_hz)
        self.full_hz = float(full_hz)
        self.threshold = float(threshold)
        self.dt_s = float(dt_s)
        # Antenna positions of the standing model, used until a body is handed in and
        # until the body moves: antenna_left sits at +y and antenna_right at -y, so +y is
        # the animal's left.
        self.antenna_cm = dict(antenna_cm or {"L": (0.097, 0.008, 0.0),
                                             "R": (0.097, -0.009, 0.0)})
        by_sheet = {}
        for name, value in (cells or {}).items():
            if isinstance(value, dict):
                for side, ids in value.items():
                    if ids:
                        by_sheet["%s|%s" % (name, side)] = sorted(int(v) for v in ids)
            else:
                ids = sorted(int(v) for v in (value or []))
                if ids:
                    by_sheet[str(name)] = ids
        self.by_sheet = by_sheet
        self.sheet_name = {sheet: sheet.split("|")[0] for sheet in by_sheet}
        self.sheet_side = {}
        for sheet in by_sheet:
            side = sheet.split("|")[1] if "|" in sheet else None
            self.sheet_side[sheet] = None if side in (None, "None", "") else side
        self.receptors = sorted(set(self.sheet_name.values()))
        self.phase = {sheet: (index * 0.41) % 1.0 for index, sheet in enumerate(sorted(by_sheet))}
        self.odour = {sheet: 0.0 for sheet in by_sheet}
        self.rates = {sheet: self.rest_hz for sheet in by_sheet}
        self.spikes = 0
        self.sheets = 0
        self.fired = {}
        self.last_field = None

    def _antennae(self):
        """Antenna positions in cm, world frame, from the body when there is one."""
        out = dict(self.antenna_cm)
        if self.body is None:
            return out
        model = self.body.model
        for side, name in (("L", "antenna_left"), ("R", "antenna_right")):
            index = self.body.mujoco.mj_name2id(model, self.body.mujoco.mjtObj.mjOBJ_BODY, name)
            if index >= 0:
                out[side] = tuple(float(v) for v in self.body.data.xpos[int(index)])
        return out

    def smell(self, field):
        """Set the concentration on every sheet.

        Two forms are accepted.  A mapping of receptor type to concentration applies the
        same value to both antennae, which is the form a test or a uniform plume uses.
        A spatial form -- {"source_cm": (x, y, z), "decay_cm": 0.5, "odours": {type:
        peak}} -- computes exp(-distance / decay) at each antenna, so an odour nearer the
        left antenna drives the left sheet harder.  Nothing in either form invents a
        glomerulus.
        """
        self.last_field = field
        if isinstance(field, dict) and "source_cm" in field:
            source = np.asarray(field["source_cm"], dtype=float)
            decay = max(1e-6, float(field.get("decay_cm", 0.5)))
            odours = dict(field.get("odours") or {})
            antennae = self._antennae()
            # Concentration at each antenna first, then a sheet takes its own antenna. A
            # type whose cells carry no recorded side is ONE sheet, and it answers the
            # stronger antenna rather than being split in two or dropped.
            here = {}
            for side in ("L", "R"):
                place = np.asarray(antennae.get(side, (0.0, 0.0, 0.0)), dtype=float)
                distance = float(np.linalg.norm(place - source))
                here[side] = math.exp(-distance / decay)
            out = {}
            for sheet in self.by_sheet:
                peak = max(0.0, float(odours.get(self.sheet_name[sheet], 0.0)))
                side = self.sheet_side[sheet]
                if side is None:
                    out[sheet] = peak * max(here["L"], here["R"])
                else:
                    out[sheet] = peak * here[side]
            self.odour = out
            return dict(out)
        concentrations = dict(field or {})
        out = {sheet: max(0.0, float(concentrations.get(self.sheet_name[sheet], 0.0)))
               for sheet in self.by_sheet}
        self.odour = out
        return dict(out)

    def rates_now(self):
        out = {}
        for sheet in self.by_sheet:
            concentration = self.odour.get(sheet, 0.0)
            if concentration <= self.threshold:
                out[sheet] = self.rest_hz
                continue
            scale = min(1.0, (concentration - self.threshold) / max(1e-9, 1.0 - self.threshold))
            out[sheet] = self.rest_hz + (self.full_hz - self.rest_hz) * scale
        self.rates = out
        return dict(out)

    def events(self, tick_ms, dt_s=None, phase=None):
        dt = self.dt_s if dt_s is None else float(dt_s)
        rates = self.rates_now()
        out = {}
        for sheet, cells in self.by_sheet.items():
            value = self.phase[sheet] + rates[sheet] * dt
            if value >= 1.0:
                value -= 1.0
                self.sheets += 1
                for cell in cells:
                    out[cell] = 1
                    self.spikes += 1
                    self.fired[cell] = self.fired.get(cell, 0) + 1
            self.phase[sheet] = value
        return out

    def record(self):
        return {
            "sense": "smell",
            "receptors": len(self.receptors),
            "sheets": len(self.by_sheet),
            "cells": len({c for ids in self.by_sheet.values() for c in ids}),
            "per_sheet": {sheet: len(ids) for sheet, ids in self.by_sheet.items()},
            "odour": {sheet: round(v, 4) for sheet, v in self.odour.items()},
            "rates_hz": {sheet: round(v, 3) for sheet, v in self.rates.items()},
            "spikes": int(self.spikes),
            "sheet_events": int(self.sheets),
            "anatomy": "a receptor neuron answers the type it is typed with, on the antenna its side names",
            "assignment": "the field is given per receptor type; no glomerular map is invented",
        }


class Vision:
    name = "sight"
    """A scene of blobs becomes spikes on the photoreceptors that look at them.

    The scene is a list of (point_cm, brightness) pairs.  The points are in the world
    frame when a body is handed in, and are moved into the head's frame before they are
    projected: a hand that has come round behind the animal must not still be in front of
    it, and before this the scene was projected as if the head never turned.

    Each eye is its own lattice, because the two eyes look at opposite halves of the
    world: the left eye is centred on +y and the right on -y, and each covers a
    hemisphere with the overlap in front that a fly's eyes have.  A bin is a facet-sized
    group of seven cells that share one phase, so a point of light drives seven
    photoreceptors at once.  One cell cannot reach threshold by itself, which is why the
    earlier one-cell-per-bin lattice saw a looming object light exactly one cell and then
    go quiet.

    The retinotopy is still a proxy and this is the weakest link in the module: 0 of 3377
    R1-R6 cells carry a hex coordinate and 13 carry a soma, so there is no measured map
    from a cell to a direction.  What is claimed is narrower than it looks: an object in
    the left half of the field drives the left lattice, an object in the right half drives
    the right one, and the network sees the difference.  Which cell of the real eye looks
    where is not claimed.
    """

    def __init__(self, cells, *, body=None, columns=None, rows=None,
                 cells_per_bin=EYE_CELLS_PER_BIN, horizontal_rad=EYE_HORIZON_RAD,
                 vertical_rad=EYE_VERTICAL_RAD, rest_hz=VISION_REST_HZ,
                 full_hz=VISION_FULL_HZ, threshold=VISION_THRESHOLD, dt_s=0.001):
        self.body = body
        self.columns = None if columns is None else int(columns)
        self.rows = None if rows is None else int(rows)
        self.cells_per_bin = max(1, int(cells_per_bin))
        self.horizontal = float(horizontal_rad)
        self.vertical = float(vertical_rad)
        self.rest_hz = float(rest_hz)
        self.full_hz = float(full_hz)
        self.threshold = float(threshold)
        self.dt_s = float(dt_s)
        groups = {}
        if isinstance(cells, dict):
            for side, ids in cells.items():
                groups[str(side)] = sorted(int(v) for v in (ids or []))
        else:
            groups[None] = sorted(int(v) for v in (cells or []))
        self.bins = {}
        self.cell_bin = {}
        self.lattice = {}
        self.silent = []
        for side, ids in sorted(groups.items(), key=lambda pair: str(pair[0])):
            if not ids:
                continue
            needed = max(1, math.ceil(len(ids) / self.cells_per_bin))
            if self.columns and self.rows:
                across, down = self.columns, self.rows
            else:
                # The lattice has the aspect of the field it covers, not the aspect of a
                # square: a 200 by 160 degree eye needs more columns than rows, and a
                # square lattice spent 325 bins on 159 facets and threw the rest away.
                aspect = self.horizontal / max(1e-9, self.vertical)
                across = max(1, int(round(math.sqrt(needed * aspect))))
                down = max(1, int(math.ceil(needed / across)))
                while across * down < needed:
                    across += 1
            self.lattice[side] = [across, down]
            for index, cell in enumerate(ids):
                position = index // self.cells_per_bin
                if position >= across * down:
                    self.silent.append(cell)
                    continue
                key = (side, position % across, position // across)
                self.bins.setdefault(key, []).append(cell)
                self.cell_bin[cell] = key
        self.phase = {key: ((index * 0.31) % 1.0) for index, key in enumerate(sorted(self.bins, key=str))}
        self.light = {key: 0.0 for key in self.bins}
        self.rates = {key: self.rest_hz for key in self.bins}
        self.spikes = 0
        self.sheets = 0
        self.fired = {}
        self.last_scene = []

    def _centre(self, side):
        if side is None:
            return 0.0, 2.0 * math.pi
        return EYE_CENTRE_RAD.get(str(side), 0.0), self.horizontal

    def _head_frame(self, point_cm):
        """A world point relative to the head and expressed in the head's own axes."""
        vector = np.asarray(point_cm, dtype=float)
        if self.body is None:
            return vector
        model = self.body.model
        index = self.body.mujoco.mj_name2id(model, self.body.mujoco.mjtObj.mjOBJ_BODY, "head")
        if index < 0:
            return vector
        index = int(index)
        origin = np.asarray(self.body.data.xpos[index], dtype=float)
        rotation = np.asarray(self.body.data.xmat[index], dtype=float).reshape(3, 3)
        return rotation.T @ (vector - origin)

    def _direction(self, vector):
        """Azimuth and elevation of a head-frame vector, radian.

        The head's own axes are not the world's and not the convention one expects: in
        this model the animal faces along the head's +y, its left is the head's -x, and
        its up is the head's +z.  Reading the azimuth off x and y as if x were forward
        put every object behind the animal, and both eyes then saw the same thing.
        Azimuth is zero straight ahead and positive towards the left.
        """
        norm = float(np.linalg.norm(vector))
        if norm < 1e-9:
            return 0.0, 0.0
        unit = vector / norm
        azimuth = math.atan2(-float(unit[0]), float(unit[1]))
        elevation = math.asin(max(-1.0, min(1.0, float(unit[2]))))
        return azimuth, elevation

    def look(self, scene):
        """Set the light on both lattices from a scene of (point_cm, brightness) pairs."""
        light = {key: 0.0 for key in self.bins}
        for point, brightness in scene or []:
            vector = self._head_frame(point)
            azimuth, elevation = self._direction(vector)
            for side, (across, down) in self.lattice.items():
                centre, width = self._centre(side)
                relative = (azimuth - centre + math.pi) % (2.0 * math.pi) - math.pi
                if abs(relative) > width / 2.0:
                    continue
                column = int((relative + width / 2.0) / width * across)
                column = min(across - 1, max(0, column))
                row = int((elevation + self.vertical / 2.0) / self.vertical * down)
                if not 0 <= row < down:
                    continue
                key = (side, column, row)
                cells = self.bins.get(key)
                if not cells:
                    continue
                light[key] = max(light[key], float(brightness))
        self.light = light
        self.last_scene = [(list(map(float, point)), float(brightness))
                           for point, brightness in (scene or [])]
        return dict(light)

    def rates_now(self):
        out = {}
        for key, value in self.light.items():
            if value <= self.threshold:
                out[key] = self.rest_hz
                continue
            scale = min(1.0, (value - self.threshold) / max(1e-9, 1.0 - self.threshold))
            out[key] = self.rest_hz + (self.full_hz - self.rest_hz) * scale
        self.rates = out
        return dict(out)

    def events(self, tick_ms, dt_s=None, phase=None):
        dt = self.dt_s if dt_s is None else float(dt_s)
        rates = self.rates_now()
        out = {}
        for key, cells in self.bins.items():
            value = self.phase[key] + rates[key] * dt
            if value >= 1.0:
                value -= 1.0
                self.sheets += 1
                for cell in cells:
                    out[cell] = 1
                    self.spikes += 1
                    self.fired[cell] = self.fired.get(cell, 0) + 1
            self.phase[key] = value
        return out

    def record(self):
        lit = sum(1 for value in self.light.values() if value > self.threshold)
        return {
            "sense": "sight",
            "cells": len(self.cell_bin),
            "bins": len(self.bins),
            "cells_per_bin": self.cells_per_bin,
            "lattice": {str(side): size for side, size in self.lattice.items()},
            "lit_bins": int(lit),
            "spikes": int(self.spikes),
            "sheet_events": int(self.sheets),
            "cells_without_a_bin": len(self.silent),
            "scene": self.last_scene[:8],
            "anatomy": "the cells are the R1-R6 photoreceptors of the connectome, split by side",
            "assignment": "proxy: no retinotopy exists in the data (0 of 3377 carry a hex "
                          "coordinate), so each eye is dealt over its own lattice and a bin "
                          "of seven cells is one facet",
        }


class Sensorium:
    """Every sense at once, in the interface a closed loop already expects."""

    def __init__(self, senses):
        self.senses = [sense for sense in senses if sense is not None]

    def events_by_sense(self, tick_ms, dt_s=0.001, phase=None):
        """Each sense's events separately, so the loop can say which one fired.

        ``events`` merges them, which is what the graph wants; this keeps the origin,
        which is what the corpus wants.  Merging first and then counting spikes loses
        the distinction between a touch the field evoked and a touch the floor caused.
        """
        return [(getattr(sense, "name", "sense%d" % k),
                 sense.events(tick_ms, dt_s, phase))
                for k, sense in enumerate(self.senses)]

    def events(self, tick_ms, dt_s=0.001, phase=None):
        out = {}
        for _, part in self.events_by_sense(tick_ms, dt_s, phase):
            out.update(part)
        return out

    def record(self):
        return {"senses": [sense.record() for sense in self.senses],
                "spikes": sum(int(sense.spikes) for sense in self.senses)}

    def touch(self):
        for sense in self.senses:
            if isinstance(sense, ContactSense):
                return sense
        return None

    def smell(self):
        for sense in self.senses:
            if isinstance(sense, Olfaction):
                return sense
        return None

    def sight(self):
        for sense in self.senses:
            if isinstance(sense, Vision):
                return sense
        return None

    def __len__(self):
        return len(self.senses)


# -- collecting the cells from the connectome ------------------------------------------

# A touch cell is a bristle, and which bristle it is comes from its subclass; a smell cell
# is an olfactory receptor neuron typed by its receptor; a sight cell is an R1-R6
# photoreceptor.  These three predicates are the only place the classes are written down.
TOUCH_SUBCLASSES = ("leg bristle", "mechanosensory bristle", "wing bristle")
SMELL_PREFIX = "ORN_"
SIGHT_TYPE = "R1-R6"


def cells_from_annotations(annotations):
    """Sort the connectome's sensory cells into the three channels, with their side.

    Returns 'touch' keyed by (subclass, entry nerve) with {side: [bodyId]}, 'smell' keyed
    by receptor type with {side: [bodyId]} and 'sight' with {side: [bodyId]}.  The side
    is taken from the soma side and then the root side, because most sensory cells of the
    legs carry an empty soma side; a cell with neither is keyed under None and is dealt
    over both flanks rather than being dropped.  A cell whose type or nerve is missing is
    left out rather than guessed in.
    """
    ids = annotations["bodyId"]
    subclass = annotations.get("subclass") or [None] * len(ids)
    nerve = annotations.get("entryNerve") or [None] * len(ids)
    cell_type = annotations.get("type") or [None] * len(ids)
    soma = annotations.get("somaSide") or [None] * len(ids)
    root = annotations.get("rootSide") or [None] * len(ids)
    touch, smell, sight = {}, {}, {}
    for index, cell in enumerate(ids):
        cell = int(cell)
        kind = subclass[index]
        flank = _side(soma[index], root[index])
        if kind in TOUCH_SUBCLASSES:
            entry = nerve[index]
            if entry:
                group = touch.setdefault((str(kind), str(entry)), {})
                group.setdefault(flank, []).append(cell)
            continue
        typed = str(cell_type[index] or "")
        if typed.startswith(SMELL_PREFIX):
            group = smell.setdefault(typed, {})
            group.setdefault(flank, []).append(cell)
        elif typed == SIGHT_TYPE:
            sight.setdefault(flank, []).append(cell)
    return {"touch": touch, "smell": smell, "sight": sight}


def sensorium_from_annotations(body, annotations, *, touch=True, smell=True, sight=True,
                               proprioception=None, scene=None, odour=None):
    """Build the sensorium a closed episode runs with, from one annotation table.

    ``scene`` is what the eyes see and ``odour`` is what the antennae smell, both in the
    body frame; the episode builder passes one fixed landmark and one fixed source so
    that turning or walking changes the input the distance senses actually receive.
    """
    cells = cells_from_annotations(annotations)
    senses = []
    if proprioception is not None:
        senses.append(proprioception)
    if touch:
        senses.append(ContactSense(body, cells["touch"]))
    if smell:
        senses.append(Olfaction(cells["smell"], body=body))
    if sight:
        senses.append(Vision(cells["sight"], body=body))
    if scene is not None:
        for sense in senses:
            if isinstance(sense, Vision):
                sense.look(scene)
    if odour is not None:
        for sense in senses:
            if isinstance(sense, Olfaction):
                sense.smell(odour)
    return Sensorium(senses)
