package io.arbitraflow;

import org.springframework.stereotype.Component;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Clock;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.beans.factory.annotation.Value;

import static io.arbitraflow.Problem.check;

@Component
class Accounts {
    record User(String id, boolean senior) {}
    private record Session(User user, long expires) {}
    private final Clock clock;
    private final String workerKey;
    private final Map<String,Session> sessions = new ConcurrentHashMap<>();

    Accounts(Clock clock, @Value("${review.key-file:./.data/worker.key}") String file)
            throws java.io.IOException {
        this.clock = clock;
        var path = Path.of(file);
        Files.createDirectories(path.toAbsolutePath().getParent());
        if (Files.notExists(path)) Files.writeString(path,UUID.randomUUID().toString(),StandardOpenOption.CREATE_NEW);
        workerKey = Files.readString(path).trim();
        if (workerKey.length() < 32) throw new IllegalStateException("Invalid worker key");
    }

    // These are simulated desks, not production identities.
    Map<String,Object> login(String id) {
        check(id!=null && Set.of("agent1","agent2","agent3","senior","senior2").contains(id),403,"未知演示席位");
        sessions.values().removeIf(s -> s.expires <= clock.millis());
        String token = UUID.randomUUID().toString();
        User user = new User(id,id.startsWith("senior"));
        sessions.put("Bearer "+token,new Session(user,clock.millis()+28_800_000));
        return Map.of("token",token,"user",user);
    }
    User require(String auth) {
        Session s = sessions.get(auth);
        check(s!=null && s.expires>clock.millis(),401,"请重新进入演示席位");
        return s.user;
    }
    void requireWorker(String auth) {
        check(MessageDigest.isEqual(("Bearer "+workerKey).getBytes(StandardCharsets.UTF_8),
                auth.getBytes(StandardCharsets.UTF_8)),403,"仅限执行进程");
    }
}
