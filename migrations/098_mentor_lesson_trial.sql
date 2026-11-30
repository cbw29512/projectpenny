BEGIN;
-- Independently reviewed fixed procedure and observed outcome; no recall grant.
CREATE TABLE mentor_lesson_trial (
 assignment_id text PRIMARY KEY REFERENCES mentor_assignment(assignment_id),
 advice_sha256 text NOT NULL CHECK(advice_sha256 ~ '^[a-f0-9]{64}$'),
 procedure_id text NOT NULL CHECK(procedure_id='fixed_single_phrase_json_schema'),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 review_sha256 text NOT NULL CHECK(review_sha256 ~ '^[a-f0-9]{64}$'),
 review_size integer NOT NULL CHECK(review_size BETWEEN 1 AND 16384),
 registered_at bigint NOT NULL CHECK(registered_at>=0),
 policy_version text NOT NULL
);
CREATE TABLE mentor_lesson_observation (
 assignment_id text PRIMARY KEY REFERENCES mentor_lesson_trial(assignment_id),
 recovery_task_id uuid NOT NULL UNIQUE REFERENCES work_task(id),
 result_sha256 text NOT NULL CHECK(result_sha256 ~ '^[a-f0-9]{64}$'),
 schema_passed boolean NOT NULL,
 recorded_at bigint NOT NULL CHECK(recorded_at>=0)
);
CREATE TRIGGER mentor_lesson_trial_immutable BEFORE UPDATE OR DELETE ON mentor_lesson_trial
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
CREATE TRIGGER mentor_lesson_observation_immutable BEFORE UPDATE OR DELETE ON mentor_lesson_observation
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON mentor_lesson_trial,mentor_lesson_observation FROM PUBLIC;
COMMIT;
