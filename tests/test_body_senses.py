"""The three senses that did not exist: touch, smell, sight.

Each test states the claim the encoder makes and, where the claim is a proxy, says so:
the connectome fixes the cells, the nerve and the receptor type, not the individual claw
or the direction a photoreceptor looks.
"""
import math

import pytest

from service.infrastructure.body import senses
from service.infrastructure.body.proprioception import Proprioception
from service.infrastructure.body.twin import TwinBody

try:  # The dev image carries no MuJoCo; the pure encoder tests do not need it.
    import mujoco  # noqa: F401
except ImportError:
    mujoco = None

needs_body = pytest.mark.skipif(mujoco is None, reason="mujoco is not installed")


def annotations_from(rows):
    """A minimal annotation table in the shape the graph loader produces."""
    keys = ("bodyId", "subclass", "entryNerve", "type", "somaSide", "rootSide")
    return {key: [row.get(key) for row in rows] for key in keys}


def test_the_three_channels_pick_only_their_own_cells():
    table = annotations_from([
        {"bodyId": 1, "subclass": "leg bristle", "entryNerve": "ProLN",
         "type": "b1 MN", "rootSide": "L"},
        {"bodyId": 2, "subclass": None, "entryNerve": "AN", "type": "ORN_DA1",
         "rootSide": "R"},
        {"bodyId": 3, "subclass": None, "entryNerve": None, "type": "R1-R6",
         "rootSide": "L"},
        {"bodyId": 4, "subclass": "chordotonal organ", "entryNerve": "MetaLN", "type": "x"},
    ])
    cells = senses.cells_from_annotations(table)
    assert cells["touch"] == {("leg bristle", "ProLN"): {"L": [1]}}, cells["touch"]
    assert cells["smell"] == {"ORN_DA1": {"R": [2]}}, cells["smell"]
    assert cells["sight"] == {"L": [3]}, cells["sight"]


def test_the_side_comes_from_the_root_when_the_soma_has_none():
    table = annotations_from([
        {"bodyId": 5, "subclass": "mechanosensory bristle", "entryNerve": "ADMN",
         "type": None, "somaSide": None, "rootSide": "L"},
        {"bodyId": 6, "subclass": "mechanosensory bristle", "entryNerve": "ADMN",
         "type": None, "somaSide": "R", "rootSide": "L"},
    ])
    cells = senses.cells_from_annotations(table)
    got = cells["touch"][("mechanosensory bristle", "ADMN")]
    assert got == {"L": [5], "R": [6]}, got


def test_a_bristle_without_a_nerve_is_left_out_rather_than_guessed():
    table = annotations_from([
        {"bodyId": 7, "subclass": "leg bristle", "entryNerve": None, "type": None},
    ])
    cells = senses.cells_from_annotations(table)
    assert cells["touch"] == {}, cells["touch"]


@needs_body
def test_touch_reads_the_force_each_leg_carries():
    body = TwinBody()
    for _ in range(400):
        body.step(0.001)
    sense = senses.ContactSense(body, {"ProLN": [11, 12], "MetaLN": [21, 22]})
    sense.rates_now()
    standing = dict(sense.rates)
    assert sense.touching > 0, sense.touching
    assert any(value > sense.rest_hz for value in standing.values()), standing
    assert sense.record()["anatomy"].startswith("entry nerve")


@needs_body
def test_a_leg_in_the_air_fires_at_the_rest_rate_and_a_loaded_leg_does_not():
    body = TwinBody()
    for _ in range(400):
        body.step(0.001)
    sense = senses.ContactSense(body, {"ProLN": [11, 12]}, rest_dyne=0.02, full_dyne=0.45)
    # Force the comparison rather than hoping the stance loads one side more: a leg with
    # no force must stay at rest, a leg with half the body's weight must not.
    sense._contacts = lambda: {"T1_left": 0.0, "T1_right": 0.40}
    rates = sense.rates_now()
    assert rates["T1_left"] == sense.rest_hz, rates
    assert rates["T1_right"] > sense.rest_hz, rates


@needs_body
def test_a_cell_with_a_side_is_never_dealt_onto_the_other_flank():
    body = TwinBody()
    cells = {("leg bristle", "ProLN"): {"L": [11, 12], "R": [21, 22]}}
    sense = senses.ContactSense(body, cells)
    assert sense.by_sheet["T1_left"] == [11, 12], sense.by_sheet
    assert sense.by_sheet["T1_right"] == [21, 22], sense.by_sheet


@needs_body
def test_a_wing_bristle_goes_to_the_wing_and_not_to_the_abdomen():
    body = TwinBody()
    cells = {
        ("wing bristle", "ADMN"): {"L": [31, 32], "R": [33]},
        ("mechanosensory bristle", "ADMN"): {"L": [41], "R": [42]},
    }
    sense = senses.ContactSense(body, cells)
    assert sense.by_sheet["wing_left"] == [31, 32], sense.by_sheet
    assert sense.by_sheet["wing_right"] == [33], sense.by_sheet
    assert sense.by_sheet["abdomen"] == [41, 42], sense.by_sheet
    assert sense.dropped == 0, sense.dropped


@needs_body
def test_touch_fires_the_whole_sheet_of_a_leg_on_one_millisecond():
    body = TwinBody()
    for _ in range(200):
        body.step(0.001)
    sense = senses.ContactSense(body, {"ProLN": [11, 12, 13]}, rest_hz=1000.0, full_hz=1000.0)
    events = sense.events(1, 0.001)
    fired = {cell for cell in events if cell in (11, 12, 13)}
    assert fired == {11, 12, 13}, fired


def test_smell_answers_the_receptor_type_it_is_typed_with():
    smell = senses.Olfaction({"ORN_DA1": [1, 2], "ORN_VA1d": [3]})
    assert smell.rates_now() == {"ORN_DA1": smell.rest_hz, "ORN_VA1d": smell.rest_hz}
    smell.smell({"ORN_DA1": 1.0})
    rates = smell.rates_now()
    assert rates["ORN_DA1"] == smell.full_hz, rates
    assert rates["ORN_VA1d"] == smell.rest_hz, rates


def test_an_odour_below_the_threshold_does_not_wake_the_receptor():
    smell = senses.Olfaction({"ORN_DA1": [1]}, threshold=0.2)
    smell.smell({"ORN_DA1": 0.1})
    assert smell.rates_now()["ORN_DA1"] == smell.rest_hz


def test_a_source_beside_one_antenna_fires_that_antenna_harder():
    # The two antennae stand 1.7 mm apart, which is the whole point of having two: a
    # source at one of them has to give the other a measurably weaker concentration.
    smell = senses.Olfaction({"ORN_DA1": {"L": [1, 2], "R": [3]}})
    smell.smell({"source_cm": (0.097, 0.008, 0.0), "decay_cm": 0.02,
                 "odours": {"ORN_DA1": 1.0}})
    rates = smell.rates_now()
    assert rates["ORN_DA1|L"] == smell.full_hz, rates
    assert smell.rest_hz < rates["ORN_DA1|R"] < rates["ORN_DA1|L"], rates
    smell.smell({"source_cm": (0.097, -0.009, 0.0), "decay_cm": 0.02,
                 "odours": {"ORN_DA1": 1.0}})
    flipped = smell.rates_now()
    assert flipped["ORN_DA1|R"] == smell.full_hz, flipped
    assert flipped["ORN_DA1|L"] < flipped["ORN_DA1|R"], flipped


def test_each_eye_has_its_own_lattice_and_an_object_on_one_side_lights_only_that_eye():
    # A point straight ahead is in both eyes, which is what the overlap in front is for;
    # a point to one side must be in one eye only.
    eye = senses.Vision({"L": range(1, 338), "R": range(1001, 1338)})
    # In the head's own axes +y is forward and -x is the animal's left, so these two
    # points are 57 degrees off the nose, one to each side.
    for point, expected in (((-math.sin(1.0), math.cos(1.0), 0.0), {"L"}),
                            ((math.sin(1.0), math.cos(1.0), 0.0), {"R"})):
        lit = eye.look([(point, 1.0)])
        sides = {key[0] for key, value in lit.items() if value > 0}
        assert sides == expected, (point, sides)
    front = eye.look([((0.0, 1.0, 0.0), 1.0)])
    assert {key[0] for key, value in front.items() if value > 0} == {"L", "R"}, front


def test_a_point_of_light_lights_a_facet_and_not_a_single_cell():
    eye = senses.Vision({"L": range(1, 71)}, cells_per_bin=7)
    lit = eye.look([((0.0, 1.0, 0.0), 1.0)])
    assert sum(1 for value in lit.values() if value > 0) == 1, lit
    cells = eye.bins[max(lit, key=lambda key: lit[key])]
    assert len(cells) == 7, cells


def test_sight_keeps_the_cells_it_has_no_room_for_silent():
    eye = senses.Vision(range(1, 11), columns=2, rows=2, cells_per_bin=1)
    assert len(eye.bins) == 4, eye.bins
    assert eye.record()["cells"] == 4
    assert eye.record()["cells_without_a_bin"] == 6, eye.silent


@needs_body
def test_the_scene_is_taken_from_the_head_and_not_from_the_world_origin():
    body = TwinBody()
    for _ in range(200):
        body.step(0.001)
    cells = {"L": range(1, 71), "R": range(1001, 1071)}
    world_eye = senses.Vision(cells, body=body, cells_per_bin=7)
    head = body.data.xpos[2]
    point = (float(head[0]) + 1.0, float(head[1]), float(head[2]))
    from_world = world_eye.look([(point, 1.0)])
    local = tuple(float(v) for v in world_eye._head_frame(point))
    flat_eye = senses.Vision(cells, cells_per_bin=7)
    from_local = flat_eye.look([(local, 1.0)])
    lit_world = {key for key, value in from_world.items() if value > 0}
    lit_local = {key for key, value in from_local.items() if value > 0}
    assert lit_world == lit_local, (lit_world, lit_local)


@needs_body
def test_the_sensorium_adds_the_senses_up_and_hands_them_to_one_interface():
    body = TwinBody()
    proprio = Proprioception(body, {"campaniform sensilla": [101, 102]})
    sensorium = senses.Sensorium([proprio, senses.Olfaction({"ORN_DA1": [1]})])
    events = sensorium.events(1, 0.001)
    assert isinstance(events, dict)
    record = sensorium.record()
    assert len(record["senses"]) == 2, record
    assert sensorium.smell() is not None
    assert sensorium.sight() is None
