"""Map the connectome's motor neurons onto the twin's muscles.

The connectome gives 319 leg motor neurons in six leg regions, 214 abdominal motor
neurons in ten neuromeres and 26 wing and haltere motor neurons.  The body model
gives 204 muscles: 132 on the six legs, 28 on the fourteen abdominal joints, 12 on
the wings, 4 on the halteres and 28 on the head and antennae.  Neither source names
the muscle a neuron innervates, so the map below is explicit, derived from the
neuron's own anatomical type and kept in one place, so that every claim about it
can be checked or replaced.

What the map is and is not:

  * it is a typology, not a measurement: "Ti flexor MN" innervates a tibia
    flexor, and nothing in the connectome contradicts that;
  * it does not decide the laterality of a muscle, which is why a muscle is
    driven by the mean recruitment of every neuron mapped to it;
  * it leaves 103 of the 319 leg neurons unmapped on purpose.  The ltm cells are
    stretch receptors and the Ta/Fe cells move the tarsus and the femur, which
    the twin does not actuate yet.  Mapping them onto the nearest muscle would
    invent a connection the data does not carry.
  * every name it produces must be the name of an actuator the body actually has.
    The wing hinge's left extensor is called wing_pitch_wing_pitch_left_extensor in
    the exporter, and a map that wrote wing_pitch_left_extensor drove nothing at all
    while looking correct: the key was missing, the bridge wrote into it, and the
    command vanished without an error.  TwinBody asserts the subset instead.
  * a cell whose drive is split between two muscles carries its share here rather
    than in the caller.  The abdominal map is the only one that does: one ad cell
    pulls its segment's pitch and, on its own side, the segment's yaw, and half of a
    spike each is the choice written down below.
"""

from __future__ import annotations

import json

LEG_REGIONS = {"front_left": "T1_left", "front_right": "T1_right",
               "middle_left": "T2_left", "middle_right": "T2_right",
               "hind_left": "T3_left", "hind_right": "T3_right"}
# Motor neuron type -> (joint group, direction).  "flexor" shortens the joint.
LEG_TYPES = {
    "Ti flexor MN": ("tibia", "flexor"),
    "Acc. ti flexor MN": ("tibia", "flexor"),
    "Ti extensor MN": ("tibia", "extensor"),
    "Tr flexor MN": ("femur_twist", "flexor"),
    "Acc. tr flexor MN": ("femur_twist", "flexor"),
    "Sternotrochanter MN": ("femur_twist", "flexor"),
    "Tr extensor MN": ("femur_twist", "extensor"),
    "Tergotr. MN": ("femur_twist", "extensor"),
    "Fe reductor MN": ("coxa_abduct", "flexor"),
    "Sternal anterior rotator MN": ("coxa_abduct", "flexor"),
    "Pleural remotor/abductor MN": ("coxa_abduct", "extensor"),
    "Sternal posterior rotator MN": ("coxa_abduct", "extensor"),
    "Sternal adductor MN": ("coxa_abduct", "extensor"),
}
# Abdominal neuromere -> the segment whose dorsal muscle it is.  A10 has no
# segment of its own and pulls the last one.
NEUROMERE_SEGMENTS = {"A1": "abdomen", "A2": "abdomen_2", "A3": "abdomen_3",
                      "A4": "abdomen_4", "A5": "abdomen_5", "A6": "abdomen_6",
                      "A7": "abdomen_7", "A8": "abdomen_7", "A9": "abdomen_7",
                      "A10": "abdomen_7"}


def muscle_of_leg_neuron(region, neuron_type):
    """Muscle name for a leg motor neuron, or None if the twin has no such muscle."""
    leg = LEG_REGIONS.get(region)
    entry = LEG_TYPES.get(neuron_type)
    if leg is None or entry is None:
        return None
    joint, direction = entry
    return "%s_%s_%s" % (joint, leg, direction)


def muscles_of_abdominal_neuron(neuromere, soma_side):
    """Muscles an abdominal motor neuron drives, as (muscle, weight) pairs.

    The dorsal muscles are the ones that curl the abdomen, so every ad cell pulls
    the pitch flexor.  The lateral component is a modelling choice: the two sides
    of the segment are pulled by the cells whose bodies sit on that side, which is
    what makes a one-sided stimulus bend rather than shorten the abdomen.  The
    connectome does not carry the muscle a cell innervates, so this is labelled a
    choice, not a measurement.
    """
    segment = NEUROMERE_SEGMENTS.get(neuromere)
    if segment is None:
        return []
    # The exporter names a muscle "<group>_<part>_<direction>", so the first
    # segment reads abdomen_pitch_abdomen_flexor and the others
    # abdomen_pitch_abdomen_2_flexor.
    pair = [("abdomen_pitch_%s_flexor" % segment, 0.5)]
    if soma_side == "L":
        pair.append(("abdomen_yaw_%s_flexor" % segment, 0.5))
    elif soma_side == "R":
        pair.append(("abdomen_yaw_%s_extensor" % segment, 0.5))
    return pair


# Wing motor neuron type -> (joint group, direction, which side of the body).
# DLM, the dorsal longitudinal muscle, is the wing elevator, and DVM, the dorsal
# ventral muscle, is the depressor; that is the one part of this map the Drosophila
# literature settles.  Everything else about flight - yaw, roll, the stroke
# amplitude - has no named muscle in the connectome, so the flight programme drives
# those actuators directly and no cell is mapped onto them.
WING_TYPES = {
    "DLMn a, b": ("wing_pitch", "extensor"),
    "DLMn c-f": ("wing_pitch", "extensor"),
    "DVMn 1a-c": ("wing_pitch", "flexor"),
    "DVMn 2a, b": ("wing_pitch", "flexor"),
    "DVMn 3a, b": ("wing_pitch", "flexor"),
    "hDVM MN": ("haltere", "flexor"),
}


def muscle_of_wing_neuron(neuron_type, side):
    """Muscle name for a wing or haltere motor neuron, or None if it is unknown."""
    entry = WING_TYPES.get(neuron_type)
    if entry is None:
        return None
    joint, direction = entry
    suffix = "left" if side == "L" else "right"
    # The exporter repeats the joint group in the wing and haltere names:
    # wing_pitch_wing_pitch_left_extensor, haltere_haltere_left_flexor.  With the
    # group left out the map produced four wing_pitch keys that no actuator carries;
    # it looked complete and drove nothing.
    return "%s_%s_%s_%s" % (joint, joint, suffix, direction)


def lateral_of_muscle(name):
    """Which side of the body a muscle lies on: 'L', 'R', or None for the midline.

    The side is in the name the exporter gives a muscle, not in a table here: a leg
    or wing muscle reads ..._left_... or ..._right_....  The abdomen is the exception,
    and the exception is the choice written down in muscles_of_abdominal_neuron: a
    yaw flexor is the left side's muscle and a yaw extensor the right one's, while the
    pitch pair pulls the segment from the midline and has no side at all.

    The loop needs this to tell a stimulus on one flank from one on the other: a
    motor burst is a burst whether it happened on the left or on the right, and only
    the muscles it drove say which.
    """
    if "_left_" in name or name.endswith("_left"):
        return "L"
    if "_right_" in name or name.endswith("_right"):
        return "R"
    if name.startswith("abdomen_yaw"):
        return "L" if name.endswith("flexor") else "R"
    return None

def build_map(leg_path, abdominal_path, wing_path=None):
    """Read the motor inventories and return the muscle -> neuron map.

    Returns (mapping, weights, unmapped).  A cell whose drive is split between two
    muscles appears in both lists of mapping and carries its share in weights;
    every other cell weighs one.  The share belongs here rather than in the caller,
    because a caller that forgets it silently doubles the drive of every abdominal
    cell that bends a segment instead of shortening it.
    """
    with open(leg_path, encoding="utf-8") as handle:
        leg_inventory = json.load(handle)
    with open(abdominal_path, encoding="utf-8") as handle:
        abdominal_inventory = json.load(handle)
    wing_inventory = None
    if wing_path:
        with open(wing_path, encoding="utf-8") as handle:
            wing_inventory = json.load(handle)

    mapping = {}
    weights = {}
    unmapped = []
    mapped_ids = set()

    def add(muscle, neuron_id, weight):
        neuron_id = int(neuron_id)
        ids = mapping.setdefault(muscle, [])
        if neuron_id not in ids:
            ids.append(neuron_id)
        share = weights.setdefault(muscle, {})
        share[neuron_id] = share.get(neuron_id, 0.0) + float(weight)
        mapped_ids.add(neuron_id)

    for cell in leg_inventory["cells"]:
        muscle = muscle_of_leg_neuron(cell.get("region"), cell.get("type"))
        if muscle is None:
            unmapped.append(("leg", int(cell["id"]), cell.get("type")))
            continue
        add(muscle, cell["id"], 1.0)
    for cell in abdominal_inventory["cells"]:
        # The abdominal inventory also ships the wing, haltere, spiracle and head
        # motor neurons, because they all leave the same ganglion.  Only the ad cells
        # belong to the abdomen; a wm cell read as an abdominal one would curl a
        # segment every time a wing muscle twitched.
        if cell.get("subclass") == "ad":
            pairs = muscles_of_abdominal_neuron(cell.get("neuromere"), cell.get("soma_side"))
            if not pairs:
                unmapped.append(("abdomen", int(cell["id"]), cell.get("type")))
                continue
            for muscle, share in pairs:
                add(muscle, cell["id"], share)
            continue
        muscle = muscle_of_wing_neuron(cell.get("type"), cell.get("soma_side"))
        if muscle is None:
            unmapped.append(("abdomen", int(cell["id"]), cell.get("type")))
            continue
        add(muscle, cell["id"], 1.0)
    for cell in (wing_inventory or {}).get("cells", []):
        # The wing inventory repeats the cells the abdominal one already carries:
        # 26 of its cells have the same id, and counting both would double every
        # wing motor neuron's command.
        if int(cell["id"]) in mapped_ids:
            continue
        muscle = muscle_of_wing_neuron(cell.get("type"), cell.get("soma_side"))
        if muscle is None:
            unmapped.append(("wing", int(cell["id"]), cell.get("type")))
            continue
        add(muscle, cell["id"], 1.0)
    return mapping, weights, unmapped


def recruitment(spikes, neuron_ids, *, gain=0.05, saturation=1.0, weights=None):
    """Recruitment of one muscle from the spikes its neurons produced in a window.

    A rate code: each spike adds ``gain`` to the command and the sum is clipped at
    ``saturation``.  At the measured firing of a recruited motor neuron (one to
    three spikes in a ten millisecond window) this reaches full recruitment in
    two to four spikes, which is the order of magnitude of a real twitch fusion.

    ``weights`` carries a cell's share when it drives more than one muscle: half a
    spike to the segment's pitch and half to its yaw is one spike of drive, not two.
    """
    total = 0.0
    for neuron in neuron_ids:
        count = spikes.get(neuron, 0)
        if count:
            total += count * (1.0 if weights is None else float(weights.get(neuron, 1.0)))
    return min(saturation, gain * total)

