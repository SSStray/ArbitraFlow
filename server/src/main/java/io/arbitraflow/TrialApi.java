package io.arbitraflow;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.web.bind.annotation.*;
import org.springframework.transaction.annotation.Transactional;
import java.util.*;
import static io.arbitraflow.Problem.check;

/** Multi-round simulation. No authorizations, customer notifications or settlement writes. */
@RestController
@RequestMapping("/api/v2/trials")
class TrialApi {
    record Score(int round,String participant,String scenario,String arm,long elapsedMs,String action,
                 boolean matched,boolean keyEvidence,boolean asked,String engine,boolean interrupted,
                 int citedKeys,int expectedKeys,int citedCount,long assistantMs,
                 long activeMs,long firstMs,String lastAction,boolean finalMatched,int requests,
                 boolean firstUseful,int redundant,String ranker,int viewed,int located,
                 int adopted,int drafts,int edited,int failed,boolean resumed,int reports,int modelCalls,
                 int lookups,int semanticHits,int abstained) {}
    record Usage(long activeMs,int viewed,int located,int adopted,int drafts,int edited,int failed) {}
    record Attempt(CaseActions.Request request,Usage usage) {}
    record Turn(String choice,List<String> refs,Set<String> fields,Usage usage) {}
    record Outcome(Score score,CaseBook.Detail next) {}
    record Board(int completed,boolean active,List<Score> scores) {}
    private final CaseBook book;
    private final CaseActions actions;
    private final Accounts accounts;
    private final ObjectMapper json;

    TrialApi(CaseBook book,CaseActions actions,Accounts accounts,ObjectMapper json) {
        this.book=book;this.actions=actions;this.accounts=accounts;this.json=json;
    }

    // One case per family in each arm per desk. Each new round rotates the three desks.
    static String arm(String owner,String code,int round) {
        int desk=List.of("agent1","agent2","agent3").indexOf(owner);
        int offset=code.charAt(code.length()-1)-'A'+(code.startsWith("R")?1:0);
        return List.of("A","B","C").get((desk+offset+round-1)%3);
    }

    private String participant(String auth) {
        var user=accounts.require(auth);
        check(!user.senior(),403,"请使用客服席位参加测评");
        return user.id();
    }

    @PostMapping("/next")
    @Transactional
    public CaseBook.Detail next(@RequestHeader("Authorization") String auth) {
        String owner=participant(auth);
        // Serialize simultaneous starts by locking one permanent sample row.
        book.db.queryForList("SELECT id FROM af_cases WHERE state NOT LIKE 'TEST%' ORDER BY id LIMIT 1 FOR UPDATE");
        var attempts=book.trials(owner);
        for(var t:attempts)if(!t.state().equals("TEST_DONE")){
            book.event(t.id(),owner,"RESUME","INTERNAL","恢复未完成题目");
            return book.detail(t.id());
        }
        int n=Scenarios.TESTS.size(), round=attempts.size()/n+1;
        var remaining=new ArrayList<>(Scenarios.TESTS);
        for(int i=(round-1)*n;i<attempts.size();i++)remaining.remove(attempts.get(i).scenario());
        Collections.shuffle(remaining);
        String code=remaining.getFirst(), group=arm(owner,code,round);
        String id=book.create(code);
        book.db.update("UPDATE af_cases SET owner_id=?,state=? WHERE id=?",owner,"TEST_"+group,id);
        book.event(id,owner,"TRIAL4","INTERNAL",String.valueOf(round));
        return book.detail(id);
    }

    @GetMapping
    Board board(@RequestHeader("Authorization") String auth) throws Exception {
        String owner=accounts.require(auth).id();
        var rows=book.db.queryForList("SELECT body FROM af_events WHERE kind='TRIAL4_SCORE' ORDER BY seq",String.class);
        List<Score> scores=new ArrayList<>();
        for(String row:rows)scores.add(json.readValue(row,Score.class));
        return new Board((int)scores.stream().filter(s->s.participant.equals(owner)).count(),
            book.trials(owner).stream().anyMatch(t->!t.state().equals("TEST_DONE")),scores);
    }

    @PostMapping("/{id}/{action}")
    @Transactional(rollbackFor=Exception.class)
    public Outcome submit(@RequestHeader("Authorization") String auth,@PathVariable String id,
                          @PathVariable String action,@RequestBody Attempt attempt) throws Exception {
        String owner=participant(auth);
        var req=attempt.request;
        var usage=attempt.usage;
        check(req!=null && usage!=null && usage.activeMs>=0 && usage.activeMs<=86_400_000
            && List.of(usage.viewed,usage.located,usage.adopted,usage.drafts,usage.edited,usage.failed)
                    .stream().allMatch(v->v>=0 && v<=10000),422,"缺少有效的本轮操作统计");
        var t=book.get(id,true);
        check(owner.equals(t.owner()),403,"仅测评本人可提交");
        check(Set.of("TEST_A","TEST_B","TEST_C").contains(t.state()) && t.version()==req.version()
            && t.dossier()==req.dossier(),409,"当前测评已结束或版本过期");
        String choice=switch(action) {
            case "decisions" -> {
                actions.validateDecision(t,Scenarios.get(t.scenario()),req);
                yield req.result();
            }
            case "transfer" -> { CaseActions.required(req.reason()); yield "TRANSFER"; }
            case "evidence-requests" -> {
                CaseActions.required(req.text());
                check("BUYER".equals(req.target()) || "MERCHANT".equals(req.target()),422,"补证对象无效");
                yield "ASK_"+req.target();
            }
            case "skip" -> "SKIP";
            default -> throw new Problem(422,"不支持的测评操作");
        };
        var refs=req.refs()==null?List.<String>of():req.refs();
        var sample=Scenarios.get(t.scenario());
        var history=book.history(id);
        var start=history.stream().filter(e->e.kind().equals("TRIAL4")).findFirst()
            .orElseThrow(()->new Problem(409,"请从本版测评入口开始"));
        var rounds=FollowUps.rounds(history);
        var valid=new HashSet<String>();
        sample.sources().forEach(s->valid.add(s.id()));
        rounds.forEach(r->valid.add(r.id()));
        check(refs.size()<=valid.size() && valid.containsAll(refs)
            && new HashSet<>(refs).size()==refs.size(),422,"测评引用无效");
        if(choice.startsWith("ASK_")) {
            check(rounds.size()<3,422,"已回放三轮，请转交、完成人工处理或跳过");
            var answer=FollowUps.answer(sample,req.target(),req.text(),rounds);
            book.event(id,owner,"TURN4","INTERNAL",json.writeValueAsString(new Turn(choice,refs,answer.covered(),usage)));
            book.event(id,owner,"REQUEST",req.target(),req.text());
            book.db.update("UPDATE af_cases SET dossier=dossier+1,revision=revision+1 WHERE id=?",id);
            book.event(id,"demo:"+req.target(),"REPLY",req.target(),answer.text());
            return new Outcome(null,book.detail(id));
        }
        var turns=new ArrayList<Turn>();
        long firstAt=book.clock.millis();
        for(var e:history)if(e.kind().equals("TURN4")){
            if(turns.isEmpty())firstAt=e.at();
            turns.add(json.readValue(e.body(),Turn.class));
        }
        turns.add(new Turn(choice,refs,Set.of(),usage));
        var first=turns.getFirst();
        boolean asked=!rounds.isEmpty();
        boolean firstUseful=asked && useful(t.scenario(),first);
        boolean finalMatch=switch(t.scenario()) {
            case "P04-B","R04-B" -> paidAsRequested(choice,req,sample);
            case "R04-A" -> paidAsRequested(choice,req,sample) && rounds.stream()
                .anyMatch(r->refs.contains(r.id()) && FollowUps.validBasis(sample,r));
            case "P04-C" -> "DENY".equals(choice);
            case "P04-A","R04-C" -> "TRANSFER".equals(choice);
            default -> false;
        };
        boolean firstMatch=asked?firstUseful:!t.scenario().equals("R04-A") && finalMatch;
        var covered=new HashSet<String>();
        var citations=new HashSet<String>();
        int redundant=0;
        for(var turn:turns){
            citations.addAll(turn.refs);
            if(turn.choice.startsWith("ASK_") && !covered.addAll(turn.fields))redundant++;
        }
        var keys=sample.scoringKey();
        int hits=(int)keys.stream().filter(citations::contains).count();
        long elapsed=history.stream().filter(e->e.kind().equals("TOOL_MS")).mapToLong(e->Long.parseLong(e.body())).sum();
        String engine=history.stream().filter(e->e.kind().equals("TOOL")).map(CaseBook.Event::body)
            .reduce((a,b)->a.equals("Qwen3-0.6B")?a:b).orElse("none");
        String ranker=history.stream().filter(e->e.kind().equals("PRIORITY")).map(CaseBook.Event::body)
            .reduce((a,b)->a.startsWith("af-rank-")?a:b).orElse("none");
        long wall=Math.max(0,book.clock.millis()-start.at());
        long active=turns.stream().mapToLong(v->v.usage.activeMs).sum();
        boolean resumed=history.stream().anyMatch(e->e.kind().equals("RESUME"));
        var score=new Score(Integer.parseInt(start.body()),owner,t.scenario(),t.state().substring(5),
            wall,first.choice,firstMatch,hits==keys.size(),asked,engine,"SKIP".equals(choice),
            hits,keys.size(),citations.size(),elapsed,Math.min(wall,active),firstAt-start.at(),
            choice,finalMatch,rounds.size(),firstUseful,redundant,ranker,
            turns.stream().mapToInt(v->v.usage.viewed).sum(),turns.stream().mapToInt(v->v.usage.located).sum(),
            turns.stream().mapToInt(v->v.usage.adopted).sum(),turns.stream().mapToInt(v->v.usage.drafts).sum(),
            turns.stream().mapToInt(v->v.usage.edited).sum(),turns.stream().mapToInt(v->v.usage.failed).sum(),resumed,
            (int)history.stream().filter(e->e.kind().equals("TOOL")).count(),
            (int)history.stream().filter(e->e.kind().equals("TOOL") && e.body().equals("Qwen3-0.6B")).count(),
            (int)history.stream().filter(e->e.kind().equals("ROUTE")).count(),
            (int)history.stream().filter(e->e.kind().equals("ROUTE") && e.body().equals("qwen")).count(),
            (int)history.stream().filter(e->e.kind().equals("ROUTE") && Set.of("none","abstain").contains(e.body())).count());
        book.move(id,"TEST_DONE");
        book.event(id,owner,"TRIAL4_SCORE","INTERNAL",json.writeValueAsString(score));
        return new Outcome(score,null);
    }

    private static boolean paidAsRequested(String action,CaseActions.Request req,Scenarios.Sample sample) {
        return "GRANT".equals(action) && Objects.equals(req.amountFen(),sample.requested());
    }

    private static boolean useful(String code,Turn turn) {
        return switch(code){
            case "R04-A" -> turn.fields.containsAll(Set.of("LINK","SCAN"));
            case "P04-A" -> turn.fields.contains("SCOPE") || turn.fields.contains("BUYER_PROOF");
            case "R04-C" -> turn.fields.contains("BUYER_PROOF") || turn.fields.contains("LINK");
            default -> false;
        };
    }
}
