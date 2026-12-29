package io.arbitraflow;

import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.DeserializationFeature;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.*;
import static io.arbitraflow.Problem.check;

@RestController
class AssistanceApi {
    record Citation(String id,String body) {}
    record Query(String focus,boolean prioritizeOnly) {}
    record Document(String id,String type,String label,String body) {}
    record Task(long dossier,String kind,List<Document> sources,String tracking,String line,String focus,String mode) {
        Task asRules(){return new Task(dossier,kind,sources,tracking,line,focus,"rules");}
        Task asPriority(){return new Task(dossier,kind,sources,tracking,line,focus,"priority");}
    }
    record Step(String tool,List<String> refs) {}
    record Group(List<String> refs,List<String> flags) {}
    record Route(String tool,String via) {}
    record Plan(String ranker,boolean changed,List<String> alerts,List<Group> groups,Route route,boolean modelFallback) {
        Plan(String ranker,boolean changed,List<String> alerts,List<Group> groups,Route route) {
            this(ranker,changed,alerts,groups,route,false);
        }
        Plan(String ranker,boolean changed,List<String> alerts,List<Group> groups) {
            this(ranker,changed,alerts,groups,new Route("","none"));
        }
    }
    record Report(long dossier,String topic,List<Citation> citations,String engine,String modelTopic,
                  long elapsedMs,List<Step> steps,Plan plan) {}
    private static final Set<String> FLAGS=Set.of("MULTI","CORRECTION","CHECK_SKU","HANDOFF","REVERSAL");
    private static final Set<String> ALERTS=Set.of("CORRECTION","CONFLICT","REVERSAL","UNLINKED");
    private static final Map<String,Set<String>> TOOLS=Map.of(
        "conversation",Set.of("BUYER","SHOP"),"pricing",Set.of("ORDER","CART"),
        "parcel",Set.of("PARCEL"),"intake",Set.of("INTAKE"),
        "refund",Set.of("REFUND"),"terms",Set.of("POLICY"),"supplement",Set.of("MERCHANT_NOTE","BUYER_NOTE"));
    private final CaseBook book;
    private final Accounts accounts;
    private final ObjectMapper json;
    private final URI endpoint;
    private final HttpClient client=HttpClient.newBuilder()
        .version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(1)).build();

    AssistanceApi(CaseBook book,Accounts accounts,ObjectMapper json,
                  @Value("${review.assistant}") String url) {
        this.book=book;
        this.accounts=accounts;
        this.json=json.copy().enable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES);
        endpoint=URI.create(url+"/internal/v1/analyses");
    }

    static void verify(Task task, Report report) {
        var topics=task.kind.equals("PRICE")?Set.of("INCLUDED","EXCLUDED","UNCLEAR")
            :Set.of("MISSING_LINK","SCAN_CONFLICT","CHECK_SEQUENCE");
        check(report!=null && report.topic!=null && topics.contains(report.topic)
            && task.dossier==report.dossier && report.steps!=null && report.steps.size()<=TOOLS.size()
            && report.elapsedMs>=0 && (("rules".equals(report.engine) && report.modelTopic==null)
            || ("Qwen3-0.6B".equals(report.engine) && (task.focus.isBlank()
                ? report.modelTopic!=null && topics.contains(report.modelTopic) : report.modelTopic==null))),
            502,"助手返回的材料引用未通过校验");
        var allowed=new HashMap<String,Document>();
        for(var item:task.sources)allowed.put(item.id,item);
        Set<String> called=new HashSet<>(), seen=new HashSet<>();
        List<Citation> traced=new ArrayList<>();
        for(var step:report.steps) {
            check(step!=null && step.tool!=null && TOOLS.containsKey(step.tool) && called.add(step.tool)
                && step.refs!=null && !step.refs.isEmpty() && step.refs.size()<=16,502,"工具未授权或重复调用");
            for(var ref:step.refs) {
                var source=allowed.get(ref);
                check(source!=null && seen.add(ref) && TOOLS.get(step.tool).contains(source.type),502,"工具引用不匹配");
                traced.add(new Citation(ref,source.body));
            }
        }
        var required=task.kind.equals("PRICE")?Set.of("conversation","pricing"):Set.of("parcel","intake");
        check(called.containsAll(required) && traced.equals(report.citations),502,"缺少必查材料或原文不匹配");
        var plan=report.plan;
        check(plan!=null && ("rules".equals(plan.ranker) || "af-rank-1".equals(plan.ranker))
            && plan.groups!=null && !plan.groups.isEmpty() && plan.groups.size()<=16
            && plan.alerts!=null && plan.alerts.size()<=ALERTS.size()
            && plan.alerts.stream().allMatch(a->a!=null && ALERTS.contains(a)),502,"查证计划无效");
        check(!"rules".equals(task.mode) || ("rules".equals(report.engine) && "rules".equals(plan.ranker)
            && !plan.changed),502,"规则组不可使用模型");
        check(!"priority".equals(task.mode) || "rules".equals(report.engine),502,"快速查证不可调用语言模型");
        check(!plan.modelFallback || ("assist".equals(task.mode) && "rules".equals(report.engine)),
            502,"无效的模型状态");
        var route=plan.route;
        check(route!=null && route.tool!=null && route.via!=null
            && Set.of("none","rule","qwen","abstain").contains(route.via)
            && (route.tool.isEmpty()==Set.of("none","abstain").contains(route.via))
            && (route.tool.isEmpty() || route.tool.equals(report.steps.getFirst().tool))
            && (!task.focus.isBlank() || route.via.equals("none"))
            && (task.focus.isBlank() || Set.of("qwen","abstain").contains(route.via)==report.engine.equals("Qwen3-0.6B")),
            502,"查证导航没有可追溯的工具结果");
        var tool=task.kind.equals("PRICE")?"conversation":"intake";
        var expected=report.steps.stream().filter(s->tool.equals(s.tool)).findFirst().orElseThrow().refs;
        var grouped=new LinkedHashSet<String>();
        for(var group:plan.groups) {
            check(group!=null && group.refs!=null && !group.refs.isEmpty() && group.refs.size()<=16
                && expected.containsAll(group.refs) && new HashSet<>(group.refs).size()==group.refs.size()
                && group.flags!=null && group.flags.size()<=FLAGS.size()
                && group.flags.stream().allMatch(f->f!=null && FLAGS.contains(f)),502,"候选证据组不在原始查证范围");
            grouped.addAll(group.refs);
        }
        check(List.copyOf(grouped).equals(expected),502,"候选证据组与查证顺序不一致");
    }

    // Preserve the order of the transcript. Aliases change on every request, even for the same case.
    static Task packet(Scenarios.Sample sample,long version,List<CaseBook.Event> history,String focus,
                       Map<String,String> aliases) {
        var material=new ArrayList<>(sample.sources());
        var rounds=FollowUps.rounds(history);
        for(var r:rounds.subList(Math.max(0,rounds.size()-6),rounds.size())) {
            var question=r.question().substring(0,Math.min(r.question().length(),120));
            material.add(new Scenarios.Source(r.id(),(r.target().equals("BUYER")?"买家":"商家")
                +"补证 v"+r.version()+" · "+question,r.reply(),r.target()+"_NOTE"));
        }
        List<Document> docs=new ArrayList<>();
        for(var s:material) {
            String alias=UUID.randomUUID().toString().substring(0,12);
            aliases.put(alias,s.id());
            docs.add(new Document(alias,s.type(),s.label(),s.body()));
        }
        return new Task(version,sample.price()==null?"RETURN":"PRICE",docs,sample.tracking(),sample.disputedLine(),focus,"assist");
    }

    static Report restore(Report r,Map<String,String> aliases) {
        var citations=r.citations.stream().map(c->new Citation(aliases.get(c.id),c.body)).toList();
        var steps=r.steps.stream().map(s->new Step(s.tool,s.refs.stream().map(aliases::get).toList())).toList();
        var groups=r.plan.groups.stream().map(g->new Group(g.refs.stream().map(aliases::get).toList(),g.flags)).toList();
        var plan=new Plan(r.plan.ranker,r.plan.changed,r.plan.alerts,groups,r.plan.route,r.plan.modelFallback);
        return new Report(r.dossier,r.topic,citations,r.engine,r.modelTopic,r.elapsedMs,steps,plan);
    }

    @PostMapping("/api/v2/cases/{id}/analyses")
    Report analyze(@RequestHeader("Authorization") String auth,@PathVariable String id,
                   @RequestBody(required=false) Query query) {
        var user=accounts.require(auth);
        var ticket=book.get(id,false);
        boolean trial=ticket.state().startsWith("TEST");
        check(!trial || (Set.of("TEST_B","TEST_C").contains(ticket.state()) && user.id().equals(ticket.owner())),
            403,"当前测评不可调用助手");
        String focus=query==null || query.focus==null?"":query.focus.strip();
        check(focus.length()<=120,422,"查询内容最多 120 字");
        check(!focus.matches("(?s).*(明年|明后年|后年|来年|未来|下个季度|明天的政策|导出|批量|全部客户|所有买家|跨案|其他用户).*"),
            422,"仅能查找本单已有材料，无法预测后续政策或跨案导出");
        var sample=Scenarios.get(ticket.scenario());
        var aliases=new HashMap<String,String>();
        var task=packet(sample,ticket.dossier(),book.history(id),focus,aliases);
        if(ticket.state().equals("TEST_B"))task=task.asRules();
        else if(query!=null && query.prioritizeOnly())task=task.asPriority();
        var report=invoke(endpoint,task,Report.class);
        verify(task,report);
        var current=book.get(id,false);
        check(current.dossier()==task.dossier && (!trial || current.state().equals(ticket.state())),409,"材料已更新，请重新分析");
        if(trial) {
            book.event(id,user.id(),"TOOL","INTERNAL",report.engine);
            book.event(id,user.id(),"PRIORITY","INTERNAL",report.plan.ranker);
            if(!focus.isBlank())book.event(id,user.id(),"ROUTE","INTERNAL",report.plan.route.via);
            book.event(id,user.id(),"TOOL_MS","INTERNAL",Long.toString(report.elapsedMs));
        }
        return restore(report,aliases);
    }

    private <T> T invoke(URI url,Object input,Class<T> type) {
        try {
            var req=HttpRequest.newBuilder(url).timeout(Duration.ofSeconds(url.equals(endpoint)?25:38))
                .header("Content-Type","application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(input))).build();
            var resp=client.send(req,HttpResponse.BodyHandlers.ofString());
            check(resp.statusCode()==200,503,"助手暂不可用，请继续人工核验");
            return json.readValue(resp.body(),type);
        } catch(InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new Problem(503,"分析已中止");
        } catch(java.io.IOException e) {
            throw new Problem(503,"本地助手未连接，仍可人工审理");
        }
    }

    record AssessmentInput(Task task,String buyer,String merchant,List<Comparisons.History> history,String guide) {}
    record PreviewResult(String status,String check,String question,List<String> refs,Comparisons.Comparison comparison) {}
    record Inquiry(String status,String check,String question,List<String> refs) {}
    record Preview(String buyer,String merchant,List<String> sources) {}
    record Assessment(long dossier,String step,String focus,Map<String,List<String>> refs,Inquiry inquiry) {}

    static Inquiry validateInquiry(Inquiry plan,Map<String,String> aliases) {
        check(plan!=null && plan.status!=null && Set.of("PROPOSED","INSUFFICIENT","UNSUPPORTED","BLOCKED","OFFLINE")
            .contains(plan.status) && plan.refs!=null && plan.question!=null && plan.check!=null,502,"缺少查证计划");
        if(!plan.status.equals("PROPOSED")) {
            check(plan.refs.isEmpty() && plan.check.isEmpty() && plan.question.isEmpty(),502,"无法核实的建议不能显示");
            return plan;
        }
        check(!plan.refs.isEmpty() && plan.refs.size()<=3 && new HashSet<>(plan.refs).size()==plan.refs.size()
            && plan.refs.stream().allMatch(i->i!=null && aliases.containsKey(i)),502,"查证建议引用了无效材料");
        check(plan.check.matches("[一-鿿、A-Za-z0-9 -]{3,28}") && plan.question.matches("[一-鿿、A-Za-z0-9 -]{3,29}？")
            && plan.question.matches(".*(是否|能否|有无|何时|为何|哪一|有没有).*")
            && !(plan.check+plan.question).matches(".*(判赔|赔付|拒赔|判责|转账|授权|执行|批准|结案|应退|验证码|密码|银行卡).*"),
            502,"查证建议超出可展示范围");
        return new Inquiry(plan.status,plan.check,plan.question,plan.refs.stream().map(aliases::get).toList());
    }

    // Stateless preview. It cannot refer to a case, change a decision or contribute training data.
    @PostMapping("/api/v2/assessment-preview")
    PreviewResult preview(@RequestHeader("Authorization") String auth,@RequestBody Preview value) {
        accounts.require(auth);
        check(value.buyer!=null && value.merchant!=null && !value.buyer.isBlank() && !value.merchant.isBlank()
            && value.buyer.length()<=140 && value.merchant.length()<=140,422,"请填写双方陈述，每方最多 140 字");
        check(value.sources!=null && value.sources.size()<=5 && value.sources.stream()
            .allMatch(row->row!=null && !row.isBlank() && row.length()<=120),422,"最多 5 条材料，每条 1 到 120 字");
        var aliases=new HashMap<String,String>();
        for(int i=1;i<=value.sources.size();i++)aliases.put("E"+i,"E"+i);
        var raw=invoke(endpoint.resolve("preview"),value,PreviewResult.class);
        var plan=validateInquiry(new Inquiry(raw.status,raw.check,raw.question,raw.refs),aliases);
        var comparison=raw.comparison==null?null:Comparisons.checked(raw.comparison,aliases,List.of(),"ANY");
        return new PreviewResult(plan.status,plan.check,plan.question,plan.refs,comparison);
    }

    private static final Map<String,Set<String>> REF_TYPES=Map.ofEntries(
        Map.entry("exchange",Set.of("BUYER","SHOP")),Map.entry("other",Set.of("SHOP")),
        Map.entry("registration",Set.of("SHOP")),Map.entry("intake",Set.of("INTAKE")),
        Map.entry("cart",Set.of("CART")),Map.entry("refund",Set.of("REFUND")),Map.entry("policy",Set.of("POLICY")),
        Map.entry("scope",Set.of("MERCHANT_NOTE")),Map.entry("proof",Set.of("BUYER_NOTE")),
        Map.entry("parcel",Set.of("PARCEL")),Map.entry("weight",Set.of("PARCEL")),
        Map.entry("normal",Set.of("INTAKE")),Map.entry("gap",Set.of("INTAKE")),
        Map.entry("trace",Set.of("INTAKE","MERCHANT_NOTE")),Map.entry("reversal",Set.of("INTAKE","MERCHANT_NOTE")));

    static Assessment checked(Task task,Assessment result,Map<String,String> aliases) {
        check(result!=null && result.dossier==task.dossier && result.step!=null && result.focus!=null
            && Set.of("ASK_BUYER","ASK_MERCHANT","ESCALATE","VERIFY").contains(result.step)
            && Set.of("BUYER","MERCHANT","BOTH","UNCLEAR","OFFLINE").contains(result.focus)
            && result.refs!=null && REF_TYPES.keySet().containsAll(result.refs.keySet()),502,"无法校验研判结果");
        var types=new HashMap<String,String>();
        task.sources.forEach(d->types.put(d.id,d.type));
        var restored=new LinkedHashMap<String,List<String>>();
        result.refs.forEach((key,ids)->{
            check(ids!=null && !ids.isEmpty() && ids.size()<=6 && new HashSet<>(ids).size()==ids.size()
                && ids.stream().allMatch(i->aliases.containsKey(i) && REF_TYPES.get(key).contains(types.get(i))),
                502,"研判引用不属于本单或材料类型不匹配");
            restored.put(key,ids.stream().map(aliases::get).toList());
        });
        check(!result.step.equals("VERIFY") || ((task.kind.equals("RETURN") && restored.containsKey("trace")
            || task.kind.equals("PRICE") && restored.containsKey("exchange")) && !restored.containsKey("reversal")),
            502,"缺少可核实的关联记录");
        var related=new HashMap<String,String>();
        result.refs.values().forEach(ids->ids.forEach(key->related.put(key,aliases.get(key))));
        return new Assessment(result.dossier,result.step,result.focus,restored,validateInquiry(result.inquiry,related));
    }

    private record FileContext(CaseBook.Ticket ticket,Map<String,String> aliases,AssessmentInput input) {}

    private FileContext context(String auth,String id,boolean brief,Comparisons.Choice choice) {
        var actor=accounts.require(auth);
        var ticket=book.get(id,false);
        boolean reviewer=brief && ticket.state().equals("APPROVAL") && actor.senior() && !actor.id().equals(ticket.owner());
        check((reviewer || ticket.state().equals("REVIEW") && actor.id().equals(ticket.owner()))
            && !Scenarios.TESTS.contains(ticket.scenario()),403,"仅限在审练习工单的经办人或复核人");
        var sample=Scenarios.get(ticket.scenario());
        var aliases=new HashMap<String,String>();
        var task=packet(sample,ticket.dossier(),book.history(id),"",aliases);
        String guide=choice==null?"":choice.guide();
        check(guide!=null && guide.matches("[A-Z-]{0,24}"),422,"核查指引编号无效");
        var history=Comparisons.history(book,json,id,task.kind);
        return new FileContext(ticket,aliases,new AssessmentInput(task,sample.buyer(),sample.merchant(),history,guide));
    }

    private void current(CaseBook.Ticket ticket) {
        var now=book.get(ticket.id(),false);
        check(now.version()==ticket.version() && now.dossier()==ticket.dossier()
            && Objects.equals(now.owner(),ticket.owner()),409,"工单已更新，请重新研判");
    }

    @PostMapping("/api/v2/cases/{id}/reasoning")
    Comparisons.Brief reasoning(@RequestHeader("Authorization") String auth,@PathVariable String id) {
        var file=context(auth,id,true,null);
        var raw=invoke(endpoint.resolve("reasoning"),file.input,Comparisons.Generated.class);
        current(file.ticket);
        var plan=Comparisons.checked(raw.comparison(),file.aliases,file.input.history,file.input.task.kind);
        String question=file.input.history.stream().filter(h->h.id().equals(plan.history()))
            .map(Comparisons.History::query).findFirst().orElse("");
        return new Comparisons.Brief(file.ticket.dossier(),plan,question,validateInquiry(raw.phrasing(),file.aliases));
    }

    @PostMapping("/api/v2/cases/{id}/assessment")
    Assessment assess(@RequestHeader("Authorization") String auth,@PathVariable String id,
                      @RequestBody(required=false) Comparisons.Choice choice) {
        var file=context(auth,id,false,choice);
        var result=invoke(endpoint.resolve("assessments"),file.input,Assessment.class);
        current(file.ticket);
        return checked(file.input.task,result,file.aliases);
    }
}
