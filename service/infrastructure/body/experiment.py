"""One pain episode, end to end: stimulus, connectome, body, record.

This is the seam the dataset needs. Until now the four ingredients lived in four
probes: the forced network produced a raster, the body walked on its own gait, the
episode record knew how to hold all of it, and the nociception series knew which
cells an abdominal stimulus reaches. This module puts them in one function so that
an episode is a call, not a script.

Two deliberate limits, both measured elsewhere and both stated here so nobody reads
the output as more than it is:

  * the stimulus is applied by FORCING cells to fire. That is how the whole
    nociception series was measured (run_forced_network), because the field solve
    over the full population costs about twenty minutes per point. A forced burst is
    the connectome half of the experiment; the field half is joined in by the caller
    that owns one, through the electrode argument;
  * the body's wings are driven by a flight programme rather than by the thorax's
    stretch-activated muscle, so what an episode reports for flight is the beat the
    wing motor neurons commanded and the lift that beat produces, not a spike-by-spike
    reconstruction of a 200 Hz oscillation (see flight.py for why that cannot be
    reconstructed at a 1 ms control grid).

Units: the twin works in centimetres, radians and seconds; the stimulus is given in
micrometres and nanoamperes so that it matches the field configuration.
"""

from __future__ import annotations

import json
import math

import numpy as np

from . import echelons as echelon_module
from .coupled import LOOP_GAIN
from .episode import Episode
from .loop import BehaviourLoop
from .motors import lateral_of_muscle
from .twin import TwinBody

# A stimulus is a pulse, not a step: 2-3 ms is what the field configuration applies,
# and the connectome is driven on the same grid.
# 25 ms of closed-loop warm-up before the pulse: the network starts cold (voltage
# uniform 0..2 mV against a 7 mV threshold) and needs a few milliseconds to reach the
# stationary background the behaviour produces; a pulse at 3 ms hit a network that had
# not yet fired once (audit R0.2).
DEFAULT_ONSET_MS = 25
DEFAULT_DURATION_MS = 140
# Width of the pulse the record declares. It is a protocol parameter that travels with
# every episode, because an export that hard-codes it makes every latency in a corpus
# wrong by the difference between the declared and the applied pulse.
DEFAULT_PULSE_WIDTH_MS = 0.12


def _raster(result, ids):
    """Turn the network result into a millisecond -> neuron -> count mapping.

    run_forced_network reports POSITIONS in the graph, not body ids. Reading them as
    ids silently maps every spike onto the wrong cell, which is how an earlier build
    reported zero muscles reached for any stimulus; the conversion is done here once.
    """
    spikes = np.asarray(result["spike_neurons"])
    times = np.asarray(result["spike_times_ms"])
    raster = {}
    for position, when in zip(spikes.tolist(), times.tolist()):
        neuron = int(ids[int(position)])
        tick = int(round(float(when)))
        burst = raster.setdefault(tick, {})
        burst[neuron] = burst.get(neuron, 0) + 1
    return raster


def _soma_positions_um(graph):
    """Soma landmarks in micrometres, keyed by body id.

    The connectome stores voxel corners of the soma (or, when the soma is not traced,
    the to-soma landmark) in 8 nm voxels; 0.008 turns them into micrometres. A cell
    with neither landmark is left out rather than placed at the origin, because an
    origin is inside the first thoracic neuromere and would be a false position.
    """
    info = graph.annotations
    positions = {}
    for index, cell in enumerate(np.asarray(graph.ids).tolist()):
        soma = info["somaLocation"][index]
        root = info["tosomaLocation"][index]
        point = soma if soma is not None else root
        if point is None:
            continue
        positions[int(cell)] = tuple(float(v) * 0.008 for v in point)
    return positions

def _annotation_columns(graph):
    """The four annotation columns the compound-action model needs, by body id.

    They are carried as plain dicts because the model takes one value per spike, and a
    spike raster is a list of ids: looking a cell up in the arrow table once per spike
    would be a hidden cost and a hidden failure mode.
    """
    # An episode may be run against a graph stub that carries ids and nothing else:
    # a silent run never looks a cell up, so demanding a full annotation table here
    # would make the cheapest test of the body pay for a connectome it does not use.
    info = getattr(graph, "annotations", None) or {}
    ids = np.asarray(graph.ids).tolist()
    out = {}
    for column in ('type', 'superclass', 'somaNeuromere', 'hemibrainType'):
        values = info.get(column)
        if values is None:
            continue
        out[column] = {int(cell): values[index] for index, cell in enumerate(ids)}
    return out


def _activity(raster, duration_ms):
    """The per-millisecond spike counter, the channel the electrode trace cannot carry."""
    counts = np.zeros(int(duration_ms) + 1, dtype=np.int64)
    for tick, burst in raster.items():
        if 0 <= tick < len(counts):
            counts[tick] += sum(int(v) for v in burst.values())
    return counts




def _mapped_sides(body):
    """Which flank each mapped motor neuron drives, as {cell: "left"|"right"}.

    A cell that drives muscles on both flanks is left out rather than assigned to one,
    because a laterality index built on a guess is worse than no index at all.
    """
    seen = {}
    for name, ids in body.mapping.items():
        side = lateral_of_muscle(name)
        for neuron in ids:
            seen.setdefault(int(neuron), set()).add(side)
    out = {}
    for neuron, sides in seen.items():
        if sides == {"L"}:
            out[neuron] = "left"
        elif sides == {"R"}:
            out[neuron] = "right"
    return out


_ENCODER_CACHE = {}


def _encoder_ids(graph):
    """The cells of the four body senses, in the shape the echelon split needs.

    Cached per graph object: the walk over four sense tables costs more than an episode
    and the tables do not change between episodes of one corpus.
    """
    key = id(graph)
    if key in _ENCODER_CACHE:
        return _ENCODER_CACHE[key]
    from . import senses as sense_module

    annotations = getattr(graph, "annotations", None) or {}
    cells = sense_module.cells_from_annotations(annotations) if annotations else {}
    ids = set()
    for by_class in (cells.get("touch") or {}).values():
        for group in (by_class or {}).values():
            ids.update(int(c) for c in (group or ()))
    for by_type in (cells.get("smell") or {}).values():
        for group in (by_type or {}).values():
            ids.update(int(c) for c in (group or ()))
    for group in (cells.get("sight") or {}).values():
        ids.update(int(c) for c in (group or ()))
    _ENCODER_CACHE[key] = ids
    return ids


def _echelon_block(graph, body, spike_neurons, spike_times_ms, duration_ms,
                    sense_ticks=None, forced_cells=None):
    """The six-echelon split of one episode, ready for Episode.record_echelons.

    The encode-and-deliver path never puts an encoder cell in the raster, so the raster
    alone would report an animal that felt nothing.  The per-sense tick counts from the
    loop are added here, in the same per-millisecond grid, so the sensory channel and the
    raster channels can be read side by side.

    The cells a stimulus forces are afferents, not encoders: a mechanoreceptor that is
    recruited by the electric field is counted as afferent_evoked even though the same
    cell, when the claw bends it, would be an encoder (audit R1.2).
    """
    columns = _annotation_columns(graph)
    sides = _mapped_sides(body)
    placed = echelon_module.classify(columns, sides, encoder_ids=_encoder_ids(graph))
    for cell in forced_cells or ():
        if int(cell) in placed:
            placed[int(cell)] = "afferent_evoked"
    block = echelon_module.per_tick(spike_neurons, spike_times_ms, placed,
                                    duration_ms=duration_ms, mapped_side=sides)
    if sense_ticks:
        feedback = block["counts"]["sensory_feedback"]
        by_sense = {}
        for name, ticks in sense_ticks.items():
            values = [int(v) for v in ticks]
            by_sense[name] = values
            for tick, value in enumerate(values):
                if 0 <= tick < len(feedback):
                    feedback[tick] += value
        block["sense_events"] = by_sense
        block["sense_totals"] = {name: int(sum(values))
                                 for name, values in by_sense.items()}
    return block


def _curl(body, joints):
    return float(sum(float(body.data.qpos[body.qpos_index[name]]) for name in joints))


def _heading(body):
    """Heading about the vertical axis, radian, from the free joint's quaternion.

    A displacement alone cannot tell an escape to the left from one to the right: both
    move the animal the same distance.  The heading is what carries the side.
    """
    w, x, y, z = [float(value) for value in body.data.qpos[3:7]]
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def _turn_deg(start_rad, end_rad):
    """Signed heading change in degrees, wrapped to (-180, 180]."""
    delta = math.degrees(float(end_rad) - float(start_rad))
    while delta > 180.0:
        delta -= 360.0
    while delta <= -180.0:
        delta += 360.0
    return delta


def run_episode(graph, *, source_cells, current_na, site_um, seed=1,
                duration_ms=DEFAULT_DURATION_MS, onset_ms=DEFAULT_ONSET_MS,
                body=None, loop=None, reason="", electrode=None,
                allow_silent=False, escape_threshold=None, onsets_ms=None,
                flight_recruitment=None, electrode_um=None, fibre_classes=True,
                behaviour=None, pulse_width_ms=DEFAULT_PULSE_WIDTH_MS,
                reference_um=None):
    """Run one stimulus through the connectome and the body and return the record.

    The source_cells argument names the cells the stimulus drives. Which cells a
    stimulus at a given site reaches is the job of the field solve; this function
    takes that as given.

    When electrode_um names a contact, the episode also carries a compound action
    potential: every spike is turned into a volley that travels to the contact at the
    conduction velocity of its fibre class, and the sum of those volleys is recorded
    as an uncalibrated forward model. The stimuli used here fire the whole graph -- a
    forced-network preparation has no way to fire only the ascending layer -- so the
    channel is reported as it is built rather than as a cord volley.
    """
    ids = np.asarray(graph.ids)
    # A zero-dose control is a real episode, so an absent stimulus is spelled None.
    # An empty list stays an error: it means the caller asked for cells and got none,
    # which is a field-solve failure and must not be recorded as silence.
    present = set(int(v) for v in ids)
    cells = [] if source_cells is None else sorted(int(c) for c in source_cells
                                                  if int(c) in present)
    # Two different silences. An absent stimulus is a control and is always allowed.
    # An empty set of cells that the caller meant to drive is a field-solve failure
    # and must not be written down as silence, unless the caller says the dose was
    # below threshold on purpose -- then it is a measured sub-threshold episode.
    if source_cells is not None and not cells and not allow_silent:
        raise ValueError("No source cell is present in the graph")
    silent = not cells

    if silent:
        raster = {}
        activity = np.zeros(int(duration_ms) + 1, dtype=np.int64)
        spikes = np.zeros(0, dtype=np.int64)
        times = np.zeros(0, dtype=float)
    else:
        from ..connectome.forced_network import run_forced_network

        # A stimulus may be a train, not a single pulse. The connectome takes a list
        # of times per cell, so repetition is expressed here rather than by running
        # the network several times: the later pulses then land on a network that the
        # earlier ones have already changed, which is the whole point of asking
        # whether a sub-threshold dose sums.
        times_ms = [int(v) for v in onsets_ms] if onsets_ms else [int(onset_ms)]
        result = run_forced_network(graph, seed=int(seed),
                                    duration_ms=int(duration_ms),
                                    forced_cell_ids=cells,
                                    events={cell: list(times_ms) for cell in cells})
        raster = _raster(result, ids)
        activity = _activity(raster, duration_ms)
        spikes = result["spike_neurons"]
        times = result["spike_times_ms"]

    owner = body is None
    if body is None:
        body = TwinBody()
    if loop is not None:
        control = loop
    elif escape_threshold is None:
        control = BehaviourLoop(body)
    else:
        control = BehaviourLoop(body, escape_threshold=int(escape_threshold))
    # A reused body carries the previous episode in it -- a displaced root, a curled
    # abdomen, an escape already triggered.  Measured in the first corpus run: seed 3
    # at -2400 nA moved 13.9 mm while seed 1 at the same current moved 1.5 mm, which
    # was the previous episode still walking.  The reset is what makes an episode an
    # episode.
    reset = getattr(control, "reset", None)
    if reset is not None:
        reset()
    # Which locomotion programme the legs run.  A corpus of walks and bolts cannot say
    # anything about grooming or backing, and those are behaviours the body was measured
    # to perform (.work/twin/bm2.log), so an episode is allowed to ask for one.
    if behaviour is not None:
        select = getattr(control, "select", None)
        if select is None:
            raise ValueError("This control has no behaviours to select")
        select(behaviour)
    control.settle()

    joints = [name for name in body.qpos_index
              if name.startswith("abdomen") and "abduct" not in name]
    # The caller may command a beat outright.  That is how a flight episode is made:
    # the connectome's wing neurons decide in the animal, and a forced-network
    # preparation cannot produce a 200 Hz drive from a 1 ms raster, so the command is
    # declared rather than inferred when it is not inferred.
    beat = None
    if flight_recruitment is not None:
        start_flight = getattr(control, "start_flight", None)
        if start_flight is not None:
            beat = start_flight(float(flight_recruitment))
    start = body.state()["position_cm"]
    curl0 = _curl(body, joints)
    heading0 = _heading(body)
    heights = []
    for tick in range(1, int(duration_ms) + 1):
        control.advance(0.001, raster.get(tick))
        heights.append(float(body.data.qpos[2]))
    end = body.state()["position_cm"]
    curl1 = _curl(body, joints)
    heading1 = _heading(body)

    # The raster is stored as body ids. run_forced_network reports positions in the
    # graph, so a record that stored them unchanged would name cells that do not exist
    # in any other view of the connectome; the record module says so and this is the one
    # place the conversion happens.
    neuron_ids = np.asarray([int(ids[int(p)]) for p in np.asarray(spikes).tolist()], dtype=np.int64)
    record = Episode(seed=seed, site_um=site_um, current_na=current_na,
                     source_cells=cells, duration_ms=duration_ms, reason=reason,
                     onset_ms=(min(times_ms) if onsets_ms else onset_ms),
                     pulse_width_ms=pulse_width_ms)
    record.record_network(spikes=spikes, spike_neurons=neuron_ids, spike_times_ms=times,
                          activity=activity, cell_ids=ids)

    record.record_echelons(_echelon_block(graph, body, neuron_ids, times,
                                              duration_ms))
    programme = getattr(control, "flight", None)
    airborne = (float(max(heights)) - float(heights[0])) if len(heights) > 1 else 0.0
    record.record_body(start=start, end=end, curl_start=curl0, curl_end=curl1,
                       heading_start_rad=heading0,
                       turn_deg=_turn_deg(heading0, heading1),
                       behaviour=getattr(getattr(control, "behaviour", None), "name", None),
                       escape_latency_ms=control.escape_latency_ms,
                       peak_height_cm=max(heights) if heights else float(body.data.qpos[2]),
                       min_height_cm=min(heights) if heights else float(body.data.qpos[2]),
                       motor_spikes=getattr(control, "motor_spikes", 0),
                       mapped_first_tick_ms=getattr(control, "mapped_first_tick_ms", None),
                       flight=dict(
                           latency_ms=getattr(control, "flight_latency_ms", None),
                           wing_spikes=getattr(control, "wing_spikes", 0),
                           lift_to_weight=(programme.force()["lift_to_weight"]
                                           if programme is not None else 0.0),
                           airborne_cm=airborne,
                           beating=bool(programme is not None and programme.amplitude_rad)))
    if electrode is not None:
        record.record_electrode(**electrode)
    if electrode_um is not None:
        from ..stimulation.compound_action import channel_from_raster

        columns = _annotation_columns(graph)
        reference = (np.asarray(reference_um, dtype=float) if reference_um is not None
                     else None)
        built = channel_from_raster(
            [(int(cell), float(time)) for cell, time in zip(neuron_ids.tolist(),
                                                            times.tolist(),
                                                            strict=True)],
            _soma_positions_um(graph), electrode_um,
            duration_ms=float(duration_ms), dt_ms=0.05,
            # The cell TYPE travels too: the giant fibre is named only there, and a
            # channel built without it puts DNp01 in the medium band, which is how the
            # large band stayed empty even after the model learned about superclasses.
            types_by_cell=columns.get('type'),
            superclasses_by_cell=columns.get('superclass'),
            neuromeres_by_cell=columns.get('somaNeuromere'),
            hemibrain_types_by_cell=columns.get('hemibrainType'),
            # The acquisition stage runs here so the record carries what an amplifier
            # hands over, not only what the model summed. Without the pulse the stage
            # cannot know which samples to blank, so the protocol is passed in.
            onset_ms=float(min(times_ms) if onsets_ms else onset_ms),
            pulse_width_ms=float(pulse_width_ms),
            reference_um=reference)
        receipt = dict(built["receipt"])
        # Say what this channel is not. A forced-network preparation fires every cell it
        # is told to fire, and here it is told to fire the whole graph, so the volley is
        # the whole graph arriving, not the ascending layer of a real cord.
        receipt["preparation"] = "whole_graph_forced"
        receipt["fibre_classes"] = bool(fibre_classes)
        record.record_compound_action(receipt)
    if owner:
        # The caller did not hand a body in, so this call owns it and its state must
        # not leak into the next episode.
        record.body["body_owned"] = True
    return record, control



def run_closed_episode(graph, *, source_cells, current_na, site_um, seed=1,
                       duration_ms=DEFAULT_DURATION_MS, onset_ms=DEFAULT_ONSET_MS,
                       body=None, reason="", electrode=None,
                       sense_cells=None, onsets_ms=None,
                       flight_recruitment=None, escape_threshold=None,
                       outer_senses=True, scene=None, odour=None, deaf=False,
                       electrode_um=None, reference_um=None, fibre_classes=True,
                       allow_silent=False, behaviour=None, loop=None,
                       pulse_width_ms=DEFAULT_PULSE_WIDTH_MS, gain=LOOP_GAIN,
                       silence_sources=True):
    """One episode with the loop closed: the body is heard while the stimulus runs.

    run_episode hands the body a raster that was computed before the body moved, so
    the network cannot react to the pose it produced. Here the graph advances one
    millisecond at a time against the body, and the joint angles the body reached
    are encoded as spikes on the proprioceptive cells and delivered back into the
    same queue the stimulus uses (see coupled.py and proprioception.py).

    ``sense_cells`` is a mapping of sensory class to the body ids that carry it, in
    the shape Proprioception takes. It is taken from the graph's own annotations when it
    is not given: the connectome names the cells, so an episode that claims to be closed
    loop must not depend on a hand-written list that can silently be empty.

    ``deaf`` keeps every encoder running and every body event counted but does not
    deliver one of them to the graph. It is the structural control the comparison needs:
    closed and deaf differ in the one thing under test, at the same gain and same seed.

    ``gain`` is the synaptic gain of the loop, and it is a parameter rather than a
    constant because the whole graph sits close to its own threshold: at the loop
    default the background a walking animal generates is enough to fire the escape
    programme with no stimulus at all, which would make an escape label meaningless.
    The value used is written into the loop receipt, so a corpus can say which gain
    produced it.

    ``electrode_um`` and ``reference_um`` place the recording pair. A closed episode that
    never names them produces a behaviour and no channel, so a corpus built from it
    cannot ask the one question the closed loop exists for -- what the electrode sees
    while the animal reacts. The contact is measured against ``reference_um`` by axial
    distance along the cord, which is why both are needed and neither defaults to the
    stimulus site.
    """
    from . import senses as sense_module
    from .coupled import run_closed_loop
    from .proprioception import Proprioception, cells_from_annotations

    if not sense_cells:
        sense_cells = cells_from_annotations(graph.annotations)
    if not sense_cells:
        raise ValueError("A closed episode needs the sensory cells that close it")

    ids = np.asarray(graph.ids)
    present = {int(v) for v in ids}
    cells = [] if source_cells is None else sorted(int(c) for c in source_cells
                                                  if int(c) in present)
    if source_cells is not None and not cells and not allow_silent:
        raise ValueError("No source cell is present in the graph")
    times_ms = [int(v) for v in onsets_ms] if onsets_ms else [int(onset_ms)]
    # Only the stimulus cells are pushed, at the onsets the caller asked for. An earlier
    # version replayed the whole forced raster and thereby forced the network's own
    # answer as well, which made the closed episode a recording of the open one with
    # body spikes pasted on top.
    forced = {tick: list(cells) for tick in times_ms} if cells else {}

    owner = body is None
    if body is None:
        body = TwinBody()
    # An injected controller is how a caller holds the gait fixed across a corpus: the
    # loop owns the body state, and rebuilding it per episode would reset the phase the
    # previous episode ended on.
    if loop is not None:
        control = loop
    elif escape_threshold is None:
        control = BehaviourLoop(body)
    else:
        control = BehaviourLoop(body, escape_threshold=int(escape_threshold))
    reset = getattr(control, "reset", None)
    if reset is not None:
        reset()
    # Which programme the legs run. A corpus of walks cannot say anything about a groom
    # or a back-up, and the pose is what decides whether a pulse recruits an escape.
    if behaviour is not None:
        select = getattr(control, "select", None)
        if select is None:
            raise ValueError("This control has no behaviours to select")
        select(behaviour)
    control.settle()
    # The side of the stimulus pool, when the caller can tell it: the escape direction
    # is decided by which flank the stimulus recruited, not by a ten-millisecond motor
    # window that the background fills at threshold currents (see loop.py).
    if hasattr(control, "stimulus_side"):
        positions = _soma_positions_um(graph)
        if cells and positions:
            midline = float(np.median([p[0] for p in positions.values()]))
            left = sum(1 for c in cells if c in positions and positions[c][0] > midline)
            right = sum(1 for c in cells if c in positions and positions[c][0] <= midline)
            if left or right:
                control.stimulus_side = (left - right) / float(left + right)
            else:
                control.stimulus_side = None
        else:
            control.stimulus_side = None
    proprioception = Proprioception(body, sense_cells)
    # Touch, smell and sight are built from the same annotation table the proprioceptors
    # came from, so an episode hears everything the connectome has a cell for.  A caller
    # that wants the old proprioception-only loop passes outer_senses=False.
    if outer_senses:
        sense = sense_module.sensorium_from_annotations(
            body, graph.annotations, proprioception=proprioception, scene=scene,
            odour=odour)
    else:
        sense = proprioception

    joints = [name for name in body.qpos_index
              if name.startswith("abdomen") and "abduct" not in name]
    if flight_recruitment is not None:
        start_flight = getattr(control, "start_flight", None)
        if start_flight is not None:
            start_flight(float(flight_recruitment))
    start = body.state()["position_cm"]
    curl0 = _curl(body, joints)
    heading0 = _heading(body)
    heights = []
    curls = []

    def watch(tick, spikes):
        heights.append(float(body.data.qpos[2]))
        curls.append(_curl(body, joints))

    result, control = run_closed_loop(graph, controller=control,
                                      proprioception=proprioception,
                                      duration_ms=int(duration_ms),
                                      forced=forced, source_cells=cells,
                                      seed=int(seed), on_tick=watch,
                                      senses=sense if outer_senses else None,
                                      scene=scene, odour=odour, deaf=bool(deaf),
                                      gain=float(gain),
                                      silence_sources=bool(silence_sources))
    end = body.state()["position_cm"]
    curl1 = _curl(body, joints)
    heading1 = _heading(body)

    spikes = np.asarray(result["spike_neurons"])
    stamps = np.asarray(result["spike_times_ms"])
    neuron_ids = np.asarray([int(ids[int(p)]) for p in spikes.tolist()], dtype=np.int64)
    raster = {}
    for position, when in zip(spikes.tolist(), stamps.tolist()):
        burst = raster.setdefault(int(round(float(when))), {})
        neuron = int(ids[int(position)])
        burst[neuron] = burst.get(neuron, 0) + 1
    activity = _activity(raster, duration_ms)

    record = Episode(seed=seed, site_um=site_um, current_na=current_na,
                     source_cells=cells, duration_ms=duration_ms, reason=reason,
                     onset_ms=(min(times_ms) if onsets_ms else onset_ms),
                     pulse_width_ms=pulse_width_ms)
    record.record_network(spikes=spikes, spike_neurons=neuron_ids,
                          spike_times_ms=stamps, activity=activity, cell_ids=ids)
    record.record_echelons(_echelon_block(graph, body, neuron_ids, stamps,
                                              duration_ms,
                                              sense_ticks=result.get("sense_ticks"),
                                              forced_cells=cells))
    programme = getattr(control, "flight", None)
    airborne = (float(max(heights)) - float(heights[0])) if len(heights) > 1 else 0.0
    # The abdomen curls during the escape and straightens again when flight holds its
    # attitude; the end value alone read that straightening as "no escape" (audit R1.3).
    min_curl = min(curls) if curls else min(curl0, curl1)
    max_curl = max(curls) if curls else max(curl0, curl1)
    record.record_body(start=start, end=end, curl_start=curl0, curl_end=curl1,
                       min_curl_change_rad=float(min_curl - curl0),
                       max_curl_change_rad=float(max_curl - curl0),
                       heading_start_rad=heading0,
                       turn_deg=_turn_deg(heading0, heading1),
                       behaviour=getattr(getattr(control, "behaviour", None), "name", None),
                       escape_latency_ms=control.escape_latency_ms,
                       peak_height_cm=max(heights) if heights else float(body.data.qpos[2]),
                       min_height_cm=min(heights) if heights else float(body.data.qpos[2]),
                       motor_spikes=getattr(control, "motor_spikes", 0),
                       mapped_first_tick_ms=getattr(control, "mapped_first_tick_ms", None),
                       flight=dict(
                           latency_ms=getattr(control, "flight_latency_ms", None),
                           wing_spikes=getattr(control, "wing_spikes", 0),
                           lift_to_weight=(programme.force()["lift_to_weight"]
                                           if programme is not None else 0.0),
                           airborne_cm=airborne,
                           beating=bool(programme is not None and programme.amplitude_rad)))
    loop_record = sense.record()
    loop_record["heard"] = bool(result.get("heard", True))
    loop_record["deaf"] = bool(deaf)
    loop_record["loop_gain"] = float(gain)
    # The loop block used to be dropped on the floor here: every closed episode carried an
    # empty dict, so a reader could not tell a closed run from an open one, let alone a
    # deaf control from a hearing loop. The counts come from the loop, not from this
    # module, because only the loop knows how many body events it tried to deliver.
    record.record_loop(loop_record, body_events=int(result.get("body_events", 0)))
    if electrode is not None:
        record.record_electrode(**electrode)
    if electrode_um is not None:
        # The same channel builder the open-loop episode uses, so the two preparations
        # stay comparable: one model, one set of bands, one acquisition stage. The
        # reference is recorded with the contact, because a pair that shares a
        # coordinate measures no travel time at all.
        from ..stimulation.compound_action import channel_from_raster

        columns = _annotation_columns(graph)
        contact = np.asarray(electrode_um, dtype=float)
        reference = (np.asarray(reference_um, dtype=float) if reference_um is not None
                     else np.array([contact[0], contact[1], contact[2] - 1000.0]))
        built = channel_from_raster(
            [(int(cell), float(time)) for cell, time in zip(neuron_ids.tolist(),
                                                            stamps.tolist(),
                                                            strict=True)],
            _soma_positions_um(graph), contact,
            duration_ms=float(duration_ms), dt_ms=0.05,
            # The cell TYPE travels too: the giant fibre is named only there, and a
            # channel built without it puts DNp01 in the medium band, which is how the
            # large band stayed empty even after the model learned about superclasses.
            types_by_cell=columns.get('type'),
            superclasses_by_cell=columns.get('superclass'),
            neuromeres_by_cell=columns.get('somaNeuromere'),
            hemibrain_types_by_cell=columns.get('hemibrainType'),
            onset_ms=float(min(times_ms) if onsets_ms else onset_ms),
            pulse_width_ms=float(pulse_width_ms),
            reference_um=reference)
        receipt = dict(built["receipt"])
        receipt["preparation"] = "closed_loop"
        receipt["fibre_classes"] = bool(fibre_classes)
        receipt["reference_um"] = [round(float(v), 6) for v in reference]
        receipt["conduction_distance_um"] = round(
            float(np.linalg.norm(contact - reference)), 6)
        record.record_compound_action(receipt)
    if owner:
        record.body["body_owned"] = True
    return record, control

def write_dataset(records, path):
    """Write episodes as one JSON object per line; returns the number written."""
    written = 0
    with open(path, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record.record(), ensure_ascii=False) + "\n")
            written += 1
    return written
