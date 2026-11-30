BEGIN;
-- Exact reviewed public summaries of actual, completed CEO decisions.
CREATE TABLE ceo_journal_review (
 plan_id uuid PRIMARY KEY REFERENCES ceo_plan_dispatch(plan_id),
 source_sha256 text NOT NULL CHECK(source_sha256 ~ '^[a-f0-9]{64}$'),
 summary text NOT NULL CHECK(length(summary) BETWEEN 1 AND 300 AND summary COLLATE "C" !~ '[^ -~]'),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 reviewed_at bigint NOT NULL CHECK(reviewed_at>=0),
 policy_version text NOT NULL
);
CREATE TABLE ceo_journal_withdrawal (
 plan_id uuid PRIMARY KEY REFERENCES ceo_journal_review(plan_id),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 withdrawn_at bigint NOT NULL CHECK(withdrawn_at>=0)
);
CREATE TRIGGER ceo_journal_review_immutable BEFORE UPDATE OR DELETE ON ceo_journal_review
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
CREATE TRIGGER ceo_journal_withdrawal_immutable BEFORE UPDATE OR DELETE ON ceo_journal_withdrawal
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON ceo_journal_review,ceo_journal_withdrawal FROM PUBLIC;
COMMIT;
