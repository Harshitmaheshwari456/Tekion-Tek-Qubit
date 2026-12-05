"""
Delay risk ("ETD") model.

We don't have real RO history yet, so we generate a synthetic dataset from a
hand-written shop model and train sklearn on it. Shop rules run first and give
the human-readable reasons; the ML part just refines the probability/slip.
"""
import pickle
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor

FEATURES = [
    "labor_hours_remaining",
    "minutes_to_promise",
    "bay_utilization",
    "tech_availability",
    "parts_hold",
    "parts_eta_minutes",
    "pending_approval",
    "approval_wait_minutes",
    "hour_of_day",
    "stage_index",
]

MAX_SLIP_MINUTES = 240


@dataclass
class RoFeatures:
    labor_hours_remaining: float
    minutes_to_promise: float
    bay_utilization: float      # 0..1
    tech_availability: float    # 0..1
    parts_hold: int
    parts_eta_minutes: float
    pending_approval: int
    approval_wait_minutes: float
    hour_of_day: float
    stage_index: int

    def vector(self):
        return [getattr(self, f) for f in FEATURES]


def make_dataset(n=6000, seed=7):
    """Fake service-lane physics + noise. Returns X, y_will_slip, y_slip_minutes."""
    rng = np.random.default_rng(seed)
    X = np.zeros((n, len(FEATURES)))
    slip = np.zeros(n)

    for i in range(n):
        labor_rem = rng.uniform(0.2, 6.0)
        mins_to_promise = rng.uniform(30, 540)
        bay_util = rng.uniform(0.3, 1.0)
        tech_avail = rng.uniform(0.0, 1.0)
        parts_hold = int(rng.random() < 0.25)
        parts_eta = rng.uniform(20, 360) if parts_hold else 0.0
        pending = int(rng.random() < 0.3)
        approval_wait = rng.uniform(5, 180) if pending else 0.0
        hour = rng.uniform(7, 18)
        stage_idx = rng.integers(0, 6)

        # work goes slower when the shop is full and nobody is free
        speed = 0.55 + 0.45 * tech_avail - 0.35 * max(0, bay_util - 0.75) * 4
        speed = max(0.25, speed)
        work_minutes = labor_rem * 60 / speed
        queue_minutes = 45 * max(0, bay_util - 0.8) * 5 * (1 - tech_avail)
        parts_minutes = parts_eta * 1.1 if parts_hold else 0
        approval_minutes = approval_wait * 0.6 if pending else 0
        late_day = 25 if hour > 15.5 else 0

        projected = work_minutes + queue_minutes + parts_minutes + approval_minutes + late_day
        s = projected - mins_to_promise + rng.normal(0, 18)

        X[i] = [labor_rem, mins_to_promise, bay_util, tech_avail, parts_hold, parts_eta,
                pending, approval_wait, hour, stage_idx]
        slip[i] = s

    return X, (slip > 10).astype(int), np.clip(slip, 0, None)


class EtdModel:
    CACHE = Path(__file__).parent / "data" / "etd_model.pkl"

    def __init__(self):
        # training takes ~10s, so cache it after the first run
        if self.CACHE.exists():
            with open(self.CACHE, "rb") as fh:
                self.__dict__.update(pickle.load(fh))
            return

        X, y_cls, y_reg = make_dataset()
        self.clf = GradientBoostingClassifier(n_estimators=100, max_depth=3, random_state=1)
        self.reg = GradientBoostingRegressor(n_estimators=100, max_depth=3, random_state=1)
        self.clf.fit(X, y_cls)
        self.reg.fit(X, y_reg)

        Xv, yv_cls, yv_reg = make_dataset(1500, seed=99)
        self.accuracy = float((self.clf.predict(Xv) == yv_cls).mean())
        self.mae_minutes = float(np.abs(self.reg.predict(Xv) - yv_reg).mean())
        self.training_rows = len(X)
        self.feature_importance = {
            f: round(float(v), 3) for f, v in zip(FEATURES, self.clf.feature_importances_)
        }
        with open(self.CACHE, "wb") as fh:
            pickle.dump(self.__dict__, fh)

    @staticmethod
    def rules(f: RoFeatures):
        """Plain shop rules. Returns (score 0..1, slip minutes, list of reasons)."""
        reasons = []
        slip = 0.0
        score = 0.0
        work_needed = f.labor_hours_remaining * 60

        if f.parts_hold:
            slip += f.parts_eta_minutes
            score += 0.45
            reasons.append(f"Parts hold: part ETA ~{int(f.parts_eta_minutes)} min")
        if f.bay_utilization >= 0.85:
            q = int(30 * (f.bay_utilization - 0.8) * 5)
            slip += q
            score += 0.2
            reasons.append(f"Shop at {int(f.bay_utilization * 100)}% bay load (+{q} min queue)")
        if f.tech_availability <= 0.2:
            score += 0.15
            reasons.append("No free technicians right now")
        if f.pending_approval and f.approval_wait_minutes > 20:
            slip += f.approval_wait_minutes * 0.5
            score += 0.15
            reasons.append(f"Estimate awaiting approval for {int(f.approval_wait_minutes)} min")

        buffer = f.minutes_to_promise - (work_needed + slip)
        if buffer < 0:
            score += min(0.4, abs(buffer) / 120)
            reasons.append(f"Remaining work ({int(work_needed)} min) exceeds time to promise")
            slip = max(slip, abs(buffer))
            return min(1.0, score), int(slip), reasons
        if buffer < 30:
            score += 0.1
            reasons.append("Less than 30 min of buffer before promise time")
        return min(1.0, score), 0, reasons

    def assess(self, f: RoFeatures, promise_time: datetime, now: datetime) -> dict:
        rule_score, rule_slip, reasons = self.rules(f)
        x = np.array([f.vector()])
        ml_prob = float(self.clf.predict_proba(x)[0][1])
        ml_slip = float(max(0.0, self.reg.predict(x)[0]))

        prob = 0.5 * rule_score + 0.5 * ml_prob
        slip_minutes = min(int(round(0.5 * rule_slip + 0.5 * ml_slip)), MAX_SLIP_MINUTES)
        if prob < 0.25:
            slip_minutes = 0

        if f.minutes_to_promise < 0 and slip_minutes > 0:
            risk = "DELAYED"
        elif prob >= 0.6:
            risk = "DELAY_RISK"
        elif prob >= 0.35:
            risk = "WATCH"
        else:
            risk = "ON_TRACK"

        predicted = promise_time + timedelta(minutes=slip_minutes)
        # wider window when we're unsure (prob around 0.5)
        width = 15 + int(30 * (1 - abs(prob - 0.5) * 2))

        return {
            "promise_time": promise_time.isoformat(timespec="minutes"),
            "predicted_ready": predicted.isoformat(timespec="minutes"),
            "window_start": (predicted - timedelta(minutes=width // 2)).isoformat(timespec="minutes"),
            "window_end": (predicted + timedelta(minutes=width)).isoformat(timespec="minutes"),
            "risk": risk,
            "delay_probability": round(prob, 2),
            "expected_slip_minutes": slip_minutes,
            "drivers": reasons or ["Work is progressing on schedule"],
            "source": "RULES+ML",
            "evaluated_at": now.isoformat(timespec="seconds"),
            "_ml_prob": round(ml_prob, 2),
            "_rule_score": round(rule_score, 2),
        }

    def model_card(self) -> dict:
        return {
            "algorithm": "GradientBoosting (classifier + regressor), scikit-learn",
            "training_rows": self.training_rows,
            "holdout_accuracy": round(self.accuracy, 3),
            "holdout_mae_minutes": round(self.mae_minutes, 1),
            "features": FEATURES,
            "feature_importance": self.feature_importance,
            "blend": "50% shop rules + 50% ML; rules always explain the drivers",
            "note": "Trained on synthetic RO history for now; retrain on real DMS history in a pilot.",
        }
