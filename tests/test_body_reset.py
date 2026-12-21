"""A body that ran an episode is the body the next episode must start from.

The corpus is built by running hundreds of episodes in one process, often on one
TwinBody.  If a reset leaves anything behind -- a muscle series element, a command,
an aerodynamic force -- the second run starts from a different state than the first
and every comparison across episodes quietly measures the leftover instead of the
stimulus.
"""

from __future__ import annotations

import pytest


def _twin():
    try:
        import mujoco  # noqa: F401
    except ImportError:  # pragma: no cover - the twin needs the physics engine
        pytest.skip("mujoco is not installed")
    from service.infrastructure.body.twin import TwinBody
    return TwinBody()


def _run(body, steps, spikes):
    from service.infrastructure.body.loop import BehaviourLoop
    loop = BehaviourLoop(body, compliance=1.0)
    loop.settle(steps=50)
    trace = []
    for _ in range(steps):
        loop.advance(0.001, spikes)
        trace.append(tuple(round(v, 12) for v in body.state()["position_cm"]))
    return loop, trace


def test_a_second_episode_on_one_body_repeats_the_first():
    body = _twin()
    from service.infrastructure.body.loop import BehaviourLoop
    loop = BehaviourLoop(body, compliance=1.0)
    loop.settle(steps=50)
    mapped = sorted(loop._mapped)[:8]
    spikes = {int(cell): 1 for cell in mapped}

    first = []
    for _ in range(80):
        loop.advance(0.001, spikes)
        first.append(tuple(float(v) for v in body.state()["position_cm"]))
    # An escape and a wingbeat are the states most likely to survive a reset, so the
    # episode that the reset has to undo is a violent one.
    loop.trigger_escape(side=1.0)
    loop.start_flight(1.0)
    for _ in range(40):
        loop.advance(0.001, spikes)

    loop.reset()
    loop.settle(steps=50)
    second = []
    for _ in range(80):
        loop.advance(0.001, spikes)
        second.append(tuple(float(v) for v in body.state()["position_cm"]))

    assert first == second


def test_reset_clears_the_muscle_series_element():
    body = _twin()
    from service.infrastructure.body.loop import BehaviourLoop
    loop = BehaviourLoop(body, compliance=1.0)
    loop.settle(steps=50)
    mapped = sorted(loop._mapped)[:8]
    for _ in range(40):
        loop.advance(0.001, {int(cell): 1 for cell in mapped})
    assert any(m.series > 0.0 for m in body.muscles.muscles.values())
    loop.reset()
    assert all(m.series == 0.0 for m in body.muscles.muscles.values())
    assert all(m.activation == 0.0 for m in body.muscles.muscles.values())
