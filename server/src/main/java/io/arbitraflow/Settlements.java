package io.arbitraflow;

import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import static io.arbitraflow.Problem.check;

@Service
class Settlements {
    record Job(String operationId,String caseId,String lineId,long amountFen) {}
    record Confirmation(Job job,String receipt) {}
    private final CaseBook book;
    private final long lifetime;

    Settlements(CaseBook book,@Value("${review.authorization-seconds}") long seconds) {
        this.book=book;
        lifetime=seconds*1000;
    }

    // Called only inside the locked case transaction. No model data is used here.
    void authorize(String id,String actor) {
        var t=book.get(id,true);
        var d=book.db.queryForMap("SELECT * FROM af_decisions WHERE case_id=? AND result='GRANT'",id);
        var sample=Scenarios.get(t.scenario());
        long amount=((Number)d.get("amount")).longValue();
        check(((Number)d.get("dossier")).longValue()==t.dossier(),409,"卷宗已变更");
        check(amount<=book.limit(id,sample,true),409,"可用余额发生变化");
        int count=book.db.update("""
            UPDATE af_lines SET reserved=reserved+? WHERE case_id=? AND line_id=?
            AND paid-refunded-reserved>=?
            """,amount,id,d.get("line_id"),amount);
        check(count==1,409,"可用余额不足");
        book.db.update("""
            INSERT INTO af_orders(operation_id,decision_id,approved_by,expires_at,status)
            VALUES(?,?,?,?,'READY')
            """,UUID.randomUUID().toString(),d.get("id"),actor,book.clock.millis()+lifetime);
        book.move(id,"QUEUED");
        book.event(id,actor,"APPROVE","INTERNAL","已授权，等待模拟执行");
    }

    private static final String JOB_SQL="""
        SELECT o.operation_id,d.case_id,d.line_id,d.amount
        FROM af_orders o JOIN af_decisions d ON d.id=o.decision_id
        """;

    private List<Job> jobs(String where,Object... args) {
        return book.db.query(JOB_SQL+where,(r,i)->new Job(r.getString(1),r.getString(2),
            r.getString(3),r.getLong(4)),args);
    }

    @Transactional
    public Optional<Job> claim() {
        long now=book.clock.millis();
        String eligible=" ((status='READY' AND expires_at>?) OR (status='PENDING' AND lease_until<=?))";
        var candidates=jobs("WHERE"+eligible+" ORDER BY expires_at LIMIT 1",now,now);
        if(candidates.isEmpty()) return Optional.empty();
        Job job=candidates.getFirst();
        int count=book.db.update("""
            UPDATE af_orders SET status='PENDING',attempts=attempts+1,lease_until=?
            WHERE operation_id=? AND
            """+eligible,now+15000,job.operationId(),now,now);
        return count==1 ? Optional.of(job):Optional.empty();
    }

    @Transactional
    public void confirm(Confirmation confirmation) {
        var job=confirmation.job();
        check(job!=null && job.operationId()!=null,422,"回执缺少关联单号");
        var orders=jobs("WHERE operation_id=?",job.operationId());
        check(orders.size()==1 && orders.getFirst().equals(job),409,"回执金额或目标不匹配");
        check(("SIM-"+job.operationId()).equals(confirmation.receipt()),409,"模拟回执编号不匹配");
        book.get(job.caseId(),true);
        String state=book.db.queryForObject("SELECT status FROM af_orders WHERE operation_id=?",
            String.class,job.operationId());
        if("SUCCESS".equals(state)) return;
        check("PENDING".equals(state),409,"未领取或已过期的执行单");
        book.db.update("UPDATE af_orders SET status='SUCCESS',receipt=?,confirmed_at=? WHERE operation_id=?",
            confirmation.receipt(),book.clock.millis(),job.operationId());
        int count=book.db.update("""
            UPDATE af_lines SET reserved=reserved-?,refunded=refunded+?
            WHERE case_id=? AND line_id=? AND reserved>=?
            """,job.amountFen(),job.amountFen(),job.caseId(),job.lineId(),job.amountFen());
        check(count==1,409,"占额不一致，需要核对");
        book.move(job.caseId(),"CLOSED");
        book.event(job.caseId(),"worker","RECEIPT","INTERNAL",confirmation.receipt());
    }

    @Scheduled(fixedDelay=5000)
    @Transactional
    public void expire() {
        long now=book.clock.millis();
        for(var job:jobs("WHERE status='READY' AND expires_at<=?",now)) {
            book.get(job.caseId(),true);
            if(book.db.update("UPDATE af_orders SET status='EXPIRED' WHERE operation_id=? AND status='READY'",
                    job.operationId())==0) continue;
            book.db.update("UPDATE af_lines SET reserved=reserved-? WHERE case_id=? AND line_id=?",
                job.amountFen(),job.caseId(),job.lineId());
            book.move(job.caseId(),"EXPIRED");
            book.event(job.caseId(),"system","EXPIRED","INTERNAL","未领取的授权过期，已释放占额");
        }
        for(var id:book.db.queryForList("SELECT id FROM af_cases WHERE state='WAITING' AND due_at<=?",
                String.class,now)){
            int count=book.db.update("""
                UPDATE af_cases SET state='REVIEW',revision=revision+1,due_at=NULL,pending_target=NULL
                WHERE id=? AND state='WAITING' AND due_at<=?
                """,id,now);
            if(count==1)book.event(id,"system","TIMEOUT","INTERNAL","补证逾期，转回人工核实");
        }
    }
}
