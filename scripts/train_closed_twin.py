# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=1.26", "scikit-learn>=1.5", "torch>=2.4"]
# ///
"""Train the observable-input models on the closed-loop twin corpus (audit R3.1).

What the models see: only what a clinician sees.  The applied current |I| and the
pulse width are known, and the amplifier records one channel after it stops
blanking.  The ECAP is read in the physiological post-blanking window
[onset + 0.30, onset + window_end) ms (default 12.0 ms = 234 samples at 20 kHz;
also validated on the short 3.0 ms window matching Slide 7) together with the
pre-stimulus RMS on [5.0, 24.5] ms.  The generator's evoked channel and the
recruited count are never inputs; they are targets or oracles.

Two tasks, each under leave-one-site-out (7 folds), leave-one-depth-out (4 folds,
holding out mirrored left/right pairs together), and leave-one-pose-out (3 folds):
  1. escape classification: current_rule (blind threshold on |I|), ptp_rule
     (threshold on the observed ECAP PTP), ecap_scalars (PTP, N1 latency and
     width, window AUC, pre-stimulus RMS), ecap_waveform_cnn (1D-CNN on the
     train-normalised ECAP window with BatchNorm/Dropout/early stopping, no current),
     time_shuffled_control (the same CNN on samples shuffled inside the window);
  2. regression of log1p(recruited_afferents), the normalised growth curve and
     the escape latency from the ECAP against |I| alone.

Run:

    uv run --quiet scripts/train_closed_twin.py --corpus R:/Aspa/.work/corpus-v3
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "training-v3.json"

# The audit's physiological post-blanking window: 11.7 ms at 20 kHz = 234 samples.
BLANKING_MS = 0.30
ECAP_WINDOW_MS = 12.0
SHORT_WINDOW_MS = 3.0
DT_MS = 0.05
PRE_WINDOW_MS = (5.0, 24.5)
ECE_BINS = 10
FIBRE_BANDS = ("small", "medium", "large")


def load(corpus, *, modes=("closed_full_sensorium",), graph_kind="registered"):
    """Rows and their recorded waveforms, restricted to the registered main grid."""
    corpus = Path(corpus)
    rows = [json.loads(line) for line in
            (corpus / "episodes.jsonl").read_text(encoding="utf-8").splitlines() if line]
    store = np.load(corpus / "waveforms.npz", allow_pickle=False)
    names = [str(v) for v in store["episode_id"]]
    index = {name: position for position, name in enumerate(names)}
    kept, waveforms = [], {"total": [], "evoked": []}
    for row in rows:
        if row["graph_kind"] != graph_kind or row["loop_mode"] not in modes:
            continue
        position = index.get(row["episode"])
        if position is None:
            continue
        kept.append(row)
        for name in waveforms:
            waveforms[name].append(np.asarray(store[name][position], dtype=np.float32))
    return kept, {name: np.asarray(values) for name, values in waveforms.items()}


def ecap_windows(rows, waveforms, *, window_end_ms=ECAP_WINDOW_MS):
    """Cut the recorded waveform to the ECAP window and the pre-stimulus window.

    Returns (window, pre_rms, length) where window covers [onset + BLANKING_MS,
    onset + window_end_ms) at DT_MS spacing and pre_rms has shape (rows,).
    """
    total = waveforms["total"]
    samples = total.shape[1]
    time_ms = np.arange(samples, dtype=float) * DT_MS
    # The window starts after the pulse and its recovery and ends window_end_ms after onset.
    offsets = np.arange(0.0, window_end_ms - BLANKING_MS, DT_MS)
    windows = np.zeros((len(rows), len(offsets)), dtype=np.float32)
    pre_rms = np.zeros(len(rows), dtype=np.float32)
    for index, row in enumerate(rows):
        onset = float(row["stimulus"]["onset_ms"])
        positions = np.rint((onset + BLANKING_MS + offsets) / DT_MS).astype(int)
        positions = positions[(positions >= 0) & (positions < samples)]
        if len(positions) < len(offsets):
            positions = np.pad(positions, (0, len(offsets) - len(positions)),
                               mode="edge")
        windows[index] = total[index, positions]
        pre = (time_ms >= PRE_WINDOW_MS[0]) & (time_ms <= PRE_WINDOW_MS[1])
        if pre.any() and row["stimulus"].get("pre_stim_rms_uv") is None:
            pre_rms[index] = float(np.sqrt(np.mean(total[index, pre] ** 2)))
        else:
            pre_rms[index] = float(row["stimulus"].get("pre_stim_rms_uv") or 0.0)
    return windows, pre_rms, len(offsets)


def window_scalars(windows, pre_rms, *, window_end_ms=ECAP_WINDOW_MS):
    """The five observable ECAP scalars of the audit, all read off the observed window."""
    duration_ms = max(float(window_end_ms) - BLANKING_MS, DT_MS)
    n1_ms = np.zeros(len(windows), dtype=float)
    n1_width_ms = np.zeros(len(windows), dtype=float)
    n1_uv = np.zeros(len(windows), dtype=float)
    auc_uv_ms = np.zeros(len(windows), dtype=float)
    ptp_uv = np.zeros(len(windows), dtype=float)
    for index, wave in enumerate(windows):
        wave = np.asarray(wave, dtype=float)
        ptp_uv[index] = float(np.ptp(wave)) if len(wave) else 0.0
        auc_uv_ms[index] = float(np.mean(np.abs(wave)) * duration_ms) if len(wave) else 0.0
        if not len(wave):
            continue
        low = int(np.argmin(wave))
        n1_ms[index] = BLANKING_MS + low * DT_MS
        n1_uv[index] = float(wave[low])
        # Half-height width of the contiguous N1 trough: walk out from the trough
        # while the absolute amplitude stays above half of the trough's amplitude.
        around = np.abs(wave) >= 0.5 * abs(n1_uv[index])
        start = low
        while start > 0 and around[start - 1]:
            start -= 1
        end = low
        while end < len(around) - 1 and around[end + 1]:
            end += 1
        n1_width_ms[index] = float((end - start + 1) * DT_MS)
    return np.column_stack([ptp_uv, n1_ms, n1_width_ms, auc_uv_ms, pre_rms])


def ece(prob, label, bins=ECE_BINS):
    """Expected calibration error over equal-width probability bins."""
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = 0.0
    for low, high in zip(edges[:-1], edges[1:], strict=True):
        inside = (prob >= low) & (prob < high if high < 1.0 else prob <= high)
        if not inside.any():
            continue
        total += inside.mean() * abs(prob[inside].mean() - label[inside].mean())
    return float(total)


def threshold_rule(score, label):
    """The best single threshold on a scalar, chosen on the training folds only."""
    order = np.unique(score)
    best, cut = -1.0, float(order[0])
    for value in order:
        guess = (score >= value).astype(int)
        agree = float((guess == label).mean())
        if agree > best:
            best, cut = agree, float(value)
    return cut


def metrics(prob, label, *, threshold=0.5, score=None):
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
    prob_arr = np.clip(np.asarray(prob, dtype=float), 0.0, 1.0)
    rank_score = prob_arr if score is None else np.asarray(score, dtype=float)
    guess = (prob_arr >= threshold).astype(int)
    out = {"n": int(len(label)), "positives": int(label.sum()),
           "accuracy": float((guess == label).mean()),
           "brier": float(brier_score_loss(label, prob_arr)),
           "ece": ece(prob_arr, label)}
    if len(np.unique(label)) > 1:
        out["auc"] = float(roc_auc_score(label, rank_score))
        out["pr_auc"] = float(average_precision_score(label, rank_score))
    return out


def regression(pred, truth):
    from sklearn.metrics import mean_absolute_error, r2_score
    return {"n": int(len(truth)), "mae": float(mean_absolute_error(truth, pred)),
            "r2": float(r2_score(truth, pred)) if len(truth) > 2 else float("nan")}


def _cnn(length):
    from torch import nn

    class Net(nn.Module):
        """A regularised 1D-CNN on the train-normalised ECAP window, no current input."""

        def __init__(self):
            super().__init__()
            self.body = nn.Sequential(
                nn.Conv1d(1, 16, 7, stride=2, padding=3),
                nn.BatchNorm1d(16),
                nn.ReLU(),
                nn.Conv1d(16, 32, 5, stride=2, padding=2),
                nn.BatchNorm1d(32),
                nn.ReLU(),
                nn.AdaptiveAvgPool1d(8),
                nn.Flatten(),
            )
            self.head = nn.Sequential(
                nn.Dropout(0.25),
                nn.Linear(32 * 8, 64),
                nn.ReLU(),
                nn.Dropout(0.25),
                nn.Linear(64, 1),
            )

        def forward(self, wave):
            return self.head(self.body(wave)).squeeze(1)

    return Net()


def train_cnn(waves, label=None, *, train_rows, epochs=120, seed=0, target="binary",
              patience=15):
    """Fit the regularised temporal net on train-normalised waveforms with early stopping."""
    import torch
    from sklearn.model_selection import StratifiedShuffleSplit
    from torch import nn

    torch.manual_seed(seed)
    train_idx = np.asarray(train_rows, dtype=int)
    # Fit z-score normalisation strictly on the training rows.
    train_waves = np.asarray(waves[train_idx], dtype=np.float32)
    mean = float(train_waves.mean())
    std = float(train_waves.std())
    scale = std if std > 1e-6 else 1.0
    norm_waves = (np.asarray(waves, dtype=np.float32) - mean) / scale

    x = torch.from_numpy(np.ascontiguousarray(norm_waves, dtype=np.float32)).unsqueeze(1)
    y_all = np.asarray(label, dtype=np.float32)
    y = torch.from_numpy(y_all)

    # Stratified 15% internal validation split for early stopping (strictly inside train).
    fit_idx, val_idx = train_idx, None
    if target == "binary" and len(train_idx) >= 20:
        y_tr = y_all[train_idx].astype(int)
        _, counts = np.unique(y_tr, return_counts=True)
        if len(counts) == 2 and counts.min() >= 3:
            splitter = StratifiedShuffleSplit(n_splits=1, test_size=0.15,
                                              random_state=100 + int(seed))
            sub_tr, sub_va = next(splitter.split(train_idx, y_tr))
            fit_idx = train_idx[sub_tr]
            val_idx = train_idx[sub_va]

    fit_t = torch.as_tensor(fit_idx, dtype=torch.long)
    val_t = None if val_idx is None else torch.as_tensor(val_idx, dtype=torch.long)

    net = _cnn(waves.shape[1])
    loss_fn = nn.BCEWithLogitsLoss() if target == "binary" else nn.SmoothL1Loss()
    optimiser = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=1e-3)

    best_state = copy.deepcopy(net.state_dict())
    best_val = float("inf")
    stale = 0
    for _ in range(epochs):
        net.train()
        optimiser.zero_grad()
        loss = loss_fn(net(x[fit_t]), y[fit_t])
        loss.backward()
        optimiser.step()
        if val_t is not None:
            net.eval()
            with torch.no_grad():
                val_loss = float(loss_fn(net(x[val_t]), y[val_t]).item())
            if val_loss < best_val - 1e-4:
                best_val = val_loss
                best_state = copy.deepcopy(net.state_dict())
                stale = 0
            else:
                stale += 1
                if stale >= patience:
                    break
    if val_t is not None:
        net.load_state_dict(best_state)
    net.eval()
    with torch.no_grad():
        out = net(x)
        if target == "binary":
            return torch.sigmoid(out).numpy()
        return out.numpy()


def _fit_scalar_models(train, test, scalars, label):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    out = {}
    pipe = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(max_iter=2000))
    pipe.fit(scalars[train], label[train])
    out["ecap_scalars"] = pipe.predict_proba(scalars[test])[:, 1]
    return out


def _combined_features(scalars, current):
    """The five ECAP scalars plus the applied current, both observable."""
    return np.column_stack([scalars, np.asarray(current, dtype=float).reshape(-1, 1)])


def _regress(features, target, train, test, *, kind="ridge"):
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if kind == "ridge":
        model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                              Ridge(alpha=1.0))
    else:
        model = HistGradientBoostingRegressor(max_iter=400, max_depth=5,
                                              learning_rate=0.05, random_state=0)
    model.fit(features[train], target[train])
    return model.predict(features[test])


def evaluate_fold(rows, windows, scalars, current, label, train, test, *, seeds,
                  epochs):
    fold_metrics = {}
    # 1. The blind current threshold (binary decision + continuous margin for ROC-AUC).
    cut_cur = threshold_rule(current[train], label[train])
    fold_metrics["current_rule"] = (current[test] >= cut_cur).astype(float)
    fold_metrics["current_rule_score"] = np.round(current[test] - cut_cur, 6).astype(float)
    fold_metrics["current_rule_cut_ua"] = cut_cur
    # 2. The observed PTP threshold (column 0 of the ECAP scalars).
    cut_ptp = threshold_rule(scalars[train, 0], label[train])
    fold_metrics["ptp_rule"] = (scalars[test, 0] >= cut_ptp).astype(float)
    fold_metrics["ptp_rule_score"] = (scalars[test, 0] - cut_ptp).astype(float)
    fold_metrics["ptp_rule_cut_uv"] = cut_ptp
    # 3. The ECAP scalar logistic decoder (no current).
    fold_metrics["ecap_scalars"] = _fit_scalar_models(train, test, scalars, label)[
        "ecap_scalars"]
    # 4. The ECAP waveform CNN (no current) and its time-shuffled control.
    rng = np.random.default_rng(20261214)
    shuffled = windows.copy()
    for row_index in range(len(shuffled)):
        shuffled[row_index] = shuffled[row_index][rng.permutation(shuffled.shape[1])]
    for name, block in (("ecap_waveform_cnn", windows),
                        ("time_shuffled_control", shuffled)):
        probs = []
        for seed in seeds:
            probs.append(train_cnn(block, label, train_rows=train, epochs=epochs,
                                   seed=seed)[test])
        fold_metrics[name] = np.mean(probs, axis=0)
    return fold_metrics


def run_split(rows, windows, scalars, current, label, targets_extra, split_name, split,
              *, seeds, epochs):
    folds, held = [], {}
    held_reg = {name: {"ecap": {"pred": [], "truth": []},
                       "current": {"pred": [], "truth": []},
                       "ecap_with_current": {"pred": [], "truth": []}}
                for name in targets_extra}
    for name in sorted(set(split.tolist())):
        test = np.flatnonzero(split == name)
        train = np.flatnonzero(split != name)
        if len(np.unique(label[train])) < 2 or not len(test):
            continue
        fold = {"held_out": name, "test_n": int(len(test)),
                "positives": int(label[test].sum())}
        predictions = evaluate_fold(rows, windows, scalars, current, label, train,
                                    test, seeds=seeds, epochs=epochs)
        for method in ("current_rule", "ptp_rule", "ecap_scalars",
                       "ecap_waveform_cnn", "time_shuffled_control"):
            prob = predictions[method]
            score = predictions.get(f"{method}_score")
            fold[method] = metrics(prob, label[test], score=score)
            held.setdefault(method, {"prob": [], "score": [], "label": [], "row": []})
            held[method]["prob"].append(prob)
            held[method]["score"].append(prob if score is None else score)
            held[method]["label"].append(label[test])
            held[method]["row"].append(test)
        fold["current_rule"]["cut_ua"] = float(predictions["current_rule_cut_ua"])
        fold["ptp_rule"]["cut_uv"] = float(predictions["ptp_rule_cut_uv"])
        # Regression: the recruited count and the escape latency from the ECAP
        # against the same from |I| alone.
        features_current = current.reshape(-1, 1)
        features_ecap = scalars
        fold["regressions"] = {}
        for target_name, target in targets_extra.items():
            valid = np.isfinite(target)
            train_rows = np.intersect1d(train, np.flatnonzero(valid))
            test_rows = np.intersect1d(test, np.flatnonzero(valid))
            if len(train_rows) < 5 or len(test_rows) < 2:
                fold["regressions"][target_name] = {"n": int(len(test_rows)),
                                                    "ecap": None, "current": None,
                                                    "ecap_with_current": None}
                continue
            pred_ecap = _regress(features_ecap, target, train_rows, test_rows)
            pred_current = _regress(features_current, target, train_rows, test_rows)
            # Both the ECAP waveform and the applied current are observable at the
            # bedside; a non-linear decoder over both is reported as the upper bound.
            pred_both = _regress(_combined_features(features_ecap, current), target,
                                 train_rows, test_rows, kind="boost")
            fold["regressions"][target_name] = {
                "n": int(len(test_rows)),
                "ecap": regression(pred_ecap, target[test_rows]),
                "current": regression(pred_current, target[test_rows]),
                "ecap_with_current": regression(pred_both, target[test_rows])}
            for kind, pred in (("ecap", pred_ecap), ("current", pred_current),
                               ("ecap_with_current", pred_both)):
                held_reg[target_name][kind]["pred"].append(pred)
                held_reg[target_name][kind]["truth"].append(target[test_rows])
                held_reg[target_name][kind].setdefault("row", []).append(test_rows)
        folds.append(fold)
        print(f"{split_name} {name}: n={fold['test_n']} "
              f"current_rule {fold['current_rule']['accuracy']:.3f} "
              f"ptp_rule {fold['ptp_rule']['accuracy']:.3f} "
              f"ecap_scalars {fold['ecap_scalars']['accuracy']:.3f} "
              f"ecap_waveform_cnn {fold['ecap_waveform_cnn']['accuracy']:.3f} "
              f"shuffled {fold['time_shuffled_control']['accuracy']:.3f}", flush=True)
    pooled = {}
    oof = {}
    for method, values in held.items():
        ordered_prob = np.concatenate(values["prob"])
        ordered_score = np.concatenate(values["score"])
        ordered_label = np.concatenate(values["label"])
        ordered_row = np.concatenate(values["row"])
        pooled[method] = metrics(ordered_prob, ordered_label, score=ordered_score)
        # Out-of-fold predictions keyed back to the row order of the corpus.
        order = np.argsort(ordered_row)
        oof[method] = {"row": ordered_row[order].tolist(),
                       "prob": ordered_prob[order].round(6).tolist(),
                       "score": ordered_score[order].round(6).tolist(),
                       "label": ordered_label[order].tolist()}
    oof_reg = {}
    for target_name, entry in held_reg.items():
        oof_reg[target_name] = {}
        for kind in ("ecap", "current", "ecap_with_current"):
            if entry[kind]["truth"]:
                ordered_pred = np.concatenate(entry[kind]["pred"])
                ordered_truth = np.concatenate(entry[kind]["truth"])
                rows = entry[kind].get("row", [])
                ordered_row = np.concatenate(rows) if rows else np.arange(len(ordered_pred))
                order = np.argsort(ordered_row)
                oof_reg[target_name][kind] = {"row": ordered_row[order].tolist(),
                                              "pred": ordered_pred[order].round(6).tolist(),
                                              "truth": ordered_truth[order].round(6).tolist()}
            else:
                oof_reg[target_name][kind] = {"row": [], "pred": [], "truth": []}
    if held:
        share = float(np.mean(np.concatenate(held["current_rule"]["label"])))
        pooled["note"] = (
            "accuracy, AUC, Brier and ECE are computed on the concatenation of the "
            "held-out folds; ROC-AUC and PR-AUC use continuous margins (score - cut) "
            "for threshold rules; the always-escape baseline of the pooled test set is "
            f"{max(share, 1.0 - share):.3f}")
        pooled["regressions"] = {}
        for target_name, entry in held_reg.items():
            block = {}
            for kind in ("ecap", "current", "ecap_with_current"):
                if entry[kind]["truth"]:
                    block[kind] = regression(np.concatenate(entry[kind]["pred"]),
                                             np.concatenate(entry[kind]["truth"]))
                else:
                    block[kind] = {"n": 0, "mae": float("nan"), "r2": float("nan")}
            pooled["regressions"][target_name] = block
    return {"folds": folds, "pooled": pooled, "oof": oof, "oof_reg": oof_reg}


def _site_depth_group(site_name: str) -> str:
    """Group mirrored left/right abdomen pairs so mirror waveforms are held out together."""
    return site_name.removesuffix("_left").removesuffix("_right")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default=r"R:/Aspa/.work/corpus-v3")
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--epochs", type=int, default=120)
    parser.add_argument("--seeds", default="0,1,2")
    parser.add_argument("--window-end", type=float, default=ECAP_WINDOW_MS)
    args = parser.parse_args(argv)

    rows, raw = load(args.corpus)
    if not rows:
        raise SystemExit(f"no closed full-sensorium episodes under {args.corpus}")
    windows, pre_rms, length = ecap_windows(rows, raw, window_end_ms=args.window_end)
    scalars = window_scalars(windows, pre_rms, window_end_ms=args.window_end)
    current = np.abs([float(row["stimulus"]["applied_current_na"]) for row in rows]) / 1000.0
    label = np.asarray([1 if row["escaped"] else 0 for row in rows], dtype=np.int64)
    recruited = np.asarray([float(row["stimulus"]["recruited_afferents"]) for row in rows])
    top = max(float(recruited.max()), 1.0)
    latency = np.asarray([float(row["body"].get("escape_latency_ms") or np.nan)
                          for row in rows])
    targets_extra = {
        "log1p_recruited": np.log1p(recruited),
        "normalised_recruited": recruited / top,
        "escape_latency_ms": latency,
    }
    seeds = [int(v) for v in args.seeds.split(",") if v.strip()]
    sites = np.asarray([row["site_name"] for row in rows])
    depths = np.asarray([_site_depth_group(row["site_name"]) for row in rows])
    behaviours = np.asarray([row["behaviour"] for row in rows])

    # Column names: the observable scalars of the audit, no current and no spike count.
    scalar_names = ["ecap_ptp_uv", "n1_latency_ms", "n1_width_ms",
                    "window_auc_uv_ms", "pre_stim_rms_uv"]
    site_folds = run_split(rows, windows, scalars, current, label, targets_extra,
                           "site", sites, seeds=seeds, epochs=args.epochs)
    depth_folds = run_split(rows, windows, scalars, current, label, targets_extra,
                            "depth", depths, seeds=seeds, epochs=args.epochs)
    pose_folds = run_split(rows, windows, scalars, current, label, targets_extra,
                           "pose", behaviours, seeds=seeds, epochs=args.epochs)

    # Short-window control [0.30, 3.0) ms matching Slide 7 to exclude late tail overlap.
    short_windows, short_pre_rms, short_length = ecap_windows(
        rows, raw, window_end_ms=SHORT_WINDOW_MS)
    short_scalars = window_scalars(short_windows, short_pre_rms,
                                   window_end_ms=SHORT_WINDOW_MS)
    short_site_folds = run_split(rows, short_windows, short_scalars, current, label,
                                 targets_extra, "short3ms_site", sites,
                                 seeds=seeds, epochs=args.epochs)
    short_depth_folds = run_split(rows, short_windows, short_scalars, current, label,
                                  targets_extra, "short3ms_depth", depths,
                                  seeds=seeds, epochs=args.epochs)
    short_pose_folds = run_split(rows, short_windows, short_scalars, current, label,
                                 targets_extra, "short3ms_pose", behaviours,
                                 seeds=seeds, epochs=args.epochs)

    report = {
        "format": "malecns-twin-observable-model-v3",
        "corpus": str(args.corpus),
        "episodes": len(rows),
        "sites": sorted(set(sites.tolist())),
        "depths": sorted(set(depths.tolist())),
        "seeds": seeds,
        "epochs": args.epochs,
        "ecap_window_ms": [BLANKING_MS, float(args.window_end)],
        "ecap_samples": int(length),
        "short_window_ms": [BLANKING_MS, SHORT_WINDOW_MS],
        "short_window_samples": int(short_length),
        "pre_stim_window_ms": list(PRE_WINDOW_MS),
        "scalar_inputs": scalar_names,
        "note": ("waveforms are the recorded channel in [onset+0.30, onset+window_end) ms; "
                 "the ECAP decoders never see the current; the evoked channel and "
                 "recruited counts are generator labels, not inputs; 1D-CNN uses "
                 "train-fold z-score normalisation, BatchNorm, Dropout(0.25), AdamW, "
                 "and stratified 15% internal validation early stopping; depth_folds "
                 "holds out mirrored left/right pairs together; short_window_3ms "
                 "re-evaluates all splits on [0.30, 3.0) ms matching Slide 7"),
        "site_folds": site_folds,
        "depth_folds": depth_folds,
        "pose_folds": pose_folds,
        "short_window_3ms": {
            "site_folds": short_site_folds,
            "depth_folds": short_depth_folds,
            "pose_folds": short_pose_folds,
        },
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    print(json.dumps({"out": args.out, "samples": int(length),
                      "short_samples": int(short_length)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
