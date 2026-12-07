"""The three senses that did not exist: touch, smell, sight.

Each test states the claim the encoder makes and, where the claim is a proxy, says so:
the connectome fixes the cells and the nerve or receptor type, not the individual claw
or the direction a photoreceptor looks.
"""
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
    keys = ("bodyId", "subclass", "entryNerve", "type")
    return {key: [row.get(key) for row in rows] for key in keys}


def test_the_three_channels_pick_only_their_own_cells():
    table = annotations_from([
        {"bodyId": 1, "subclass": "leg bristle", "entryNerve": "ProLN", "type": "b1 MN"},
        {"bodyId": 2, "subclass": None, "entryNerve": "AN", "type": "ORN_DA1"},
        {"bodyId": 3, "subclass": None, "entryNerve": None, "type": "R1-R6"},
        {"bodyId": 4, "subclass": "chordotonal organ", "entryNerve": "MetaLN", "type": "x"},
    ])
    cells = senses.cells_from_annotations(table)
    assert cells["touch"] == {"ProLN": [1]}, cells["touch"]
    assert cells["smell"] == {"ORN_DA1": [2]}, cells["smell"]
    assert cells["sight"] == [3], cells["sight"]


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


def test_sight_puts_a_bright_object_in_the_half_of_the_field_it_is_in():
    eye = senses.Vision(range(1, 65 * 56 + 1), columns=64, rows=56)
    left = eye.look([([0.0, 1.0, 0.0], 1.0)])
    left_lit = sum(1 for value in left.values() if value > 0)
    right = eye.look([([0.0, -1.0, 0.0], 1.0)])
    right_lit = sum(1 for value in right.values() if value > 0)
    assert left_lit == right_lit == 1, (left_lit, right_lit)
    left_cell = max(left, key=lambda cell: left[cell])
    right_cell = max(right, key=lambda cell: right[cell])
    assert left_cell != right_cell, (left_cell, right_cell)


def test_sight_keeps_the_cells_it_has_no_room_for_silent():
    eye = senses.Vision(range(1, 11), columns=2, rows=2)
    assert len(eye.bins) == 4, eye.bins
    assert eye.record()["cells"] == 4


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
