package io.arbitraflow;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.*;
import static io.arbitraflow.Problem.check;

/** Historical material is only a retrieval hint. It never receives a dossier reference. */
final class Comparisons {
    private Comparisons() {}

    record Guide(String id,String title,String rule,String question,String buyer,String merchant,String open) {}
    record History(String id,String query,List<String> rows) {}
    record Comparison(String state,String via,List<Guide> guides,List<String> buyer,List<String> merchant,
                      List<String> gaps,String history,List<String> promoted) {}
    record Generated(Comparison comparison,AssistanceApi.Inquiry phrasing) {}
    record Brief(long dossier,Comparison comparison,String reviewedQuestion,AssistanceApi.Inquiry phrasing) {}
    record Choice(String guide) {}

    static List<History> history(CaseBook book,ObjectMapper json,String id,String kind) {
        var records=book.db.queryForList("""
            SELECT e.body FROM af_events e JOIN af_cases c ON e.case_id=c.id
            WHERE e.kind='RANK_OK' AND e.case_id<>? AND c.state NOT LIKE 'TEST%'
            AND e.body LIKE '{%' AND c.scenario LIKE ?
            ORDER BY e.seq DESC LIMIT 100
            """,String.class,id,kind.equals("PRICE")?"P%":"R%");
        var result=new ArrayList<History>();
        var seen=new HashSet<List<String>>();
        for(var body:records) {
            try {
                var accepted=json.readValue(body,FeedbackApi.Accepted.class);
                var pair=accepted.snapshot().pair();
                if(!kind.equals(pair.task().kind()))continue;
                var rows=pair.task().sources().stream().filter(s->pair.preferred().contains(s.id()))
                    .filter(s->kind.equals("PRICE")?Set.of("BUYER","SHOP").contains(s.type()):s.type().equals("INTAKE"))
                    .map(AssistanceApi.Document::body).toList();
                if(!rows.isEmpty() && rows.size()==pair.preferred().size() && seen.add(rows))
                    result.add(new History("H"+result.size(),accepted.query(),rows));
                if(result.size()==24)break;
            } catch(java.io.IOException ignored) {
                // An incompatible historic format must not prevent current case review.
            }
        }
        return List.copyOf(result);
    }

    private static List<String> references(List<String> ids,Map<String,String> aliases) {
        check(ids!=null && ids.size()<=6 && new HashSet<>(ids).size()==ids.size()
            && ids.stream().allMatch(i->i!=null && aliases.containsKey(i)),502,"假设包含非本案引用");
        return ids.stream().map(aliases::get).toList();
    }

    static Comparison checked(Comparison c,Map<String,String> aliases,List<History> history,String kind) {
        check(c!=null && c.state!=null && c.via!=null && c.history!=null
            && Set.of("MODEL","RETRIEVAL").contains(c.via)
            && (kind.equals("ANY")?"UNVERIFIED".equals(c.state):Set.of("GAP","CONFLICT","BUYER_LEAD","MERCHANT_LEAD").contains(c.state))
            && c.guides!=null && !c.guides.isEmpty() && c.guides.size()<=3,502,"无法核实假设来源");
        var prefix=switch(kind){ case "PRICE"->"P-"; case "RETURN"->"R-"; default->"G-"; };
        var seen=new HashSet<String>();
        for(var g:c.guides) {
            check(g!=null && g.id!=null && g.id.matches("[PGR]-[A-Z-]{2,20}") && seen.add(g.id)
                && (g.id.startsWith(prefix)||g.id.equals("G-ORIGINAL"))
                && java.util.stream.Stream.of(g.title,g.rule,g.question,g.buyer,g.merchant,g.open)
                    .allMatch(v->v!=null&&!v.isBlank()&&v.length()<=140&&!v.matches("(?s).*(批准赔付|直接退款|自动结案|转账|验证码|银行卡|https?://).*")),
                502,"核查指引格式或范围错误");
        }
        var promoted=references(c.promoted,aliases);
        check(c.history.isEmpty()?promoted.isEmpty():!promoted.isEmpty() && history.stream().anyMatch(h->h.id.equals(c.history)),
            502,"复核经验来源不匹配");
        return new Comparison(c.state,c.via,c.guides,references(c.buyer,aliases),references(c.merchant,aliases),
            references(c.gaps,aliases),c.history,promoted);
    }
}
