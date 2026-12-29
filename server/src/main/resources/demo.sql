CREATE TABLE IF NOT EXISTS af_cases (
  id varchar(40) PRIMARY KEY, scenario varchar(12) NOT NULL,
  state varchar(20) NOT NULL, owner_id varchar(30), senior boolean NOT NULL DEFAULT false,
  revision bigint NOT NULL DEFAULT 1, dossier bigint NOT NULL DEFAULT 1,
  pending_target varchar(12), due_at bigint, created_at bigint NOT NULL
);
CREATE TABLE IF NOT EXISTS af_lines (
  case_id varchar(40) REFERENCES af_cases, line_id varchar(16),
  paid bigint NOT NULL, refunded bigint NOT NULL, reserved bigint NOT NULL DEFAULT 0,
  PRIMARY KEY (case_id,line_id),
  CHECK (reserved >= 0 AND refunded >= 0 AND refunded + reserved <= paid)
);
CREATE TABLE IF NOT EXISTS af_events (
  seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  case_id varchar(40) NOT NULL REFERENCES af_cases, revision bigint NOT NULL,
  actor varchar(40) NOT NULL, kind varchar(40) NOT NULL,
  audience varchar(20) NOT NULL, body text NOT NULL, at_ms bigint NOT NULL
);
CREATE TABLE IF NOT EXISTS af_decisions (
  id varchar(40) PRIMARY KEY, case_id varchar(40) NOT NULL UNIQUE REFERENCES af_cases,
  dossier bigint NOT NULL, reviewer varchar(30) NOT NULL, result varchar(12) NOT NULL,
  line_id varchar(16) NOT NULL, amount bigint NOT NULL, reason text NOT NULL,
  evidence_refs text NOT NULL, at_ms bigint NOT NULL,
  FOREIGN KEY(case_id,line_id) REFERENCES af_lines(case_id,line_id),
  CHECK ((result IN ('GRANT','RETURNED') AND amount>0) OR (result='DENY' AND amount=0))
);
CREATE TABLE IF NOT EXISTS af_orders (
  operation_id varchar(40) PRIMARY KEY, decision_id varchar(40) NOT NULL REFERENCES af_decisions,
  approved_by varchar(30) NOT NULL, expires_at bigint NOT NULL,
  status varchar(20) NOT NULL, lease_until bigint, attempts int NOT NULL DEFAULT 0,
  receipt varchar(80) UNIQUE, confirmed_at bigint
);
CREATE INDEX IF NOT EXISTS af_order_queue ON af_orders(status,lease_until);
CREATE INDEX IF NOT EXISTS af_case_events ON af_events(case_id,seq);
CREATE TABLE IF NOT EXISTS af_requests (
  case_id varchar(40) REFERENCES af_cases, actor varchar(30), request_key varchar(128),
  fingerprint varchar(64) NOT NULL, response text NOT NULL,
  PRIMARY KEY(case_id,actor,request_key)
);
