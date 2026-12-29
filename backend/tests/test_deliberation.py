from app.assist import Task
from app.deliberation import deliberate


def review(rows, price=False, select=lambda q, options: "BOTH"):
    task = Task(kind="PRICE" if price else "RETURN", dossier=2,
                line="R42-BW" if price else "PT-02", tracking=None if price else "RP-01",
                sources=[dict(type=t, label=label, body=b, id=str(i)) for i, (t, label, b) in enumerate(rows)])
    result = deliberate(task, "买家说法", "商家说法", select)
    assert set(result) == {"step", "focus", "refs", "dossier"}
    return result


BASE = [("POLICY", "约定", "按实核验"), ("REFUND", "已退", "RP-01 上衣原路已退，PT-02 未退。")]
TRACE = ("MERCHANT_NOTE", "补证", "面单 RP-01 到拆包连续，补扫 PT-02 与上衣同包。")


def test_order_sensitive_model_abstains_without_weakening_checks():
    calls = []

    def first(question, options):
        calls.append(question)
        return next(iter(options))

    result = review(BASE + [("INTAKE", "复核", "RP-01 异常筐暂记 PT-02，画面缺失。")], select=first)
    assert calls[0].index("买家说法") < calls[0].index("商家说法")
    assert calls[1].index("买家说法") > calls[1].index("商家说法")
    assert result["focus"] == "UNCLEAR"
    assert result["step"] == "ASK_MERCHANT"
    assert result["refs"]["gap"] == ["2"]


def test_warehouse_trace_can_change_advice_but_can_be_retracted():
    for text in ("面单 RP-010 到拆包连续，补扫 PT-02 与上衣同包。",
                 "面单 RP-01 到拆包连续，补扫 PT-020 与上衣同包。",
                 "面单 RP-01 到拆包连续，暂记补扫 PT-02 与上衣同包。"):
        assert "trace" not in review(BASE + [("MERCHANT_NOTE", "", text)])["refs"]
    assert "trace" not in review(BASE + [("BUYER_NOTE", "", TRACE[-1])])["refs"]
    assert review(BASE + [TRACE])["step"] == "VERIFY"
    result = review(BASE + [TRACE, ("INTAKE", "撤销", "RP-01 PT-02 补扫误绑")])
    assert result["step"] == "ESCALATE"
    assert result["refs"]["reversal"] == ["3"]
    assert "trace" not in result["refs"]


def test_after_sales_and_different_item_are_not_a_promise():
    docs = [BASE[0], ("REFUND", "", "R42-BW 原路退回成功"),
            ("BUYER", "20:12", "R42-BW 平台券也算吗？"), ("SHOP", "客服", "先登记再审核"),
            ("BUYER", "售后", "R42-BW 平台券也算"), ("SHOP", "售后", "对的"),
            ("SHOP", "旧款", "R42-GY 平台券也算。")]
    result = review(docs, True)
    assert result["refs"]["exchange"] == ["2", "3"]
    assert result["refs"]["other"] == ["6"]
    assert result["step"] == "ASK_MERCHANT"
    docs.append(("MERCHANT_NOTE", "补证", "R42-BW 有登记单，审批结果待查"))
    assert review(docs, True)["step"] == "ASK_BUYER"
    docs.append(("BUYER_NOTE", "补证", "只有这张整屏了"))
    assert review(docs, True)["step"] == "ESCALATE"


def test_model_failure_still_permits_manual_check():
    def fail(*_):
        raise RuntimeError("model unavailable")

    assert review(BASE, select=fail)["focus"] == "OFFLINE"
    assert review(BASE)["focus"] == "BOTH"
