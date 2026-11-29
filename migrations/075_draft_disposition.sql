BEGIN;
-- Reviewed terminal disposition; preserve the original candidate and outcome.
CREATE TABLE business_draft_disposition (
 task_id uuid PRIMARY KEY REFERENCES business_draft_candidate(task_id),
 result_sha256 text NOT NULL CHECK(result_sha256 ~ '^[a-f0-9]{64}$'),
 disposition text NOT NULL CHECK(disposition IN ('rejected','deferred','revise')),
 reason text NOT NULL CHECK(length(reason) BETWEEN 1 AND 1000),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 reviewed_at bigint NOT NULL,
 policy_version text NOT NULL
);
CREATE TRIGGER business_draft_disposition_immutable BEFORE UPDATE OR DELETE ON business_draft_disposition
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON business_draft_disposition FROM PUBLIC;
COMMIT;
