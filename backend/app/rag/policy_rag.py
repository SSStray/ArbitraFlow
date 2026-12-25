"""Small versioned policy corpus. Character bigrams avoid a segmentation dependency."""

import itertools
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date

import numpy as np


@dataclass(frozen=True)
class Clause:
    id: str
    text: str
    effective_date: date
    end: date | None = None


CURRENT = {
    "FRESH": "生鲜水果腐坏、发霉、变质或化冻，签收后及时留存开箱照片，按受损比例退款。",
    "COLD": "冷链运输断温需核对温控记录、冰袋状态及签收时间。",
    "PART": "电子产品缺配件、少件漏发，核实装箱清单和开箱记录后补寄或退差价。",
    "SIZE": "服装尺码、尺寸不符，对比商品页尺码表与实测照片，可换货或退货。",
    "DAMAGE": "包裹外包装破损、商品碎裂损坏，核对签收验货与照片，按受损价值处理。",
    "SIGN": "未收到货、虚假签收或冒签，调取签收底单、配送定位和授权代收证明。",
    "WEIGHT": "快递称重重量差异、空包或短少，复核揽收、中转与派送重量和封签。",
    "AUTH": "涉嫌假货或仿冒，要求提供品牌授权、购买凭证和可核验鉴定意见。",
    "REFUSAL": "商家拒绝售后、拒绝退货，检查申请时效和商家拒绝理由后人工介入。",
    "LATE": "超时发货、延迟送达需核对承诺日期与物流揽收时间，排除不可抗力。",
    "WRONG": "发错货、颜色型号不符，核实订单规格和实收标签，卖方承担合理换货运费。",
    "WARRANTY": "电子设备无法开机、故障或质量问题，核对序列号、检测报告与保修期。",
    "RETURN": "七天无理由退货须商品完好，核实签收日期、包装和适用范围。",
    "CUSTOM": "定制刻字和个性化商品不适用普通无理由退货，质量问题另行处理。",
    "FREIGHT": "退货运费争议，核对寄回凭证、责任归属和运费险赔付，避免重复补偿。",
    "PRICE": "促销价格保护与差价申请，核对活动范围、实际支付和申请期限。",
    "EXPIRY": "食品过期、临期未披露，核实生产批次、保质期和交易时间。",
    "INSTALL": "安装服务缺失或安装损坏，核验预约记录、工单与服务前后照片。",
    "LOST": "物流停滞或丢件，核对承运商查件结果并确认未妥投后补发或退款。",
    "RETURN_LOST": "退货寄回后商家称未收到，核对退件单号、仓库签收和入库记录。",
    "GIFT": "赠品漏发核实订单活动资格和库存条款，优先补寄。",
    "USED": "二手翻新机与全新描述不符，核验激活记录与序列号，必要时鉴定。",
    "LEAK": "液体渗漏、瓶盖松动，核对密封及外箱状态，按实际损失补偿。",
    "INVOICE": "发票抬头、金额错误可要求核实订单并重开，发票不单独证明损失。",
    "LIMIT": "退款金额不得超过订单实付金额，扣除已退部分，所有执行须人工批准。",
    "TIMEOUT": "商家或买家逾期未答复可冻结现有材料，不推定超时方承担全部责任。",
    "CONFLICT": "证据冲突、缺失、时间倒置或运单不符须补证核验，不宜直接认定责任。",
}
CUTOFF = date(2025, 1, 1)
CORPUS = [Clause(k + "-v2", v, CUTOFF) for k, v in CURRENT.items()] + [
    Clause(
        k + "-v1",
        CURRENT[k].split("，")[0] + "，适用旧版简易赔付流程。",
        date(2020, 1, 1),
        CUTOFF,
    )
    for k in list(CURRENT)[:12]
]


def tokens(text):
    chars = re.findall(r"[\u4e00-\u9fff]|[a-z0-9]+", text.lower())
    return Counter(chars + [a + b for a, b in itertools.pairwise(chars)])


class PolicyHybridRAG:
    def __init__(self, corpus=CORPUS):
        self.corpus = tuple(corpus)
        rows = [tokens(c.text) for c in corpus]
        self.words = sorted(set().union(*rows))
        tf = np.array([[r[w] for w in self.words] for r in rows], dtype=float)
        df = (tf > 0).sum(0)
        self.idf = np.log((len(rows) + 1) / (df + 1)) + 1
        lengths = tf.sum(1, keepdims=True)
        self.bm25 = (
            np.log1p((len(rows) - df + 0.5) / (df + 0.5))
            * tf
            * 2.5
            / (tf + 1.5 * (0.25 + 0.75 * lengths / lengths.mean()))
        )
        # Left singular vectors via the smaller document Gram matrix.
        tfidf = tf * self.idf
        u, s, _ = np.linalg.svd(tfidf @ tfidf.T, full_matrices=False)
        u = u[:, : min(16, len(rows))]
        self.project = tfidf.T @ u / np.sqrt(np.maximum(s[: u.shape[1]], 1e-10))
        dense = tfidf @ self.project
        self.dense = dense / np.maximum(
            np.linalg.norm(dense, axis=1, keepdims=True), 1e-10
        )

    def search(self, query, *, as_of=None, active_only=True, k=4, mode="hybrid"):
        day = as_of or date.today()
        valid = [
            i
            for i, c in enumerate(self.corpus)
            if c.effective_date <= day
            and (not active_only or c.end is None or day < c.end)
        ]
        terms = tokens(query)
        q = np.array([terms[w] for w in self.words], dtype=float)
        sparse = self.bm25 @ q
        dense = self.dense @ ((q * self.idf) @ self.project)
        scores = {i: 0.0 for i in valid}
        for ranking in {"hybrid": [sparse, dense], "bm25": [sparse], "dense": [dense]}[
            mode
        ]:
            for rank, i in enumerate(sorted(valid, key=lambda i: -ranking[i]), 1):
                scores[i] += 1 / (60 + rank)
        return [self.corpus[i] for i in sorted(valid, key=lambda i: -scores[i])[:k]]
