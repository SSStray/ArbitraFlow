"""Bounded evidence groups. Scope and chronology are independent of model scores."""
from dataclasses import dataclass
import re

SKU = re.compile(r"(?<![A-Za-z0-9_-])[A-Z]{1,5}\d*-[A-Z0-9]+(?![A-Za-z0-9_-])")
PRICE_CLUE = re.compile(r"券|价保|保价|补差|差价|降价|买贵|便宜|补回|到手价|降了|满减|活动价|比价|减掉|立减|抵扣|平台.{0,6}减|也补|差额|实付|红包")
ASK_BACK = re.compile(r"哪[款双个]|什么颜|发[个下]链接|尺码[呢吗]|什么码|几码")
CHANGE = re.compile(r"更正|说错|弄错|发错|撤回|纠正|看错|刚才说的|刚看的是|前面那句|口误|上一条|更新口径")
REVOKE = re.compile(r"撤销|撤回|冲销|作废|录错|串包|误绑|更正|关联错误|取消入库")
BRIDGE = re.compile(r"(?:交接单|移交单|流转单|复核单)[号：:\s]*([A-Za-z]{1,8}-\d{2,12})(?![\w-])", re.ASCII)
CLOCK = re.compile(r"(?<!\d)([012]?\d):([0-5]\d)(?::([0-5]\d))?")


def price_scope(rows, line):
    """Read shop statements only. A question, quote or conditional offer stays unresolved."""
    replies = [s.body for s in rows if s.type == "SHOP"]
    if any(CHANGE.search(body) or "改口" in body for body in replies):
        return "CONFLICT"
    signals = set()
    for body in replies:
        if (any(code != line for code in SKU.findall(body)) or
                re.search(r"[?？“”]|是否|能否|如果|假如|要是|除非|通过后|审批后|没说|没答应|不是说|不能保证|待确认|不确定|不一定|看情况", body)):
            continue
        for clause in re.split(r"[，。；,;]", body):
            if re.search(r"平台.{0,6}券.{0,5}(也补|也算|算在内|补齐)", clause):
                signals.add("BUYER_LEAD")
            if re.search(r"平台.{0,6}券.{0,4}(不补|不算|除外|不含)", clause):
                signals.add("MERCHANT_LEAD")
    return "CONFLICT" if len(signals) > 1 else next(iter(signals), "GAP")


def matches(text: str, value: str | None) -> bool:
    return bool(value and re.search(r"(?<![A-Za-z0-9_-])" + re.escape(value) + r"(?![A-Za-z0-9_-])", text))


def event_key(row):
    """Same-day warehouse records. Never use a randomized evidence ID to break ties."""
    time = CLOCK.search(row.body) or CLOCK.search(row.label)
    return (tuple(int(t or 0) for t in time.groups()) if time else (24, 0, 0), row.body, row.label)


@dataclass(frozen=True)
class Group:
    rows: tuple
    baseline: int
    flags: tuple[str, ...] = ()

    @property
    def text(self):
        return " ".join(s.body for s in self.rows)

    @property
    def ids(self):
        return [s.id for s in self.rows]


def conversations(task):
    rows = []
    for s in task.sources:
        if s.type not in ("BUYER", "SHOP"):
            continue
        if "售后" in s.label:
            break  # Never join a later service session to the original sales exchange.
        rows.append(s)
    groups = []
    i, scope = 0, None
    while i < len(rows):
        start = i
        while i < len(rows) and rows[i].type == "BUYER":
            i += 1
        cut = i
        while i < len(rows) and rows[i].type == "SHOP":
            i += 1
        if cut == start or cut == i:
            continue
        buyer = " ".join(s.body for s in rows[start:cut])
        answer = " ".join(s.body for s in rows[cut:i])
        ids = SKU.findall(buyer)
        if ids:
            scope = ids[-1]
        if task.kind == "RETURN":
            if re.search("单号|包裹|一起退|袋子|合包|两个售后", buyer + answer):
                groups.append(Group(tuple(rows[start:i]), int("一起" in buyer)))
            continue
        if scope and scope != task.line:
            continue
        if not ids and any(x != task.line for x in SKU.findall(answer)):
            continue
        # A short clarifying question and its reply stay with the original question.
        if (ASK_BACK.search(answer) and i + 1 < len(rows)
                and rows[i + 1].type == "SHOP" and not SKU.search(rows[i].body)):
            i += 2
            while i < len(rows) and rows[i].type == "SHOP":
                i += 1
        span = tuple(rows[start:i])
        text = " ".join(s.body for s in span)
        if not PRICE_CLUE.search(text) and not (ids and re.search("这[个双款].{0,4}呢", buyer)):
            continue
        flags = []
        if len(span) > 2:
            flags.append("MULTI")
        if CHANGE.search(text):
            flags.append("CORRECTION")
        if not matches(text, task.line):
            flags.append("CHECK_SKU")
        score = (4 * matches(buyer, task.line) + 2 * ("平台" in text) + 2 * ("券" in buyer)
                 + 2 * bool(re.search("价保|保价|差价|补差|降价|买贵|也补|补吗", text))
                 + int(bool(re.search("不算|也算|不补|不含|不参与", answer)))
                 + 3 * bool(re.search("也补|便宜|[保比]标价|在.{0,3}范围|差额|实付|调价|到手价|不算|也算|不参与", text))
                 - 5 * bool(re.search("发票|开票|赠品|运费|发货|补发|到账|退回|换货|怎么申领|入口|提现|过期|快递", text)))
        groups.append(Group(span, score, tuple(flags)))
    return groups


def warehouse(task):
    rows = [s for s in task.sources if s.type == "INTAKE"]
    tracking = task.tracking
    if not tracking:
        return []
    prefix = tracking.rsplit("-", 1)[0] + "-"
    linked = {}
    for row in rows:
        codes = {code for code in SKU.findall(row.label + " " + row.body) if code.startswith(prefix)}
        for handoff in BRIDGE.findall(row.body):
            linked.setdefault(handoff, set()).update(codes)
    direct = [s for s in rows if matches(s.label + " " + s.body, tracking)]
    result = []
    for row in sorted(direct, key=event_key):
        related = [row]
        for ref in BRIDGE.findall(row.body):
            if linked.get(ref) == {tracking}:
                related.extend(s for s in rows if s not in direct and s not in related and ref in BRIDGE.findall(s.body))
        related.sort(key=event_key)
        text = " ".join(s.body for s in related)
        flags = []
        if len(related) > 1:
            flags.append("HANDOFF")
        if REVOKE.search(text):
            flags.append("REVERSAL")
        score = (3 * matches(text, task.line)
                 + 3 * bool(re.search("拆包|开箱|面单|封签|片段", text))
                 + 2 * bool(re.search("异常筐|补扫|补登|漏扫|漏登|少件|撤销", text))
                 + int("复核" in text)
                 + 4 * bool(re.search("取出|连续|无法|看不清|袋内|仅见|未见|两件|一件|清点|没拍|拿出|复点", text))
                 - 6 * bool(re.search("申请|待派|等待|排队|工单|换班|待处理|待回复|转交|审核|待分派|打印|待复核", text)))
        result.append(Group(tuple(related), score, tuple(flags)))
    return result


def candidates(task):
    groups = conversations(task) if task.kind == "PRICE" else warehouse(task)
    # With no trusted timestamp, equal-scoring chat groups retain transcript order.
    return sorted(groups, key=lambda g: -g.baseline)


def flatten(groups, limit=16):
    """Don't present half a quote as a complete group."""
    ordered = {}
    for group in groups:
        if len(ordered.keys() | set(group.ids)) <= limit:
            ordered.update((s.id, s) for s in group.rows)
    return list(ordered.values())
