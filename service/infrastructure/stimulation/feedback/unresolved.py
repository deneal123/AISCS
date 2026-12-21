"""Validation of explicitly unresolved target-geometry feedback rows."""

from math import isfinite

UNRESOLVED_KEYS = {
    'source_id', 'target_id', 'source_position_8nm', 'target_position_8nm',
    'target_distance_um', 'stimulated_ticks_ms',
}


def validate_unresolved(rows, *, source_ids=None, duration_ms=None):
    """Accept only fully described rows that declare their unmapped synapses.

    An unresolved row is a declaration, never silence: it carries the physical
    positions, the measured distance and every tick the synapses would have
    fired. Callers decide whether such a partial schedule may be replayed.
    """
    if not isinstance(rows, list):
        raise ValueError('Invalid unresolved target geometry')
    known = None if source_ids is None else set(source_ids)
    for row in rows:
        if not isinstance(row, dict) or set(row) != UNRESOLVED_KEYS:
            raise ValueError('Invalid unresolved target geometry row')
        source, target = row['source_id'], row['target_id']
        if (type(source) is not int or source <= 0 or type(target) is not int
                or target <= 0 or (known is not None and (
                    source not in known or target not in known))):
            raise ValueError('Invalid unresolved target identity')
        for key in ('source_position_8nm', 'target_position_8nm'):
            point = row[key]
            if (not isinstance(point, list) or len(point) != 3
                    or any(type(value) is not int or value < 0 for value in point)):
                raise ValueError('Invalid unresolved target position')
        distance = row['target_distance_um']
        if (isinstance(distance, bool) or type(distance) not in (int, float)
                or not isfinite(distance) or distance < 0):
            raise ValueError('Invalid unresolved target distance')
        ticks = row['stimulated_ticks_ms']
        if (not isinstance(ticks, list)
                or any(type(tick) is not int or tick < 1 for tick in ticks)
                or len(set(ticks)) != len(ticks)
                or (duration_ms is not None and any(tick > duration_ms for tick in ticks))):
            raise ValueError('Invalid unresolved target ticks')
    return rows
