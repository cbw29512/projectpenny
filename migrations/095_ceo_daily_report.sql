BEGIN;
-- One reviewed aggregate for a completed Eastern business day.
CREATE TABLE ceo_daily_report (
 day date PRIMARY KEY,
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 payload_sha256 text NOT NULL CHECK(payload_sha256 ~ '^[a-f0-9]{64}$'),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 reviewed_at bigint NOT NULL CHECK(reviewed_at>=0),
 policy_version text NOT NULL
);
CREATE TABLE ceo_daily_withdrawal (
 day date PRIMARY KEY REFERENCES ceo_daily_report(day),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 withdrawn_at bigint NOT NULL CHECK(withdrawn_at>=0)
);
CREATE TRIGGER ceo_daily_report_immutable BEFORE UPDATE OR DELETE ON ceo_daily_report
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
CREATE TRIGGER ceo_daily_withdrawal_immutable BEFORE UPDATE OR DELETE ON ceo_daily_withdrawal
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON ceo_daily_report,ceo_daily_withdrawal FROM PUBLIC;
COMMIT;
