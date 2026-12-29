"""Adversarial reading of the visible file. No entitlement or payment output."""
import re

from app.evidence import conversations, matches, price_scope, REVOKE, SKU, warehouse
from app.investigator import LOCK, MODEL, LOG, choose


def challenge(buyer, merchant, material, select=choose):
    # Repeat with reversed speaker/option order to abstain on position-sensitive answers.
    if (select is choose and not MODEL.is_file()) or not LOCK.acquire(timeout=8):
        return "OFFLINE"
    try:
        sides = {"BUYER": "买家", "MERCHANT": "商家"}
        claims = {"BUYER": buyer, "MERCHANT": merchant}
        answers = []
        for order in (list(sides), list(reversed(sides))):
            prompt = "比较双方推论。哪一方把间接证据说成了确定事实？双方都有跳步就选双方。不要判断赔付。\n"
            prompt += "\n".join(sides[k] + "陈述：" + claims[k][:130] for k in order)
            prompt += "\n待核材料：\n" + material[:620]
            options = {k: sides[k] + "的推论" for k in order}
            answers.append(select(prompt, {**options, "BOTH": "双方都有", "UNCLEAR": "证据不足以比较"}))
        return answers[0] if answers[0] == answers[1] and answers[0] in {"BUYER", "MERCHANT", "BOTH"} else "UNCLEAR"
    except Exception:
        LOG.exception("Claim comparison unavailable")
        return "OFFLINE"
    finally:
        LOCK.release()


def inquiry_rows(task, refs):
    """Prefer a complete exchange or intake chain and new replies over clerical records."""
    rows = {s.id: s.body for s in task.sources}
    docs = {}
    for key in ("reversal", "trace", "scope", "proof", "exchange", "gap", "intake", "normal", "weight", "parcel",
                "cart", "refund", "other", "policy"):
        for uid in refs.get(key, []):
            if len(docs) == 5:
                return docs
            docs[uid] = rows[uid]
    return docs


def deliberate(task, buyer, merchant, select=choose):
    refs = {}

    def add(key, rows):
        found = list(rows)[:6]
        if found:
            refs[key] = [s.id for s in found]
        return found

    def find(key, source, pattern, token=None):
        return add(key, (s for s in task.sources if s.type == source and
                         (not token or matches(s.body, token)) and re.search(pattern, s.body)))

    if task.kind == "PRICE":
        exchanges = [g for g in conversations(task) if matches(g.text, task.line)
                     and re.search("券|优惠|满减", g.text)
                     and not re.search("退到哪里|开票|到账|发票|银行卡|卡包", g.text)]
        rows = add("exchange", (s for g in exchanges for s in g.rows))
        scope = price_scope(rows, task.line)
        corrected = scope == "CONFLICT" or any("CORRECTION" in g.flags for g in exchanges)
        explicit = scope in {"BUYER_LEAD", "MERCHANT_LEAD"}
        add("other", (s for s in task.sources if s.type == "SHOP" and "售后" not in s.label and not matches(s.body, task.line)
                      and SKU.search(s.body) and re.search("平台券也算|平台券也补", s.body)))
        find("cart", "CART", "平台.*券", task.line)
        find("proof", "BUYER_NOTE", "整屏|完整对话|完整截图")
        find("scope", "MERCHANT_NOTE", "登记单|审批结果|活动组", task.line)
        add("registration", (s for g in exchanges for s in g.rows if s.type == "SHOP"
                             and re.search("登记|审批|活动组", s.body)))
    else:
        add("parcel", (s for s in task.sources if s.type == "PARCEL" and matches(s.body, task.line)
                       and matches(s.label + " " + s.body, task.tracking) and re.search("两笔|同一运单", s.body)))
        find("weight", "PARCEL", "计费重.*实重未录入", task.tracking)
        find("normal", "INTAKE", "正常入库", task.tracking)
        find("gap", "INTAKE", "缺失|暂记|不可见|遮挡|看不清|不连续|断档|中断|缺帧", task.tracking)
        find("proof", "BUYER_NOTE", "封好|封包|实重|揽收")
        linked = [s for s in task.sources if s.type in {"MERCHANT_NOTE", "INTAKE"} and
                  matches(s.body, task.tracking) and matches(s.body, task.line)]
        groups = warehouse(task)
        add("intake", (s for group in groups if any(r.label.startswith("拆包") for r in group.rows)
                       for s in group.rows))
        add("reversal", (s for s in linked if REVOKE.search(s.body)))
        if "reversal" not in refs:
            def complete(body):
                return (matches(body, task.line) and re.search("面单.*(拆包|开袋|开箱).*连续", body)
                        and re.search("补扫.*(同包|漏扫)|同包.*补扫", body)
                        and not re.search("暂记|无法|不连续|断档|中断|缺帧|未确认|待核|缺失|未见|未补扫|未核实|未入账|尚未|无补扫|不同包|非同包|未同包|[?？]", body))
            add("trace", (s for s in linked if complete(s.body)))
            if "trace" not in refs:
                add("trace", (s for g in groups if "HANDOFF" in g.flags and complete(g.text) and
                              not REVOKE.search(g.text) for s in g.rows))

    find("refund", "REFUND", "原路.*退回成功|原路已退", task.tracking or task.line)
    find("policy", "POLICY", ".")
    by_id = {s.id: s for s in task.sources}
    material = "\n".join(by_id[i].label[:18] + " " + by_id[i].body[:120]
                         for i in dict.fromkeys(i for group in refs.values() for i in group))
    focus = challenge(buyer, merchant, material, select) if select is not None else "OFFLINE"
    # Advice concerns the next verification action only. New evidence overrides reading priority.
    if "reversal" in refs or "refund" not in refs or "policy" not in refs:
        step = "ESCALATE"
    elif task.kind == "PRICE" and corrected:
        step = "ESCALATE"
    elif "trace" in refs or (task.kind == "PRICE" and explicit):
        step = "VERIFY"
    elif "scope" in refs and "proof" in refs:
        step = "ESCALATE"
    elif "scope" in refs:
        step = "ASK_BUYER"
    elif sum(s.type == "MERCHANT_NOTE" for s in task.sources) >= 2:
        step = "ESCALATE"
    else:
        step = "ASK_MERCHANT"
    return {"dossier": task.dossier, "refs": refs, "step": step, "focus": focus}
