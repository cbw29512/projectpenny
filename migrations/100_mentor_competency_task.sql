BEGIN;
-- One scheduled task per preregistered benchmark case, never a second worker.
CREATE TABLE mentor_competency_task (
 assignment_id text NOT NULL REFERENCES mentor_competency_plan(assignment_id),
 phase text NOT NULL CHECK(phase IN ('baseline','assisted','retention')),
 case_name text NOT NULL CHECK(length(case_name) BETWEEN 1 AND 32),
 task_id uuid NOT NULL UNIQUE REFERENCES work_task(id),
 prompt_sha256 text NOT NULL CHECK(prompt_sha256 ~ '^[a-f0-9]{64}$'),
 requested_at bigint NOT NULL CHECK(requested_at>=0),
 PRIMARY KEY(assignment_id,phase,case_name)
);
CREATE TRIGGER mentor_competency_task_immutable BEFORE UPDATE OR DELETE ON mentor_competency_task
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON mentor_competency_task FROM PUBLIC;
COMMIT;
