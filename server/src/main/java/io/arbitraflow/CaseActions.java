package io.arbitraflow;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import static io.arbitraflow.Problem.check;

@Service
class CaseActions {
    record Request(long version,long dossier,String target,String text,String reason,String result,
                   String lineId,Long amountFen,boolean confirmed,List<String> refs,boolean secondReview) {}
    private final CaseBook book;
    private final ObjectMapper json;
    private final Settlements settlements;

    CaseActions(CaseBook book,ObjectMapper json,Settlements settlements) {
        this.book=book;this.json=json;this.settlements=settlements;
    }

    @Bean ApplicationRunner scenarios(CaseActions service) {
        return args -> service.seed();
    }

    @Transactional
    public void seed() {
        // Fill missing practice scenarios once. Existing timestamps and decisions stay intact.
        var present=new HashSet<String>();
        book.list().forEach(t->present.add(t.scenario()));
        var intake=new ArrayList<>(Scenarios.DISPUTED);
        intake.addAll(Scenarios.COMPLEX);
        intake.addAll(Scenarios.CODES);
        long now=book.clock.millis();
        for(int i=0;i<intake.size();i++) {
            String code=intake.get(i);
            if(!present.contains(code))book.create(code,now-(115L-8L*i)*60_000L);
        }
    }

    @Transactional
    public CaseBook.Detail create(String code) {
        check(!Scenarios.TESTS.contains(code),404,"没有这个回放样例");
        return book.detail(book.create(code));
    }

    @Transactional(rollbackFor=Exception.class)
    public CaseBook.Detail submit(Accounts.User user,String id,String action,String key,Request req)
            throws Exception {
        check(key.matches("[A-Za-z0-9_-]{1,128}"),422,"请提供有效的幂等键");
        var ticket=book.get(id,true);
        check(!ticket.state().startsWith("TEST"),403,"测评工单禁止执行正式操作");
        String hash=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(
            (action+"|"+json.writeValueAsString(req)).getBytes(StandardCharsets.UTF_8)));
        var cached=book.db.queryForList(
            "SELECT fingerprint,response FROM af_requests WHERE case_id=? AND actor=? AND request_key=?",
            id,user.id(),key);
        if(!cached.isEmpty()) {
            check(hash.equals(cached.getFirst().get("fingerprint")),409,"同一请求标识不能更换内容");
            return json.readValue(cached.getFirst().get("response").toString(),CaseBook.Detail.class);
        }
        check(ticket.version()==req.version && ticket.dossier()==req.dossier,409,"材料或工单已更新，请刷新后重新核对");
        var sample=Scenarios.get(ticket.scenario());
        String actor=user.id();
        switch(action) {
            case "claim" -> {
                check(Set.of("OPEN","ESCALATED").contains(ticket.state()),409,"该单已领取");
                check(!ticket.senior() || user.senior(),403,"请由专员接手");
                book.db.update("UPDATE af_cases SET owner_id=? WHERE id=?",actor,id);
                book.move(id,"REVIEW");
                book.event(id,actor,"CLAIM","INTERNAL","领取工单");
            }
            case "send-back" -> {
                check(ticket.state().equals("APPROVAL"),409,"没有待复核决定");
                check(user.senior() && !actor.equals(ticket.owner()),403,"需其他专员复核");
                int changed=book.db.update("""
                    UPDATE af_decisions SET result=CASE WHEN result='DENY' THEN 'DENY' ELSE 'RETURNED' END
                    WHERE case_id=? AND result IN ('GRANT','DENY')
                    AND NOT EXISTS (SELECT 1 FROM af_orders WHERE decision_id=af_decisions.id)
                    """,id);
                check(changed==1,409,"该决定不可退回");
                book.move(id,"REVIEW");
                book.event(id,actor,"SEND_BACK","INTERNAL",required(req.reason));
            }
            case "approve" -> {
                check(ticket.state().equals("APPROVAL"),409,"没有待复核决定");
                check(user.senior() && !actor.equals(ticket.owner()),403,"需其他专员复核");
                var decision=book.db.queryForMap("SELECT result,evidence_refs,dossier FROM af_decisions WHERE case_id=?",id);
                check(((Number)decision.get("dossier")).longValue()==ticket.dossier(),409,"材料已更新");
                if("DENY".equals(decision.get("result"))) {
                    book.event(id,actor,"REVIEWED","INTERNAL","专员复核通过 · 维持原结果，无需执行");
                    book.move(id,"CLOSED");
                } else settlements.authorize(id,actor);
                // Independent review seals the cited synthetic material. No decision becomes a training label.
                var archive=reviewedEvidence(sample,ticket.dossier(),book.history(id),(String)decision.get("evidence_refs"));
                book.event(id,actor,"REVIEW_FILE","INTERNAL",json.writeValueAsString(archive));
            }
            case "renew" -> {
                check(ticket.state().equals("EXPIRED"),409,"授权尚未过期");
                check(user.senior() && !actor.equals(ticket.owner()),403,"需其他专员复核");
                settlements.authorize(id,actor);
            }
            case "replay" -> {
                check(actor.equals(ticket.owner()),403,"仅受理席位可回放");
                check(ticket.state().equals("WAITING"),409,"当前没有待补证请求");
                var target=ticket.pendingTarget();
                var history=book.history(id);
                var question=history.stream().filter(e->e.kind().equals("REQUEST")).reduce((a,b)->b).orElseThrow();
                var answer=FollowUps.answer(sample,target,question.body(),FollowUps.rounds(history));
                book.db.update("UPDATE af_cases SET dossier=dossier+1,pending_target=NULL,due_at=NULL WHERE id=?",id);
                book.move(id,"REVIEW");
                book.event(id,"demo:"+target,"REPLY",target,answer.text());
            }
            default -> {
                check(actor.equals(ticket.owner()),403,"请先领取本单");
                check(ticket.state().equals("REVIEW"),409,"当前不可审理");
                switch(action) {
                    case "transfer" -> {
                        check(!user.senior(),409,"已在专员席位");
                        book.db.update("UPDATE af_cases SET senior=true,owner_id=NULL WHERE id=?",id);
                        book.move(id,"ESCALATED");
                        book.event(id,actor,"TRANSFER","INTERNAL",required(req.reason));
                    }
                    case "evidence-requests" -> {
                        check("MERCHANT".equals(req.target)||"BUYER".equals(req.target),422,"补证对象无效");
                        book.db.update("UPDATE af_cases SET pending_target=?,due_at=? WHERE id=?",
                            req.target,book.clock.millis()+86_400_000L,id);
                        book.move(id,"WAITING");
                        book.event(id,actor,"REQUEST",req.target,required(req.text));
                    }
                    case "decisions" -> decide(user,ticket,sample,req);
                    default -> throw new Problem(404,"未知操作");
                }
            }
        }
        var result=book.detail(id);
        book.db.update("INSERT INTO af_requests(case_id,actor,request_key,fingerprint,response) VALUES(?,?,?,?,?)",
            id,actor,key,hash,json.writeValueAsString(result));
        return result;
    }

    record ReviewedEvidence(String kind,long dossier,String line,String tracking,String buyer,String merchant,
                            List<Scenarios.Source> cited) {}

    static ReviewedEvidence reviewedEvidence(Scenarios.Sample sample,long dossier,List<CaseBook.Event> history,String refs) {
        var selected=Set.copyOf(Arrays.asList(refs.split(",")));
        var cited=new ArrayList<Scenarios.Source>();
        sample.sources().stream().filter(s->selected.contains(s.id())).forEach(cited::add);
        for(var round:FollowUps.rounds(history))if(selected.contains(round.id()))
            cited.add(new Scenarios.Source(round.id(),"补证 v"+round.version(),round.reply(),round.target()+"_NOTE"));
        return new ReviewedEvidence(sample.price()==null?"RETURN":"PRICE",dossier,sample.disputedLine(),
            sample.tracking(),sample.buyer(),sample.merchant(),List.copyOf(cited));
    }

    void validateDecision(CaseBook.Ticket t,Scenarios.Sample sample,Request req) {
        String id=t.id();
        check(sample.disputedLine().equals(req.lineId),422,"不能操作其他商品行");
        var sources=new HashSet<>(sample.sources().stream().map(Scenarios.Source::id).toList());
        var rounds=FollowUps.rounds(book.history(id));
        for(var round:rounds)sources.add(round.id());
        check(req.refs!=null && !req.refs.isEmpty() && req.refs.size()<=sources.size()
            && new HashSet<>(req.refs).size()==req.refs.size() && sources.containsAll(req.refs)
            && req.refs.stream().anyMatch(ref->!ref.equals("POL")),422,"请引用本案的有效证据");
        boolean grant="GRANT".equals(req.result);
        check(grant || "DENY".equals(req.result),422,"请选择处理结果");
        long amount=req.amountFen==null?0:req.amountFen;
        if(grant) {
            check(req.confirmed,422,"请人工核实处理依据");
            check(sample.hasBasis(req.refs)
                || rounds.stream().anyMatch(r->req.refs.contains(r.id()) && FollowUps.validBasis(sample,r)),
                422,sample.price()!=null?"请引用同款价保问答的完整上下文，或有效商家补证":"请核实面单与开箱的关联、有效补扫记录，或引用完整商家补证");
            check(amount>0 && amount<=book.limit(id,sample,true),422,"本次金额超过可用额度或不是正数");
        } else check(amount==0,422,"维持原结果不能附带赔付金额");
        required(req.reason);
    }

    private void decide(Accounts.User user,CaseBook.Ticket t,Scenarios.Sample sample,Request req) {
        validateDecision(t,sample,req);
        String id=t.id();
        long amount=req.amountFen==null?0:req.amountFen;
        boolean grant="GRANT".equals(req.result);
        String decision=UUID.randomUUID().toString();
        String refs=String.join(",",req.refs);
        String reason=required(req.reason);
        long now=book.clock.millis();
        // Only reachable in REVIEW. A returned zero-amount denial keeps its DENY row
        // until resubmission because RETURNED is reserved for positive amounts.
        boolean resubmitted=book.db.update("""
            UPDATE af_decisions SET id=?,dossier=?,reviewer=?,result=?,line_id=?,amount=?,reason=?,
                evidence_refs=?,at_ms=? WHERE case_id=? AND result IN ('RETURNED','DENY')
            """,decision,t.dossier(),user.id(),req.result,req.lineId,amount,reason,refs,now,id)==1;
        if(!resubmitted) book.db.update("""
                INSERT INTO af_decisions(id,case_id,dossier,reviewer,result,line_id,amount,reason,evidence_refs,at_ms)
                VALUES(?,?,?,?,?,?,?,?,?,?)
                """,decision,id,t.dossier(),user.id(),req.result,req.lineId,amount,reason,refs,now);
        book.event(id,user.id(),"DECISION","INTERNAL",
            "材料 v"+t.dossier()+" · "+req.lineId+" · "+(grant?"申请支持 "+java.math.BigDecimal.valueOf(amount,2)+" 元":"维持原结果")
            +" · 引用 "+refs+" · "+reason);
        if(!grant && !Scenarios.DISPUTED.contains(sample.code())) book.move(id,"CLOSED");
        else if(req.secondReview || resubmitted || sample.requiresReview(req.refs)) {
            book.move(id,"APPROVAL");
        } else settlements.authorize(id,user.id());
    }

    static String required(String value) {
        check(value!=null && !value.isBlank() && value.length()<=1000,422,"请填写 1 到 1000 字的处理内容");
        return value.strip();
    }
}
