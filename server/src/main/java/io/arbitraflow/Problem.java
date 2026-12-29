package io.arbitraflow;

import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.http.ResponseEntity;
import java.util.Map;

final class Problem extends RuntimeException {
    final int status;
    Problem(int status, String message) { super(message); this.status = status; }
    static void check(boolean ok, int status, String message) {
        if (!ok) throw new Problem(status, message);
    }
}

@RestControllerAdvice
class ErrorAdvice {
    @ExceptionHandler(Problem.class)
    ResponseEntity<?> problem(Problem error) {
        return ResponseEntity.status(HttpStatus.valueOf(error.status))
                .body(Map.of("message",error.getMessage()));
    }
}
