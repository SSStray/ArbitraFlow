package io.arbitraflow;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Offline fixtures only. The assistant receives "task", never the other fields. */
class EvidenceFixturesTest {
    record Fixture(String family,AssistanceApi.Task task,List<String> gold,List<String> required,
                   List<String> foreign) {}

    @Test void anonymizedPacketsAndSeparateAnswerFile() throws Exception {
        List<Fixture> fixtures=new ArrayList<>();
        var codes=Boolean.getBoolean("af.disputes")?Scenarios.DISPUTED:
            Stream.of(Scenarios.CODES,Scenarios.COMPLEX,Scenarios.TESTS).flatMap(List::stream).toList();
        for(String code:codes) {
            var sample=Scenarios.get(code);
            var ids=new HashMap<String,String>();
            var task=AssistanceApi.packet(sample,1,List.of(),"",ids).asRules();
            assertEquals(sample.sources().size(),task.sources().size());
            var gold=new ArrayList<String>();
            var required=new ArrayList<String>();
            var foreign=new ArrayList<String>();
            for(var row:task.sources()) {
                var original=ids.get(row.id());
                assertNotNull(original);
                assertNotEquals(original,row.id());
                if(sample.scoringKey().contains(original)) {
                    required.add(row.id());
                    if(!row.type().equals("PARCEL"))gold.add(row.id());
                }
                if((row.body()+" "+row.label()).matches(".*(RP-010|RP-07|PT-03|R42-GY|R41-BW).*"))
                    foreign.add(row.id());
            }
            assertFalse(gold.isEmpty());
            assertFalse(foreign.isEmpty());
            assertEquals(sample.scoringKey().size(),required.size());
            fixtures.add(new Fixture(code,task,gold,required,foreign));
        }
        // Generated build artifact, never served by the app. Opt in to write once.
        var destination=System.getProperty("af.fixtures");
        if(destination!=null) {
            assertTrue(destination.matches("[A-Za-z0-9_-]{1,60}"));
            var out=Path.of("target",destination+".json");
            Files.write(out,new ObjectMapper().writeValueAsBytes(fixtures),StandardOpenOption.CREATE_NEW);
        }
    }
}
