BEGIN;
-- Private editable merchandising drafts only, not public catalog or orders.
-- Each version is immutable; the current version is the highest sequence.
CREATE TABLE sticker_listing_version (
 task_id uuid NOT NULL REFERENCES workshop_sticker_artifact(task_id),
 version integer NOT NULL CHECK(version BETWEEN 1 AND 10000),
 content_sha256 text NOT NULL CHECK(content_sha256 ~ '^[a-f0-9]{64}$'),
 request_key uuid NOT NULL UNIQUE,
 title text NOT NULL CHECK(length(title) BETWEEN 1 AND 120),
 description text NOT NULL CHECK(length(description) BETWEEN 1 AND 1000),
 featured boolean NOT NULL,
 display_order integer NOT NULL CHECK(display_order BETWEEN 0 AND 999),
 reviewer_id uuid NOT NULL CHECK(reviewer_id<>'00000000-0000-0000-0000-000000000000'),
 recorded_at bigint NOT NULL,
 policy_version text NOT NULL,
 PRIMARY KEY(task_id,version)
);
CREATE TRIGGER sticker_listing_version_immutable
BEFORE UPDATE OR DELETE ON sticker_listing_version
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON sticker_listing_version FROM PUBLIC;
COMMIT;
