BEGIN;
-- Review-bound benchmark plan and immutable per-phase evidence summaries.
CREATE TABLE mentor_competency_plan (
 assignment_id text PRIMARY KEY REFERENCES mentor_lesson_trial(assignment_id),
 suite_sha256 text NOT NULL CHECK(suite_sha256 ~ '^[a-f0-9]{64}$'),
 configuration_sha256 text NOT NULL CHECK(configuration_sha256 ~ '^[a-f0-9]{64}$'),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 manifest_sha256 text NOT NULL CHECK(manifest_sha256 ~ '^[a-f0-9]{64}$'),
 registered_at bigint NOT NULL CHECK(registered_at>=0)
);
CREATE TABLE mentor_competency_phase (
 assignment_id text NOT NULL REFERENCES mentor_competency_plan(assignment_id),
 phase text NOT NULL CHECK(phase IN ('baseline','assisted','retention')),
 evidence_sha256 text NOT NULL CHECK(evidence_sha256 ~ '^[a-f0-9]{64}$'),
 metrics jsonb NOT NULL CHECK(jsonb_typeof(metrics)='object' AND length(metrics::text)<=6000),
 recorded_at bigint NOT NULL CHECK(recorded_at>=0),
 PRIMARY KEY(assignment_id,phase)
);
CREATE TRIGGER mentor_competency_plan_immutable BEFORE UPDATE OR DELETE ON mentor_competency_plan
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
CREATE TRIGGER mentor_competency_phase_immutable BEFORE UPDATE OR DELETE ON mentor_competency_phase
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON mentor_competency_plan,mentor_competency_phase FROM PUBLIC;
COMMIT;
