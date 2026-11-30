BEGIN;
-- A single active, bounded private product cycle. No runtime grants by default.
CREATE TABLE sticker_cycle_permit (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 permit_id uuid NOT NULL UNIQUE,
 parent_task_id uuid NOT NULL REFERENCES workshop_sticker_artifact(task_id),
 opportunity_id uuid NOT NULL REFERENCES business_opportunity(id),
 content_sha256 text NOT NULL CHECK(content_sha256 ~ '^[a-f0-9]{64}$'),
 reviewer_id uuid NOT NULL,
 issued_at bigint NOT NULL,
 expires_at bigint NOT NULL CHECK(expires_at>issued_at AND expires_at-issued_at<=86400)
);
REVOKE ALL ON sticker_cycle_permit FROM PUBLIC;
COMMIT;
