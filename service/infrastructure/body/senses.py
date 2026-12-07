"""The senses the twin did not have: touch, smell and sight.

Before this module the animal could feel only its own joints. It had no contact sense,
so a claw pressing on the floor and a claw waving in the air produced the same raster;
no smell, so an odour plume was not an input at all; and no sight, so a looming object
was invisible. Every claim below about what the animal can sense is therefore about a
wire that did not exist, and the three encoders here are that wire.

WHAT IS MEASURED AND WHAT IS A PROXY. The connectome fixes the cells; it does not fix
which sensillum sits on which claw, nor where a photoreceptor looks. So each encoder
says which part of its assignment is anatomy and which is a declared choice:

  * touch -- 2974 leg and wing bristle cells, and their entry nerve names the leg
    (ProLN T1, MesoLN T2, MetaLN T3, ADMN abdomen). The nerve is anatomy; which
    bristle of that leg sits on which claw is a proxy, dealt round-robin.
  * smell -- 2635 olfactory receptor neurons in 53 receptor types (ORN_DA1, ORN_VA1d,
    ...). The receptor type is anatomy: an ORN that expresses DA1 answers DA1. The
    odour field is therefore given per receptor type, and no glomerular map is invented.
  * sight -- 3377 R1-R6 photoreceptors. Their retinotopy is NOT in the connectome: 0 of
    3377 carry a hex coordinate (assignedOlHex1/2) and 13 carry a soma. The eye is
    therefore dealt over a hex lattice as a declared proxy, and the receipt says so.

The three share one interface -- events(tick_ms, dt_s) returning cell id -> spikes for
this millisecond -- so a closed loop can hand the body any subset of them. They fire as
sheets for the same reason the proprioceptors do (see proprioception.py): one cell alone
delivers less than the distance to threshold and the channel dies at the sensor.
"""
from __future__ import annotations

import math

import numpy as np

# -- touch ---------------------------------------------------------------------------
# Which leg an entry nerve belongs to.  This is anatomy: the leg nerves are named after
# the segment they enter.
NERVE_LEGS = {
    "ProLN": ("T1_left", "T1_right"),
    "MesoLN": ("T2_left", "T2_right"),
    "MetaLN": ("T3_left", "T3_right"),
    "ADMN": ("abdomen",),
    "PDMN": ("abdomen",),
    "DMetaN": ("T3_left", "T3_right"),
}
# A claw carrying the animal's weight presses with roughly a sixth of it; the rate scale
# is set so a standing leg fires near its rest rate and a leg taking the whole weight
# fires near the full rate.  Measured in .work/twin/contact_shape.py: a standing animal
# has 10 floor contacts, and the model's own weight is 0.966 dyne.
BODY_WEIGHT_DYNE = 0.966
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
# R1-R6 are dealt over a lattice whose axes are the eye's horizontal and vertical angle.
# A fly's eye covers most of the sphere; 3377 cells over 64 columns and 56 rows is the
# resolution the count supports.
EYE_COLUMNS = 64
EYE_ROWS = 56
EYE_HORIZON_RAD = 2.0 * math.pi
EYE_VERTICAL_RAD = math.radians(160.0)
VISION_REST_HZ = 0.5
VISION_FULL_HZ = 60.0
VISION_THRESHOLD = 0.02


def _sheet_rate(rate, rest_hz, full_hz):
    scale = max(0.0, min(1.0, (rate - rest_hz) / max(1e-9, full_hz - rest_hz)))
    return rest_hz + (full_hz - rest_hz) * scale


class ContactSense:
    """The claws tell the network what they are standing on.

    A leg's sheet fires at a rate set by the force its claw carries.  A leg in the air
    carries none and fires at the rest rate, which is what lets the network tell a
    planted foot from a swinging one -- the distinction the gait had to prescribe
    before, because nothing reported it.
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
        self.nerves = dict(NERVE_LEGS if nerves is None else nerves)
        self.by_leg = self._assign(cells)
        self.legs = sorted(self.by_leg)
        self.phase = {leg: (index * 0.29) % 1.0 for index, leg in enumerate(self.legs)}
        self.forces = {leg: 0.0 for leg in self.legs}
        self.rates = {leg: self.rest_hz for leg in self.legs}
        self.spikes = 0
        self.sheets = 0
        self.fired = {}
        self.touching = 0

    def _assign(self, cells):
        """Deal each nerve's cells over the legs that nerve enters, round-robin.

        The connectome does not resolve a single bristle to a single claw, so the deal
        is a proxy and is recorded as one.  What is not a proxy is the nerve: a ProLN
        cell is a front-leg cell.
        """
        out = {}
        for nerve, ids in (cells or {}).items():
            legs = self.nerves.get(nerve)
            if not legs:
                continue
            ordered = sorted(int(v) for v in ids)
            for index, cell in enumerate(ordered):
                out.setdefault(legs[index % len(legs)], []).append(int(cell))
        return {leg: sorted(v) for leg, v in out.items()}

    def _contacts(self):
        """Force each leg's claw carries, in dyne, from the contacts the model has."""
        import mujoco

        model, data = self.body.model, self.body.data
        floor = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        forces = {leg: 0.0 for leg in self.legs}
        touching = 0
        buffer = np.zeros(6, dtype=np.float64)
        for index in range(data.ncon):
            contact = data.contact[index]
            if floor >= 0 and contact.geom1 != floor and contact.geom2 != floor:
                continue
            other = contact.geom2 if contact.geom1 == floor else contact.geom1
            name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, int(other)) or ""
            leg = None
            for candidate in self.legs:
                if candidate in name:
                    leg = candidate
                    break
            if leg is None:
                # A claw whose geometry is named after the segment but not the side is
                # left out rather than guessed onto a leg.
                continue
            mujoco.mj_contactForce(model, data, index, buffer)
            magnitude = float(np.linalg.norm(buffer[:3]))
            forces[leg] += magnitude
            touching += 1
        self.touching = touching
        return forces

    def rates_now(self):
        self.forces = self._contacts()
        out = {}
        for leg in self.legs:
            force = max(0.0, self.forces[leg] - self.deadband)
            span = self.full_dyne - self.rest_dyne
            scale = min(1.0, force / max(1e-9, span))
            out[leg] = self.rest_hz + (self.full_hz - self.rest_hz) * scale
        self.rates = out
        return dict(out)

    def events(self, tick_ms, dt_s=None, phase=None):
        dt = self.dt_s if dt_s is None else float(dt_s)
        rates = self.rates_now()
        out = {}
        for leg in self.legs:
            cells = self.by_leg.get(leg)
            if not cells:
                continue
            value = self.phase[leg] + rates[leg] * dt
            if value >= 1.0:
                value -= 1.0
                self.sheets += 1
                for cell in cells:
                    out[cell] = 1
                    self.spikes += 1
                    self.fired[cell] = self.fired.get(cell, 0) + 1
            self.phase[leg] = value
        return out

    def record(self):
        return {
            "sense": "touch",
            "cells": len({c for ids in self.by_leg.values() for c in ids}),
            "legs": len(self.legs),
            "per_leg": {leg: len(ids) for leg, ids in self.by_leg.items()},
            "forces_dyne": {leg: round(v, 4) for leg, v in self.forces.items()},
            "rates_hz": {leg: round(v, 3) for leg, v in self.rates.items()},
            "touching_claws": int(self.touching),
            "spikes": int(self.spikes),
            "sheets": int(self.sheets),
            "anatomy": "entry nerve names the leg",
            "assignment": "proxy: the bristles of a nerve are dealt over its legs, "
                          "because the connectome does not resolve one bristle to one claw",
        }


class Olfaction:
    """An odour field becomes spikes on the receptor neurons that answer it.

    The field is given per receptor type, because that is the only thing the connectome
    fixes: a cell typed ORN_DA1 answers DA1.  No glomerular map and no plume geometry is
    invented here; a caller that wants a plume computes the concentration at the
    antenna and hands it in.
    """

    def __init__(self, cells, *, rest_hz=ODOUR_REST_HZ, full_hz=ODOUR_FULL_HZ,
                 threshold=ODOUR_THRESHOLD, dt_s=0.001):
        self.rest_hz = float(rest_hz)
        self.full_hz = float(full_hz)
        self.threshold = float(threshold)
        self.dt_s = float(dt_s)
        self.by_type = {name: sorted(int(v) for v in ids)
                        for name, ids in (cells or {}).items() if ids}
        self.receptors = sorted(self.by_type)
        self.phase = {name: (index * 0.41) % 1.0 for index, name in enumerate(self.receptors)}
        self.odour = {name: 0.0 for name in self.receptors}
        self.rates = {name: self.rest_hz for name in self.receptors}
        self.spikes = 0
        self.sheets = 0
        self.fired = {}

    def smell(self, concentrations):
        """Set the concentration per receptor type; anything unmentioned is zero."""
        self.odour = {name: max(0.0, float(concentrations.get(name, 0.0)))
                      for name in self.receptors}
        return dict(self.odour)

    def rates_now(self):
        out = {}
        for name in self.receptors:
            concentration = self.odour.get(name, 0.0)
            if concentration <= self.threshold:
                out[name] = self.rest_hz
                continue
            scale = min(1.0, (concentration - self.threshold) / max(1e-9, 1.0 - self.threshold))
            out[name] = self.rest_hz + (self.full_hz - self.rest_hz) * scale
        self.rates = out
        return dict(out)

    def events(self, tick_ms, dt_s=None, phase=None):
        dt = self.dt_s if dt_s is None else float(dt_s)
        rates = self.rates_now()
        out = {}
        for name in self.receptors:
            cells = self.by_type.get(name)
            if not cells:
                continue
            value = self.phase[name] + rates[name] * dt
            if value >= 1.0:
                value -= 1.0
                self.sheets += 1
                for cell in cells:
                    out[cell] = 1
                    self.spikes += 1
                    self.fired[cell] = self.fired.get(cell, 0) + 1
            self.phase[name] = value
        return out

    def record(self):
        return {
            "sense": "smell",
            "receptors": len(self.receptors),
            "cells": len({c for ids in self.by_type.values() for c in ids}),
            "per_type": {name: len(ids) for name, ids in self.by_type.items()},
            "odour": {name: round(v, 4) for name, v in self.odour.items()},
            "rates_hz": {name: round(v, 3) for name, v in self.rates.items()},
            "spikes": int(self.spikes),
            "sheets": int(self.sheets),
            "anatomy": "a receptor neuron answers the receptor type it is typed with",
            "assignment": "the field is given per receptor type; no glomerular map is invented",
        }


class Vision:
    """A scene of blobs becomes spikes on the photoreceptors that look at them.

    The scene is a list of (point_cm, brightness) pairs in the body's frame, e.g. a hand
    approaching the head.  Each point is projected onto the eye lattice and drives the
    cells of the bin it falls in.

    The retinotopy is a proxy and this is the weakest link in the module: 0 of 3377
    R1-R6 cells carry a hex coordinate in the connectome and 13 carry a soma, so there
    is no measured map from a cell to a direction.  What the module therefore claims is
    narrower than it looks: a bright object in the left half of the visual field drives
    one half of the lattice and a dark one the other, and the network sees that
    difference.  Which cell of the real eye looks where is not claimed.
    """

    def __init__(self, cells, *, columns=EYE_COLUMNS, rows=EYE_ROWS,
                 horizontal_rad=EYE_HORIZON_RAD, vertical_rad=EYE_VERTICAL_RAD,
                 rest_hz=VISION_REST_HZ, full_hz=VISION_FULL_HZ,
                 threshold=VISION_THRESHOLD, dt_s=0.001):
        self.columns = int(columns)
        self.rows = int(rows)
        self.horizontal = float(horizontal_rad)
        self.vertical = float(vertical_rad)
        self.rest_hz = float(rest_hz)
        self.full_hz = float(full_hz)
        self.threshold = float(threshold)
        self.dt_s = float(dt_s)
        ordered = sorted(int(v) for v in (cells or []))
        self.cells = ordered
        # The lattice is filled row by row; cells beyond its size stay silent rather
        # than being heaped onto the last bin.
        self.bins = {}
        for index, cell in enumerate(ordered):
            if index >= self.columns * self.rows:
                break
            self.bins[cell] = (index % self.columns, index // self.columns)
        self.phase = {cell: ((index * 0.31) % 1.0) for index, cell in enumerate(self.bins)}
        self.light = {cell: 0.0 for cell in self.bins}
        self.rates = {cell: self.rest_hz for cell in self.bins}
        self.spikes = 0
        self.sheets = 0
        self.fired = {}
        self.last_scene = []

    def _direction(self, point_cm):
        """Azimuth and elevation of a point, in the body frame, radian."""
        vector = np.asarray(point_cm, dtype=float)
        norm = float(np.linalg.norm(vector))
        if norm < 1e-9:
            return 0.0, 0.0
        vector = vector / norm
        azimuth = math.atan2(float(vector[1]), float(vector[0]))
        elevation = math.asin(max(-1.0, min(1.0, float(vector[2]))))
        return azimuth, elevation

    def look(self, scene):
        """Set the light on the lattice from a scene of (point_cm, brightness) pairs."""
        light = {cell: 0.0 for cell in self.bins}
        for point, brightness in scene or []:
            azimuth, elevation = self._direction(point)
            column = int((azimuth + self.horizontal / 2.0) / self.horizontal * self.columns)
            row = int((elevation + self.vertical / 2.0) / self.vertical * self.rows)
            # Azimuth runs to just under half the span, so the far edge lands on the last
            # column instead of one past it; anything outside the vertical span is not
            # seen at all, because a fly does not see through its own thorax.
            column = min(self.columns - 1, max(0, column))
            if not 0 <= row < self.rows:
                continue
            for cell, (bin_column, bin_row) in self.bins.items():
                if bin_column == column and bin_row == row:
                    light[cell] = max(light[cell], float(brightness))
        self.light = light
        self.last_scene = [(list(map(float, point)), float(brightness))
                           for point, brightness in (scene or [])]
        return dict(light)

    def rates_now(self):
        out = {}
        for cell, value in self.light.items():
            if value <= self.threshold:
                out[cell] = self.rest_hz
                continue
            scale = min(1.0, (value - self.threshold) / max(1e-9, 1.0 - self.threshold))
            out[cell] = self.rest_hz + (self.full_hz - self.rest_hz) * scale
        self.rates = out
        return dict(out)

    def events(self, tick_ms, dt_s=None, phase=None):
        dt = self.dt_s if dt_s is None else float(dt_s)
        rates = self.rates_now()
        out = {}
        for cell in self.bins:
            value = self.phase[cell] + rates[cell] * dt
            if value >= 1.0:
                value -= 1.0
                out[cell] = 1
                self.spikes += 1
                self.sheets += 1
                self.fired[cell] = self.fired.get(cell, 0) + 1
            self.phase[cell] = value
        return out

    def record(self):
        lit = sum(1 for value in self.light.values() if value > self.threshold)
        return {
            "sense": "sight",
            "cells": len(self.bins),
            "lattice": [self.columns, self.rows],
            "lit_bins": int(lit),
            "spikes": int(self.spikes),
            "scene": self.last_scene[:8],
            "anatomy": "the cells are the R1-R6 photoreceptors of the connectome",
            "assignment": "proxy: no retinotopy exists in the data (0 of 3377 carry a hex "
                          "coordinate), so cells are dealt over a lattice",
        }


class Sensorium:
    """Every sense at once, in the interface a closed loop already expects."""

    def __init__(self, senses):
        self.senses = [sense for sense in senses if sense is not None]

    def events(self, tick_ms, dt_s=0.001, phase=None):
        out = {}
        for sense in self.senses:
            out.update(sense.events(tick_ms, dt_s, phase))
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

# A touch cell is a bristle that enters through a leg or abdominal nerve; a smell cell is
# an olfactory receptor neuron typed by its receptor; a sight cell is an R1-R6
# photoreceptor.  These three predicates are the only place the classes are written down.
TOUCH_SUBCLASSES = ("leg bristle", "mechanosensory bristle", "wing bristle")
SMELL_PREFIX = "ORN_"
SIGHT_TYPE = "R1-R6"


def cells_from_annotations(annotations):
    """Sort the connectome's sensory cells into the three channels.

    Returns a dict with 'touch' keyed by entry nerve, 'smell' keyed by receptor type and
    'sight' as a flat list, which is the shape each encoder takes.  A cell whose type or
    nerve is missing is left out rather than guessed in.
    """
    ids = annotations["bodyId"]
    subclass = annotations.get("subclass") or [None] * len(ids)
    nerve = annotations.get("entryNerve") or [None] * len(ids)
    cell_type = annotations.get("type") or [None] * len(ids)
    touch, smell, sight = {}, {}, []
    for index, cell in enumerate(ids):
        cell = int(cell)
        kind = subclass[index]
        if kind in TOUCH_SUBCLASSES:
            entry = nerve[index]
            if entry:
                touch.setdefault(str(entry), []).append(cell)
            continue
        typed = str(cell_type[index] or "")
        if typed.startswith(SMELL_PREFIX):
            smell.setdefault(typed, []).append(cell)
        elif typed == SIGHT_TYPE:
            sight.append(cell)
    return {"touch": touch, "smell": smell, "sight": sight}


def sensorium_from_annotations(body, annotations, *, touch=True, smell=True, sight=True,
                               proprioception=None):
    """Build the sensorium a closed episode runs with, from one annotation table."""
    cells = cells_from_annotations(annotations)
    senses = []
    if proprioception is not None:
        senses.append(proprioception)
    if touch:
        senses.append(ContactSense(body, cells["touch"]))
    if smell:
        senses.append(Olfaction(cells["smell"]))
    if sight:
        senses.append(Vision(cells["sight"]))
    return Sensorium(senses)
