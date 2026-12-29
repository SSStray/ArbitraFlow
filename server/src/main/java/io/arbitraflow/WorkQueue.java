package io.arbitraflow;

import java.util.*;
import java.util.concurrent.TimeUnit;

/** Demo processing targets. No financial or evidentiary consequences follow a missed target. */
final class WorkQueue {
    private WorkQueue() {}
    static final int URGENT_MINUTES=15, PRIORITY_MINUTES=45;
    enum Priority { URGENT, HIGH, NORMAL, WAITING, QUEUED, CLOSED }
    record Entry(CaseBook.Ticket ticket, String stage, Long deadlineAt, Priority priority,
                 boolean actionable, long requested) {}
    record Snapshot(long now,int urgentMinutes,int priorityMinutes,List<Entry> entries) {}

    static Snapshot snapshot(long now,List<Entry> entries) {
        var order=Comparator.comparing(Entry::priority)
            .thenComparing(Entry::deadlineAt,Comparator.nullsLast(Comparator.naturalOrder()))
            .thenComparingLong(e->e.ticket.createdAt()).thenComparing(e->e.ticket.id());
        return new Snapshot(now,URGENT_MINUTES,PRIORITY_MINUTES,entries.stream().sorted(order).toList());
    }

    static Entry entry(CaseBook.Ticket t,Accounts.User user,String event,long since,long now,long amount) {
        boolean mine=user.id().equals(t.owner());
        boolean actionable=switch(t.state()) {
            case "OPEN","ESCALATED" -> !t.senior() || user.senior();
            case "REVIEW" -> mine;
            case "APPROVAL","EXPIRED" -> user.senior() && !mine;
            default -> false;
        };
        String stage;
        int minutes;
        switch(t.state()) {
            case "CLOSED": return new Entry(t,"已结案",null,Priority.CLOSED,false,amount);
            case "QUEUED": return new Entry(t,"等待执行回执",null,Priority.QUEUED,false,amount);
            case "WAITING":
                return new Entry(t,"BUYER".equals(t.pendingTarget())?"等买家补证":"等商家补证",
                    t.dueAt(),Priority.WAITING,false,amount);
            case "APPROVAL": stage="专员复核";minutes=30;break;
            case "EXPIRED": stage="重新授权";minutes=30;break;
            default:
                // Claiming a case, looking up evidence or recording feedback never resets a target.
                switch(event) {
                    case "TRANSFER" -> {stage="专员接手处理";minutes=30;}
                    case "SEND_BACK" -> {stage="退回重审";minutes=60;}
                    case "REPLY" -> {stage="补证后复审";minutes=60;}
                    case "TIMEOUT" -> {stage="补证逾期复审";minutes=60;}
                    default -> {stage="首轮处理";minutes=120;since=t.createdAt();}
                }
        }
        long deadline=since+TimeUnit.MINUTES.toMillis(minutes);
        long left=deadline-now;
        var priority=left<=TimeUnit.MINUTES.toMillis(URGENT_MINUTES)?Priority.URGENT:
            left<=TimeUnit.MINUTES.toMillis(PRIORITY_MINUTES)?Priority.HIGH:Priority.NORMAL;
        return new Entry(t,stage,deadline,priority,actionable,amount);
    }
}
