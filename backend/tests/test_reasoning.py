from app.assist import Task, ReviewedGroup
from app.deliberation import deliberate
from app.reasoning import compare, context_for, retrieve


def case(rows, kind="RETURN", history=(), select=lambda q, opts: next(iter(opts))):
    sources = [dict(id=f"z{i}", type=t, label="拆包" if t == "INTAKE" else t, body=v)
               for i, (t, v) in enumerate(rows)]
    task = Task(dossier=1, kind=kind, sources=sources, line="AB-11",
                tracking="BOX-42" if kind == "RETURN" else None)
    buyer, merchant = ("两件一起寄回了", "只查到一件") if task.tracking else ("下单前问过优惠", "价保已经退了")
    info = deliberate(task, buyer, merchant, select=None)
    ids = {i for group in info["refs"].values() for i in group}
    docs = {row.id:row.body for row in task.sources if row.id in ids}
    result = compare(buyer, merchant, docs, task, info["refs"], history, select)
    for key in ("buyer", "merchant", "gaps", "promoted"):
        assert set(result[key]) <= ids
    return result


def test_flipping_one_answer_changes_direction_without_decision():
    rows = [("BUYER", "[商品卡 AB-11] 价保包含平台券吗？")]
    for reply, state in [("系统少退的请先登记。","GAP"), ("平台券也补","BUYER_LEAD"), ("平台券不算","MERCHANT_LEAD")]:
        plan = case(rows+[("SHOP",reply)],"PRICE")
        assert plan["state"] == state
        assert all(g["id"].startswith("P-") for g in plan["guides"])
        assert not {"amount","decision","authorization"} & plan.keys()
    conflict = case(rows+[("SHOP","平台券也补"),("SHOP","之前看错了，平台券不算。")],"PRICE")
    assert conflict["state"] == "CONFLICT" and "z2" in conflict["gaps"]


def test_a_question_or_qualification_is_not_a_promise():
    for reply in ("您是问平台券也补吗？", "如果审批通过，平台券也补。", "没说平台券也算", "AC-12 平台券也补"):
        rows = [("BUYER", "[商品卡 AB-11] 价保包含平台券吗？"), ("SHOP", reply)]
        assert case(rows, "PRICE")["state"] == "GAP"


def test_critical_gap_beats_weight_even_if_the_model_wants_another_topic():
    calls = []

    def choose_weight(_, choices):
        calls.append(set(choices))
        return "R-WEIGHT"

    plan = case([("INTAKE", "面单 BOX-42 拆包画面断档"),
                 ("PARCEL", "BOX-42 计费重为一公斤，揽收实重未录入")], select=choose_weight)
    assert calls == [{"R-LINK", "R-SCAN"}]
    assert plan["via"] == "RETRIEVAL" and plan["gaps"][0] == "z0"
    assert plan["guides"][0]["id"] != "R-WEIGHT"


def test_linked_supplement_changes_theory_and_reversal_preempts_it():
    first = [("PARCEL","BOX-42 两笔 AB-11 同一运单"),("INTAKE","面单 BOX-42 画面缺失，归属待查")]
    second = first + [("MERCHANT_NOTE","面单 BOX-42 到拆包连续，补扫 AB-11 与上衣同包。")]
    assert case(first)["state"] == "GAP"
    for line in ("同包吗？", "非同包", "同包但画面中断"):
        note = ("MERCHANT_NOTE", "面单 BOX-42 到拆包连续，补扫 AB-11 与上衣" + line)
        assert case(first+[note])["state"] == "GAP"
    linked = case(second)
    assert linked["state"] == "BUYER_LEAD" and "z2" in linked["buyer"]
    revoked = case(second+[("INTAKE","BOX-42 AB-11 补扫已撤销")])
    assert revoked["state"] == "CONFLICT" and "z3" in revoked["gaps"]
    assert "z2" not in revoked["buyer"]
    assert case(first+[("INTAKE","面单 BOX-420 到拆包连续，补扫 AB-11 与上衣同包。")])["state"] == "GAP"


def test_only_reviewed_similar_group_can_promote_current_source():
    row = "BOX-42 拆包画面缺失，已申请异常筐复点"
    entry = ReviewedGroup(id="H0",query="补扫是否被撤销或更正？",rows=[row])
    plan = case([("INTAKE",row)],history=[entry])
    assert plan["promoted"] == ["z0"] and plan["history"] == "H0"
    assert entry.query in context_for(plan,[entry])
    longer = ReviewedGroup(id="H1", query=entry.query, rows=[row, "另一条补扫记录已撤销"])
    assert case([("INTAKE", row)], history=[longer])["promoted"] == []
    assert case([("INTAKE","BOX-42 资料签收")],history=[entry])["history"] == ""


def test_sentence_fragments_do_not_retrieve_event_timing():
    guides = retrieve("ANY", "买家选的是基础套装，配件单卖", "", set())
    assert [guide["id"] for guide in guides] == ["G-VERSION"]


def test_user_input_has_no_verified_side_and_selection_is_bounded():
    docs = {"E1":"客户提供两个设计稿版本", "E2":"双方确认时间未显示"}
    plan = compare("设计稿印错了", "按合同确认制作", docs, select=lambda *args: "PAY")
    assert plan["state"] == "UNVERIFIED" and plan["via"] == "RETRIEVAL"
    assert plan["gaps"] == ["E2"] and all(g["id"].startswith("G-") for g in plan["guides"])
    assert retrieve("ANY", "空", "", set())[0]["id"] == "G-ORIGINAL"
    assert len(set(x["id"] for x in plan["guides"])) == len(plan["guides"])
