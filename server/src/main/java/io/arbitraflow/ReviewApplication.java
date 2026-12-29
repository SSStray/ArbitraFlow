package io.arbitraflow;

import java.time.Clock;
import javax.sql.DataSource;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
public class ReviewApplication {
    public static void main(String[] args) throws Exception {
        if (args.length > 0 && args[0].equals("worker")) {
            LocalWorker.run(args);
            return;
        }
        SpringApplication.run(ReviewApplication.class, args);
    }

    @Bean Clock clock() { return Clock.systemUTC(); }

    // Only the isolated demo store is initialized automatically.
    @Bean DemoStore demoStore(DataSource db) throws Exception {
        try (var connection = db.getConnection()) {
            String url = connection.getMetaData().getURL();
            if (url.equals("jdbc:h2:file:./.data/review") || url.startsWith("jdbc:h2:mem:")) {
                new ResourceDatabasePopulator(new ClassPathResource("demo.sql")).execute(db);
            }
        }
        return new DemoStore();
    }
    record DemoStore() {}
}
