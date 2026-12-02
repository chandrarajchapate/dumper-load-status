"""
PRJ_292 — Real-Time Dumper Load Status Visibility
AI Load-Status Classification Model
----------------------------------------------------
Trains a RandomForest classifier that turns raw dumper sensor readings
(weight sensor + volumetric/camera fill estimate) into one of four
operational load states a shovel operator needs to act on:

    EMPTY        - dumper ready to receive a load
    UNDER_LOADED - loaded but below efficient operating capacity
    OPTIMAL      - loaded within the efficient/safe operating band
    OVERLOADED   - loaded beyond rated capacity (safety risk)

In production these features would stream from IoT load cells and a
vision/LiDAR fill-estimation model on each dumper, publish to a cloud
ingestion endpoint (e.g. AWS IoT Core), and this classifier would run
as a small inference service (e.g. on SageMaker or at the edge).

Run:  python3 ai_load_classifier.py
"""

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score

RANDOM_STATE = 42
CLASSES = ["EMPTY", "UNDER_LOADED", "OPTIMAL", "OVERLOADED"]

# ---------------------------------------------------------------------------
# 1. Synthetic training data generation
# ---------------------------------------------------------------------------
# Two features per reading:
#   weight_ratio  = measured_weight_kg / rated_capacity_kg   (load-cell sensor)
#   fill_percent  = camera/LiDAR volumetric fill estimate, 0-100
#
# Real deployments would replace this generator with historical logged
# sensor + operator-confirmed-label data.

def generate_training_data(n_per_class=600, seed=RANDOM_STATE):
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


# ---------------------------------------------------------------------------
# 2. Train + evaluate
# ---------------------------------------------------------------------------

def train_model():
    X, y = generate_training_data()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE, stratify=y
    )

    model = RandomForestClassifier(
        n_estimators=200, max_depth=6, random_state=RANDOM_STATE
    )
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    print(f"Test accuracy: {accuracy_score(y_test, preds):.4f}\n")
    print(classification_report(y_test, preds))
    return model


# ---------------------------------------------------------------------------
# 3. Inference helper — this is what the cloud/edge service would call
# ---------------------------------------------------------------------------

def classify_load(model, weight_kg, rated_capacity_kg, fill_percent):
    """Classify a single live sensor reading and return label + confidence."""
    weight_ratio = weight_kg / rated_capacity_kg
    features = np.array([[weight_ratio, fill_percent]])
    label = model.predict(features)[0]
    confidence = model.predict_proba(features).max()
    return label, round(float(confidence), 3)


if __name__ == "__main__":
    model = train_model()

    print("\nSample live inferences (dumper rated capacity = 60,000 kg):")
    samples = [
        (0, 0),        # freshly tipped, empty
        (18000, 22),   # partially loaded
        (49000, 82),   # good working load
        (66000, 108),  # over rated capacity
    ]
    for weight_kg, fill_pct in samples:
        label, conf = classify_load(model, weight_kg, 60000, fill_pct)
        print(
            f"  weight={weight_kg:>6} kg  fill={fill_pct:>3}%  "
            f"-> {label:<13} (confidence {conf})"
        )
