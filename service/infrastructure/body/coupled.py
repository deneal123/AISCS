"""A closed loop: the network drives the body and the body drives the network.

Everything before this module ran open loop. The connectome produced a raster, the
raster was turned into muscle recruitment, the body moved, and the network never heard
about it: the same stimulus produced the same raster whether the animal was standing on
its feet or falling off a ledge. Two consequences were measured and both were real -- an
escape could not stop when the animal had already jumped, and a walk could not be
corrected because nothing reported that the ground had tilted.

The loop here is tick by tick, not pass by pass: the LIF graph advances one millisecond,
the body takes one control period, the joint angles the body reached are encoded as
spikes on the proprioceptive cells, and those spikes enter the graph on the next tick
through the same delivery queue a stimulus uses. There is no buffer and no averaging
window, so a change of pose is felt within the two-millisecond synaptic delay the graph
already had.

What is deliberately NOT claimed: the proprioceptive assignment is a proxy (see
proprioception.py), the feedback gain is a modelling choice rather than a measured
transduction, and the network the body talks to is the same uncalibrated LIF graph as
before. What is claimed is narrower and checkable: the body state now reaches the
network, and an episode with the loop closed differs from one with it open.
"""

from __future__ import annotations

import numpy as np

from ..connectome.kernel import advance, signed_weights

# The graph delivers a spike two ticks later, and a cell that has just fired is
# refractory for two ticks; both come from the registered kernel and are repeated here
# only so the loop can say how long a body event takes to be felt.
SYNAPTIC_DELAY_MS = 2
# The kernel gain the stimulus path uses is 0.075 (kernel.py, forced_network.py). The
# loop raises it to 0.15 and says so instead of hiding it: a proprioceptive sheet at
# 0.075 recruits 10 downstream cells against 129 at 0.15, and a bent leg is then
# distinguishable from a still one in 151 cells rather than in none (.work/twin/
# prop11.py). The higher value is a modelling choice, not a measurement, and the
# receipt carries the number so a reader can disagree with it.
LOOP_GAIN = 0.15


class ClosedLoop:
    """The registered LIF graph and the body, advancing together."""

    def __init__(self, graph, *, seed=1, silenced=(), gain=LOOP_GAIN):
        self.graph = graph
        n = int(graph.size)
        self.n = n
        self.voltage = np.random.default_rng(int(seed)).uniform(0, 2, n).astype(np.float32)
        self.current = np.zeros(n, np.float32)
        self.refractory = np.zeros(n, np.int16)
        self.queue = np.zeros((3, n), np.float32)
        self.drive = np.zeros(n, np.float32)
        self.weights = signed_weights(graph.ptr, graph.counts, graph.signs, float(gain))
        self.silenced = np.zeros(n, dtype=np.bool_)
        if silenced:
            positions = np.searchsorted(graph.ids, np.asarray(sorted(int(v) for v in silenced)))
            self.silenced[positions] = True
        self.clock = 0
        self.spikes = []
        self.spike_times = []
        self.body_events = 0
        # Positions forced by the stimulus on the next tick.  A forced cell fires on
        # the tick it is driven, exactly as run_forced_network records it: the primary
        # volley that an electrode records IS this spike, and without it the raster
        # holds only the recurrent echo (audit defect N2).
        self.pending_forced = set()
        # Per-tick events from each body sense.  The encoder cell itself is not in the
        # raster: its event is delivered to the graph as a synaptic push, exactly as a
        # stimulus is, so a reader who counted only raster spikes would report that the
        # animal felt nothing while its sensors had fired on every tick.
        self.sense_ticks = {}

    def push(self, positions):
        """Put events on the delivery queue for the tick after next."""
        slot = (self.clock + SYNAPTIC_DELAY_MS) % 3
        for position in positions:
            start, end = int(self.graph.ptr[position]), int(self.graph.ptr[position + 1])
            np.add.at(self.queue[slot], self.graph.posts[start:end], self.weights[start:end])
        return len(positions)

    def force(self, positions):
        """Mark graph positions that the stimulus fires on the next tick."""
        self.pending_forced.update(int(p) for p in positions)

    def positions_of(self, cell_ids):
        """Graph positions of body ids, dropping any cell the graph does not have."""
        ids = np.asarray(self.graph.ids)
        out = []
        for cell in cell_ids:
            position = int(np.searchsorted(ids, int(cell)))
            if position < len(ids) and int(ids[position]) == int(cell):
                out.append(position)
        return out

    def tick(self):
        """Advance the graph by one millisecond and report which cells fired, by body id."""
        fired = advance(self.graph.ptr, self.graph.posts, self.weights, self.voltage,
                        self.current, self.refractory, self.queue, self.clock,
                        self.drive, 1, self.silenced)
        if self.pending_forced:
            # The forced cells are recorded even when silenced: silenced means "does not
            # integrate the network", not "did not fire".  Reset voltage and set the
            # refractory period so the forced spike is the cell's only spike on this tick.
            for position in self.pending_forced:
                fired[position] = 1
                self.voltage[position] = 0.0
                self.refractory[position] = 2
            self.pending_forced.clear()
        self.clock += 1
        active = np.flatnonzero(fired).astype(np.int32)
        ids = np.asarray(self.graph.ids)
        if len(active):
            self.spikes.append(active)
            self.spike_times.append(np.full(len(active), self.clock, np.float32))
            return {int(ids[position]): 1 for position in active.tolist()}
        return {}

    def result(self):
        note = ("one tick interleave of the registered LIF graph and the body; "
                "proprioceptive assignment is a proxy")
        return {
            "spike_neurons": np.concatenate(self.spikes) if self.spikes else np.empty(0, np.int32),
            "spike_times_ms": (np.concatenate(self.spike_times) if self.spike_times
                               else np.empty(0, np.float32)),
            "counts": None,
            "body_events": int(self.body_events),
            "sense_ticks": {name: [int(v) for v in ticks]
                            for name, ticks in self.sense_ticks.items()},
            "metadata": {"loop": "closed", "synaptic_delay_ms": SYNAPTIC_DELAY_MS,
                         "interpretation": note},
        }


def run_closed_loop(graph, *, controller, proprioception, duration_ms,
                    forced=None, source_cells=(), seed=1, on_tick=None,
                    gain=LOOP_GAIN, senses=None, scene=None, odour=None,
                    deaf=False, silence_sources=True):
    """Run the graph and the body together for ``duration_ms`` ticks.

    ``forced`` maps a tick to a list of body ids to force, which is how the stimulus
    enters; ``source_cells`` are silenced so a forced cell does not additionally
    integrate the network, exactly as run_forced_network does it.

    ``deaf`` is the structural control, not a switch: the encoders still run and still
    see the body on every tick, and their spikes are counted, but nothing is delivered to
    the graph.  A closed episode compared against a deaf one differs in exactly one thing
    -- whether the body is heard -- at the same gain, the same seed and the same
    stimulus.  Comparing a closed episode against an open one that also changes the gain
    compares two things at once (see the audit, defect 5).
    """
    forced = forced or {}
    loop = ClosedLoop(graph, seed=seed, silenced=source_cells if silence_sources else (),
                       gain=gain)
    phase = {}
    body_events = 0
    # The three outer senses ride on the same delivery queue as the proprioceptors.  A
    # scene and an odour may be a single value held for the whole episode or a mapping
    # from tick to value, which is how a looming hand is animated.
    sensorium = senses
    # A sense is counted by the ticks on which it emitted, not by its spikes: the encoder
    # cell is never in the raster, so a corpus that reported only raster spikes would say
    # the animal felt nothing while its sensors fired on every other tick.
    def _names():
        if sensorium is not None:
            return [getattr(sense, "name", "sense%d" % k)
                    for k, sense in enumerate(getattr(sensorium, "senses", []))]
        return [getattr(proprioception, "name", "proprioception")]

    sense_ticks = {name: np.zeros(int(duration_ms) + 1, dtype=np.int32)
                   for name in _names()}
    sight = getattr(sensorium, "sight", lambda: None)() if sensorium is not None else None
    smell = getattr(sensorium, "smell", lambda: None)() if sensorium is not None else None

    def field_at(source, tick):
        if source is None:
            return None
        if isinstance(source, dict):
            if tick in source:
                return source[tick]
            return source.get("default")
        return source

    for tick in range(1, int(duration_ms) + 1):
        # Events from the body are computed on the pose reached at the end of the
        # previous tick: the sensor measures the state that exists, not the one
        # commanded.
        if sensorium is not None:
            value = field_at(scene, tick)
            if sight is not None and value is not None:
                sight.look(value)
            value = field_at(odour, tick)
            if smell is not None and value is not None:
                smell.smell(value)
            parts = sensorium.events_by_sense(tick, 0.001, phase)
        else:
            parts = [(getattr(proprioception, "name", "proprioception"),
                      proprioception.events(tick, 0.001, phase))]
        events = {}
        for name, part in parts:
            if part:
                sense_ticks.setdefault(
                    name, np.zeros(int(duration_ms) + 1, dtype=np.int32))[tick] += len(part)
                events.update(part)
        if events:
            positions = loop.positions_of(events)
            body_events += len(positions)
            if not deaf:
                loop.push(positions)
        burst = forced.get(tick)
        if burst:
            positions = loop.positions_of(burst)
            loop.push(positions)
            loop.force(positions)
        spikes = loop.tick()
        controller.advance(0.001, spikes)
        if on_tick is not None:
            on_tick(tick, spikes)
    loop.sense_ticks = sense_ticks
    result = loop.result()
    result["body_events"] = body_events
    result["heard"] = not deaf
    return result, controller