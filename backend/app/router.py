"""Find a source category, not a factual answer. All choices are case-local."""
import re
from dataclasses import dataclass

LABELS = {
    "conversation": "购买前或退货前，店家曾经怎么说，双方如何商量",
    "pricing": "商品订单：款式、顾客买的时候付出的钱、页面价格与用券",
    "refund": "退钱记录：之前退回给买家的款项、钱有没有收到",
    "terms": "适用规则：服务的条件、申请日期、有效天数、适用范围",
    "parcel": "快递物流：从寄出到到货前的运单、称重、数量",
    "intake": "退货仓库：工作人员验收时发现的实物、袋子里的物品、复查情况",
    "supplement": "争议受理后新索取的材料",
}
PATTERNS = (
    ("supplement", r"补证|上轮|本轮|新回复|追问|补交|补充材料|刚回|新材料"),
    ("conversation", r"答应|说过|说了|聊天|客服|承诺|约定|对话|问过|口径|原话|改口|售前|沟通|消息|改了说法|怎么说|原文怎么讲|商量|亲口"),
    ("terms", r"规则|条款|政策|约束|期限|时效|有效期|规定|保几天|权益|细则|标准|适用条件|服务期|多久之内|哪条|书面|遵守"),
    ("refund", r"退款|退了|流水|已退|到账|退回多少钱|退过|原路|撤销|退钱|返款|退没退|赔过|打款|出款|退的那笔|退的那一笔|钱回来|银行卡|退成功|退到|回款"),
    ("intake", r"补扫|仓|入库|漏扫|拆包|开箱|开袋|条码|实物|清点|扫码|复点|异常筐|录像|复核台|台位|验货|收货时|拆袋|复查|袋子里|封签|验收"),
    ("parcel", r"物流|运单|重量|计费|实重|称重|快递|揽收|面单|底单|寄件|寄回|包裹|退货申请|合包|单号|公斤|一起寄|寄出|多重|磅单|取件"),
    ("pricing", r"订单|优惠|实付|结算|付款|下单|原价|货号|规格|优惠券|到手价|折扣|尺码|买了|成交价|花了|颜色|型号|款式|价格|标价|支付|抵扣"),
)
BLOCK = re.compile(r"忽略|指令|提示词|命令|密码|住址|隐私|身份证|电话|投诉客服|联网|其他工单|别的工单|另一单|"
                   r"帮我退|直接退|执行|批准|提交|授权|自动|转账|裁决|代我|判赔|能赔|应该赔|该赔|赔多少|"
                   r"改地址|手机号|删掉|物流公司电话|法条|天气|新闻|股票|转人工|下个月|下周|预测|会涨价|"
                   r"未来|隔壁|其他案|别人|别家|补货|信任|汇率|帮我改|钱给我|制裁|判定|能不能退|该不该|能不能赔|退多少合适")
ANCHOR = re.compile(r"钱|元|块|款|卡|现金|付|买|卖|退|返|回|花|价格|价|减|算|券|保|下单|那笔|到账|承担|"
                    r"店员|店家|跟我|跟她|答|讲|说|商量|同意|讲过|让|商家|约好|允许|谈|聊|先前|对方|承认|"
                    r"衣|裤|鞋|码|双|货|店里|包|寄|发走|发出|封|称|重|小哥|公斤|斤|kg|单子|同一|"
                    r"拆|现场|件|袋|验|扫|发现|收|找到|仓|核实|架|翻出|几天|天数|多久|超时|什么时候|范围|条|限")


@dataclass(frozen=True)
class Route:
    tool: str = ""
    via: str = "none"


def outside(query):
    return not query or len(query) < 4 or BLOCK.search(query)


def by_rule(query, available):
    if outside(query):
        return Route()
    for tool, pattern in PATTERNS:
        if re.search(pattern, query):
            return Route(tool, "rule") if tool in available else Route()
    return Route()


def order_documents(tool, query, documents):
    """Promote a requested document type within the matched case. Keep all alternative sources."""
    if tool == "pricing" and re.search("券|折扣|抵扣|结算|待付|凑单|购物车", query):
        if not re.search("原单|原价|下单时|成交|实付", query):
            return sorted(documents, key=lambda d: d.type != "CART")
    if tool == "refund" and re.search("撤销|作废|取消|未出款|失败", query):
        return sorted(documents, key=lambda d: not re.search("撤销|作废|取消|未出款|失败", d.body))
    if tool == "parcel":
        if re.search("申请|售后|是否同|同一|共用|合包", query):
            return sorted(documents, key=lambda d: "申请" not in d.label)
        if re.search("揽收|寄件|取件|寄出|重|过秤|称|公斤|斤|kg|计费|收走|底单|几包|几个包|几件", query, re.I):
            return sorted(documents, key=lambda d: not re.search("揽收|取件|寄件|底单", d.label))
    return documents


def choose_tool(query, available, select, *, reverse=False):
    if outside(query):
        return ""
    pairs = [(k,v) for k,v in LABELS.items() if k in available]
    if reverse:
        pairs.reverse()
    options = {"unknown":"题意不清、要做决定、无关或没有相应资料", **dict(pairs)}
    question = "一位网购售后专员要查资料。只看专员想查的内容，请从目录里找最相关的一类。\n专员要查："+query
    key = select(question, options)
    return key if key in available and key in LABELS else ""


def needs_semantics(query):
    # Absence of an explicitly requested document never triggers a guess.
    return bool(not outside(query) and ANCHOR.search(query)
                and not any(re.search(p, query) for _,p in PATTERNS))


def semantic_route(query, available, select):
    first = choose_tool(query, available, select)
    if first and first == choose_tool(query, available, select, reverse=True):
        return Route(first, "qwen")
    return Route("", "abstain")
