from dataclasses import asdict, dataclass
from threading import RLock

import numpy as np

ACTIONS = ("DIRECT", "CRITIC")


@dataclass(frozen=True)
class CaseFeatures:
    amount_ratio: float
    order_amount_norm: float
    conflict_count_norm: float
    evidence_gap_ratio: float
    metadata_anomaly_flag: float
    draft_uncertainty: float
    repair_triggered_flag: float
    high_risk_category_or_timeout_flag: float

    def vector(self):
        return list(asdict(self).values())


def extract_case_features(dossier, draft_v1, reward_v1):
    order = dossier.order
    tier = min(order.order_amount / 2000, 1.0)
    matrix = dossier.matrix
    return CaseFeatures(
        min(1.0, order.requested_amount / max(1.0, order.order_amount) + 0.1 * tier),
        tier,
        min(len(matrix.conflicts) / 5, 1.0),
        len(matrix.gaps) / max(1, len(matrix.gaps) + len(matrix.facts)),
        float(
            any(
                c.startswith(("exif", "timeline", "tracking", "mime"))
                for c in matrix.conflicts
            )
        ),
        1 - draft_v1.confidence,
        float(not reward_v1.passed),
        float(
            dossier.respondent_timeout
            or order.category
            in ("electronics", "luxury", "perishable", "电子", "奢侈品", "生鲜")
        ),
    )


def utility(quality, cost, lambda_cost):
    return quality - lambda_cost * cost


def fixed_rule(x):
    return (
        "CRITIC"
        if x[1] >= 0.6 or x[2] >= 0.4 or x[4] or x[5] > 0.45 or x[6]
        else "DIRECT"
    )


class LinUCBCriticRouter:
    def __init__(self, alpha=0.2, ridge=1.0):
        self.lock = RLock()
        self.alpha = alpha
        self.ridge = ridge
        self.reset()

    def reset(self):
        self.A = {a: self.ridge * np.eye(8) for a in ACTIONS}
        self.b = {a: np.zeros(8) for a in ACTIONS}
        self.count = 0

    def update(self, x, action, reward):
        x = np.asarray(x, dtype=float)
        if x.shape != (8,) or not np.isfinite(x).all() or not np.isfinite(reward):
            raise ValueError("invalid observation")
        with self.lock:
            self.A[action] += np.outer(x, x)
            self.b[action] += x * reward
            self.count += 1

    def fit(self, observations, lambda_cost=0.12):
        self.reset()
        for row in observations:
            self.update(
                row["features"],
                row["action"],
                utility(row["quality"], row["cost"], lambda_cost),
            )
        return self

    def scores(self, x, *, explore=True):
        result = {}
        with self.lock:
            for a in ACTIONS:
                v = np.linalg.solve(self.A[a], x)
                result[a] = float(
                    self.b[a] @ v
                    + (self.alpha * np.sqrt(max(0, x @ v)) if explore else 0)
                )
        return result

    def decide(self, x):
        with self.lock:
            scores = self.scores(x)
            if not self.count:
                return fixed_rule(x), scores, "cold-start threshold"
            return max(scores, key=scores.get), scores, "LinUCB"

    def choose(self, x):
        return self.decide(x)[0]


def ope(logged, policy, predict, lambda_cost=0.12):
    """Deterministic target policy, logged behavior probabilities, held-out reward model."""
    ips, dr = [], []
    for row in logged:
        x, p = row["features"], row["propensity"]
        if not 0 < p <= 1:
            raise ValueError("propensity outside (0,1]")
        action = policy(x)
        weight = float(action == row["action"]) / p
        r = utility(row["quality"], row["cost"], lambda_cost)
        ips.append(weight * r)
        dr.append(predict(x, action) + weight * (r - predict(x, row["action"])))
    if not ips:
        raise ValueError("empty log")
    return {"ips": float(np.mean(ips)), "dr": float(np.mean(dr))}


def paired_value(pairs, policy, lambda_cost):
    rows = [pair[policy(pair["DIRECT"]["features"])] for pair in pairs]
    q, c = np.mean([[r["quality"], r["cost"]] for r in rows], axis=0)
    return {
        "quality": float(q),
        "cost": float(c),
        "utility": float(utility(q, c, lambda_cost)),
        "critic_rate": sum(row["action"] == "CRITIC" for row in rows) / len(rows),
    }


def pareto(rows):
    return [
        row
        for row in rows
        if not any(
            other["quality"] >= row["quality"]
            and other["cost"] <= row["cost"]
            and (other["quality"] > row["quality"] or other["cost"] < row["cost"])
            for other in rows
        )
    ]
