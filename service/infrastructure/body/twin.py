"""Drive the twin body from motor neuron spikes.

The physics and the connectome meet here and nowhere else: the connectome decides
which neurons fire, this module turns those spikes into muscle recruitment, and
MuJoCo turns recruitment into motion.  Keeping the bridge in one file means the
claim "the body moves because these cells fired" can be checked by reading one
module instead of tracing the whole pipeline.

Units are the twin's: centimetre, gram, second, dyne.  The fly weighs 0.966 dyne.
"""

from __future__ import annotations

import math
import os

from .kinematics import LEGS
from .motors import build_map, recruitment
from .muscles import MuscleSet, VMAX_LENGTHS_PER_S

ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
MODEL_PATH = os.path.join(ASSET_DIR, "flybody-muscled.xml")
MUSCLES_PATH = os.path.join(ASSET_DIR, "flybody-muscles.json")
# The inventories the map is built from ship with the module: a caller that only
# wants a body that moves must not have to find the frontend assets first.
LEG_INVENTORY_PATH = os.path.join(ASSET_DIR, "motor.json")
ABDOMINAL_INVENTORY_PATH = os.path.join(ASSET_DIR, "abdominal-motors.json")
WING_INVENTORY_PATH = os.path.join(ASSET_DIR, "wing-motors.json")
# Fallback floor height, used only when the model cannot report where its own claws
# are.  A plane at the wrong height is not a cosmetic detail: the animal falls until
# something else carries it, and .work/twin/clawtest.py caught the twin doing exactly
# that -- the claws of the design pose hang at -0.1204..-0.1235 cm while a plane at
# -0.1345 cm sat 0.3-1.2 mm below them, so six claws touched nothing and the rostrum
# and thorax carried the whole weight.
FLOOR_Z = -0.1235
# Claw contact model: condim 3 carries tangential friction, condim 1 does not.
CLAW_CONDIM = 3
CLAW_FRICTION = (4.0, 0.005, 0.0001)
# The source model drives every joint through the same servo, and for a leg that is
# right: a leg moves slowly and holds a pose.  A wing is not a leg.  Measured in
# .work/twin/wgear.py at 200 Hz, the shipped gear reaches 27 degrees of stroke on the
# yaw hinge, and a Drosophila stroke is 140 degrees peak to peak; at 30 times the gear
# the same command reaches 83 degrees on yaw and 189 on pitch.  The factor is applied
# to the wing and haltere actuators only, and only because the flight programme drives
# them as a resonator rather than as a posture.
WING_GEAR_SCALE = 30.0
WING_ACTUATOR_PREFIXES = ("wing_", "haltere_")
# How much stroke one unit of actuator command produces on the yaw hinge at 200 Hz,
# radian peak to peak, measured in the same probe.  The flight programme needs the
# inverse to ask for a stroke in radians.
WING_STROKE_PER_UNIT_RAD = 1.441


class TwinBody:
    """A fly body in MuJoCo, driven by muscle recruitment.

    The class owns three things that must stay consistent: the compiled model, the
    muscle set with its activation state, and the map from neuron to muscle.  It
    does not own the connectome and it does not decide when a stimulus happens;
    it is handed spikes and it reports where the body went.
    """

    def __init__(self, *, model_path=MODEL_PATH, muscles_path=MUSCLES_PATH,
                 leg_inventory=LEG_INVENTORY_PATH,
                 abdominal_inventory=ABDOMINAL_INVENTORY_PATH,
                 wing_inventory=WING_INVENTORY_PATH, floor_z=None):
        try:
            import mujoco
        except ImportError as error:  # pragma: no cover - environment guard
            raise RuntimeError("The twin needs MuJoCo; install it with pip install mujoco==3.3.7") from error
        self.mujoco = mujoco
        self.model = mujoco.MjModel.from_xml_path(model_path)
        self.data = mujoco.MjData(self.model)
        self.muscles = MuscleSet.load(muscles_path)
        self.mapping, self.mapping_weights, self.unmapped = build_map(
            leg_inventory, abdominal_inventory, wing_inventory)
        # A key the body has no actuator for is not a harmless extra: the bridge writes
        # into it, MuJoCo ignores the write, and the muscle it was supposed to drive
        # stays still with no error anywhere.  Four wing_pitch keys were exactly that
        # until this assertion was added.
        unknown = sorted(set(self.mapping) - set(self.muscles.order))
        if unknown:
            raise ValueError("Motor map names %d muscles the body does not have (%s)"
                             % (len(unknown), unknown[:3]))
        self.actuator_index = {}
        for index in range(self.model.nu):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_ACTUATOR, index)
            if name:
                self.actuator_index[name] = index
        self.wing_actuators = {}
        for name, index in self.actuator_index.items():
            if name.startswith(WING_ACTUATOR_PREFIXES):
                self.model.actuator_gear[index][0] *= WING_GEAR_SCALE
                self.wing_actuators[name] = index
        # Aerodynamic force and the wingbeat both bypass the muscle loop, so they are
        # held here and applied inside step() rather than through set_commands().
        self.beat = {}
        self.external_force = None
        self.aerodynamic_torque = (0.0, 0.0)
        self.steering_torque = 0.0
        self._was_applying = False
        self.thorax_body = int(mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "thorax"))
        self.joint_index = {}
        self.dof_index = {}
        self.qpos_index = {}
        for index in range(self.model.njnt):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_JOINT, index)
            if not name:
                continue
            self.joint_index[name] = index
            self.qpos_index[name] = int(self.model.jnt_qposadr[index])
            self.dof_index[name] = int(self.model.jnt_dofadr[index])
        self.muscle_actuators = {}
        missing = []
        for name in self.muscles.order:
            index = self.actuator_index.get(name)
            if index is None:
                missing.append(name)
            else:
                self.muscle_actuators[name] = index
        if missing:
            raise ValueError("Model has no actuator for %d muscles (%s)" % (len(missing), missing[:3]))
        self.commands = {name: 0. for name in self.muscles.order}
        self.floor_z = self.rest_floor_z() if floor_z is None else float(floor_z)
        self.apply_floor()
        self.reset()

    # -- state -------------------------------------------------------------

    def rest_floor_z(self):
        """The floor that puts the plane exactly under the claws of the design pose.

        The claws are the only part of the model that is supposed to touch the
        ground, so where they hang in qpos0 is the one defensible choice of floor
        height.  Anything lower lets the animal drop onto its thorax or abdomen and
        any controller built on top of that measures the wrong contact set.
        """
        mujoco = self.mujoco
        saved = self.data.qpos.copy()
        self.data.qpos[:] = self.model.qpos0
        mujoco.mj_forward(self.model, self.data)
        lowest = None
        for leg in LEGS:
            body_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "claw_%s" % leg)
            if body_id < 0:
                continue
            height = float(self.data.xpos[body_id][2])
            lowest = height if lowest is None else min(lowest, height)
        self.data.qpos[:] = saved
        mujoco.mj_forward(self.model, self.data)
        return FLOOR_Z if lowest is None else lowest

    def apply_floor(self, floor_z=None):
        """Put the ground where the claws are, which is the whole difference between standing and sitting.

        The source model has no floor at all and its claws hang below the body, so a
        plane placed by hand at any other height lets the animal fall until the
        abdomen carries it.  Moving the plane is therefore not a cosmetic choice: it
        decides which part of the body is load bearing.
        """
        if floor_z is not None:
            self.floor_z = float(floor_z)
        index = None
        for geom in range(self.model.ngeom):
            if self.model.geom_type[geom] == self.mujoco.mjtGeom.mjGEOM_PLANE:
                index = geom
                break
        if index is None:
            raise ValueError("The twin model has no floor plane")
        self.model.geom_pos[index][2] = float(self.floor_z)
        return float(self.floor_z)

    def set_claw_grip(self, *, condim=CLAW_CONDIM, friction=CLAW_FRICTION):
        """Give the claws a contact model that can transmit a horizontal push.

        The source model gives the claws condim 1: a contact that resists being
        pressed into the floor and nothing else. A foot with no tangential friction
        cannot hold a stance, so every step slides and the body never travels: measured
        in .work/twin/fric1.py, condim 1 walked -0.044 mm in 2 s while condim 3 with
        friction 4.0 walked +0.081 mm, and in .work/twin/confirm1.py the same
        difference is 0.56 mm/s against 10.69 mm/s. The values are a measured choice,
        not a material constant of fly cuticle.
        """
        mujoco = self.mujoco
        count = 0
        for geom in range(self.model.ngeom):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY,
                                     int(self.model.geom_bodyid[geom])) or ""
            if not name.startswith("claw"):
                continue
            self.model.geom_condim[geom] = int(condim)
            self.model.geom_friction[geom] = list(friction)
            count += 1
        return count

    def reset(self, *, height_cm=None):
        """Put the body in its standing pose with the root on the floor."""
        self.mujoco.mj_resetData(self.model, self.data)
        self.beat = {}
        self.external_force = None
        self.aerodynamic_torque = (0.0, 0.0)
        self.steering_torque = 0.0
        # Every piece of state that survives a step has to be cleared here, or two runs
        # of the same episode on one body start from different states and the second
        # one is not a repeat.  The series element was the one that mattered: it leads
        # activation by a factor of four inside a control period, so a leftover 0.7
        # began the next episode with most of a twitch already in the muscle.
        for name in self.muscles.order:
            muscle = self.muscles.muscles[name]
            muscle.activation = 0.
            muscle.series = 0.
        self.commands = {name: 0. for name in self.muscles.order}
        self.data.act[:] = 0.
        self.data.ctrl[:] = 0.
        self.data.qpos[:] = self.model.qpos0
        if height_cm is not None:
            self.data.qpos[2] = height_cm
        self.mujoco.mj_forward(self.model, self.data)
        return self.state()

    def state(self):
        """Root position, orientation and velocity, in cm and rad."""
        return {
            "position_cm": [float(x) for x in self.data.qpos[:3]],
            "quaternion_wxyz": [float(x) for x in self.data.qpos[3:7]],
            "velocity_cm_s": [float(x) for x in self.data.qvel[:3]],
            "contacts": int(self.data.ncon),
        }

    def muscle_geometry(self):
        """Length and speed of each joint's muscle, in cm and cm/s.

        A muscle crosses its joint at a fixed moment arm, so its length follows the
        joint angle: l = l0 - arm * sin(theta).  The same relationship placed the
        actuator in the model, so the length fed to the force-length factor belongs
        to the actuator the physics is actually applying.
        """
        lengths = {}
        speeds = {}
        for name in self.muscles.order:
            muscle = self.muscles.muscles[name]
            qpos = self.qpos_index.get(muscle.joint)
            dof = self.dof_index.get(muscle.joint)
            if qpos is None or dof is None:
                lengths[muscle.joint] = muscle.rest_length_cm
                speeds[muscle.joint] = 0.
                continue
            angle = float(self.data.qpos[qpos])
            rate = float(self.data.qvel[dof])
            lengths[muscle.joint] = max(1e-6, muscle.rest_length_cm - muscle.arm_cm * math.sin(angle))
            speeds[muscle.joint] = -muscle.arm_cm * math.cos(angle) * rate
        return lengths, speeds

    # -- flight ------------------------------------------------------------

    def set_beat(self, values):
        """Set wing and haltere actuator commands directly, bypassing the muscle loop.

        The beat is a resonator, not a posture: at 200 Hz a muscle that took 5 ms to
        activate would lag the stroke by a whole period, so the thorax is driven as
        the oscillator it is and the connectome only sets the gain (see flight.py).
        """
        self.beat = {name: float(value) for name, value in values.items()}

    def apply_aerodynamic_force(self, lift_dyne, forward_dyne=0.0, *,
                                roll_dyne_cm=0.0, pitch_dyne_cm=0.0):
        """Push the thorax with the force the wings make, dyne, in the body frame.

        MuJoCo has no air, so the force is added here.  Only the mean is applied: the
        fore and aft halves of a stroke carry equal and opposite drag and cancel, so a
        symmetric beat loads the body with lift and nothing else.

        The force is rotated into the world by the body's own attitude, because a wing
        pushes along the thorax's up axis and not along the world's.  Applying it
        straight up regardless of attitude is what made the first version climb even
        while it tumbled: measured in .work/twin/fl2.log, a full beat rolled to 57
        degrees and still climbed 133 cm in 1.5 s, which is 88 cm/s -- a rocket, not a
        fly.

        roll_dyne_cm and pitch_dyne_cm are the moments the two wings make when they do
        not beat symmetrically.  They are what keeps the animal upright.
        """
        if self.thorax_body < 0:
            return None
        self.external_force = (float(lift_dyne), float(forward_dyne))
        self.aerodynamic_torque = (float(roll_dyne_cm), float(pitch_dyne_cm))
        return self.external_force

    def root_origin_offset_from(self, body_id):
        """Vector from the free joint's origin to a body's origin, world frame, cm."""
        root = int(self.model.jnt_bodyid[0]) if self.model.njnt else 0
        a = self.data.xpos[root]
        b = self.data.xpos[int(body_id)]
        return (float(b[0] - a[0]), float(b[1] - a[1]), float(b[2] - a[2]))

    def inertial_offset(self, body_id):
        """Centre of mass minus body frame origin, world frame, cm.

        model.body_ipos is the centre of mass in the body's own frame; rotating it by
        the body's rotation matrix gives the lever arm MuJoCo silently uses when a
        force is applied through xfrc_applied.
        """
        # The centre of mass of the WHOLE animal, not of the thorax body: the legs and the
        # abdomen are where most of the mass is, and MuJoCo puts subtree_com for the root at
        # (-0.035, 0.000, -0.016) cm from the thorax frame.  Using body_ipos instead is
        # what left the compensation a micron wide while the real lever was a third of a
        # millimetre, and a dyne through that lever is 94 000 rad/s^2.
        root = int(self.model.jnt_bodyid[0]) if self.model.njnt else int(body_id)
        com = self.data.subtree_com[root]
        origin = self.data.xpos[int(body_id)]
        return (float(com[0] - origin[0]), float(com[1] - origin[1]), float(com[2] - origin[2]))

    def rotation_inertia(self):
        """Diagonal inertia of the free body about its own axes, g cm^2.

        This is the number the flight reflex has to be sized against: a gain that would
        be gentle on a bird is a bomb on a milligram of fly.
        """
        root = int(self.model.jnt_bodyid[0]) if self.model.njnt else 0
        diagonal = self.model.body_inertia[root]
        return (float(diagonal[0]), float(diagonal[1]), float(diagonal[2]))

    def thorax_attitude(self):
        """Roll, pitch and yaw of the thorax, radian, and the body's up axis in the world."""
        w, x, y, z = [float(v) for v in self.data.qpos[3:7]]
        roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
        pitch = math.asin(max(-1.0, min(1.0, 2.0 * (w * y - z * x))))
        yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
        # Third column of the rotation matrix: where the thorax's own z axis points.
        up = (2.0 * (x * z + w * y), 2.0 * (y * z - w * x), 1.0 - 2.0 * (x * x + y * y))
        return roll, pitch, yaw, up

    def apply_steering_torque(self, dyne_cm):
        """Yaw the whole body with the moment the legs would make, dyne times cm.

        Kept for experiments that want the physical moment; the gait does not use it.
        A turning fly swings the planted claws one way and the body the other, and those
        claws are clamped in this model, so the moment is absorbed as slip and never
        turns the animal: measured in .work/twin/tw1.log, 0.002 to 0.04 dyne cm leaves
        the heading at 3-4 degrees whichever way the animal is told to turn, and 0.08
        upwards tears the feet loose.  A positive moment turns the animal to its left.
        """
        self.steering_torque = float(dyne_cm)
        return self.steering_torque

    def hold_attitude(self, *, max_rate_rad_s, dt_s):
        """Level the body by prescribing its attitude, and say how far it was turned.

        The torque route was tried and does not work at this scale.  The animal weighs
        0.98 mg and its inertia about the long axis is 3.7e-7 g cm^2, while the beating
        wings push with 1.5 dyne: an uncompensated lever of a third of a millimetre is
        1.5e5 rad/s^2, and even with the lever compensated the residual from the legs
        and abdomen swinging under the thorax tipped the body over inside 150 ms
        (.work/twin/fr2.log, six righting gains from 0 to 1e-3, every one of them ending
        at 180 degrees of tilt).  A body this light cannot be stabilised by a moment that
        is computed from a state one millisecond old.

        So the attitude is prescribed, like the heading in footgait and for the same
        reason: the simulation state is too stiff for the reflex to be modelled as a
        force.  What the connectome commands is still the beat; what this holds is the
        body's attitude, and the report says so.
        """
        roll, pitch, yaw, _ = self.thorax_attitude()
        limit = float(max_rate_rad_s) * float(dt_s)
        target_roll = max(-limit, min(limit, -roll))
        target_pitch = max(-limit, min(limit, -pitch))
        if abs(target_roll) < 1e-9 and abs(target_pitch) < 1e-9:
            return 0.0, 0.0
        self._set_attitude(roll + target_roll, pitch + target_pitch, yaw)
        root = self.dof_index.get("free", 0)
        self.data.qvel[root + 3:root + 6] = 0.0
        self.mujoco.mj_forward(self.model, self.data)
        return target_roll, target_pitch

    def _set_attitude(self, roll_rad, pitch_rad, yaw_rad):
        """Write the free joint's quaternion from roll, pitch and yaw, leaving yaw alone.

        The heading belongs to the gait: a world-frame roll or pitch correction
        (pre-multiplying the quaternion) starts to mix yaw into the other angles once
        the body has any roll, and the recorded turn then drifts with the body's
        attitude instead of the commanded turn.  Rebuilding the quaternion as
        Rz(yaw) * Ry(pitch) * Rx(roll) keeps yaw exactly what the caller handed in.
        """
        cr, sr = math.cos(0.5 * float(roll_rad)), math.sin(0.5 * float(roll_rad))
        cp, sp = math.cos(0.5 * float(pitch_rad)), math.sin(0.5 * float(pitch_rad))
        cy, sy = math.cos(0.5 * float(yaw_rad)), math.sin(0.5 * float(yaw_rad))
        qx = (cr, sr, 0.0, 0.0)
        qy = (cp, 0.0, sp, 0.0)
        qz = (cy, 0.0, 0.0, sy)
        self.data.qpos[3:7] = _quaternion_product(qz, _quaternion_product(qy, qx))

    def rotate_heading(self, delta_rad):
        """Turn the whole animal about the vertical axis through its own thorax.

        The heading is prescribed, not produced: see the note on TURN_RATE_RAD_S in
        footgait.  Rotating the free joint is the only way to turn a body whose claws are
        clamped to fixed points, because a moment applied to it is absorbed by those
        clamps.  Angular velocity is cleared with it so the rotation does not carry on
        after the steering stops.  Returns the rotation actually applied.
        """
        delta = float(delta_rad)
        if not delta:
            return 0.0
        half = 0.5 * delta
        c, s = math.cos(half), math.sin(half)
        w, x, y, z = [float(v) for v in self.data.qpos[3:7]]
        # q_yaw * q, rotating the body in the world frame rather than about its own axis.
        self.data.qpos[3] = c * w - s * z
        self.data.qpos[4] = c * x - s * y
        self.data.qpos[5] = c * y + s * x
        self.data.qpos[6] = c * z + s * w
        self.data.qvel[3:6] = 0.0
        self.mujoco.mj_forward(self.model, self.data)
        return delta

    # -- control -----------------------------------------------------------

    def command_from_spikes(self, spikes, *, gain=0.05):
        """Recruitment per muscle from a dict of neuron id -> spike count."""
        commands = {}
        for name in self.muscles.order:
            neurons = self.mapping.get(name, ())
            if not neurons:
                commands[name] = 0.
                continue
            commands[name] = recruitment(spikes, neurons, gain=gain,
                                         weights=self.mapping_weights.get(name))
        return commands

    def set_commands(self, commands):
        self.commands = {name: float(commands.get(name, 0.)) for name in self.muscles.order}

    def step(self, dt_s=None):
        """Advance the physics by one control period, applying the muscle law.

        The physics step is 0.1 ms and a motor neuron fires on a 1 ms grid, so one
        call runs several physics steps and updates the muscle state once per
        control period.  That keeps activation a smooth 5 ms lag instead of a
        per-physics-step jitter.
        """
        dt_s = float(self.model.opt.timestep) if dt_s is None else float(dt_s)
        substeps = max(1, int(round(dt_s / float(self.model.opt.timestep))))
        self.muscles.advance(self.commands, dt_s)
        lengths, speeds = self.muscle_geometry()
        for name, index in self.muscle_actuators.items():
            muscle = self.muscles.muscles[name]
            length = lengths.get(muscle.joint, muscle.rest_length_cm)
            speed = speeds.get(muscle.joint, 0.)
            # The actuator is linear in its control, so the Hill factors, the series
            # element and the moment arm are folded into the control.  Force and the
            # nominal arm already live in the model, in the actuator's gain and gear,
            # so they are not applied twice; the arm profile is a scale around that
            # nominal arm and is the only new factor.
            factor = max(0., muscle.relative_force(length, speed))
            qpos = self.qpos_index.get(muscle.joint)
            angle = float(self.data.qpos[qpos]) if qpos is not None else 0.
            self.data.ctrl[index] = min(
                1., max(0., muscle.series * factor * muscle.arm_scale(angle)))
        for name, value in self.beat.items():
            index = self.actuator_index.get(name)
            if index is not None:
                self.data.ctrl[index] = min(1., max(0., float(value)))
        applying = self.external_force is not None or bool(self.steering_torque)
        lift, forward = self.external_force or (0.0, 0.0)
        self.aerodynamic_torque = self.aerodynamic_torque
        if applying or self._was_applying:
            # Applied every substep: MuJoCo clears xfrc_applied at the end of mj_step,
            # so a force set once would act for 0.1 ms and vanish.  The zero case is
            # written too: a torque left in the slot from the previous control period is
            # otherwise latched, and a latching calibration measured a steady 10 degrees
            # turn from a moment that was never actually applied (see .work/twin/tc1.log).
            _, _, _, up = self.thorax_attitude()
            force = (forward + lift * up[0], lift * up[1], lift * up[2])
            roll_torque, pitch_torque = self.aerodynamic_torque
            # The wrench below is applied at the thorax's origin, which is not the centre
            # of mass, so a pure force there is also a moment.  The fly weighs about a
            # milligram and its inertia about the long axis is around 3e-6 g cm^2, so an
            # arm of a tenth of a millimetre under a dyne spins it at thousands of
            # radians per second squared: measured in .work/twin/fd2.log, the pitch rate
            # reached -404 rad/s and the animal tumbled end over end.  The offset is
            # compensated here so that the force acts as a force and only the aero
            # moments act as moments.
            # MuJoCo applies xfrc at the body frame origin, not at the centre of mass, and
            # this model's centre of mass sits 9.6e-5 cm above the thorax origin.  That
            # is a micron, but the fly's inertia is 3.5e-7 g cm^2, so a dyne of lift
            # through that micron is 540 rad/s^2: measured in .work/twin/fa1.log, a bare
            # 1 dyne upward force pitched the body at -54 rad/s in a tenth of a second
            # and turned a climb into a tumble.  The lever is rotated into the world with
            # the body's own rotation matrix and compensated, so a force here acts as a
            # force and only the aerodynamic moments act as moments.
            # The moment the force makes about the centre of mass is (origin - com) x F,
            # which is -offset x F; adding offset x F cancels it.  Getting the sign
            # backwards doubles the lever instead of removing it, which is what the first
            # attempt did: .work/twin/fp2.log shows a bare dyne of lift spinning the body
            # at 17 rad/s.
            compensation = _cross(self.inertial_offset(self.thorax_body), force)
            for _ in range(substeps):
                self.data.xfrc_applied[self.thorax_body][:3] = force
                self.data.xfrc_applied[self.thorax_body][3] = roll_torque + compensation[0]
                self.data.xfrc_applied[self.thorax_body][4] = pitch_torque + compensation[1]
                self.data.xfrc_applied[self.thorax_body][5] = self.steering_torque + compensation[2]
                self.mujoco.mj_step(self.model, self.data)
            self._was_applying = applying
            return self.state()
        for _ in range(substeps):
            self.mujoco.mj_step(self.model, self.data)
        return self.state()

    def run(self, duration_s, *, spikes=None, dt_s=0.001, on_step=None):
        """Run a stretch of model time, holding recruitment from the given spikes."""
        if spikes is not None:
            self.set_commands(self.command_from_spikes(spikes))
        samples = int(round(duration_s / dt_s))
        trajectory = []
        for index in range(samples):
            state = self.step(dt_s)
            state["t_s"] = (index + 1) * dt_s
            trajectory.append(state)
            if on_step is not None:
                on_step(index, state)
        return trajectory

    def summary(self):
        return {
            "bodies": int(self.model.nbody),
            "joints": int(self.model.njnt),
            "geometries": int(self.model.ngeom),
            "actuators": int(self.model.nu),
            "muscles": len(self.muscles.order),
            "muscles_with_neurons": sum(1 for name in self.muscles.order if self.mapping.get(name)),
            # Unique neurons, not the sum over muscles: one motor neuron usually drives
            # the flexor of a joint and the extensor of its neighbour, so summing counts
            # it several times (630 against 423 real cells, measured in .work/twin/val1.py).
            "neurons_mapped": len({int(n) for ids in self.mapping.values() for n in ids}),
            "neurons_unmapped": len(self.unmapped),
            "timestep_s": float(self.model.opt.timestep),
            "mass_gram": float(self.model.body_mass.sum()),
        }

def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])

def _quaternion_product(a, b):
    """Hamilton product, (w, x, y, z) convention, the one MuJoCo stores."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)
