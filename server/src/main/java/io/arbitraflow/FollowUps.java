package io.arbitraflow;

import java.util.*;

/** Deterministic simulator, independent of the recommendation and of the scoring key. */
final class FollowUps {
    record Round(String id, String target, String question, String reply, int version) {}
    record Answer(String text, Set<String> covered) {}
    record Cue(String field,String state,String source) {}
    private FollowUps() {}

    static List<Round> rounds(List<CaseBook.Event> events) {
        var result=new ArrayList<Round>();
        String pending="";
        for(var event:events) {
            if(event.kind().equals("REQUEST"))pending=event.body();
            if(event.kind().equals("REPLY")) {
                int version=result.size()+2;
                // Keep the original first-reply anchor. Subsequent rounds have independent provenance.
                String id=version==2?"SUPPLEMENT":"SUPPLEMENT-"+version;
                result.add(new Round(id,event.audience(),pending,event.body(),version));
                pending="";
            }
        }
        return List.copyOf(result);
    }

    private static boolean has(String text,String pattern) {
        return java.util.regex.Pattern.compile(pattern).matcher(text).find();
    }

    static Answer answer(Scenarios.Sample sample,String target,String question,List<Round> prior) {
        var q=question.replaceAll("\\s+","");
        if(target.equals("BUYER")) {
            boolean specific=has(q,sample.price()!=null?"承诺|售前|保价|客服|价保|完整对话|整屏":"揽收|称重|实重|封包|打包|寄件|装袋");
            return specific?new Answer(sample.buyerReply(),Set.of("BUYER_PROOF"))
                :new Answer("我之前说的就是这个订单，还要我补哪一项呢？",Set.of());
        }
        if(sample.price()!=null) {
            if(Scenarios.DISPUTED.contains(sample.code()) && !has(q,"登记|工单|审批|活动组"))
                return new Answer("价保系统显示已完结，您说的是哪张单？",Set.of());
            if(has(q,"券|满减|红包|平台优惠") && has(q,"活动|补差|价保|保价|承诺|条款|规则|范围|页面|登记|审批"))
                return new Answer(sample.merchantReply(),Set.of("SCOPE"));
            return new Answer("这单系统已处理过价保，您具体需要核对哪一项活动？",Set.of());
        }
        boolean link=has(q,"面单|运单|交接|封签") && has(q,"拆包|开箱|开袋|连续|关联|原片|录像");
        boolean scan=has(q,"异常筐|补扫|漏扫|漏登|二次清点|复点|补登") && has(q,"裤|PT-02|条码|包裹|RP-01");
        if(link&&scan)return new Answer(sample.merchantReply(),Set.of("LINK","SCAN"));
        if(scan && prior.stream().anyMatch(r->r.target().equals("MERCHANT") && r.reply().contains("从面单连续看到开袋")))
            return new Answer(sample.merchantReply(),Set.of("SCAN"));
        if(link)return new Answer("RP-01 原片已调出，10:07:41 可从面单连续看到开袋。异常筐由复核岗另行登记。",Set.of("LINK"));
        if(scan)return new Answer("台位回复，需要先核对 RP-01 面单与拆包录像的对应关系，暂时无法单独确认补扫归属。",Set.of());
        return new Answer("退货已经签收，常规入库台账只有一件上衣。请说明要核对的具体记录。",Set.of());
    }

    // Highlight mentions in already received replies, never the simulator's "covered"
    // scoring fields. A mention is a reading aid and does not establish entitlement.
    static List<Cue> cues(Scenarios.Sample sample,List<Round> history) {
        if(history.isEmpty())return List.of();
        var facts=new LinkedHashMap<String,Cue>();
        var fields=sample.price()==null?List.of("LINK","SCAN"):List.of("SCOPE");
        for(var field:fields)facts.put(field,new Cue(field,"OPEN",""));
        for(var r:history) {
            if(!r.target.equals("MERCHANT"))continue;
            String s=r.reply;
            if(sample.price()!=null) {
                if(has(s,"活动页|平台券|优惠券|满减|红包"))
                    facts.put("SCOPE",new Cue("SCOPE",has(s,"未确认|问一下|等回复|要看|核实中")?"PENDING":"MENTION",r.id));
                continue;
            }
            var ids=Arrays.asList(s.split("[^A-Za-z0-9_-]+"));
            if(!ids.contains(sample.tracking()))continue;
            if(has(s,"面单|封签|运单") && has(s,"拆包|开箱|开袋|原片|开封|录像")) {
                boolean linked=has(s,"连续|同镜") && !has(s,"不连续|未确认|无法|看不清|没拍|缺失|调取中|需要|遮挡");
                facts.put("LINK",new Cue("LINK",linked?"MENTION":"PENDING",r.id));
            }
            if(ids.contains(sample.disputedLine()) && has(s,"补扫|漏扫|补登|复点|异常筐|暂记")) {
                String state=has(s,"误绑|撤销|撤回|作废|串包")?"REVOKED":
                    has(s,"暂记|未确认|无法|需要|待查|待核实|没回复|已申请|未见")?"PENDING":"MENTION";
                facts.put("SCAN",new Cue("SCAN",state,r.id));
            }
        }
        return List.copyOf(facts.values());
    }

    static boolean validBasis(Scenarios.Sample sample,Round round) {
        if(!round.target().equals("MERCHANT"))return false;
        if(sample.price()!=null && Scenarios.DISPUTED.contains(sample.code()))
            return round.reply().contains(sample.disputedLine()) && has(round.reply(),"平台券也补|平台券也算")
                && !has(round.reply(),"待|未确认|不补|不算|撤回");
        if(sample.price()!=null)return has(round.reply(),"券|满减|红包|平台优惠");
        var tokens=Arrays.asList(round.reply().split("[^A-Za-z0-9_-]+"));
        return tokens.contains(sample.tracking()) && tokens.contains(sample.disputedLine())
            && has(round.reply(),"补扫|补登|复点") && has(round.reply(),"已入账|核实|确认漏扫|已入架|与上衣同包|复核为漏扫")
            && !has(round.reply(),"未确认|无法|不确定|撤销|误绑|撤回|串包|暂记|待核实|未见|未入账|待查|需要|未核实|不连续");
    }
}
