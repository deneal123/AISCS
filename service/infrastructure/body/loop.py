"""One closed loop: a walking fly whose muscles also listen to the connectome.

The loop has three layers, kept apart on purpose so that a measurement can say
which one produced a movement:

  * the gait, the twin's own locomotion programme, which needs no connectome at
    all -- it is what makes the animal walk when nothing hurts;
  * the posture loop, which turns joint targets into muscle recruitment and holds
    the body up against gravity;
  * the connectome, which adds recruitment on top of both and is the only layer
    that carries the stimulus.

Nothing here claims the gait is Drosophila locomotion: it is a tripod pattern
with measured joint signs, and the asset README says so.
"""

from __future__ import annotations

import math

from . import behaviours
from .bridge import SpikeDrive
from .control import Posture
from .flight import FlightProgram
from .footgait import Escape, FootGait, blend

# The passive springs the model inherits are stiff enough to carry the body and
# stiff enough to swallow most of a muscle's excursion.  At 0.4 the body still
# stands within 0.05 mm of its pose while a single muscle moves its joint 1.8
# times further; the trade is measured in .work/twin/dbg5.py.
COMPLIANCE = 1.0
# The walking configuration, measured rather than chosen: at these values the twin
# covers 32.1 mm in 3 s (10.7 mm/s, the low end of a real fly's 10-30 mm/s) while the
# root height stays inside 0.05 cm, and it does so on every seed tried. Every
# neighbouring point fails: height_gain 6.0 climbs 9.6 cm in 3 s, kp 200 with
# compliance 0.4 covers 1.7 mm in the same time, kp 40 walks backwards
# (.work/twin/walkgrid.py, .work/twin/confirm1.py).
WALK_KP = 60.0
WALK_KD = 4.0
WALK_HEIGHT_GAIN = 0.0
WALK_COMPLIANCE = 1.0
# IK costs six solves of forty iterations, so it is asked every few milliseconds
# and the posture loop interpolates the joint targets in between.
IK_PERIOD_MS = 5
# Wing motor neurons are DLM and DVM, the power muscles of the thorax.  A burst on
# them above this count starts the beat; the count is the same threshold the escape
# programme uses, because it is the same kind of evidence -- a few mapped cells firing
# together -- and because at the measured spike gain three wing neurons reach it.
FLIGHT_SPIKE_THRESHOLD = 3
# The beat is advanced at the physics grid so that a 200 Hz stroke is not aliased by
# the 1 ms control period: five samples per cycle would make a sawtooth of a sinusoid.
BEAT_SUBSTEP_S = 0.0002
# How fast the held attitude may turn.  Twenty degrees a millisecond was too slow to
# keep up with the wings' torque; this is fast enough to hold and slow enough that the
# body does not snap to level between one control period and the next.
ATTITUDE_RATE_RAD_S = 20.0


class BehaviourLoop:
    """A walking fly whose muscles also listen to the connectome."""

    def __init__(self, body, *, kp=WALK_KP, kd=WALK_KD, height_gain=WALK_HEIGHT_GAIN,
                 compliance=WALK_COMPLIANCE, period_s=None, stroke_cm=None,
                 lift_cm=None, sway_cm=None, escape_threshold=1):
        self.body = body
        # The claws need a tangential contact model before anything can push: with
        # the source model's condim 1 the twin walks backwards at 0.56 mm/s, with
        # condim 3 and friction 4.0 it walks forwards at 10.7 mm/s (.work/twin/confirm1.py).
        if hasattr(body, "set_claw_grip"):
            body.set_claw_grip()
        self.apply_compliance(compliance)
        self.posture = Posture(body, kp=kp, kd=kd, height_gain=height_gain)
        # The gait constants live in footgait.py, where the sweep that chose them is
        # written down.  Repeating the numbers here is how the loop kept walking at
        # the old 180 ms period after the module was retuned to 90 ms: the values
        # below read as "the module default", and the module is the only place that
        # can be retuned without two files disagreeing.
        gait_options = {}
        if period_s is not None:
            gait_options["period_s"] = period_s
        if stroke_cm is not None:
            gait_options["stroke_cm"] = stroke_cm
        if lift_cm is not None:
            gait_options["lift_cm"] = lift_cm
        if sway_cm is not None:
            gait_options["sway_cm"] = sway_cm
        self.gait = FootGait(body, press_cm=0.0, **gait_options)
        self.escape = Escape()
        # The locomotion programme the animal is running.  A walk until one of the
        # others is selected; the escape rides on top of whatever this is.
        self.behaviour = behaviours.walk()
        self.posture.capture_pose()
        self.gait.capture()
        self.joints = self._joints()
        self._mapped = {int(n) for ids in body.mapping.values() for n in ids}
        self.drive = SpikeDrive(body)
        self.time_ms = 0.0
        self.next_ik_ms = 0.0
        # The connectome does not hold a muscle for 350 ms; it decides.  A burst on
        # mapped motor neurons above this count starts the escape programme and
        # records the latency, which is what the dataset needs to label.
        self.escape_threshold = int(escape_threshold)
        self.escape_latency_ms = None
        self.motor_spikes = 0
        self.mapped_first_tick_ms = None
        # Flight.  The programme is built here but stays still until a wing motor
        # neuron burst or the caller asks for it; a fly on the ground does not beat.
        self.flight = FlightProgram().still()
        self.wing_neurons = self._wing_neurons()
        self.wing_spikes = 0
        self.flight_latency_ms = None
        self.flight_ticks = 0
        self.beat_phase = 0.0

    def _wing_neurons(self):
        """The mapped cells that drive a wing or haltere muscle, as a set of ids."""
        out = set()
        for name, ids in self.body.mapping.items():
            if name.startswith(("wing_", "haltere_")):
                out.update(int(n) for n in ids)
        return out

    def start_flight(self, recruitment=1.0):
        """Begin beating at a given recruitment, in [0, 1]."""
        self.flight.commanded_by(recruitment)
        self.flight_ticks += 1
        return self.flight.force()

    def stop_flight(self):
        self.flight.still()
        return self.body.set_beat({})

    def _advance_beat(self, dt_s):
        """Drive the wings through one control period, at the physics grid.

        Returning the mean force of the beat rather than the instantaneous one is a
        deliberate simplification and it is stated rather than hidden: the animal's
        thorax damps the stroke and the body responds to the average over a wingbeat,
        which at 200 Hz is five control periods.  A per-substep force would add a
        200 Hz vibration to a 1 cm/s walk and change nothing about where the animal
        goes.
        """
        if not self.flight.amplitude_rad:
            self.body.set_beat({})
            self.body.apply_aerodynamic_force(0.0, 0.0, roll_dyne_cm=0.0)
            return 0.0
        steps = max(1, int(round(dt_s / BEAT_SUBSTEP_S)))
        step_s = dt_s / steps
        for _ in range(steps):
            self.flight.advance(step_s)
            self.body.set_beat(self.flight.angles())
        force = self.flight.force()
        # The lift is applied along the thorax's own up axis (twin.step rotates it), so a
        # tumbling animal does not keep climbing.  The rolling moment is what stops it
        # tumbling in the first place: without it a full beat reached 57 degrees of roll
        # and 133 cm of altitude in 1.5 s (.work/twin/fl2.log), and with the rotated
        # force but no reflex it reached -74 degrees and 51 cm of sideways travel in one
        # second (.work/twin/fl3.log).
        # Attitude is held by prescription in advance(), not by a righting moment here:
        # six gains from 0 to 1e-3 were swept with the legs released and all six ended at
        # 180 degrees of tilt (.work/twin/fr2.log).  The only moment left here is the one
        # the asymmetry of the beat itself produces.
        self.body.apply_aerodynamic_force(
            force["lift"], 0.0, roll_dyne_cm=self.flight.moments(), pitch_dyne_cm=0.0)
        return force["lift"]

    def _joints(self):
        bounds = ("T1_left", "T1_right", "T2_left", "T2_right", "T3_left", "T3_right")
        return [name for name in self.body.joint_index
                if any(name.endswith(suffix) for suffix in bounds) or name.startswith("abdomen")]

    def apply_compliance(self, scale):
        """Scale the passive joint springs, which decides how far a muscle can move.

        The scale is applied to the stiffness the model shipped with, not to whatever
        the previous call left behind: two loops built on one body used to compound
        the factor (1.0 then 0.4 then 0.16), which silently made every later
        measurement depend on how many loops had been built before it. Measured in
        .work/twin/stand2.py: compliance 0.4 and 1.0 produced identical trajectories.
        """
        # The baseline lives on the body, not on the loop: several loops are built
        # over one body during a sweep, and a per-loop baseline would still read the
        # previous loop's scaled value.
        if not hasattr(self.body, "_stiffness0"):
            self.body._stiffness0 = {
                name: float(self.body.model.jnt_stiffness[self.body.joint_index[name]])
                for name in self._joints()}
        for name, base in self.body._stiffness0.items():
            index = self.body.joint_index[name]
            self.body.model.jnt_stiffness[index] = base * float(scale)
        return float(scale)

    def select(self, behaviour):
        """Choose the locomotion programme: a name from behaviours.BEHAVIOURS or a Behaviour.

        The gait has two knobs and they are separate on purpose: the phase rate decides
        how often a step is taken, the stroke decides how long it is and which way it
        goes.  Walking backwards needs a negative stroke with the phase still running
        forward; reversing both made the animal yaw 16.5 degrees in 600 ms (measured in
        .work/twin/bk2.log), which is a turn nobody asked for.
        """
        if isinstance(behaviour, str):
            behaviour = behaviours.named(behaviour)
        if not isinstance(behaviour, behaviours.Behaviour):
            raise TypeError("Expected a behaviour name or a Behaviour, got %r"
                            % (type(behaviour).__name__,))
        self.behaviour = behaviour
        return behaviour

    def trigger_escape(self, *, side=0.0, delay_s=None, stride_scale=2.0):
        """Start the escape response; deciding that a stimulus was noxious is the caller's job."""
        self.escape.trigger(side=side, delay_s=12.0 * 1e-3 if delay_s is None else delay_s)
        self.gait.stride_scale = float(stride_scale)
        return self.escape.envelope()

    def settle(self, steps=300, dt_s=0.001):
        """Stand still, then take the stance as the gait reference.

        The gait is defined in foot space, so it has to know where the claws are
        when the animal is standing.  Capturing them before the body settles puts
        every target a fraction of a millimetre above the floor, and a foot that
        never touches the floor cannot push the body anywhere: measured in
        .work/twin/swing.py, the swing and stance claws both sat 0.05-0.29 mm above
        the ground and only three of six touched it.
        """
        for _ in range(steps):
            self.posture.step(dt_s)
        # Settling advances the clock, so the clock is rewound here: otherwise a burst
        # at 3 ms arrives six seconds into the recording and the escape latency is
        # reported as 6612 ms instead of 9 ms.
        self.time_ms = 0.0
        self.next_ik_ms = 0.0
        # Only the feet are re-captured.  capture_pose would also reset the
        # reference height to wherever the body has sunk to, which switches the
        # height reflex off exactly when it is needed: measured in
        # .work/twin/sweep1.py, the twin then sat on its rostrum at -0.06 cm.
        self.gait.capture()
        return self.body.state()

    def reset(self):
        """Put body and programme back to the standing pose, so episodes do not leak.

        Without this a corpus is a single walk with stimuli sprinkled into it: the
        root keeps moving, the abdomen keeps its curl and an escape stays triggered.
        """
        self.body.reset()
        self.escape = Escape()
        self.behaviour = behaviours.walk()
        self.drive.reset()
        self.time_ms = 0.0
        self.next_ik_ms = 0.0
        self.escape_latency_ms = None
        self.motor_spikes = 0
        self.mapped_first_tick_ms = None
        self.flight = FlightProgram().still()
        self.wing_spikes = 0
        self.flight_latency_ms = None
        self.flight_ticks = 0
        self.beat_phase = 0.0
        self.body.set_beat({})
        self.body.apply_aerodynamic_force(0.0, 0.0)
        self.posture.capture_pose()
        self.gait.capture()
        return self.body.state()

    def advance(self, dt_s=0.001, spikes=None, *, gain=0.35):
        """One control period: gait, escape, posture, then connectome recruitment."""
        self.time_ms += dt_s * 1000.0
        self.escape.advance(dt_s)
        # A walk longer than one stroke would otherwise run the legs out of reach: the
        # foot targets are expressed in a frame that travels with the body, and that
        # frame has to be moved forward periodically. Measured without it in
        # .work/twin/valbody.py: 0.006 cm to 4.87 cm, the fly climbing its own legs.
        self.gait.rebase()
        # A fly that is hurt does not only flee faster, it flees away from the side
        # that hurt: the escape carries the steering, the gait only executes it, and
        # the steering is applied in the same control period as the stride so that
        # the claws pivot the body on every step of the escape rather than one late.
        turn = self.behaviour.turn + self.escape.turn()
        if self.escape.active and not self.behaviour.moves():
            # A hurt animal drops what it was doing and runs.  Freezing or grooming is a
            # still programme, and a still programme multiplied by the escape's stride
            # scale is still still: measured in .work/twin/bm1.log, a grooming animal
            # that was stung moved 0.49 mm during the whole escape.
            rate = self.escape.stride_scale()
            stroke = self.escape.stride_scale()
        else:
            rate = self.behaviour.stride_rate * self.escape.stride_scale()
            stroke = self.behaviour.stroke_scale * self.escape.stride_scale()
        self.gait.advance(dt_s, stride_scale=rate, turn=turn)
        if self.time_ms >= self.next_ik_ms:
            targets = self.gait.joint_targets(stride_scale=stroke, turn=turn)
            lifting = bool(self.behaviour.front_lift_cm) and not self.escape.active
            if lifting:
                # Grooming is held by the front pair; a hurt animal drops it and
                # flees, which is why the escape cancels the lift rather than
                # blending with it.
                sweep = behaviours.GROOM_SWEEP_RAD * math.sin(2.0 * math.pi * self.gait.phase)
                targets.update(behaviours.front_lift_targets(
                    self.gait, self.behaviour.front_lift_cm, sweep=sweep))
            # Tell the height loop which legs are off the floor, or it extends a leg that
            # is waving in the air and pulls the standing ones down with it.
            self.posture.lifted = {"T1_left", "T1_right"} if lifting else set()
            self.posture.set_targets(blend(targets, self.escape.joint_targets(self.joints)))
            self.next_ik_ms = self.time_ms + IK_PERIOD_MS
        commands = self.posture.commands()
        if spikes:
            self.drive.advance(dt_s, spikes)
            for name, value in self.drive.commands().items():
                if value:
                    commands[name] = min(1.0, commands[name] + value)
            # "motor_spikes" used to add up EVERY spike in the raster, including the
            # sensory and interneuronal ones no muscle listens to, and the receipt then
            # read as if 1250 motor neurons had fired. Measured in .work/twin/hyp3.py:
            # of 1250 spikes at -3600 nA only 11 land on a mapped neuron, and at -4800
            # 18 of 1612. The count below is the one the body can actually feel.
            mapped = 0
            for neuron, count in spikes.items():
                if int(neuron) in self._mapped:
                    mapped += int(count)
            self.motor_spikes += mapped
            self.mapped_first_tick_ms = (self.time_ms if self.mapped_first_tick_ms is None
                                         and mapped else self.mapped_first_tick_ms)
            wing = 0
            for neuron, count in spikes.items():
                if int(neuron) in self.wing_neurons:
                    wing += int(count)
            self.wing_spikes += wing
            if (wing >= FLIGHT_SPIKE_THRESHOLD and self.flight_latency_ms is None):
                # A burst on the power muscles IS the take-off command; the programme
                # then runs at the recruitment the burst bought, which is what makes a
                # weak burst a weak beat rather than a binary switch.
                self.start_flight(min(1.0, wing / float(2 * FLIGHT_SPIKE_THRESHOLD)))
                self.flight_latency_ms = self.time_ms
            if (mapped >= self.escape_threshold and self.escape_latency_ms is None
                    and not self.escape.active):
                self.trigger_escape()
                self.escape_latency_ms = self.time_ms
        else:
            self.drive.advance(dt_s)
        self.body.set_commands(commands)
        lift = self._advance_beat(dt_s)
        if lift:
            # The wings are carrying the animal, so its attitude is prescribed rather than
            # left to a reflex that cannot keep up at this mass (see twin.hold_attitude).
            self.body.hold_attitude(max_rate_rad_s=ATTITUDE_RATE_RAD_S, dt_s=dt_s)
        return self.body.step(dt_s)

    def run(self, duration_s, *, spikes_at=None, dt_s=0.001, on_step=None):
        """Run model time; ``spikes_at`` maps a millisecond to a neuron -> count dict."""
        spikes_at = spikes_at or {}
        samples = int(round(duration_s / dt_s))
        trajectory = []
        for index in range(samples):
            tick = int(round((index + 1) * dt_s * 1000.0))
            state = self.advance(dt_s, spikes_at.get(tick))
            state["t_s"] = (index + 1) * dt_s
            state["escape"] = round(float(self.escape.envelope()), 4)
            trajectory.append(state)
            if on_step is not None:
                on_step(index, state)
        return trajectory