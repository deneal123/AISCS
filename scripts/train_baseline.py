
"""Train a simple, honest baseline on the twin episode corpus.

The point is not a strong model: it is to show that the generation pipeline
produces episodes whose label can be recovered from pre-behavioural features,
and to measure how that recovery degrades when the stimulation site is new.

The sidecar environment ships neither numpy nor scikit-learn, so the script is
reproduced with them supplied on the command line. The run writes
scripts/training-results.json, which build_assets.py reads:

    uv run --with numpy --with scikit-learn python scripts/train_baseline.py
"""
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

EPISODES = Path(r"R:\Aspa\.work\connectome-routing-20261028\twin-dataset\episodes.jsonl")
OUT = Path(r"R:\Aspa\materials\presentation\scripts\training-results.json")

rows = [json.loads(line) for line in EPISODES.read_text("utf-8").splitlines() if line.strip()]

def feats(r):
    net = r["network"]
    return [
        abs(r["current_na"]) / 1000.0,
        r["dataset"]["recruited_afferents"],
        net["spike_count"],
        net["peak_activity"],
        net["active_ticks"],
    ]

X = np.asarray([feats(r) for r in rows], dtype=float)
X[:, 1:] = np.log1p(X[:, 1:])
y = np.asarray([1 if "escape" in r["labels"] else 0 for r in rows])
site = np.asarray([r["site_name"] for r in rows])
current = np.asarray([r["current_na"] for r in rows])
seed = np.asarray([r["seed"] for r in rows])

def model():
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, C=1.0))

def scores(y_true, y_pred, prob):
    out = {"n": int(len(y_true)), "accuracy": float(accuracy_score(y_true, y_pred)),
           "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
           "f1": float(f1_score(y_true, y_pred, zero_division=0))}
    if len(set(y_true)) > 1:
        out["auc"] = float(roc_auc_score(y_true, prob))
    return out

# A. stratified random split, repeated
rand = []
for rs in range(5):
    Xtr, Xtmp, ytr, ytmp = train_test_split(X, y, test_size=0.30, random_state=rs, stratify=y)
    Xv, Xte, yv, yte = train_test_split(Xtmp, ytmp, test_size=0.50, random_state=rs, stratify=ytmp)
    m = model().fit(Xtr, ytr)
    rand.append({"repeat": rs, "train": int(len(ytr)), "valid": int(len(yv)), "test": int(len(yte)),
                 "valid_scores": scores(yv, m.predict(Xv), m.predict_proba(Xv)[:, 1]),
                 "test_scores": scores(yte, m.predict(Xte), m.predict_proba(Xte)[:, 1])})

# B. leave-one-site-out
loso = []
for s in sorted(set(site)):
    te = site == s
    m = model().fit(X[~te], y[~te])
    loso.append({"site": str(s), **scores(y[te], m.predict(X[te]), m.predict_proba(X[te])[:, 1])})

# C. leave-one-current-out
loco = []
for c in sorted(set(current)):
    te = current == c
    m = model().fit(X[~te], y[~te])
    loso_scores = scores(y[te], m.predict(X[te]), m.predict_proba(X[te])[:, 1])
    loco.append({"current_na": float(c), **loso_scores})

# D. threshold rule on recruited afferents, same leave-one-site-out protocol
def threshold_rule(train_mask, test_mask):
    best, best_acc = None, -1.0
    for thr in np.unique(X[train_mask, 1]):
        pred = (X[train_mask, 1] >= thr).astype(int)
        acc = accuracy_score(y[train_mask], pred)
        if acc > best_acc + 1e-12:
            best, best_acc = float(thr), acc
    pred = (X[test_mask, 1] >= best).astype(int)
    return best, float(best_acc), scores(y[test_mask], pred, pred.astype(float)), pred

rule = []
for s in sorted(set(site)):
    te = site == s
    thr, train_acc, test_scores, pred = threshold_rule(~te, te)
    rule.append({"site": str(s), "threshold_log": thr, "threshold": float(np.expm1(thr)),
                 "train_accuracy": train_acc, **test_scores})

summary = {
    "corpus": {"episodes": int(len(rows)), "escapes": int(y.sum()), "no_escape": int((1 - y).sum()),
               "sites": int(len(set(site))), "currents": int(len(set(current))),
               "seeds": int(len(set(seed)))},
    "features": ["|ток|, мкА", "log1p(возбуждённых сенсорных клеток)", "log1p(спайков)",
                 "log1p(пиковой активности)", "log1p(активных тиков)"],
    "label_rule": "побег = изгиб брюшка <= -0.05 рад и зафиксирована латентность",
    "random_split": rand,
    "loso_model": loso,
    "loso_rule": rule,
    "loco_model": loco,
}

def agg(key_list, field):
    vals = [d[field] for d in key_list if field in d]
    if not vals:
        return None
    sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
    return {"mean": float(np.mean(vals)), "sd": sd,
            "min": float(np.min(vals)), "max": float(np.max(vals))}

summary["aggregates"] = {
    "random_test_accuracy": agg([r["test_scores"] for r in rand], "accuracy"),
    "random_test_auc": agg([r["test_scores"] for r in rand], "auc"),
    "loso_model_accuracy": agg(loso, "accuracy"),
    "loso_model_auc": agg(loso, "auc"),
    "loso_rule_accuracy": agg(rule, "accuracy"),
}

# pooled LOSO predictions for a confusion matrix
pred_model, pred_rule, true_all = [], [], []
for s in sorted(set(site)):
    te = site == s
    m = model().fit(X[~te], y[~te])
    pred_model.extend(m.predict(X[te]).tolist())
    thr, _, _, pr = threshold_rule(~te, te)
    pred_rule.extend(pr.tolist())
    true_all.extend(y[te].tolist())

def confusion(pred):
    tp = int(sum(1 for t, p in zip(true_all, pred, strict=True) if t == 1 and p == 1))
    fn = int(sum(1 for t, p in zip(true_all, pred, strict=True) if t == 1 and p == 0))
    fp = int(sum(1 for t, p in zip(true_all, pred, strict=True) if t == 0 and p == 1))
    tn = int(sum(1 for t, p in zip(true_all, pred, strict=True) if t == 0 and p == 0))
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "accuracy": (tp + tn) / max(len(true_all), 1),
            "sensitivity": tp / max(tp + fn, 1), "specificity": tn / max(tn + fp, 1)}

summary["pooled_loso"] = {"model": confusion(pred_model), "rule": confusion(pred_rule)}

# coefficients of the model trained on everything, for the slide's explanation
m = model().fit(X, y)
coef = m[-1].coef_[0].tolist()
summary["full_fit"] = {"coefficients": [float(c) for c in coef],
                       "intercept": float(m[-1].intercept_[0]),
                       "train_accuracy": float(m.score(X, y))}

# E. learning curve: fixed stratified test set, growing stratified training set
#    Shows whether the corpus is learnable from few examples and where it saturates.
curve = []
rest_idx = np.arange(len(y))
for rs in range(5):
    tr_idx, te_idx = train_test_split(rest_idx, test_size=0.20, random_state=100 + rs, stratify=y)
    for size in (16, 24, 32, 48, 64, 88):
        sub, _ = train_test_split(tr_idx, train_size=size, random_state=200 + rs,
                                  stratify=y[tr_idx])
        m = model().fit(X[sub], y[sub])
        curve.append({"repeat": rs, "size": int(size),
                      "test_accuracy": float(accuracy_score(y[te_idx], m.predict(X[te_idx]))),
                      "train_accuracy": float(accuracy_score(y[sub], m.predict(X[sub])))})
sizes = sorted({c["size"] for c in curve})
summary["learning_curve"] = [
    {"size": s,
     "test_accuracy": float(np.mean([c["test_accuracy"] for c in curve if c["size"] == s])),
     "test_sd": float(np.std([c["test_accuracy"] for c in curve if c["size"] == s], ddof=1)),
     "train_accuracy": float(np.mean([c["train_accuracy"] for c in curve if c["size"] == s]))}
    for s in sizes
]
summary["learning_curve_test_n"] = int(len(te_idx))


OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary["aggregates"], ensure_ascii=False, indent=1))
print(json.dumps(summary["pooled_loso"], ensure_ascii=False))
print([round(d["accuracy"], 4) for d in loso])
print([round(d["accuracy"], 4) for d in rule])
print("corpus", summary["corpus"])
