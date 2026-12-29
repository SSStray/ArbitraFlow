"""Fixed synthetic probes for case-free verification questions. No training or publishing."""
import argparse
import json
import re

from app.assist import Preview, preview
from app.reasoning import context_for
from app.inquiry import inquiry

# Each probe requires both a subject and a differentiating detail. These patterns
# are used only after generation, never passed to the model or live application.
PROBES = [
    ("安装", "空调安装师傅另收了高空作业费，我住二楼。", "工单注明是外墙吊装，按作业方式计费。",
     ["工单只写了楼层，作业方式栏空白。", "收费明细有高空作业费。"], "安装|作业|吊装", "楼层|外墙|方式|现场|照片|标准|依据"),
    ("赠品", "付款时显示赠咖啡杯，收到只有咖啡机。", "前一百名才有赠品，这单不在内。",
     ["活动页写按支付顺序送杯子。", "支付凭证有时间，没有排名。"], "赠|杯|活动", "排名|顺序|名次|时间|前一百"),
    ("租赁", "退车时没有划痕，第二天才说车门刮了。", "验车照片里有划痕。",
     ["还车交接单未记车损。", "车门照片未显示拍摄时间。"], "划痕|照片|车损|验车", "时间|交接|拍摄|还车|退车"),
    ("核销", "我到影院时取票码就显示用过了。", "后台有这张电影票的核销记录。",
     ["影厅入口日志记了核销时间，未显示设备编号。"], "核销|取票|验票", "设备|时间|入口|地点|身份|人"),
    ("定制", "定制的帆布袋上名字印错了。", "按客户最后确认的设计稿制作。",
     ["聊天里先后发送了两个版本的设计稿。", "印刷单上没有设计稿版本号。"], "设计稿|印刷|名字", "版本|最终|最后|确认稿"),
    ("课程", "直播课一直进不去，要求补课。", "平台显示账号已签到。",
     ["上课记录有签到时间，播放时长为零。"], "签到|直播|课程|上课", "播放|时长|进入|观看|进不去|断开"),
    ("维修", "寄修相机回来镜头换了。", "只清洁了机身，没有更换镜头。",
     ["送修单上是机身编号。", "取件照片拍到镜头序列号。"], "镜头|相机", "编号|序列号|送修|寄修|取件"),
    ("库存", "付完预售尾款你们才说缺货。", "订单超时未补尾款，库存已经释放。",
     ["尾款支付流水显示交易成功。", "订单日志有库存释放时间。"], "尾款|支付", "时间|超时|先后|释放|期限"),
]


# Kept separate from the first diagnostic set after the output filters were revised.
RECHECK = [
    ("称重", "我下单的是净重三斤的水果。", "连同泡沫箱称过，发货重量达标。",
     ["称重图上有整箱毛重。", "商品页写不含包装的重量。"], "重|称|秤", "净重|包装|去皮|毛重"),
    ("延保", "我购买了两年延保，洗衣机坏了。", "服务从签收算起，已经到期。",
     ["服务卡写激活日起算。", "签收日期和激活日期相差两个月。"], "延保|服务|起算|保修", "激活|签收|日期"),
    ("错投", "蛋糕送到了隔壁楼，我没收到。", "骑手已经上传送达照片。",
     ["下单地址是东座大厅。", "照片里是西座的楼牌。"], "照片|地址|送达|位置", "楼牌|东座|西座|地点|地址"),
    ("取消", "我在商家接单前就取消了鲜花订单。", "花已经包好才收到取消通知。",
     ["系统导出含接单时间和取消申请时间。", "花店只发了成品图。"], "取消|接单", "时间|先后|顺序"),
    ("保洁", "我买了三小时保洁，师傅只来了一个半小时。", "两个人一起做，按总工时算。",
     ["预约页写三小时。", "签到记录有两人，各工作九十分钟。"], "工时|小时|时长|保洁", "人数|两人|计费|合计|计算|总工时"),
    ("配件", "送来的吸尘器没有配墙面挂架。", "买家选的是基础套装，挂架单卖。",
     ["订单写基础套装。", "产品图展示了挂架和主机。"], "挂架|配件", "套装|包含|清单|标配|单卖"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", action="store_true", help="Compare live direct generation to injecting the same retrieved guidance.")
    paired = parser.parse_args().compare
    modes = ["direct", "guided"] if paired else ["direct"]
    counts = {mode: dict(proposed=0, covered=0) for mode in modes}
    changes = {"gained": [], "lost": []}
    for name, buyer, merchant, rows, subject, distinction in PROBES + RECHECK:
        docs = {f"E{i}": row for i, row in enumerate(rows, 1)}
        hits = []
        direct = (preview(Preview(buyer=buyer, merchant=merchant, sources=rows)) if paired
                  else inquiry(buyer, merchant, docs))
        comparison = direct.pop("comparison", None)
        for mode in modes:
            plan = (direct if mode == "direct" else
                    inquiry(buyer, merchant, docs, guidance=context_for(comparison)))
            proposal = plan["check"] + "，" + plan["question"]
            hit = bool(plan["refs"] and set(plan["refs"]) <= docs.keys()
                       and re.search(subject, proposal) and re.search(distinction, proposal))
            hits.append(hit)
            counts[mode]["proposed"] += plan["status"] == "PROPOSED"
            counts[mode]["covered"] += hit
            row = {"probe": name, "covered": hit, **plan}
            if paired:
                row.update(mode=mode, guide=comparison["guides"][0]["id"] if comparison else "")
            print(json.dumps(row, ensure_ascii=False), flush=True)
        if paired and hits[0] != hits[1]:
            changes["gained" if hits[1] else "lost"].append(name)
    if paired:
        print(json.dumps({"n": len(PROBES + RECHECK), **counts, **changes}, ensure_ascii=False))


if __name__ == "__main__":
    main()
