"""AI load-status classifier — trained once at server startup and reused
for every live inference. See ai_load_classifier.py (standalone version)
for the annotated, runnable walkthrough of the same model."""

import numpy as np
from sklearn.ensemble import RandomForestClassifier

RANDOM_STATE = 42
CLASSES = ["EMPTY", "UNDER_LOADED", "OPTIMAL", "OVERLOADED"]


def _generate_training_data(n_per_class=600, seed=RANDOM_STATE):
    rng = np.random.default_rng(seed)
    X, y = [], []

    def add(n, weight_range, fill_range, label, noise=0.03):
        w = rng.uniform(*weight_range, n) + rng.normal(0, noise, n)
        f = rng.uniform(*fill_range, n) + rng.normal(0, noise * 100, n)
        X.extend(np.column_stack([np.clip(w, 0, 1.4), np.clip(f, 0, 100)]))
        y.extend([label] * n)

    add(n_per_class, (0.00, 0.08), (0, 10), "EMPTY")
    add(n_per_class, (0.10, 0.55), (12, 65), "UNDER_LOADED")
    add(n_per_class, (0.55, 0.95), (65, 95), "OPTIMAL")
    add(n_per_class, (0.95, 1.35), (95, 130), "OVERLOADED")

    return np.array(X), np.array(y)


class LoadClassifier:
    def __init__(self):
        X, y = _generate_training_data()
        self.model = RandomForestClassifier(
            n_estimators=200, max_depth=6, random_state=RANDOM_STATE
        )
        self.model.fit(X, y)

    def classify(self, weight_kg, rated_capacity_kg, fill_percent):
        weight_ratio = weight_kg / rated_capacity_kg
        features = np.array([[weight_ratio, fill_percent]])
        label = self.model.predict(features)[0]
        confidence = float(self.model.predict_proba(features).max())
        return label, round(confidence, 3)


# module-level singleton — trained once when the Flask app imports this module
classifier = LoadClassifier()
