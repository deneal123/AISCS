"""Pack an episode corpus into the shape an ECAP pipeline already reads.

A real compound-action-potential corpus is, in practice, three things: a matrix of
waveforms aligned on the stimulus, one row of protocol parameters per waveform, and a
recruitment curve somebody has already inverted. Almost every published ECAP study
publishes those three in some private arrangement, which is why corpora are rarely
reusable across labs. This module writes them in the arrangement that needs no
translation:

  waveforms.npz   time_ms (shared grid), signals (episodes x samples), episode ids
  protocol.csv    one row per episode: site, current, pulse width, duration, seed
  channels.csv    the derived quantities an ECAP pipeline computes: ptp, N1/P1,
                  recruited fibres, latency, and the behaviour that followed
  recruitment.csv the cumulative amplitude-against-fibres curve of every episode
  card.json       field-by-field description, including what is NOT calibrated

The one column here that no real corpus can have is ``recruited_fibres``. A real
ECAP is used to ESTIMATE how many fibres fired, and never reports it; the twin knows
the count exactly because it built the volley. That asymmetry is the point of the
export, and the card says so rather than letting a reader assume the column was
measured.
"""

from __future__ import annotations

import csv
import json

import numpy as np

FORMAT = "malecns-ecap-compatible-v1"
DT_MS = 0.05


def _signal(record):
    """The waveform of one episode, or None when the episode has no channel.

    A receipt that carries only its peak is treated as absent rather than as a flat
    line: the peak was computed from samples nobody kept, and re-inventing them here
    would be fabricating the only part of the corpus a reader can re-analyse.
    """
    block = record.get("compound_action") or {}
    samples = block.get("waveform_uv")
    if not samples:
        return None
    return np.asarray(samples, dtype=float)


def waveforms(records, dt_ms=DT_MS):
    """Stack the channels on one time grid, padding a short one with zeros.

    A channel that is missing entirely is left out and counted, not padded: a row of
    zeros would read as a measured flat line, which is the one thing a silent
    preparation is not.
    """
    rows = []
    kept = []
    for record in records:
        signal = _signal(record)
        if signal is None or not len(signal):
            continue
        rows.append(signal)
        kept.append(record)
    if not rows:
        return {"time_ms": np.zeros(0), "signals": np.zeros((0, 0)), "records": []}
    width = max(len(row) for row in rows)
    stacked = np.zeros((len(rows), width))
    for index, row in enumerate(rows):
        stacked[index, :len(row)] = row
    return {"time_ms": np.arange(width) * float(dt_ms), "signals": stacked,
            "records": kept}


def extract_ecap_peaks(signal, time_ms, *, valid=None, onset_ms=0.0,
                       search_ms=(0.5, 40.0)):
    """The three landmarks an ECAP pipeline reads, in the order they happen.

    A compound action potential is triphasic: a first positive peak P1, a deep negative
    trough N1 and a second positive peak P2.  An earlier version took the deepest
    trough and then the maximum after it and called that maximum P1, so every exported
    row carried P2 in the P1 column and any pipeline fitting P1 latency was fitting the
    wrong landmark.  The windows here are derived from the trough, not from a fixed
    order: P1 is the maximum between the blanking end and N1, P2 the maximum after N1.

    ``valid`` is the acquisition mask; a sample hidden by blanking is not a peak, so a
    window is cut by it rather than by time alone.  A flat channel returns None for
    every landmark rather than a zero that would read as measured.
    """
    signal = np.asarray(signal, dtype=float)
    time_ms = np.asarray(time_ms, dtype=float)
    empty = {"p1_uv": None, "p1_ms": None, "n1_uv": None, "n1_ms": None,
             "p2_uv": None, "p2_ms": None, "ptp_n1_p2_uv": None,
             "ptp_total_uv": None, "auc_abs_uv_ms": None, "rms_uv": None,
             "n1_fwhm_ms": None, "onset_latency_ms": None, "p2_n1_ratio": None}
    if not len(signal) or signal.shape != time_ms.shape or not np.any(signal):
        return empty
    usable = np.ones(len(signal), dtype=bool) if valid is None else np.asarray(valid, dtype=bool)
    if usable.shape != signal.shape:
        raise ValueError("Invalid acquisition mask")
    window = (time_ms >= max(search_ms[0], float(onset_ms))) & (time_ms <= search_ms[1])
    window &= usable
    if not window.any():
        return empty
    index = np.flatnonzero(window)
    local = signal[index]
    trough = int(index[int(np.argmin(local))])
    before = index[index < trough]
    after = index[index > trough]
    p1 = int(before[int(np.argmax(signal[before]))]) if len(before) else None
    p2 = int(after[int(np.argmax(signal[after]))]) if len(after) else None
    out = dict(empty)
    out["n1_uv"] = round(float(signal[trough]), 6)
    out["n1_ms"] = round(float(time_ms[trough]), 6)
    if p1 is not None:
        out["p1_uv"] = round(float(signal[p1]), 6)
        out["p1_ms"] = round(float(time_ms[p1]), 6)
    if p2 is not None:
        out["p2_uv"] = round(float(signal[p2]), 6)
        out["p2_ms"] = round(float(time_ms[p2]), 6)
        out["ptp_n1_p2_uv"] = round(float(signal[p2]) - float(signal[trough]), 6)
        out["p2_n1_ratio"] = (round(float(signal[p2]) / float(signal[trough]), 6)
                              if float(signal[trough]) else None)
    kept = signal[index]
    out["ptp_total_uv"] = round(float(np.ptp(kept)), 6)
    out["rms_uv"] = round(float(np.sqrt(np.mean(kept ** 2))), 6)
    out["auc_abs_uv_ms"] = round(float(np.trapezoid(np.abs(kept), time_ms[index])), 6)
    # Onset: the first sample after blanking that leaves the pre-stimulus noise band,
    # at a tenth of this channel's own peak.  A fraction of the channel's peak is the
    # only scale available without a measured baseline per episode.
    noise = float(np.max(np.abs(kept))) * 0.1
    above = np.flatnonzero(np.abs(kept) > noise)
    if len(above):
        first = int(index[above[0]])
        out["onset_latency_ms"] = round(float(time_ms[first]) - float(onset_ms), 6)
    # Width of N1 at half its own depth, which is the duration an ECAP fit reports.
    half = float(signal[trough]) / 2.0
    left = trough
    while left > 0 and signal[left] < half:
        left -= 1
    right = trough
    while right < len(signal) - 1 and signal[right] < half:
        right += 1
    out["n1_fwhm_ms"] = round(float(time_ms[right] - time_ms[left]), 6)
    return out


def recruitment_csv(rows):
    """Cumulative amplitude against fibres, one curve per episode, sorted by fibres."""
    out = []
    for name, curve in rows:
        for fibres, amplitude in sorted(curve):
            out.append({"episode": name, "recruited_fibres": int(fibres),
                        "ptp_uv": round(float(amplitude), 6)})
    return out


def export(records, directory, *, dt_ms=DT_MS, card_extra=None):
    """Write the five files and return the card that describes them."""
    from pathlib import Path

    from .dataset import escape_signature

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    bundle = waveforms(records, dt_ms=dt_ms)
    kept = bundle["records"]
    absent = len(records) - len(kept)

    ids = np.asarray([f"ep{index:05d}" for index in range(len(kept))])
    np.savez_compressed(directory / "waveforms.npz",
                        time_ms=bundle["time_ms"], signals=bundle["signals"],
                        episode_id=ids)

    protocol_rows = []
    channel_rows = []
    curves = []
    for index, record in enumerate(kept):
        name = str(ids[index])
        block = record.get("compound_action") or {}
        body = record.get("body") or {}
        # The pulse width is the episode's own protocol, not a constant: a corpus that
        # declares 1.0 ms for a 0.2 ms pulse shifts every latency by 0.8 ms, and a
        # latency is the column an ECAP fit is read from.
        reference = block.get("reference_um")
        protocol_rows.append({
            "episode": name,
            "site_um": " ".join(f"{float(v):.3f}" for v in (record.get("site_um") or ())),
            "current_na": float(record.get("current_na") or 0.0),
            # Empty when the record never declared a protocol: an unknown width is not
            # the same fact as a one-millisecond pulse, and writing the default back
            # would make the corpus look as if it had been measured.
            "pulse_width_ms": ("" if record.get("pulse_width_ms") is None
                               else float(record["pulse_width_ms"])),
            "onset_ms": ("" if record.get("onset_ms") is None
                         else float(record["onset_ms"])),
            "duration_ms": int(record.get("duration_ms") or 0),
            "dt_ms": float(dt_ms),
            "seed": int(record.get("seed") or 0),
            "reference_um": ("" if not reference
                             else " ".join(f"{float(v):.3f}" for v in reference)),
            "conduction_distance_um": ("" if block.get("conduction_distance_um") is None
                                       else float(block["conduction_distance_um"])),
            "preparation": str(block.get("preparation") or ""),
        })
        # Peaks are read from the recorded channel when the acquisition stage ran,
        # because that is what a pipeline downstream of the amplifier sees; the neural
        # channel is the fallback for an episode built before the stage existed.
        recorded = block.get("recorded_uv")
        valid = block.get("valid_mask")
        samples = (np.asarray(recorded, dtype=float) if recorded
                   else bundle["signals"][index])
        landmarks = extract_ecap_peaks(
            samples, bundle["time_ms"][:len(samples)], valid=valid,
            onset_ms=float(record.get("onset_ms") or 0.0),
            search_ms=(0.5, min(40.0, float(dt_ms) * max(len(samples) - 1, 1))))
        channel_rows.append({
            "episode": name,
            "ptp_uv": float(block.get("ptp_uv") or 0.0),
            "recorded_ptp_uv": ("" if block.get("recorded_ptp_uv") is None
                                else float(block["recorded_ptp_uv"])),
            "peak_at_ms": ("" if block.get("peak_at_ms") is None
                           else float(block["peak_at_ms"])),
            "n1_uv": "" if landmarks["n1_uv"] is None else landmarks["n1_uv"],
            "n1_ms": "" if landmarks["n1_ms"] is None else landmarks["n1_ms"],
            "p1_uv": "" if landmarks["p1_uv"] is None else landmarks["p1_uv"],
            "p1_ms": "" if landmarks["p1_ms"] is None else landmarks["p1_ms"],
            "p2_uv": "" if landmarks["p2_uv"] is None else landmarks["p2_uv"],
            "p2_ms": "" if landmarks["p2_ms"] is None else landmarks["p2_ms"],
            "ptp_n1_p2_uv": ("" if landmarks["ptp_n1_p2_uv"] is None
                             else landmarks["ptp_n1_p2_uv"]),
            "auc_abs_uv_ms": ("" if landmarks["auc_abs_uv_ms"] is None
                              else landmarks["auc_abs_uv_ms"]),
            "n1_fwhm_ms": ("" if landmarks["n1_fwhm_ms"] is None
                           else landmarks["n1_fwhm_ms"]),
            "onset_latency_ms": ("" if landmarks["onset_latency_ms"] is None
                                 else landmarks["onset_latency_ms"]),
            "recruited_fibres": int(block.get("recruited_fibres") or 0),
            "classes": " ".join(sorted((block.get("classes") or {}).keys())),
            "skipped_spikes": int(block.get("skipped_spikes") or 0),
            # Read through the same signature the dataset uses. A latency alone is one
            # of the two marks, and an episode that fired the programme without curling
            # is not an escape; the two files in one bundle must not disagree about it.
            "escaped": bool(escape_signature({"body": body})["escaped"]),
            "escape_latency_ms": ("" if body.get("escape_latency_ms") is None
                                   else float(body["escape_latency_ms"])),
            "curl_rad": float(body.get("curl_change_rad") or 0.0),
            "displacement_mm": float(body.get("displacement_mm") or 0.0),
            "calibrated": False,
        })
        curve = block.get("recruitment_curve")
        if curve:
            curves.append((name, [(int(n), float(a)) for n, a in curve]))

    _write_csv(directory / "protocol.csv", protocol_rows)
    _write_csv(directory / "channels.csv", channel_rows)
    _write_csv(directory / "recruitment.csv", recruitment_csv(curves))

    amplitudes = [row["ptp_uv"] for row in channel_rows]
    card = {
        "format": FORMAT,
        "episodes": len(kept),
        "episodes_without_channel": int(absent),
        "files": ["waveforms.npz", "protocol.csv", "channels.csv",
                  "recruitment.csv", "card.json"],
        "waveform_samples": int(bundle["signals"].shape[1]),
        "sampling_hz": round(1000.0 / float(dt_ms), 3),
        "calibrated": False,
        "exact_columns": ["recruited_fibres", "classes", "escaped",
                          "escape_latency_ms", "curl_rad", "displacement_mm"],
        "modelled_columns": ["ptp_uv", "n1_uv", "p1_uv", "peak_at_ms"],
        "why": ("recruited_fibres is exact because the twin built the volley; the "
                "microvolt scale is a declared point-source model, so amplitudes are "
                "comparable within this corpus and not to a recorded ECAP"),
        "compatible_with": ["waveform matrix corpora", "recruitment-curve corpora",
                            "stimulus-response tables"],
        "paired_with_behaviour": True,
        "ptp_range_uv": ([round(min(amplitudes), 6), round(max(amplitudes), 6)]
                         if amplitudes else None),
    }
    if card_extra:
        card.update(card_extra)
    (directory / "card.json").write_text(
        json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    return card


def _write_csv(path, rows):
    path = str(path);
    if not rows:
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("");
        return 0
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return len(rows)
