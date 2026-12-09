-- Frozen T02 schema. Later model changes require a new migration.

CREATE TABLE runs (
	id UUID NOT NULL,
	caller_id VARCHAR(128) NOT NULL,
	idempotency_key VARCHAR(128) NOT NULL,
	request_hash VARCHAR(64) NOT NULL,
	request_json JSONB NOT NULL,
	status VARCHAR(32) NOT NULL,
	condition VARCHAR(1) NOT NULL,
	prompt_hash VARCHAR(64) NOT NULL,
	goal_json JSONB,
	budget_json JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	deadline_at TIMESTAMP WITH TIME ZONE NOT NULL,
	revision INTEGER NOT NULL,
	winner_id UUID,
	terminal_reason TEXT,
	cancel_requested BOOLEAN NOT NULL,
	inference_reserved_usd NUMERIC(18, 8) NOT NULL,
	inference_spent_usd NUMERIC(18, 8) NOT NULL,
	worker_reserved_s NUMERIC(18, 4) NOT NULL,
	worker_spent_s NUMERIC(18, 4) NOT NULL,
	exploration_round INTEGER NOT NULL,
	replay_json JSONB,
	result_json JSONB,
	binding_cap VARCHAR(64),
	PRIMARY KEY (id),
	UNIQUE (caller_id, idempotency_key),
	CHECK (revision >= 0),
	CHECK (condition IN ('A','B','C','D','E','F')),
	CHECK (status IN ('CREATED','PLANNING','EXPLORING','REPLAYING','ACCEPTED','FAILED','STOPPED_BUDGET','CANCELLED','NEEDS_OPERATOR')),
	CHECK (inference_reserved_usd >= 0 AND inference_spent_usd >= 0 AND worker_reserved_s >= 0 AND worker_spent_s >= 0)
)

;

CREATE TABLE workers (
	id VARCHAR(128) NOT NULL,
	hardware_profile JSONB NOT NULL,
	last_seen_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	active_job_id UUID,
	enabled BOOLEAN NOT NULL,
	capabilities JSONB NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (active_job_id)
)

;

CREATE TABLE candidates (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	parent_id UUID,
	root_id UUID NOT NULL,
	creation_idempotency_key VARCHAR(128) NOT NULL,
	creation_hash VARCHAR(64) NOT NULL,
	kind VARCHAR(16) NOT NULL,
	round INTEGER NOT NULL,
	status VARCHAR(32) NOT NULL,
	spec_json JSONB NOT NULL,
	spec_hash VARCHAR(64) NOT NULL,
	extension_hash VARCHAR(64),
	mutation_json JSONB,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	hard_gate_status VARCHAR(16) NOT NULL,
	rank_score DOUBLE PRECISION,
	PRIMARY KEY (id),
	UNIQUE (run_id, creation_idempotency_key),
	UNIQUE (run_id, id),
	CONSTRAINT fk_candidate_parent FOREIGN KEY(run_id, parent_id) REFERENCES candidates (run_id, id),
	CONSTRAINT fk_candidate_root FOREIGN KEY(run_id, root_id) REFERENCES candidates (run_id, id),
	CHECK (round >= 0),
	CHECK (kind IN ('initial','debug','refine','explore')),
	CHECK (status IN ('PROPOSED','VALIDATED','QUEUED','EXECUTING','EVIDENCE_READY','CRITIQUED','ELIGIBLE','INELIGIBLE','RANKED','SELECTED','DISCARDED')),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_candidates_run_id ON candidates (run_id);

CREATE TABLE scheduler_leases (
	run_id UUID NOT NULL,
	owner_id VARCHAR(128) NOT NULL,
	fencing_token INTEGER NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (run_id),
	CHECK (fencing_token >= 1),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;

CREATE TABLE events (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	revision INTEGER NOT NULL,
	type VARCHAR(64) NOT NULL,
	aggregate_id UUID,
	payload_hash VARCHAR(64) NOT NULL,
	payload_json JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	caller_id VARCHAR(128),
	idempotency_key VARCHAR(128),
	request_hash VARCHAR(64),
	PRIMARY KEY (id),
	UNIQUE (run_id, revision),
	UNIQUE (run_id, caller_id, idempotency_key),
	CHECK (revision >= 1),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_events_run_id ON events (run_id);

CREATE TABLE callback_deliveries (
	delivery_id UUID NOT NULL,
	run_id UUID NOT NULL,
	callback_id VARCHAR(64) NOT NULL,
	terminal_revision INTEGER NOT NULL,
	status VARCHAR(32) NOT NULL,
	attempts INTEGER NOT NULL,
	last_error TEXT,
	result_sha256 VARCHAR(64),
	PRIMARY KEY (delivery_id),
	UNIQUE (run_id, callback_id, terminal_revision),
	CHECK (attempts >= 0 AND terminal_revision >= 1),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_callback_deliveries_run_id ON callback_deliveries (run_id);

CREATE TABLE jobs (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	candidate_id UUID NOT NULL,
	candidate_snapshot_sha256 VARCHAR(64) NOT NULL,
	kind VARCHAR(32) NOT NULL,
	seed INTEGER NOT NULL,
	required_capture_profile VARCHAR(32) NOT NULL,
	timeout_s INTEGER NOT NULL,
	attempt INTEGER NOT NULL,
	status VARCHAR(32) NOT NULL,
	lease_owner VARCHAR(128),
	fencing_token INTEGER NOT NULL,
	lease_expires_at TIMESTAMP WITH TIME ZONE,
	manifest_id UUID,
	manifest_sha256 VARCHAR(64),
	manifest_json JSONB,
	error_code VARCHAR(64),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (candidate_id, kind, seed),
	UNIQUE (run_id, candidate_id, id),
	CONSTRAINT fk_job_candidate FOREIGN KEY(run_id, candidate_id) REFERENCES candidates (run_id, id),
	CHECK (attempt >= 1 AND fencing_token >= 0),
	CHECK (status IN ('READY','LEASED','RUNNING','SUCCEEDED','FAILED','TIMED_OUT','CANCELLED')),
	CHECK (kind IN ('candidate','reference','final_replay')),
	FOREIGN KEY(run_id) REFERENCES runs (id),
	FOREIGN KEY(lease_owner) REFERENCES workers (id)
)

;
CREATE INDEX ix_jobs_run_id ON jobs (run_id);

CREATE TABLE tasks (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	candidate_id UUID,
	role VARCHAR(64) NOT NULL,
	kind VARCHAR(64) NOT NULL,
	status VARCHAR(32) NOT NULL,
	input_hash VARCHAR(64) NOT NULL,
	idempotency_key VARCHAR(128) NOT NULL,
	dependency_ids UUID[] NOT NULL,
	attempt INTEGER NOT NULL,
	lease_owner VARCHAR(128),
	fencing_token INTEGER NOT NULL,
	lease_expires_at TIMESTAMP WITH TIME ZONE,
	output_ref TEXT,
	error_code VARCHAR(64),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (run_id, idempotency_key),
	CONSTRAINT fk_task_candidate FOREIGN KEY(run_id, candidate_id) REFERENCES candidates (run_id, id),
	CHECK (attempt >= 0 AND fencing_token >= 0),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_tasks_run_id ON tasks (run_id);

CREATE TABLE agent_invocations (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	candidate_id UUID,
	role VARCHAR(64) NOT NULL,
	input_hash VARCHAR(64) NOT NULL,
	idempotency_key VARCHAR(128) NOT NULL,
	model_id VARCHAR(200) NOT NULL,
	prompt_hash VARCHAR(64) NOT NULL,
	status VARCHAR(32) NOT NULL,
	reserved_usd NUMERIC(18, 8) NOT NULL,
	actual_usd NUMERIC(18, 8) NOT NULL,
	input_tokens INTEGER,
	output_tokens INTEGER,
	started_at TIMESTAMP WITH TIME ZONE,
	ended_at TIMESTAMP WITH TIME ZONE,
	output_json JSONB,
	PRIMARY KEY (id),
	UNIQUE (run_id, idempotency_key),
	UNIQUE (run_id, id),
	UNIQUE (run_id, candidate_id, id),
	CONSTRAINT fk_invocation_candidate FOREIGN KEY(run_id, candidate_id) REFERENCES candidates (run_id, id),
	CHECK (reserved_usd >= 0 AND actual_usd >= 0),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_agent_invocations_run_id ON agent_invocations (run_id);

CREATE TABLE outbox (
	event_id UUID NOT NULL,
	topic VARCHAR(128) NOT NULL,
	payload_json JSONB NOT NULL,
	published_at TIMESTAMP WITH TIME ZONE,
	attempts INTEGER NOT NULL,
	last_error TEXT,
	PRIMARY KEY (event_id),
	FOREIGN KEY(event_id) REFERENCES events (id)
)

;

CREATE TABLE artifacts (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	candidate_id UUID,
	job_id UUID,
	attempt INTEGER,
	content_hash VARCHAR(64) NOT NULL,
	storage_key VARCHAR(200) NOT NULL,
	size BIGINT NOT NULL,
	kind VARCHAR(32) NOT NULL,
	logical_name VARCHAR(200) NOT NULL,
	mime_type VARCHAR(100) NOT NULL,
	verified_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (job_id, attempt, kind, logical_name),
	CONSTRAINT fk_artifact_candidate FOREIGN KEY(run_id, candidate_id) REFERENCES candidates (run_id, id),
	CONSTRAINT fk_artifact_job FOREIGN KEY(run_id, candidate_id, job_id) REFERENCES jobs (run_id, candidate_id, id),
	CHECK (job_id IS NULL OR (candidate_id IS NOT NULL AND attempt IS NOT NULL AND attempt >= 1)),
	CHECK (size >= 0),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_artifacts_run_id ON artifacts (run_id);

CREATE TABLE critiques (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	candidate_id UUID NOT NULL,
	invocation_id UUID,
	output_json JSONB NOT NULL,
	input_hash VARCHAR(64) NOT NULL,
	evidence_hash VARCHAR(64) NOT NULL,
	policy_version VARCHAR(128) NOT NULL,
	model_id VARCHAR(200),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_critique_candidate FOREIGN KEY(run_id, candidate_id) REFERENCES candidates (run_id, id),
	CONSTRAINT fk_critique_invocation FOREIGN KEY(run_id, candidate_id, invocation_id) REFERENCES agent_invocations (run_id, candidate_id, id),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_critiques_run_id ON critiques (run_id);

CREATE TABLE rankings (
	id UUID NOT NULL,
	run_id UUID NOT NULL,
	invocation_id UUID,
	output_json JSONB NOT NULL,
	input_hash VARCHAR(64) NOT NULL,
	evidence_hashes JSONB NOT NULL,
	policy_version VARCHAR(128) NOT NULL,
	model_ids JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_ranking_invocation FOREIGN KEY(run_id, invocation_id) REFERENCES agent_invocations (run_id, id),
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_rankings_run_id ON rankings (run_id);
ALTER TABLE workers ADD CONSTRAINT fk_worker_active_job FOREIGN KEY(active_job_id) REFERENCES jobs (id);
ALTER TABLE runs ADD CONSTRAINT fk_run_winner FOREIGN KEY(id, winner_id) REFERENCES candidates (run_id, id);

CREATE FUNCTION reject_candidate_snapshot_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'candidate snapshots are immutable';
  END IF;
  IF ROW(NEW.id,NEW.run_id,NEW.parent_id,NEW.root_id,NEW.kind,NEW.round,NEW.spec_json,
         NEW.spec_hash,NEW.extension_hash,NEW.mutation_json,NEW.creation_idempotency_key,
         NEW.creation_hash,NEW.created_at)
     IS DISTINCT FROM
     ROW(OLD.id,OLD.run_id,OLD.parent_id,OLD.root_id,OLD.kind,OLD.round,OLD.spec_json,
         OLD.spec_hash,OLD.extension_hash,OLD.mutation_json,OLD.creation_idempotency_key,
         OLD.creation_hash,OLD.created_at) THEN
    RAISE EXCEPTION 'candidate snapshot and lineage are immutable';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER immutable_candidate BEFORE UPDATE OR DELETE ON candidates
FOR EACH ROW EXECUTE FUNCTION reject_candidate_snapshot_update();

CREATE FUNCTION reject_event_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'events are append-only and immutable';
END $$;
CREATE TRIGGER immutable_event BEFORE UPDATE OR DELETE ON events
FOR EACH ROW EXECUTE FUNCTION reject_event_mutation();
