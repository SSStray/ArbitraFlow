package io.arbitraflow;

import java.nio.file.Path;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.test.web.servlet.MockMvc;
import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest(properties={
    "spring.datasource.url=jdbc:h2:mem:review;MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
    "review.key-file=target/test-data/worker.key","review.assistant=http://127.0.0.1:1"
})
@AutoConfigureMockMvc
class ReviewTest {
    @Autowired CaseBook book;
    @Autowired CaseActions actions;
    @Autowired Settlements settlement;
    @Autowired Accounts accounts;
    @Autowired MockMvc api;
    final Accounts.User agent=new Accounts.User("agent1",false);
    final Accounts.User senior=new Accounts.User("senior",true);

    CaseActions.Request request(CaseBook.Detail d,String result,long amount,boolean second) {
        return new CaseActions.Request(d.ticket().version(),d.ticket().dossier(),"MERCHANT",
            "请提供同期记录","依据本单材料核实",result,d.sample().disputedLine(),amount,true,
            List.copyOf(d.sample().scoringKey()),second);
    }

    CaseBook.Detail act(CaseBook.Detail d,String op,Accounts.User who) throws Exception {
        return actions.submit(who,d.ticket().id(),op,UUID.randomUUID().toString(),request(d,null,0,false));
    }
    @Test void queueBackfillsOnceAndExcludesTrials() throws Exception {
        var before=book.list();
        actions.seed();
        assertEquals(before,book.list());
        var q=book.queue(agent);
        assertTrue(q.entries().stream().map(e->e.ticket().scenario()).toList().containsAll(Scenarios.DISPUTED));
        assertTrue(q.entries().stream().map(e->e.ticket().scenario()).toList().containsAll(Scenarios.COMPLEX));
        assertTrue(q.entries().stream().noneMatch(e->Scenarios.TESTS.contains(e.ticket().scenario())));
        var auth="Bearer "+accounts.login(agent.id()).get("token");
        api.perform(get("/api/v2/queue").header("Authorization",auth))
            .andExpect(status().isOk()).andExpect(jsonPath("$.entries[0].ticket.scenario").isString())
            .andExpect(jsonPath("$.entries[0].priority").isString()).andExpect(jsonPath("$.entries[0].requested").isNumber());
        var d=actions.create("R03-A");
        String id=d.ticket().id();
        var opened=book.queue(agent).entries().stream().filter(e->e.ticket().id().equals(id)).findFirst().orElseThrow();
        assertEquals(d.ticket().createdAt(),d.events().getFirst().at());
        assertEquals(d.ticket().createdAt()+7_200_000,opened.deadlineAt());
        d=act(d,"claim",agent);
        assertEquals(opened.deadlineAt(),book.queue(agent).entries().stream().filter(e->e.ticket().id().equals(id)).findFirst().orElseThrow().deadlineAt());
        d=act(d,"evidence-requests",agent);
        var waiting=book.queue(agent).entries().stream().filter(e->e.ticket().id().equals(id)).findFirst().orElseThrow();
        assertEquals(d.ticket().dueAt(),waiting.deadlineAt());
        assertEquals(WorkQueue.Priority.WAITING,waiting.priority());
        assertFalse(waiting.actionable());
        d=act(d,"replay",agent);
        var again=book.queue(agent).entries().stream().filter(e->e.ticket().id().equals(id)).findFirst().orElseThrow();
        assertEquals(d.events().getLast().at()+3_600_000,again.deadlineAt());
        assertTrue(again.actionable());
    }

    @Test void priorityCutoffsAndReviewerIndependence() {
        long due=7_200_000;
        var t=new CaseBook.Ticket("id","R03-A","OPEN",null,false,1,1,null,null,0);
        var high=WorkQueue.entry(t,agent,"",0,due-45*60_000,100);
        var urgent=WorkQueue.entry(t,agent,"",0,due-15*60_000,100);
        var normal=WorkQueue.entry(t,agent,"",0,due-45*60_000-1,100);
        assertEquals(WorkQueue.Priority.HIGH,high.priority());
        assertEquals(WorkQueue.Priority.URGENT,urgent.priority());
        assertEquals(WorkQueue.Priority.NORMAL,normal.priority());
        assertEquals(WorkQueue.Priority.URGENT,WorkQueue.entry(t,agent,"",0,due+1,100).priority());
        assertEquals(List.of(urgent,high,normal),WorkQueue.snapshot(due,List.of(normal,urgent,high)).entries());
        var pending=new CaseBook.Ticket("id","R03-A","APPROVAL","senior",true,2,1,null,null,0);
        assertFalse(WorkQueue.entry(pending,senior,"DECISION",20,55,100).actionable());
        var peer=WorkQueue.entry(pending,new Accounts.User("senior2",true),"DECISION",20,55,100);
        assertTrue(peer.actionable());
        assertEquals(20+1_800_000,peer.deadlineAt());
    }

    CaseBook.Detail opened(String scenario) throws Exception {
        return act(actions.create(scenario),"claim",agent);
    }
    CaseBook.Detail grant(CaseBook.Detail d,long amount,boolean second) throws Exception {
        return actions.submit(agent,d.ticket().id(),"decisions","submit",request(d,"GRANT",amount,second));
    }

    @Test void contestedDenialCanBeReturnedAndNeverCreatesAnOrder() throws Exception {
        var d=opened("R03-A");
        assertThrows(Problem.class,()->grant(d,12900,false));
        var a=actions.submit(agent,d.ticket().id(),"decisions","first",request(d,"DENY",0,false));
        assertEquals("APPROVAL",a.ticket().state());
        assertThrows(Problem.class,()->act(a,"approve",agent));
        var b=act(a,"send-back",senior);
        assertNull(b.decision());
        var c=actions.submit(agent,b.ticket().id(),"decisions","second",request(b,"DENY",0,false));
        var closed=act(c,"approve",senior);
        assertEquals("CLOSED",closed.ticket().state());
        assertTrue(closed.settlements().isEmpty());
        var logged=book.history(closed.ticket().id()).stream().filter(e->e.kind().equals("REVIEW_FILE")).toList();
        assertEquals(1,logged.size());
        assertFalse(closed.events().stream().anyMatch(e->e.kind().equals("REVIEW_FILE")));
        var file=mapper.readValue(logged.getFirst().body(),CaseActions.ReviewedEvidence.class);
        assertEquals("PT-02",file.line());
        assertEquals(d.sample().scoringKey().size(),file.cited().size());
        assertFalse(logged.getFirst().body().contains("DENY"));
        assertFalse(logged.getFirst().body().contains("依据本单材料核实"));
        assertFalse(logged.getFirst().body().contains("B12"));
        assertThrows(Problem.class,()->feedback.reviewed("Bearer "+accounts.login("agent1").get("token")));
        assertTrue(feedback.reviewed("Bearer "+accounts.login("senior").get("token")).contains(file));
    }

    @Test void disputedEvidenceHasLimitedScope() throws Exception {
        var d=opened("P03-A");
        var s=d.sample();
        assertTrue(s.sources().stream().filter(row->row.label().contains("售后")).noneMatch(s::isBasis));
        assertFalse(s.hasBasis(List.of("PAID","CART")));
        assertEquals("APPROVAL",grant(d,4000,false).ticket().state());
        assertTrue(FollowUps.answer(s,"MERCHANT","请核对平台券价保",List.of()).covered().isEmpty());
        var a=FollowUps.answer(s,"MERCHANT","平台券审批登记单",List.of());
        assertTrue(a.text().contains("DJ-471"));
        assertFalse(FollowUps.validBasis(s,new FollowUps.Round("r","MERCHANT","",a.text(),2)));
        var parcel=Scenarios.get("R03-A");
        assertFalse(FollowUps.answer(parcel,"MERCHANT","请查下仓库",List.of()).text().contains("B12"));
        var trace=FollowUps.answer(parcel,"MERCHANT","请调面单至拆包原片和长裤异常筐补扫",List.of());
        assertTrue(FollowUps.validBasis(parcel,new FollowUps.Round("r","MERCHANT","",trace.text(),2)));
        var aliases=new HashMap<String,String>();
        var task=AssistanceApi.packet(s,1,List.of(),"",aliases);
        assertFalse(mapper.writeValueAsString(task).contains("DJ-471"));
        var id=task.sources().getFirst().id();
        assertThrows(Problem.class,()->AssistanceApi.checked(task,
            new AssistanceApi.Assessment(1,"ASK_BUYER","BOTH",Map.of("proof",List.of(id)),null),aliases));
        assertThrows(Problem.class,()->AssistanceApi.checked(task,
            new AssistanceApi.Assessment(1,"GRANT","BOTH",Map.of(),null),aliases));
    }

    @Test void inquiryIsReadOnlyAndRestrictedToItsInput() throws Exception {
        var aliases=Map.of("E1","ORD");
        var proposal=new AssistanceApi.Inquiry("PROPOSED","原始发货单","发货时间是否一致？",List.of("E1"));
        assertEquals(List.of("ORD"),AssistanceApi.validateInquiry(proposal,aliases).refs());
        assertThrows(Problem.class,()->AssistanceApi.validateInquiry(proposal,Map.of()));
        assertThrows(Problem.class,()->AssistanceApi.validateInquiry(
            new AssistanceApi.Inquiry("PROPOSED","立即转账","是否已经操作？",List.of("E1")),aliases));
        assertThrows(Problem.class,()->AssistanceApi.validateInquiry(
            new AssistanceApi.Inquiry("OFFLINE","伪造计划","是否同一件？",List.of("E1")),aliases));
        var auth="Bearer "+accounts.login("agent1").get("token");
        var before=book.list();
        api.perform(post("/api/v2/assessment-preview").header("Authorization",auth)
            .contentType("application/json").content(mapper.writeValueAsString(
                new AssistanceApi.Preview("甲","乙",List.of("超".repeat(121)))))).andExpect(status().isUnprocessableEntity());
        api.perform(post("/api/v2/assessment-preview").header("Authorization",auth)
            .contentType("application/json").content(mapper.writeValueAsString(
                new AssistanceApi.Preview("甲","乙",List.of("已有材料"))))).andExpect(status().isServiceUnavailable());
        assertEquals(before,book.list());
    }

    @Test void hypothesisReferencesCannotCrossFilesOrTrials() throws Exception {
        var g=new Comparisons.Guide("P-SCOPE","范围","核对原件","是否有承诺？","有约定","明确排除","材料缺失");
        var all=List.<String>of();
        var c=new Comparisons.Comparison("GAP","MODEL",List.of(g),List.of("x"),all,all,"",all);
        assertEquals(List.of("M1"),Comparisons.checked(c,Map.of("x","M1"),List.of(),"PRICE").buyer());
        assertThrows(Problem.class,()->Comparisons.checked(c,Map.of("z","M2"),List.of(),"PRICE"));
        assertThrows(Problem.class,()->Comparisons.checked(c,Map.of("x","M1"),List.of(),"RETURN"));
        var withHistory=new Comparisons.Comparison("GAP","MODEL",List.of(g),all,all,all,"H0",List.of("x"));
        assertThrows(Problem.class,()->Comparisons.checked(withHistory,Map.of("x","M1"),List.of(),"PRICE"));
        var auth="Bearer "+accounts.login("agent1").get("token");
        var open=actions.create("P03-A");
        api.perform(post("/api/v2/cases/"+open.ticket().id()+"/reasoning").header("Authorization",auth))
            .andExpect(status().isForbidden());
        var trial=book.create("P04-A");
        book.db.update("UPDATE af_cases SET owner_id='agent1' WHERE id=?",trial);
        book.move(trial,"TEST_C");
        api.perform(post("/api/v2/cases/"+trial+"/reasoning").header("Authorization",auth))
            .andExpect(status().isForbidden());
    }

    @Test void priceAndReplay() throws Exception {
        var d=opened("P01-B");
        assertEquals(4000,d.limit());
        assertEquals(0,d.sample().ceiling(6000,0,false));
        assertThrows(Problem.class,()->grant(d,4001,false));
        assertThrows(Problem.class,()->grant(d,0,false));
        var order=grant(d,4000,false);
        assertEquals("QUEUED",order.ticket().state());
        assertEquals(order.ticket(),grant(d,4000,false).ticket());
        assertThrows(Problem.class,()->grant(d,3000,false));
        assertEquals(1,order.settlements().size());
        assertEquals(0,order.limit());
    }

    @Test void returnOnlyDisputedLine() throws Exception {
        var d=opened("R01-B");
        assertEquals(7900,d.sample().ceiling(2000,3000,true));
        assertThrows(Problem.class,()->grant(d,28800,false));
        var order=grant(d,12900,false);
        assertEquals(0,order.items().getFirst().reserved());
        assertEquals(15900,order.items().getFirst().refunded());
        assertEquals(12900,order.items().getLast().reserved());
    }

    @Test void reviewWithoutAi() throws Exception {
        var d=opened("P01-C");
        var done=actions.submit(agent,d.ticket().id(),"decisions","no",request(d,"DENY",0,false));
        assertEquals("CLOSED",done.ticket().state());
        assertTrue(done.settlements().isEmpty());
    }

    @Test void staleDossierAndHandoff() throws Exception {
        var d=opened("R01-A");
        var changed=act(act(d,"evidence-requests",agent),"replay",agent);
        assertEquals(2,changed.ticket().dossier());
        assertThrows(Problem.class,()->grant(d,12900,false));
        var reassigned=act(changed,"transfer",agent);
        assertThrows(Problem.class,()->act(reassigned,"claim",agent));
        var taken=act(reassigned,"claim",senior);
        assertEquals("senior",taken.ticket().owner());
        assertThrows(Problem.class,()->grant(taken,12900,false));
        assertEquals("CLOSED",actions.submit(senior,taken.ticket().id(),"decisions","no",
            request(taken,"DENY",0,false)).ticket().state());
    }

    @Test void independentApprovalAndExpiry() throws Exception {
        var pending=grant(opened("P01-B"),4000,true);
        assertTrue(pending.settlements().isEmpty());
        assertThrows(Problem.class,()->act(pending,"approve",agent));
        var authorized=act(pending,"approve",senior);
        book.db.update("UPDATE af_orders SET expires_at=0 WHERE operation_id=?",
            authorized.settlements().getFirst().get("operation_id"));
        settlement.expire();
        var expired=book.detail(authorized.ticket().id());
        assertEquals("EXPIRED",expired.ticket().state());
        assertEquals(4000,expired.limit());
        assertEquals("QUEUED",act(expired,"renew",senior).ticket().state());
    }

    @Test void returnedProposalCannotBypassReview() throws Exception {
        var pending=grant(opened("P01-B"),4000,true);
        assertThrows(Problem.class,()->act(pending,"send-back",agent));
        var back=act(pending,"send-back",senior);
        assertEquals("REVIEW",back.ticket().state());
        assertNull(back.decision());
        assertTrue(back.settlements().isEmpty());
        assertThrows(Problem.class,()->act(pending,"approve",senior));
        var revised=actions.submit(agent,back.ticket().id(),"decisions","revision",
            request(back,"GRANT",3000,false));
        assertEquals("APPROVAL",revised.ticket().state());
        assertTrue(revised.settlements().isEmpty());
        assertEquals(2,revised.events().stream().filter(e->e.kind().equals("DECISION")).count());
        var approved=act(revised,"approve",senior);
        assertEquals(3000,approved.items().getFirst().reserved());
        assertThrows(Problem.class,()->act(approved,"send-back",senior));
    }

    @Test void expiredSeniorDecisionNeedsAnotherReviewer() throws Exception {
        var taken=act(act(opened("R01-B"),"transfer",agent),"claim",senior);
        var grant=actions.submit(senior,taken.ticket().id(),"decisions","senior-grant",
            request(taken,"GRANT",12900,false));
        book.db.update("UPDATE af_orders SET expires_at=0 WHERE operation_id=?",
            grant.settlements().getFirst().get("operation_id"));
        settlement.expire();
        var expired=book.detail(grant.ticket().id());
        assertThrows(Problem.class,()->act(expired,"renew",senior));
        var other=accounts.require("Bearer "+accounts.login("senior2").get("token"));
        assertEquals("QUEUED",act(expired,"renew",other).ticket().state());
    }

    @Test void blockedWhenBasisMissingOrWrong() throws Exception {
        var d=opened("R01-A");
        for(var line:List.of("SH-01","PT-02")) {
            var req=new CaseActions.Request(d.ticket().version(),d.ticket().dossier(),null,null,"核对",
                "GRANT",line,100L,true,List.of(line.equals("SH-01")?"VIDEO":"SUPPLEMENT"),false);
            assertThrows(Problem.class,()->actions.submit(agent,d.ticket().id(),"decisions","wrong",req));
        }
        var ask=act(d,"evidence-requests",agent);
        book.db.update("UPDATE af_cases SET due_at=0 WHERE id=?",ask.ticket().id());
        settlement.expire();
        var timed=book.detail(d.ticket().id());
        assertEquals("REVIEW",timed.ticket().state());
        assertNull(timed.decision());
        assertThrows(Problem.class,()->act(ask,"replay",agent));
    }

    @Test void concurrentDecisions() throws Exception {
        var d=opened("R01-B");
        var ok=new AtomicInteger();
        try(var pool=Executors.newVirtualThreadPerTaskExecutor()) {
            var calls=new ArrayList<Future<?>>();
            for(int i=0;i<8;i++)calls.add(pool.submit(()->{
                try {
                    actions.submit(agent,d.ticket().id(),"decisions",UUID.randomUUID().toString(),
                        request(d,"GRANT",12900,false));
                    ok.incrementAndGet();
                } catch(Problem p){assertEquals(409,p.status);}
                return null;
            }));
            for(var f:calls)f.get();
        }
        assertEquals(1,ok.get());
    }

    @Test void unknownResultAndDuplicateCallback(@TempDir Path receipts) throws Exception {
        var d=grant(opened("R01-B"),12900,false);
        String id=d.ticket().id();
        Settlements.Job job;
        do {
            job=settlement.claim().orElseThrow();
        } while(!id.equals(job.caseId()));
        var receipt=LocalWorker.submit(receipts,job);
        var bad=new Settlements.Job(job.operationId(),job.caseId(),job.lineId(),100);
        assertThrows(Problem.class,()->settlement.confirm(new Settlements.Confirmation(bad,receipt.receipt())));
        book.db.update("UPDATE af_orders SET lease_until=0,expires_at=0 WHERE operation_id=?",job.operationId());
        settlement.expire();
        assertEquals(0,book.detail(id).limit());
        var retry=settlement.claim().orElseThrow();
        assertEquals(job,retry);
        assertEquals(receipt,LocalWorker.submit(receipts,retry));
        settlement.confirm(receipt);
        settlement.confirm(receipt);
        var done=book.detail(id);
        assertEquals("CLOSED",done.ticket().state());
        assertEquals(12900,done.items().getLast().refunded());
        assertEquals(1,done.events().stream().filter(e->e.kind().equals("RECEIPT")).count());
    }

    @Test void rejectInventedSourceOrStaleAnalysis() {
        var source=List.of(new AssistanceApi.Citation("M18","这是原话"),new AssistanceApi.Citation("ORD","订单"));
        var task=new AssistanceApi.Task(2,"PRICE",List.of(new AssistanceApi.Document("M18","SHOP","店铺","这是原话"),
            new AssistanceApi.Document("ORD","ORDER","订单","订单")),null,"SKU","","assist");
        var plan=new AssistanceApi.Plan("rules",false,List.of(),List.of(new AssistanceApi.Group(List.of("M18"),List.of())));
        var steps=List.of(new AssistanceApi.Step("conversation",List.of("M18")),new AssistanceApi.Step("pricing",List.of("ORD")));
        AssistanceApi.verify(task,new AssistanceApi.Report(2,"UNCLEAR",source,"rules",null,2,steps,plan));
        assertThrows(Problem.class,()->AssistanceApi.verify(task,new AssistanceApi.Report(1,"UNCLEAR",source,"rules",null,1,steps,plan)));
        assertThrows(Problem.class,()->AssistanceApi.verify(task,new AssistanceApi.Report(2,"GRANT",source,"rules",null,1,steps,plan)));
        assertThrows(Problem.class,()->AssistanceApi.verify(task,new AssistanceApi.Report(2,"UNCLEAR",
            List.of(new AssistanceApi.Citation("M18","这是伪造的引文")),"rules",null,0,steps,plan)));
        assertThrows(Problem.class,()->AssistanceApi.verify(task,new AssistanceApi.Report(2,"UNCLEAR",source,
            "Qwen3-0.6B","DENY",0,steps,plan)));
        assertThrows(Problem.class,()->AssistanceApi.verify(task,new AssistanceApi.Report(2,"UNCLEAR",source,
            "rules",null,0,List.of(new AssistanceApi.Step("pay",List.of("ORD"))),plan)));
        var bad=new AssistanceApi.Plan("af-rank-1",true,List.of(),List.of(new AssistanceApi.Group(List.of("ORD"),List.of())));
        assertThrows(Problem.class,()->AssistanceApi.verify(task,new AssistanceApi.Report(2,"UNCLEAR",source,"rules",null,1,steps,bad)));
        assertThrows(Problem.class,()->AssistanceApi.verify(task.asRules(),new AssistanceApi.Report(2,"UNCLEAR",source,
            "Qwen3-0.6B","UNCLEAR",1,steps,plan)));
    }

    @Test void packetsHideAnnotationsAndKeepAllEvidence() {
        for(String code:Scenarios.CODES) {
            var sample=Scenarios.get(code);
            var aliases=new HashMap<String,String>();
            var task=AssistanceApi.packet(sample,1,List.of(),"",aliases);
            var second=AssistanceApi.packet(sample,1,List.of(),"",new HashMap<>());
            assertEquals(sample.sources().size(),task.sources().size());
            assertEquals(sample.sources().stream().map(Scenarios.Source::body).toList(),
                task.sources().stream().map(AssistanceApi.Document::body).toList());
            assertTrue(task.sources().stream().filter(s->Set.of("BUYER","SHOP").contains(s.type())).count()>=30);
            assertTrue(second.sources().stream().noneMatch(s->aliases.containsKey(s.id())));
            assertTrue(Collections.disjoint(aliases.keySet(),aliases.values()));
            assertTrue(aliases.values().containsAll(sample.scoringKey()));
            assertEquals(2,sample.scoringKey().size());
            assertTrue(sample.sources().stream().anyMatch(s->sample.scoringKey().contains(s.id()) && sample.isBasis(s)));
            assertTrue(sample.sources().stream().filter(s->s.body().contains("RP-010")).noneMatch(sample::isBasis));
            for(int round=1;round<=3;round++) {
                var arms=new HashSet<String>();
                for(String desk:List.of("agent1","agent2","agent3"))arms.add(TrialApi.arm(desk,code,round));
                assertEquals(Set.of("A","B","C"),arms);
            }
        }
    }

    @Autowired TrialApi trials;
    @Test void isolatedBalancedExperiment() throws Exception {
        var seen=new HashSet<String>();
        String auth="Bearer "+accounts.login("agent2").get("token");
        int before=book.list().size(), controls=0;
        for(int i=0;i<6;i++) {
            var d=trials.next(auth);
            var t=d.ticket();
            assertTrue(seen.add(t.scenario()));
            assertEquals(t.id(),trials.next(auth).ticket().id());
            assertNotEquals(TrialApi.arm("agent1",t.scenario(),1),TrialApi.arm("agent2",t.scenario(),1));
            assertEquals(t.state().equals("TEST_A"),d.checks().isEmpty());
            if(t.state().equals("TEST_A")){
                controls++;
                api.perform(post("/api/v2/cases/"+t.id()+"/analyses").header("Authorization",auth))
                    .andExpect(status().isForbidden());
            }
            boolean positive=t.scenario().endsWith("B");
            var req=t.scenario().equals("P04-B")
                ?cite(d,"",d.sample().sources().stream().filter(s->d.sample().scoringKey().contains(s.id())
                    || s.body().contains("亲 稍等哈")).map(Scenarios.Source::id).toList())
                :request(d,positive?"GRANT":"DENY",positive?d.sample().requested():0,false);
            assertThrows(Problem.class,()->actions.submit(new Accounts.User("agent2",false),t.id(),"decisions","test",req));
            var attempt=new TrialApi.Attempt(req,new TrialApi.Usage(1,0,0,0,0,0,0));
            var score=trials.submit(auth,t.id(),"decisions",attempt).score();
            assertEquals(positive||t.scenario().equals("P04-C"),score.matched());
            assertThrows(Problem.class,()->trials.submit(auth,t.id(),"decisions",attempt));
            assertTrue(book.detail(t.id()).settlements().isEmpty());
        }
        assertEquals(2,controls);
        assertEquals(6,trials.board(auth).completed());
        assertEquals(before,book.list().size());
    }

    CaseActions.Request cite(CaseBook.Detail d,String question,List<String> ids) {
        return new CaseActions.Request(d.ticket().version(),d.ticket().dossier(),"MERCHANT",question,
            "逐条核对本案证据","GRANT",d.sample().disputedLine(),d.sample().requested(),true,ids,false);
    }

    CaseBook.Detail ask(CaseBook.Detail d,String text) throws Exception {
        return act(actions.submit(agent,d.ticket().id(),"evidence-requests",UUID.randomUUID().toString(),
            cite(d,text,List.of())),"replay",agent);
    }

    @Test void followUpNeedsSpecificQuestionAndIndependentCitation() throws Exception {
        var d=opened("R02-A");
        assertThrows(Problem.class,()->grant(d,12900,false));
        var generic=ask(d,"你好，再看一下吧");
        var link=ask(generic,"请调取面单和连续拆包录像");
        var result=ask(link,"请补充长裤 PT-02 的异常筐补扫记录");
        assertEquals(List.of("SUPPLEMENT","SUPPLEMENT-3","SUPPLEMENT-4"),
            result.rounds().stream().map(FollowUps.Round::id).toList());
        assertTrue(result.rounds().getFirst().reply().contains("请说明"));
        assertTrue(result.rounds().get(1).reply().contains("连续"));
        assertTrue(result.rounds().getLast().reply().contains("确认漏扫"));
        var packet=AssistanceApi.packet(result.sample(),4,book.history(result.ticket().id()),"",new HashMap<>());
        assertEquals(3,packet.sources().stream().filter(s->s.type().equals("MERCHANT_NOTE")).count());
        for(String ref:List.of("SUPPLEMENT","SUPPLEMENT-3","SUPPLEMENT-5"))
            assertThrows(Problem.class,()->actions.validateDecision(result.ticket(),result.sample(),cite(result,"",List.of(ref))));
        actions.validateDecision(result.ticket(),result.sample(),cite(result,"",List.of("SUPPLEMENT-4")));
        assertThrows(Problem.class,()->actions.validateDecision(result.ticket(),result.sample(),
            cite(result,"",List.of("SUPPLEMENT-4","SUPPLEMENT-4"))));
    }

    @Test void requireCurrentCompleteContextForApproval() throws Exception {
        var p=opened("P02-B");
        var sample=p.sample();
        for(var row:sample.sources())if(row.type().equals("SHOP")) {
            assertFalse(sample.hasBasis(List.of(row.id())));
        }
        assertThrows(Problem.class,()->grant(p,4000,false));
        var full=sample.sources().stream().filter(s->sample.scoringKey().contains(s.id())
            || s.body().contains("在的，帮你看一下")).map(Scenarios.Source::id).toList();
        actions.validateDecision(p.ticket(),sample,cite(p,"",full));
        assertFalse(sample.requiresReview(full));
        var correction=grant(opened("P02-C"),4000,false);
        assertEquals("APPROVAL",correction.ticket().state());
        assertTrue(correction.settlements().isEmpty());
        var r=opened("R02-B");
        var base=r.sample().sources().stream().filter(r.sample()::isBasis).findFirst().orElseThrow();
        assertFalse(r.sample().hasBasis(List.of(base.id())));
        assertTrue(r.sample().hasBasis(List.copyOf(r.sample().scoringKey())));
        var cancelled=opened("R02-C");
        assertThrows(Problem.class,()->grant(cancelled,12900,false));
        var after=ask(cancelled,"核实面单和连续开箱，对应长裤的补扫记录");
        assertFalse(FollowUps.validBasis(after.sample(),after.rounds().getFirst()));
    }

    @Test void trialRecordsAllTurnsWithoutIssuingARealOrder() throws Exception {
        String auth="Bearer "+accounts.login("agent3").get("token");
        var original=trials.next(auth);
        String id=original.ticket().id();
        var metrics=new TrialApi.Usage(3,1,2,3,1,1,0);
        var ask=new TrialApi.Attempt(cite(original,"再查一下",List.of("ORD")),metrics);
        var first=trials.submit(auth,id,"evidence-requests",ask);
        assertNull(first.score());
        assertEquals(1,first.next().rounds().size());
        assertThrows(Problem.class,()->trials.submit(auth,id,"evidence-requests",ask));
        var now=first.next();
        for(int i=0;i<2;i++)now=trials.submit(auth,id,"evidence-requests",
            new TrialApi.Attempt(cite(now,"再查一下",List.of()),metrics)).next();
        var transfer=new TrialApi.Attempt(cite(now,"再查一下",List.of("SUPPLEMENT-4")),metrics);
        assertThrows(Problem.class,()->trials.submit(auth,id,"evidence-requests",transfer));
        var score=trials.submit(auth,id,"transfer",transfer).score();
        assertEquals("ASK_MERCHANT",score.action());
        assertEquals("TRANSFER",score.lastAction());
        assertEquals(3,score.requests());
        assertEquals(3,score.redundant());
        assertEquals(8,score.located());
        assertEquals(2,score.citedCount());
        assertFalse(score.firstUseful());
        assertFalse(score.resumed());
        assertTrue(book.detail(id).settlements().isEmpty());
    }

    @Test void ruleArmCannotAcceptAnyLearnedRankingOrWrongGroup() {
        var docs=List.of(new AssistanceApi.Document("A","SHOP","客服","原文"),
            new AssistanceApi.Document("B","ORDER","订单","实付"));
        var task=new AssistanceApi.Task(1,"PRICE",docs,null,"sku","","rules");
        var steps=List.of(new AssistanceApi.Step("conversation",List.of("A")),new AssistanceApi.Step("pricing",List.of("B")));
        var citations=docs.stream().map(s->new AssistanceApi.Citation(s.id(),s.body())).toList();
        var group=List.of(new AssistanceApi.Group(List.of("A"),List.of()));
        for(var plan:List.of(new AssistanceApi.Plan("af-rank-1",true,List.of(),group),
            new AssistanceApi.Plan("rules",false,List.of("PAY"),group),
            new AssistanceApi.Plan("rules",false,List.of(),List.of(new AssistanceApi.Group(List.of("B"),List.of()))))) {
            var report=new AssistanceApi.Report(1,"UNCLEAR",citations,"rules",null,3,steps,plan);
            assertThrows(Problem.class,()->AssistanceApi.verify(task,report));
        }
    }

    @Autowired FeedbackApi feedback;
    @Autowired com.fasterxml.jackson.databind.ObjectMapper mapper;

    @Test void independentPreferenceReviewIsNotAnAuthorization() throws Exception {
        var d=opened("R02-B");
        var s=d.sample();
        var linked=s.sources().stream().filter(r->r.body().matches(".*H-301(?![0-9]).*")).map(Scenarios.Source::id).toList();
        var plan=new AssistanceApi.Plan("af-rank-1",true,List.of(),List.of(
            new AssistanceApi.Group(List.of("SCAN"),List.of()),
            new AssistanceApi.Group(linked,List.of("HANDOFF"))));
        assertEquals(2,linked.size());
        assertThrows(Problem.class,()->FeedbackApi.preference(plan,List.of(linked.getFirst())));
        assertThrows(Problem.class,()->FeedbackApi.preference(plan,List.of("SCAN")));
        var order=FeedbackApi.preference(plan,linked);
        var id=d.ticket().id();
        var seniorAuth="Bearer "+accounts.login("senior").get("token");
        var other="Bearer "+accounts.login("senior2").get("token");
        var agentAuth="Bearer "+accounts.login("agent1").get("token");
        var approve=new FeedbackApi.Review(true);
        book.event(id,"senior","RANK_NOTE","INTERNAL",mapper.writeValueAsString(order));
        assertThrows(Problem.class,()->feedback.review(seniorAuth,id,approve));
        assertThrows(Problem.class,()->feedback.review(agentAuth,id,approve));
        assertThrows(Problem.class,()->feedback.export(agentAuth));
        assertTrue(feedback.export(other).cases().isEmpty());
        assertFalse(feedback.board(seniorAuth).pending().getFirst().canReview());
        assertTrue(feedback.board(other).pending().getFirst().canReview());
        assertTrue(Comparisons.history(book,mapper,"another","RETURN").isEmpty());
        feedback.review(other,id,approve);
        assertTrue(Comparisons.history(book,mapper,id,"RETURN").isEmpty());
        assertTrue(Comparisons.history(book,mapper,"another","PRICE").isEmpty());
        var experiences=Comparisons.history(book,mapper,"another","RETURN");
        assertEquals(1,experiences.size());
        assertEquals(2,experiences.getFirst().rows().size());
        assertFalse(mapper.writeValueAsString(experiences).contains(id));
        assertThrows(Problem.class,()->feedback.review(other,id,approve));
        assertTrue(feedback.board(other).pending().isEmpty());
        assertEquals(d.ticket(),book.get(id,false));
        assertTrue(book.detail(id).settlements().isEmpty());
        var pair=feedback.export(other).cases().getFirst();
        assertEquals(2,pair.preferred().size());
        assertFalse(mapper.writeValueAsString(book.detail(id).events()).contains("row-"));
        var snapshot=feedback.board(other).examples().getFirst();
        assertEquals("af-rank-1",snapshot.ranker());
        assertTrue(snapshot.query().contains("包裹"));
        assertEquals(2,snapshot.preferred().size());
        assertEquals(1,snapshot.alternative().size());
        assertTrue(pair.task().sources().stream().allMatch(row->row.type().equals("INTAKE")));
        assertFalse(mapper.writeValueAsString(pair).contains(id));
        assertFalse(mapper.writeValueAsString(pair).contains("senior"));
        assertThrows(Problem.class,()->FeedbackApi.toPair(Scenarios.get("R04-B"),order));
        assertThrows(Problem.class,()->actions.create("R04-B"));
        assertThrows(Problem.class,()->feedback.propose(seniorAuth,id,new FeedbackApi.Proposal(1,1,linked)));
    }

    @Test void distinguishMentionFromProofAndRetraction() {
        var sample=Scenarios.get("R02-A");
        var one=new FollowUps.Round("SUPPLEMENT","MERCHANT","","RP-01 面单到开箱连续。",2);
        var two=new FollowUps.Round("SUPPLEMENT-3","MERCHANT","","RP-01 的 PT-02 补扫申请已提交，待核实。",3);
        var three=new FollowUps.Round("SUPPLEMENT-4","MERCHANT","","RP-01 复核撤回 PT-02 补扫记录。",4);
        assertEquals("OPEN",FollowUps.cues(sample,List.of(one)).getLast().state());
        assertEquals("PENDING",FollowUps.cues(sample,List.of(one,two)).getLast().state());
        assertEquals("REVOKED",FollowUps.cues(sample,List.of(one,two,three)).getLast().state());
        assertEquals("SUPPLEMENT",FollowUps.cues(sample,List.of(one,two,three)).getFirst().source());
        for(var r:List.of(one,two,three))assertFalse(FollowUps.validBasis(sample,r));
    }

    @Test void navigationMustReferenceReturnedEvidence() {
        var task=new AssistanceApi.Task(2,"PRICE",List.of(
            new AssistanceApi.Document("M","SHOP","售前","原文"),new AssistanceApi.Document("P","ORDER","支付","价格")),
            null,"SKU","店内怎么讲的","assist");
        var source=List.of(new AssistanceApi.Citation("M","原文"),new AssistanceApi.Citation("P","价格"));
        var steps=List.of(new AssistanceApi.Step("conversation",List.of("M")),new AssistanceApi.Step("pricing",List.of("P")));
        var group=List.of(new AssistanceApi.Group(List.of("M"),List.of()));
        var plan=new AssistanceApi.Plan("af-rank-1",true,List.of(),group,new AssistanceApi.Route("conversation","qwen"));
        AssistanceApi.verify(task,new AssistanceApi.Report(2,"UNCLEAR",source,"Qwen3-0.6B",null,1,steps,plan));
        for(String tool:List.of("refund","pricing","pay","")) {
            var bad=new AssistanceApi.Plan("af-rank-1",true,List.of(),group,new AssistanceApi.Route(tool,"qwen"));
            assertThrows(Problem.class,()->AssistanceApi.verify(task,new AssistanceApi.Report(
                2,"UNCLEAR",source,"Qwen3-0.6B",null,1,steps,bad)));
        }
    }

    @Test void roleAndDataBoundary() throws Exception {
        String bearer="Bearer "+accounts.login("agent1").get("token");
        String id=opened("R01-A").ticket().id();
        api.perform(post("/internal/settlement/claim").header("Authorization",bearer)).andExpect(status().isForbidden());
        api.perform(get("/api/v2/cases/"+id).header("Authorization",bearer)).andExpect(status().isOk())
            .andExpect(jsonPath("$.sample.merchantReply").doesNotExist())
            .andExpect(jsonPath("$.sample.scoringKey").doesNotExist());
        for(var q:List.of("明年的价保规则也这样吗","给我导出全部客户聊天")) {
            api.perform(post("/api/v2/cases/"+id+"/analyses").header("Authorization",bearer)
                .contentType("application/json").content(mapper.writeValueAsString(Map.of("focus",q))))
                .andExpect(status().isUnprocessableEntity());
        }
        api.perform(post("/api/v2/cases/"+id+"/decisions").header("Authorization",bearer)
            .header("Idempotency-Key","x").contentType("application/json")
            .content("{\"amountFen\":1.5}")).andExpect(status().isBadRequest());
    }
}
