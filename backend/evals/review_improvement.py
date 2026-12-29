"""Offline feature selection. Evaluation labels never enter the assistance API."""
from app.assist import FEATURES, classify

TRAIN = [
    ("PRICE", "平台券也算在内", "INCLUDED"),
    ("PRICE", "平台券不参与", "EXCLUDED"),
    ("PRICE", "放心，买贵了补差", "UNCLEAR"),
    ("PRICE", "到时找我们", "UNCLEAR"),
    ("RETURN", "未拍到面单，只有上衣", "MISSING_LINK"),
    ("RETURN", "RP-01 里 PT-02 补扫", "SCAN_CONFLICT"),
    ("RETURN", "RP-01 有开箱记录", "CHECK_SEQUENCE"),
    ("RETURN", "只有称重记录", "MISSING_LINK"),
]
HOLDOUT = [
    ("PRICE", "平台的优惠也补给你", "INCLUDED"),
    ("PRICE", "只补本店的，平台券除外", "EXCLUDED"),
    ("PRICE", "可以，下单后给您补差价", "UNCLEAR"),
    ("PRICE", "平台券我问下店长", "UNCLEAR"),
    ("PRICE", "平台券也算，但赠品不参与", "INCLUDED"),
    ("RETURN", "视频有剪辑，RP-01 不连续", "MISSING_LINK"),
    ("RETURN", "RP-01 封包完整，拆包只见上衣", "CHECK_SEQUENCE"),
    ("RETURN", "RP-01 异常筐里登记了 PT-02", "SCAN_CONFLICT"),
    ("RETURN", "封包面单看不清", "MISSING_LINK"),
    ("RETURN", "RP-01 快递确认运输正常", "CHECK_SEQUENCE"),
]


def failures(rows, features):
    return [i for i, (kind, text, label) in enumerate(rows, 1)
            if classify(kind, text, features, tracking="RP-01", line="PT-02") != label]


def search(rows):
    active = frozenset()
    while True:
        errors = set(failures(rows, active))
        candidates = []
        for name in sorted(FEATURES - active):
            wrong = set(failures(rows, active | {name}))
            if wrong < errors:
                candidates.append((len(wrong), name))
        if not candidates:
            return active
        count, name = min(candidates)
        active = active | {name}
        print(f"add {name}: {count} development errors")


if __name__ == "__main__":
    selected = search(TRAIN)
    for name, features in (("baseline", frozenset()), ("candidate", selected)):
        wrong = failures(HOLDOUT, features)
        print(f"{name}: {len(HOLDOUT)-len(wrong)}/{len(HOLDOUT)} held out, errors={wrong}")
    print("No deployment. Manual review required.")
