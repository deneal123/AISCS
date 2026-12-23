"""One ceiling for explicit, non-truncated event schedules.

The limit is a safety stop, not a target: callers raise when it is exceeded
instead of silently dropping events. The frontend contracts (``max_events``)
and backend manifest validation must stay in step with this value.
"""

EVENT_LIMIT = 50_000_000
