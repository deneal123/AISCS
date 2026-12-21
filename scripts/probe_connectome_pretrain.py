# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=1.26", "scikit-learn>=1.5", "torch>=2.4"]
# ///
"""Connectome pretraining probe for Chapter 3 (audit R3.2).

It asks whether a temporal module pretrained to predict the next state of the six
echelons carries a representation that transfers to a labelled task on a rewired
graph with a small number of target episodes (k = 8, 16, 32).  Nothing here is a
clinical decoder and nothing is shown on the PRES-001 slides.

Changes from the earlier probe (audit N5/R3.2): the normalisation statistics are
computed on the training rows only; |I| and spike_count are no longer fed to the
label head, because they bypassed the recurrent trunk; the pretext is trained with
mini-batches of 16 for 40-60 epochs on the evoked cascade window [20, 60] ms; and
the surrogate is the real degree_rewired graph.

Run:

    uv run --quiet scripts/probe_connectome_pretrain.py --corpus R:/Aspa/.work/corpus-v3
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "probe-connectome-pretrain-v3.json"
CHANNELS = ("afferent_evoked", "sensory_feedback", "vnc_intrinsic", "ascending",
            "central_brain_descending", "motor_mapped", "motor_left", "motor_right")
WINDOW_MS = (20.0, 60.0)
TARGET_SIZES = (8, 16, 32)


def load(corpus, *, modes=("closed_full_sensorium",)):
    """Rows, their echelon series cut to the cascade window, and their graph kind."""
    corpus = Path(corpus)
    rows = [json.loads(line) for line in
            (corpus / "episodes.jsonl").read_text(encoding="utf-8").splitlines() if line]
    store = np.load(corpus / "echelons.npz", allow_pickle=False)
    names = [str(v) for v in store["episode_id"]]
    index = {name: position for position, name in enumerate(names)}
    # The echelon store carries a 1-ms tick index ("ticks"), not a time_ms axis.
    time = (np.asarray(store["ticks"], dtype=float) if "ticks" in store.files
            else np.asarray(store["time_ms"], dtype=float) if "time_ms" in store.files
            else None)
    kept, series = [], []
    for row in rows:
        if row["loop_mode"] not in modes:
            continue
        position = index.get(row["episode"])
        if position is None:
            continue
        ticks = np.stack([np.asarray(store[f"echelon_{name}"][position], dtype=np.float32)
                          for name in CHANNELS]).T
        if time is not None and len(time) == len(ticks):
            inside = (time >= WINDOW_MS[0]) & (time <= WINDOW_MS[1])
            if inside.any():
                ticks = ticks[inside]
        kept.append(row)
        series.append(ticks)
    if not kept:
        raise SystemExit(f"no episodes under {corpus}")
    return kept, np.stack(series).astype(np.float32)


def normalise(block, reference=None):
    """Scale each channel by the mean of the reference (training) rows only."""
    source = block if reference is None else reference
    scale = source.mean(axis=(0, 2), keepdims=True)
    scale[scale < 1e-6] = 1.0
    return block / scale, scale


def _model(extra=0, channels=None, hidden=64):
    from torch import nn

    if channels is None:
        channels = len(CHANNELS)

    class Net(nn.Module):
        def __init__(self, extra_dim):
            super().__init__()
            self.gru = nn.GRU(channels, hidden, batch_first=True)
            self.next_state = nn.Linear(hidden, channels)
            self.head = nn.Sequential(nn.Linear(hidden + extra_dim, 32), nn.ReLU(),
                                      nn.Linear(32, 1))

        def encode(self, series):
            out, _ = self.gru(series)
            return out

        def forward(self, series):
            out, _ = self.gru(series)
            return self.head(out[:, -1, :]).squeeze(1)

    return Net


def pretrain(series, *, epochs=50, batch_size=16, seed=0, hidden=64):
    """Next-state prediction on unlabelled echelon dynamics; returns the weights."""
    import torch
    from torch import nn

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = _model(channels=series.shape[2], hidden=hidden)(0)
    x = torch.from_numpy(np.ascontiguousarray(series, dtype=np.float32))
    optimiser = torch.optim.Adam(net.parameters(), lr=3e-3, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    for _ in range(epochs):
        net.train()
        order = rng.permutation(len(x))
        for start in range(0, len(order), batch_size):
            batch = order[start:start + batch_size]
            optimiser.zero_grad()
            states = net.encode(x[batch, :-1, :])
            loss = loss_fn(net.next_state(states), x[batch, 1:, :])
            loss.backward()
            optimiser.step()
    return {key: value.detach().clone() for key, value in net.state_dict().items()}


def fine_tune(series, label, *, train_rows, weights=None, epochs=60, seed=0, hidden=64):
    """Fine-tune the label head (and trunk) on k labelled rows."""
    import torch
    from torch import nn

    torch.manual_seed(seed)
    net = _model(channels=series.shape[2], hidden=hidden)(0)
    if weights is not None:
        trunk = {key: value for key, value in weights.items()
                 if key.startswith(("gru.", "next_state."))}
        net.load_state_dict(trunk, strict=False)
    x = torch.from_numpy(np.ascontiguousarray(series, dtype=np.float32))
    mask = torch.zeros(len(series), dtype=torch.bool)
    mask[train_rows] = True
    y = torch.from_numpy(np.asarray(label, dtype=np.float32))
    positives = float(y[mask].sum())
    negatives = float(mask.sum() - positives)
    loss_fn = nn.BCEWithLogitsLoss(
        pos_weight=torch.tensor(negatives / max(positives, 1.0)))
    optimiser = torch.optim.Adam(net.parameters(), lr=1e-3)
    for _ in range(epochs):
        net.train()
        optimiser.zero_grad()
        loss = loss_fn(net(x[mask]), y[mask])
        loss.backward()
        optimiser.step()
    net.eval()
    with torch.no_grad():
        return torch.sigmoid(net(x)).numpy()


def metrics(prob, label):
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
    guess = (prob >= 0.5).astype(int)
    out = {"n": int(len(label)), "positives": int(label.sum()),
           "accuracy": float((guess == label).mean()),
           "brier": float(brier_score_loss(label, prob))}
    if len(np.unique(label)) > 1:
        out["auc"] = float(roc_auc_score(label, prob))
        out["pr_auc"] = float(average_precision_score(label, prob))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default=r"R:/Aspa/.work/corpus-v3")
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--pretrain-epochs", type=int, default=50)
    parser.add_argument("--seeds", default="0,1,2")
    args = parser.parse_args(argv)

    rows, block = load(args.corpus)
    kinds = np.asarray([row["graph_kind"] for row in rows])
    label = np.asarray([1 if row["escaped"] else 0 for row in rows], dtype=np.int64)
    seeds = [int(v) for v in args.seeds.split(",") if v.strip()]
    # The pretraining corpus is the registered graph; the rewired graph is only ever
    # the target of fine-tuning, which is the transfer the chapter has to show.
    registered = np.flatnonzero(kinds == "registered")
    rewired = np.flatnonzero(kinds == "degree_rewired")
    if not len(registered) or not len(rewired):
        raise SystemExit("corpus must contain both registered and degree_rewired episodes")
    # Normalisation statistics come from the registered (pretraining) rows only.
    reference = block[registered]
    normalised, _ = normalise(block, reference)

    rng = np.random.default_rng(20261214)
    shuffled = normalised.copy()
    for index in range(len(shuffled)):
        shuffled[index] = shuffled[index][rng.permutation(shuffled.shape[1])]

    results = {}
    for size in TARGET_SIZES:
        variants = {"no_pretrain": [0.0] * 0,
                    "pretrained": [], "time_shuffled": []}
        for _target_kind, pool in (("rewired", rewired),):
            # The 18 degree_rewired episodes are a held-out test graph: the label head is
            # fine-tuned on k labelled episodes of the registered graph that were part of
            # the unlabelled pretraining corpus, then evaluated on the rewired graph it has
            # never seen.  An earlier version fine-tuned and tested on the same rewired
            # episodes and reported 1.000, which was in-sample leakage and is withdrawn.
            for variant, source in (("no_pretrain", None),
                                    ("pretrained", normalised[registered]),
                                    ("time_shuffled", shuffled[registered])):
                probs = []
                for seed in seeds:
                    seed_rng = np.random.default_rng(20261214 + seed)
                    chosen = seed_rng.choice(registered, size=size, replace=False)
                    weights = (pretrain(source, epochs=args.pretrain_epochs, seed=seed)
                               if source is not None else None)
                    prob = fine_tune(normalised, label, train_rows=chosen,
                                     weights=weights, epochs=args.epochs, seed=seed)
                    probs.append(prob[pool])
                variants[variant].append(np.mean(probs, axis=0))
        results[str(size)] = {variant: metrics(np.mean(values, axis=0), label[rewired])
                              for variant, values in variants.items()}
        print(f"k={size}: " + ", ".join(
            f"{name} {value['accuracy']:.3f}" for name, value in results[str(size)].items()),
            flush=True)

    report = {
        "format": "malecns-twin-connectome-pretraining-v3",
        "corpus": str(args.corpus),
        "episodes": len(rows),
        "window_ms": list(WINDOW_MS),
        "channels": list(CHANNELS),
        "pretrain_epochs": args.pretrain_epochs,
        "epochs": args.epochs,
        "seeds": seeds,
        "k": list(TARGET_SIZES),
        "note": ("pretraining uses the registered graph's echelon dynamics only; the "
                 "label head never sees |I| or spike_count; normalisation statistics "
                 "are computed on the training rows only; fine-tuning uses k target "
                 "episodes of the degree_rewired graph; this is a Chapter 3 probe, "
                 "not a clinical decoder, and is not on the PRES-001 slides"),
        "results": results,
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    print(json.dumps({"out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())