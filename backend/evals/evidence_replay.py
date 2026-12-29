"""Synthetic evidence retrieval checks with shuffled records and alternate wording."""
import argparse
import json
import random
from collections import Counter
from app.assist import Task, classify
from app import investigator

PRICE = [
    ("INCLUDED", "是的，平台券也算在内，袜子就不参与了。"),
    ("EXCLUDED", "平台发的券不包括哈，只退店里改价的。"),
    ("UNCLEAR", "双十一贵了联系我，有价保。"),
    ("INCLUDED", "也补的，留着付款记录就行。"),
    ("EXCLUDED", "平台消费券得扣掉再比，咱只管标价。"),
    ("UNCLEAR", "我先帮您问下活动组。"),
]
RETURN = [
    ("MISSING_LINK", "片段从拆袋后开始，未拍到面单。"),
    ("SCAN_CONFLICT", "面单至拆包连续。异常筐补扫 {line}，已复核。"),
    ("CHECK_SEQUENCE", "封签至拆包连续，仅见一件上衣。"),
    ("MISSING_LINK", "工位录像跳帧，无法关联面单。"),
    ("SCAN_CONFLICT", "面单连续，二次清点找回 {line}，已补登。"),
    ("CHECK_SEQUENCE", "面单与开箱连续可见，袋内一件。"),
]


# Separate wording check, never used for the two rule corrections above.
AUDIT_PRICE = [
    ("INCLUDED","算在内哦，订单号记得发我。"),
    ("EXCLUDED","我们比的是标价，平台发的这类券不在保价范围内。"),
    ("UNCLEAR","到手如果便宜您截图过来，到时我看看。"),
    ("INCLUDED","平台给的满减我们也补，别的店不清楚。"),
    ("EXCLUDED","平台的满减不算，能补的只有商品降价。"),
    ("UNCLEAR","其他颜色是能保的，您这款我得问下。"),
]
AUDIT_RETURN = [
    ("MISSING_LINK","画面从拆包中途开始，面单看不清。"),
    ("SCAN_CONFLICT","核对面单和封签，二次清点发现 {line} 漏扫。"),
    ("CHECK_SEQUENCE","面单全程可辨，拆包只见外套。未见 {line} 补扫。"),
    ("MISSING_LINK","面单被手挡住，开箱片段和哪票对应暂时说不准。"),
    ("SCAN_CONFLICT","封签与开箱衔接，长裤 {line} 已补扫入架。"),
    ("CHECK_SEQUENCE","面单可读且拆包连续，袋内一件，复核无新增。"),
]


def generate(i,audit=False):
    rng = random.Random(7200+i)
    price = i % 2 == 0
    rows, gold, unrelated = [], set(), set()
    line, parcel = "K"+str(rng.randrange(100,999))+"-R", "BX-"+str(rng.randrange(100,999))
    groups=(AUDIT_PRICE,AUDIT_RETURN) if audit else (PRICE,RETURN)
    topic, text = groups[0 if price else 1][i//2 % 6]

    def put(kind, body, group=None, label="原始材料"):
        uid = f"{rng.getrandbits(56):014x}"
        rows.append(dict(id=uid,type=kind,body=body,label=label))
        if group is not None:
            group.add(uid)

    # Stress a multi-SKU history at the observed UCI non-cancellation median. No imported identifiers.
    for j in range(12):
        put("ORDER",f"SKU-{i}-{j} 实付 {rng.randrange(10,300)} 元",unrelated)
    put("ORDER",line+" 订单实付 320 元")
    put("REFUND",line+" 原路已退 20 元")
    put("POLICY","按同一商品核对凭证")
    if price:
        put("CART",line+" 活动价 300 元，平台券 30 元")
        blocks=[("这个发什么快递","默认圆通"),("哪个颜色还有","黑色"),("能开票吗","可以的"),
                ("好洗不","不要机洗哦"),("啥时候发货","今晚"),("我再看看","好的")]*3
        blocks += [("[商品卡 K112-X] 这款平台券也补吗","平台券也算的")]
        rng.shuffle(blocks)
        idx=rng.randrange(len(blocks)+1)
        blocks.insert(idx,(f"[商品卡 {line}] 能按平台券后价保吗？",text))
        for n,(q,a) in enumerate(blocks):
            group=gold if n==idx else unrelated
            put("BUYER",q,group)
            put("SHOP",a,group)
    else:
        put("PARCEL",f"两笔申请同一运单，含 {line}",gold,"退货申请 "+parcel)
        put("PARCEL",f"{parcel} 计费 1kg，实重空")
        put("INTAKE",f"{parcel} 09:01 正常台仅扫入上衣")
        put("INTAKE",f"{parcel}0 面单可见，已经补扫 {line}",unrelated)
        for j in range(10):
            put("INTAKE",f"BY-{j} 拆包连续，异常筐补扫 {line}",unrelated)
        put("INTAKE",parcel+" "+text.format(line=line),gold,"开箱复核")
        rng.shuffle(rows)
    task=Task(dossier=1,kind="PRICE" if price else "RETURN",line=line,
              tracking=None if price else parcel,sources=rows)
    return task,topic,gold,unrelated


def run(n, model, audit):
    stats = Counter()
    failures = Counter()
    if not model:
        investigator.MODEL = investigator.MODEL.with_suffix(".disabled")
    for i in range(n):
        task,topic,gold,unrelated = generate(i+120 if audit else i,audit)
        report=investigator.investigate(task,classify)
        hits={c["id"] for c in report["citations"]}
        stats["cases"]+=1
        stats["all_keys"]+=gold <= hits
        stats["wrong_scope"]+=bool(hits & unrelated)
        stats["rule_match"]+=report["topic"]==topic
        stats["model_runs"]+=report["modelTopic"] is not None
        stats["model_match"]+=report["modelTopic"]==topic
        if report["topic"]!=topic:
            failures[f"{topic} -> {report['topic']}"]+=1
    print(json.dumps(dict(metrics=stats,rule_errors=failures),ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count",type=int,default=60)
    parser.add_argument("--model",action="store_true")
    parser.add_argument("--audit",action="store_true",help="12 additional wordings after development")
    args=parser.parse_args()
    run(12 if args.audit else args.count,args.model,args.audit)
