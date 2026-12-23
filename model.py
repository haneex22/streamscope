"""Reproducible window classifier. Only load models created locally."""

import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

MODEL = Path(".runtime/window.joblib")


def sample():
    rng = np.random.default_rng(42)
    n = 10000
    y = rng.choice(3, n, p=[0.8, 0.1, 0.1])
    latency = rng.uniform(45, 180, n) + rng.normal(0, 12, n)
    errors = rng.exponential(0.7, n)
    latency[y == 1] += rng.uniform(90, 400, (y == 1).sum())
    errors[y == 2] += rng.uniform(2, 14, (y == 2).sum())
    return np.column_stack((latency.clip(1), errors)), y


def train():
    x, kind = sample()
    train_ids, rest = train_test_split(
        np.arange(len(x)), test_size=0.4, stratify=kind, random_state=42
    )
    val, test = train_test_split(
        rest, test_size=0.5, stratify=kind[rest], random_state=42
    )
    y = kind > 0
    candidates = {
        "linear": LogisticRegression(max_iter=1000),
        "tree": DecisionTreeClassifier(
            max_depth=3, min_samples_leaf=15, random_state=42
        ),
    }
    scores = {}
    for name, m in candidates.items():
        m.fit(x[train_ids], y[train_ids])
        scores[name] = float(f1_score(y[val], m.predict(x[val])))
    best = max(scores, key=scores.get)
    model = candidates[best]
    pred = model.predict(x[test])
    metrics = {
        f.__name__: float(f(y[test], pred))
        for f in (precision_score, recall_score, f1_score, accuracy_score)
    }
    report = {
        "validation": scores,
        "winner": best,
        "test": metrics,
        "matrix": confusion_matrix(y[test], pred).tolist(),
        "mistakes": [
            int(((kind[test] == k) & (pred != y[test])).sum()) for k in range(3)
        ],
    }
    MODEL.parent.mkdir(exist_ok=True)
    joblib.dump(model, MODEL)
    return report


def load_model():
    if not MODEL.exists():
        train()
    return joblib.load(MODEL)


if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
