"""Pure inference for versioned per-domain pairwise linear rankers."""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import math
import re


ARTIFACT = Path(__file__).with_name("priority.json")
VERSION = "af-rank-1"
# Promoting a policy requires reviewing its artifact AND explicitly pinning the digest.
APPROVED = "8b5c20ef20b4d74eed8a44e175d74a918ff73b3787b1c0cd9a1d364dd81afbbc"
CJK = re.compile(r"[\u4e00-\u9fff]+")


def features(group, width):
    # Source IDs, SKU, clock, packet order and roles from the scoring file are never features.
    tokens = set()
    for row in group.rows:
        for part in CJK.findall(row.body):
            for n in range(1, width + 1):
                tokens.update(part[i:i+n] for i in range(len(part)-n+1))
    return tokens


@dataclass(frozen=True)
class Policy:
    name: str
    width: int
    scale: float
    weights: dict[str, dict[str, float]]

    def score(self, kind, group):
        weights = self.weights[kind]
        added = math.fsum(weights.get(token, 0) for token in features(group, self.width))
        return group.baseline + self.scale * added

    def rank(self, kind, groups):
        return sorted(groups, key=lambda g: -self.score(kind, g))


def parse_policy(data):
    if (not isinstance(data, dict) or data.keys() != {"name", "width", "scale", "weights"}
            or not isinstance(data["name"], str) or not re.fullmatch(r"af-rank-\d{1,3}", data["name"])
            or type(data["width"]) is not int or data["width"] not in (1, 2, 3)
            or type(data["scale"]) not in (int, float) or not 0 < data["scale"] <= 16
            or not isinstance(data["weights"], dict) or data["weights"].keys() != {"PRICE", "RETURN"}):
        raise ValueError("Invalid ranking policy header")
    for model in data["weights"].values():
        if not isinstance(model, dict) or not 1 <= len(model) <= 2048:
            raise ValueError("Invalid ranking policy size")
        for token, w in model.items():
            if (len(token) > data["width"] or not CJK.fullmatch(token)
                    or type(w) not in (int, float) or not -10 <= w <= 10):
                raise ValueError("Invalid ranking weight")
    return Policy(**data)


@lru_cache(maxsize=1)
def deployed():
    # No network, import hooks, pickles, generated code or user-supplied model paths.
    try:
        if ARTIFACT.stat().st_size <= 128_000:
            blob = ARTIFACT.read_text(encoding="utf-8").encode("utf-8")
            if sha256(blob).hexdigest() == APPROVED:
                policy = parse_policy(json.loads(blob))
                if policy.name == VERSION:
                    return policy
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    return None
