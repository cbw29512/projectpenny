BEGIN;
-- Distinct authority for a model-authored PRIVATE merchandising task.
-- One permit per collection; bounded time and budget, never auto-renewed.
CREATE TABLE shop_edit_permit (
 task_id uuid PRIMARY KEY REFERENCES workshop_sticker_artifact(task_id),
 permit_id uuid NOT NULL UNIQUE,
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 issued_at bigint NOT NULL CHECK(issued_at>=0),
 expires_at bigint NOT NULL CHECK(expires_at>issued_at AND expires_at-issued_at<=86400)
);
CREATE TABLE shop_edit_task (
 work_id uuid PRIMARY KEY REFERENCES work_task(id),
 task_id uuid NOT NULL REFERENCES workshop_sticker_artifact(task_id),
 expected_version integer NOT NULL CHECK(expected_version BETWEEN 0 AND 9999),
 content_sha256 text NOT NULL CHECK(content_sha256 ~ '^[a-f0-9]{64}$'),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 permit_id uuid NOT NULL,
 permit_issued_at bigint NOT NULL,
 permit_expires_at bigint NOT NULL,
 requested_at bigint NOT NULL,
 CHECK(permit_issued_at<=requested_at AND requested_at<permit_expires_at)
);
CREATE INDEX shop_edit_task_collection ON shop_edit_task(task_id,requested_at);
CREATE TABLE shop_edit_applied (
 work_id uuid PRIMARY KEY REFERENCES shop_edit_task(work_id),
 task_id uuid NOT NULL,
 version integer NOT NULL,
 result_sha256 text NOT NULL CHECK(result_sha256 ~ '^[a-f0-9]{64}$'),
 applied_at bigint NOT NULL,
 FOREIGN KEY(task_id,version) REFERENCES sticker_listing_version(task_id,version)
);
CREATE TRIGGER shop_edit_task_immutable BEFORE UPDATE OR DELETE ON shop_edit_task
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
CREATE TRIGGER shop_edit_applied_immutable BEFORE UPDATE OR DELETE ON shop_edit_applied
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON shop_edit_permit,shop_edit_task,shop_edit_applied FROM PUBLIC;
COMMIT;
