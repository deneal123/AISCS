import pytest

from service.infrastructure.stimulation.feedback.unresolved import validate_unresolved


def row(**overrides):
    return {'source_id': 10, 'target_id': 20,
            'source_position_8nm': [1, 2, 3], 'target_position_8nm': [4, 5, 6],
            'target_distance_um': 7.5, 'stimulated_ticks_ms': [1, 5], **overrides}


def test_a_complete_unresolved_declaration_is_accepted():
    rows = [row()]
    assert validate_unresolved(rows, source_ids=[10, 20], duration_ms=6) == rows


@pytest.mark.parametrize('mutation', [
    {'source_id': 0}, {'target_id': -1}, {'target_distance_um': -0.1},
    {'target_distance_um': float('nan')}, {'target_distance_um': True},
    {'source_position_8nm': [1, 2]}, {'source_position_8nm': [1, 2, -3]},
    {'stimulated_ticks_ms': [1, 1]}, {'stimulated_ticks_ms': [0]},
    {'stimulated_ticks_ms': [1, 7]}, {'stimulated_ticks_ms': 'x'},
    {'extra': 1}])
def test_an_incomplete_declaration_is_rejected(mutation):
    with pytest.raises(ValueError, match='unresolved target'):
        validate_unresolved([row(**mutation)], source_ids=[10, 20], duration_ms=6)


@pytest.mark.parametrize('rows', [None, {}, [{}], [{'source_id': 10}], ['x']])
def test_a_malformed_list_is_rejected(rows):
    with pytest.raises(ValueError, match='Invalid unresolved target geometry'):
        validate_unresolved(rows)
