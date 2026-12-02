BEGIN;
-- Next contiguous migration; renumber unpublished scoped sticker migrations before integration.
-- Only trusted local operator code may write these tables; no runtime grants.
CREATE TABLE mentor_assignment (
 assignment_id text PRIMARY KEY CHECK(assignment_id ~ '^[a-f0-9]{64}$'),
 parent_task_id uuid NOT NULL REFERENCES workshop_sticker_artifact(task_id),
 experiment_id uuid NOT NULL REFERENCES business_opportunity(id),
 failed_task_id uuid NOT NULL UNIQUE REFERENCES workshop_sticker_candidate(task_id),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 request jsonb NOT NULL CHECK(jsonb_typeof(request)='object' AND length(request::text)<=2000),
 admitted_at bigint NOT NULL CHECK(admitted_at>=0),
 deadline bigint NOT NULL CHECK(deadline>admitted_at AND deadline-admitted_at<=3600),
 policy_version text NOT NULL,
 CHECK(request->>'assignment_id' IS NOT DISTINCT FROM assignment_id)
);
CREATE TABLE mentor_assignment_event (
 assignment_id text NOT NULL REFERENCES mentor_assignment(assignment_id),
 sequence smallint NOT NULL CHECK(sequence BETWEEN 1 AND 4),
 phase text NOT NULL CHECK(phase IN ('queued','reserved','uncertain','completed','canceled')),
 recorded_at bigint NOT NULL CHECK(recorded_at>=0),
 nonce uuid,
 advice jsonb CHECK(advice IS NULL OR
    (jsonb_typeof(advice)='object' AND length(advice::text)<=4500)),
 evidence_sha256 text CHECK(evidence_sha256 ~ '^[a-f0-9]{64}$'),
 PRIMARY KEY(assignment_id,sequence),
 UNIQUE(assignment_id,phase),
 CHECK(nonce IS NULL OR nonce<>'00000000-0000-0000-0000-000000000000'),
 CHECK((phase='queued' AND sequence=1 AND nonce IS NULL AND advice IS NULL AND evidence_sha256 IS NULL)
    OR (phase='reserved' AND sequence=2 AND nonce IS NOT NULL AND advice IS NULL AND evidence_sha256 IS NULL)
    OR (phase='uncertain' AND sequence=3 AND nonce IS NOT NULL AND advice IS NULL AND evidence_sha256 IS NULL)
    OR (phase='completed' AND sequence=3 AND nonce IS NOT NULL AND advice IS NOT NULL AND evidence_sha256 IS NULL)
    OR (phase='canceled' AND sequence=2 AND nonce IS NULL AND advice IS NULL AND evidence_sha256 IS NULL)
    OR (phase='canceled' AND sequence=4 AND nonce IS NOT NULL AND advice IS NULL AND evidence_sha256 IS NOT NULL))
);
CREATE TRIGGER mentor_assignment_immutable BEFORE UPDATE OR DELETE ON mentor_assignment
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
CREATE TRIGGER mentor_assignment_event_immutable BEFORE UPDATE OR DELETE ON mentor_assignment_event
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON mentor_assignment,mentor_assignment_event FROM PUBLIC;
COMMIT;
