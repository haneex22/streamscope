"""Export the reproducible labelled sample with the same split as model.py."""

import csv

import numpy as np
from sklearn.model_selection import train_test_split

from model import sample

x, kind = sample()
train, rest = train_test_split(
    np.arange(len(x)), test_size=0.4, stratify=kind, random_state=42
)
val, test = train_test_split(rest, test_size=0.5, stratify=kind[rest], random_state=42)
split = np.full(len(x), "train")
split[val] = "val"
split[test] = "test"
with open("windows.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["mean_ms", "error_pct", "kind", "split"])
    writer.writerows((a, b, int(k), s) for (a, b), k, s in zip(x, kind, split))
