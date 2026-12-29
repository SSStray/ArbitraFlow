package io.arbitraflow;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.net.http.*;
import java.nio.file.*;
import java.time.Duration;

// A separate process. It never opens the case database or receives private evidence.
final class LocalWorker {
    private static final ObjectMapper JSON=new ObjectMapper();
    private final HttpClient client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
    private final String auth;
    private final URI endpoint;
    private final Path receipts;

    LocalWorker(int port,Path dir) throws IOException {
        auth="Bearer "+Files.readString(dir.resolve("worker.key")).trim();
        endpoint=URI.create("http://127.0.0.1:"+port+"/internal/settlement/");
        receipts=Files.createDirectories(dir.resolve("receipts"));
    }

    private String post(String route,String body) throws IOException,InterruptedException {
        var request=HttpRequest.newBuilder(endpoint.resolve(route)).timeout(Duration.ofSeconds(5))
            .header("Authorization",auth).header("Content-Type","application/json")
            .POST(HttpRequest.BodyPublishers.ofString(body)).build();
        var response=client.send(request,HttpResponse.BodyHandlers.ofString());
        if(response.statusCode()/100!=2)throw new IOException("Internal HTTP "+response.statusCode());
        return response.body();
    }

    static Settlements.Confirmation submit(Path receipts,Settlements.Job job) throws IOException {
        var operation=java.util.UUID.fromString(job.operationId()).toString();
        Path file=receipts.resolve(operation+".json");
        var confirmation=new Settlements.Confirmation(job,"SIM-"+operation);
        try {
            Files.writeString(file,JSON.writeValueAsString(confirmation),StandardOpenOption.CREATE_NEW);
        } catch(FileAlreadyExistsException duplicate) {
            var saved=JSON.readValue(Files.readString(file),Settlements.Confirmation.class);
            if(!confirmation.equals(saved))throw new IOException("Receipt requires manual reconciliation");
            return saved;
        }
        return confirmation;
    }

    boolean tick() throws IOException,InterruptedException {
        String body=post("claim","");
        if(body.isBlank())return false;
        var job=JSON.readValue(body,Settlements.Job.class);
        var receipt=submit(receipts,job);
        post("confirm",JSON.writeValueAsString(receipt));
        System.out.println(receipt.receipt());
        return true;
    }

    static void run(String[] args) throws Exception {
        var worker=new LocalWorker(args.length>1?Integer.parseInt(args[1]):18081,Path.of(".data"));
        while(true) {
            try {
                if(worker.tick())continue;
            } catch(IOException error) {
                System.err.println("Worker will retry: "+error.getMessage());
            }
            Thread.sleep(1800);
        }
    }
}
