BEGIN;
-- One local, explicitly reviewed, expiring unattended authorization.
-- No grants to website, inference or other service principals.
CREATE TABLE planner_permit (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 opportunity_id uuid NOT NULL REFERENCES business_opportunity(id),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 issued_at bigint NOT NULL CHECK(issued_at>=0),
 expires_at bigint NOT NULL CHECK(expires_at>issued_at AND expires_at-issued_at<=86400)
);
REVOKE ALL ON planner_permit FROM PUBLIC;
COMMIT;
