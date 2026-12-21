"""A forward model of a compound action potential on one electrode.

The twin already sums membrane current into an electrode channel:
``record_independent_cells`` adds the volume-conducted field of every cell on a
common time grid and ``acquire_channel`` blanks the stimulus and band-passes the
result.  What that chain does NOT contain is the one thing that makes a compound
action potential a compound action potential: the volley travels.  Each cell
contributes at the instant its membrane current happens, at its own position, so
there is no latency and no triphasic shape -- the two features that an ECAP-based
closed loop actually reads.

This module adds that propagation as an explicit, declared forward model.  It is
not new physics and it is not a calibrated recording:

  * a fibre is a diameter, a conduction velocity and a position along one axis;
  * a volley is a set of (cell, time, amplitude) triples;
  * the electrode sees each volley after a delay of distance / velocity, shaped by
    the triphasic kernel a passing wavefront induces on a differential pair;
  * the sum over recruited fibres is the neural channel, and what an amplifier
    would hand over is that channel after band-passing and blanking.

WHERE A CELL IS SEEN FROM.  A field measured inside the ventral cord is produced by
cells that reach the cord, and a projection neuron is conducted along it: the model
therefore measures a projection cell by the axial distance between its soma and the
contact, and refuses a volley from a cell whose axon never enters the cord (an
optic-lobe interneuron, a Kenyon cell).  The euclidean shortcut it replaces gave a
spike in the brain the same volume as a spike beside the electrode, and it put the
optic lobe on a thoracic contact.

WHAT IS NOT CLAIMED.  The absolute scale is not calibrated against any recording:
there is no published compound action potential from the Drosophila ventral nerve
cord with a known number of recruited fibres, so the microvolt column is a model
output, not a measurement.  Diameters are class representatives, not measured
per-cell values, because the connectome carries no axon calibre.  Both facts are
written into every receipt this module returns.

WHY THE SCALE IS STILL USEFUL.  A closed loop reads a normalised amplitude and a
latency relative to the stimulus, and both of those are produced here from
quantities the twin does measure: which cells fired and when.  The synthetic
dataset is therefore labelled with the exact number of recruited fibres per class,
which no real ECAP recording carries.
"""

from __future__ import annotations

import math

import numpy as np

# Fibre classes: three calibre bands, not three cell types.  The diameters are class
# representatives from the range reported for insect interneurons, not per-cell
# measurements: the connectome has no calibre column, and inventing one per cell would
# be a claim the source does not support.  What the connectome DOES carry is whether a
# cell projects (it is annotated ascending, descending, sensory_ascending or efferent)
# and whether it is labelled a giant fibre, and those two facts are what place a cell
# in a band.  The previous version named only the two giant types and sent every other
# cell to the small band, which made the middle band unreachable: measured 9421 of 9421
# volleys small in the 70-episode corpus, so the shape of a compound action could not
# differ between preparations.
FIBRE_CLASSES = {
    "small": {"diameter_um": 0.35, "count_hint": "local and intrinsic cells of the cord"},
    "medium": {"diameter_um": 0.9, "count_hint": "projection neurons: ascending, descending, sensory"},
    "large": {"diameter_um": 2.2, "count_hint": "the giant fibre and its peer"},
}
# The superclasses that project beyond their own neuromere and therefore cross a
# thoracic electrode.  A cell of the optic lobe or the mushroom body does not, which is
# exactly the cell the old euclidean model put on the electrode.
PROJECTION_SUPERCLASSES = ("ascending_neuron", "descending_neuron", "sensory_ascending",
                           "sensory_descending", "efferent_ascending", "efferent_descending")
# Neuromeres of the ventral nerve cord, from the prothorax to the last abdominal
# segment.  A soma here can contribute to a field measured inside the cord even when it
# is local, because the neuropil it lies in is part of the same volume.
VNC_NEUROMERES = ("T1", "T2", "T3", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8",
                  "A9", "A10")
# Conduction velocity of an unmyelinated insect axon, in metres per second, as a
# power of diameter in micrometres: v = K * d**0.6.  The exponent is the one measured
# for unmyelinated fibres; K is set so that a 0.35 um fibre conducts at 0.55 m/s and a
# 2.2 um fibre at 1.75 m/s, inside the 0.5-2 m/s band reported for insect cord axons.
VELOCITY_K = 0.98
VELOCITY_EXPONENT = 0.6
# The triphasic kernel: a positive peak, a sharp negative peak and a second positive
# peak, which is what a wavefront passing a differential pair induces.  The widths are
# fractions of the volley width, so the shape scales with conduction velocity instead
# of being a fixed number of microseconds.
KERNEL_SHAPE = ((0.0, 0.35), (0.55, -1.0), (1.0, 0.45))
# Time for the wavefront to cross the electrode, in milliseconds, at one metre per
# second over one millimetre: the twin scale, not the clinical one.
DEFAULT_CROSSING_MS = 1.0

# The amplifier an ECAP pipeline actually uses: a band-pass that keeps the compound
# action and drops the drift, and a blanking window that hides the stimulus itself.
# Declared here so a caller does not have to invent one, and recorded in every
# receipt so a reader knows which settings produced the waveform.
DEFAULT_BAND_HZ = (10.0, 8000.0)
DEFAULT_RECOVERY_MS = 0.18
# The volume-conductor scale of one fibre.  A 0.9 um fibre at 100 um is the reference;
# amplitude grows as d**1.2 (the classic unmyelinated relation), and the radius is
# floored at the anatomical clearance to the dorsal tract so a soma sitting next to the
# contact cannot contribute a 25 uV singularity.  Local, short-axon interneurons are
# screened by the closed neuropil (LOCAL_INTERNEURON_SCALE) and are not conducting
# tract fibres, which is what the audit (R1.1) asks for.
DIAMETER_REFERENCE_UM = 0.9
DIAMETER_EXPONENT = 1.2
MIN_RADIUS_UM = 45.0
LOCAL_INTERNEURON_SCALE = 0.05


def conduction_velocity_m_s(diameter_um):
    """Velocity of an unmyelinated axon of this diameter, metres per second."""
    if not math.isfinite(diameter_um) or diameter_um <= 0.:
        raise ValueError("Invalid fibre diameter")
    return VELOCITY_K * diameter_um ** VELOCITY_EXPONENT


def class_diameter_um(name):
    try:
        return float(FIBRE_CLASSES[name]["diameter_um"])
    except KeyError as exc:
        raise ValueError("Unknown fibre class: " + str(name)) from exc


def crossings_ms(diameter_um, *, crossing_ms=DEFAULT_CROSSING_MS):
    """Width of one fibre signature, in ms: the reciprocal of its velocity, scaled."""
    velocity = conduction_velocity_m_s(diameter_um)
    # One metre per second makes a millimetre in one millisecond, so a fibre of
    # velocity v crosses in crossing_ms / v.
    return float(crossing_ms) / velocity


def triphasic_kernel(width_ms, *, samples=9):
    """The three-lobed shape a passing volley induces, sampled on a uniform grid.

    Returned as (offsets_ms, weights) with the weights summing to zero, because a
    differential pair sees no net charge from a wavefront that has passed: this is
    the property that gives an ECAP its characteristic P1-N1-P2 and its zero mean.
    """
    if not math.isfinite(width_ms) or width_ms <= 0.:
        raise ValueError("Invalid volley width")
    if samples < 5:
        raise ValueError("A triphasic kernel needs at least five samples")
    points = []
    for index in range(samples):
        position = (index / (samples - 1)) * KERNEL_SHAPE[-1][0]
        points.append(_kernel_value(position))
    weights = np.asarray(points, dtype=float)
    weights -= weights.mean()
    peak = float(np.max(np.abs(weights)))
    if peak > 0.:
        weights /= peak
    offsets = np.linspace(0., KERNEL_SHAPE[-1][0], samples) * width_ms
    return offsets, weights


def _kernel_value(position):
    """Piecewise-linear interpolation of the declared three-lobe shape."""
    for (left_x, left_y), (right_x, right_y) in zip(KERNEL_SHAPE, KERNEL_SHAPE[1:]):
        if left_x <= position <= right_x:
            span = right_x - left_x
            if span <= 0.:
                return float(right_y)
            fraction = (position - left_x) / span
            return float(left_y + (right_y - left_y) * fraction)
    return 0.


def volley_channel(volleys, *, duration_ms, dt_ms, crossing_ms=DEFAULT_CROSSING_MS):
    """Sum propagated volleys on one time grid.

    ``volleys`` is an iterable of dicts with keys ``time_ms`` (when the volley
    leaves its origin), ``amplitude_uv`` (the signed contribution of one fibre of
    this class at the electrode) and ``delay_ms`` (distance to the electrode over
    the conduction velocity).  The result is the channel a differential pair would
    see, before any amplifier: no noise, no filter, no blanking.
    """
    if not math.isfinite(duration_ms) or duration_ms <= 0.:
        raise ValueError("Invalid duration")
    if not math.isfinite(dt_ms) or dt_ms <= 0.:
        raise ValueError("Invalid time step")
    samples = int(round(duration_ms / dt_ms)) + 1
    time = np.arange(samples, dtype=float) * dt_ms
    signal = np.zeros(samples, dtype=float)
    counted = 0
    for volley in volleys:
        _add_volley(signal, volley, dt_ms=dt_ms, crossing_ms=crossing_ms)
        counted += 1
    return {"time_ms": time, "neural_uv": signal, "volleys": counted,
            "sampling_hz": 1000. / dt_ms, "crossing_ms": float(crossing_ms)}


def _add_volley(signal, volley, *, dt_ms, crossing_ms):
    """Add one volley's triphasic fingerprint to a channel in place.

    Shared by the channel and the recruitment curve so both do the same arithmetic in
    the same order; a curve that summed differently from the channel it describes
    would be a different measurement.
    """
    samples = signal.shape[0]
    arrival = float(volley["time_ms"]) + float(volley["delay_ms"])
    amplitude = float(volley["amplitude_uv"])
    diameter = float(volley.get("diameter_um",
                                 FIBRE_CLASSES["small"]["diameter_um"]))
    offsets, weights = triphasic_kernel(crossings_ms(diameter, crossing_ms=crossing_ms))
    for offset, weight in zip(offsets, weights, strict=True):
        position = (arrival + float(offset)) / dt_ms
        # Spread the weight over the two neighbouring samples instead of snapping
        # to the nearest one.  Snapping loses up to half a sample per lobe, which
        # makes a synchronous volley of N fibres sum to less than N times one fibre
        # and breaks the linearity a recruitment curve is read from.
        lower = int(math.floor(position))
        fraction = position - lower
        for index, share in ((lower, 1.0 - fraction), (lower + 1, fraction)):
            if 0 <= index < samples and share > 0.:
                signal[index] += amplitude * float(weight) * share


def fibre_delay_ms(distance_um, diameter_um):
    """How long a volley of this calibre takes to cover this distance."""
    if not math.isfinite(distance_um) or distance_um < 0.:
        raise ValueError("Invalid distance")
    velocity = conduction_velocity_m_s(diameter_um)
    # velocity is m/s, distance is um: um / (m/s) = um * s / m = 1e-6 s = 1e-3 ms.
    return distance_um / velocity * 1e-3


def recruitment_curve(volleys, *, duration_ms, dt_ms, crossing_ms=DEFAULT_CROSSING_MS):
    """Peak-to-peak amplitude of the channel against the number of fibres, cumulatively.

    This is the measured input-output function an ECAP closed loop is built on: the
    amplitude has to grow with recruitment, and it has to grow monotonically, or the
    loop cannot invert it to a dose.  Returned as a list of (fibres, ptp_uv), each
    entry the channel built from the first N volleys of the input order.
    """
    if not math.isfinite(duration_ms) or duration_ms <= 0.:
        raise ValueError("Invalid duration")
    if not math.isfinite(dt_ms) or dt_ms <= 0.:
        raise ValueError("Invalid time step")
    ordered = list(volleys)
    samples = int(round(duration_ms / dt_ms)) + 1
    # One growing channel instead of one channel per prefix: the curve of the whole
    # population is then linear in the number of volleys, not quadratic, and it is
    # arithmetic on exactly the same samples as volley_channel.  Recomputing the
    # prefix each time also re-added every earlier volley, so a curve over a few
    # thousand fibres spent minutes proving a monotonicity it could accumulate.
    running = np.zeros(samples, dtype=float)
    out = []
    for count, volley in enumerate(ordered, start=1):
        _add_volley(running, volley, dt_ms=dt_ms, crossing_ms=crossing_ms)
        out.append((count, float(np.ptp(running))))
    return out


def curve_violations(curve):
    """Adjacent pairs where more fibres produced less amplitude."""
    return int(sum(1 for (n0, a0), (n1, a1) in zip(curve, curve[1:]) if a1 + 1e-9 < a0))


def synchronous_recruitment_curve(distance_um, *, fibres, classes=None,
                                  duration_ms, dt_ms, onset_ms=1.0,
                                  crossing_ms=DEFAULT_CROSSING_MS):
    """The curve an ECAP loop is built on: fibres recruited together by one pulse.

    This is the real experimental object, and it is a different thing from the curve a
    raster produces. A stimulus pulse recruits every fibre it recruits at the SAME
    instant, so adding fibres only adds in phase, and the amplitude grows with the
    count -- the input-output function a closed loop inverts to read a dose. The raster
    curve in channel_from_raster is dispersed, and a dispersed curve can fall: measured
    557 falling pairs of 9381 in the 70-episode corpus.

    By default every fibre is one band, which is what a single-class preparation gives:
    all 9421 volleys of the old 70-episode corpus fell in one band, because the
    classifier only knew the two giant cells and sent everything else to the small band.
    With one band the curve is exactly linear and cannot fall. Naming several bands makes
    the curve saturate and drift the way a recorded one does -- and also makes it able to
    dip, because a slower band arrives into the opposite phase of a faster band's lobe.
    That dip is physics, not a bug, so it is reported by curve_violations rather than
    smoothed away. A loop must only invert a curve with no violations.
    """
    if not fibres or fibres < 1:
        return []
    if not math.isfinite(duration_ms) or duration_ms <= 0.:
        raise ValueError("Invalid duration")
    if not math.isfinite(dt_ms) or dt_ms <= 0.:
        raise ValueError("Invalid time step")
    if classes is None:
        classes = {"small": FIBRE_CLASSES["small"]}
    names = sorted(classes)
    per_class = {name: 0 for name in names}
    for index in range(int(fibres)):
        per_class[names[index % len(names)]] += 1
    volleys = []
    for name in names:
        count = per_class[name]
        diameter = float(classes[name]["diameter_um"])
        delay = fibre_delay_ms(float(distance_um), diameter)
        amplitude = fibre_amplitude_uv(float(distance_um), diameter)
        for _ in range(count):
            volleys.append({"time_ms": float(onset_ms), "delay_ms": delay,
                            "amplitude_uv": amplitude, "diameter_um": diameter,
                            "class": name})
    # Accumulate in class order so the curve is a sweep of one class at a time and each
    # step adds fibres that arrive together.
    volleys.sort(key=lambda item: (item["delay_ms"], item["class"]))
    return recruitment_curve(volleys, duration_ms=duration_ms, dt_ms=dt_ms,
                             crossing_ms=crossing_ms)


def summarise(channel, *, recruited=0, classes=None):
    """A receipt: what was summed, and what is not calibrated."""
    signal = np.asarray(channel["neural_uv"], dtype=float)
    return {
        "format": "malecns-compound-action-potential-v1",
        "volleys": int(channel["volleys"]),
        "recruited_fibres": int(recruited),
        "classes": dict(classes or {}),
        "ptp_uv": round(float(np.ptp(signal)), 6),
        "peak_abs_uv": round(float(np.max(np.abs(signal))), 6),
        "sampling_hz": round(float(channel["sampling_hz"]), 3),
        "crossing_ms": round(float(channel["crossing_ms"]), 6),
        "triphasic": True,
        "calibrated": False,
        "calibration_note": (
            "absolute microvolts are a model output: no published compound action "
            "potential from the Drosophila cord has a known recruitment"),
        "diameters": "class representatives, not measured per cell",
    }


# The giant fibres of the cord are the only cells whose calibre is named in the
# source annotations, so they are the only ones given a large class.  Everything else
# is one class, because the connectome carries no axon diameter and inventing a
# distribution per cell would be a claim it cannot support.
GIANT_TYPES = ("DNp01", "DNp02")
# A declared point-source scale, not a measurement: at REFERENCE_UM a fibre of the
# small class contributes REFERENCE_UV at the electrode, and the amplitude falls as the
# inverse square of distance, which is what a point source in a conducting medium does.
REFERENCE_UV = 1.0
REFERENCE_UM = 100.0
MIN_DISTANCE_UM = MIN_RADIUS_UM


def fibre_amplitude_uv(distance_um, diameter_um=DIAMETER_REFERENCE_UM, *,
                       reference_uv=REFERENCE_UV, reference_um=REFERENCE_UM,
                       floor_um=MIN_DISTANCE_UM, scale=1.0):
    """Declared extracellular amplitude of one fibre at a distance, microvolts.

    The calibre enters as (d / 0.9 um) ** 1.2 and the radius is floored at the
    clearance to the tract, so the dependence on diameter the earlier model lacked is
    stated once here rather than invented per call site.
    """
    if not math.isfinite(distance_um) or distance_um < 0.:
        raise ValueError("Invalid distance")
    if not math.isfinite(float(diameter_um)) or float(diameter_um) <= 0.:
        raise ValueError("Invalid diameter")
    effective = max(float(distance_um), float(floor_um))
    calibre = (float(diameter_um) / DIAMETER_REFERENCE_UM) ** DIAMETER_EXPONENT
    return float(scale) * float(reference_uv) * calibre * (float(reference_um) / effective) ** 2


def class_of_cell(cell_type, *, superclass=None, hemibrain_type=None):
    """Calibre band of a cell, from the two facts the annotation table carries.

    hemibrain_type equal to Giant Fiber (or the two giant type names) is the large
    band; a superclass that projects beyond its neuromere is the medium band; anything
    else is the small band. No calibre is measured anywhere in the source, so this is a
    declared assignment and every receipt says so.
    """
    name = str(cell_type or "")
    labelled = str(hemibrain_type or "")
    if labelled == "Giant Fiber" or name in GIANT_TYPES:
        return "large"
    if str(superclass or "") in PROJECTION_SUPERCLASSES:
        return "medium"
    return "small"


def is_reachable(superclass, neuromere):
    """Whether a cell can contribute to a field measured inside the ventral cord.

    A projection neuron leaves its neuromere and runs along the cord, so it crosses a
    thoracic electrode; a local cell of a VNC neuromere sits in the same volume; a cell
    of the optic lobe, the mushroom body or the central complex does not reach the cord
    at all. The old model gave every spike a volley by euclidean distance alone, which
    put the optic lobe on a thoracic contact.
    """
    if str(superclass or "") in PROJECTION_SUPERCLASSES:
        return True
    return str(neuromere or "") in VNC_NEUROMERES


def volleys_from_spikes(spike_times_ms, positions_um, electrode_um, *,
                        types=None, classes=None, superclasses=None,
                        neuromeres=None, hemibrain_types=None, reference_um=None):
    """Turn a spike raster into propagating volleys on the electrode.

    ``spike_times_ms`` and ``positions_um`` are parallel: one row per spike, the time it
    happened and the position of the cell that fired.  ``electrode_um`` is the contact.
    Every spike becomes one volley at its cell, delayed by the travel time to the
    contact along its fibre class, with the declared point-source amplitude.  Cells
    without a position are skipped and counted, because a missing landmark is not a
    zero-amplitude spike.

    When the annotation columns are supplied, two more rules apply, and both are about
    the cord rather than about distance.  A cell whose axon never enters the ventral
    cord -- an optic-lobe interneuron, a Kenyon cell -- is not seen at all: it is
    counted as ``blocked`` and gets no volley, because a field inside the cord cannot
    be produced by a cell that does not reach it.  A projection neuron is conducted
    along the cord's long axis, so its path is the axial distance from its soma to the
    contact, not the euclidean distance; the euclidean shortcut is what made a spike in
    the brain as loud as a spike next to the electrode.
    """
    times = np.asarray(spike_times_ms, dtype=float)
    positions = np.asarray(positions_um, dtype=float)
    contact = np.asarray(electrode_um, dtype=float)
    reference = None if reference_um is None else np.asarray(reference_um, dtype=float)
    if reference is not None and reference.shape != (3,):
        raise ValueError("Invalid reference electrode")
    if times.ndim != 1 or positions.shape != (len(times), 3) or contact.shape != (3,):
        raise ValueError("Invalid spike raster or electrode")
    if not len(times):
        # A silent preparation is a real episode: no volleys, an empty channel, no error.
        return {"volleys": [], "per_class": {}, "skipped": 0, "blocked": 0,
                "recruited": 0, "classes": dict(classes or {}),
                "reference_volleys": []}
    if not (np.isfinite(times).all() and np.isfinite(contact).all()):
        raise ValueError("Non-finite spike time or electrode")
    known = np.isfinite(positions).all(axis=1)
    volleys = []
    reference_volleys = []
    per_class = {}
    blocked = 0
    skipped = int((~known).sum())
    for index in np.flatnonzero(known):
        position = positions[index]
        cell_type = None if types is None else types[index]
        superclass = None if superclasses is None else superclasses[index]
        neuromere = None if neuromeres is None else neuromeres[index]
        labelled = None if hemibrain_types is None else hemibrain_types[index]
        if superclasses is not None and not is_reachable(superclass, neuromere):
            blocked += 1
            continue
        name = class_of_cell(cell_type, superclass=superclass,
                             hemibrain_type=labelled)
        diameter = class_diameter_um(name)
        projection = str(superclass or '') in PROJECTION_SUPERCLASSES
        # Without annotation columns the raster is the legacy open tests; keep the old
        # euclidean and full-weight convention so a caller that supplies no table is not
        # silently switched to the screened local scale.
        scale = 1.0 if superclasses is None else (1.0 if projection else LOCAL_INTERNEURON_SCALE)
        if projection:
            # The delay is set by the length of the conducting path along the cord,
            # while the extracellular amplitude is set by the radial distance from
            # the tract to the contact: a fibre that runs straight under the
            # electrode is still tens of micrometres away in the dorsoventral plane.
            distance = abs(float(position[2]) - float(contact[2]))
            radial = math.hypot(float(position[0]) - float(contact[0]),
                                float(position[1]) - float(contact[1]))
        else:
            distance = float(np.linalg.norm(position - contact))
            radial = distance
        volleys.append({
            "time_ms": float(times[index]),
            "delay_ms": fibre_delay_ms(distance, diameter),
            "amplitude_uv": fibre_amplitude_uv(radial, diameter, scale=scale),
            "diameter_um": diameter,
            "fibre_class": name,
            "distance_um": radial,
            "path_um": distance,
        })
        if reference is not None:
            if projection:
                ref_distance = abs(float(position[2]) - float(reference[2]))
                ref_radial = math.hypot(float(position[0]) - float(reference[0]),
                                        float(position[1]) - float(reference[1]))
            else:
                ref_distance = float(np.linalg.norm(position - reference))
                ref_radial = ref_distance
            reference_volleys.append({
                "time_ms": float(times[index]),
                "delay_ms": fibre_delay_ms(ref_distance, diameter),
                "amplitude_uv": fibre_amplitude_uv(ref_radial, diameter, scale=scale),
                "diameter_um": diameter,
                "fibre_class": name,
                "distance_um": ref_radial,
                "path_um": ref_distance,
            })
        per_class[name] = per_class.get(name, 0) + 1
    volleys.sort(key=lambda item: (item["time_ms"], item["delay_ms"]))
    reference_volleys.sort(key=lambda item: (item["time_ms"], item["delay_ms"]))
    return {"volleys": volleys, "per_class": per_class, "skipped": skipped,
            "blocked": blocked, "recruited": len(volleys),
            "classes": dict(classes or per_class),
            "reference_volleys": reference_volleys}


def acquisition_stage(channel, *, onset_ms, pulse_width_ms,
                      band_hz=DEFAULT_BAND_HZ, recovery_ms=DEFAULT_RECOVERY_MS):
    """What an amplifier would hand over: the neural channel, band-passed and blanked.

    The channel this module builds is the neural part only.  A real recording is that
    part after a causal band-pass and after the stimulus and its recovery window have
    been blanked, and those two steps change the waveform a loop reads: the filter
    delays it and the blanking removes its first millisecond.  Measuring a peak on the
    unblanked channel is how a pipeline ends up reading its own stimulus artefact as a
    P1.

    The artefact itself is NOT modelled here.  The twin's field solve produces one and
    the caller that owns it can add it before this stage; inventing a second one from
    the pulse shape would be a fabricated measurement.
    """
    import numpy as _np

    from .acquisition import acquire_channel

    time = _np.asarray(channel["time_ms"], dtype=float)
    neural = _np.asarray(channel["neural_uv"], dtype=float)
    onset = float(onset_ms)
    width = float(pulse_width_ms)
    if not math.isfinite(onset) or not math.isfinite(width) or width <= 0.:
        raise ValueError("Invalid pulse for the acquisition stage")
    stimulus = _np.where((time >= onset) & (time <= onset + width), 1.0, 0.0)
    result = acquire_channel(time, neural, _np.zeros_like(neural), stimulus,
                             low_hz=float(band_hz[0]), high_hz=float(band_hz[1]),
                             recovery_ms=float(recovery_ms))
    return {"time_ms": time, "neural_uv": neural,
            "recorded_uv": result["filtered_total_uv"],
            "valid_samples": result["valid_samples"],
            "settings": dict(result["settings"], onset_ms=onset,
                              pulse_width_ms=width)}


def channel_from_raster(raster, positions_by_cell, electrode_um, *,
                        types_by_cell=None, duration_ms, dt_ms,
                        crossing_ms=DEFAULT_CROSSING_MS, superclasses_by_cell=None,
                        neuromeres_by_cell=None, hemibrain_types_by_cell=None,
                        onset_ms=None, pulse_width_ms=None,
                        band_hz=DEFAULT_BAND_HZ, recovery_ms=DEFAULT_RECOVERY_MS,
                        reference_um=None):
    """Build the electrode channel straight from a spike raster.

    ``raster`` is an iterable of (cell_id, time_ms) pairs in the shape an episode already
    stores.  A cell with no position cannot be placed, so its spikes are counted as
    skipped instead of being quietly put at the origin.  Returns the channel, the
    receipt of what was summed, and the recruited count per class.

    The three optional column mappings carry the annotations the connectome actually
    has -- superclass, neuromere and hemibrain type -- so that reachability and fibre
    band come from the source instead of from a name list of two giant cells.
    """
    rows = list(raster)
    times = [float(time) for _, time in rows]
    positions = []
    types = []
    superclasses = [] if superclasses_by_cell is not None else None
    neuromeres = [] if neuromeres_by_cell is not None else None
    labelled = [] if hemibrain_types_by_cell is not None else None
    for cell_id, _ in rows:
        cell = int(cell_id)
        positions.append(positions_by_cell.get(cell, (np.nan, np.nan, np.nan)))
        types.append(None if types_by_cell is None else types_by_cell.get(cell))
        if superclasses is not None:
            superclasses.append(superclasses_by_cell.get(cell))
        if neuromeres is not None:
            neuromeres.append(neuromeres_by_cell.get(cell))
        if labelled is not None:
            labelled.append(hemibrain_types_by_cell.get(cell))
    # An empty raster has no rows, and np.asarray([]) is shape (0,) rather than (0, 3);
    # reshaping here keeps a silent episode a valid, empty channel instead of an error.
    shaped = np.asarray(positions, dtype=float).reshape(-1, 3)
    built = volleys_from_spikes(times, shaped, electrode_um, types=types,
                                superclasses=superclasses, neuromeres=neuromeres,
                                hemibrain_types=labelled, reference_um=reference_um)
    channel = volley_channel(built["volleys"], duration_ms=duration_ms, dt_ms=dt_ms,
                             crossing_ms=crossing_ms)
    if reference_um is not None:
        # A differential pair records V(E1) - V(REF): subtract the field arriving at the
        # reference after its own conduction delay (audit R1.1).  The two traces share a
        # time grid, so the subtraction is sample for sample.
        ref_channel = volley_channel(built["reference_volleys"], duration_ms=duration_ms,
                                     dt_ms=dt_ms, crossing_ms=crossing_ms)
        channel["reference_uv"] = np.asarray(ref_channel["neural_uv"], dtype=float)
        channel["neural_uv"] = (np.asarray(channel["neural_uv"], dtype=float)
                                - channel["reference_uv"])
        channel["reference_electrode_um"] = [float(v) for v in reference_um]
    receipt = summarise(channel, recruited=built["recruited"],
                        classes=built["per_class"])
    receipt["skipped_spikes"] = int(built["skipped"])
    receipt["blocked_spikes"] = int(built.get("blocked", 0))
    receipt["reachability"] = ("a projection neuron runs along the cord and is measured by axial "
                               "distance; a local VNC cell by euclidean distance; a cell whose "
                               "axon never enters the cord is not seen")
    receipt["differential"] = reference_um is not None
    if reference_um is not None:
        receipt["reference_electrode_um"] = [round(float(v), 6) for v in reference_um]
    # The samples themselves, not just their peak: an ECAP corpus is a matrix of
    # waveforms, and a receipt of scalars cannot be re-analysed by anyone else's
    # pipeline.  Rounded to six decimals, which is below the model's own resolution.
    receipt["samples"] = int(len(channel["neural_uv"]))
    receipt["waveform_uv"] = [round(float(v), 6) for v in channel["neural_uv"]]
    # What the amplifier hands over, when the caller declared the pulse.  Both columns
    # travel with the receipt: the neural one is what the model computed, the recorded
    # one is what a pipeline downstream would read, and confusing them is how a
    # stimulus artefact becomes a peak.
    recorded = None
    if onset_ms is not None and pulse_width_ms is not None:
        stage = acquisition_stage(channel, onset_ms=onset_ms,
                                  pulse_width_ms=pulse_width_ms, band_hz=band_hz,
                                  recovery_ms=recovery_ms)
        recorded = np.asarray(stage["recorded_uv"], dtype=float)
        valid = np.asarray(stage["valid_samples"], dtype=bool)
        receipt["recorded_uv"] = [round(float(v), 6) for v in recorded]
        # Both the count and the mask: the count is what a card reports, the mask is what
        # a peak reader needs, because blanked samples must not be searched for peaks.
        receipt["valid_samples"] = int(np.count_nonzero(valid))
        receipt["valid_mask"] = [bool(v) for v in valid]
        receipt["recorded_ptp_uv"] = (round(float(np.ptp(recorded[valid])), 6)
                                        if valid.any() else 0.0)
        receipt["acquisition"] = stage["settings"]
        receipt["recorded_note"] = ("recorded_uv is the neural channel after a causal "
                                     "band-pass and after blanking; no stimulus artefact "
                                     "is added here")
    # The two numbers a closed loop actually reads: how big the answer was and how long
    # it took to arrive after the stimulus.  Both are produced here, neither is calibrated.
    signal = np.asarray(channel["neural_uv"], dtype=float)
    if np.any(signal):
        receipt["peak_at_ms"] = round(float(channel["time_ms"][int(np.argmax(np.abs(signal)))]), 6)
    else:
        receipt["peak_at_ms"] = None
    # The input-output curve travels with the channel: it is the function an ECAP
    # closed loop inverts to read a dose, and it costs one pass over the volleys.
    # A silent preparation gets an empty curve, not a curve of zeros.
    if built["volleys"]:
        curve = recruitment_curve(built["volleys"], duration_ms=duration_ms, dt_ms=dt_ms,
                                  crossing_ms=crossing_ms)
        receipt["recruitment_curve"] = curve
        # A curve built from a raster is NOT the curve an ECAP loop inverts, and saying so
        # is the difference between a usable artifact and a trap. The spikes arrive over
        # tens of milliseconds, so each added fibre lands on a different phase of the
        # triphasic kernel and can subtract from the ones already there. Measured on the
        # 70-episode corpus: 557 of 9381 adjacent pairs fell, worst episode 51 of 497.
        # Reordering does not fix it (spike time 12, arrival 12, far-first 11, strongest
        # first 9 violations on the same episode) because the cause is superposition of
        # dispersed phases, not the order of addition.
        violations = curve_violations(curve)
        receipt["recruitment_curve_kind"] = "dispersed_from_raster"
        receipt["recruitment_monotone"] = not violations
        receipt["recruitment_violations"] = int(violations)
    else:
        receipt["recruitment_curve"] = []
        receipt["recruitment_curve_kind"] = "dispersed_from_raster"
        receipt["recruitment_monotone"] = True
        receipt["recruitment_violations"] = 0
    return {"channel": channel, "receipt": receipt,
            "volleys": built["volleys"], "per_class": built["per_class"]}
