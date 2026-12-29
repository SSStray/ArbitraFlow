package io.arbitraflow;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Component;
import java.time.Clock;
import java.util.*;
import static io.arbitraflow.Problem.check;

@Component
class CaseBook {
    record Ticket(String id,String scenario,String state,String owner,boolean senior,
                  long version,long dossier,String pendingTarget,Long dueAt,long createdAt) {}
    record Event(String actor,String kind,String audience,String body,long at) {}
    record Evidence(String lineId,String item,long paid,long refunded,long reserved) {}
    record Detail(Ticket ticket, Scenarios.Sample sample, List<Evidence> items,
                  List<Event> events, long limit, Map<String,Object> decision, List<Map<String,Object>> settlements,
                  List<String> checks,List<FollowUps.Round> rounds,List<FollowUps.Cue> cues) {}
    private static final RowMapper<Ticket> MAPPER = (r,i)->new Ticket(
        r.getString("id"),r.getString("scenario"),r.getString("state"),r.getString("owner_id"),
        r.getBoolean("senior"),r.getLong("revision"),r.getLong("dossier"),
        r.getString("pending_target"),r.getObject("due_at",Long.class),r.getLong("created_at"));

    final JdbcTemplate db;
    final Clock clock;
    CaseBook(JdbcTemplate db,Clock clock,ReviewApplication.DemoStore initialized) {
        this.db=db;
        this.clock=clock;
    }

    Ticket get(String id, boolean lock) {
        var rows=db.query("SELECT * FROM af_cases WHERE id=?"+(lock?" FOR UPDATE":""),MAPPER,id);
        check(!rows.isEmpty(),404,"工单不存在");
        return rows.getFirst();
    }

    List<Ticket> list() {
        return db.query("SELECT * FROM af_cases WHERE state NOT LIKE 'TEST%' ORDER BY created_at DESC, scenario",MAPPER);
    }

    WorkQueue.Snapshot queue(Accounts.User user) {
        long now=clock.millis();
        var amounts=new HashMap<String,Long>();
        var entries=db.query("""
            SELECT c.*, e.kind AS stage_event, e.at_ms AS stage_start
            FROM af_cases c LEFT JOIN af_events e ON e.seq=(
                SELECT MAX(s.seq) FROM af_events s WHERE s.case_id=c.id
                AND s.kind IN ('TRANSFER','DECISION','REPLY','TIMEOUT','SEND_BACK','EXPIRED'))
            WHERE c.state NOT LIKE 'TEST%'
            """,(r,i)->{
                var ticket=MAPPER.mapRow(r,i);
                long requested=amounts.computeIfAbsent(ticket.scenario(),code->Scenarios.get(code).requested());
                return WorkQueue.entry(ticket,user,Objects.toString(r.getString("stage_event"),""),
                    r.getLong("stage_start"),now,requested);
            });
        return WorkQueue.snapshot(now,entries);
    }

    List<Ticket> trials(String owner) {
        return db.query("""
            SELECT c.* FROM af_cases c JOIN af_events e ON e.case_id=c.id
            WHERE c.owner_id=? AND e.kind='TRIAL4' ORDER BY e.seq
            """,MAPPER,owner);
    }

    String create(String code) {
        return create(code,clock.millis());
    }

    String create(String code,long appliedAt) {
        var sample=Scenarios.get(code);
        String id=UUID.randomUUID().toString();
        db.update("INSERT INTO af_cases(id,scenario,state,created_at) VALUES(?,?,'OPEN',?)",id,code,appliedAt);
        for (var item: sample.lines())
            db.update("INSERT INTO af_lines(case_id,line_id,paid,refunded) VALUES(?,?,?,?)",
                id,item.id(),item.paid(),item.refunded());
        eventAt(id,"demo","CREATE","INTERNAL","收到争议申请",appliedAt);
        return id;
    }

    void event(String id,String actor,String kind,String audience,String body) {
        eventAt(id,actor,kind,audience,body,clock.millis());
    }

    private void eventAt(String id,String actor,String kind,String audience,String body,long at) {
        db.update("""
            INSERT INTO af_events(case_id,revision,actor,kind,audience,body,at_ms)
            SELECT id,revision,?,?,?,?,? FROM af_cases WHERE id=?
            """,actor,kind,audience,body,at,id);
    }

    void move(String id,String state) {
        db.update("UPDATE af_cases SET state=?,revision=revision+1 WHERE id=?",state,id);
    }

    List<Event> history(String id) {
        return db.query("SELECT * FROM af_events WHERE case_id=? ORDER BY seq",
            (r,i)->new Event(r.getString("actor"),r.getString("kind"),r.getString("audience"),
                r.getString("body"),r.getLong("at_ms")),id);
    }

    long limit(String id, Scenarios.Sample sample, boolean confirmed) {
        return db.queryForObject("SELECT refunded,reserved FROM af_lines WHERE case_id=? AND line_id=?",
            (r,i)->sample.ceiling(r.getLong(1),r.getLong(2),confirmed),id,sample.disputedLine());
    }

    Detail detail(String id) {
        var ticket=get(id,false);
        var sample=Scenarios.get(ticket.scenario);
        var items=sample.lines().stream().map(line -> db.queryForObject(
            "SELECT * FROM af_lines WHERE case_id=? AND line_id=?",
            (r,i)->new Evidence(line.id(),line.item(),r.getLong("paid"),r.getLong("refunded"),
                r.getLong("reserved")),id,line.id())).toList();
        var decision=db.queryForList("SELECT * FROM af_decisions WHERE case_id=? AND result<>'RETURNED' AND (result<>'DENY' OR ? IN ('APPROVAL','CLOSED'))",id,ticket.state);
        var orders=db.queryForList("""
            SELECT o.operation_id,o.status,o.expires_at,o.attempts,o.receipt,o.approved_by
            FROM af_orders o JOIN af_decisions d ON d.id=o.decision_id WHERE d.case_id=?
            ORDER BY o.expires_at,o.operation_id
            """,id);
        // Keep training snapshots behind the specialist endpoint and out of ticket/history responses.
        var events=history(id).stream().filter(e->!e.kind().equals("REVIEW_FILE")).map(e->switch(e.kind()) {
            case "RANK_NOTE","RANK_OK" -> new Event(e.actor(),e.kind(),e.audience(),
                e.kind().equals("RANK_OK")?"排序样本复核通过":"已提交证据排序反馈",e.at());
            default -> e;
        }).toList();
        if(ticket.state().startsWith("TEST"))
            events=events.stream().filter(e->Set.of("CREATE","REQUEST","REPLY").contains(e.kind())).toList();
        var rounds=FollowUps.rounds(events);
        boolean manual=ticket.state.equals("TEST_A");
        return new Detail(ticket,sample,items,events,limit(id,sample,true),
            decision.isEmpty()?null:decision.getFirst(),orders,
            manual?List.of():checks(sample,items),rounds,manual?List.of():FollowUps.cues(sample,rounds));
    }

    // Shared B/C baseline. No model calls or labels, only facts from the current order.
    static List<String> checks(Scenarios.Sample sample,List<Evidence> items) {
        var item=items.stream().filter(i->i.lineId.equals(sample.disputedLine())).findFirst().orElseThrow();
        var p=sample.price();
        if(p!=null) {
            long drop=Math.max(0,item.paid-p.listing());
            return List.of(p.comparable()?"同规格，申请在价保期内":"规格或价保期限需要复核",
                "店铺直降 "+yuan(drop)+"，累计已退 "+yuan(item.refunded)+"，占用 "+yuan(item.reserved),
                "券后 "+yuan(p.listing()-p.coupon())+"。平台优惠须另核店铺承诺。");
        }
        return List.of("本次只核对 "+item.lineId+"，其他商品退款分开计算。",
            "该行实付 "+yuan(item.paid)+"，已退 "+yuan(item.refunded)+"，占用 "+yuan(item.reserved),
            "同一包裹按商品分别验收，计费重量不能证明退回件数。");
    }

    private static String yuan(long fen) { return "¥"+java.math.BigDecimal.valueOf(fen,2).toPlainString(); }
}
