"""Extract graph-model inputs suppressed at independently simulated sources.

These are LIF events with a model delay and predicted signs, not calibrated
synaptic conductances or a physical simulation of their effect on sources.
"""

from __future__ import annotations

import numpy as np

from service.domain.event_limits import EVENT_LIMIT


def suppressed_source_inputs(graph, source_ids, edge_events, network, *, duration_ms):
    if (not isinstance(source_ids, list) or not source_ids
            or len(set(source_ids)) != len(source_ids)
            or any(type(body) is not int or body <= 0 for body in source_ids)
            or type(duration_ms) is not int or duration_ms < 1
            or not isinstance(edge_events, list) or not isinstance(network, dict)):
        raise ValueError('Invalid source feedback input')
    source_positions = np.searchsorted(graph.ids, source_ids)
    if any(pos >= graph.size or int(graph.ids[pos]) != body
           for pos, body in zip(source_positions, source_ids, strict=True)):
        raise ValueError('Unknown source')
    selected_positions = np.zeros(graph.size, dtype=np.bool_)
    selected_positions[source_positions] = True
    selected_ids = set(source_ids)
    neurons = np.asarray(network.get('spike_neurons'))
    times = np.asarray(network.get('spike_times_ms'))
    if (neurons.ndim != 1 or neurons.dtype.kind not in 'iu' or times.shape != neurons.shape
            or not np.isfinite(times).all() or np.any(neurons < 0) or np.any(neurons >= graph.size)
            or np.any(times < 1) or np.any(times > duration_ms)
            or np.any(times != np.floor(times)) or selected_positions[neurons].any()):
        raise ValueError('Invalid graph events')
    incoming = []

    def append(pre, post, tick, count, kind):
        arrival = tick + 2
        incoming.append({'source_id': int(graph.ids[pre]), 'target_id': int(graph.ids[post]),
                         'emission_tick_ms': tick, 'delivery_tick_ms': arrival,
                         'synapse_count': count, 'predicted_sign': int(graph.signs[pre]),
                         'kind': kind, 'within_window': arrival <= duration_ms,
                         'affects_replay': arrival < duration_ms})
        if len(incoming) > EVENT_LIMIT:
            raise ValueError('Source feedback exceeds event limit')

    verified_edges = {}
    for event in edge_events:
        if not isinstance(event, dict) or set(event) != {'source_id', 'target_id', 'tick', 'count'}:
            raise ValueError('Invalid source edge event')
        if any(type(event[key]) is not int for key in event):
            raise ValueError('Invalid source edge event')
        if event['target_id'] not in selected_ids:
            continue
        if (event['source_id'] not in selected_ids
                or not 1 <= event['tick'] <= duration_ms or event['count'] <= 0):
            raise ValueError('Invalid source edge event')
        pair = (event['source_id'], event['target_id'])
        verified = verified_edges.get(pair)
        if verified is None:
            pre = int(np.searchsorted(graph.ids, pair[0]))
            post = int(np.searchsorted(graph.ids, pair[1]))
            candidates = np.flatnonzero(graph.posts[graph.ptr[pre]:graph.ptr[pre + 1]] == post)
            if len(candidates) != 1:
                raise ValueError('Source edge is not registered')
            verified = (pre, post, int(graph.counts[graph.ptr[pre] + candidates[0]]))
            verified_edges[pair] = verified
        pre, post, max_count = verified
        if event['count'] > max_count:
            raise ValueError('Source edge is not registered')
        append(pre, post, event['tick'], event['count'], 'physical-source-edge')

    for pre, tick in zip(neurons, times, strict=True):
        pre = int(pre)
        start, end = int(graph.ptr[pre]), int(graph.ptr[pre + 1])
        for relative in np.flatnonzero(selected_positions[graph.posts[start:end]]):
            edge = start + int(relative)
            append(pre, int(graph.posts[edge]), int(tick), int(graph.counts[edge]),
                   'lif-network-spike')
    incoming.sort(key=lambda item: (item['delivery_tick_ms'], item['source_id'],
                                    item['target_id'], item['kind']))
    return {'events': incoming, 'delivery_delay_ms': 2,
            'graph_sha256': graph.provenance.get('manifest_sha256'),
            'interpretation': 'suppressed LIF-model inputs; no physical feedback applied'}
