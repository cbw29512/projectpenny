BEGIN;
-- Explicit independent review of the complete observed benchmark.
CREATE TABLE mentor_competency_review (
 assignment_id text PRIMARY KEY REFERENCES mentor_competency_plan(assignment_id),
 report_sha256 text NOT NULL CHECK(report_sha256 ~ '^[a-f0-9]{64}$'),
 review_sha256 text NOT NULL CHECK(review_sha256 ~ '^[a-f0-9]{64}$'),
 evidence_size integer NOT NULL CHECK(evidence_size BETWEEN 1 AND 16384),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 verdict text NOT NULL CHECK(verdict IN ('candidate_eligible','rejected')),
 reviewed_at bigint NOT NULL CHECK(reviewed_at>=0)
);
CREATE TRIGGER mentor_competency_review_immutable BEFORE UPDATE OR DELETE ON mentor_competency_review
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON mentor_competency_review FROM PUBLIC;
COMMIT;
