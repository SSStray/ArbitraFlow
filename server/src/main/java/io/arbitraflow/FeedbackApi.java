package io.arbitraflow;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import java.util.*;
import static io.arbitraflow.Problem.check;

/** Explicit, independently reviewed ordering preferences for the offline lab only. */
@RestController
@RequestMapping("/api/v2")
class FeedbackApi {
    record Proposal(long version,long dossier,List<String> preferred) {}
    record Review(Boolean approve,String query) {
        Review(Boolean approve) { this(approve,null); }
    }
    record Order(String ranker,List<String> first,List<String> preferred) {}
    record Pending(String id,String kind,List<String> first,List<String> preferred,boolean canReview,List<String> queries) {}
    record Board(List<Pending> pending,int approved,int rejected,int legacy,List<Example> examples,int reviewedFiles) {}
    record Snapshot(String ranker,long dossier,Pair pair,List<String> first) {}
    record Accepted(String query,Snapshot snapshot) {}
    record Example(String query,List<String> preferred,List<String> alternative,String ranker,long dossier) {}
    private static final List<String> PRICE_QUERIES=List.of("目标款售前答复是否包含平台券差额？","客服是否更正了同款价保口径？");
    private static final List<String> RETURN_QUERIES=List.of("哪组记录能把争议商品与原包裹关联？","补扫是否被撤销或更正？");
    record Pair(AssistanceApi.Task task,List<String> preferred) {}
    record Export(String schema,List<Pair> cases) {}
    private record Note(String id,String scenario,String actor,String payload,String review,String approved) {}
    private final CaseBook book;
    private final Accounts accounts;
    private final AssistanceApi assistant;
    private final ObjectMapper json;

    FeedbackApi(CaseBook book,Accounts accounts,AssistanceApi assistant,ObjectMapper json) {
        this.book=book;this.accounts=accounts;this.assistant=assistant;this.json=json;
    }

    @PostMapping("/cases/{id}/rank-feedback")
    @Transactional(rollbackFor=Exception.class)
    public Map<String,Boolean> propose(@RequestHeader("Authorization") String auth,@PathVariable String id,
                                       @RequestBody Proposal proposal) throws Exception {
        var actor=accounts.require(auth);
        var current=book.get(id,false);
        eligible(current,actor,proposal);
        // Recompute from source documents. No row lock while waiting for the read-only service.
        var report=assistant.analyze(auth,id,new AssistanceApi.Query("",true));
        var ticket=book.get(id,true);
        eligible(ticket,actor,proposal);
        var order=preference(report.plan(),proposal.preferred);
        check(book.history(id).stream().noneMatch(e->e.kind().equals("RANK_NOTE")),409,"本单已留有排序反馈");
        book.event(id,actor.id(),"RANK_NOTE","INTERNAL",json.writeValueAsString(snapshot(ticket.scenario(),order,ticket.dossier())));
        return Map.of("recorded",true);
    }

    private static void eligible(CaseBook.Ticket t,Accounts.User actor,Proposal p) {
        check(t.state().equals("REVIEW") && actor.id().equals(t.owner())
            && !Scenarios.TESTS.contains(t.scenario()),403,"只能反馈本人在审的练习工单");
        check(t.dossier()==p.dossier && t.version()==p.version,409,"材料已更新，请刷新后重试");
    }

    static Order preference(AssistanceApi.Plan plan,List<String> preferred) {
        var groups=plan.groups();
        check(preferred!=null && groups.size()>=2 && !groups.getFirst().refs().equals(preferred)
            && groups.stream().anyMatch(g->g.refs().equals(preferred)),422,"请选择另一组完整的查证原文");
        return new Order(plan.ranker(),groups.getFirst().refs(),preferred);
    }

    private Accounts.User senior(String auth) {
        var actor=accounts.require(auth);
        check(actor.senior(),403,"仅专员可复核或导出排序样本");
        return actor;
    }

    private List<Note> notes() {
        return book.db.query("""
            SELECT e.case_id,c.scenario,e.actor,e.body,r.kind,r.body
            FROM af_events e JOIN af_cases c ON c.id=e.case_id
            LEFT JOIN af_events r ON r.case_id=e.case_id AND r.kind IN ('RANK_OK','RANK_NO')
            WHERE e.kind='RANK_NOTE' AND c.state NOT LIKE 'TEST%' ORDER BY e.seq
            """,(r,i)->new Note(r.getString(1),r.getString(2),r.getString(3),r.getString(4),r.getString(5),r.getString(6)));
    }

    private Snapshot snapshot(String scenario,Order order,long dossier) {
        var sample=Scenarios.get(scenario);
        var pair=toPair(sample,order);
        var first=toPair(sample,new Order(order.ranker,order.first,order.first));
        return new Snapshot(order.ranker,dossier,pair,first.preferred);
    }

    private Snapshot pending(String scenario,String body) throws java.io.IOException {
        if(json.readTree(body).has("pair"))return json.readValue(body,Snapshot.class);
        // Old proposals only contain IDs. Show the current rows for a fresh human review.
        return snapshot(scenario,json.readValue(body,Order.class),1);
    }

    private static List<String> texts(Snapshot snap,List<String> ids) {
        var texts=new HashMap<String,String>();
        for(var row:snap.pair.task.sources())texts.put(row.id(),row.label()+"　"+row.body());
        return ids.stream().map(texts::get).toList();
    }

    private static List<String> queries(Snapshot snap) {
        return snap.pair.task.kind().equals("PRICE")?PRICE_QUERIES:RETURN_QUERIES;
    }

    private static Example example(Accepted accepted) {
        var snap=accepted.snapshot;
        return new Example(accepted.query,texts(snap,snap.pair.preferred),texts(snap,snap.first),snap.ranker,snap.dossier);
    }

    @GetMapping("/rank-feedback")
    Board board(@RequestHeader("Authorization") String auth) throws Exception {
        var actor=senior(auth);
        var pending=new ArrayList<Pending>();
        var examples=new LinkedHashSet<Example>();
        int approved=0,rejected=0,legacy=0;
        for(var note:notes()) {
            if("RANK_OK".equals(note.review)){
                if(!note.approved.startsWith("{")){legacy++;continue;}
                approved++;
                examples.add(example(json.readValue(note.approved,Accepted.class)));
                continue;
            }
            if("RANK_NO".equals(note.review)){rejected++;continue;}
            var snap=pending(note.scenario,note.payload);
            pending.add(new Pending(note.id,snap.pair.task.kind(),texts(snap,snap.first),texts(snap,snap.pair.preferred),
                !actor.id().equals(note.actor),queries(snap)));
        }
        int files=book.db.queryForObject("SELECT count(*) FROM af_events WHERE kind='REVIEW_FILE'",Integer.class);
        return new Board(pending,approved,rejected,legacy,List.copyOf(examples),files);
    }

    @PostMapping("/rank-feedback/{id}/review")
    @Transactional(rollbackFor=Exception.class)
    public Map<String,Boolean> review(@RequestHeader("Authorization") String auth,@PathVariable String id,
                                       @RequestBody Review decision) throws Exception {
        var actor=senior(auth);
        check(decision.approve!=null,422,"请明确选择是否保留");
        var t=book.get(id,true);
        check(!t.state().startsWith("TEST"),403,"测评题不能用于训练");
        var events=book.history(id);
        var note=events.stream().filter(e->e.kind().equals("RANK_NOTE")).findFirst()
            .orElseThrow(()->new Problem(404,"没有待复核反馈"));
        check(!actor.id().equals(note.actor()),403,"请由另一名专员复核");
        check(events.stream().noneMatch(e->Set.of("RANK_OK","RANK_NO").contains(e.kind())),409,"反馈已复核");
        if(decision.approve) {
            var snap=pending(t.scenario(),note.body());
            var questions=queries(snap);
            var query=decision.query==null?questions.getFirst():decision.query;
            check(questions.contains(query),422,"请选择本类材料的核对问题");
            book.event(id,actor.id(),"RANK_OK","INTERNAL",json.writeValueAsString(new Accepted(query,snap)));
        } else book.event(id,actor.id(),"RANK_NO","INTERNAL","排序样本复核不通过");
        return Map.of("approved",decision.approve);
    }

    // Annotation queue, deliberately incompatible with the ranking trainer.
    @GetMapping("/rank-feedback/reviewed-evidence")
    List<CaseActions.ReviewedEvidence> reviewed(@RequestHeader("Authorization") String auth) throws Exception {
        senior(auth);
        var files=book.db.queryForList("""
            SELECT e.body FROM af_events e JOIN af_cases c ON e.case_id=c.id
            WHERE e.kind='REVIEW_FILE' AND c.state NOT LIKE 'TEST%' ORDER BY e.seq
            """,String.class);
        var result=new LinkedHashSet<CaseActions.ReviewedEvidence>();
        for(var row:files)result.add(json.readValue(row,CaseActions.ReviewedEvidence.class));
        return List.copyOf(result);
    }

    @GetMapping("/rank-feedback/export")
    Export export(@RequestHeader("Authorization") String auth) throws Exception {
        senior(auth);
        var cases=new ArrayList<Pair>();
        var seen=new HashMap<AssistanceApi.Task,List<String>>();
        for(var note:notes())if("RANK_OK".equals(note.review) && note.approved.startsWith("{")) {
            var pair=json.readValue(note.approved,Accepted.class).snapshot.pair;
            var old=seen.putIfAbsent(pair.task,pair.preferred);
            check(old==null || old.equals(pair.preferred),409,"相同材料存在不同首选组，暂停导出无查询条件的排序训练集");
            if(old==null)cases.add(pair);
        }
        return new Export("af-rank-feedback/1",cases);
    }

    static Pair toPair(Scenarios.Sample sample,Order order) {
        check(!Scenarios.TESTS.contains(sample.code()),403,"禁止导出测评材料");
        // Only regenerate synthetic source rows. Never include a question, decision,
        // reviewer identity, customer identifier, case ID, hidden label or future reply.
        var aliases=new HashMap<String,String>();
        var types=sample.price()==null?Set.of("INTAKE"):Set.of("BUYER","SHOP");
        var rows=new ArrayList<AssistanceApi.Document>();
        for(var source:sample.sources())if(types.contains(source.type())){
            String alias="row-"+rows.size();
            aliases.put(source.id(),alias);
            rows.add(new AssistanceApi.Document(alias,source.type(),source.label(),source.body()));
        }
        check(aliases.keySet().containsAll(order.preferred),409,"样例材料已更新，需要重新审核");
        var task=new AssistanceApi.Task(1,sample.price()==null?"RETURN":"PRICE",rows,sample.tracking(),
            sample.disputedLine(),"","rules");
        return new Pair(task,order.preferred.stream().map(aliases::get).toList());
    }
}
