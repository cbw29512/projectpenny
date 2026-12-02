BEGIN;
-- Evidence-bound memory review requests, including failed recovery and rejected trials.
CREATE TABLE mentor_learning_request (
 assignment_id text NOT NULL REFERENCES mentor_lesson_trial(assignment_id),
 basis text NOT NULL CHECK(basis IN ('failed_recovery','competency_review')),
 expected_kind text NOT NULL CHECK(expected_kind IN ('failure','lesson')),
 task_id uuid NOT NULL UNIQUE REFERENCES work_task(id),
 evidence_sha256 text NOT NULL CHECK(evidence_sha256 ~ '^[a-f0-9]{64}$'),
 requested_by uuid NOT NULL CHECK(requested_by<>'00000000-0000-0000-0000-000000000000'),
 requested_at bigint NOT NULL CHECK(requested_at>=0),
 policy_version text NOT NULL,
 CHECK(basis<>'failed_recovery' OR expected_kind='failure'),
 PRIMARY KEY(assignment_id,basis)
);
CREATE TRIGGER mentor_learning_request_immutable BEFORE UPDATE OR DELETE ON mentor_learning_request
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON mentor_learning_request FROM PUBLIC;
COMMIT;
