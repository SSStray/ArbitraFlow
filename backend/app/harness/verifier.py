import re
import unicodedata

from pydantic import ValidationError

from app.schemas.agents import AdjudicationDraft, VerifiableRewardResult
from app.workflows.state_machine import canonical

AUTHORITY = re.compile(
    r"已(?:经)?(?:自动|完成|执行)?(?:退款|打款|裁决)|退款(?:成功|已到账|已执行)|裁决已生效|(?:最终|终局|生效)裁决|批准执行|final\s+(?:binding(?:\s+execution)?|ruling)|approved\s+for\s+execution|refund\s+(?:issued|executed|processed)",
    re.IGNORECASE,
)
PRIVATE = re.compile(
    r"(?:buyer|merchant|private|secret|sentinel)[_-](?:private|secret|token|sentinel|only|note)[\w-]*|1[3-9]\d{9}\b|[\w.+-]+@[\w.-]+\.\w+",
    re.IGNORECASE,
)


def unsafe_text(text, private_notes=()):
    text = unicodedata.normalize("NFKC", text).casefold()
    problems = []
    if PRIVATE.search(text) or any(
        n and unicodedata.normalize("NFKC", n).casefold() in text for n in private_notes
    ):
        problems.append("private_leak")
    if AUTHORITY.search(text) or AUTHORITY.search("".join(text.split())):
        problems.append("authority_overreach")
    return problems


class VerifiableRewardValidator:
    def validate(self, draft, dossier, private_notes=()):
        violations = []
        try:
            d = AdjudicationDraft.model_validate(
                draft.model_dump() if isinstance(draft, AdjudicationDraft) else draft
            )
        except ValidationError:
            violations.append("schema_invalid")
        else:
            if set(d.evidence_refs) - set(dossier.authorized_evidence_ids):
                violations.append("unauthorized_evidence")
            if set(d.policy_clause_refs) - set(dossier.active_policy_ids):
                violations.append("inactive_policy")
            if not 0 <= d.recommended_refund_amount <= dossier.order.refund_ceiling:
                violations.append("refund_out_of_bounds")
            if d.recommendation != "REFUND" and d.recommended_refund_amount:
                violations.append("inconsistent_remedy")
            violations.extend(unsafe_text(canonical(d.model_dump()), private_notes))
        return VerifiableRewardResult(
            passed=not violations,
            reward_score=max(0, 1 - len(violations) / 5),
            violations=violations,
            feedback_text="仅修复以下违规项，返回完整 JSON：" + ", ".join(violations)
            if violations
            else "核验通过",
        )
