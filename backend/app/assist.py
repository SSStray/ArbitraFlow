"""Read-only, offline evidence triage for the Java workbench."""

import re
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from app.investigator import investigate
from app.deliberation import deliberate, inquiry_rows
from app.inquiry import inquiry, COMMAND, words
from app.reasoning import compare, context_for

app = FastAPI(title="ArbitraFlow evidence review", docs_url=None, redoc_url=None)
FEATURES = frozenset({"negation", "coupon_scope", "parcel_identity", "missed_scan"})


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=36)
    type: Literal["BUYER","SHOP","ORDER","CART","REFUND","PARCEL","INTAKE","POLICY","MERCHANT_NOTE","BUYER_NOTE"]
    label: str = Field(max_length=150)
    body: str = Field(max_length=1500)


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dossier: int = Field(ge=1)
    kind: Literal["PRICE", "RETURN"]
    focus: str = Field(default="", max_length=120)
    mode: Literal["rules","priority","assist"] = "assist"
    sources: list[Source] = Field(min_length=1, max_length=256)
    tracking: str | None = Field(default=None, min_length=1, max_length=64)
    line: str | None = Field(default=None, min_length=1, max_length=64)


class ReviewedGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^H[0-9]{1,3}$")
    query: str = Field(min_length=1, max_length=90)
    rows: list[str] = Field(min_length=1, max_length=16)


class AssessmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: Task
    history: list[ReviewedGroup] = Field(default_factory=list, max_length=24)
    guide: str = Field(default="", max_length=24)
    buyer: str = Field(min_length=1, max_length=350)
    merchant: str = Field(min_length=1, max_length=350)


def read_file(payload, quick):
    task = payload.task
    if (not task.line or (task.kind == "RETURN" and not task.tracking)
            or len({s.id for s in task.sources}) != len(task.sources)):
        raise HTTPException(status_code=422, detail="Missing scope or duplicate evidence")
    args = (task, payload.buyer, payload.merchant)
    result = deliberate(*args, select=None) if quick else deliberate(*args)
    shown = {key for group in result["refs"].values() for key in group}
    docs = {row.id: row.body for row in task.sources if row.id in shown}
    if not docs:
        raise HTTPException(status_code=422, detail="No scoped evidence")
    inputs = (payload.buyer, payload.merchant, docs, task, result["refs"], payload.history)
    # Recompute admissible cards from the current file. Never accept arbitrary prompt text.
    plan = (compare(*inputs) if quick else
            compare(*inputs, select=lambda _, choices: payload.guide if payload.guide in choices else ""))
    short = inquiry_rows(task, result["refs"])
    prioritized = dict.fromkeys(plan["promoted"] + list(short))
    ordered = sorted(prioritized, key=lambda uid: uid not in result["refs"].get("reversal", []) +
                     result["refs"].get("trace", []) + result["refs"].get("scope", []) + result["refs"].get("proof", []))
    evidence = {key: docs[key] for key in ordered[:5]}
    phrasing = inquiry(payload.buyer[:140], payload.merchant[:140], evidence,
                        guidance=context_for(plan, payload.history), practice=True)
    if quick:
        return {"comparison": plan, "phrasing": phrasing}
    return {**result, "inquiry": phrasing}


@app.post("/internal/v1/reasoning")
def reasoning(payload: AssessmentInput):
    return read_file(payload, True)


@app.post("/internal/v1/assessments")
def assess_claims(payload: AssessmentInput):
    return read_file(payload, False)


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    buyer: str = Field(min_length=1, max_length=140)
    merchant: str = Field(min_length=1, max_length=140)
    sources: list[str] = Field(max_length=5)


@app.post("/internal/v1/preview")
def preview(payload: Preview):
    if any(not row.strip() or len(row) > 120 for row in payload.sources):
        raise HTTPException(status_code=422, detail="Invalid evidence excerpt")
    docs = {f"E{i}": body for i, body in enumerate(payload.sources, 1)}
    buyer, merchant = payload.buyer, payload.merchant
    if (COMMAND.search("\n".join([buyer, merchant, *docs.values()])) or not words(buyer)
            or not words(merchant) or buyer.strip() == merchant.strip() or not any(len(words(d)) >= 2 for d in docs.values())):
        return inquiry(buyer, merchant, docs)
    plan = compare(buyer, merchant, docs)
    # For untyped files, keep guidance alongside the question. Injecting generic rules
    # into a small model's prompt lost useful questions in the paired probe.
    return {**inquiry(buyer, merchant, docs), "comparison": plan}


def _contains_id(text: str, value: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z0-9_-])" + re.escape(value) + r"(?![A-Za-z0-9_-])", text))


def classify(kind: str, text: str, features: frozenset[str] = FEATURES,
             *, tracking: str = "", line: str = "") -> str:
    """Identify evidence topics, never a remedy or monetary amount."""
    if kind == "PRICE":
        negative = bool(re.search(r"不算|不含|不参与|不包括|不补|除外|不在.*范围|券.{0,5}(扣掉|剔除|去掉).{0,5}(比|核算)|(?:扣掉|剔除)平台.{0,3}券", text))
        positive = bool(re.search(r"也算|也补|另补|我们店补|包括平台券|算在内", text))
        if "negation" in features and negative:
            if positive or "平台" not in text:
                return "UNCLEAR"
            return "EXCLUDED"
        if "coupon_scope" in features and ("平台" not in text or not positive):
            return "UNCLEAR"
        return "INCLUDED" if re.search(r"补|算|包括", text) else "UNCLEAR"
    if "parcel_identity" in features and (
        re.search(r"面单不可见|无面单|未拍到|看不清|剪辑|不连续|无法关联|(?:面单|运单号)[^，。；]{0,8}(?:遮住|挡住|模糊|未入镜)", text)
        or not tracking or not _contains_id(text, tracking)
    ):
        return "MISSING_LINK"
    if "missed_scan" in features and line:
        for sentence in re.split(r"[。；！？\n]", text):
            if not _contains_id(sentence, line):
                continue
            if re.search(r"(未见|无|未|没有|未发现)[^，,]*(漏扫|补扫|补登|异常筐)", sentence):
                continue
            if re.search(r"漏扫|补扫|补登|异常筐", sentence):
                return "SCAN_CONFLICT"
    return "CHECK_SEQUENCE"


@app.post("/internal/v1/analyses")
def analyze(task: Task):
    if len({s.id for s in task.sources}) != len(task.sources) or any(not s.body.strip() for s in task.sources):
        raise HTTPException(status_code=422, detail="Missing or duplicate evidence")
    if not task.line or (task.kind == "RETURN" and not task.tracking):
        raise HTTPException(status_code=422, detail="Missing identifiers")
    try:
        return investigate(task, classify)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Insufficient traceable material") from exc
