"""Load independently reviewed preferences. Never read case decisions or test labels."""
from hashlib import sha256
from pathlib import Path
import json
from app.assist import Task
from app.evidence import candidates
from evals.scenes import Case


# Exact immutable inputs of the fourteen Java practice replays. Changes require a
# new corpus review. No trial, holdout or arbitrary local text is accepted.
PRACTICE = frozenset({
    "dc1e6b4255b28987a5fba8491e1ffbcf898434f6dfe71bdfa86091eff51936a1",
    "e3ec1ba1734eb26ad29176b26e008fdfa1b83099e3f9a8b0252221b1de0e5b71",
    "76ec021fdc67f21b6c9e7b27f385ff1b65d9bfb4424f5260338497e833d5aeaa",
    "646d1386000675ad406053d55baaece2302ee07c54c1dc5f2be2ad6ee0228cb5",
    "8df7445e534bf820a4db5f5a30031e4ed58651912e78a212a94e0b05ec8b88d4",
    "dde41a3cc0dc40a3638a14187da5ee3d9248a3b9f532a90416d4d80035fcf1f0",
    "b3756dcc1676099330237e080afa8bc3e1dd8e3a51fb91860d55a72ef14ddbf9",
    "e93676f322fc8b21296458217a1da01dd0a86f1b925875f0fec16a4886d438bb",
    "26a3b11c4c24bcadab0391e4d0cea910ffc2f6e062baa13a900ff875c5eb6db4",
    "f56c3bb8bc609323ffccf4bce76d7a66163536562e6c30ee4977d9f3095df465",
    "289922f1e9b253c0b3cb4bd66a8e384a617ec8261ac6e587f944ab4b11adec2e",
    "f0eb8f47c166e9225bf538f52d7e07d8ea4abe3674962348e4fe4c0fc1664542",
    "e1ec10876f2b139a4cdc2d27f143976858948d38b6b81484c475c2a8a4653cd6",
    "e380eb7c4c78645cfaeb9921136953de17d3391d7273d3edc8ca6c1ddab5d649",
})


def fingerprint(task):
    rows = [(s.type, s.label, s.body) for s in task.sources]
    blob = json.dumps([task.line, task.tracking, rows], ensure_ascii=False, separators=(",", ":"))
    return sha256(blob.encode("utf-8")).hexdigest()


def load_reviewed(path: Path):
    if path.stat().st_size > 1_048_576:
        raise ValueError("Review file too large")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(data, dict) or set(data) != {"schema", "cases"} or data["schema"] != "af-rank-feedback/1"
            or not isinstance(data["cases"], list) or not 1 <= len(data["cases"]) <= 24):
        raise ValueError("Expected 1-24 approved practice samples")
    cases, seen = [], {}
    for entry in data["cases"]:
        if not isinstance(entry, dict) or set(entry) != {"task", "preferred"}:
            raise ValueError("Only an evidence packet and a group are allowed")
        task = Task.model_validate(entry["task"], strict=True)
        ids = [s.id for s in task.sources]
        types = {"BUYER", "SHOP"} if task.kind == "PRICE" else {"INTAKE"}
        if (task.focus or task.mode != "rules" or task.dossier != 1 or not task.line
                or len(set(ids)) != len(ids) or any(s.type not in types for s in task.sources)):
            raise ValueError("Invalid feedback source or metadata")
        if fingerprint(task) not in PRACTICE:
            raise ValueError("Unknown or modified practice evidence")
        groups = candidates(task)
        if len(groups) < 2 or not any(g.ids == entry["preferred"] for g in groups):
            raise ValueError("Expected a complete, traceable alternative")
        key = tuple((s.type, s.body) for s in task.sources)
        choice = tuple(ids.index(i) for i in entry["preferred"])
        if key in seen:
            if seen[key] != choice:
                raise ValueError("Conflicting labels must be adjudicated")
            continue
        seen[key] = choice
        cases.append(Case(f"feedback-{task.kind[0]}{len(cases)+1:02}", task,
                          frozenset(entry["preferred"]), frozenset()))
    return cases
