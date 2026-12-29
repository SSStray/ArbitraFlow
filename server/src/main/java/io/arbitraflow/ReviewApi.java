package io.arbitraflow;

import java.util.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.http.ResponseEntity;

@RestController
@RequestMapping("/api/v2")
class ReviewApi {
    private final Accounts accounts;
    private final CaseBook book;
    private final CaseActions actions;

    ReviewApi(Accounts accounts, CaseBook book, CaseActions actions) {
        this.accounts=accounts;this.book=book;this.actions=actions;
    }

    record Seat(String seat) {}

    @PostMapping("/demo/sessions")
    Map<String,Object> login(@RequestBody Seat body) { return accounts.login(body.seat()); }

    @GetMapping("/queue")
    WorkQueue.Snapshot queue(@RequestHeader("Authorization") String auth) {
        return book.queue(accounts.require(auth));
    }

    @GetMapping("/cases")
    List<CaseBook.Ticket> list(@RequestHeader("Authorization") String auth) {
        accounts.require(auth);
        return book.list();
    }

    @PostMapping("/demo/scenarios/{code}/runs")
    CaseBook.Detail create(@RequestHeader("Authorization") String auth,@PathVariable String code) {
        accounts.require(auth);
        return actions.create(code);
    }

    @GetMapping("/cases/{id}")
    @Transactional
    public CaseBook.Detail detail(@RequestHeader("Authorization") String auth,@PathVariable String id) {
        accounts.require(auth);
        Problem.check(!book.get(id,true).state().startsWith("TEST"),403,"请从测评入口办理");
        return book.detail(id);
    }

    @PostMapping("/cases/{id}/{action}")
    CaseBook.Detail submit(@RequestHeader("Authorization") String auth,@PathVariable String id,
                          @PathVariable String action,@RequestHeader("Idempotency-Key") String key,
                          @RequestBody CaseActions.Request req) throws Exception {
        return actions.submit(accounts.require(auth),id,action,key,req);
    }
}

@RestController
@RequestMapping("/internal/settlement")
class WorkerApi {
    private final Accounts accounts;
    private final Settlements settlements;
    WorkerApi(Accounts accounts,Settlements settlements) {
        this.accounts=accounts;this.settlements=settlements;
    }

    @PostMapping("/claim")
    ResponseEntity<Settlements.Job> claim(@RequestHeader("Authorization") String auth) {
        accounts.requireWorker(auth);
        return settlements.claim().map(ResponseEntity::ok).orElseGet(()->ResponseEntity.noContent().build());
    }

    @PostMapping("/confirm")
    void confirm(@RequestHeader("Authorization") String auth,@RequestBody Settlements.Confirmation result) {
        accounts.requireWorker(auth);
        settlements.confirm(result);
    }
}
